# ============================================================================
# Muallif / Yaratuvchi: Abdurazokov (https://t.me/incsuz)
# ============================================================================
"""Max-Premium UI dizayn moduli: tasdiqlangan Custom Emoji ID'lar va Bot API 9.4 rangli tugmalar."""
from __future__ import annotations

__author__ = "Abdurazokov"
__source__ = "Yaratuvchi: Abdurazokov (https://t.me/incsuz)"

from typing import Literal

from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup

ButtonStyle = Literal["primary", "success", "danger"] | None

# Top UZ Mafia botlardan (@AlmexBlackBot, @bloodymafiauzbot, @Sherif_mafiabot, @mafiya_baku9)
# tasdiqlangan Telegram Premium Custom Emoji ID'lar: key -> (emoji_id, fallback_unicode)
EMOJI: dict[str, tuple[str, str]] = {
    "wave": ("4918354603281482671", "👋"),
    "crown": ("5323402403347737550", "👑"),
    "crown2": ("5044126248029128166", "👑"),
    "user": ("5332661940521054699", "👤"),
    "profile": ("5447208305988484039", "👤"),
    "dollar": ("5339353340654428913", "💵"),
    "coin": ("5411202731857717501", "🪙"),
    "gem": ("5323288148627731537", "💎"),
    "shield": ("5334587675007558794", "🛡"),
    "docs": ("5332742677316286157", "📁"),
    "killer_shield": ("5334596303596856579", "⛑"),
    "vote_shield": ("5334678848573316368", "⚖️"),
    "rifle": ("5334804708294956852", "🔫"),
    "mask": ("5332582097079023469", "🎭"),
    "herb": ("5332410066458947678", "🌿"),
    "badge": ("5332769666890771049", "🔰"),
    "card": ("5334698343429873970", "🃏"),
    "dice": ("5335017296291208767", "🎲"),
    "target": ("5350460637182993292", "🎯"),
    "drama": ("5359441070201513074", "🎭"),
    "ok": ("5123248930124989216", "✅"),
    "check": ("5341539474713126810", "✔️"),
    "star": ("5221968822143062262", "⭐"),
    "fire": ("5348529413728256481", "🔥"),
    "news": ("5402068612024378513", "📢"),
    "groups": ("5326022492312086198", "🏆"),
    "mute": ("5240241223632954241", "🔇"),
    "pro1": ("5341812389820018552", "🥉"),
    "pro2": ("5341483584303702301", "🥈"),
    "pro3": ("5341512644052430209", "🥇"),
    "bot": ("5411600106526910905", "🤖"),
}


def E(key: str) -> str:
    """Premium Custom Emoji HTML tegi (oddiy foydalanuvchilar uchun avtomatik fallback emoji bilan)."""
    pair = EMOJI.get(key)
    if not pair:
        return ""
    eid, fb = pair
    return f'<tg-emoji emoji-id="{eid}">{fb}</tg-emoji>'


def ibtn(
    text: str,
    *,
    callback_data: str | None = None,
    url: str | None = None,
    style: ButtonStyle = None,
    icon: str | None = None,
) -> InlineKeyboardButton:
    """Telegram Bot API 9.4 rangli (`primary`/`success`/`danger`) va Premium ikonkali InlineKeyboardButton."""
    kw: dict = {"text": text}
    if callback_data is not None:
        kw["callback_data"] = callback_data
    if url is not None:
        kw["url"] = url
    if style is not None:
        kw["style"] = style
    if icon and icon in EMOJI:
        kw["icon_custom_emoji_id"] = EMOJI[icon][0]
    return InlineKeyboardButton(**kw)


def strip_button_icons(kb: InlineKeyboardMarkup | None) -> InlineKeyboardMarkup | None:
    """Agar Telegram custom emoji button icon'ni rad etsa, faqat iconni olib tashlab rangli `style` ni saqlab qoladi."""
    if not kb:
        return None
    new_rows = []
    for row in kb.inline_keyboard:
        new_row = []
        for b in row:
            d = b.model_dump(exclude_none=True)
            d.pop("icon_custom_emoji_id", None)
            new_row.append(InlineKeyboardButton(**d))
        new_rows.append(new_row)
    return InlineKeyboardMarkup(inline_keyboard=new_rows)

# ============================================================================
# © Abdurazokov (https://t.me/incsuz)
# ============================================================================
