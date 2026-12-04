# ============================================================================
# Muallif / Yaratuvchi: Abdurazokov (https://t.me/incsuz)
# ============================================================================
"""Shaxsiy chat (DM) buyruqlari: /start, /profile, /dokon, /roles, /daily, /pro, /name, /promo, /help, /creator."""
from __future__ import annotations

__author__ = "Abdurazokov"
__source__ = "Yaratuvchi: Abdurazokov (https://t.me/incsuz)"

from aiogram import Bot, F, Router
from aiogram.filters import Command, CommandObject, CommandStart
from aiogram.types import InlineKeyboardMarkup, Message

from config import BOT_USERNAME, CREATOR_HTML, CREATOR_NAME, CREATOR_URL, DAILY_REWARD_DOLLARS, PRO_TIERS
from db import db
from game.formatter import format_profile, format_roles_page, format_shop
from game.manager import manager
from utils.guards import check_access
from utils.tg_safe import esc, safe_send
from utils.ui import E, ibtn

router = Router(name="private")


def build_start_welcome(bot_username: str, full_name: str) -> tuple[str, InlineKeyboardMarkup]:
    bot_un = (bot_username or BOT_USERNAME).lstrip("@")
    add_url = f"https://t.me/{bot_un}?startgroup=true&admin=delete_messages+restrict_members+pin_messages"
    kb = InlineKeyboardMarkup(
        inline_keyboard=[
            [ibtn("Guruhga qo'shish (Admin)", url=add_url, style="success", icon="dice")],
            [
                ibtn("Profil", callback_data="menu:profile", style="primary", icon="profile"),
                ibtn("Do'kon", callback_data="menu:shop", style="primary", icon="dollar"),
            ],
            [
                ibtn("Rollar (27)", callback_data="menu:roles:0", icon="drama"),
                ibtn("PRO obuna", callback_data="menu:pro", style="primary", icon="crown"),
            ],
            [
                ibtn("🎁 Kunlik bonus", callback_data="menu:daily", style="success"),
                ibtn("Top guruhlar", callback_data="menu:topg", icon="groups"),
            ],
            [ibtn(f"👨‍💻 Yaratuvchi: {CREATOR_NAME}", url=CREATOR_URL)],
        ]
    )
    text = (
        f"{E('wave')} <b>Salom, {esc(full_name)}! Mafiya olamiga xush kelibsiz!</b>\n\n"
        f"{E('crown')} Men — <b>Mafia Uzs</b> botiman:\n"
        f"<blockquote>"
        f"{E('drama')} <b>27 ta noyob rol</b> (16 klassik + 11 eng mashhur UZ rol)\n"
        f"{E('shield')} <b>ON / OFF</b> rangli himoya va bufflar tizimi\n"
        f"{E('gem')} <b>PRO obuna</b>, <b>💍 Para</b>, <b>🎁 Olmos ulashish</b> va <b>🏆 Top guruhlar</b>\n"
        f"{E('fire')} Guruhga qo'shib admin qiling va <code>/game</code> yoki <code>st</code> yozing!"
        f"</blockquote>\n\n"
        f"👨‍💻 Yaratuvchi: {CREATOR_HTML}"
    )
    return text, kb


async def _guard_dm(message: Message, bot: Bot, *, deep_link: str = "") -> bool:
    u = message.from_user
    if not u:
        return False
    await db.ensure_user(u.id, full_name=u.full_name, username=u.username or "")
    ok, err_text, err_kb = await check_access(bot, u.id, check_sub=True, deep_link=deep_link)
    if not ok and err_text:
        await safe_send(bot, message.chat.id, err_text, reply_markup=err_kb)
        return False
    return True


@router.message(CommandStart(), F.chat.type == "private")
async def cmd_start_private(message: Message, command: CommandObject, bot: Bot) -> None:
    u = message.from_user
    if not u:
        return
    arg = (command.args or "").strip()
    if not await _guard_dm(message, bot, deep_link=arg):
        return

    if arg.startswith("join_"):
        parts = arg.split("_")
        if len(parts) >= 2:
            try:
                chat_id = int(parts[1])
                _, msg = await manager.join_player(bot, chat_id, u.id, u.full_name, u.username or "")
                game = manager.get_game(chat_id)
                kb = None
                if game and game.chat_link:
                    kb = InlineKeyboardMarkup(inline_keyboard=[[ibtn("👥 Guruhga o'tish", url=game.chat_link, style="primary")]])
                await safe_send(bot, message.chat.id, msg, reply_markup=kb)
                return
            except ValueError:
                pass

    bot_un = manager.bot_username or (await bot.get_me()).username or BOT_USERNAME
    text, kb = build_start_welcome(bot_un, u.full_name)
    await safe_send(bot, message.chat.id, text, reply_markup=kb)


@router.message(Command("profile"), F.chat.type == "private")
async def cmd_profile(message: Message, bot: Bot) -> None:
    u = message.from_user
    if not u or not await _guard_dm(message, bot):
        return
    user = await db.get_user(u.id)
    inv = await db.get_inventory(u.id)
    pid = await db.get_partner(u.id)
    pname = (await db.get_user(pid))["full_name"] if pid else None
    text, kb = format_profile(user, inv, pname)
    await safe_send(bot, message.chat.id, text, reply_markup=kb)


@router.message(Command("dokon", "shop"), F.chat.type == "private")
async def cmd_shop(message: Message, bot: Bot) -> None:
    u = message.from_user
    if not u or not await _guard_dm(message, bot):
        return
    user = await db.get_user(u.id)
    text, kb = format_shop(user)
    await safe_send(bot, message.chat.id, text, reply_markup=kb)


@router.message(Command("roles"), F.chat.type == "private")
async def cmd_roles(message: Message, bot: Bot) -> None:
    if not await _guard_dm(message, bot):
        return
    text, kb = format_roles_page(0)
    await safe_send(bot, message.chat.id, text, reply_markup=kb)


@router.message(Command("daily"), F.chat.type == "private")
async def cmd_daily(message: Message, bot: Bot) -> None:
    u = message.from_user
    if not u or not await _guard_dm(message, bot):
        return
    ok, wait = await db.claim_daily(u.id, DAILY_REWARD_DOLLARS)
    if ok:
        await message.answer(
            f"🎁 <b>Kunlik bonus olindi!</b>\n➕ Balansingizga <b>+{DAILY_REWARD_DOLLARS} 💵</b> qo'shildi!",
            parse_mode="HTML",
        )
    else:
        hrs = wait // 3600
        mins = (wait % 3600) // 60
        await message.answer(
            f"⏳ Kunlik bonusni allaqachon olgansiz. Keyingi bonus: <b>{hrs} soat {mins} daqiqa</b>dan keyin.",
            parse_mode="HTML",
        )


@router.message(Command("pro"), F.chat.type == "private")
async def cmd_pro(message: Message, bot: Bot) -> None:
    if not await _guard_dm(message, bot):
        return
    lines = [f"{E('crown')} <b>PRO OBUNA DARAJALARI (30 kun)</b>\n"]
    rows = []
    for tier, info in PRO_TIERS.items():
        lines.append(
            f"<blockquote>"
            f"{E(f'pro{tier}')} <b>{info['name']}</b> — <code>{info['price_diamonds']} 💎</code>\n"
            f"• Har o'yinda <b>×{info['mult']}</b> dollar mukofot\n"
            f"• <code>/name</code> orqali maxsus PRO nik (<code>{info['badge']} Ism {info['badge']}</code>)"
            f"</blockquote>"
        )
        rows.append([ibtn(f"{info['name']} ({info['price_diamonds']} 💎)", callback_data=f"pro:buy:{tier}", style="primary", icon=f"pro{tier}")])
    rows.append([ibtn("⬅️ Profilga qaytish", callback_data="menu:profile")])
    lines.append(f"\n👨‍💻 Yaratuvchi: {CREATOR_HTML}")
    await safe_send(bot, message.chat.id, "\n".join(lines), reply_markup=InlineKeyboardMarkup(inline_keyboard=rows))


@router.message(Command("name", "nickname"), F.chat.type == "private")
async def cmd_pro_name(message: Message, command: CommandObject, bot: Bot) -> None:
    u = message.from_user
    if not u or not await _guard_dm(message, bot):
        return
    user = await db.get_user(u.id)
    if user["pro_tier"] <= 0:
        await message.answer("👑 Maxsus nik o'rnatish uchun <b>/pro</b> obunasi kerak!", parse_mode="HTML")
        return
    new_name = (command.args or "").strip()
    if not new_name or len(new_name) > 28:
        await message.answer("Foydalanish: <code>/name YangiNik</code> (1–28 belgi)", parse_mode="HTML")
        return
    await db.set_pro_name(u.id, new_name)
    await message.answer(f"✅ Yangi PRO nikingiz saqlandi: <b>{esc(new_name)}</b>", parse_mode="HTML")


@router.message(Command("promo"), F.chat.type == "private")
async def cmd_promo(message: Message, command: CommandObject, bot: Bot) -> None:
    u = message.from_user
    if not u or not await _guard_dm(message, bot):
        return
    code = (command.args or "").strip()
    if not code:
        await message.answer("Foydalanish: <code>/promo KOD</code>", parse_mode="HTML")
        return
    _, msg = await db.redeem_promo(code, u.id)
    await message.answer(msg, parse_mode="HTML")


@router.message(Command("leave"), F.chat.type == "private")
async def cmd_leave_private(message: Message, bot: Bot) -> None:
    if not message.from_user:
        return
    _, msg = await manager.leave_player(bot, message.from_user.id)
    await message.answer(msg, parse_mode="HTML")


@router.message(Command("creator", "about"), F.chat.type == "private")
async def cmd_creator(message: Message, bot: Bot) -> None:
    if not await _guard_dm(message, bot):
        return
    kb = InlineKeyboardMarkup(inline_keyboard=[[ibtn(f"👨‍💻 {CREATOR_NAME}", url=CREATOR_URL, style="primary")]])
    await safe_send(
        bot,
        message.chat.id,
        f"{E('crown')} <b>Mafia Uzs (@{BOT_USERNAME})</b>\n\n"
        f"👨‍💻 Yaratuvchi: {CREATOR_HTML}\n"
        f"<i>Savol va takliflar uchun yaratuvchi profiliga o'ting.</i>",
        reply_markup=kb,
    )


@router.message(Command("help"), F.chat.type == "private")
async def cmd_help(message: Message, bot: Bot) -> None:
    if not await _guard_dm(message, bot):
        return
    await safe_send(
        bot,
        message.chat.id,
        f"{E('crown')} <b>MAFIA BOT BUYRUQLARI</b>\n\n"
        f"{E('groups')} <b>Guruhda:</b>\n"
        "<blockquote>"
        "• <code>/game</code> yoki <code>st</code> — O'yin boshlash\n"
        "• <code>/go</code> — Muddatidan oldin boshlash\n"
        "• <code>/extend</code> — Ro'yxat vaqtini +30s cho'zish\n"
        "• <code>/call</code> — Guruh a'zolarini o'yinga chaqirish\n"
        "• <code>/settings</code> — Admin sozlamalari\n"
        "• <code>/give 10</code> — Guruhga 10 💎 ulashish (🎁)\n"
        "• <code>/donate 10</code> — Guruh reytingiga 10 💎 qo'shish\n"
        "• <code>/couple</code> (reply bilan) — Juft (💍 Para) bo'lish\n"
        "• <code>/top</code> / <code>/top_groups</code> — Reytinglar"
        "</blockquote>\n"
        f"{E('profile')} <b>Shaxsiy chatda:</b>\n"
        "<blockquote>"
        "• <code>/profile</code> — Kabinet va ON/OFF himoyalar\n"
        "• <code>/dokon</code> — Buff va himoyalar do'koni\n"
        "• <code>/roles</code> — Barcha 27 ta rol tavsifi\n"
        "• <code>/daily</code> — Kunlik bepul bonus\n"
        "• <code>/pro</code> / <code>/name</code> / <code>/promo</code>"
        "</blockquote>\n\n"
        f"👨‍💻 Yaratuvchi: {CREATOR_HTML}",
    )


@router.message(F.chat.type == "private", F.text & ~F.text.startswith("/"))
async def handle_private_text(message: Message, bot: Bot) -> None:
    """Tunda o'lgan o'yinchining so'nggi so'zi YOKI tungi Mafiya jamoasi yozishmasi."""
    if not message.from_user or not message.text:
        return
    uid = message.from_user.id
    if await manager.handle_last_words(bot, uid, message.text):
        return
    if await manager.relay_mafia_chat(bot, uid, message.text):
        return

# ============================================================================
# © Abdurazokov (https://t.me/incsuz)
# ============================================================================
