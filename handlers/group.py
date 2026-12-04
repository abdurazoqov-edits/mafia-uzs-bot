# ============================================================================
# Muallif / Yaratuvchi: Abdurazokov (https://t.me/incsuz)
# ============================================================================
"""Guruh buyruqlari: /game, st, /go, /extend, /stop, /leave, /call, /couple, /give, /donate, /top va tungi/o'lik chat filtri."""
from __future__ import annotations

__author__ = "Abdurazokov"
__source__ = "Yaratuvchi: Abdurazokov (https://t.me/incsuz)"

import time

from aiogram import Bot, F, Router
from aiogram.filters import Command, CommandObject
from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup, Message

from config import PRO_TIERS
from db import db
from game.manager import manager
from game.models import GamePhase
from utils.guards import is_admin
from utils.tg_safe import (
    check_bot_admin_rights,
    clean_display_name,
    esc,
    is_chat_admin,
    safe_delete,
    safe_send,
    user_link,
)
from utils.ui import E, ibtn

router = Router(name="group")
GROUP_FILTER = F.chat.type.in_({"group", "supergroup"})
_CALL_COOLDOWN: dict[int, float] = {}


async def _start_game_common(message: Message, bot: Bot) -> None:
    if not message.from_user:
        return
    uid = message.from_user.id
    if not is_admin(uid):
        if db.is_banned(uid):
            await message.reply("🚫 Siz botdan foydalanishdan bloklangansiz.")
            return
        if (await db.get_meta("maintenance_mode", "0")) == "1":
            await message.reply("🔧 Botda texnik ishlar olib borilmoqda. Birozdan so'ng urinib ko'ring.")
            return
    ok_rights, err = await check_bot_admin_rights(bot, message.chat.id)
    if not ok_rights:
        await message.reply(f"⚠️ {err}", parse_mode="HTML")
        return
    await db.ensure_user(message.from_user.id, message.from_user.full_name, message.from_user.username or "")
    ok, msg = await manager.start_lobby(
        bot=bot,
        chat_id=message.chat.id,
        thread_id=message.message_thread_id,
        chat_title=message.chat.title or "Mafia",
        chat_username=message.chat.username or "",
        creator_id=message.from_user.id,
    )
    if not ok and msg:
        await message.reply(msg, parse_mode="HTML")


@router.message(Command("game"), GROUP_FILTER)
async def cmd_game(message: Message, bot: Bot) -> None:
    await _start_game_common(message, bot)


@router.message(GROUP_FILTER, F.text.lower().in_({"st", "ст", "/.start"}))
async def short_start_cmd(message: Message, bot: Bot) -> None:
    grp = await db.get_group(message.chat.id)
    if not grp["settings"].get("allow_short_cmds", True):
        return
    await _start_game_common(message, bot)


@router.message(Command("go"), GROUP_FILTER)
async def cmd_go(message: Message, bot: Bot) -> None:
    if not message.from_user:
        return
    game = manager.get_game(message.chat.id)
    if not game or game.phase != GamePhase.LOBBY:
        return
    if message.from_user.id != game.creator_id and not await is_chat_admin(bot, message.chat.id, message.from_user.id):
        await message.reply("⚠️ Faqat o'yinni ochgan odam yoki admin <code>/go</code> bosa oladi.", parse_mode="HTML")
        return
    if len(game.players) < 4:
        await message.reply("⚠️ Boshlash uchun kamida <b>4 ta</b> o'yinchi kerak!", parse_mode="HTML")
        return
    manager.force_start(message.chat.id)


@router.message(Command("extend"), GROUP_FILTER)
async def cmd_extend(message: Message, bot: Bot) -> None:
    if not message.from_user:
        return
    if not await is_chat_admin(bot, message.chat.id, message.from_user.id):
        await message.reply("⚠️ Faqat admin ro'yxat vaqtini cho'za oladi.", parse_mode="HTML")
        return
    rem = manager.extend_lobby(message.chat.id, 30)
    if rem is not None:
        await message.reply(f"⏳ Ro'yxatdan o'tish <b>+30 soniya</b>ga uzaytirildi (qoldi: {rem}s).", parse_mode="HTML")


@router.message(Command("stop"), GROUP_FILTER)
async def cmd_stop(message: Message, bot: Bot) -> None:
    if not message.from_user:
        return
    if not await is_chat_admin(bot, message.chat.id, message.from_user.id):
        await message.reply("⚠️ Faqat admin o'yinni to'xtata oladi.", parse_mode="HTML")
        return
    ok = await manager.stop_game(bot, message.chat.id)
    if not ok:
        await message.reply("ℹ️ Hozir faol o'yin yo'q.")


@router.message(Command("leave"), GROUP_FILTER)
async def cmd_leave_group(message: Message, bot: Bot) -> None:
    if not message.from_user:
        return
    _, msg = await manager.leave_player(bot, message.from_user.id)
    await message.reply(msg, parse_mode="HTML")


@router.message(Command("next"), GROUP_FILTER)
async def cmd_next_game(message: Message) -> None:
    """Keyingi o'yin boshlanganda bot lichkadan chaqirishi uchun yozilish."""
    if not message.from_user:
        return
    await db.ensure_user(message.from_user.id, message.from_user.full_name, message.from_user.username or "")
    added = manager.subscribe_next_game(message.chat.id, message.from_user.id)
    if added:
        await message.reply("🔔 Keyingi o'yin boshlanishi bilan sizga shaxsiy xabarda xabar beraman!", parse_mode="HTML")
    else:
        await message.reply("✅ Siz allaqachon keyingi o'yin ro'yxatiga yozilgansiz.", parse_mode="HTML")


@router.message(Command("call"), GROUP_FILTER)
async def cmd_call_players(message: Message) -> None:
    """Built-in Tagger: guruhning oxirgi faol a'zolarini o'yinga chaqiradi (60s anti-spam cooldown)."""
    now = time.time()
    last = _CALL_COOLDOWN.get(message.chat.id, 0.0)
    if now - last < 60.0:
        wait = int(60 - (now - last))
        await message.reply(f"⏳ Chaqiruvni yana <b>{max(1, wait)} soniya</b>dan keyin yuborishingiz mumkin.", parse_mode="HTML")
        return
    _CALL_COOLDOWN[message.chat.id] = now
    members = await db.get_recent_group_members(message.chat.id, limit=25)
    if not members:
        await message.reply("ℹ️ Hali chaqirish uchun saqlangan faol a'zolar yo'q.")
        return
    mentions = [user_link(m["user_id"], m["full_name"] or "O'yinchi") for m in members]
    await message.answer(
        "📣 <b>Mafiya o'yiniga chaqiruv!</b>\n\n" + ", ".join(mentions) + "\n\n🎲 Tezroq <b>Qo'shilish</b> tugmasini bosing!",
        parse_mode="HTML",
    )


@router.message(Command("top"), GROUP_FILTER)
async def cmd_top_group(message: Message) -> None:
    rows = await db.top_players(15)
    if not rows:
        await message.reply("ℹ️ Hali statistika yo'q.")
        return
    now = int(time.time())
    lines = ["🏆 <b>ENG KUCHLI O'YINCHILAR TOP-15</b>\n"]
    for i, r in enumerate(rows, 1):
        medal = "🥇" if i == 1 else ("🥈" if i == 2 else ("🥉" if i == 3 else f"{i}."))
        is_pro = r["pro_tier"] in PRO_TIERS and int(r.get("pro_until") or 0) > now
        raw_name = r["pro_name"] if (is_pro and r.get("pro_name")) else r["full_name"]
        name_txt = esc(clean_display_name(raw_name))
        if is_pro:
            badge = PRO_TIERS[r["pro_tier"]]["badge"]
            name_txt = f"{badge} {name_txt}"
        lines.append(f"{medal} <b>{name_txt}</b> — 🎯 {r['wins']} g'alaba | 💵 {r['dollars']:,}")
    await message.answer("\n".join(lines), parse_mode="HTML")


@router.message(Command("top_groups", "topgroups"), GROUP_FILTER)
async def cmd_top_groups(message: Message) -> None:
    rows = await db.top_groups(15)
    if not rows:
        await message.reply("ℹ️ Hali guruhlar reytingi bo'sh.")
        return
    lines = ["🏆 <b>TOP GURUHLAR REYTINGI</b>\n"]
    for i, r in enumerate(rows, 1):
        medal = "🥇" if i == 1 else ("🥈" if i == 2 else ("🥉" if i == 3 else f"{i}."))
        title = f'<a href="https://t.me/{r["username"]}">{esc(r["title"])}</a>' if r["username"] else esc(r["title"])
        lines.append(f"{medal} {title} — 💎 <b>{r['diamonds_donated']}</b> | 🎮 {r['games_played']} o'yin")
    await message.answer("\n".join(lines), parse_mode="HTML", disable_web_page_preview=True)


@router.message(Command("donate"), GROUP_FILTER)
async def cmd_donate_group(message: Message, command: CommandObject) -> None:
    """Guruh reytingi uchun olmos xayriya qilish: /donate 10"""
    u = message.from_user
    if not u:
        return
    raw = (command.args or "").strip()
    if not raw.isdigit() or int(raw) <= 0:
        await message.reply("Foydalanish: <code>/donate 10</code> (guruh reytingiga olmos yuborish)", parse_mode="HTML")
        return
    amt = int(raw)
    user = await db.ensure_user(u.id, u.full_name, u.username or "")
    if not await db.deduct_balance(u.id, diamonds=amt):
        await message.reply(f"❌ Balansingizda yetarli olmos yo'q (bor: <b>{user['diamonds']} 💎</b>).", parse_mode="HTML")
        return
    total = await db.donate_group_diamonds(message.chat.id, amt)
    await message.answer(
        f"✅ {user_link(u.id, u.full_name)} guruh reytingi uchun <b>{amt} 💎</b> xayriya qildi!\n🏆 Guruh jami: <b>{total} 💎</b>",
        parse_mode="HTML",
    )


@router.message(Command("give"), GROUP_FILTER)
async def cmd_giveaway(message: Message, command: CommandObject, bot: Bot) -> None:
    """Guruhda olmos ulashish (🎁 olish tugmasi bilan): /give 10"""
    u = message.from_user
    if not u:
        return
    raw = (command.args or "").strip()
    if not raw.isdigit() or not (1 <= int(raw) <= 500):
        await message.reply("Foydalanish: <code>/give 10</code> (1 dan 500 gacha 💎 ulashish)", parse_mode="HTML")
        return
    amt = int(raw)
    user = await db.ensure_user(u.id, u.full_name, u.username or "")
    if not await db.deduct_balance(u.id, diamonds=amt):
        await message.reply(f"❌ Balansingizda yetarli olmos yo'q (bor: <b>{user['diamonds']} 💎</b>).", parse_mode="HTML")
        return
    gid = await db.create_giveaway(message.chat.id, u.id, u.full_name, amt)
    kb = InlineKeyboardMarkup(inline_keyboard=[[ibtn(f"{amt} 🎁 olish", callback_data=f"give:{gid}", style="success", icon="gem")]])
    await safe_send(
        bot,
        message.chat.id,
        f"{E('gem')} <b>{user_link(u.id, u.full_name)}</b> guruhga <b>{amt} 💎</b> ulashmoqda!\n<blockquote>Tezroq yashil tugmani bosib 1 💎 olib qoling!</blockquote>",
        reply_markup=kb,
        message_thread_id=message.message_thread_id,
    )


@router.message(Command("couple", "para"), GROUP_FILTER)
async def cmd_couple(message: Message, bot: Bot) -> None:
    """Juftlik (💍 Para) tizimi — reply orqali taklif yuborish yoki joriy juftni ko'rish."""
    u = message.from_user
    if not u:
        return
    await db.ensure_user(u.id, u.full_name, u.username or "")
    if message.reply_to_message and message.reply_to_message.from_user:
        target = message.reply_to_message.from_user
        if target.is_bot or target.id == u.id:
            await message.reply("⚠️ Haqiqiy o'yinchiga reply qilib taklif yuboring!")
            return
        if await db.get_partner(u.id):
            await message.reply("💍 Sizda allaqachon juft bor! Ajralish uchun: <code>/breakup</code>", parse_mode="HTML")
            return
        if await db.get_partner(target.id):
            await message.reply("💔 Bu o'yinchining allaqachon jufti bor.")
            return
        await db.ensure_user(target.id, target.full_name, target.username or "")
        kb = InlineKeyboardMarkup(
            inline_keyboard=[
                [
                    ibtn("💍 Qabul qilish", callback_data=f"couple:yes:{u.id}:{target.id}", style="success"),
                    ibtn("❌ Rad etish", callback_data=f"couple:no:{u.id}:{target.id}", style="danger"),
                ]
            ]
        )
        await safe_send(
            bot,
            message.chat.id,
            f"💍 {user_link(u.id, u.full_name)} sizga juft (Para) bo'lishni taklif qildi, {user_link(target.id, target.full_name)}!",
            reply_markup=kb,
            message_thread_id=message.message_thread_id,
        )
        return

    pid = await db.get_partner(u.id)
    if pid:
        p = await db.get_user(pid)
        await message.reply(f"💍 Sizning juftingiz: <b>{esc(p['full_name'])}</b>\n<i>Ajralish uchun: /breakup</i>", parse_mode="HTML")
    else:
        await message.reply("💔 Sizda hozircha para yo'q. Birovga reply qilib <code>/couple</code> yozing!", parse_mode="HTML")


@router.message(Command("breakup"), GROUP_FILTER)
async def cmd_breakup(message: Message) -> None:
    if not message.from_user:
        return
    if await db.break_couple(message.from_user.id):
        await message.reply("💔 Juftlik bekor qilindi.")
    else:
        await message.reply("ℹ️ Sizda faol juftlik yo'q.")


@router.message(GROUP_FILTER)
async def group_chat_guard(message: Message, bot: Bot) -> None:
    """
    O'yin davomida halol o'yin nazorati:
      - Tunda yozilgan xabarlarni o'chiradi (agar mute_night yoqilgan bo'lsa)
      - Kunduzi o'lgan yoki Ma'shuqa bloklagan o'yinchilarning xabarini o'chiradi
      - `!` prefiksi ruxsat etilgan bo'lsa, o'yinda bo'lmaganlar `!` bilan yozishi mumkin
      - Shu bilan birga `/call` uchun faol a'zolarni yozib boradi.
    """
    u = message.from_user
    if not u or u.is_bot:
        return
    await db.touch_group_member(message.chat.id, u.id, u.full_name, u.username or "")

    game = manager.get_game(message.chat.id)
    if not game or game.phase in (GamePhase.LOBBY, GamePhase.ENDED):
        return

    txt = (message.text or message.caption or "").strip()
    allow_bang = bool(game.settings.get("allow_bang_chat", True))
    p = game.players.get(u.id)

    # Tunda barcha o'yinchilarga (yoki hammaga) jimjitlik
    if game.phase == GamePhase.NIGHT and game.settings.get("mute_night", True):
        if allow_bang and txt.startswith("!") and (not p or not p.alive):
            return
        await safe_delete(bot, message.chat.id, message.message_id)
        return

    # Kunduzi o'lganlar va Ma'shuqa bloklaganlar jim o'tiradi
    if p and (not p.alive or p.blocked_today):
        if allow_bang and txt.startswith("!") and not p.alive:
            return
        await safe_delete(bot, message.chat.id, message.message_id)
        return

    # Anti-Copy: botning lichkadagi maxfiy rol/tekshiruv xabarlarini guruhga nusxalab tashlashni bloklash!
    _ANTI_COPY_SIGS = (
        "sizning rolingiz:",
        "tekshiruv natijasi:",
        "kimdir sizning rolingiz bilan qattiq qiziqib ketdi",
        "intervyu natijasi:",
        "ning uyida tunda quyidagilar bo'ldi",
        "mafiya sheriklaringiz:",
    )
    tl = txt.lower()
    if any(sig in tl for sig in _ANTI_COPY_SIGS):
        await safe_delete(bot, message.chat.id, message.message_id)

# ============================================================================
# © Abdurazokov (https://t.me/incsuz)
# ============================================================================
