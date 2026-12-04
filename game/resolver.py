# ============================================================================
# Muallif / Yaratuvchi: Abdurazokov (https://t.me/incsuz)
# ============================================================================
"""Qat'iy 1..10+ tartibli tungi hisob-kitob dvijogi (Night Resolution Engine) va G'olib tekshiruvchi."""
from __future__ import annotations

__author__ = "Abdurazokov"
__source__ = "Yaratuvchi: Abdurazokov (https://t.me/incsuz)"

import random
from dataclasses import dataclass, field

from game.models import GameSession, PlayerState
from game.roles import Camp, ROLES
from utils.tg_safe import esc


@dataclass
class NightResolutionResult:
    deaths: dict[int, list[str]] = field(default_factory=dict)   # victim_uid -> [killer_labels]
    group_announcements: list[str] = field(default_factory=list) # Rol almashuvi, fosh qilish, portlash
    dm_notices: dict[int, list[str]] = field(default_factory=dict)  # uid -> [private messages]
    afk_deaths: list[int] = field(default_factory=list)
    gift_rewards: dict[int, tuple[int, int]] = field(default_factory=dict)  # uid -> (dollars, diamonds)

    def add_dm(self, uid: int, text: str) -> None:
        self.dm_notices.setdefault(uid, []).append(text)

    def add_death(self, uid: int, killer_label: str) -> None:
        self.deaths.setdefault(uid, [])
        if killer_label not in self.deaths[uid]:
            self.deaths[uid].append(killer_label)


async def resolve_night(game: GameSession, consume_item_cb) -> NightResolutionResult:
    """
    True Mafia + O'zbek botlari qat'iy ketma-ketligi:
      1. Kamikadze / Afsungar kunduzgi osilish qasosi
      2. Ma'shuqa (Любовница) bloki
      3. Tansoqchi (Телохранитель) himoyasi
      4. Mafiya + Don (2x ovoz) qotilligi
      5. Yakka qotillar (Manyak, Yollanma qotil, Afsungar, G'azabkor, Komissar otishi)
      6. Oyna reflect, Bo'ri transformatsiya, Sehrgar immuniteti, Afsungar mutual-kill,
         Omadli 2/3, 🛡/⛑/🔫 buff fizikasi
      7. Advokat himoyasi + 📁 Soxta hujjat
      8. Tekshiruvlar (Komissar, Sotqin, Jurnalist, Don)
      9. Doktor davosi (eng oxiri — har qanday o'limni bekor qiladi + Ma'shuqa blokini yechadi!)
     10. Daydi mehmonlari + Aferist ovoz soxtalashtirish + Vositachi rol almashuvi + Rais sovg'asi
     11. AFK o'limi (ketma-ket 2 tun harakatsiz faol rol)
    """
    res = NightResolutionResult()
    actions = game.night_actions
    allow_buffs = bool(game.settings.get("allow_buffs", True))

    # Yangi tun uchun oldingi kun bloklarini tozalaymiz
    for p in game.living_players():
        p.blocked_today = False
        p.spoof_target = None

    # Mehmonlar xaritasi (Daydi uchun): target_uid -> set(visitor_uid)
    visitors: dict[int, set[int]] = {}

    async def record_visit(actor_id: int, target_id: int | None) -> None:
        if not target_id or actor_id == target_id:
            return
        visitors.setdefault(target_id, set()).add(actor_id)

    # ── 1. AFK tekshiruvi (faol rol 2 kecha ketma-ket yurmasa o'ladi) ────────
    for p in game.living_players():
        rdef = ROLES[p.role]
        if rdef.has_night_action:
            if p.user_id not in actions:
                p.afk_nights += 1
                if p.afk_nights >= 2:
                    res.afk_deaths.append(p.user_id)
            else:
                p.afk_nights = 0

    # ── 2. Ma'shuqa bloki ────────────────────────────────────────────────────
    blocked_uids: set[int] = set()
    mashuqa_uid: int | None = None
    for uid, act in actions.items():
        if act.role == "mashuqa" and act.action == "block" and act.target_id:
            mashuqa_uid = uid
            target = game.players.get(act.target_id)
            if target and target.alive:
                blocked_uids.add(target.user_id)
                target.blocked_today = True
                game.players[uid].last_target = target.user_id
                await record_visit(uid, target.user_id)
                res.add_dm(
                    target.user_id,
                    "💃 <b>Ma'shuqa</b> sizni chalg'itib ketdi! Tungi yurishingiz bekor bo'ldi va ertaga ovoz bera olmaysiz.",
                )

    def is_blocked(uid: int) -> bool:
        return uid in blocked_uids

    # ── 3. Tansoqchi himoyasi (guarded_target -> bodyguard_uid) ──────────────
    guard_map: dict[int, int] = {}
    for uid, act in actions.items():
        if act.role == "tansoqchi" and act.action == "guard" and act.target_id and not is_blocked(uid):
            target = game.players.get(act.target_id)
            if target and target.alive and target.user_id != uid:
                guard_map[target.user_id] = uid
                game.players[uid].last_target = target.user_id
                await record_visit(uid, target.user_id)

    # ── 4. Hujumlarni yig'ish: list of (attacker_uid, attacker_role_key, target_uid, is_heavy_killer) ──
    attacks: list[tuple[int | None, str, int, bool]] = []

    # 4a. Kamikadze / Afsungar kunduzgi osilish qasosi (Ma'shuqa bloklay olmaydi!)
    if game.pending_revenge_actor and game.pending_revenge_target:
        rev_actor = game.players.get(game.pending_revenge_actor)
        rev_target = game.players.get(game.pending_revenge_target)
        if rev_actor and rev_target and rev_target.alive:
            attacks.append((rev_actor.user_id, rev_actor.role, rev_target.user_id, True))
        game.pending_revenge_actor = None
        game.pending_revenge_target = None

    # 4b. Mafiya + Don ovoz berishi (Don = 2, Mafia = 1)
    don_player = next((p for p in game.living_players() if p.role == "don"), None)
    mafia_votes: dict[int, int] = {}
    don_target: int | None = None
    for uid, act in actions.items():
        if act.role in ("don", "mafia") and act.action == "kill" and act.target_id:
            if act.role == "don":
                don_target = act.target_id
                mafia_votes[act.target_id] = mafia_votes.get(act.target_id, 0) + 2
            elif not is_blocked(uid):
                mafia_votes[act.target_id] = mafia_votes.get(act.target_id, 0) + 1

    mafia_victim: int | None = None
    if mafia_votes:
        max_v = max(mafia_votes.values())
        leaders = [tid for tid, v in mafia_votes.items() if v == max_v]
        if len(leaders) == 1:
            mafia_victim = leaders[0]
        elif don_target in leaders:
            mafia_victim = don_target

    if mafia_victim and don_player:
        # Agar Donni Ma'shuqa bloklagan bo'lsa (va qurbon Ma'shuqaning o'zi bo'lmasa) — butun mafiya hujumi bekor!
        if is_blocked(don_player.user_id) and mafia_victim != mashuqa_uid:
            res.add_dm(don_player.user_id, "💃 Ma'shuqa sizni bloklagani uchun mafiya bu kecha hujum qila olmadi!")
        else:
            attacks.append((don_player.user_id, "don", mafia_victim, False))
            await record_visit(don_player.user_id, mafia_victim)

    # 4c. Boshqa qotillar (Manyak, Yollanma, Afsungar, Komissar otishi, G'azabkor)
    for uid, act in actions.items():
        if is_blocked(uid):
            continue
        if act.role == "manyak" and act.action == "kill" and act.target_id:
            attacks.append((uid, "manyak", act.target_id, True))
            await record_visit(uid, act.target_id)
        elif act.role == "yollanma" and act.action == "kill" and act.target_id:
            attacks.append((uid, "yollanma", act.target_id, True))
            await record_visit(uid, act.target_id)
        elif act.role == "afsungar" and act.action == "kill" and act.target_id:
            attacks.append((uid, "afsungar", act.target_id, False))
            await record_visit(uid, act.target_id)
        elif act.role == "komissar" and act.action == "kill" and act.target_id:
            attacks.append((uid, "komissar", act.target_id, False))
            await record_visit(uid, act.target_id)
        elif act.role == "gazabkor":
            gp = game.players[uid]
            if act.action == "explode" or act.target_id == uid:
                # PORTLASH — faqat kamida 1 ta tirik belgilangan nishon bo'lsa!
                living_marks = [
                    m for m in list(gp.gazabkor_marks)
                    if m in game.players and game.players[m].alive
                ]
                if not living_marks:
                    res.add_dm(uid, "⚠️ Hali hech kim belgilanmagan — portlash amalga oshmadi.")
                else:
                    for mark_uid in living_marks:
                        attacks.append((uid, "gazabkor", mark_uid, True))
                    gp.gazabkor_marks.clear()
                    if len(living_marks) >= 2:
                        gp.gazabkor_won = True
                    res.group_announcements.append(f"💥 <b>🧌 G'azabkor</b> barcha belgilangan nishonlarni portlatib yubordi!")
            elif act.target_id:
                gp.gazabkor_marks.add(act.target_id)
                await record_visit(uid, act.target_id)
                res.add_dm(uid, f"🧌 Nishon belgilandi! Jami belgilanganlar: <b>{len(gp.gazabkor_marks)}</b> ta.")

    # ── 5. Hujumlarni hisoblash (Tansoqchi, Bo'ri, Oyna, Sehrgar, Afsungar, Bufflar) ──
    # Avval Tansoqchi himoyasini qo'llab, yakuniy nishonlar bo'yicha zarba sonini sanaymiz
    resolved_attacks: list[tuple[int | None, str, int, bool]] = []
    guard_notified: set[int] = set()
    for attacker_uid, attacker_role, target_uid, is_heavy in attacks:
        victim = game.players.get(target_uid)
        if not victim or not victim.alive:
            continue
        if target_uid in guard_map and attacker_uid != guard_map[target_uid]:
            bg_uid = guard_map[target_uid]
            bg = game.players.get(bg_uid)
            if bg and bg.alive:
                if target_uid not in guard_notified:
                    guard_notified.add(target_uid)
                    res.add_dm(target_uid, "🛡 <b>Tansoqchi</b> sizga otilgan o'qni o'ziga qabul qilib hayotingizni saqlab qoldi!")
                target_uid = bg_uid
        resolved_attacks.append((attacker_uid, attacker_role, target_uid, is_heavy))

    # Bir nishonga nechta hujum tushayotganini sanaymiz (🛡 2+ hujumdan qutqarmaydi)
    target_hit_counts: dict[int, int] = {}
    for _, _, tid, _ in resolved_attacks:
        target_hit_counts[tid] = target_hit_counts.get(tid, 0) + 1

    pending_kills: dict[int, list[str]] = {}  # uid -> [killer_label]
    afsungar_attackers: dict[int, list[int]] = {}  # afsungar_uid -> [attacker_uid]

    for attacker_uid, attacker_role, target_uid, is_heavy in resolved_attacks:
        victim = game.players.get(target_uid)
        if not victim or not victim.alive:
            continue

        killer_label = ROLES[attacker_role].label
        att_player = game.players.get(attacker_uid) if attacker_uid else None

        # 5b. Bo'ri transformatsiyasi (Don -> Mafia, Komissar -> Serjant)
        if victim.role == "bori":
            if attacker_role == "don":
                victim.role = "mafia"
                res.group_announcements.append("🐺 <b>Bo'ri</b> tunda <b>🤵🏼 Mafia</b> ga aylandi!")
                res.add_dm(victim.user_id, "🐺 Don sizga hujum qildi — siz <b>🤵🏼 Mafia</b> safiga qo'shildingiz!")
                continue
            elif attacker_role == "komissar":
                victim.role = "serjant"
                res.group_announcements.append("🐺 <b>Bo'ri</b> tunda <b>👮🏼 Serjant</b> ga aylandi!")
                res.add_dm(victim.user_id, "🐺 Komissar sizga hujum qildi — siz <b>👮🏼 Serjant</b> ga aylandingiz!")
                continue

        # 5c. Oyna (Reflect) — zarba tirik hujumchiga qaytadi!
        if victim.role == "oyna" and attacker_uid and attacker_uid != victim.user_id:
            res.add_dm(victim.user_id, f"🪞 Sizga <b>{killer_label}</b> hujum qildi, lekin zarba uning o'ziga qaytdi!")
            if att_player and att_player.alive:
                pending_kills.setdefault(attacker_uid, []).append(ROLES["oyna"].label)
                res.group_announcements.append(
                    f"🪞 Bugun <b>{killer_label}</b> Oynaga hujum qildi, lekin zarba o'ziga qaytib halok bo'ldi!"
                )
            continue

        # 5d. Sehrgar — oddiy hujumlardan o'lmaydi (faqat G'azabkor o'ldira oladi)
        if victim.role == "sehrgar" and attacker_role != "gazabkor":
            res.add_dm(victim.user_id, f"🧙 <b>{killer_label}</b> sizga hujum qildi, lekin sehringiz uni qaytarib yubordi!")
            if att_player and att_player.alive and attacker_uid != victim.user_id:
                pending_kills.setdefault(attacker_uid, []).append(ROLES["sehrgar"].label)
                res.group_announcements.append(
                    f"🧙 Bugun <b>{killer_label}</b> Sehrgarni o'ldirishga urindi, lekin <b>🧙 Sehrgar</b> uni o'ldirdi!"
                )
            continue

        # 5e. Omadli — 1 marta 2/3 ehtimol bilan tirik qoladi
        if victim.role == "omadli" and not victim.lucky_used:
            victim.lucky_used = True
            if random.random() < (2 / 3):
                res.add_dm(victim.user_id, "🤞🏼 <b>Omadingiz keldi!</b> Tungi suiqasddan tirik qoldingiz!")
                res.group_announcements.append("💫 <i>O'yinchilardan birining omadi keldi va omon qoldi!</i>")
                continue

        # 5f. ⛑ Qotildan himoya (Manyak / Yollanma qotil / G'azabkor hujumiga qarshi)
        if allow_buffs and is_heavy and not victim.killer_shield_used:
            if await consume_item_cb(victim.user_id, "killer_shield"):
                victim.killer_shield_used = True
                res.add_dm(victim.user_id, "⛑ <b>Qotildan himoya</b> sizni tungi hujumdan saqlab qoldi!")
                res.group_announcements.append("💫 <i>Kimdir himoyasini ishlatdi!</i>")
                continue

        # 5g. 🛡 Oddiy Himoya va 🔫 Aqlli o'q (Smart Bullet faqat nishonda himoya bo'lganda sarflanadi!)
        if allow_buffs and not is_heavy and not victim.shield_used and target_hit_counts.get(victim.user_id, 1) == 1:
            if await consume_item_cb(victim.user_id, "shield"):
                victim.shield_used = True
                # Hujumchida 🔫 Aqlli o'q bo'lsa, u aynan shu himoyani teshib o'tish uchun ishga tushadi!
                if att_player and attacker_role in ("don", "komissar") and not att_player.rifle_used and await consume_item_cb(att_player.user_id, "rifle"):
                    att_player.rifle_used = True
                    res.add_dm(att_player.user_id, "🔫 <b>Aqlli o'q</b> ishga tushdi va nishonning 🛡 Himoyasini teshib o'tdi!")
                    res.add_dm(victim.user_id, "🔫 Hujumchining <b>Aqlli o'qi</b> sizning 🛡 Himoyangizni teshib o'tdi!")
                else:
                    res.add_dm(victim.user_id, "🛡 <b>Himoya (Bronjilet)</b> sizni tungi o'qdan saqlab qoldi!")
                    res.group_announcements.append("💫 <i>Kimdir himoyasini ishlatdi!</i>")
                    continue

        pending_kills.setdefault(victim.user_id, []).append(killer_label)
        if victim.role == "afsungar" and att_player and att_player.alive and attacker_uid != victim.user_id:
            afsungar_attackers.setdefault(victim.user_id, []).append(attacker_uid)

    # ── 6. Advokat himoyasi ──────────────────────────────────────────────────
    lawyer_shielded: set[int] = set()
    for uid, act in actions.items():
        if act.role == "advokat" and act.action == "defend" and act.target_id and not is_blocked(uid):
            tp = game.players.get(act.target_id)
            if tp and tp.alive:
                await record_visit(uid, tp.user_id)
                if ROLES[tp.role].camp == Camp.MAFIA:
                    lawyer_shielded.add(tp.user_id)

    async def apparent_role_for_check(target: PlayerState, checker_role: str = "komissar") -> str:
        """Tekshiruvda ko'rinadigan rol (Advokat, Suitsid, Bo'ri, 📁 Hujjat qoidalari)."""
        if target.user_id in lawyer_shielded:
            return "tinch"
        if allow_buffs and ROLES[target.role].camp != Camp.TOWN and not target.docs_used:
            if await consume_item_cb(target.user_id, "docs"):
                target.docs_used = True
                res.add_dm(target.user_id, "📁 <b>Soxta hujjatingiz</b> ishga tushdi — tekshiruvchi sizni 'Tinch aholi' deb ko'rdi!")
                return "tinch"
        if target.role == "bori":
            return "tinch"
        if target.role == "suidsid":
            return "don" if checker_role == "komissar" else "suidsid"
        return target.role

    # ── 7. Tekshiruvlar (Komissar, Sotqin, Jurnalist) ────────────────────────
    sergeants = [p for p in game.living_players() if p.role == "serjant"]
    for uid, act in actions.items():
        if is_blocked(uid):
            continue
        if act.role == "komissar" and act.action == "check" and act.target_id:
            tp = game.players.get(act.target_id)
            if tp and tp.alive:
                await record_visit(uid, tp.user_id)
                seen_rk = await apparent_role_for_check(tp, "komissar")
                seen_label = ROLES[seen_rk].label
                res.add_dm(uid, f"🔍 Tekshiruv natijasi: <b>{esc(tp.display_name)}</b> — <b>{seen_label}</b>")
                res.add_dm(tp.user_id, "🕵🏼 Kimdir sizning rolingiz bilan qattiq qiziqib ketdi...")
                for sg in sergeants:
                    res.add_dm(sg.user_id, f"👮🏼 Komissar tekshiruvi: <b>{esc(tp.display_name)}</b> — <b>{seen_label}</b>")

        elif act.role == "sotqin" and act.action == "check" and act.target_id:
            tp = game.players.get(act.target_id)
            if tp and tp.alive:
                await record_visit(uid, tp.user_id)
                seen_rk = await apparent_role_for_check(tp, "sotqin")
                if seen_rk in ("don", "mafia", "manyak", "yollanma"):
                    res.group_announcements.append(
                        f"🤓 <b>Sotqin</b> tunda muhim sirni fosh qildi: <b>{esc(tp.display_name)}</b> — <b>{ROLES[seen_rk].label}</b>!"
                    )
                else:
                    res.group_announcements.append("🤓 <b>Sotqin</b>ning tungi izlanishlari zoya ketdi...")
                    res.add_dm(uid, f"🤓 <b>{esc(tp.display_name)}</b> dan shubhali dalil topilmadi.")

        elif act.role == "jurnalist" and act.action == "compare" and act.target_id and act.target2_id:
            t1 = game.players.get(act.target_id)
            t2 = game.players.get(act.target2_id)
            if t1 and t2 and t1.alive and t2.alive:
                await record_visit(uid, t1.user_id)
                await record_visit(uid, t2.user_id)
                # 🎭 Maska Jurnalist ko'zidan ham yashiradi (faqat Jurnalist tekshirgandagina sarflanadi!)
                masked = False
                if allow_buffs:
                    for tgt in (t1, t2):
                        if not tgt.mask_used and await consume_item_cb(tgt.user_id, "mask"):
                            tgt.mask_used = True
                            masked = True
                            res.add_dm(tgt.user_id, "🎭 <b>Maskangiz</b> ishga tushdi — Jurnalist sizdan intervyu ololmadi!")
                            break
                if masked:
                    res.add_dm(uid, "🎭 Nishonlardan biri <b>Maska</b> taqqan ekan — intervyu olib bo'lmadi!")
                    continue
                r1 = await apparent_role_for_check(t1, "jurnalist")
                r2 = await apparent_role_for_check(t2, "jurnalist")
                c1, c2 = ROLES[r1].camp, ROLES[r2].camp
                same = (c1 == c2) and (c1 != Camp.SOLO)
                verdict = "<b>bir jamoada (zaodno)</b>" if same else "<b>qarshi tomonlarda</b>"
                res.add_dm(uid, f"📰 Intervyu natijasi: <b>{esc(t1.display_name)}</b> va <b>{esc(t2.display_name)}</b> — {verdict}!")
                res.add_dm(t1.user_id, "🕵🏼 Kimdir sizning rolingiz bilan qattiq qiziqib ketdi...")
                res.add_dm(t2.user_id, "🕵🏼 Kimdir sizning rolingiz bilan qattiq qiziqib ketdi...")

    # ── 8. Doktor davosi (HAMMA QOTILLARDAN KEYIN!) ──────────────────────────
    for uid, act in actions.items():
        if act.role == "doktor" and act.action == "heal" and act.target_id:
            doc = game.players[uid]
            if is_blocked(uid):
                # Ma'shuqa bloklagan Doktor o'zini davolash imkoniyatini saqlab qoladi!
                continue
            tp = game.players.get(act.target_id)
            if tp and tp.alive:
                if tp.user_id == uid:
                    doc.self_healed = True
                await record_visit(uid, tp.user_id)
                # O'limni bekor qilish
                was_saved = tp.user_id in pending_kills
                if was_saved:
                    del pending_kills[tp.user_id]
                # Ma'shuqa blokini ham yechadi!
                if tp.blocked_today:
                    tp.blocked_today = False
                    res.add_dm(tp.user_id, "👨🏼‍⚕️ <b>Doktor</b> kelib Ma'shuqa blokini yechib ketdi — ertaga ovoz bera olasiz!")
                if was_saved:
                    res.add_dm(tp.user_id, "👨🏼‍⚕️ <b>Doktor</b> sizning hayotingizni tungi suiqasddan saqlab qoldi!")
                    if tp.user_id != uid:
                        res.add_dm(uid, f"👨🏼‍⚕️ Siz <b>{esc(tp.display_name)}</b> ning hayotini saqlab qoldingiz!")
                elif not tp.blocked_today and tp.user_id != uid:
                    res.add_dm(tp.user_id, "👨🏼‍⚕️ <b>Doktor</b> sizning oldingizga kelib ketdi :)")

    # ── 8b. Afsungar mutual-kill (faqat Afsungar chindan ham o'layotgan bo'lsa!) ──
    for afs_uid, att_uids in afsungar_attackers.items():
        if afs_uid in pending_kills:
            for auid in att_uids:
                ap = game.players.get(auid)
                if ap and ap.alive:
                    pending_kills.setdefault(auid, []).append(ROLES["afsungar"].label)

    # ── 9. Yakuniy o'limlarni qayd etish ─────────────────────────────────────
    for vid, klabels in pending_kills.items():
        for kl in klabels:
            res.add_death(vid, kl)

    # ── 10. Aferist, Vositachi, Rais (avval mehmon sifatida qayd etiladi), keyin Daydi ──
    for uid, act in actions.items():
        if is_blocked(uid):
            continue
        if act.role == "aferist" and act.action == "spoof" and act.target_id:
            if act.target_id in game.players and game.players[act.target_id].alive:
                game.players[uid].spoof_target = act.target_id
                await record_visit(uid, act.target_id)

        elif act.role == "vositachi" and act.action == "swap" and act.target_id and act.target2_id:
            t1 = game.players.get(act.target_id)
            t2 = game.players.get(act.target2_id)
            if t1 and t2 and t1.alive and t2.alive and t1.user_id not in res.deaths and t2.user_id not in res.deaths:
                await record_visit(uid, t1.user_id)
                await record_visit(uid, t2.user_id)
                t1.role, t2.role = t2.role, t1.role
                res.add_dm(uid, f"🔄 <b>{esc(t1.display_name)}</b> va <b>{esc(t2.display_name)}</b> ning rollari muvaffaqiyatli almashtirildi!")
                res.add_dm(t1.user_id, f"🔄 Sirli kuch ta'sirida yangi rolingiz: <b>{ROLES[t1.role].label}</b>")
                res.add_dm(t2.user_id, f"🔄 Sirli kuch ta'sirida yangi rolingiz: <b>{ROLES[t2.role].label}</b>")

        elif act.role == "rais" and act.action == "gift" and act.target_id:
            tp = game.players.get(act.target_id)
            if tp and tp.alive:
                await record_visit(uid, tp.user_id)
                if random.random() < 0.10:
                    res.gift_rewards[tp.user_id] = (0, 1)
                    res.add_dm(tp.user_id, "💰 <b>Rais</b> sizga tunda <b>+1 💎 olmos</b> sovg'a qildi!")
                    res.add_dm(uid, f"💰 Siz <b>{esc(tp.display_name)}</b> ga 1 💎 sovg'a qildingiz!")
                else:
                    amt = random.choice([30, 50, 75, 100])
                    res.gift_rewards[tp.user_id] = (amt, 0)
                    res.add_dm(tp.user_id, f"💰 <b>Rais</b> sizga tunda <b>+{amt} 💵</b> sovg'a qildi!")
                    res.add_dm(uid, f"💰 Siz <b>{esc(tp.display_name)}</b> ga {amt} 💵 sovg'a qildingiz!")

    # Daydi eng oxirida barcha mehmonlarni ko'radi (🎭 Maska faqat Daydi tekshirgan uyda sarflanadi!)
    for uid, act in actions.items():
        if is_blocked(uid):
            continue
        if act.role == "daydi" and act.action == "visit" and act.target_id:
            tp = game.players.get(act.target_id)
            if tp:
                game.players[uid].last_target = tp.user_id
                raw_visitors = list(visitors.get(tp.user_id, set()) - {uid})
                v_ids: list[int] = []
                for v_uid in raw_visitors:
                    vp = game.players.get(v_uid)
                    if allow_buffs and vp and not vp.mask_used and await consume_item_cb(v_uid, "mask"):
                        vp.mask_used = True
                        res.add_dm(v_uid, "🎭 <b>Maskangiz</b> ishga tushdi — Daydi sizni bu kecha ko'rmadi!")
                        continue
                    v_ids.append(v_uid)
                random.shuffle(v_ids)
                if v_ids:
                    names = ", ".join(esc(game.players[x].display_name) for x in v_ids if x in game.players)
                    res.add_dm(uid, f"🧙🏼 <b>{esc(tp.display_name)}</b> ning uyida tunda quyidagilar bo'ldi:\n<b>{names}</b>")
                else:
                    res.add_dm(uid, f"🧙🏼 <b>{esc(tp.display_name)}</b> ning uyiga tunda hech kim kelmadi.")

    return res


def promote_successors(game: GameSession) -> tuple[list[str], list[tuple[int, str]]]:
    """Don o'lsa — tirik Mafiya Don bo'ladi; Komissar o'lsa — Serjant Komissar bo'ladi."""
    notes: list[str] = []
    dm_notifs: list[tuple[int, str]] = []
    living = game.living_players()

    # Don merosi
    if not any(p.role == "don" for p in living):
        mafiosi = [p for p in living if p.role == "mafia"]
        if mafiosi:
            new_don = random.choice(mafiosi)
            new_don.role = "don"
            notes.append("🤵🏼 <b>Mafia</b> endi yangi <b>🤵🏻 Don</b> bo'ldi!")
            dm_notifs.append((new_don.user_id, "🤵🏻 <b>Tabriklaymiz!</b> Oldingi Don halok bo'ldi — endi siz yangi <b>🤵🏻 Don</b>siz (tungi ovozingiz 2x)!"))

    # Komissar merosi
    if not any(p.role == "komissar" for p in living):
        sergeants = [p for p in living if p.role == "serjant"]
        if sergeants:
            new_kom = random.choice(sergeants)
            new_kom.role = "komissar"
            notes.append("👮🏼 <b>Serjant</b> endi yangi <b>🕵🏼 Komissar Kattani</b> bo'ldi!")
            dm_notifs.append((new_kom.user_id, "🕵🏼 <b>Diqqat!</b> Komissar halok bo'ldi — endi siz yangi <b>🕵🏼 Komissar Kattani</b>siz!"))

    return notes, dm_notifs


def check_winner(game: GameSession) -> tuple[str | None, list[PlayerState]]:
    """
    G'olibni tekshiradi.
    Qaytaradi: (winner_title_uz | None, winner_players)
    """
    living = game.living_players()
    all_players = list(game.players.values())

    # G'azabkor 2+ odamni portlatib yutgan bo'lsa
    gazab_winners = [p for p in all_players if p.role == "gazabkor" and p.gazabkor_won]

    # Tirik qolsa har qanday g'olib bilan birga yutadigan erkin rollar
    def co_winners() -> list[PlayerState]:
        extra = [p for p in all_players if p.lynched_suidsid_won]
        for p in living:
            if p.role in ("aferist", "oyna", "vositachi", "rais", "sehrgar", "bori"):
                extra.append(p)
        for p in gazab_winners:
            if p not in extra:
                extra.append(p)
        return extra

    def dedup(lst: list[PlayerState]) -> list[PlayerState]:
        seen = set()
        out = []
        for p in lst:
            if p.user_id not in seen:
                seen.add(p.user_id)
                out.append(p)
        return out

    # Hech kim tirik qolmagan
    if not living:
        cw = dedup(co_winners())
        if cw:
            return "🎭 Neytral g'oliblar", cw
        return "⚖️ Durang (Hamma halok bo'ldi)", []

    mafia_killers = [p for p in living if p.role in ("don", "mafia", "yollanma")]
    mafia_all = [p for p in living if ROLES[p.role].camp == Camp.MAFIA]
    maniacs = [p for p in living if p.role == "manyak"]
    gazabs = [p for p in living if p.role == "gazabkor"]
    non_mafia = [p for p in living if ROLES[p.role].camp != Camp.MAFIA]
    doctors = [p for p in living if p.role == "doktor"]

    # 1. Manyak g'alabasi: oxirgi tirik yoki Doktor yo'qligida 1 ta oddiy tinchga qarshi
    if maniacs and not mafia_killers and not gazabs:
        others = [p for p in living if p.role != "manyak"]
        if len(others) == 0 or (len(others) <= 1 and not doctors and all(p.role == "tinch" for p in others)):
            return "🔪 Manyak", dedup(maniacs + co_winners())

    # 1b. G'azabkor yolg'iz qolganda (cheksiz sikl oldini olish)
    if gazabs and not mafia_killers and not maniacs:
        others = [p for p in living if p.role != "gazabkor"]
        if len(others) == 0:
            return "🧌 G'azabkor", dedup(gazabs + co_winners())

    # 2. Tinch aholi g'alabasi: Mafiya qotillari (Don/Mafia/Yollanma) va Manyak/G'azabkor qolmaganda
    if not mafia_killers and not maniacs and not gazabs:
        town_all = [p for p in all_players if ROLES[p.role].camp == Camp.TOWN]
        return "🏘 Tinch aholi", dedup(town_all + co_winners())

    # 3. Mafiya g'alabasi: faqat mafiya qoldi YOKI son jihatdan ustunlik / paritet
    if mafia_killers and not maniacs and not gazabs:
        town_defenders = any(p.role in ("komissar", "doktor", "mashuqa", "afsungar") for p in non_mafia)
        if (
            len(non_mafia) == 0
            or len(mafia_all) > len(non_mafia)
            or (len(mafia_all) >= len(non_mafia) and (len(non_mafia) <= 1 or not town_defenders))
        ):
            all_mafia = [p for p in all_players if ROLES[p.role].camp == Camp.MAFIA]
            return "🤵🏻 Mafiya", dedup(all_mafia + co_winners())

    # 4. 50 kun yoki 2 soat cheklovi
    if game.day_num >= 50:
        return "⏱ Vaqt tugadi (Durang)", dedup(co_winners())

    return None, []

# ============================================================================
# © Abdurazokov (https://t.me/incsuz)
# ============================================================================
