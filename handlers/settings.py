# ============================================================================
# Muallif / Yaratuvchi: Abdurazokov (https://t.me/incsuz)
# ============================================================================
"""Guruh adminlari uchun interaktiv /settings sozlamalar paneli."""
from __future__ import annotations

__author__ = "Abdurazokov"
__source__ = "Yaratuvchi: Abdurazokov (https://t.me/incsuz)"

from aiogram import Bot, F, Router
from aiogram.filters import Command
from aiogram.types import CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup, Message

from config import CREATOR_HTML
from db import db
from game.roles import ROLES
from utils.tg_safe import is_chat_admin, safe_edit, safe_send
from utils.ui import E, ibtn

router = Router(name="settings")

BOOL_OPTIONS: list[tuple[str, str]] = [
    ("more_mafia", "🤵🏻 Ko'proq mafiya (1/3)"),
    ("show_roles_on_death", "👁 O'lganlar rolini ochish"),
    ("allow_commissar_kill", "🔫 Komissar otishi"),
    ("allow_first_night_kill", "🌙 1-kecha Komissar otishi"),
    ("allow_buffs", "🛡 Bufflar va do'kon"),
    ("allow_short_cmds", "⚡ Qisqa 'st / ст' buyrug'i"),
    ("allow_bang_chat", "💬 Tunda '!' xabarlar"),
    ("mute_night", "🔇 Tungi jimjitlik"),
    ("protect_content", "🔒 Anti-Copy (lichka himoyasi)"),
]

TIMER_STEPS = {
    "reg_time": [60, 90, 120, 180, 240],
    "night_time": [45, 60, 75, 90],
    "day_time": [45, 60, 75, 90, 120],
    "vote_time": [30, 45, 60],
    "max_players": [12, 18, 24, 30],
}


def build_settings_view(chat_id: int, cfg: dict) -> tuple[str, InlineKeyboardMarkup]:
    text = (
        f"{E('crown')} <b>GURUH SOZLAMALARI</b>\n"
        f"<blockquote>"
        f"👥 Maks. o'yinchilar: <b>{cfg['max_players']}</b>\n"
        f"⏳ Lobby: <b>{cfg['reg_time']}s</b> | 🌃 Tun: <b>{cfg['night_time']}s</b>\n"
        f"☀️ Kun: <b>{cfg['day_time']}s</b> | ⚖️ Ovoz: <b>{cfg['vote_time']}s</b>\n"
        f"🎭 O'chirilgan rollar: <b>{len(cfg.get('disabled_roles') or [])}</b> ta"
        f"</blockquote>\n"
        f"👨‍💻 Yaratuvchi: {CREATOR_HTML}"
    )
    rows: list[list[InlineKeyboardButton]] = [
        [
            ibtn(f"👥 Max: {cfg['max_players']}", callback_data=f"cfg:cyc:{chat_id}:max_players", style="primary"),
            ibtn(f"⏳ Lobby: {cfg['reg_time']}s", callback_data=f"cfg:cyc:{chat_id}:reg_time", style="primary"),
        ],
        [
            ibtn(f"🌃 Tun: {cfg['night_time']}s", callback_data=f"cfg:cyc:{chat_id}:night_time"),
            ibtn(f"☀️ Kun: {cfg['day_time']}s", callback_data=f"cfg:cyc:{chat_id}:day_time"),
            ibtn(f"⚖️ Ovoz: {cfg['vote_time']}s", callback_data=f"cfg:cyc:{chat_id}:vote_time"),
        ],
    ]
    for key, label in BOOL_OPTIONS:
        val = bool(cfg.get(key, False))
        rows.append([ibtn(f"{'✅' if val else '❌'} {label}", callback_data=f"cfg:tog:{chat_id}:{key}", style="success" if val else "danger")])
    rows.append([ibtn("Rollar sozlamasi", callback_data=f"cfg:roles:{chat_id}:0", style="primary", icon="drama")])
    return text, InlineKeyboardMarkup(inline_keyboard=rows)


def build_roles_toggle_view(chat_id: int, cfg: dict, page: int = 0) -> tuple[str, InlineKeyboardMarkup]:
    disabled = set(cfg.get("disabled_roles") or [])
    keys = [k for k in ROLES if k not in ("tinch", "don")]
    per = 12
    total_p = max(1, (len(keys) + per - 1) // per)
    page = max(0, min(page, total_p - 1))
    chunk = keys[page * per : (page + 1) * per]

    rows: list[list[InlineKeyboardButton]] = []
    buf: list[InlineKeyboardButton] = []
    for rk in chunk:
        r = ROLES[rk]
        on = rk not in disabled
        buf.append(ibtn(f"{'✅' if on else '❌'} {r.label}", callback_data=f"cfg:rtog:{chat_id}:{rk}:{page}", style="success" if on else "danger"))
        if len(buf) == 2:
            rows.append(buf)
            buf = []
    if buf:
        rows.append(buf)

    nav = []
    if page > 0:
        nav.append(ibtn("⬅️", callback_data=f"cfg:roles:{chat_id}:{page - 1}", style="primary"))
    nav.append(ibtn(f"{page + 1}/{total_p}", callback_data="noop"))
    if page < total_p - 1:
        nav.append(ibtn("➡️", callback_data=f"cfg:roles:{chat_id}:{page + 1}", style="primary"))
    rows.append(nav)
    rows.append([ibtn("⬅️ Sozlamalarga qaytish", callback_data=f"cfg:main:{chat_id}")])
    return f"{E('drama')} <b>ROLLARNI YOQISH / O'CHIRISH</b>\n<i>Yashil = yoqilgan, Qizil = o'chirilgan:</i>", InlineKeyboardMarkup(inline_keyboard=rows)


@router.message(Command("settings"), F.chat.type.in_({"group", "supergroup"}))
async def cmd_settings(message: Message, bot: Bot) -> None:
    if not message.from_user:
        return
    if not await is_chat_admin(bot, message.chat.id, message.from_user.id):
        await message.reply("⚠️ Sozlamalarni faqat guruh administratorlari o'zgartira oladi.")
        return
    grp = await db.ensure_group(message.chat.id, message.chat.title or "", message.chat.username or "")
    text, kb = build_settings_view(message.chat.id, grp["settings"])
    await safe_send(bot, message.chat.id, text, reply_markup=kb, message_thread_id=message.message_thread_id)


@router.callback_query(F.data.startswith("cfg:"))
async def cb_settings(cq: CallbackQuery, bot: Bot) -> None:
    parts = (cq.data or "").split(":")
    if len(parts) < 3:
        await cq.answer()
        return
    action = parts[1]
    try:
        chat_id = int(parts[2])
    except ValueError:
        await cq.answer()
        return
    if not await is_chat_admin(bot, chat_id, cq.from_user.id):
        await cq.answer("⚠️ Faqat guruh adminlari o'zgartira oladi!", show_alert=True)
        return

    grp = await db.get_group(chat_id)
    cfg = grp["settings"]

    if action == "main":
        text, kb = build_settings_view(chat_id, cfg)
    elif action == "tog":
        key = parts[3]
        cfg = await db.update_group_settings(chat_id, {key: not bool(cfg.get(key, False))})
        text, kb = build_settings_view(chat_id, cfg)
    elif action == "cyc":
        key = parts[3]
        steps = TIMER_STEPS.get(key, [30, 45, 60])
        cur = cfg.get(key, steps[0])
        nxt = steps[(steps.index(cur) + 1) % len(steps)] if cur in steps else steps[0]
        cfg = await db.update_group_settings(chat_id, {key: nxt})
        text, kb = build_settings_view(chat_id, cfg)
    elif action == "roles":
        page = int(parts[3])
        text, kb = build_roles_toggle_view(chat_id, cfg, page)
    elif action == "rtog":
        rk, page = parts[3], int(parts[4])
        disabled = set(cfg.get("disabled_roles") or [])
        if rk in disabled:
            disabled.remove(rk)
        else:
            disabled.add(rk)
        cfg = await db.update_group_settings(chat_id, {"disabled_roles": sorted(disabled)})
        text, kb = build_roles_toggle_view(chat_id, cfg, page)
    else:
        await cq.answer()
        return

    if cq.message:
        await safe_edit(bot, cq.message.chat.id, cq.message.message_id, text, reply_markup=kb)
    await cq.answer("Saqlandi ✅")

# ============================================================================
# © Abdurazokov (https://t.me/incsuz)
# ============================================================================
