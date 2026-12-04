# ============================================================================
# Muallif / Yaratuvchi: Abdurazokov (https://t.me/incsuz)
# ============================================================================
"""Kengaytirilgan Admin Panel: statistika, majburiy obuna, reklama, adminlar, user/promo/o'yin boshqaruvi."""
from __future__ import annotations

__author__ = "Abdurazokov"
__source__ = "Yaratuvchi: Abdurazokov (https://t.me/incsuz)"

import asyncio
import time
from typing import Any

from aiogram import Bot, F, Router
from aiogram.exceptions import TelegramRetryAfter
from aiogram.filters import BaseFilter, Command, CommandObject
from aiogram.types import CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup, Message

from config import CREATOR_HTML, OWNER_IDS, PRO_TIERS
from db import db
from game.manager import manager
from utils.guards import channel_join_url, is_admin, is_owner
from utils.tg_safe import esc, safe_edit, safe_send
from utils.ui import E, ibtn

router = Router(name="admin")

# Admin ko'p bosqichli kiritish holatlari: admin_id -> {"mode": str, ...}
_PENDING_INPUT: dict[int, dict[str, Any]] = {}


class AdminWaitingInput(BaseFilter):
    async def __call__(self, message: Message) -> bool:
        if not message.from_user or message.chat.type != "private":
            return False
        uid = message.from_user.id
        if not is_admin(uid) or uid not in _PENDING_INPUT:
            return False
        txt = (message.text or "").strip()
        if txt.startswith("/"):
            return False
        return True


def _cancel_kb(back_cb: str = "adm:home") -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[[ibtn("❌ Bekor qilish", callback_data=back_cb, style="danger")]])


# ── Panel UI Builderlar ───────────────────────────────────────────────────────
async def build_admin_home() -> tuple[str, InlineKeyboardMarkup]:
    st = await db.detailed_stats()
    ev2x = (await db.get_meta("event_2x", "0")) == "1"
    fsub = (await db.get_meta("force_sub_enabled", "1")) == "1"
    maint = (await db.get_meta("maintenance_mode", "0")) == "1"
    active = len(manager.active_games)

    text = (
        f"{E('crown')} <b>MAFIA UZS — ADMIN PANEL</b>\n"
        f"<blockquote>"
        f"{E('user')} Foydalanuvchilar: <b>{st['users']:,}</b> (24s faol: <b>{st['active_24h']}</b>)\n"
        f"{E('groups')} Guruhlar: <b>{st['groups']:,}</b> | 🎮 O'yinlar: <b>{st['games']:,}</b>\n"
        f"{E('ok')} Hozir faol o'yinlar: <b>{active}</b>\n"
        f"📢 Majburiy obuna: <b>{'🟢 ON' if fsub else '🔴 OFF'}</b> ({st['force_channels']} kanal)\n"
        f"{E('fire')} 2X Event: <b>{'🟢 ON' if ev2x else '⚪ OFF'}</b> | 🔧 Texnik: <b>{'🟡 ON' if maint else '⚪ OFF'}</b>\n"
        f"👮 Adminlar: <b>{len(OWNER_IDS) + st['admins']}</b> | 🚫 Ban: <b>{st['banned_users']}</b>"
        f"</blockquote>\n"
        f"<i>Kerakli bo'limni tanlang:</i>\n"
        f"👨‍💻 Yaratuvchi: {CREATOR_HTML}"
    )
    kb = InlineKeyboardMarkup(
        inline_keyboard=[
            [
                ibtn("📊 Statistika", callback_data="adm:stats", style="primary"),
                ibtn("📢 Majburiy obuna", callback_data="adm:fsub", style="primary"),
            ],
            [
                ibtn("📣 Reklama yuborish", callback_data="adm:bcast", style="success"),
                ibtn("👮 Adminlar", callback_data="adm:admins", style="primary"),
            ],
            [
                ibtn("👤 Foydalanuvchi", callback_data="adm:user"),
                ibtn("🎟 Promokodlar", callback_data="adm:promos"),
            ],
            [
                ibtn(f"🎮 Faol o'yinlar ({active})", callback_data="adm:games"),
                ibtn("🎬 Tun/Kun GIF", callback_data="adm:gif"),
            ],
            [
                ibtn(f"🔥 2X Event: {'ON' if ev2x else 'OFF'}", callback_data="adm:2x", style="success" if ev2x else "danger"),
                ibtn(f"🔧 Texnik: {'ON' if maint else 'OFF'}", callback_data="adm:maint", style="danger" if maint else "primary"),
            ],
            [
                ibtn("🔥 Firebase holati", callback_data="adm:fb"),
                ibtn("🔄 Yangilash", callback_data="adm:refresh", style="primary"),
            ],
        ]
    )
    return text, kb


async def build_stats_panel() -> tuple[str, InlineKeyboardMarkup]:
    st = await db.detailed_stats()
    ping_ms = 0.0
    try:
        ping_ms = await db.ping_firebase()
    except Exception:
        ping_ms = -1.0
    ping_txt = f"{ping_ms:.0f} ms" if ping_ms >= 0 else "Xatolik"
    text = (
        f"📊 <b>BATAFSIL BOT STATISTIKASI</b>\n\n"
        f"<blockquote>"
        f"👤 Jami foydalanuvchilar: <b>{st['users']:,}</b>\n"
        f"🟢 Oxirgi 24 soatda faol: <b>{st['active_24h']:,}</b>\n"
        f"📅 Oxirgi 7 kunda faol: <b>{st['active_7d']:,}</b>\n"
        f"👑 Faol PRO obunachilar: <b>{st['pro_users']:,}</b>\n"
        f"💍 Juftliklar (Para): <b>{st['couples']:,}</b>\n"
        f"🚫 Bloklanganlar: <b>{st['banned_users']:,}</b>"
        f"</blockquote>\n"
        f"<blockquote>"
        f"👥 Jami guruhlar: <b>{st['groups']:,}</b>\n"
        f"🎲 O'tkazilgan o'yinlar: <b>{st['games']:,}</b>\n"
        f"⚡ Hozir ketayotgan o'yinlar: <b>{len(manager.active_games)}</b>"
        f"</blockquote>\n"
        f"<blockquote>"
        f"💵 Iqtisodiyotdagi dollar: <b>{st['total_dollars']:,}</b>\n"
        f"💎 Iqtisodiyotdagi olmos: <b>{st['total_diamonds']:,}</b>\n"
        f"🏆 Guruhlarga xayriya: <b>{st['donated_diamonds']:,} 💎</b>\n"
        f"🎟 Promokodlar: <b>{st['promos']}</b> | 📢 Kanallar: <b>{st['force_channels']}</b>\n"
        f"🔥 Firebase kechikish: <b>{ping_txt}</b>"
        f"</blockquote>\n"
        f"👨‍💻 Yaratuvchi: {CREATOR_HTML}"
    )
    kb = InlineKeyboardMarkup(
        inline_keyboard=[
            [ibtn("🔄 Yangilash", callback_data="adm:stats", style="primary")],
            [ibtn("⬅️ Orqaga", callback_data="adm:home")],
        ]
    )
    return text, kb


async def build_fsub_panel() -> tuple[str, InlineKeyboardMarkup]:
    enabled = (await db.get_meta("force_sub_enabled", "1")) == "1"
    channels = await db.list_force_channels()
    lines = [
        f"📢 <b>MAJBURIY OBUNA BOSHQARUVI</b>\n",
        f"Holat: <b>{'🟢 YOQILGAN' if enabled else '🔴 O‘CHIRILGAN'}</b>\n",
    ]
    rows: list[list[InlineKeyboardButton]] = [
        [
            ibtn(
                f"Majburiy obuna: {'ON ✅' if enabled else 'OFF ❌'}",
                callback_data="adm:fsub_tog",
                style="success" if enabled else "danger",
            ),
            ibtn("➕ Kanal qo'shish", callback_data="adm:fsub_add", style="primary"),
        ]
    ]
    if channels:
        lines.append("<b>Ulangan kanallar:</b>")
        for idx, ch in enumerate(channels, 1):
            url = channel_join_url(ch) or ""
            title = esc(ch.get("title") or ch["id"])
            un_txt = f"@{ch['username']}" if ch.get("username") else ch["id"]
            lines.append(f"{idx}. <b>{title}</b> (<code>{esc(un_txt)}</code>)")
            btn_row = []
            if url:
                btn_row.append(ibtn(f"🔗 {ch.get('title', 'Kanal')[:18]}", url=url))
            btn_row.append(ibtn("🗑 Olib tashlash", callback_data=f"adm:fsub_del:{ch['id']}", style="danger"))
            rows.append(btn_row)
    else:
        lines.append("<i>Hozircha majburiy obuna kanallari qo'shilmagan.</i>")

    rows.append([ibtn("⬅️ Orqaga", callback_data="adm:home")])
    return "\n".join(lines), InlineKeyboardMarkup(inline_keyboard=rows)


async def build_admins_panel() -> tuple[str, InlineKeyboardMarkup]:
    admins = await db.list_admins()
    lines = ["👮 <b>ADMINLAR BOSHQARUVI</b>\n", "<b>Bosh Adminlar (Owner):</b>"]
    for oid in sorted(OWNER_IDS):
        u = await db.get_user(oid)
        un = f" (@{u['username']})" if u.get("username") else ""
        lines.append(f"👑 <b>{esc(u['full_name'])}</b>{esc(un)} — <code>{oid}</code>")

    lines.append("\n<b>Tayinlangan adminlar:</b>")
    rows: list[list[InlineKeyboardButton]] = [
        [ibtn("➕ Admin qo'shish", callback_data="adm:adm_add", style="success")]
    ]
    if admins:
        for a in admins:
            un = f" (@{a['username']})" if a.get("username") else ""
            lines.append(f"🛡 <b>{esc(a['full_name'])}</b>{esc(un)} — <code>{a['user_id']}</code>")
            rows.append([ibtn(f"🗑 Olib tashlash: {a['full_name'][:20]}", callback_data=f"adm:adm_del:{a['user_id']}", style="danger")])
    else:
        lines.append("<i>Qo'shimcha adminlar yo'q.</i>")

    rows.append([ibtn("⬅️ Orqaga", callback_data="adm:home")])
    return "\n".join(lines), InlineKeyboardMarkup(inline_keyboard=rows)


async def build_promos_panel() -> tuple[str, InlineKeyboardMarkup]:
    promos = await db.list_promos()
    lines = ["🎟 <b>PROMOKODLAR BOSHQARUVI</b>\n"]
    rows: list[list[InlineKeyboardButton]] = [
        [ibtn("➕ Yangi promokod yaratish", callback_data="adm:promo_add", style="success")]
    ]
    if promos:
        for p in promos[:15]:
            used_cnt = len(p.get("used") or [])
            lines.append(
                f"• <code>{esc(p['code'])}</code> — +{p['dollars']}💵, +{p['diamonds']}💎 "
                f"(<b>{used_cnt}/{p['max_uses']}</b>)"
            )
            rows.append([ibtn(f"🗑 O'chirish: {p['code']}", callback_data=f"adm:promo_del:{p['code']}", style="danger")])
    else:
        lines.append("<i>Hozircha promokodlar yo'q.</i>")
    rows.append([ibtn("⬅️ Orqaga", callback_data="adm:home")])
    return "\n".join(lines), InlineKeyboardMarkup(inline_keyboard=rows)


async def build_games_panel() -> tuple[str, InlineKeyboardMarkup]:
    games = list(manager.active_games.values())
    lines = [f"🎮 <b>HOZIR FAOL O'YINLAR ({len(games)})</b>\n"]
    rows: list[list[InlineKeyboardButton]] = []
    if games:
        for g in games[:20]:
            lines.append(
                f"• <b>{esc(g.chat_title)}</b> (<code>{g.chat_id}</code>)\n"
                f"  Holat: <b>{g.phase.value}</b> | Kun: <b>{g.day_num}</b> | O'yinchilar: <b>{len(g.players)}</b>"
            )
            rows.append([ibtn(f"🛑 To'xtatish: {g.chat_title[:22]}", callback_data=f"adm:gstop:{g.chat_id}", style="danger")])
    else:
        lines.append("<i>Hozir hech bir guruhda faol o'yin ketmayapti.</i>")
    rows.append([
        ibtn("🔄 Yangilash", callback_data="adm:games", style="primary"),
        ibtn("⬅️ Orqaga", callback_data="adm:home"),
    ])
    return "\n".join(lines), InlineKeyboardMarkup(inline_keyboard=rows)


async def build_user_card(user_id: int) -> tuple[str, InlineKeyboardMarkup]:
    u = await db.get_user(user_id)
    banned = db.is_banned(user_id)
    pro_tier = int(u.get("pro_tier") or 0)
    pro_str = PRO_TIERS[pro_tier]["name"] if pro_tier in PRO_TIERS else "Oddiy"
    un = f"@{u['username']}" if u.get("username") else "yo'q"
    text = (
        f"👤 <b>FOYDALANUVCHI MA'LUMOTLARI</b>\n"
        f"<blockquote>"
        f"Ism: <b>{esc(u['full_name'])}</b>\n"
        f"Username: <b>{esc(un)}</b>\n"
        f"ID: <code>{u['user_id']}</code>\n"
        f"Status: <b>{pro_str}</b> | Ban: <b>{'🚫 HA' if banned else '✅ Yo‘q'}</b>\n"
        f"💵 Dollar: <b>{u['dollars']:,}</b> | 💎 Olmos: <b>{u['diamonds']:,}</b>\n"
        f"🎯 G'alabalar: <b>{u['wins']}</b> / 🎮 O'yinlar: <b>{u['games']}</b>"
        f"</blockquote>"
    )
    rows: list[list[InlineKeyboardButton]] = [
        [
            ibtn("+1000 💵", callback_data=f"adm:uact:{user_id}:d+1000", style="success"),
            ibtn("-1000 💵", callback_data=f"adm:uact:{user_id}:d-1000", style="danger"),
            ibtn("+10 💎", callback_data=f"adm:uact:{user_id}:g+10", style="success"),
            ibtn("-10 💎", callback_data=f"adm:uact:{user_id}:g-10", style="danger"),
        ],
        [
            ibtn("✏️ Aniq summa berish", callback_data=f"adm:ugrant:{user_id}", style="primary"),
        ],
        [
            ibtn("⭐ Bronze (30k)", callback_data=f"adm:upro:{user_id}:1"),
            ibtn("🌟 Silver (30k)", callback_data=f"adm:upro:{user_id}:2"),
            ibtn("👑 Legend (30k)", callback_data=f"adm:upro:{user_id}:3"),
        ],
        [
            ibtn(
                "✅ Bandan chiqarish" if banned else "🚫 Botdan banlash",
                callback_data=f"adm:uban:{user_id}",
                style="success" if banned else "danger",
            )
        ],
        [
            ibtn("🔍 Boshqa user", callback_data="adm:user"),
            ibtn("⬅️ Admin panelga", callback_data="adm:home"),
        ],
    ]
    return text, InlineKeyboardMarkup(inline_keyboard=rows)


async def build_gif_panel() -> tuple[str, InlineKeyboardMarkup]:
    cn = await db.get_meta("custom_night_gif", "")
    cd = await db.get_meta("custom_day_gif", "")
    text = (
        f"🎬 <b>TUN VA KUN GIF BOSHQARUVI</b>\n\n"
        f"<blockquote>"
        f"🌃 Tun GIF: <b>{'Maxsus saqlangan ✅' if cn else 'Standart (5 ta aylanma)'}</b>\n"
        f"☀️ Kun GIF: <b>{'Maxsus saqlangan ✅' if cd else 'Standart (5 ta aylanma)'}</b>"
        f"</blockquote>\n"
        f"<b>O'zgartirish:</b> istalgan GIF ga reply qilib <code>/setgif night</code> yoki <code>/setgif day</code> yozing."
    )
    kb = InlineKeyboardMarkup(
        inline_keyboard=[
            [ibtn("♻️ Standart GIFlarga qaytarish", callback_data="adm:gif_reset", style="danger")],
            [ibtn("⬅️ Orqaga", callback_data="adm:home")],
        ]
    )
    return text, kb


# ── Komandalar (/admin, /cancel, /grant, /newpromo, /broadcast, /setgif, /addadmin, /deladmin, /ban, /unban) ──
@router.message(Command("admin"))
async def cmd_admin(message: Message, bot: Bot) -> None:
    if not message.from_user or not is_admin(message.from_user.id):
        return
    _PENDING_INPUT.pop(message.from_user.id, None)
    text, kb = await build_admin_home()
    await safe_send(bot, message.chat.id, text, reply_markup=kb)


@router.message(Command("cancel"), F.chat.type == "private")
async def cmd_cancel(message: Message, bot: Bot) -> None:
    if not message.from_user or not is_admin(message.from_user.id):
        return
    if _PENDING_INPUT.pop(message.from_user.id, None) is not None:
        text, kb = await build_admin_home()
        await safe_send(bot, message.chat.id, "❌ Amal bekor qilindi.\n\n" + text, reply_markup=kb)


@router.message(Command("setgif"))
async def cmd_setgif(message: Message, command: CommandObject) -> None:
    if not message.from_user or not is_admin(message.from_user.id):
        return
    mode = (command.args or "").strip().lower()
    if mode == "reset":
        await db.set_meta("custom_night_gif", "")
        await db.set_meta("custom_day_gif", "")
        await message.reply("✅ Standart 5 ta Tun + 5 ta Kun GIF aylanishiga qaytarildi!")
        return
    if mode not in ("night", "day", "tun", "kun"):
        await message.reply(
            "Foydalanish: GIF ga reply qilib <code>/setgif night</code>, <code>/setgif day</code> yoki <code>/setgif reset</code> yozing.",
            parse_mode="HTML",
        )
        return
    rep = message.reply_to_message
    fid = None
    if rep:
        if rep.animation:
            fid = rep.animation.file_id
        elif rep.video:
            fid = rep.video.file_id
        elif rep.document:
            fid = rep.document.file_id
    if not fid:
        await message.reply("⚠️ Iltimos, avval GIF (animation) ga reply qilib yuboring!")
        return
    key = "custom_night_gif" if mode in ("night", "tun") else "custom_day_gif"
    await db.set_meta(key, fid)
    await message.reply(f"✅ <b>{'🌃 Tun' if 'night' in key else '☀️ Kun'}</b> GIF'i muvaffaqiyatli saqlandi!", parse_mode="HTML")


@router.message(Command("grant"))
async def cmd_grant(message: Message, command: CommandObject) -> None:
    if not message.from_user or not is_admin(message.from_user.id):
        return
    parts = (command.args or "").split()
    if len(parts) < 3:
        await message.reply("Foydalanish: <code>/grant USER_ID DOLLAR OLMOS</code>", parse_mode="HTML")
        return
    try:
        uid, dol, dia = int(parts[0]), int(parts[1]), int(parts[2])
    except ValueError:
        await message.reply("❌ Raqamlar noto'g'ri.")
        return
    await db.add_balance(uid, dollars=dol, diamonds=dia)
    await message.reply(f"✅ <code>{uid}</code> ga <b>{dol:+} 💵</b> va <b>{dia:+} 💎</b> qo'llandi.", parse_mode="HTML")


@router.message(Command("newpromo"))
async def cmd_newpromo(message: Message, command: CommandObject) -> None:
    if not message.from_user or not is_admin(message.from_user.id):
        return
    parts = (command.args or "").split()
    if len(parts) < 4:
        await message.reply("Foydalanish: <code>/newpromo KOD DOLLAR OLMOS LIMIT</code>", parse_mode="HTML")
        return
    try:
        code, dol, dia, lim = parts[0].upper(), int(parts[1]), int(parts[2]), int(parts[3])
    except ValueError:
        await message.reply("❌ Parametrlar noto'g'ri.")
        return
    await db.create_promo(code, dol, dia, lim)
    await message.reply(f"✅ Promokod yaratildi: <code>{esc(code)}</code> (+{dol} 💵, +{dia} 💎, limit: {lim})", parse_mode="HTML")


@router.message(Command("addadmin"))
async def cmd_add_admin(message: Message, command: CommandObject) -> None:
    if not message.from_user or not is_owner(message.from_user.id):
        return
    raw = (command.args or "").strip()
    if not raw.isdigit():
        await message.reply("Foydalanish: <code>/addadmin USER_ID</code>", parse_mode="HTML")
        return
    tid = int(raw)
    if is_owner(tid):
        await message.reply("👑 Bu foydalanuvchi allaqachon Bosh Admin (Owner).")
        return
    await db.add_admin(tid, added_by=message.from_user.id)
    await message.reply(f"✅ <code>{tid}</code> adminlar ro'yxatiga qo'shildi.", parse_mode="HTML")


@router.message(Command("deladmin"))
async def cmd_del_admin(message: Message, command: CommandObject) -> None:
    if not message.from_user or not is_owner(message.from_user.id):
        return
    raw = (command.args or "").strip()
    if not raw.isdigit():
        await message.reply("Foydalanish: <code>/deladmin USER_ID</code>", parse_mode="HTML")
        return
    ok = await db.remove_admin(int(raw))
    await message.reply("✅ Admin olib tashlandi." if ok else "⚠️ Bunday admin topilmadi.")


@router.message(Command("ban"))
async def cmd_ban_user(message: Message, command: CommandObject) -> None:
    if not message.from_user or not is_admin(message.from_user.id):
        return
    parts = (command.args or "").split(maxsplit=1)
    if not parts or not parts[0].isdigit():
        await message.reply("Foydalanish: <code>/ban USER_ID [sabab]</code>", parse_mode="HTML")
        return
    tid = int(parts[0])
    if is_owner(tid):
        await message.reply("⚠️ Bosh Adminni banlab bo'lmaydi.")
        return
    reason = parts[1] if len(parts) > 1 else "Admin qarori"
    await db.ban_user(tid, reason=reason, banned_by=message.from_user.id)
    await message.reply(f"🚫 <code>{tid}</code> bloklandi.", parse_mode="HTML")


@router.message(Command("unban"))
async def cmd_unban_user(message: Message, command: CommandObject) -> None:
    if not message.from_user or not is_admin(message.from_user.id):
        return
    raw = (command.args or "").strip()
    if not raw.isdigit():
        await message.reply("Foydalanish: <code>/unban USER_ID</code>", parse_mode="HTML")
        return
    ok = await db.unban_user(int(raw))
    await message.reply("✅ Bandan chiqarildi." if ok else "⚠️ Bu foydalanuvchi banlanmagan.")


@router.message(Command("broadcast"))
async def cmd_broadcast(message: Message, command: CommandObject, bot: Bot) -> None:
    if not message.from_user or not is_admin(message.from_user.id):
        return
    text = (command.args or "").strip()
    if not text:
        await message.reply("Foydalanish: <code>/broadcast Xabar matni</code>\nYoki <code>/admin</code> -> 📣 Reklama yuborish.", parse_mode="HTML")
        return
    uids = await db.all_user_ids()
    status_msg = await message.reply(f"📣 Rassilka boshlandi ({len(uids)} kishi)...")
    ok_cnt = 0
    for uid in uids:
        m = await safe_send(bot, uid, text)
        if m:
            ok_cnt += 1
        await asyncio.sleep(0.05)
    await status_msg.edit_text(f"✅ Rassilka tugadi: <b>{ok_cnt}/{len(uids)}</b> kishiga yetkazildi.", parse_mode="HTML")


# ── Reklama tarqatuvchi funksiya (copy_message orqali barcha media turlari) ────
async def _run_broadcast_copy(
    bot: Bot,
    admin_chat_id: int,
    status_msg_id: int,
    from_chat_id: int,
    src_msg_id: int,
    reply_markup: InlineKeyboardMarkup | None,
    audience: str,
) -> None:
    targets: list[int] = []
    if audience in ("users", "all"):
        targets.extend(await db.all_user_ids())
    if audience in ("groups", "all"):
        targets.extend(await db.all_group_ids())
    # Dublikat bo'lmasligi uchun tartibli deduplikatsiya
    targets = list(dict.fromkeys(targets))

    total = len(targets)
    ok_cnt = 0
    fail_cnt = 0

    for idx, tid in enumerate(targets, 1):
        try:
            await bot.copy_message(
                chat_id=tid,
                from_chat_id=from_chat_id,
                message_id=src_msg_id,
                reply_markup=reply_markup,
            )
            ok_cnt += 1
        except TelegramRetryAfter as e:
            await asyncio.sleep(min(float(e.retry_after) + 0.5, 15.0))
            try:
                await bot.copy_message(
                    chat_id=tid,
                    from_chat_id=from_chat_id,
                    message_id=src_msg_id,
                    reply_markup=reply_markup,
                )
                ok_cnt += 1
            except Exception:
                fail_cnt += 1
        except Exception:
            fail_cnt += 1

        if idx % 25 == 0 or idx == total:
            await safe_edit(
                bot,
                admin_chat_id,
                status_msg_id,
                f"📣 <b>Rassilka jarayoni...</b>\n"
                f"<blockquote>Jarayon: <b>{idx}/{total}</b>\n✅ Yetkazildi: <b>{ok_cnt}</b> | ❌ Xatolik/Blok: <b>{fail_cnt}</b></blockquote>",
            )
        await asyncio.sleep(0.05)

    await safe_edit(
        bot,
        admin_chat_id,
        status_msg_id,
        f"✅ <b>Rassilka yakunlandi!</b>\n"
        f"<blockquote>Jami: <b>{total}</b>\n✅ Yetkazildi: <b>{ok_cnt}</b>\n❌ Yetmadi/Bloklagan: <b>{fail_cnt}</b></blockquote>",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=[[ibtn("⬅️ Admin panelga", callback_data="adm:home", style="primary")]]),
    )


# ── Interaktiv Callback Handlerlar (adm:*) ────────────────────────────────────
@router.callback_query(F.data.startswith("adm:"))
async def cb_admin(cq: CallbackQuery, bot: Bot) -> None:
    uid = cq.from_user.id
    if not is_admin(uid):
        await cq.answer("Ruxsat yo'q", show_alert=True)
        return

    parts = (cq.data or "").split(":")
    act = parts[1] if len(parts) > 1 else "home"

    # Input kutish holatini boshqa menyuga o'tganda tozalaymiz
    if act not in ("bc_go",):
        _PENDING_INPUT.pop(uid, None)

    if act in ("home", "refresh"):
        text, kb = await build_admin_home()
    elif act == "stats":
        text, kb = await build_stats_panel()
    elif act == "2x":
        cur = (await db.get_meta("event_2x", "0")) == "1"
        await db.set_meta("event_2x", "0" if cur else "1")
        text, kb = await build_admin_home()
    elif act == "maint":
        cur = (await db.get_meta("maintenance_mode", "0")) == "1"
        await db.set_meta("maintenance_mode", "0" if cur else "1")
        text, kb = await build_admin_home()
    elif act == "fb":
        try:
            ms = await db.ping_firebase()
            await cq.answer(f"🔥 Firebase RTDB faol! ({ms:.0f} ms)", show_alert=True)
        except Exception as e:
            await cq.answer(f"❌ Firebase xatosi: {str(e)[:120]}", show_alert=True)
        return
    # ── Majburiy obuna ──
    elif act == "fsub":
        text, kb = await build_fsub_panel()
    elif act == "fsub_tog":
        cur = (await db.get_meta("force_sub_enabled", "1")) == "1"
        await db.set_meta("force_sub_enabled", "0" if cur else "1")
        text, kb = await build_fsub_panel()
    elif act == "fsub_add":
        _PENDING_INPUT[uid] = {"mode": "add_channel"}
        text = (
            "📢 <b>YANGI MAJBURIY KANAL QO'SHISH</b>\n\n"
            "Quyidagi ko'rinishlardan birida yuboring:\n"
            "• Ochiq kanal: <code>@kanal_username</code>\n"
            "• Yopiq kanal: <code>-1001234567890 https://t.me/+havola</code>\n\n"
            "<i>⚠️ Eslatma: bot ushbu kanalda administrator bo'lishi shart!</i>"
        )
        kb = _cancel_kb("adm:fsub")
    elif act == "fsub_del":
        cid = ":".join(parts[2:])
        await db.remove_force_channel(cid)
        text, kb = await build_fsub_panel()
    # ── Adminlar boshqaruvi (Owner only) ──
    elif act == "admins":
        if not is_owner(uid):
            await cq.answer("👑 Faqat Bosh Admin (Owner) adminlarni boshqara oladi!", show_alert=True)
            return
        text, kb = await build_admins_panel()
    elif act == "adm_add":
        if not is_owner(uid):
            await cq.answer("👑 Ruxsat faqat Bosh Adminga!", show_alert=True)
            return
        _PENDING_INPUT[uid] = {"mode": "add_admin"}
        text = (
            "👮 <b>YANGI ADMIN QO'SHISH</b>\n\n"
            "Admin qilmoqchi bo'lgan foydalanuvchining <b>Telegram ID</b> raqamini yuboring "
            "(yoki undan biror xabarni shu yerga forward qiling)."
        )
        kb = _cancel_kb("adm:admins")
    elif act == "adm_del":
        if not is_owner(uid):
            await cq.answer("👑 Ruxsat faqat Bosh Adminga!", show_alert=True)
            return
        try:
            tid = int(parts[2])
            await db.remove_admin(tid)
        except (IndexError, ValueError):
            pass
        text, kb = await build_admins_panel()
    # ── Reklama / Rassilka ──
    elif act == "bcast":
        text = (
            "📣 <b>REKLAMA / RASSILKA YUBORISH</b>\n\n"
            "Qayerga yubormoqchisiz? Auditoriyani tanlang:"
        )
        kb = InlineKeyboardMarkup(
            inline_keyboard=[
                [ibtn("👤 Foydalanuvchilarga (DM)", callback_data="adm:bc_pick:users", style="primary")],
                [ibtn("👥 Guruhlarga", callback_data="adm:bc_pick:groups", style="primary")],
                [ibtn("🌍 Hammaga (User + Guruh)", callback_data="adm:bc_pick:all", style="success")],
                [ibtn("⬅️ Orqaga", callback_data="adm:home")],
            ]
        )
    elif act == "bc_pick":
        aud = parts[2] if len(parts) > 2 else "users"
        _PENDING_INPUT[uid] = {"mode": "broadcast_msg", "audience": aud}
        aud_label = {"users": "Foydalanuvchilar", "groups": "Guruhlar", "all": "Hammasi (User + Guruh)"}.get(aud, aud)
        text = (
            f"📣 <b>AUDITORIYA: {aud_label}</b>\n\n"
            "Endi tarqatmoqchi bo'lgan xabaringizni yuboring:\n"
            "<i>(Matn, rasm, video, GIF, ovozli xabar yoki tugmali post bo'lishi mumkin)</i>"
        )
        kb = _cancel_kb("adm:bcast")
    elif act == "bc_go":
        state = _PENDING_INPUT.pop(uid, None)
        if not state or state.get("mode") != "broadcast_confirm":
            await cq.answer("⏳ Reklama ma'lumoti topilmadi, qaytadan urinib ko'ring.", show_alert=True)
            return
        if cq.message:
            await safe_edit(bot, cq.message.chat.id, cq.message.message_id, "⏳ Rassilka boshlanmoqda...")
            asyncio.create_task(
                _run_broadcast_copy(
                    bot=bot,
                    admin_chat_id=cq.message.chat.id,
                    status_msg_id=cq.message.message_id,
                    from_chat_id=state["from_chat_id"],
                    src_msg_id=state["message_id"],
                    reply_markup=state.get("reply_markup"),
                    audience=state["audience"],
                )
            )
        await cq.answer("Boshlandi 🚀")
        return
    # ── Foydalanuvchi boshqaruvi ──
    elif act == "user":
        _PENDING_INPUT[uid] = {"mode": "search_user"}
        text = (
            "👤 <b>FOYDALANUVCHINI QIDIRISH</b>\n\n"
            "Foydalanuvchi <b>Telegram ID</b> raqamini yoki <code>@username</code> ni yuboring "
            "(yoki xabarini forward qiling)."
        )
        kb = _cancel_kb("adm:home")
    elif act == "uact":
        target_uid = int(parts[2])
        op = parts[3]
        if op.startswith("d"):
            await db.add_balance(target_uid, dollars=int(op[1:]))
        elif op.startswith("g"):
            await db.add_balance(target_uid, diamonds=int(op[1:]))
        text, kb = await build_user_card(target_uid)
    elif act == "ugrant":
        target_uid = int(parts[2])
        _PENDING_INPUT[uid] = {"mode": "user_grant_custom", "target_uid": target_uid}
        text = (
            f"✏️ <b>BALANS O'ZGARTIRISH (ID: <code>{target_uid}</code>)</b>\n\n"
            "Ikkita son yuboring: <code>DOLLAR OLMOS</code>\n"
            "<i>Masalan: <code>2500 10</code> yoki ayirish uchun <code>-500 0</code></i>"
        )
        kb = _cancel_kb(f"adm:uview:{target_uid}")
    elif act == "uview":
        target_uid = int(parts[2])
        text, kb = await build_user_card(target_uid)
    elif act == "upro":
        target_uid, tier = int(parts[2]), int(parts[3])
        if tier in PRO_TIERS:
            await db.set_pro(target_uid, tier, 30)
        text, kb = await build_user_card(target_uid)
    elif act == "uban":
        target_uid = int(parts[2])
        if is_owner(target_uid):
            await cq.answer("👑 Bosh Adminni banlab bo'lmaydi!", show_alert=True)
            return
        if db.is_banned(target_uid):
            await db.unban_user(target_uid)
        else:
            await db.ban_user(target_uid, banned_by=uid)
        text, kb = await build_user_card(target_uid)
    # ── Promokodlar ──
    elif act == "promos":
        text, kb = await build_promos_panel()
    elif act == "promo_add":
        _PENDING_INPUT[uid] = {"mode": "add_promo"}
        text = (
            "🎟 <b>YANGI PROMOKOD YARATISH</b>\n\n"
            "Format: <code>KOD DOLLAR OLMOS LIMIT</code>\n"
            "<i>Masalan: <code>MAFIA2026 1000 5 100</code></i>"
        )
        kb = _cancel_kb("adm:promos")
    elif act == "promo_del":
        code = ":".join(parts[2:])
        await db.delete_promo(code)
        text, kb = await build_promos_panel()
    # ── Faol o'yinlar ──
    elif act == "games":
        text, kb = await build_games_panel()
    elif act == "gstop":
        cid = int(parts[2])
        await manager.stop_game(bot, cid)
        text, kb = await build_games_panel()
    # ── Tun/Kun GIF ──
    elif act == "gif":
        text, kb = await build_gif_panel()
    elif act == "gif_reset":
        await db.set_meta("custom_night_gif", "")
        await db.set_meta("custom_day_gif", "")
        text, kb = await build_gif_panel()
    else:
        await cq.answer()
        return

    if cq.message:
        await safe_edit(bot, cq.message.chat.id, cq.message.message_id, text, reply_markup=kb)
    await cq.answer()


# ── Interaktiv Admin Input Qabul Qiluvchi ────────────────────────────────────
@router.message(AdminWaitingInput())
async def handle_admin_input(message: Message, bot: Bot) -> None:
    u = message.from_user
    if not u:
        return
    uid = u.id
    state = _PENDING_INPUT.get(uid)
    if not state:
        return
    mode = state.get("mode")
    txt = (message.text or "").strip()

    # 1. Majburiy obuna kanalini qo'shish
    if mode == "add_channel":
        parts = txt.split(maxsplit=1)
        if not parts:
            await message.reply("⚠️ Kanal @username yoki ID yuboring.")
            return
        raw_target = parts[0].strip()
        custom_link = parts[1].strip() if len(parts) > 1 else ""
        target: str | int = int(raw_target) if raw_target.lstrip("-").isdigit() else (
            raw_target if raw_target.startswith("@") else f"@{raw_target}"
        )
        try:
            chat = await bot.get_chat(target)
            me = await bot.get_me()
            bot_member = await bot.get_chat_member(chat.id, me.id)
            if bot_member.status not in ("administrator", "creator"):
                await message.reply(
                    "⚠️ <b>Bot bu kanalda/guruhda admin emas!</b>\n"
                    "Avval botni kanalga admin qiling, keyin qaytadan yuboring.",
                    parse_mode="HTML",
                )
                return
            invite = custom_link or (f"https://t.me/{chat.username}" if chat.username else (chat.invite_link or ""))
            if not invite:
                try:
                    invite = await bot.export_chat_invite_link(chat.id)
                except Exception:
                    invite = ""
            if not invite:
                await message.reply(
                    "⚠️ Yopiq kanal uchun taklif havolasini olib bo'lmadi.\n"
                    "Iltimos, shu ko'rinishda yuboring: <code>-1001234567890 https://t.me/+havola</code>",
                    parse_mode="HTML",
                )
                return
            await db.add_force_channel(
                channel_id=str(chat.id),
                title=chat.title or str(chat.id),
                username=chat.username or "",
                invite_link=invite,
            )
            _PENDING_INPUT.pop(uid, None)
            text, kb = await build_fsub_panel()
            await safe_send(bot, message.chat.id, "✅ Kanal qo'shildi!\n\n" + text, reply_markup=kb)
        except Exception as e:
            await message.reply(f"❌ Kanalni tekshirib bo'lmadi: <code>{esc(e)}</code>", parse_mode="HTML")
        return

    # 2. Yangi admin qo'shish
    if mode == "add_admin":
        tid: int | None = None
        tname = ""
        tun = ""
        if message.forward_from:
            tid = message.forward_from.id
            tname = message.forward_from.full_name
            tun = message.forward_from.username or ""
        elif txt.lstrip("-").isdigit():
            tid = int(txt)
        elif txt.startswith("@"):
            found = await db.find_user(txt)
            if found:
                tid = int(found["user_id"])
                tname = found["full_name"]
                tun = found["username"]
        if not tid:
            await message.reply("⚠️ Foydalanuvchi topilmadi. Iltimos, uning raqamli Telegram ID sini yuboring.")
            return
        if is_owner(tid):
            _PENDING_INPUT.pop(uid, None)
            await message.reply("👑 Bu foydalanuvchi allaqachon Bosh Admin (Owner).")
            return
        await db.add_admin(tid, full_name=tname, username=tun, added_by=uid)
        _PENDING_INPUT.pop(uid, None)
        await safe_send(bot, tid, f"🛡 Siz <b>Mafia Uzs</b> botida administrator etib tayinlandingiz!\n/admin buyrug'idan foydalanishingiz mumkin.")
        text, kb = await build_admins_panel()
        await safe_send(bot, message.chat.id, "✅ Yangi admin qo'shildi!\n\n" + text, reply_markup=kb)
        return

    # 3. Reklama xabarini qabul qilish va tasdiqlatish
    if mode == "broadcast_msg":
        aud = state.get("audience", "users")
        _PENDING_INPUT[uid] = {
            "mode": "broadcast_confirm",
            "audience": aud,
            "from_chat_id": message.chat.id,
            "message_id": message.message_id,
            "reply_markup": message.reply_markup,
        }
        if aud == "users":
            cnt = len(await db.all_user_ids())
            aud_txt = "Foydalanuvchilarga (DM)"
        elif aud == "groups":
            cnt = len(await db.all_group_ids())
            aud_txt = "Guruhlarga"
        else:
            cnt = len(set(await db.all_user_ids()) | set(await db.all_group_ids()))
            aud_txt = "Hammaga (User + Guruh)"
        kb = InlineKeyboardMarkup(
            inline_keyboard=[
                [ibtn(f"✅ Yuborish ({cnt} ta)", callback_data="adm:bc_go", style="success")],
                [ibtn("❌ Bekor qilish", callback_data="adm:bcast", style="danger")],
            ]
        )
        await safe_send(
            bot,
            message.chat.id,
            f"📣 <b>RASSILKA TASDIQLASH</b>\n"
            f"<blockquote>Auditoriya: <b>{aud_txt}</b>\nQabul qiluvchilar soni: <b>{cnt}</b></blockquote>\n"
            "Yuqoridagi xabar barcha tanlangan manzillarga yuborilsinmi?",
            reply_markup=kb,
        )
        return

    # 4. Foydalanuvchini qidirish
    if mode == "search_user":
        target_uid: int | None = None
        if message.forward_from:
            target_uid = message.forward_from.id
            await db.ensure_user(target_uid, message.forward_from.full_name, message.forward_from.username or "")
        else:
            found = await db.find_user(txt)
            if found:
                target_uid = int(found["user_id"])
            elif txt.lstrip("-").isdigit():
                target_uid = int(txt)
        if not target_uid:
            await message.reply("❌ Foydalanuvchi topilmadi. ID raqam yoki @username yuboring.")
            return
        _PENDING_INPUT.pop(uid, None)
        text, kb = await build_user_card(target_uid)
        await safe_send(bot, message.chat.id, text, reply_markup=kb)
        return

    # 5. Foydalanuvchiga aniq summa berish/ayirish
    if mode == "user_grant_custom":
        target_uid = int(state["target_uid"])
        parts = txt.split()
        if len(parts) < 2:
            await message.reply("⚠️ Format: <code>DOLLAR OLMOS</code> (masalan: <code>1000 5</code>)", parse_mode="HTML")
            return
        try:
            dol, dia = int(parts[0]), int(parts[1])
        except ValueError:
            await message.reply("❌ Faqat butun sonlar kiriting.")
            return
        await db.add_balance(target_uid, dollars=dol, diamonds=dia)
        _PENDING_INPUT.pop(uid, None)
        text, kb = await build_user_card(target_uid)
        await safe_send(bot, message.chat.id, f"✅ Balans yangilandi ({dol:+} 💵, {dia:+} 💎)\n\n" + text, reply_markup=kb)
        return

    # 6. Yangi promokod yaratish
    if mode == "add_promo":
        parts = txt.split()
        if len(parts) < 4:
            await message.reply("⚠️ Format: <code>KOD DOLLAR OLMOS LIMIT</code>", parse_mode="HTML")
            return
        try:
            code, dol, dia, lim = parts[0].upper(), int(parts[1]), int(parts[2]), int(parts[3])
        except ValueError:
            await message.reply("❌ Raqamlar noto'g'ri.")
            return
        await db.create_promo(code, dol, dia, lim)
        _PENDING_INPUT.pop(uid, None)
        text, kb = await build_promos_panel()
        await safe_send(bot, message.chat.id, f"✅ Promokod yaratildi: <code>{esc(code)}</code>\n\n" + text, reply_markup=kb)
        return

# ============================================================================
# © Abdurazokov (https://t.me/incsuz)
# ============================================================================
