# ============================================================================
# Muallif / Yaratuvchi: Abdurazokov (https://t.me/incsuz)
# ============================================================================
"""FloodWait-xavfsiz Telegram API chaqiruvlari va HTML formatlash yordamchilari."""
from __future__ import annotations

__author__ = "Abdurazokov"
__source__ = "Yaratuvchi: Abdurazokov (https://t.me/incsuz)"

import asyncio
import html
import logging
import re
import unicodedata
from pathlib import Path
from typing import Any

from aiogram import Bot
from aiogram.exceptions import (
    TelegramBadRequest,
    TelegramForbiddenError,
    TelegramRetryAfter,
)
from aiogram.types import ChatPermissions, FSInputFile, InlineKeyboardMarkup, Message
from utils.ui import strip_button_icons

log = logging.getLogger("mafiabot.tg")

# Ko'rinmas spam-bo'shliqlar (Hangul Filler, Braille Blank, Zero-Width va h.k.)
_INVISIBLE_RE = re.compile(r"[\u115f\u1160\u200b-\u200f\u202a-\u202e\u2060-\u206f\u2800\u3164\ufeff\uffa0]+")
_MULTI_SPACE_RE = re.compile(r"\s{2,}")


def clean_display_name(name: str, fallback: str = "O'yinchi", max_len: int = 36) -> str:
    """Foydalanuvchi ismidagi ko'rinmas bo'shliqlar va Zalgo/diakritik spamni tozalaydi."""
    cleaned = _INVISIBLE_RE.sub("", name or "")
    # Zalgo / haddan tashqari combining marklar (3+ dan ortiq bo'lsa) olib tashlanadi
    if sum(1 for ch in cleaned if unicodedata.category(ch) in ("Mn", "Me")) > 3:
        cleaned = "".join(ch for ch in cleaned if unicodedata.category(ch) not in ("Mn", "Me"))
    cleaned = _MULTI_SPACE_RE.sub(" ", cleaned).strip()
    return cleaned[:max_len].strip() or fallback


def esc(text: Any) -> str:
    return html.escape(str(text if text is not None else ""))


def user_link(user_id: int, display_name: str) -> str:
    return f'<a href="tg://user?id={user_id}">{esc(clean_display_name(display_name))}</a>'


async def safe_send(
    bot: Bot,
    chat_id: int,
    text: str,
    reply_markup: InlineKeyboardMarkup | None = None,
    message_thread_id: int | None = None,
    protect_content: bool = False,
    disable_web_page_preview: bool = True,
    retries: int = 2,
) -> Message | None:
    kwargs: dict[str, Any] = {
        "chat_id": chat_id,
        "text": text,
        "parse_mode": "HTML",
        "reply_markup": reply_markup,
        "protect_content": protect_content,
        "disable_web_page_preview": disable_web_page_preview,
    }
    if message_thread_id:
        kwargs["message_thread_id"] = message_thread_id

    for attempt in range(retries + 1):
        try:
            return await bot.send_message(**kwargs)
        except TelegramRetryAfter as e:
            wait = min(float(e.retry_after) + 0.5, 15.0)
            log.warning("FloodWait send_message (%s): %.1fs", chat_id, wait)
            await asyncio.sleep(wait)
        except TelegramBadRequest as e:
            if reply_markup and "custom_emoji" in str(e).lower():
                kwargs["reply_markup"] = strip_button_icons(reply_markup)
                try:
                    return await bot.send_message(**kwargs)
                except Exception:
                    return None
            log.debug("send_message skip (%s): %s", chat_id, e)
            return None
        except TelegramForbiddenError as e:
            log.debug("send_message skip (%s): %s", chat_id, e)
            return None
        except Exception as e:
            if attempt >= retries:
                log.warning("send_message error (%s): %s", chat_id, e)
                return None
            await asyncio.sleep(0.6)
    return None


async def safe_send_animation(
    bot: Bot,
    chat_id: int,
    media_path: Path,
    cached_file_id: str | None,
    caption: str,
    reply_markup: InlineKeyboardMarkup | None = None,
    message_thread_id: int | None = None,
) -> tuple[Message | None, str | None]:
    """GIF/MP4 yuboradi; birinchi marta yuklanganda file_id ni qaytaradi."""
    kwargs: dict[str, Any] = {
        "chat_id": chat_id,
        "caption": caption,
        "parse_mode": "HTML",
        "reply_markup": reply_markup,
    }
    if message_thread_id:
        kwargs["message_thread_id"] = message_thread_id

    source: Any = cached_file_id if cached_file_id else (FSInputFile(media_path) if media_path.is_file() else None)
    if source is None:
        msg = await safe_send(bot, chat_id, caption, reply_markup=reply_markup, message_thread_id=message_thread_id)
        return msg, cached_file_id

    try:
        msg = await bot.send_animation(animation=source, **kwargs)
        new_fid = None
        if msg.animation:
            new_fid = msg.animation.file_id
        elif msg.document:
            new_fid = msg.document.file_id
        return msg, new_fid or cached_file_id
    except TelegramRetryAfter as e:
        await asyncio.sleep(min(float(e.retry_after) + 0.5, 12.0))
        try:
            msg = await bot.send_animation(animation=source, **kwargs)
            new_fid = msg.animation.file_id if msg.animation else cached_file_id
            return msg, new_fid
        except Exception:
            pass
    except TelegramBadRequest as e:
        if reply_markup is not None and "custom_emoji" in str(e).lower():
            try:
                kwargs["reply_markup"] = strip_button_icons(reply_markup)
                msg = await bot.send_animation(animation=source, **kwargs)
                new_fid = (
                    msg.animation.file_id if msg.animation
                    else (msg.document.file_id if msg.document else cached_file_id)
                )
                return msg, new_fid
            except Exception:
                pass
        log.debug("send_animation bad request (%s): %s", chat_id, e)
        if cached_file_id and media_path.is_file():
            try:
                msg = await bot.send_animation(animation=FSInputFile(media_path), **kwargs)
                new_fid = msg.animation.file_id if msg.animation else None
                return msg, new_fid
            except Exception:
                pass
    except Exception as e:
        log.debug("send_animation fallback (%s): %s", chat_id, e)
        if cached_file_id and media_path.is_file():
            try:
                msg = await bot.send_animation(animation=FSInputFile(media_path), **kwargs)
                new_fid = msg.animation.file_id if msg.animation else None
                return msg, new_fid
            except Exception:
                pass
    msg = await safe_send(bot, chat_id, caption, reply_markup=reply_markup, message_thread_id=message_thread_id)
    return msg, cached_file_id


async def safe_edit(
    bot: Bot,
    chat_id: int,
    message_id: int,
    text: str,
    reply_markup: InlineKeyboardMarkup | None = None,
) -> bool:
    try:
        await bot.edit_message_text(
            chat_id=chat_id,
            message_id=message_id,
            text=text,
            parse_mode="HTML",
            reply_markup=reply_markup,
            disable_web_page_preview=True,
        )
        return True
    except TelegramRetryAfter as e:
        await asyncio.sleep(min(float(e.retry_after) + 0.5, 10.0))
        try:
            await bot.edit_message_text(
                chat_id=chat_id,
                message_id=message_id,
                text=text,
                parse_mode="HTML",
                reply_markup=reply_markup,
                disable_web_page_preview=True,
            )
            return True
        except Exception:
            return False
    except TelegramBadRequest as e:
        if "message is not modified" in str(e).lower():
            return True
        if reply_markup and "custom_emoji" in str(e).lower():
            try:
                await bot.edit_message_text(
                    chat_id=chat_id,
                    message_id=message_id,
                    text=text,
                    parse_mode="HTML",
                    reply_markup=strip_button_icons(reply_markup),
                    disable_web_page_preview=True,
                )
                return True
            except Exception:
                return False
        return False
    except Exception:
        return False


async def safe_edit_markup(
    bot: Bot,
    chat_id: int,
    message_id: int,
    reply_markup: InlineKeyboardMarkup | None = None,
) -> bool:
    try:
        await bot.edit_message_reply_markup(
            chat_id=chat_id,
            message_id=message_id,
            reply_markup=reply_markup,
        )
        return True
    except TelegramBadRequest as e:
        if reply_markup and "custom_emoji" in str(e).lower():
            try:
                await bot.edit_message_reply_markup(
                    chat_id=chat_id,
                    message_id=message_id,
                    reply_markup=strip_button_icons(reply_markup),
                )
                return True
            except Exception:
                return False
        return False
    except Exception:
        return False


async def safe_delete(bot: Bot, chat_id: int, message_id: int) -> None:
    try:
        await bot.delete_message(chat_id=chat_id, message_id=message_id)
    except Exception:
        pass


async def safe_pin(bot: Bot, chat_id: int, message_id: int) -> None:
    try:
        await bot.pin_chat_message(chat_id=chat_id, message_id=message_id, disable_notification=True)
    except Exception:
        pass


async def safe_unpin(bot: Bot, chat_id: int, message_id: int) -> None:
    try:
        await bot.unpin_chat_message(chat_id=chat_id, message_id=message_id)
    except Exception:
        pass


async def is_chat_admin(bot: Bot, chat_id: int, user_id: int) -> bool:
    try:
        member = await bot.get_chat_member(chat_id, user_id)
        return member.status in ("creator", "administrator")
    except Exception:
        return False


async def check_bot_admin_rights(bot: Bot, chat_id: int) -> tuple[bool, str]:
    try:
        me = await bot.get_me()
        m = await bot.get_chat_member(chat_id, me.id)
        if m.status != "administrator":
            return False, "Bot guruhda <b>administrator</b> emas! Iltimos, botga admin huquqini bering."
        missing = []
        if not getattr(m, "can_delete_messages", False):
            missing.append("xabarlarni o'chirish")
        if missing:
            return False, f"Botga quyidagi admin huquqi yetishmayapti: <b>{', '.join(missing)}</b>."
        return True, ""
    except Exception as e:
        return False, f"Guruh huquqlarini tekshirib bo'lmadi: {esc(e)}"


async def is_channel_member(bot: Bot, channel: str | int, user_id: int) -> bool:
    if not channel:
        return False
    target: str | int = channel
    if isinstance(channel, str):
        c = channel.strip()
        if c.lstrip("-").isdigit():
            target = int(c)
        else:
            target = c if c.startswith("@") else f"@{c}"
    try:
        m = await bot.get_chat_member(target, user_id)
        if m.status == "restricted":
            return bool(getattr(m, "is_member", True))
        return m.status in ("creator", "administrator", "member")
    except Exception:
        return False


async def safe_set_chat_mute(bot: Bot, chat_id: int, muted: bool) -> None:
    """Ixtiyoriy guruhni umumiy mute/unmute qilish o'rniga xabar o'chirish xavfsizroq,
    lekin admin sozlamasida kerak bo'lsa ishlatish mumkin."""
    try:
        perms = ChatPermissions(can_send_messages=not muted)
        await bot.set_chat_permissions(chat_id=chat_id, permissions=perms)
    except Exception:
        pass

# ============================================================================
# © Abdurazokov (https://t.me/incsuz)
# ============================================================================
