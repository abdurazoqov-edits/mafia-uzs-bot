# ============================================================================
# Muallif / Yaratuvchi: Abdurazokov (https://t.me/incsuz)
# ============================================================================
"""Ruxsat, majburiy obuna, global ban va texnik rejim tekshiruvlari."""
from __future__ import annotations

__author__ = "Abdurazokov"
__source__ = "Yaratuvchi: Abdurazokov (https://t.me/incsuz)"

from aiogram import Bot
from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup

from config import CREATOR_HTML, OWNER_IDS
from db import db
from utils.tg_safe import esc, is_channel_member
from utils.ui import E, ibtn


def is_owner(user_id: int | None) -> bool:
    return bool(user_id and user_id in OWNER_IDS)


def is_admin(user_id: int | None) -> bool:
    return is_owner(user_id) or db.is_dynamic_admin(user_id)


def channel_join_url(ch: dict) -> str | None:
    if ch.get("invite_link"):
        return str(ch["invite_link"])
    if ch.get("username"):
        return f"https://t.me/{str(ch['username']).lstrip('@')}"
    return None


async def get_missing_channels(bot: Bot, user_id: int) -> list[dict]:
    if is_admin(user_id):
        return []
    if (await db.get_meta("force_sub_enabled", "1")) != "1":
        return []
    channels = await db.list_force_channels()
    missing: list[dict] = []
    for ch in channels:
        target = ch.get("chat_id") or ch.get("id")
        if not target:
            continue
        ok = await is_channel_member(bot, target, user_id)
        if not ok:
            missing.append(ch)
    return missing


async def check_access(
    bot: Bot,
    user_id: int,
    *,
    check_sub: bool = True,
    deep_link: str = "",
) -> tuple[bool, str | None, InlineKeyboardMarkup | None]:
    """Foydalanuvchining botdan foydalanish ruxsatini (ban, texnik rejim, majburiy obuna) tekshiradi."""
    if is_admin(user_id):
        return True, None, None

    if db.is_banned(user_id):
        ban = await db.get_ban(user_id)
        reason = esc(ban.get("reason") or "Admin qarori") if ban else "Admin qarori"
        return (
            False,
            f"🚫 <b>Siz botdan foydalanishdan bloklangansiz.</b>\n"
            f"📝 Sabab: <i>{reason}</i>\n\n"
            f"👨‍💻 Murojaat uchun: {CREATOR_HTML}",
            None,
        )

    if (await db.get_meta("maintenance_mode", "0")) == "1":
        return (
            False,
            f"🔧 <b>Botda texnik ishlar olib borilmoqda.</b>\n"
            f"Iltimos, birozdan so'ng qayta urinib ko'ring.\n\n"
            f"👨‍💻 Yaratuvchi: {CREATOR_HTML}",
            None,
        )

    if check_sub:
        missing = await get_missing_channels(bot, user_id)
        if missing:
            rows: list[list[InlineKeyboardButton]] = []
            for idx, ch in enumerate(missing, 1):
                url = channel_join_url(ch)
                title = ch.get("title") or f"Kanal {idx}"
                if url:
                    rows.append([ibtn(f"📢 {title}", url=url, style="primary")])
            safe_arg = (deep_link or "")[:50]
            rows.append([ibtn("✅ Obunani tekshirish", callback_data=f"sub:chk:{safe_arg}", style="success")])
            text = (
                f"{E('news')} <b>Botdan foydalanish uchun quyidagi kanal(lar)ga obuna bo'ling:</b>\n\n"
                f"<blockquote>Obuna bo'lgach, pastdagi <b>✅ Obunani tekshirish</b> tugmasini bosing.</blockquote>\n"
                f"👨‍💻 Yaratuvchi: {CREATOR_HTML}"
            )
            return False, text, InlineKeyboardMarkup(inline_keyboard=rows)

    return True, None, None

# ============================================================================
# © Abdurazokov (https://t.me/incsuz)
# ============================================================================
