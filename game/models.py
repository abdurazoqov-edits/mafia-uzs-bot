# ============================================================================
# Muallif / Yaratuvchi: Abdurazokov (https://t.me/incsuz)
# ============================================================================
"""O'yin holati va o'yinchilar uchun toza ma'lumot modellari."""
from __future__ import annotations

__author__ = "Abdurazokov"
__source__ = "Yaratuvchi: Abdurazokov (https://t.me/incsuz)"

import asyncio
import time
from dataclasses import dataclass, field
from enum import Enum
from typing import Any


class GamePhase(str, Enum):
    LOBBY = "lobby"
    NIGHT = "night"
    DAY = "day"
    VOTE = "vote"
    CONFIRM = "confirm"
    ENDED = "ended"


@dataclass
class PlayerState:
    user_id: int
    full_name: str
    display_name: str
    username: str = ""
    role: str = "tinch"
    alive: bool = True
    # Holat flaglari
    blocked_today: bool = False          # Ma'shuqa bloki (ovoz va chat cheklanadi)
    self_healed: bool = False            # Doktor 1 marta o'zini davolaganmi
    lucky_used: bool = False             # Omadli 1 marta tirik qolganmi
    last_target: int | None = None       # Ketma-ket 2 kecha bir nishonni taqiqlash (Ma'shuqa, Daydi, Tansoqchi)
    afk_nights: int = 0                  # Ketma-ket harakatsiz tunlar (2 = AFK o'lim)
    # Maxsus rol holatlari
    lynched_suidsid_won: bool = False    # Suitsid kunduzi osilib yutdimi
    voted_suidsid_lynch: bool = False    # Tinch aholi Suitsidni osishga 👍 bosganmi (tanga jarimasi)
    gazabkor_marks: set[int] = field(default_factory=set)
    gazabkor_won: bool = False
    spoof_target: int | None = None      # Aferist ertasi kuni kimning nomidan ovoz beradi
    # Buff flaglari (o'yin ichida 1 marta ishlatish limiti)
    shield_used: bool = False
    docs_used: bool = False
    killer_shield_used: bool = False
    vote_shield_used: bool = False
    mask_used: bool = False
    rifle_used: bool = False
    # O'lim oldi xabar (Last Words)
    can_send_last_words: bool = False
    # DM xabar ID (tungi/ovoz tugmalarini tozalash uchun)
    active_dm_msg_id: int | None = None


@dataclass
class NightAction:
    actor_id: int
    role: str
    action: str          # "kill", "check", "heal", "block", "guard", "visit", "defend", "compare", "swap", "mark", "explode", "spoof", "gift", "skip"
    target_id: int | None = None
    target2_id: int | None = None


@dataclass
class GameSession:
    game_id: int
    chat_id: int
    thread_id: int | None
    chat_title: str
    chat_link: str
    creator_id: int
    settings: dict[str, Any]
    phase: GamePhase = GamePhase.LOBBY
    day_num: int = 0
    created_at: float = field(default_factory=time.time)
    started_at: float = 0.0
    # Ro'yxatga olish (Lobby)
    lobby_msg_id: int | None = None
    lobby_deadline: float = 0.0
    lobby_dirty: bool = False
    # O'yinchilar (tartib saqlanadi)
    players: dict[int, PlayerState] = field(default_factory=dict)
    player_order: list[int] = field(default_factory=list)
    # Tungi harakatlar
    night_actions: dict[int, NightAction] = field(default_factory=dict)
    pending_first_target: dict[int, int] = field(default_factory=dict)  # Jurnalist/Vositachi 1-tanlovi
    pending_commissar_mode: dict[int, str] = field(default_factory=dict)  # "check" | "kill"
    pending_revenge_actor: int | None = None  # Kunduzi osilgan Kamikadze/Afsungar
    pending_revenge_target: int | None = None
    # Kunduzgi ovozlar
    day_votes: dict[int, int | None] = field(default_factory=dict)  # voter_id -> target_id (None = skip)
    vote_batch_lines: list[str] = field(default_factory=list)
    # 2-bosqich: 👍 / 👎 tasdiqlash
    nominee_id: int | None = None
    confirm_msg_id: int | None = None
    confirm_yes: set[int] = field(default_factory=set)
    confirm_no: set[int] = field(default_factory=set)
    confirm_last_edit: float = 0.0
    # Ichki sinxronizatsiya
    phase_event: asyncio.Event = field(default_factory=asyncio.Event)
    task: asyncio.Task | None = None

    def living_players(self) -> list[PlayerState]:
        return [self.players[uid] for uid in self.player_order if uid in self.players and self.players[uid].alive]

    def living_ids(self) -> list[int]:
        return [p.user_id for p in self.living_players()]

    def seat_number(self, user_id: int) -> int:
        try:
            return self.player_order.index(user_id) + 1
        except ValueError:
            return 0

# ============================================================================
# © Abdurazokov (https://t.me/incsuz)
# ============================================================================
