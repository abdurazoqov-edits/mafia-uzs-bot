# ============================================================================
# Muallif / Yaratuvchi: Abdurazokov (https://t.me/incsuz)
# ============================================================================
"""Max-Premium o'zbekcha HTML xabar shablonlari (Custom Emoji + Blockquote + Rangli tugmalar)."""
from __future__ import annotations

__author__ = "Abdurazokov"
__source__ = "Yaratuvchi: Abdurazokov (https://t.me/incsuz)"

from typing import Any

from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup

from config import CREATOR_HTML, NEWS_CHANNEL, PRO_TIERS, SHOP_ITEMS
from game.models import GameSession
from game.roles import Camp, ROLES
from utils.tg_safe import esc, user_link
from utils.ui import E, ibtn

ITEM_EMOJI_KEYS = {
    "shield": "shield",
    "docs": "docs",
    "killer_shield": "killer_shield",
    "vote_shield": "vote_shield",
    "mask": "mask",
    "rifle": "rifle",
    "active_role": "card",
    "reset_stats": "dollar",
}


def bot_url_btn(
    bot_username: str,
    text: str = "Botga o'tish",
    start: str = "",
    style: str = "primary",
    icon: str | None = "bot",
) -> InlineKeyboardMarkup:
    url = f"https://t.me/{bot_username}" + (f"?start={start}" if start else "")
    return InlineKeyboardMarkup(inline_keyboard=[[ibtn(text, url=url, style=style, icon=icon)]])


def format_lobby_text(game: GameSession, remaining_sec: int) -> str:
    players = [game.players[uid] for uid in game.player_order if uid in game.players]
    if players:
        names = ", ".join(user_link(p.user_id, p.display_name) for p in players)
        body = f"Ro'yxatdan o'tganlar:\n<blockquote>{names}</blockquote>\nJami: <b>{len(players)}</b> ta o'yinchi"
    else:
        body = "<i>Hozircha hech kim qo'shilmadi...</i>"
    return (
        f"{E('dice')} <b>Ro'yxatdan o'tish davom etmoqda</b>\n\n"
        f"{body}\n\n"
        f"👨‍💻 Yaratuvchi: {CREATOR_HTML}"
    )


def build_lobby_kb(bot_username: str, game: GameSession) -> InlineKeyboardMarkup:
    thread = game.thread_id or 0
    join_url = f"https://t.me/{bot_username}?start=join_{game.chat_id}_{thread}"
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [ibtn("Qo'shilish", url=join_url, style="success", icon="dice")],
        ]
    )


def format_living_players(game: GameSession, show_camps: bool = True, footer: str = "") -> str:
    living = game.living_players()
    seat_lines = [f"{game.seat_number(p.user_id)}. {user_link(p.user_id, p.display_name)}" for p in living]
    lines = [
        f"<b>Tirik o'yinchilar ({len(living)}):</b>",
        "<blockquote>" + "\n".join(seat_lines) + "</blockquote>",
    ]

    if show_camps:
        town = [ROLES[p.role].label for p in living if ROLES[p.role].camp == Camp.TOWN]
        mafia = [ROLES[p.role].label for p in living if ROLES[p.role].camp == Camp.MAFIA]
        solo = [ROLES[p.role].label for p in living if ROLES[p.role].camp == Camp.SOLO]

        def compact(lst: list[str]) -> str:
            counts: dict[str, int] = {}
            for x in lst:
                counts[x] = counts.get(x, 0) + 1
            return ", ".join(f"{k} ×{v}" if v > 1 else k for k, v in counts.items())

        camp_lines = ["\n<b>Ulardan:</b>"]
        if town:
            camp_lines.append(f"🏘 Tinchlar — <b>{len(town)}</b>: {compact(town)}")
        if mafia:
            camp_lines.append(f"🤵🏻 Mafiya — <b>{len(mafia)}</b>: {compact(mafia)}")
        if solo:
            camp_lines.append(f"🔪 Yakkalar — <b>{len(solo)}</b>: {compact(solo)}")
        lines.extend(camp_lines)

    if footer:
        lines.append(f"\n{footer}")
    return "\n".join(lines)


def build_target_kb(
    game: GameSession,
    actor_id: int,
    phase_tag: str,
    include_self: bool = False,
    exclude_ids: set[int] | None = None,
    allow_skip: bool = True,
) -> InlineKeyboardMarkup:
    exclude = set(exclude_ids or set())
    if not include_self:
        exclude.add(actor_id)
    rows: list[list[InlineKeyboardButton]] = []
    for p in game.living_players():
        if p.user_id in exclude:
            continue
        seat = game.seat_number(p.user_id)
        cb = f"a:{game.game_id}:{p.user_id}:{phase_tag}:{game.day_num}"
        rows.append([ibtn(f"{seat}. {p.display_name[:28]}", callback_data=cb)])
    if allow_skip:
        skip_label = "🕊 Hech kimni osmaslik" if phase_tag == "vote" else "⏭ O'tkazib yuborish"
        skip_style = "success" if phase_tag == "vote" else "danger"
        rows.append([ibtn(skip_label, callback_data=f"a:{game.game_id}:0:{phase_tag}:{game.day_num}", style=skip_style)])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def build_commissar_mode_kb(game: GameSession, allow_kill: bool) -> InlineKeyboardMarkup:
    btns = [ibtn("🔍 Tekshirish", callback_data=f"kom:{game.game_id}:check:{game.day_num}", style="primary")]
    if allow_kill:
        btns.append(ibtn("Otish", callback_data=f"kom:{game.game_id}:kill:{game.day_num}", style="danger", icon="rifle"))
    return InlineKeyboardMarkup(
        inline_keyboard=[
            btns,
            [ibtn("⏭ O'tkazib yuborish", callback_data=f"a:{game.game_id}:0:night:{game.day_num}")],
        ]
    )


def build_confirm_kb(game: GameSession) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                ibtn(f"👍 {len(game.confirm_yes)}", callback_data=f"like:{game.game_id}:{game.nominee_id}", style="success"),
                ibtn(f"👎 {len(game.confirm_no)}", callback_data=f"dislike:{game.game_id}:{game.nominee_id}", style="danger"),
            ]
        ]
    )


def format_game_over(game: GameSession, winner_title: str, winners: list, duration_sec: int) -> str:
    mins, secs = divmod(max(1, duration_sec), 60)
    win_ids = {p.user_id for p in winners}
    others = [p for p in game.players.values() if p.user_id not in win_ids]

    win_lines = [f"    {game.seat_number(p.user_id)}. {user_link(p.user_id, p.display_name)} — {ROLES[p.role].label}" for p in winners]
    other_lines = [f"    {game.seat_number(p.user_id)}. {user_link(p.user_id, p.display_name)} — {ROLES[p.role].label}" for p in others]

    parts = [
        f"🏁 <b>O'yin tugadi!</b>\n"
        f"G'olib: <b>{winner_title}</b>\n",
        "<b>G'oliblar:</b>\n" + ("\n".join(win_lines) if win_lines else "    <i>Yo'q</i>"),
    ]
    if other_lines:
        parts.append("\n<b>Qolgan o'yinchilar:</b>\n" + "\n".join(other_lines))
    parts.append(f"\n⏱ <i>O'yin davomiyligi: {mins} daqiqa {secs} soniya</i>")
    parts.append(f"👨‍💻 Yaratuvchi: {CREATOR_HTML}")
    return "\n".join(parts)


def format_profile(user: dict[str, Any], inv: dict[str, dict[str, int]], partner_name: str | None) -> tuple[str, InlineKeyboardMarkup]:
    pro_tier = int(user.get("pro_tier") or 0)
    pro_str = f"<b>{PRO_TIERS[pro_tier]['badge']} {PRO_TIERS[pro_tier]['name']}</b>" if pro_tier in PRO_TIERS else "Oddiy"
    next_rk = user.get("next_role") or ""
    next_str = ROLES[next_rk].label if next_rk in ROLES else "Yo'q"
    winrate = round((user["wins"] / user["games"]) * 100, 1) if user["games"] > 0 else 0.0

    text = (
        f"{E('crown')} <b>MAFIA UZS — SHAXSIY KABINET</b>\n"
        f"<blockquote>"
        f"{E('user')} Ism: <b>{esc(user['full_name'])}</b>\n"
        f"🆔 ID: <code>{user['user_id']}</code> | Status: {pro_str}\n"
        f"💍 Juft: <b>{esc(partner_name) if partner_name else 'Yo‘q'}</b>"
        f"</blockquote>\n"
        f"<blockquote>"
        f"{E('dollar')} Dollar: <b>{user['dollars']:,}</b>\n"
        f"{E('gem')} Olmos: <b>{user['diamonds']:,}</b>"
        f"</blockquote>\n"
        f"<blockquote>"
        f"{E('shield')} Himoya: <b>{inv['shield']['qty']}</b> ta\n"
        f"{E('docs')} Soxta hujjat: <b>{inv['docs']['qty']}</b> ta\n"
        f"{E('killer_shield')} Qotildan himoya: <b>{inv['killer_shield']['qty']}</b> ta\n"
        f"{E('vote_shield')} Osilishdan himoya: <b>{inv['vote_shield']['qty']}</b> ta\n"
        f"{E('mask')} Maska: <b>{inv['mask']['qty']}</b> ta\n"
        f"{E('rifle')} Aqlli o'q: <b>{inv['rifle']['qty']}</b> ta\n"
        f"{E('card')} Faol rol: <b>{inv['active_role']['qty']}</b> ta | Keyingi rol: <b>{next_str}</b>"
        f"</blockquote>\n"
        f"{E('target')} G'alabalar: <b>{user['wins']}</b> | {E('dice')} O'yinlar: <b>{user['games']}</b> (<b>{winrate}%</b>)"
    )
    if NEWS_CHANNEL:
        text += f"\n{E('news')} {NEWS_CHANNEL} obunachilariga <b>2x mukofot</b>!"
    text += f"\n\n👨‍💻 Yaratuvchi: {CREATOR_HTML}"

    def tbtn(key: str) -> InlineKeyboardButton:
        on = bool(inv[key]["enabled"])
        return ibtn(
            "ON" if on else "OFF",
            callback_data=f"inv:tog:{key}",
            style="success" if on else "danger",
            icon=ITEM_EMOJI_KEYS.get(key),
        )

    kb = InlineKeyboardMarkup(
        inline_keyboard=[
            [tbtn("shield"), tbtn("docs"), tbtn("mask")],
            [tbtn("killer_shield"), tbtn("vote_shield"), tbtn("rifle")],
            [
                ibtn("Do'kon", callback_data="menu:shop", style="primary", icon="dollar"),
                ibtn("PRO obuna", callback_data="menu:pro", style="primary", icon="crown"),
            ],
            [
                ibtn("🎁 Kunlik bonus", callback_data="menu:daily", style="success"),
                ibtn("Rollar (27)", callback_data="menu:roles:0", icon="drama"),
            ],
            [
                ibtn("Top o'yinchilar", callback_data="menu:top", icon="target"),
                ibtn("Top guruhlar", callback_data="menu:topg", icon="groups"),
            ],
        ]
    )
    return text, kb


def format_shop(user: dict[str, Any]) -> tuple[str, InlineKeyboardMarkup]:
    items_txt = []
    rows: list[list[InlineKeyboardButton]] = []
    for k, item in SHOP_ITEMS.items():
        cur = "💵" if item.currency == "dollar" else "💎"
        ekey = ITEM_EMOJI_KEYS.get(k)
        items_txt.append(f"{E(ekey) if ekey else item.emoji} <b>{item.name}</b> — <code>{item.price} {cur}</code>\n<i>{item.desc}</i>")
        rows.append([
            ibtn(
                f"{item.name} ({item.price} {cur})",
                callback_data=f"shop:buy:{k}",
                style="success" if item.currency == "dollar" else "primary",
                icon=ekey,
            )
        ])
    rows.append([
        ibtn(
            "Aniq rol tanlash (2 💎)",
            callback_data="shop:pickrole:0",
            style="primary",
            icon="drama",
        )
    ])
    rows.append([ibtn("⬅️ Profilga qaytish", callback_data="menu:profile")])

    text = (
        f"{E('dollar')} <b>MAFIA DO'KONI</b>\n"
        f"<blockquote>Balans: {E('dollar')} <b>{user['dollars']:,}</b>  |  {E('gem')} <b>{user['diamonds']:,}</b></blockquote>\n\n"
        + "\n\n".join(items_txt)
        + f"\n\n{E('drama')} <b>Aniq rol tanlash</b> — <code>2 💎</code>\n<i>Keyingi o'yinda o'zingiz xohlagan aniq rolni (Don, Komissar, Manyak va b.) kafolatli oling!</i>"
        + f"\n\n👨‍💻 Yaratuvchi: {CREATOR_HTML}"
    )
    return text, InlineKeyboardMarkup(inline_keyboard=rows)


def format_role_shop_page(page: int = 0, per_page: int = 10) -> tuple[str, InlineKeyboardMarkup]:
    keys = [k for k in ROLES if k != "tinch"]
    total_pages = max(1, (len(keys) + per_page - 1) // per_page)
    page = max(0, min(page, total_pages - 1))
    chunk = keys[page * per_page : (page + 1) * per_page]

    rows: list[list[InlineKeyboardButton]] = []
    buf: list[InlineKeyboardButton] = []
    for rk in chunk:
        r = ROLES[rk]
        buf.append(ibtn(f"{r.label} (2 💎)", callback_data=f"shop:setrole:{rk}", style="primary"))
        if len(buf) == 2:
            rows.append(buf)
            buf = []
    if buf:
        rows.append(buf)

    nav = []
    if page > 0:
        nav.append(ibtn("⬅️", callback_data=f"shop:pickrole:{page - 1}", style="primary"))
    nav.append(ibtn(f"{page + 1}/{total_pages}", callback_data="noop"))
    if page < total_pages - 1:
        nav.append(ibtn("➡️", callback_data=f"shop:pickrole:{page + 1}", style="primary"))
    rows.append(nav)
    rows.append([ibtn("⬅️ Do'konga qaytish", callback_data="menu:shop")])
    text = (
        f"{E('drama')} <b>KEYINGI O'YIN UCHUN ANIQ ROL TANLASH (2 💎)</b>\n"
        "<blockquote>Tanlagan rolingiz keyingi o'yinda (o'yinchilar soni mos kelsa) sizga kafolatli beriladi. "
        "Agar o'yinchilar soni kam bo'lsa, rolingiz kuymaydi va keyingi o'yinga saqlanib qoladi!</blockquote>"
    )
    return text, InlineKeyboardMarkup(inline_keyboard=rows)


def format_roles_page(page: int = 0, per_page: int = 9) -> tuple[str, InlineKeyboardMarkup]:
    keys = list(ROLES.keys())
    total_pages = max(1, (len(keys) + per_page - 1) // per_page)
    page = max(0, min(page, total_pages - 1))
    chunk = keys[page * per_page : (page + 1) * per_page]

    lines = [f"{E('drama')} <b>O'YINDAGI ROLLAR ({len(keys)} ta)</b> — sahifa <b>{page + 1}/{total_pages}</b>\n"]
    rows: list[list[InlineKeyboardButton]] = []
    row_buf: list[InlineKeyboardButton] = []
    for rk in chunk:
        r = ROLES[rk]
        camp_ico = "🟢" if r.camp == Camp.TOWN else ("🔴" if r.camp == Camp.MAFIA else "🟡")
        lines.append(f"{camp_ico} <b>{r.label}</b> (<i>{r.min_players}+ kishi</i>)\n<i>{r.desc}</i>\n")
        row_buf.append(ibtn(r.label, callback_data=f"role:info:{rk}"))
        if len(row_buf) == 2:
            rows.append(row_buf)
            row_buf = []
    if row_buf:
        rows.append(row_buf)

    nav = []
    if page > 0:
        nav.append(ibtn("⬅️ Oldingi", callback_data=f"menu:roles:{page - 1}", style="primary"))
    nav.append(ibtn(f"📄 {page + 1}/{total_pages}", callback_data="noop"))
    if page < total_pages - 1:
        nav.append(ibtn("Keyingi ➡️", callback_data=f"menu:roles:{page + 1}", style="primary"))
    rows.append(nav)
    rows.append([ibtn("⬅️ Profilga qaytish", callback_data="menu:profile")])
    lines.append(f"\n👨‍💻 Yaratuvchi: {CREATOR_HTML}")
    return "\n".join(lines), InlineKeyboardMarkup(inline_keyboard=rows)

# ============================================================================
# © Abdurazokov (https://t.me/incsuz)
# ============================================================================
