# ============================================================================
# Muallif / Yaratuvchi: Abdurazokov (https://t.me/incsuz)
# ============================================================================
"""Mafia Uzs Bot (@Mafia_uzsBot) — Asosiy kirish nuqtasi."""
from __future__ import annotations

__author__ = "Abdurazokov"
__source__ = "Yaratuvchi: Abdurazokov (https://t.me/incsuz)"

import asyncio
import logging
import sys

from aiogram import Bot, Dispatcher
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
from aiogram.types import BotCommand, BotCommandScopeAllGroupChats, BotCommandScopeAllPrivateChats

from config import BOT_TOKEN, PORT
from db import db
from game.manager import manager
from handlers import (
    admin_router,
    callbacks_router,
    group_router,
    private_router,
    settings_router,
)
from web import KeepAliveServer

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
)
log = logging.getLogger("mafiabot")


async def setup_bot_commands(bot: Bot) -> None:
    private_cmds = [
        BotCommand(command="start", description="🎭 Botni boshlash"),
        BotCommand(command="profile", description="👤 Shaxsiy kabinet va ON/OFF himoyalar"),
        BotCommand(command="dokon", description="🛒 Buff va himoyalar do'koni"),
        BotCommand(command="roles", description="🎭 Barcha 27 ta rol tavsifi"),
        BotCommand(command="daily", description="🎁 Kunlik bepul bonus"),
        BotCommand(command="pro", description="👑 PRO obuna darajalari"),
        BotCommand(command="name", description="🏷 PRO maxsus nik o'rnatish"),
        BotCommand(command="promo", description="🎟 Promokod kiritish"),
        BotCommand(command="leave", description="🚪 O'yindan chiqish"),
        BotCommand(command="creator", description="👨‍💻 Bot yaratuvchisi"),
        BotCommand(command="help", description="📘 Yordam va qoidalar"),
    ]
    group_cmds = [
        BotCommand(command="game", description="🎲 Yangi Mafia o'yinini boshlash"),
        BotCommand(command="go", description="⚡ O'yinni darhol boshlash"),
        BotCommand(command="extend", description="⏳ Ro'yxat vaqtini +30s cho'zish"),
        BotCommand(command="next", description="🔔 Keyingi o'yinga yozilish"),
        BotCommand(command="call", description="📣 Guruh a'zolarini o'yinga chaqirish"),
        BotCommand(command="settings", description="⚙️ Guruh sozlamalari (Admin)"),
        BotCommand(command="top", description="🏆 Eng kuchli o'yinchilar"),
        BotCommand(command="top_groups", description="🏆 Top guruhlar reytingi"),
        BotCommand(command="give", description="🎁 Guruhga 💎 olmos ulashish"),
        BotCommand(command="donate", description="💎 Guruh reytingiga olmos yuborish"),
        BotCommand(command="couple", description="💍 Juft (Para) bo'lish"),
        BotCommand(command="leave", description="🚪 O'yindan chiqish"),
        BotCommand(command="stop", description="🛑 O'yinni to'xtatish (Admin)"),
    ]
    await bot.set_my_commands(private_cmds, scope=BotCommandScopeAllPrivateChats())
    await bot.set_my_commands(group_cmds, scope=BotCommandScopeAllGroupChats())


async def main() -> None:
    if not BOT_TOKEN:
        log.error("BOT_TOKEN topilmadi! .env yoki Render Environment Variables ni tekshiring.")
        sys.exit(1)

    web_server = KeepAliveServer(
        host="0.0.0.0",
        port=PORT,
        status_provider=lambda: {
            "active_games": len(manager.active_games),
            "users": len(db._users),
            "groups": len(db._groups),
        },
    )
    web_server.start()

    await db.connect()
    bot = Bot(token=BOT_TOKEN, default=DefaultBotProperties(parse_mode=ParseMode.HTML))
    await bot.delete_webhook(drop_pending_updates=False)
    me = await bot.get_me()
    manager.set_bot_username(me.username or "")
    await setup_bot_commands(bot)
    log.info("Bot ishga tushdi: @%s (id=%s) | Yaratuvchi: Abdurazokov (https://t.me/incsuz)", me.username, me.id)

    dp = Dispatcher()
    # Routerlar tartibi muhim: callbacks va admin/settings/private oldin, group_chat_guard eng oxirida!
    dp.include_router(callbacks_router)
    dp.include_router(admin_router)
    dp.include_router(settings_router)
    dp.include_router(private_router)
    dp.include_router(group_router)

    try:
        await dp.start_polling(bot, allowed_updates=dp.resolve_used_update_types())
    finally:
        web_server.stop()
        await db.close()
        await bot.session.close()


if __name__ == "__main__":
    asyncio.run(main())

# ============================================================================
# © Abdurazokov (https://t.me/incsuz)
# ============================================================================
