# ============================================================================
# Muallif / Yaratuvchi: Abdurazokov (https://t.me/incsuz)
# ============================================================================
"""Asosiy asinxron o'yin menejeri (FSM, Lobby batching/anti-scroll, Tun/Kun/Ovoz sikli, Mukofotlar)."""
from __future__ import annotations

__author__ = "Abdurazokov"
__source__ = "Yaratuvchi: Abdurazokov (https://t.me/incsuz)"

import asyncio
import logging
import random
import time
from typing import Any

from aiogram import Bot
from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup

from config import (
    DAY_MEDIA,
    DAY_MEDIA_DIR,
    LOSE_REWARD_DOLLARS,
    NEWS_CHANNEL,
    NIGHT_MEDIA,
    NIGHT_MEDIA_DIR,
    PRO_TIERS,
    WIN_REWARD_DOLLARS,
)
from db import db
from game.formatter import (
    bot_url_btn,
    build_commissar_mode_kb,
    build_confirm_kb,
    build_lobby_kb,
    build_target_kb,
    format_game_over,
    format_living_players,
    format_lobby_text,
)
from game.models import GamePhase, GameSession, NightAction, PlayerState
from game.resolver import check_winner, promote_successors, resolve_night
from game.roles import Camp, ROLES, assign_roles
from utils.tg_safe import (
    clean_display_name,
    esc,
    is_channel_member,
    safe_delete,
    safe_edit,
    safe_edit_markup,
    safe_pin,
    safe_send,
    safe_send_animation,
    safe_unpin,
    user_link,
)
from utils.ui import E

log = logging.getLogger("mafiabot.manager")


class GameManager:
    def __init__(self) -> None:
        self.active_games: dict[int, GameSession] = {}   # chat_id -> GameSession
        self.user_to_chat: dict[int, int] = {}           # user_id -> chat_id
        self.next_subscribers: dict[int, set[int]] = {}  # chat_id -> {user_id} (/next)
        self._game_seq: int = int(time.time()) % 10_000_000
        self._bot_username: str = ""

    def subscribe_next_game(self, chat_id: int, user_id: int) -> bool:
        s = self.next_subscribers.setdefault(chat_id, set())
        if user_id in s:
            return False
        s.add(user_id)
        return True

    def set_bot_username(self, username: str) -> None:
        self._bot_username = username.lstrip("@")

    @property
    def bot_username(self) -> str:
        return self._bot_username

    def get_game(self, chat_id: int) -> GameSession | None:
        return self.active_games.get(chat_id)

    def get_game_by_id(self, game_id: int) -> GameSession | None:
        for g in self.active_games.values():
            if g.game_id == game_id:
                return g
        return None

    def get_user_game(self, user_id: int) -> GameSession | None:
        cid = self.user_to_chat.get(user_id)
        return self.active_games.get(cid) if cid else None

    # ── Lobby Boshlash ────────────────────────────────────────────────────────
    async def start_lobby(
        self,
        bot: Bot,
        chat_id: int,
        thread_id: int | None,
        chat_title: str,
        chat_username: str,
        creator_id: int,
    ) -> tuple[bool, str]:
        if chat_id in self.active_games:
            return False, "⚠️ Bu guruhda o'yin allaqachon ketmoqda!"

        grp = await db.ensure_group(chat_id, title=chat_title, username=chat_username)
        settings = grp["settings"]

        self._game_seq += 1
        chat_link = f"https://t.me/{chat_username}" if chat_username else ""
        game = GameSession(
            game_id=self._game_seq,
            chat_id=chat_id,
            thread_id=thread_id,
            chat_title=chat_title or "Mafia Guruhi",
            chat_link=chat_link,
            creator_id=creator_id,
            settings=settings,
            phase=GamePhase.LOBBY,
            lobby_deadline=time.time() + int(settings.get("reg_time", 90)),
        )
        self.active_games[chat_id] = game

        rem = int(game.lobby_deadline - time.time())
        msg = await safe_send(
            bot,
            chat_id,
            format_lobby_text(game, rem),
            reply_markup=build_lobby_kb(self._bot_username, game),
            message_thread_id=thread_id,
        )
        if msg:
            game.lobby_msg_id = msg.message_id
            if not game.chat_link and str(chat_id).startswith("-100"):
                game.chat_link = f"https://t.me/c/{str(chat_id)[4:]}/{msg.message_id}"
            await safe_pin(bot, chat_id, msg.message_id)

        # /next orqali yozilgan o'yinchilarga shaxsiy xabarda taklif yuboramiz
        subs = self.next_subscribers.pop(chat_id, set())
        if subs:
            thread = thread_id or 0
            join_url = f"https://t.me/{self._bot_username}?start=join_{chat_id}_{thread}"
            jkb = InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="🎲 O'yinga qo'shilish", url=join_url, style="success")]])
            for suid in subs:
                if suid != creator_id:
                    await safe_send(
                        bot,
                        suid,
                        f"🔔 <b>{esc(game.chat_title)}</b> guruhida yangi Mafia o'yini boshlandi!",
                        reply_markup=jkb,
                    )

        game.task = asyncio.create_task(self._run_game_loop(bot, game))
        return True, ""

    # ── O'yinga Qo'shilish (DM deep-link orqali) ──────────────────────────────
    async def join_player(
        self,
        bot: Bot,
        chat_id: int,
        user_id: int,
        full_name: str,
        username: str = "",
    ) -> tuple[bool, str]:
        game = self.active_games.get(chat_id)
        if not game or game.phase != GamePhase.LOBBY:
            return False, "❌ Bu guruhda hozir ro'yxatdan o'tish ochiq emas."

        if user_id in game.players:
            return True, "✅ Siz allaqachon bu o'yinga qo'shilgansiz!"

        if db.is_banned(user_id):
            return False, "🚫 Siz botdan foydalanishdan bloklangansiz."

        existing_chat = self.user_to_chat.get(user_id)
        if existing_chat and existing_chat in self.active_games:
            return False, "⚠️ Siz boshqa guruhdagi o'yindasiz! Avval undan /leave qilib chiqing."

        u = await db.ensure_user(user_id, full_name=full_name, username=username)
        now = int(time.time())
        if u["leave_ban_until"] > now:
            mins = max(1, (u["leave_ban_until"] - now + 59) // 60)
            return False, f"⏳ Siz yaqinda o'yin o'rtasida chiqib ketgansiz. Yana <b>{mins} daqiqa</b> kuting."

        max_p = int(game.settings.get("max_players", 24))
        if len(game.players) >= max_p:
            return False, f"⚠️ O'yin to'ldi ({max_p}/{max_p})!"

        disp = clean_display_name(await db.get_display_name(user_id, fallback=full_name))
        game.players[user_id] = PlayerState(
            user_id=user_id,
            full_name=clean_display_name(full_name),
            display_name=disp,
            username=username,
        )
        game.player_order.append(user_id)
        self.user_to_chat[user_id] = chat_id
        game.lobby_dirty = True

        # To'lib qolsa darhol boshlaymiz
        if len(game.players) >= max_p:
            game.phase_event.set()

        await db.touch_group_member(chat_id, user_id, full_name, username)
        return True, f"✅ <b>{esc(game.chat_title)}</b> guruhidagi o'yinga muvaffaqiyatli qo'shildingiz!"

    # ── O'yindan Chiqish (/leave) ─────────────────────────────────────────────
    async def leave_player(self, bot: Bot, user_id: int) -> tuple[bool, str]:
        game = self.get_user_game(user_id)
        if not game:
            return False, "ℹ️ Siz hozir hech qanday o'yinda emassiz."

        if game.phase == GamePhase.LOBBY:
            game.players.pop(user_id, None)
            if user_id in game.player_order:
                game.player_order.remove(user_id)
            self.user_to_chat.pop(user_id, None)
            game.lobby_dirty = True
            return True, "✅ Ro'yxatdan muvaffaqiyatli chiqdingiz."

        p = game.players.get(user_id)
        if p and p.alive:
            p.alive = False
            self.user_to_chat.pop(user_id, None)
            ban_m = int(game.settings.get("leave_ban_minutes", 15))
            await db.set_leave_ban(user_id, ban_m)
            show_roles = bool(game.settings.get("show_roles_on_death", True))
            role_txt = f"\nU <b>{ROLES[p.role].label}</b> edi." if show_roles else ""
            await safe_send(
                bot,
                game.chat_id,
                f"{user_link(p.user_id, p.display_name)} bu shaharning yovuzliklariga chiday olmadi va o'zini osib qo'ydi.{role_txt}",
                message_thread_id=game.thread_id,
            )
            promo_notes, promo_dms = promote_successors(game)
            if promo_notes:
                await safe_send(bot, game.chat_id, "\n".join(promo_notes), message_thread_id=game.thread_id)
            for puid, ptxt in promo_dms:
                await safe_send(bot, puid, ptxt)
            if check_winner(game)[0] is not None:
                game.phase_event.set()
            return True, f"🚪 O'yindan chiqdingiz. Keyingi o'yinga kirish <b>{ban_m} daqiqa</b>ga cheklandi."
        self.user_to_chat.pop(user_id, None)
        return True, "✅ O'yindan chiqdingiz."

    def force_start(self, chat_id: int) -> bool:
        game = self.active_games.get(chat_id)
        if game and game.phase == GamePhase.LOBBY:
            game.lobby_deadline = time.time()
            game.phase_event.set()
            return True
        return False

    def extend_lobby(self, chat_id: int, seconds: int = 30) -> int | None:
        game = self.active_games.get(chat_id)
        if game and game.phase == GamePhase.LOBBY:
            max_cap = game.created_at + 360
            game.lobby_deadline = min(max_cap, game.lobby_deadline + seconds)
            game.lobby_dirty = True
            return max(0, int(game.lobby_deadline - time.time()))
        return None

    async def stop_game(self, bot: Bot, chat_id: int) -> bool:
        game = self.active_games.get(chat_id)
        if not game:
            return False
        game.phase = GamePhase.ENDED
        game.phase_event.set()
        if game.task and not game.task.done():
            game.task.cancel()
        if game.lobby_msg_id:
            await safe_unpin(bot, chat_id, game.lobby_msg_id)
        self._cleanup_game(game)
        await safe_send(bot, chat_id, "🛑 O'yin admin tomonidan to'xtatildi.", message_thread_id=game.thread_id)
        return True

    def _cleanup_game(self, game: GameSession) -> None:
        for uid in list(game.players.keys()):
            if self.user_to_chat.get(uid) == game.chat_id:
                self.user_to_chat.pop(uid, None)
        if self.active_games.get(game.chat_id) is game:
            self.active_games.pop(game.chat_id, None)

    # ── Tungi Harakat & Ovoz Qabul Qilish ─────────────────────────────────────
    async def record_night_action(
        self,
        bot: Bot,
        game: GameSession,
        actor_id: int,
        action: str,
        target_id: int | None,
        target2_id: int | None = None,
    ) -> tuple[bool, str]:
        if game.phase != GamePhase.NIGHT:
            return False, "⏳ Tun allaqachon tugagan."
        actor = game.players.get(actor_id)
        if not actor or not actor.alive:
            return False, "❌ Siz tirik emassiz."
        rdef = ROLES[actor.role]
        if action != "skip" and target_id is not None:
            if target_id == actor_id and not rdef.can_self_target:
                return False, "⚠️ O'zingizni tanlay olmaysiz."
            tp_chk = game.players.get(target_id)
            if not tp_chk or not tp_chk.alive:
                return False, "❌ Bu o'yinchi allaqachon o'lgan."

        already_acted = actor_id in game.night_actions
        game.night_actions[actor_id] = NightAction(
            actor_id=actor_id,
            role=actor.role,
            action=action,
            target_id=target_id,
            target2_id=target2_id,
        )

        # Guruhga anonim echo (Komissar check/kill farqli, skip ham ko'rsatiladi!)
        rdef = ROLES[actor.role]
        if not already_acted:
            if action == "skip":
                if actor.role != "mafia":
                    await safe_send(
                        bot,
                        game.chat_id,
                        f"🚷 <b>{rdef.label}</b> hech kimni tanlamaslikka qaror qildi..",
                        message_thread_id=game.thread_id,
                    )
            elif actor.role == "komissar" and action == "check":
                await safe_send(bot, game.chat_id, "<b>🕵🏼 Komissar Kattani</b> yovuzlarni qidirishga ketdi...", message_thread_id=game.thread_id)
            elif actor.role == "komissar" and action == "kill":
                await safe_send(bot, game.chat_id, "<b>🕵🏼 Komissar Kattani</b> pistoletini o'qladi...", message_thread_id=game.thread_id)
            elif rdef.night_echo:
                await safe_send(bot, game.chat_id, rdef.night_echo, message_thread_id=game.thread_id)

        if action == "skip" or not target_id:
            return True, "⏭ Siz bu kecha yurishni o'tkazib yubordingiz."
        t1 = game.players.get(target_id)
        t1_name = t1.display_name if t1 else str(target_id)

        # Mafiya oilasi a'zolariga sherigining tungi tanlovini DM da ko'rsatamiz (jamoaviy kelishuv uchun!)
        if actor.role in ("don", "mafia") and action == "kill":
            for mate in game.living_players():
                if mate.role in ("don", "mafia") and mate.user_id != actor_id:
                    await safe_send(
                        bot,
                        mate.user_id,
                        f"🔫 {ROLES[actor.role].label} <b>{esc(actor.display_name)}</b> nishon sifatida <b>{esc(t1_name)}</b> ni tanladi.",
                    )

        if target2_id:
            t2 = game.players.get(target2_id)
            t2_name = t2.display_name if t2 else str(target2_id)
            return True, f"✅ Tanlandi: <b>{esc(t1_name)}</b> va <b>{esc(t2_name)}</b>."
        return True, f"✅ Siz <b>{esc(t1_name)}</b> ni tanladingiz."

    async def record_day_vote(
        self,
        bot: Bot,
        game: GameSession,
        voter_id: int,
        target_id: int | None,
    ) -> tuple[bool, str]:
        if game.phase != GamePhase.VOTE:
            return False, "⏳ Ovoz berish vaqti tugagan."
        voter = game.players.get(voter_id)
        if not voter or not voter.alive:
            return False, "❌ Siz tirik emassiz."
        if voter.blocked_today:
            return False, "💃 Ma'shuqa sizni bloklagan — bugun ovoz bera olmaysiz!"
        if voter_id in game.day_votes:
            return False, "⚠️ Siz allaqachon ovoz bergansiz."
        if target_id is not None:
            if target_id == voter_id:
                return False, "⚠️ O'zingizga ovoz bera olmaysiz!"
            tp_chk = game.players.get(target_id)
            if not tp_chk or not tp_chk.alive:
                return False, "❌ Bu o'yinchi allaqachon o'lgan."

        game.day_votes[voter_id] = target_id

        # Guruhda kim ovoz berganini chiroyli formatlash (Janob anonim, Aferist spoof — faqat tirik bo'lsa!)
        if voter.role == "janob":
            shown_voter = "<b>🎖 Janob</b>"
        elif voter.role == "aferist" and voter.spoof_target and voter.spoof_target in game.players and game.players[voter.spoof_target].alive:
            sp = game.players[voter.spoof_target]
            shown_voter = user_link(sp.user_id, sp.display_name)
        else:
            shown_voter = user_link(voter.user_id, voter.display_name)

        if target_id and target_id in game.players:
            tp = game.players[target_id]
            game.vote_batch_lines.append(f"{shown_voter} — {user_link(tp.user_id, tp.display_name)} ga ovoz berdi")
            reply = f"✅ Siz <b>{esc(tp.display_name)}</b> ga ovoz berdingiz."
        else:
            game.vote_batch_lines.append(f"🚷 {shown_voter} hech kimni tanlamaslikka qaror qildi..")
            reply = "⏭ Siz hech kimni osmaslikni tanladingiz."

        return True, reply

    async def record_confirm_vote(self, bot: Bot, game: GameSession, voter_id: int, vote_yes: bool) -> tuple[bool, str]:
        if game.phase != GamePhase.CONFIRM or not game.nominee_id:
            return False, "⏳ Tasdiqlash vaqti tugagan."
        voter = game.players.get(voter_id)
        if not voter or not voter.alive:
            return False, "❌ Faqat tirik o'yinchilar ovoz bera oladi."
        if voter_id == game.nominee_id:
            return False, "⚠️ O'zingiz uchun ovoz bera olmaysiz!"
        if voter.blocked_today:
            return False, "💃 Ma'shuqa sizni bloklagan!"

        if vote_yes:
            if voter_id in game.confirm_yes:
                return True, "👍 Siz allaqachon osishga ovoz bergansiz"
            game.confirm_no.discard(voter_id)
            game.confirm_yes.add(voter_id)
        else:
            if voter_id in game.confirm_no:
                return True, "👎 Siz allaqachon oqlashga ovoz bergansiz"
            game.confirm_yes.discard(voter_id)
            game.confirm_no.add(voter_id)

        now = time.time()
        if game.confirm_msg_id and (now - game.confirm_last_edit >= 1.2):
            game.confirm_last_edit = now
            await safe_edit_markup(bot, game.chat_id, game.confirm_msg_id, build_confirm_kb(game))

        return True, "👍 Osishga ovoz berdingiz" if vote_yes else "👎 Oqlashga ovoz berdingiz"

    async def relay_mafia_chat(self, bot: Bot, sender_id: int, text: str) -> bool:
        """Tunda Don va Mafiya o'zaro bot lichkasi orqali maxfiy yozishishi."""
        game = self.get_user_game(sender_id)
        if not game or game.phase != GamePhase.NIGHT:
            return False
        p = game.players.get(sender_id)
        if not p or not p.alive or p.role not in ("don", "mafia"):
            return False
        teammates = [x for x in game.living_players() if x.role in ("don", "mafia") and x.user_id != sender_id]
        if not teammates:
            return False
        msg_txt = f"🤵🏻 <b>Mafiya chati</b> ({esc(p.display_name)}):\n{esc(text[:500])}"
        for tm in teammates:
            await safe_send(bot, tm.user_id, msg_txt)
        return True

    async def handle_last_words(self, bot: Bot, sender_id: int, text: str) -> bool:
        game = self.get_user_game(sender_id)
        if not game or game.phase == GamePhase.ENDED:
            return False
        p = game.players.get(sender_id)
        if not p or not p.can_send_last_words:
            return False
        p.can_send_last_words = False
        await safe_send(
            bot,
            game.chat_id,
            f"O'limidan oldin kimdir, {user_link(p.user_id, p.display_name)} ni qichqirganini eshitdi:\n<i>«{esc(text[:300])}»</i>",
            message_thread_id=game.thread_id,
        )
        await safe_send(bot, sender_id, "✅ So'nggi so'zingiz guruhga yetkazildi.")
        return True

    # ═══════════════════ ASOSIY O'YIN SIKLI (FSM LOOP) ═══════════════════════
    async def _run_game_loop(self, bot: Bot, game: GameSession) -> None:
        try:
            # 1. LOBBY BOSQICHI (5s batch edit + 45s anti-scroll bump)
            last_edit = time.time()
            last_bump = time.time()
            while game.phase == GamePhase.LOBBY:
                rem = int(game.lobby_deadline - time.time())
                if rem <= 0:
                    break
                now = time.time()
                if game.lobby_dirty and (now - last_edit >= 4.5):
                    if game.lobby_msg_id:
                        await safe_edit(
                            bot, game.chat_id, game.lobby_msg_id,
                            format_lobby_text(game, rem),
                            build_lobby_kb(self._bot_username, game),
                        )
                    game.lobby_dirty = False
                    last_edit = now
                if now - last_bump >= 45.0 and rem > 12:
                    if game.lobby_msg_id:
                        await safe_delete(bot, game.chat_id, game.lobby_msg_id)
                    m = await safe_send(
                        bot, game.chat_id,
                        format_lobby_text(game, rem),
                        reply_markup=build_lobby_kb(self._bot_username, game),
                        message_thread_id=game.thread_id,
                    )
                    if m:
                        game.lobby_msg_id = m.message_id
                        await safe_pin(bot, game.chat_id, m.message_id)
                    last_bump = now
                try:
                    await asyncio.wait_for(game.phase_event.wait(), timeout=2.0)
                    game.phase_event.clear()
                    if len(game.players) >= int(game.settings.get("max_players", 24)) or time.time() >= game.lobby_deadline:
                        break
                except asyncio.TimeoutError:
                    pass

            if game.phase == GamePhase.ENDED:
                return

            if game.lobby_msg_id:
                await safe_unpin(bot, game.chat_id, game.lobby_msg_id)

            if len(game.players) < 4:
                cancel_txt = f"❌ <b>O'yin bekor qilindi:</b> kamida 4 ta o'yinchi kerak (qo'shildi: <b>{len(game.players)}/4</b>)."
                if game.lobby_msg_id:
                    await safe_edit(bot, game.chat_id, game.lobby_msg_id, cancel_txt)
                else:
                    await safe_send(bot, game.chat_id, cancel_txt, message_thread_id=game.thread_id)
                self._cleanup_game(game)
                return

            if game.lobby_msg_id:
                await safe_edit(bot, game.chat_id, game.lobby_msg_id, f"🎲 Ro'yxatdan o'tish yakunlandi! Jami: <b>{len(game.players)}</b> ta o'yinchi.")

            # 2. ROLLARNI TARQATISH
            game.started_at = time.time()
            ordered_roles: dict[int, str] = {}
            active_role_users: set[int] = set()
            allow_buffs = bool(game.settings.get("allow_buffs", True))
            for uid in game.player_order:
                u = await db.get_user(uid)
                if u.get("next_role") and u["next_role"] in ROLES:
                    ordered_roles[uid] = u["next_role"]
                elif allow_buffs and await db.consume_active_item(uid, "active_role"):
                    active_role_users.add(uid)

            assigned = assign_roles(game.player_order, game.settings, ordered_roles, active_role_users)
            bought_cnt = 0
            for uid, rk in assigned.items():
                game.players[uid].role = rk
                if uid in ordered_roles and rk == ordered_roles[uid]:
                    await db.set_next_role(uid, "")
                    bought_cnt += 1
                elif uid in active_role_users:
                    bought_cnt += 1

            if bought_cnt > 0:
                await safe_send(
                    bot,
                    game.chat_id,
                    f"🎒 <b>Bu o'yinning parda ortida:</b>\n🎎 {bought_cnt} o'yinchi o'ziga rol sotib oldi",
                    message_thread_id=game.thread_id,
                )

            await safe_send(
                bot, game.chat_id,
                "<b>O'yin boshlandi!</b>\n\n<i>Bir necha soniya ichida bot sizga rol va uning tavsifi bilan shaxsiy xabar yuboradi.</i>",
                reply_markup=bot_url_btn(self._bot_username, "Rolni ko'rish", style="primary", icon="drama"),
                message_thread_id=game.thread_id,
            )

            # Har bir o'yinchiga DM rol kartasini yuborish
            protect = bool(game.settings.get("protect_content", False))
            mafia_team = [p for p in game.players.values() if p.role in ("don", "mafia")]
            kom_players = [p for p in game.players.values() if p.role == "komissar"]
            grp_btn = InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="👥 Guruhga o'tish", url=game.chat_link)]]) if game.chat_link else None

            for p in game.players.values():
                rdef = ROLES[p.role]
                extra = ""
                if p.role in ("don", "mafia") and len(mafia_team) > 1:
                    mates = ", ".join(f"{x.display_name} ({ROLES[x.role].label})" for x in mafia_team if x.user_id != p.user_id)
                    extra = f"\n\n🤝 <b>Mafiya sheriklaringiz:</b> {esc(mates)}\n<i>(Tunda shu yerga yozsangiz xabaringiz sheriklaringizga yetkaziladi)</i>"
                elif p.role == "serjant" and kom_players:
                    knames = ", ".join(x.display_name for x in kom_players)
                    extra = f"\n\n🕵🏼 <b>Komissar Kattani:</b> {esc(knames)}"
                await safe_send(
                    bot,
                    p.user_id,
                    f"🎭 Sizning rolingiz: <b>{rdef.label}</b>\n\n{rdef.desc}{extra}",
                    reply_markup=grp_btn,
                    protect_content=protect,
                )

            # O'yinchilar lichkada o'z rolini o'qib olishi uchun yetarli pauza
            await asyncio.sleep(5.0)

            # 3. ASOSIY TUN ↔ KUN SIKLI (Top botlar kabi har bosqich o'zining to'liq taymerini kutadi!)
            while game.phase != GamePhase.ENDED:
                game.day_num += 1
                if time.time() - game.started_at > 7200:
                    break

                # ── TUN (to'liq night_time, masalan 45s) ──
                await self._phase_night(bot, game)
                if game.phase == GamePhase.ENDED:
                    return

                # ── TONG & HISOB-KITOB (GIF + O'limlar + Tiriklar bir vaqtda chiqadi!) ──
                winner_title, winners = await self._phase_morning(bot, game)
                if winner_title is not None:
                    await self._finish_game(bot, game, winner_title, winners)
                    return

                # ── KUNDUZGI MUHOKAMA (to'liq day_time, masalan 45s) ──
                game.phase = GamePhase.DAY
                game.phase_event.clear()
                day_sec = int(game.settings.get("day_time", 45))
                await safe_send(
                    bot, game.chat_id,
                    format_living_players(game, show_camps=True, footer=f"<i>Hozir kunduzgi muhokama vaqti ({day_sec} soniya)...</i>"),
                    message_thread_id=game.thread_id,
                )
                try:
                    await asyncio.wait_for(game.phase_event.wait(), timeout=day_sec)
                except asyncio.TimeoutError:
                    pass
                if game.phase == GamePhase.ENDED:
                    return
                winner_title, winners = check_winner(game)
                if winner_title is not None:
                    await self._finish_game(bot, game, winner_title, winners)
                    return

                # ── OVOZ BERISH (to'liq vote_time) + TASDIQLASH (to'liq confirm_time) ──
                await self._phase_vote_and_confirm(bot, game)
                if game.phase == GamePhase.ENDED:
                    return

                # G'olibni tekshirish
                winner_title, winners = check_winner(game)
                if winner_title is not None:
                    await self._finish_game(bot, game, winner_title, winners)
                    return

                await asyncio.sleep(1.0)

        except asyncio.CancelledError:
            pass
        except Exception as e:
            log.exception("Game loop error in chat %s: %s", game.chat_id, e)
            await safe_send(bot, game.chat_id, "⚠️ O'yinda kutilmagan texnik xatolik yuz berdi, partiya yakunlandi.", message_thread_id=game.thread_id)
        finally:
            self._cleanup_game(game)

    async def _pick_phase_gif(self, phase: str) -> tuple[Any, str, str]:
        """Tanlangan maxsus GIF (custom_night_gif / custom_day_gif) yoki 5 ta premium GIF'dan birini qaytaradi."""
        custom_fid = await db.get_meta(f"custom_{phase}_gif", "")
        if custom_fid:
            fallback = NIGHT_MEDIA if phase == "night" else DAY_MEDIA
            return fallback, custom_fid, f"custom_{phase}_gif"
        folder = NIGHT_MEDIA_DIR if phase == "night" else DAY_MEDIA_DIR
        files = sorted(folder.glob("*.mp4")) if folder.is_dir() else []
        chosen = random.choice(files) if files else (NIGHT_MEDIA if phase == "night" else DAY_MEDIA)
        meta_key = f"gif_fid:{phase}:{chosen.name}"
        cached = await db.get_meta(meta_key, "")
        return chosen, cached, meta_key

    async def _phase_night(self, bot: Bot, game: GameSession) -> None:
        game.phase = GamePhase.NIGHT
        game.night_actions.clear()
        game.pending_first_target.clear()
        game.pending_commissar_mode.clear()
        game.phase_event.clear()

        night_sec = int(game.settings.get("night_time", 45))
        media_path, cached_night, meta_key = await self._pick_phase_gif("night")
        _, new_fid = await safe_send_animation(
            bot,
            game.chat_id,
            media_path,
            cached_night or None,
            caption="🌃 <b>Tun</b>\n<i>Ko'chaga faqat jasur va qo'rqmas odamlar chiqishdi. Ertalab tirik qolganlarni sanaymiz...</i>",
            reply_markup=bot_url_btn(self._bot_username, "Botga o'tish", style="primary", icon="bot"),
            message_thread_id=game.thread_id,
        )
        if new_fid and new_fid != cached_night:
            await db.set_meta(meta_key, new_fid)

        await safe_send(
            bot, game.chat_id,
            format_living_players(game, show_camps=False, footer=f"<i>Tonggacha {night_sec} soniya qoldi.</i>"),
            message_thread_id=game.thread_id,
        )

        # Faol rollarga DM'da tugmalar yuborish
        allow_kom_kill = bool(game.settings.get("allow_commissar_kill", True))
        if game.day_num == 1 and not bool(game.settings.get("allow_first_night_kill", True)):
            allow_kom_kill = False

        for p in game.living_players():
            rdef = ROLES[p.role]
            if not rdef.has_night_action:
                continue
            if p.role == "komissar":
                kb = build_commissar_mode_kb(game, allow_kill=allow_kom_kill)
                m = await safe_send(bot, p.user_id, rdef.night_prompt, reply_markup=kb)
            else:
                inc_self = rdef.can_self_target
                if p.role == "doktor" and p.self_healed:
                    inc_self = False
                if p.role == "gazabkor" and not any(
                    m in game.players and game.players[m].alive for m in p.gazabkor_marks
                ):
                    inc_self = False
                excl: set[int] = set()
                if p.role in ("mashuqa", "daydi", "tansoqchi") and p.last_target:
                    excl.add(p.last_target)
                if p.role in ("don", "mafia"):
                    for other in game.living_players():
                        if other.role in ("don", "mafia"):
                            excl.add(other.user_id)
                kb = build_target_kb(game, p.user_id, "night", include_self=inc_self, exclude_ids=excl)
                m = await safe_send(bot, p.user_id, rdef.night_prompt, reply_markup=kb)
            if m:
                p.active_dm_msg_id = m.message_id

        try:
            await asyncio.wait_for(game.phase_event.wait(), timeout=night_sec)
        except asyncio.TimeoutError:
            pass

    async def _phase_morning(self, bot: Bot, game: GameSession) -> tuple[str | None, list[PlayerState]]:
        res = await resolve_night(game, db.consume_active_item)

        # Rais sovg'alarini bazaga yozish
        for uid, (dol, dia) in res.gift_rewards.items():
            await db.add_balance(uid, dollars=dol, diamonds=dia)

        # Tong GIF'i
        day_path, cached_day, day_meta_key = await self._pick_phase_gif("day")
        _, new_fid = await safe_send_animation(
            bot,
            game.chat_id,
            day_path,
            cached_day or None,
            caption=f"🏙 <b>{game.day_num}-kun</b>\n<i>Shamollar tundagi mish-mishlarni butun shaharga yetkazmoqda...</i>",
            message_thread_id=game.thread_id,
        )
        if new_fid and new_fid != cached_day:
            await db.set_meta(day_meta_key, new_fid)

        show_roles = bool(game.settings.get("show_roles_on_death", True))
        death_lines: list[str] = []

        # O'limlarni qo'llash
        for vid, klabels in res.deaths.items():
            vp = game.players.get(vid)
            if not vp or not vp.alive:
                continue
            vp.alive = False
            vp.can_send_last_words = True
            role_txt = f"<b>{ROLES[vp.role].label}</b> " if show_roles else ""
            killers_txt = ", ".join(f"<b>{k}</b>" for k in klabels)
            death_lines.append(
                f"Tunda {role_txt}{user_link(vp.user_id, vp.display_name)} vahshiylarcha o'ldirildi...\n"
                f"<i>Aytishlaricha, unikiga {killers_txt} kelgan.</i>"
            )
            await safe_send(
                bot,
                vp.user_id,
                "💀 <b>Siz tunda halok bo'ldingiz!</b>\nAgar istasangiz, shu yerga 1 ta <b>so'nggi so'z</b> yozib qoldirishingiz mumkin — bot uni guruhga chiqaradi.",
            )

        # AFK o'limlar
        for auid in res.afk_deaths:
            ap = game.players.get(auid)
            if ap and ap.alive:
                ap.alive = False
                role_txt = f"<b>{ROLES[ap.role].label}</b> " if show_roles else ""
                death_lines.append(
                    f"Aholidan kimdir {role_txt}{user_link(ap.user_id, ap.display_name)} o'limidan oldin:\n"
                    f"<i>«Men o'yin paytida boshqa uxlamayma-a-a-n!»</i> deb qichqirganini eshitgan."
                )

        if death_lines:
            await safe_send(
                bot,
                game.chat_id,
                "\n\n".join(death_lines),
                message_thread_id=game.thread_id,
            )
        else:
            await safe_send(
                bot,
                game.chat_id,
                "<i>Ishonish qiyin, lekin bu tunda hech kim o'lmadi...</i>",
                message_thread_id=game.thread_id,
            )

        # Rol almashuvlari va fosh e'lonlari
        promo_notes, promo_dms = promote_successors(game)
        all_notes = res.group_announcements + promo_notes
        if all_notes:
            await safe_send(bot, game.chat_id, "\n".join(all_notes), message_thread_id=game.thread_id)
        for puid, ptxt in promo_dms:
            res.add_dm(puid, ptxt)

        # Shaxsiy DM xabarnomalar
        for uid, msgs in res.dm_notices.items():
            await safe_send(bot, uid, "\n\n".join(msgs))

        return check_winner(game)

    async def _phase_vote_and_confirm(self, bot: Bot, game: GameSession) -> None:
        game.phase = GamePhase.VOTE
        game.day_votes.clear()
        game.vote_batch_lines.clear()
        game.phase_event.clear()

        vote_sec = int(game.settings.get("vote_time", 35))
        await safe_send(
            bot, game.chat_id,
            f"<b>Aybdorlarni aniqlash va jazolash vaqti keldi.</b>\n<i>Ovoz berish uchun {vote_sec} soniya.</i>",
            reply_markup=bot_url_btn(self._bot_username, "Ovoz berish", style="primary", icon="vote_shield"),
            message_thread_id=game.thread_id,
        )

        for p in game.living_players():
            if p.blocked_today:
                continue
            kb = build_target_kb(game, p.user_id, "vote", include_self=False, allow_skip=True)
            await safe_send(bot, p.user_id, "⚖️ Kimni osish kerak deb hisoblaysiz?", reply_markup=kb)

        # Ovoz berish davomida har 2.5 soniyada guruhga jamlangan ovozlarni chiqaramiz (Anti-FloodWait!)
        end_at = time.time() + vote_sec
        while time.time() < end_at:
            if game.vote_batch_lines:
                chunk = "\n".join(game.vote_batch_lines)
                game.vote_batch_lines.clear()
                await safe_send(bot, game.chat_id, chunk, message_thread_id=game.thread_id)
            rem = end_at - time.time()
            if rem <= 0:
                break
            try:
                await asyncio.wait_for(game.phase_event.wait(), timeout=min(2.5, rem))
                break
            except asyncio.TimeoutError:
                pass

        if game.phase == GamePhase.ENDED:
            return
        if game.vote_batch_lines:
            await safe_send(bot, game.chat_id, "\n".join(game.vote_batch_lines), message_thread_id=game.thread_id)
            game.vote_batch_lines.clear()

        # Ovoz hisoblash (Janob & Mer = 2x ovoz; "Hech kimni osmaslik" ham to'liq ovoz sifatida hisoblanadi!)
        tally: dict[int, int] = {}
        skip_votes: int = 0
        for vid, tid in game.day_votes.items():
            vp = game.players.get(vid)
            if not vp or not vp.alive:
                continue
            weight = 2 if vp.role in ("janob", "mer") else 1
            if not tid:
                skip_votes += weight
                continue
            if tid not in game.players or not game.players[tid].alive:
                continue
            tally[tid] = tally.get(tid, 0) + weight

        if not tally:
            await safe_send(
                bot, game.chat_id,
                "<b>Ovoz berish yakunlandi:</b>\n<i>Aholi bugun hech kimni osmaslikka qaror qildi.</i>",
                message_thread_id=game.thread_id,
            )
            return

        max_v = max(tally.values())
        if skip_votes >= max_v:
            await safe_send(
                bot, game.chat_id,
                "<b>Ovoz berish yakunlandi:</b>\n<i>Ko'pchilik hech kimni osmaslikni tanladi — bugun hech kim jazolanmaydi.</i>",
                message_thread_id=game.thread_id,
            )
            return

        leaders = [tid for tid, v in tally.items() if v == max_v]
        if len(leaders) != 1:
            await safe_send(
                bot, game.chat_id,
                "<b>Ovoz berish yakunlandi:</b>\n<i>Aholi kelisha olmadi... Kelisha olmaslik oqibatida hech kim osilmadi.</i>",
                message_thread_id=game.thread_id,
            )
            return

        # 2-BOSQICH: 👍 / 👎 TASDIQLASH
        game.phase = GamePhase.CONFIRM
        game.nominee_id = leaders[0]
        game.confirm_yes.clear()
        game.confirm_no.clear()
        nom = game.players[game.nominee_id]
        conf_sec = int(game.settings.get("confirm_time", 25))

        cmsg = await safe_send(
            bot, game.chat_id,
            f"<b>Rostdan ham {user_link(nom.user_id, nom.display_name)} ni osmoqchimisiz?</b>\n<i>Ovoz berish uchun {conf_sec} soniya.</i>",
            reply_markup=build_confirm_kb(game),
            message_thread_id=game.thread_id,
        )
        if cmsg:
            game.confirm_msg_id = cmsg.message_id

        game.phase_event.clear()
        try:
            await asyncio.wait_for(game.phase_event.wait(), timeout=conf_sec)
        except asyncio.TimeoutError:
            pass
        if game.phase == GamePhase.ENDED or not nom.alive:
            return
        if cmsg:
            await safe_edit(
                bot, game.chat_id, cmsg.message_id,
                f"<b>{user_link(nom.user_id, nom.display_name)} bo'yicha ovoz berish yakunlandi.</b>",
            )

        # Janob / Mer vaznini tasdiqlashda ham hisoblaymiz
        yes_score = sum(2 if game.players[u].role in ("janob", "mer") else 1 for u in game.confirm_yes if u in game.players)
        no_score = sum(2 if game.players[u].role in ("janob", "mer") else 1 for u in game.confirm_no if u in game.players)

        if yes_score <= no_score:
            await safe_send(
                bot, game.chat_id,
                f"<b>Ovoz berish natijalari:</b>\n{yes_score} 👍  |  {no_score} 👎\n\n<i>Aholi kelisha olmadi — {user_link(nom.user_id, nom.display_name)} osilmadi.</i>",
                message_thread_id=game.thread_id,
            )
            return

        # ⚖️ Osilishdan himoya buffi tekshiruvi
        if bool(game.settings.get("allow_buffs", True)) and not nom.vote_shield_used:
            if await db.consume_active_item(nom.user_id, "vote_shield"):
                nom.vote_shield_used = True
                await safe_send(
                    bot, game.chat_id,
                    f"<b>Ovoz berish natijalari:</b>\n{yes_score} 👍  |  {no_score} 👎\n\n⚖️ <b>Osilishdan himoya</b> {user_link(nom.user_id, nom.display_name)} ni dordan qutqarib qoldi!",
                    message_thread_id=game.thread_id,
                )
                return

        # Osish ijrosi
        nom.alive = False
        nom.can_send_last_words = True
        show_roles = bool(game.settings.get("show_roles_on_death", True))
        role_reveal = f"\nU <b>{ROLES[nom.role].label}</b> edi." if show_roles else ""
        await safe_send(
            bot, game.chat_id,
            f"<b>Ovoz berish natijalari:</b>\n{yes_score} 👍  |  {no_score} 👎\n\n"
            f"{user_link(nom.user_id, nom.display_name)} <i>o'tkazilgan kunduzgi yig'ilishda osildi!</i>{role_reveal}",
            message_thread_id=game.thread_id,
        )
        await safe_send(
            bot,
            nom.user_id,
            "💀 <b>Siz kunduzgi yig'ilishda osildingiz!</b>\nAgar istasangiz, shu yerga 1 ta <b>so'nggi so'z</b> yozib qoldirishingiz mumkin — bot uni guruhga chiqaradi.",
        )

        # Suitsid osilsa — g'alaba + 👍 bosgan tinch aholiga tanga jarimasi!
        if nom.role == "suidsid":
            nom.lynched_suidsid_won = True
            for uid in game.confirm_yes:
                vp = game.players.get(uid)
                if vp and ROLES[vp.role].camp == Camp.TOWN:
                    vp.voted_suidsid_lynch = True
            if show_roles:
                await safe_send(
                    bot, game.chat_id,
                    "🤦🏼 <b>Tabriklaymiz, shahar Suitsidni osdi!</b> U mamnun, mafiya ham. Tinch aholi esa 1 kun va tangasidan ayrildi...",
                    message_thread_id=game.thread_id,
                )

        # Kamikadze / Afsungar qasosi — DARHOL ijro etiladi!
        if nom.role in ("kamikadze", "afsungar"):
            game.pending_revenge_actor = nom.user_id
            game.pending_revenge_target = None
            game.phase_event.clear()
            kb = build_target_kb(game, nom.user_id, "rev", include_self=False, allow_skip=False)
            await safe_send(
                bot, nom.user_id,
                f"{ROLES[nom.role].emoji} <b>Sizni osishdi!</b> O'zingiz bilan birga kimni olib ketasiz? (15 soniya)",
                reply_markup=kb,
            )
            try:
                await asyncio.wait_for(game.phase_event.wait(), timeout=15)
            except asyncio.TimeoutError:
                pass
            rev_tid = game.pending_revenge_target
            game.pending_revenge_actor = None
            game.pending_revenge_target = None
            if rev_tid and rev_tid in game.players and game.players[rev_tid].alive:
                rt = game.players[rev_tid]
                rt.alive = False
                rt.can_send_last_words = True
                rt_role = f" ({ROLES[rt.role].label})" if show_roles else ""
                await safe_send(
                    bot,
                    game.chat_id,
                    f"💣 <b>{ROLES[nom.role].label}</b> {user_link(nom.user_id, nom.display_name)} o'limi oldidan "
                    f"{user_link(rt.user_id, rt.display_name)}{rt_role} ni ham o'zi bilan olib ketdi!",
                    message_thread_id=game.thread_id,
                )
                await safe_send(
                    bot,
                    rt.user_id,
                    f"💥 <b>{ROLES[nom.role].label} sizni o'zi bilan olib ketdi!</b>\n1 ta so'nggi so'z yozib qoldirishingiz mumkin.",
                )

        promo_notes, promo_dms = promote_successors(game)
        if promo_notes:
            await safe_send(bot, game.chat_id, "\n".join(promo_notes), message_thread_id=game.thread_id)
        for puid, ptxt in promo_dms:
            await safe_send(bot, puid, ptxt)

    async def _finish_game(self, bot: Bot, game: GameSession, winner_title: str, winners: list[PlayerState]) -> None:
        game.phase = GamePhase.ENDED
        duration = int(time.time() - game.started_at)
        await db.inc_group_games(game.chat_id)

        await safe_send(
            bot, game.chat_id,
            format_game_over(game, winner_title, winners, duration),
            message_thread_id=game.thread_id,
        )

        # Mukofotlarni hisoblash va tarqatish
        allow_buffs = bool(game.settings.get("allow_buffs", True))
        event_2x = (await db.get_meta("event_2x", "0")) == "1"
        win_ids = {p.user_id for p in winners}

        for p in game.players.values():
            won = p.user_id in win_ids
            if not allow_buffs:
                reward = 0
            elif won and p.voted_suidsid_lynch and ROLES[p.role].camp == Camp.TOWN:
                reward = 0
                await safe_send(
                    bot, p.user_id,
                    "⚠️ Jamoangiz yutdi, lekin tanga berilmadi: chunki siz <b>🤦🏼 Suitsid</b>ni osishga 👍 ovoz bergandingiz!",
                )
            else:
                base = WIN_REWARD_DOLLARS if won else LOSE_REWARD_DOLLARS
                u = await db.get_user(p.user_id)
                mult = 1
                if u["pro_tier"] in PRO_TIERS:
                    mult = max(mult, PRO_TIERS[u["pro_tier"]]["mult"])
                elif NEWS_CHANNEL and await is_channel_member(bot, NEWS_CHANNEL, p.user_id):
                    mult = max(mult, 2)
                if event_2x:
                    mult *= 2
                reward = base * mult
                await safe_send(
                    bot, p.user_id,
                    f"{'🏆 G‘alaba!' if won else '🎮 O‘yin yakunlandi.'}\n➕ Mukofot: <b>+{reward} 💵</b> (×{mult})",
                )
            await db.record_game_result(p.user_id, won=won, reward_dollars=reward)

        # 6+ o'yinchili partiyada g'oliblar orasidan 1 omadli kishiga +1 💎 sovg'a!
        if allow_buffs and len(game.players) >= 6 and winners:
            lucky_w = random.choice(winners)
            await db.add_balance(lucky_w.user_id, diamonds=1)
            await safe_send(
                bot,
                game.chat_id,
                f"🎁 G'oliblar orasida sovg'alar ulashdik va {user_link(lucky_w.user_id, lucky_w.display_name)} <b>+1 💎</b> oldi!",
                message_thread_id=game.thread_id,
            )

        self._cleanup_game(game)


manager = GameManager()

# ============================================================================
# © Abdurazokov (https://t.me/incsuz)
# ============================================================================
