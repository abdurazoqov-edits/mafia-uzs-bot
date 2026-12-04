# ============================================================================
# Muallif / Yaratuvchi: Abdurazokov (https://t.me/incsuz)
# ============================================================================
"""27 ta to'liq rol ta'rifi (16 klassik True Mafia + 11 mashhur o'zbek roli) va taqsimlash algoritmi."""
from __future__ import annotations

__author__ = "Abdurazokov"
__source__ = "Yaratuvchi: Abdurazokov (https://t.me/incsuz)"

import random
from dataclasses import dataclass
from enum import Enum


class Camp(str, Enum):
    TOWN = "town"        # 🏘 Tinch aholi
    MAFIA = "mafia"      # 🤵🏻 Mafiya
    SOLO = "solo"        # 🔪 Yakkalar / Neytrallar


@dataclass(frozen=True)
class RoleDef:
    key: str
    name: str
    emoji: str
    camp: Camp
    has_night_action: bool
    night_prompt: str
    night_echo: str
    desc: str
    min_players: int = 4
    default_enabled: bool = True
    two_targets: bool = False  # Jurnalist va Vositachi 2 ta o'yinchi tanlaydi
    can_self_target: bool = False

    @property
    def label(self) -> str:
        return f"{self.emoji} {self.name}"


ROLES: dict[str, RoleDef] = {
    # ═══════════════════ 🟢 TINCH AHOLI (14 ta) ═══════════════════
    "tinch": RoleDef(
        key="tinch",
        name="Tinch aholi",
        emoji="👨🏼",
        camp=Camp.TOWN,
        has_night_action=False,
        night_prompt="",
        night_echo="",
        desc="Tunda uxlaysiz, kunduzi esa mantiq va ovoz berish orqali mafiyani topib osishingiz kerak.",
        min_players=4,
    ),
    "doktor": RoleDef(
        key="doktor",
        name="Doktor",
        emoji="👨🏼‍⚕️",
        camp=Camp.TOWN,
        has_night_action=True,
        night_prompt="🏥 Kimga yordamga borasiz? (O'zingizni o'yinda 1 marta davolay olasiz)",
        night_echo="👨🏼‍⚕️ Doktor tungi navbatchilikka ketdi...",
        desc="Har tunda 1 o'yinchini o'limdan saqlab qolasiz va Ma'shuqa blokini yechasiz. O'zingizni o'yinda faqat 1 marta davolay olasiz.",
        min_players=4,
        can_self_target=True,
    ),
    "komissar": RoleDef(
        key="komissar",
        name="Komissar Kattani",
        emoji="🕵🏼",
        camp=Camp.TOWN,
        has_night_action=True,
        night_prompt="🕵🏼 Tungi harakatni tanlang: 🔍 Tekshirish yoki 🔫 Otish",
        night_echo="🕵🏼 Komissar Kattani pistoletini o'qladi...",
        desc="Shaharning bosh himoyachisi. Har tunda 1 kishining aniq rolini tekshirasiz yoki uni otib o'ldirasiz.",
        min_players=6,
    ),
    "daydi": RoleDef(
        key="daydi",
        name="Daydi",
        emoji="🧙🏼",
        camp=Camp.TOWN,
        has_night_action=True,
        night_prompt="🍾 Bugun kimnikiga shisha olishga borasiz?",
        night_echo="🧙🏼 Daydi kimnikigadir shisha olish uchun ketdi...",
        desc="Eng oxiri yurib, tanlagan o'yinchingiz uyiga tunda kimlar kelganini (ismlarini) bilib olasiz. Ketma-ket 2 tun bir odamga borilmaydi.",
        min_players=10,
    ),
    "kamikadze": RoleDef(
        key="kamikadze",
        name="Kamikadze",
        emoji="💣",
        camp=Camp.TOWN,
        has_night_action=False,
        night_prompt="",
        night_echo="",
        desc="Tungi harakatingiz yo'q. Kunduzi sizni osishsa, o'zingiz bilan birga 1 kishini olib ketasiz!",
        min_players=10,
    ),
    "mashuqa": RoleDef(
        key="mashuqa",
        name="Ma'shuqa",
        emoji="💃",
        camp=Camp.TOWN,
        has_night_action=True,
        night_prompt="💋 Bugun kechasi kimni chalg'itasiz?",
        night_echo="💃 Ma'shuqa kimnikigadir mehmonga ketdi...",
        desc="Tinch aholi tomonida! Tanlagan o'yinchingizning tungi yurishi kuyadi, kunduzi ovoz bera olmaydi va chatda jim o'tiradi. Donni bloklasangiz butun mafiya hujumi bekor bo'ladi!",
        min_players=12,
    ),
    "serjant": RoleDef(
        key="serjant",
        name="Serjant",
        emoji="👮🏼",
        camp=Camp.TOWN,
        has_night_action=False,
        night_prompt="",
        night_echo="",
        desc="Komissarning yordamchisi: Komissarni taniysiz va uning barcha tekshiruvlarini olasiz. Komissar o'lsa uning o'rnini egallaysiz.",
        min_players=14,
    ),
    "tansoqchi": RoleDef(
        key="tansoqchi",
        name="Tansoqchi",
        emoji="🛡",
        camp=Camp.TOWN,
        has_night_action=True,
        night_prompt="🛡 Bugun kimni o'z tanangiz bilan himoya qilasiz?",
        night_echo="🛡 Tansoqchi qo'riqlash postiga turdi...",
        desc="Har tunda 1 o'yinchini qo'riqlaysiz: unga qilingan hujumni o'zingizga qabul qilib, uni tirik qoldirasiz.",
        min_players=18,
    ),
    "omadli": RoleDef(
        key="omadli",
        name="Omadli",
        emoji="🤞🏼",
        camp=Camp.TOWN,
        has_night_action=False,
        night_prompt="",
        night_echo="",
        desc="Tungi suiqasdda o'yin davomida 1 marta 66% (2/3) ehtimol bilan tirik qolasiz. Osilishdan omad qutqarmaydi.",
        min_players=7,
    ),
    "janob": RoleDef(
        key="janob",
        name="Janob",
        emoji="🎖",
        camp=Camp.TOWN,
        has_night_action=False,
        night_prompt="",
        night_echo="",
        desc="Kunduzgi ovoz berishning ikkala bosqichida ham ovozingiz 2 barobar kuchli! Guruhda ismingiz o'rniga anonim '🎖 Janob' chiqadi.",
        min_players=8,
    ),
    "jurnalist": RoleDef(
        key="jurnalist",
        name="Jurnalist",
        emoji="📰",
        camp=Camp.TOWN,
        has_night_action=True,
        night_prompt="📰 Solishtirish uchun 2 ta o'yinchini ketma-ket tanlang:",
        night_echo="📰 Jurnalist tungi intervyuga chiqdi...",
        desc="Har tunda 2 o'yinchini tanlab, ular bir jamoadami ('zaodno') yoki qarshi tomondami ekanini bilib olasiz.",
        min_players=11,
        two_targets=True,
    ),
    "sotqin": RoleDef(
        key="sotqin",
        name="Sotqin (Foshchi)",
        emoji="🤓",
        camp=Camp.TOWN,
        has_night_action=True,
        night_prompt="🤓 Kim haqida ma'lumot to'playsiz?",
        night_echo="🤓 Sotqin ma'lumot to'plash uchun izlanishni boshladi...",
        desc="Tinch tarafda: har tunda 1 o'yinchini tekshirasiz; agar Don, Mafiya yoki Manyak chiqsa, uni tongda ommaga fosh qilasiz!",
        min_players=13,
    ),
    "afsungar": RoleDef(
        key="afsungar",
        name="Afsungar",
        emoji="🧨",
        camp=Camp.TOWN,
        has_night_action=True,
        night_prompt="🧨 Bugun kimni nishonga olasiz?",
        night_echo="🧨 Afsungar sehrini tayyorlamoqda...",
        desc="Tinch tarafda: tunda hujum qila olasiz; agar sizni o'ldirmoqchi bo'lishsa ikkovingiz ham birga o'lasiz. Osilsangiz 1 kishini o'zingiz bilan olib ketasiz.",
        min_players=15,
    ),
    "mer": RoleDef(
        key="mer",
        name="Mer",
        emoji="🏛",
        camp=Camp.TOWN,
        has_night_action=False,
        night_prompt="",
        night_echo="",
        desc="Yashirin Mer: kunduzgi va tasdiqlash ovozida ovozingiz 2 taga hisoblanadi.",
        min_players=9,
        default_enabled=True,
    ),

    # ═══════════════════ 🔴 MAFIYA JAMOASI (4 ta) ═══════════════════
    "don": RoleDef(
        key="don",
        name="Don",
        emoji="🤵🏻",
        camp=Camp.MAFIA,
        has_night_action=True,
        night_prompt="🔫 Bugun kechasi kimni yo'q qilamiz? (Ovozingiz 2 ga teng)",
        night_echo="🤵🏻 Don navbatdagi o'ljasini tanladi...",
        desc="Mafiya oilasi boshlig'i. Tungi qurbon tanlashda ovozingiz 2 ga teng va hukmni shaxsan ijro etasiz. O'lsangiz tirik mafiozi Don bo'ladi.",
        min_players=4,
    ),
    "mafia": RoleDef(
        key="mafia",
        name="Mafia",
        emoji="🤵🏼",
        camp=Camp.MAFIA,
        has_night_action=True,
        night_prompt="🔫 Mafiya qurboni uchun ovoz bering:",
        night_echo="",
        desc="Mafiya a'zosi: Don va sheriklaringizni taniysiz, tunda ular bilan birga qurbon tanlaysiz. Don o'lsa yangi Don bo'lasiz.",
        min_players=8,
    ),
    "advokat": RoleDef(
        key="advokat",
        name="Advokat",
        emoji="👨🏼‍💼",
        camp=Camp.MAFIA,
        has_night_action=True,
        night_prompt="💼 Bugun kimni tekshiruvdan himoya qilasiz?",
        night_echo="👨🏼‍💼 Advokat kimnidir himoya qilish uchun ketdi!",
        desc="Mafiya tomonida o'ynaysiz, lekin sheriklaringizni tanimaysiz! Tunda tanlagan odamingiz Mafiya/Don bo'lsa, Komissarga 'Tinch aholi' ko'rinadi.",
        min_players=16,
    ),
    "yollanma": RoleDef(
        key="yollanma",
        name="Yollanma qotil",
        emoji="🕴️",
        camp=Camp.MAFIA,
        has_night_action=True,
        night_prompt="🕴️ Bugun qaysi qurbonni yo'q qilasiz?",
        night_echo="🕴️ Yollanma qotil qurbonini tanladi!",
        desc="Mafiya tomonidagi maxsus qotil: oddiy 🛡 Himoyani teshib o'tadi (faqat ⛑ Qotildan himoya va Doktor saqlaydi).",
        min_players=20,
    ),

    # ═══════════════════ 🟡 YAKKA / NEYTRAL ROLLAR (8 ta) ═══════════════════
    "suidsid": RoleDef(
        key="suidsid",
        name="Suitsid",
        emoji="🤦🏼",
        camp=Camp.SOLO,
        has_night_action=False,
        night_prompt="",
        night_echo="",
        desc="Maqsadingiz — kunduzgi yig'ilishda shahar sizni osishiga erishish! Komissarga doim 'Don' bo'lib ko'rinasiz. Sizni osgan tinch aholi tanga olmaydi.",
        min_players=8,
    ),
    "manyak": RoleDef(
        key="manyak",
        name="Manyak",
        emoji="🔪",
        camp=Camp.SOLO,
        has_night_action=True,
        night_prompt="🔪 Bugun kechasi kimni pichoqlaysiz?",
        night_echo="🔪 Manyak butalar orasiga yashirinib, pichoqni qinidan chiqardi...",
        desc="Yolg'iz qotil: har tunda istalgan odamni (mafiya yoki tinch) o'ldirasiz. Maqsad — hammani yo'q qilib yolg'iz qolish!",
        min_players=12,
    ),
    "bori": RoleDef(
        key="bori",
        name="Bo'ri",
        emoji="🐺",
        camp=Camp.SOLO,
        has_night_action=False,
        night_prompt="",
        night_echo="",
        desc="Komissar tekshirsa tinch ko'rinasiz. Don otsa — 🤵🏼 Mafia ga, Komissar otsa — 👮🏼 Serjant ga aylanasiz! Boshqa hujumlar sizni oddiy o'ldiradi.",
        min_players=9,
    ),
    "aferist": RoleDef(
        key="aferist",
        name="Aferist",
        emoji="🤹🏻",
        camp=Camp.SOLO,
        has_night_action=True,
        night_prompt="🤹🏻 Ertangi ovoz berishda kimning nomidan ovoz berasiz?",
        night_echo="🤹🏻 Aferist o'ljasini tanladi.",
        desc="Erkin rol: tunda bir o'yinchini tanlaysiz, ertasi kuni ovoz bersangiz guruhda u ovoz bergandek chiqadi! Tirik qolsangiz har qanday g'olib bilan birga yutasiz.",
        min_players=11,
    ),
    "gazabkor": RoleDef(
        key="gazabkor",
        name="G'azabkor",
        emoji="🧌",
        camp=Camp.SOLO,
        has_night_action=True,
        night_prompt="🧌 Nishon belgilang (o'zingizni tanlasangiz BARCHA belgilanganlar PORTLAYDI!):",
        night_echo="🧌 G'azabkor navbatdagi o'ljasini belgiladi...",
        desc="Har tunda nishon yig'asiz. O'zingizni tanlagan tunda PORTLAYSIZ — barcha belgilanganlar bir zumda o'ladi! 2+ nishon o'lsa g'alaba sizniki.",
        min_players=14,
        can_self_target=True,
    ),
    "sehrgar": RoleDef(
        key="sehrgar",
        name="Sehrgar",
        emoji="🧙",
        camp=Camp.SOLO,
        has_night_action=False,
        night_prompt="",
        night_echo="",
        desc="Oddiy tungi hujumlardan o'lmaysiz — sizga hujum qilgan odamni sehringiz qaytarib uradi! Faqat kunduzgi osilishda halok bo'lasiz. Tirik qolsangiz g'oliblar bilan yutasiz.",
        min_players=16,
    ),
    "oyna": RoleDef(
        key="oyna",
        name="Oyna",
        emoji="🪞",
        camp=Camp.SOLO,
        has_night_action=False,
        night_prompt="",
        night_echo="",
        desc="Tunda sizga hujum qilinganda zarba hujumchining o'ziga qaytib uradi! Kunduzi osilsangiz oddiy o'lasiz. Tirik qolsangiz yutasiz.",
        min_players=15,
    ),
    "vositachi": RoleDef(
        key="vositachi",
        name="Vositachi",
        emoji="🔄",
        camp=Camp.SOLO,
        has_night_action=True,
        night_prompt="🔄 Rollarini sezdirmasdan almashtirish uchun 2 ta o'yinchini tanlang:",
        night_echo="🔄 Vositachi sirli almashinuvni boshladi...",
        desc="Tunda 2 o'yinchini tanlaysiz — ertasi tongda ularning rollari sezdirmasdan almashib qoladi! Tirik qolsangiz yutasiz.",
        min_players=17,
        two_targets=True,
    ),
    "rais": RoleDef(
        key="rais",
        name="Rais",
        emoji="💰",
        camp=Camp.SOLO,
        has_night_action=True,
        night_prompt="💰 Bugun kimga sovg'a (💵 yoki 💎) ulashasiz?",
        night_echo="💰 Rais kimnikigadir sovg'a bilan bordi...",
        desc="Erkin rol: har tunda 1 o'yinchiga tasodifiy pul (90%) yoki 1 💎 olmos (10%) sovg'a qilasiz. Tirik qolsangiz g'alaba sizniki!",
        min_players=10,
    ),
}

# Maxsus rollar navbati (o'yinchilar soni oshgani sari shu tartibda qo'shiladi)
SPECIAL_ROLE_QUEUE: list[str] = [
    "doktor",      # 4+
    "komissar",    # 6+
    "omadli",      # 7+
    "suidsid",     # 8+
    "janob",       # 8+
    "bori",        # 9+
    "mer",         # 9+
    "daydi",       # 10+
    "kamikadze",   # 10+
    "rais",        # 10+
    "aferist",     # 11+
    "jurnalist",   # 11+
    "mashuqa",     # 12+
    "manyak",      # 12+
    "sotqin",      # 13+
    "serjant",     # 14+
    "gazabkor",    # 14+
    "oyna",        # 15+
    "afsungar",    # 15+
    "advokat",     # 16+
    "sehrgar",     # 16+
    "vositachi",   # 17+
    "tansoqchi",   # 18+
    "yollanma",    # 20+
]


def assign_roles(
    player_ids: list[int],
    settings: dict,
    ordered_roles: dict[int, str] | None = None,
    active_role_users: set[int] | None = None,
) -> dict[int, str]:
    """O'yinchilar soni, admin sozlamalari va 🃏/🎎 bufflarga qarab rollarni adolatli taqsimlaydi."""
    n = len(player_ids)
    disabled = set(settings.get("disabled_roles") or [])
    more_mafia = bool(settings.get("more_mafia", False))

    # 1. Mafiya soni (Don + oddiy mafiozilar)
    divisor = 3 if more_mafia else 4
    mafia_total = max(1, n // divisor)
    pool: list[str] = ["don"] + ["mafia"] * (mafia_total - 1)

    # 2. Maxsus rollarni navbat bo'yicha qo'shish (tinch aholi kamida 1-2 ta qolishi uchun muvozanat)
    max_specials = max(1, (n - mafia_total) - max(1, n // 5))
    added_specials = 0
    for rk in SPECIAL_ROLE_QUEUE:
        if len(pool) >= n or added_specials >= max_specials:
            break
        if rk in disabled:
            continue
        rdef = ROLES[rk]
        if not rdef.default_enabled and rk in disabled:
            continue
        if n < rdef.min_players:
            continue
        if rk == "serjant" and "komissar" not in pool:
            continue
        pool.append(rk)
        added_specials += 1

    # 3. Qolgan barcha joylarga Tinch aholi
    while len(pool) < n:
        pool.append("tinch")

    # 4. Prioritet taqsimlash: avval 🃏 oldindan rol sotib olganlar -> 🎎 Faol rol -> random
    result: dict[int, str] = {}
    remaining_users = list(player_ids)
    random.shuffle(remaining_users)
    remaining_pool = list(pool)

    ordered_roles = ordered_roles or {}
    active_role_users = active_role_users or set()

    # 4a. Aniq rol buyurtma qilganlar (agar pool'da bo'lsa)
    for uid in list(remaining_users):
        wanted = ordered_roles.get(uid, "")
        if wanted and wanted in remaining_pool:
            result[uid] = wanted
            remaining_pool.remove(wanted)
            remaining_users.remove(uid)

    # 4b. 🎎 Faol rol buffi borlar (tinch emas rol kafolatlanadi)
    for uid in list(remaining_users):
        if uid in active_role_users:
            actives = [r for r in remaining_pool if r != "tinch"]
            if actives:
                chosen = random.choice(actives)
                result[uid] = chosen
                remaining_pool.remove(chosen)
                remaining_users.remove(uid)

    # 4c. Qolganlarga to'liq tasodifiy tarqatish
    random.shuffle(remaining_pool)
    for uid, rk in zip(remaining_users, remaining_pool):
        result[uid] = rk

    return result

# ============================================================================
# © Abdurazokov (https://t.me/incsuz)
# ============================================================================
