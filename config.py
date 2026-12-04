# ============================================================================
# Muallif / Yaratuvchi: Abdurazokov (https://t.me/incsuz)
# ============================================================================
"""Konfiguratsiya, tariflar, do'kon narxlari va o'yin standartlari."""
from __future__ import annotations

__author__ = "Abdurazokov"
__source__ = "Yaratuvchi: Abdurazokov (https://t.me/incsuz)"

import os
from dataclasses import dataclass
from pathlib import Path
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent
ASSETS_DIR = BASE_DIR / "assets"

load_dotenv(BASE_DIR / ".env")

BOT_TOKEN: str = (os.getenv("BOT_TOKEN") or "").strip()
BOT_USERNAME: str = (os.getenv("BOT_USERNAME") or "Mafia_uzsBot").strip().lstrip("@")
OWNER_IDS: set[int] = {
    int(x.strip())
    for x in (os.getenv("OWNER_IDS") or "8426582765").split(",")
    if x.strip().isdigit()
}
NEWS_CHANNEL: str = (os.getenv("NEWS_CHANNEL") or "").strip()
FIREBASE_DB_URL: str = (
    os.getenv("FIREBASE_DB_URL")
    or "https://mafia-14bbe-default-rtdb.asia-southeast1.firebasedatabase.app"
).strip().rstrip("/")
PORT: int = int(os.getenv("PORT") or "10000")

CREATOR_NAME = "Abdurazokov"
CREATOR_URL = "https://t.me/incsuz"
CREATOR_HTML = f'<a href="{CREATOR_URL}">{CREATOR_NAME}</a>'

NIGHT_MEDIA = ASSETS_DIR / "night.mp4"
DAY_MEDIA = ASSETS_DIR / "day.mp4"
NIGHT_MEDIA_DIR = ASSETS_DIR / "night"
DAY_MEDIA_DIR = ASSETS_DIR / "day"


@dataclass(frozen=True)
class ShopItem:
    key: str
    emoji: str
    name: str
    currency: str  # "dollar" or "diamond"
    price: int
    toggleable: bool
    desc: str


SHOP_ITEMS: dict[str, ShopItem] = {
    "shield": ShopItem(
        key="shield",
        emoji="🛡",
        name="Himoya (Bronjilet)",
        currency="dollar",
        price=210,
        toggleable=True,
        desc="Tungi oddiy suiqasddan 1 marta hayotingizni saqlab qoladi (2+ qotildan qutqarmaydi).",
    ),
    "docs": ShopItem(
        key="docs",
        emoji="📁",
        name="Soxta hujjat",
        currency="dollar",
        price=280,
        toggleable=True,
        desc="Komissar, Jurnalist yoki Don tekshiruvida 1 marta 'Tinch aholi' bo'lib ko'rinasiz.",
    ),
    "killer_shield": ShopItem(
        key="killer_shield",
        emoji="⛑",
        name="Qotildan himoya",
        currency="diamond",
        price=2,
        toggleable=True,
        desc="Manyak va Yollanma qotil hujumidan 1 marta to'liq himoya qiladi.",
    ),
    "vote_shield": ShopItem(
        key="vote_shield",
        emoji="⚖️",
        name="Osilishdan himoya",
        currency="diamond",
        price=1,
        toggleable=True,
        desc="Kunduzgi ovoz berishda osilishga hukm qilinganda 1 marta tirik qolasiz.",
    ),
    "mask": ShopItem(
        key="mask",
        emoji="🎭",
        name="Maska",
        currency="diamond",
        price=1,
        toggleable=True,
        desc="Daydi va Jurnalist ko'zidan 1 kecha yashirinib qolishingizni ta'minlaydi.",
    ),
    "rifle": ShopItem(
        key="rifle",
        emoji="🔫",
        name="Aqlli o'q (Smart Bullet)",
        currency="diamond",
        price=2,
        toggleable=True,
        desc="Don, Komissar yoki Manyak hujumida nishonning oddiy 🛡 Himoyasini teshib o'tadi.",
    ),
    "active_role": ShopItem(
        key="active_role",
        emoji="🎎",
        name="Faol rol",
        currency="diamond",
        price=1,
        toggleable=False,
        desc="Keyingi o'yinda oddiy Tinch aholi emas, kafolatlangan faol rol tushadi.",
    ),
    "reset_stats": ShopItem(
        key="reset_stats",
        emoji="♻️",
        name="Statistikani tiklash",
        currency="dollar",
        price=500,
        toggleable=False,
        desc="G'alaba va o'yinlar statistikangizni toza 0 holatiga qaytaradi.",
    ),
}

PRO_TIERS: dict[int, dict] = {
    1: {"name": "PRO Bronze", "badge": "⭐", "days": 30, "price_diamonds": 10, "mult": 3},
    2: {"name": "PRO Silver", "badge": "🌟", "days": 30, "price_diamonds": 20, "mult": 5},
    3: {"name": "PRO Legend", "badge": "👑", "days": 30, "price_diamonds": 35, "mult": 10},
}

DEFAULT_GROUP_SETTINGS: dict = {
    "reg_time": 120,
    "night_time": 45,
    "day_time": 45,
    "vote_time": 35,
    "confirm_time": 30,
    "max_players": 24,
    "more_mafia": False,
    "show_roles_on_death": True,
    "allow_commissar_kill": True,
    "allow_first_night_kill": True,
    "allow_buffs": True,
    "allow_short_cmds": True,
    "allow_bang_chat": True,
    "mute_night": True,
    "protect_content": False,
    "leave_ban_minutes": 15,
    "disabled_roles": [],
}

WIN_REWARD_DOLLARS = 60
LOSE_REWARD_DOLLARS = 15
DAILY_REWARD_DOLLARS = 100

# ============================================================================
# © Abdurazokov (https://t.me/incsuz)
# ============================================================================
