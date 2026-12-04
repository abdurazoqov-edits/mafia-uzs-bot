# ============================================================================
# Muallif / Yaratuvchi: Abdurazokov (https://t.me/incsuz)
# ============================================================================
"""Barcha inline tugma (CallbackQuery) handlerlari: o'yin yurishlari, ovozlar, profil, do'kon, PRO, sovg'alar."""
from __future__ import annotations

__author__ = "Abdurazokov"
__source__ = "Yaratuvchi: Abdurazokov (https://t.me/incsuz)"

import time

from aiogram import Bot, F, Router
from aiogram.types import CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup

from config import BOT_USERNAME, CREATOR_HTML, DAILY_REWARD_DOLLARS, PRO_TIERS, SHOP_ITEMS
from db import db
from game.formatter import (
    build_target_kb,
    format_profile,
    format_role_shop_page,
    format_roles_page,
    format_shop,
)
from game.manager import manager
from game.models import GamePhase
from game.roles import ROLES
from utils.guards import check_access
from utils.tg_safe import clean_display_name, esc, is_chat_admin, safe_edit, safe_edit_markup, safe_send, user_link
from utils.ui import E, ibtn

router = Router(name="callbacks")

ROLE_TO_NIGHT_ACTION: dict[str, str] = {
    "don": "kill",
    "mafia": "kill",
    "manyak": "kill",
    "yollanma": "kill",
    "afsungar": "kill",
    "doktor": "heal",
    "mashuqa": "block",
    "tansoqchi": "guard",
    "advokat": "defend",
    "daydi": "visit",
    "sotqin": "check",
    "jurnalist": "compare",
    "vositachi": "swap",
    "aferist": "spoof",
    "rais": "gift",
    "gazabkor": "mark",
}


@router.callback_query(F.data == "noop")
async def cb_noop(cq: CallbackQuery) -> None:
    await cq.answer()


@router.callback_query(F.data.startswith("sub:chk:"))
async def cb_check_subscription(cq: CallbackQuery, bot: Bot) -> None:
    u = cq.from_user
    deep_link = (cq.data or "")[len("sub:chk:") :].strip()
    await db.ensure_user(u.id, u.full_name, u.username or "")
    ok, err_text, err_kb = await check_access(bot, u.id, check_sub=True, deep_link=deep_link)
    if not ok:
        if err_kb and cq.message:
            await safe_edit(bot, cq.message.chat.id, cq.message.message_id, err_text or "", reply_markup=err_kb)
        await cq.answer("❌ Hali barcha kanallarga obuna bo'lmadingiz!", show_alert=True)
        return

    await cq.answer("✅ Obuna tasdiqlandi!")
    if deep_link.startswith("join_"):
        parts = deep_link.split("_")
        if len(parts) >= 2:
            try:
                chat_id = int(parts[1])
                _, msg = await manager.join_player(bot, chat_id, u.id, u.full_name, u.username or "")
                game = manager.get_game(chat_id)
                kb = (
                    InlineKeyboardMarkup(inline_keyboard=[[ibtn("👥 Guruhga o'tish", url=game.chat_link, style="primary")]])
                    if game and game.chat_link
                    else None
                )
                if cq.message:
                    await safe_edit(bot, cq.message.chat.id, cq.message.message_id, msg, reply_markup=kb)
                else:
                    await safe_send(bot, u.id, msg, reply_markup=kb)
                return
            except ValueError:
                pass

    from handlers.private import build_start_welcome

    bot_un = manager.bot_username or (await bot.get_me()).username or BOT_USERNAME
    text, kb = build_start_welcome(bot_un, u.full_name)
    if cq.message:
        await safe_edit(bot, cq.message.chat.id, cq.message.message_id, text, reply_markup=kb)
    else:
        await safe_send(bot, u.id, text, reply_markup=kb)


# ── Lobby inline tugmalari (⚡ Boshlash / ➕ +30s) ────────────────────────────
@router.callback_query(F.data.startswith("lobby:"))
async def cb_lobby(cq: CallbackQuery, bot: Bot) -> None:
    parts = (cq.data or "").split(":")
    if len(parts) != 3:
        await cq.answer()
        return
    action = parts[1]
    try:
        chat_id = int(parts[2])
    except ValueError:
        await cq.answer()
        return
    game = manager.get_game(chat_id)
    if not game or game.phase != GamePhase.LOBBY:
        await cq.answer("Ro'yxatdan o'tish allaqachon tugagan.", show_alert=True)
        return
    uid = cq.from_user.id
    is_adm = await is_chat_admin(bot, chat_id, uid)
    if action == "go":
        if uid != game.creator_id and not is_adm:
            await cq.answer("Faqat o'yinni ochgan odam yoki admin bosa oladi!", show_alert=True)
            return
        if len(game.players) < 4:
            await cq.answer("Kamida 4 ta o'yinchi kerak!", show_alert=True)
            return
        manager.force_start(chat_id)
        await cq.answer("⚡ O'yin boshlanmoqda!")
    elif action == "ext":
        if not is_adm and uid != game.creator_id:
            await cq.answer("Faqat admin yoki o'yin yaratuvchisi cho'za oladi!", show_alert=True)
            return
        rem = manager.extend_lobby(chat_id, 30)
        await cq.answer(f"⏳ +30 soniya qo'shildi (qoldi: {rem}s)")


# ── Komissar 1-qadam: 🔍 Tekshirish yoki 🔫 Otish ────────────────────────────
@router.callback_query(F.data.startswith("kom:"))
async def cb_commissar_mode(cq: CallbackQuery, bot: Bot) -> None:
    parts = (cq.data or "").split(":")
    if len(parts) != 4:
        await cq.answer()
        return
    try:
        game_id, mode, rnd = int(parts[1]), parts[2], int(parts[3])
    except ValueError:
        await cq.answer()
        return
    game = manager.get_game_by_id(game_id)
    if not game or game.phase != GamePhase.NIGHT or game.day_num != rnd:
        if cq.message:
            await safe_edit_markup(bot, cq.message.chat.id, cq.message.message_id, None)
        await cq.answer("⏳ Bu tun allaqachon tugagan.", show_alert=True)
        return
    uid = cq.from_user.id
    p = game.players.get(uid)
    if not p or not p.alive or p.role != "komissar":
        await cq.answer("❌ Ruxsat yo'q.", show_alert=True)
        return
    if uid in game.night_actions:
        await cq.answer("⚠️ Siz bu kecha allaqachon yurish qildingiz.", show_alert=True)
        return
    if mode not in ("check", "kill"):
        await cq.answer()
        return
    if mode == "kill":
        allow_kill = bool(game.settings.get("allow_commissar_kill", True))
        if game.day_num == 1 and not bool(game.settings.get("allow_first_night_kill", True)):
            allow_kill = False
        if not allow_kill:
            await cq.answer("❌ Bu kecha otish ruxsat etilmagan!", show_alert=True)
            return
    game.pending_commissar_mode[uid] = mode
    kb = build_target_kb(game, uid, "night", include_self=False, allow_skip=True)
    prompt = "🔍 <b>Kimni tekshirasiz?</b>" if mode == "check" else "🔫 <b>Kimni otasiz?</b>"
    if cq.message:
        await safe_edit(bot, cq.message.chat.id, cq.message.message_id, prompt, reply_markup=kb)
    await cq.answer()


# ── Tungi harakat, Kunduzgi ovoz, Kamikadze/Afsungar qasosi: a:<gid>:<tid>:<tag>:<rnd> ──
@router.callback_query(F.data.startswith("a:"))
async def cb_game_action(cq: CallbackQuery, bot: Bot) -> None:
    parts = (cq.data or "").split(":")
    if len(parts) != 5:
        await cq.answer()
        return
    try:
        game_id, target_id, tag, rnd = int(parts[1]), int(parts[2]), parts[3], int(parts[4])
    except ValueError:
        await cq.answer()
        return
    game = manager.get_game_by_id(game_id)
    if not game:
        if cq.message:
            await safe_edit_markup(bot, cq.message.chat.id, cq.message.message_id, None)
        await cq.answer("⏳ O'yin allaqachon tugagan.", show_alert=True)
        return

    uid = cq.from_user.id
    grp_btn = InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="👥 Guruhga o'tish", url=game.chat_link)]]) if game.chat_link else None

    # 1. Kamikadze / Afsungar osilgandagi qasos tanlovi
    if tag == "rev":
        if game.pending_revenge_actor != uid:
            await cq.answer("❌ Bu tanlov sizga tegishli emas.", show_alert=True)
            return
        tp = game.players.get(target_id)
        if not tp or not tp.alive:
            await cq.answer("❌ Bu o'yinchi allaqachon o'lgan.", show_alert=True)
            return
        game.pending_revenge_target = target_id
        game.phase_event.set()
        if cq.message:
            await safe_edit(bot, cq.message.chat.id, cq.message.message_id, f"💣 Siz <b>{esc(tp.display_name)}</b> ni o'zingiz bilan olib ketishga qaror qildingiz!", reply_markup=grp_btn)
        await cq.answer("Tanlandi!")
        return

    # 2. Kunduzgi ovoz berish
    if tag == "vote":
        if game.phase != GamePhase.VOTE or game.day_num != rnd:
            if cq.message:
                await safe_edit_markup(bot, cq.message.chat.id, cq.message.message_id, None)
            await cq.answer("⏳ Ovoz berish vaqti tugagan.", show_alert=True)
            return
        ok, reply = await manager.record_day_vote(bot, game, uid, target_id if target_id > 0 else None)
        if ok and cq.message:
            await safe_edit(bot, cq.message.chat.id, cq.message.message_id, reply, reply_markup=grp_btn)
        await cq.answer("Qabul qilindi!" if ok else reply, show_alert=not ok)
        return

    # 3. Tungi harakat
    if tag == "night":
        if game.phase != GamePhase.NIGHT or game.day_num != rnd:
            if cq.message:
                await safe_edit_markup(bot, cq.message.chat.id, cq.message.message_id, None)
            await cq.answer("⏳ Bu tun allaqachon tugagan.", show_alert=True)
            return
        actor = game.players.get(uid)
        if not actor or not actor.alive:
            await cq.answer("❌ Siz tirik emassiz.", show_alert=True)
            return

        if target_id == 0:
            ok, reply = await manager.record_night_action(bot, game, uid, "skip", None)
            if ok and cq.message:
                await safe_edit(bot, cq.message.chat.id, cq.message.message_id, reply, reply_markup=grp_btn)
            await cq.answer("O'tkazib yuborildi")
            return

        rdef = ROLES[actor.role]

        # Jurnalist va Vositachi 2 ta o'yinchi tanlaydi
        if rdef.two_targets:
            first = game.pending_first_target.get(uid)
            if first is None:
                game.pending_first_target[uid] = target_id
                t1 = game.players.get(target_id)
                t1_name = t1.display_name if t1 else str(target_id)
                kb = build_target_kb(game, uid, "night", include_self=False, exclude_ids={target_id}, allow_skip=True)
                if cq.message:
                    await safe_edit(
                        bot, cq.message.chat.id, cq.message.message_id,
                        f"1-o'yinchi: <b>{esc(t1_name)}</b>\nEndi <b>2-o'yinchini</b> tanlang:",
                        reply_markup=kb,
                    )
                await cq.answer("Endi 2-o'yinchini tanlang")
                return
            if target_id == first:
                await cq.answer("⚠️ 2 ta har xil o'yinchini tanlang!", show_alert=True)
                return
            action = ROLE_TO_NIGHT_ACTION.get(actor.role, "compare")
            ok, reply = await manager.record_night_action(bot, game, uid, action, first, target_id)
            if ok and cq.message:
                await safe_edit(bot, cq.message.chat.id, cq.message.message_id, reply, reply_markup=grp_btn)
            await cq.answer("Qabul qilindi!" if ok else reply, show_alert=not ok)
            return

        # Komissar (check vs kill)
        if actor.role == "komissar":
            action = game.pending_commissar_mode.get(uid, "check")
        elif actor.role == "gazabkor" and target_id == uid:
            action = "explode"
        else:
            action = ROLE_TO_NIGHT_ACTION.get(actor.role, "kill")

        ok, reply = await manager.record_night_action(bot, game, uid, action, target_id)
        if ok and cq.message:
            await safe_edit(bot, cq.message.chat.id, cq.message.message_id, reply, reply_markup=grp_btn)
        await cq.answer("Qabul qilindi!" if ok else reply, show_alert=not ok)


# ── Guruhda 👍 / 👎 osishni tasdiqlash ──────────────────────────────────────
@router.callback_query(F.data.startswith(("like:", "dislike:")))
async def cb_confirm_lynch(cq: CallbackQuery, bot: Bot) -> None:
    parts = (cq.data or "").split(":")
    if len(parts) != 3:
        await cq.answer()
        return
    vote_yes = parts[0] == "like"
    try:
        game_id = int(parts[1])
    except ValueError:
        await cq.answer()
        return
    game = manager.get_game_by_id(game_id)
    if not game:
        await cq.answer("O'yin tugagan.", show_alert=True)
        return
    ok, msg = await manager.record_confirm_vote(bot, game, cq.from_user.id, vote_yes)
    await cq.answer(msg, show_alert=not ok)


@router.callback_query(F.data.startswith("inv:tog:"))
async def cb_toggle_inv(cq: CallbackQuery, bot: Bot) -> None:
    key = (cq.data or "").split(":")[2]
    if key not in SHOP_ITEMS:
        await cq.answer()
        return
    uid = cq.from_user.id
    ok_acc, err_txt, err_kb = await check_access(bot, uid, check_sub=True)
    if not ok_acc:
        if cq.message and err_txt:
            await safe_edit(bot, cq.message.chat.id, cq.message.message_id, err_txt, reply_markup=err_kb)
        await cq.answer("⚠️ Avval shartlarni bajaring.", show_alert=True)
        return
    val = await db.toggle_item(uid, key)
    user = await db.get_user(uid)
    inv = await db.get_inventory(uid)
    pid = await db.get_partner(uid)
    pname = (await db.get_user(pid))["full_name"] if pid else None
    text, kb = format_profile(user, inv, pname)
    if cq.message:
        await safe_edit(bot, cq.message.chat.id, cq.message.message_id, text, reply_markup=kb)
    await cq.answer(f"{SHOP_ITEMS[key].emoji} {SHOP_ITEMS[key].name}: {'🟢 YOQILDI' if val else '🔴 O‘CHIRILDI'}")


@router.callback_query(F.data.startswith("shop:buy:"))
async def cb_shop_buy(cq: CallbackQuery, bot: Bot) -> None:
    key = (cq.data or "").split(":")[2]
    item = SHOP_ITEMS.get(key)
    if not item:
        await cq.answer()
        return
    uid = cq.from_user.id
    await db.ensure_user(uid, cq.from_user.full_name, cq.from_user.username or "")
    ok_acc, err_txt, err_kb = await check_access(bot, uid, check_sub=True)
    if not ok_acc:
        if cq.message and err_txt:
            await safe_edit(bot, cq.message.chat.id, cq.message.message_id, err_txt, reply_markup=err_kb)
        await cq.answer("⚠️ Avval obuna/ruxsatni tasdiqlang.", show_alert=True)
        return
    if item.currency == "dollar":
        if not await db.deduct_balance(uid, dollars=item.price):
            await cq.answer(f"❌ Yetarli dollar yo'q! Kerak: {item.price} 💵", show_alert=True)
            return
    else:
        if not await db.deduct_balance(uid, diamonds=item.price):
            await cq.answer(f"❌ Yetarli olmos yo'q! Kerak: {item.price} 💎", show_alert=True)
            return

    if key == "reset_stats":
        await db.reset_stats(uid)
        await cq.answer("♻️ Statistikangiz 0 ga tiklandi!", show_alert=True)
    else:
        await db.add_item(uid, key, 1)
        await cq.answer(f"✅ {item.emoji} {item.name} sotib olindi!", show_alert=True)

    user = await db.get_user(uid)
    text, kb = format_shop(user)
    if cq.message:
        await safe_edit(bot, cq.message.chat.id, cq.message.message_id, text, reply_markup=kb)


@router.callback_query(F.data.startswith("shop:pickrole:"))
async def cb_shop_pickrole(cq: CallbackQuery, bot: Bot) -> None:
    try:
        page = int((cq.data or "").split(":")[2])
    except (IndexError, ValueError):
        page = 0
    text, kb = format_role_shop_page(page)
    if cq.message:
        await safe_edit(bot, cq.message.chat.id, cq.message.message_id, text, reply_markup=kb)
    await cq.answer()


@router.callback_query(F.data.startswith("shop:setrole:"))
async def cb_shop_setrole(cq: CallbackQuery, bot: Bot) -> None:
    parts = (cq.data or "").split(":")
    rk = parts[2] if len(parts) > 2 else ""
    rdef = ROLES.get(rk)
    if not rdef or rk == "tinch":
        await cq.answer()
        return
    uid = cq.from_user.id
    user = await db.ensure_user(uid, cq.from_user.full_name, cq.from_user.username or "")
    ok_acc, err_txt, err_kb = await check_access(bot, uid, check_sub=True)
    if not ok_acc:
        if cq.message and err_txt:
            await safe_edit(bot, cq.message.chat.id, cq.message.message_id, err_txt, reply_markup=err_kb)
        await cq.answer("⚠️ Avval obuna/ruxsatni tasdiqlang.", show_alert=True)
        return
    if user.get("next_role") == rk:
        await cq.answer(f"ℹ️ Sizda allaqachon {rdef.label} tanlangan!", show_alert=True)
        return
    if not await db.deduct_balance(uid, diamonds=2):
        await cq.answer("❌ Yetarli olmos yo'q! Kerak: 2 💎", show_alert=True)
        return
    await db.set_next_role(uid, rk)
    await cq.answer(f"✅ Keyingi o'yin uchun rolingiz: {rdef.label}!", show_alert=True)
    user = await db.get_user(uid)
    inv = await db.get_inventory(uid)
    pid = await db.get_partner(uid)
    pname = (await db.get_user(pid))["full_name"] if pid else None
    text, kb = format_profile(user, inv, pname)
    if cq.message:
        await safe_edit(bot, cq.message.chat.id, cq.message.message_id, text, reply_markup=kb)


# ── PRO obuna xaridi ──────────────────────────────────────────────────────────
@router.callback_query(F.data.startswith("pro:buy:"))
async def cb_pro_buy(cq: CallbackQuery, bot: Bot) -> None:
    try:
        tier = int((cq.data or "").split(":")[2])
    except (IndexError, ValueError):
        await cq.answer()
        return
    info = PRO_TIERS.get(tier)
    if not info:
        await cq.answer()
        return
    uid = cq.from_user.id
    await db.ensure_user(uid, cq.from_user.full_name, cq.from_user.username or "")
    ok_acc, err_txt, err_kb = await check_access(bot, uid, check_sub=True)
    if not ok_acc:
        if cq.message and err_txt:
            await safe_edit(bot, cq.message.chat.id, cq.message.message_id, err_txt, reply_markup=err_kb)
        await cq.answer("⚠️ Avval obuna/ruxsatni tasdiqlang.", show_alert=True)
        return
    if not await db.deduct_balance(uid, diamonds=info["price_diamonds"]):
        await cq.answer(f"❌ Yetarli olmos yo'q! Kerak: {info['price_diamonds']} 💎", show_alert=True)
        return
    await db.set_pro(uid, tier, info["days"])
    await cq.answer(f"👑 Tabriklaymiz! {info['name']} ({info['days']} kun) faollashtirildi!", show_alert=True)


@router.callback_query(F.data.startswith("menu:"))
async def cb_menu(cq: CallbackQuery, bot: Bot) -> None:
    parts = (cq.data or "").split(":")
    sec = parts[1]
    uid = cq.from_user.id
    user = await db.ensure_user(uid, cq.from_user.full_name, cq.from_user.username or "")
    ok_acc, err_txt, err_kb = await check_access(bot, uid, check_sub=True)
    if not ok_acc:
        if cq.message and err_txt:
            await safe_edit(bot, cq.message.chat.id, cq.message.message_id, err_txt, reply_markup=err_kb)
        await cq.answer("⚠️ Avval obuna/ruxsatni tasdiqlang.", show_alert=True)
        return
    ok_acc, err_txt, err_kb = await check_access(bot, uid, check_sub=True)
    if not ok_acc:
        if cq.message and err_txt:
            await safe_edit(bot, cq.message.chat.id, cq.message.message_id, err_txt, reply_markup=err_kb)
        await cq.answer("⚠️ Avval obuna bo'ling yoki blokni tekshiring.", show_alert=True)
        return

    if sec == "profile":
        inv = await db.get_inventory(uid)
        pid = await db.get_partner(uid)
        pname = (await db.get_user(pid))["full_name"] if pid else None
        text, kb = format_profile(user, inv, pname)
    elif sec == "shop":
        text, kb = format_shop(user)
    elif sec == "roles":
        try:
            page = int(parts[2]) if len(parts) > 2 else 0
        except ValueError:
            page = 0
        text, kb = format_roles_page(page)
    elif sec == "pro":
        lines = [f"{E('crown')} <b>PRO OBUNA DARAJALARI (30 kun)</b>\n"]
        rows = []
        for t, info in PRO_TIERS.items():
            lines.append(
                f"<blockquote>{E(f'pro{t}')} <b>{info['name']}</b> — <code>{info['price_diamonds']} 💎</code>\n"
                f"• ×{info['mult']} mukofot + maxsus PRO nik</blockquote>"
            )
            rows.append([ibtn(f"{info['name']} ({info['price_diamonds']} 💎)", callback_data=f"pro:buy:{t}", style="primary", icon=f"pro{t}")])
        rows.append([ibtn("⬅️ Profilga qaytish", callback_data="menu:profile")])
        lines.append(f"\n👨‍💻 Yaratuvchi: {CREATOR_HTML}")
        text, kb = "\n".join(lines), InlineKeyboardMarkup(inline_keyboard=rows)
    elif sec == "daily":
        ok, wait = await db.claim_daily(uid, DAILY_REWARD_DOLLARS)
        if ok:
            await cq.answer(f"🎁 +{DAILY_REWARD_DOLLARS} 💵 kunlik bonus olindi!", show_alert=True)
        else:
            await cq.answer(f"⏳ Yana {wait // 3600}s {(wait % 3600) // 60}m kuting!", show_alert=True)
        return
    elif sec == "top":
        rows_db = await db.top_players(15)
        now = int(time.time())
        top_lines = []
        for i, r in enumerate(rows_db, 1):
            is_pro = r["pro_tier"] in PRO_TIERS and int(r.get("pro_until") or 0) > now
            raw_name = r["pro_name"] if (is_pro and r.get("pro_name")) else r["full_name"]
            name_txt = esc(clean_display_name(raw_name))
            if is_pro:
                name_txt = f"{PRO_TIERS[r['pro_tier']]['badge']} {name_txt}"
            top_lines.append(f"{i}. <b>{name_txt}</b> — 🎯 {r['wins']} | 💵 {r['dollars']:,}")
        body = "\n".join(top_lines) if top_lines else "<i>Hali statistika yo'q</i>"
        text = f"{E('target')} <b>TOP-15 O'YINCHILAR</b>\n<blockquote>{body}</blockquote>"
        kb = InlineKeyboardMarkup(inline_keyboard=[[ibtn("⬅️ Profilga qaytish", callback_data="menu:profile", style="primary")]])
    elif sec == "topg":
        rows_db = await db.top_groups(15)
        body_lines = []
        for i, r in enumerate(rows_db, 1):
            title = f'<a href="https://t.me/{r["username"]}">{esc(r["title"])}</a>' if r["username"] else esc(r["title"])
            body_lines.append(f"{i}. {title} — 💎 <b>{r['diamonds_donated']}</b> | 🎮 {r['games_played']}")
        body = "\n".join(body_lines) if body_lines else "<i>Hali guruhlar reytingi bo'sh</i>"
        text = f"{E('groups')} <b>TOP-15 GURUHLAR</b>\n<blockquote>{body}</blockquote>"
        kb = InlineKeyboardMarkup(inline_keyboard=[[ibtn("⬅️ Profilga qaytish", callback_data="menu:profile", style="primary")]])
    else:
        await cq.answer()
        return

    if cq.message:
        await safe_edit(bot, cq.message.chat.id, cq.message.message_id, text, reply_markup=kb)
    await cq.answer()


@router.callback_query(F.data.startswith("role:info:"))
async def cb_role_info(cq: CallbackQuery) -> None:
    rk = (cq.data or "").split(":")[2]
    r = ROLES.get(rk)
    if not r:
        await cq.answer()
        return
    await cq.answer(f"{r.label}\n{r.desc[:180]}", show_alert=True)


# ── Guruhda 💎 ulashish (🎁 olish) ───────────────────────────────────────────
@router.callback_query(F.data.startswith("give:"))
async def cb_claim_giveaway(cq: CallbackQuery, bot: Bot) -> None:
    try:
        gid = int((cq.data or "").split(":")[1])
    except (IndexError, ValueError):
        await cq.answer()
        return
    u = cq.from_user
    await db.ensure_user(u.id, u.full_name, u.username or "")
    ok, msg, g = await db.claim_giveaway(gid, u.id, u.full_name)
    await cq.answer(msg, show_alert=True)
    if ok and g and cq.message:
        claimed = g.get("claimed", [])
        c_lines = [f"{idx}. {esc(c['name'])} — 1 💎" for idx, c in enumerate(claimed[:25], 1)]
        if len(claimed) > 25:
            c_lines.append(f"... va yana {len(claimed) - 25} kishi")
        lines = [
            f"{E('gem')} <b>{esc(g['creator_name'])}</b> guruhga <b>{g['total_gems']} 💎</b> ulashmoqda!",
            f"<b>Olganlar:</b>\n<blockquote>" + "\n".join(c_lines) + "</blockquote>",
        ]
        kb = (
            InlineKeyboardMarkup(
                inline_keyboard=[[ibtn(f"{g['remaining_gems']} 🎁 olish", callback_data=f"give:{gid}", style="success", icon="gem")]]
            )
            if g["remaining_gems"] > 0
            else None
        )
        if g["remaining_gems"] <= 0:
            lines.append(f"{E('ok')} <b>Barcha olmoslar tarqatildi!</b>")
        await safe_edit(bot, cq.message.chat.id, cq.message.message_id, "\n".join(lines), reply_markup=kb)


# ── Para (💍 Couple) tasdiqlash ──────────────────────────────────────────────
@router.callback_query(F.data.startswith("couple:"))
async def cb_couple(cq: CallbackQuery, bot: Bot) -> None:
    parts = (cq.data or "").split(":")
    if len(parts) != 4:
        await cq.answer()
        return
    try:
        ans, u1, u2 = parts[1], int(parts[2]), int(parts[3])
    except ValueError:
        await cq.answer()
        return
    if cq.from_user.id != u2:
        await cq.answer("⚠️ Bu taklif sizga emas!", show_alert=True)
        return
    if ans == "no":
        if cq.message:
            await safe_edit(bot, cq.message.chat.id, cq.message.message_id, "💔 Juftlik taklifi rad etildi.")
        await cq.answer("Rad etildi")
        return
    ok = await db.set_couple(u1, u2)
    if ok and cq.message:
        p1, p2 = await db.get_user(u1), await db.get_user(u2)
        await safe_edit(
            bot, cq.message.chat.id, cq.message.message_id,
            f"💍 <b>Tabriklaymiz!</b>\n{user_link(u1, p1['full_name'])} ❤️ {user_link(u2, p2['full_name'])} endi rasman <b>Para</b> bo'lishdi!",
        )
    await cq.answer("💍 Tabriklaymiz!" if ok else "Juftlik yaratib bo'lmadi.", show_alert=not ok)

# ============================================================================
# © Abdurazokov (https://t.me/incsuz)
# ============================================================================
