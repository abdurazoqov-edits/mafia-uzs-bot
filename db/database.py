# ============================================================================
# Muallif / Yaratuvchi: Abdurazokov (https://t.me/incsuz)
# ============================================================================
"""Asinxron Firebase Realtime Database qatlami (in-memory kesh + darhol sinxronizatsiya)."""
from __future__ import annotations

__author__ = "Abdurazokov"
__source__ = "Yaratuvchi: Abdurazokov (https://t.me/incsuz)"

import asyncio
import base64
import logging
import time
from typing import Any

import aiohttp

from config import DEFAULT_GROUP_SETTINGS, FIREBASE_DB_URL, PRO_TIERS, SHOP_ITEMS

log = logging.getLogger("mafiabot.db")


def _encode_key(key: str) -> str:
    """Har qanday UTF-8 kalitni Firebase RTDB uchun xavfsiz [A-Za-z0-9_-] formatiga o'giradi."""
    return base64.urlsafe_b64encode(str(key).encode("utf-8")).decode("ascii").rstrip("=")


def _decode_key(encoded: str) -> str:
    s = str(encoded)
    pad = "=" * ((4 - len(s) % 4) % 4)
    try:
        return base64.urlsafe_b64decode((s + pad).encode("ascii")).decode("utf-8")
    except Exception:
        return s


def _as_dict(node: Any) -> dict[str, Any]:
    """Firebase RTDB ba'zan raqamli kalitlarni list sifatida qaytarishi mumkin — ikkisini ham dict ga o'giradi."""
    if isinstance(node, dict):
        return {str(k): v for k, v in node.items() if v is not None}
    if isinstance(node, list):
        return {str(i): v for i, v in enumerate(node) if v is not None}
    return {}


class Database:
    def __init__(self, base_url: str = FIREBASE_DB_URL):
        self.base_url = (base_url or "").strip().rstrip("/")
        self._session: aiohttp.ClientSession | None = None
        self._lock = asyncio.Lock()
        self._touch_cache: dict[tuple[int, int], float] = {}

        # In-memory kesh (Firebase bilan doimiy sinxron holda)
        self._users: dict[str, dict[str, Any]] = {}
        self._inventory: dict[str, dict[str, dict[str, int]]] = {}
        self._groups: dict[str, dict[str, Any]] = {}
        self._group_members: dict[str, dict[str, dict[str, Any]]] = {}
        self._partner_map: dict[int, int] = {}
        self._couple_keys: dict[int, str] = {}
        self._giveaways: dict[str, dict[str, Any]] = {}
        self._promo_codes: dict[str, dict[str, Any]] = {}
        self._meta: dict[str, str] = {}
        self._admins: dict[str, dict[str, Any]] = {}
        self._force_channels: dict[str, dict[str, Any]] = {}
        self._banned_users: dict[str, dict[str, Any]] = {}

    def _url(self, path: str = "") -> str:
        clean = path.strip("/")
        return f"{self.base_url}/{clean}.json" if clean else f"{self.base_url}/.json"

    async def _fb_request(self, method: str, path: str = "", json_data: Any = None) -> Any:
        if not self._session:
            raise RuntimeError("Firebase sessiyasi ulanmagan")
        url = self._url(path)
        last_err: Exception | None = None
        for attempt in range(3):
            try:
                async with self._session.request(method, url, json=json_data) as resp:
                    if resp.status >= 500:
                        txt = await resp.text()
                        raise RuntimeError(f"Firebase HTTP {resp.status}: {txt[:200]}")
                    if resp.status >= 400:
                        txt = await resp.text()
                        raise ValueError(f"Firebase HTTP {resp.status} ({path}): {txt[:200]}")
                    return await resp.json(content_type=None)
            except (aiohttp.ClientError, asyncio.TimeoutError, RuntimeError) as e:
                last_err = e
                if attempt < 2:
                    await asyncio.sleep(0.25 * (attempt + 1))
        assert last_err is not None
        raise last_err

    async def _fb_get(self, path: str = "") -> Any:
        return await self._fb_request("GET", path)

    async def _fb_put(self, path: str, data: Any) -> Any:
        return await self._fb_request("PUT", path, json_data=data)

    async def _fb_patch(self, path: str, data: dict[str, Any]) -> Any:
        return await self._fb_request("PATCH", path, json_data=data)

    async def _fb_delete(self, path: str) -> Any:
        return await self._fb_request("DELETE", path)

    async def connect(self) -> None:
        if not self.base_url:
            raise RuntimeError("FIREBASE_DB_URL topilmadi!")
        timeout = aiohttp.ClientTimeout(total=15)
        self._session = aiohttp.ClientSession(timeout=timeout)
        snapshot = _as_dict(await self._fb_get(""))

        # 1. Users
        self._users.clear()
        for uid_s, raw in _as_dict(snapshot.get("users")).items():
            if isinstance(raw, dict):
                self._users[uid_s] = self._normalize_user(int(raw.get("user_id") or uid_s), raw)

        # 2. Inventory
        self._inventory.clear()
        for uid_s, items in _as_dict(snapshot.get("inventory")).items():
            inv_u: dict[str, dict[str, int]] = {}
            for k, val in _as_dict(items).items():
                if isinstance(val, dict):
                    inv_u[k] = {"qty": int(val.get("qty", 0)), "enabled": int(val.get("enabled", 1))}
            self._inventory[uid_s] = inv_u

        # 3. Groups
        self._groups.clear()
        for cid_s, raw in _as_dict(snapshot.get("groups")).items():
            if isinstance(raw, dict):
                self._groups[cid_s] = self._normalize_group(int(raw.get("chat_id") or cid_s), raw)

        # 4. Group members
        self._group_members.clear()
        for cid_s, members in _as_dict(snapshot.get("group_members")).items():
            m_dict: dict[str, dict[str, Any]] = {}
            for uid_s, m in _as_dict(members).items():
                if isinstance(m, dict):
                    m_dict[uid_s] = {
                        "user_id": int(m.get("user_id") or uid_s),
                        "username": str(m.get("username") or ""),
                        "full_name": str(m.get("full_name") or ""),
                        "last_seen": int(m.get("last_seen") or 0),
                    }
            self._group_members[cid_s] = m_dict

        # 5. Couples
        self._partner_map.clear()
        self._couple_keys.clear()
        for ckey, raw in _as_dict(snapshot.get("couples")).items():
            if isinstance(raw, dict) and raw.get("u1") and raw.get("u2"):
                u1, u2 = int(raw["u1"]), int(raw["u2"])
                self._partner_map[u1] = u2
                self._partner_map[u2] = u1
                self._couple_keys[u1] = ckey
                self._couple_keys[u2] = ckey

        # 6. Giveaways
        self._giveaways.clear()
        for gkey, raw in _as_dict(snapshot.get("giveaways")).items():
            if isinstance(raw, dict):
                gid = int(raw.get("id") or str(gkey).removeprefix("g_"))
                self._giveaways[str(gid)] = {
                    "id": gid,
                    "chat_id": int(raw.get("chat_id") or 0),
                    "creator_id": int(raw.get("creator_id") or 0),
                    "creator_name": str(raw.get("creator_name") or ""),
                    "total_gems": int(raw.get("total_gems") or 0),
                    "remaining_gems": int(raw.get("remaining_gems") or 0),
                    "claimed": list(raw.get("claimed") or []),
                    "created_at": int(raw.get("created_at") or 0),
                }

        # 7. Promo codes
        self._promo_codes.clear()
        for pkey, raw in _as_dict(snapshot.get("promo_codes")).items():
            if isinstance(raw, dict):
                code = str(raw.get("code") or _decode_key(pkey)).upper()
                self._promo_codes[code] = {
                    "code": code,
                    "dollars": int(raw.get("dollars") or 0),
                    "diamonds": int(raw.get("diamonds") or 0),
                    "max_uses": int(raw.get("max_uses") or 50),
                    "used": [int(x) for x in (raw.get("used") or [])],
                    "created_at": int(raw.get("created_at") or 0),
                }

        # 8. Meta
        self._meta.clear()
        for mkey, mval in _as_dict(snapshot.get("meta")).items():
            self._meta[_decode_key(mkey)] = "" if mval is None else str(mval)

        # 9. Admins
        self._admins.clear()
        for uid_s, raw in _as_dict(snapshot.get("admins")).items():
            if isinstance(raw, dict):
                self._admins[uid_s] = {
                    "user_id": int(raw.get("user_id") or uid_s),
                    "full_name": str(raw.get("full_name") or ""),
                    "username": str(raw.get("username") or ""),
                    "added_by": int(raw.get("added_by") or 0),
                    "created_at": int(raw.get("created_at") or 0),
                }

        # 10. Force-subscription channels
        self._force_channels.clear()
        for fkey, raw in _as_dict(snapshot.get("force_channels")).items():
            if isinstance(raw, dict):
                cid = str(raw.get("id") or _decode_key(fkey))
                self._force_channels[cid] = {
                    "id": cid,
                    "chat_id": str(raw.get("chat_id") or cid),
                    "title": str(raw.get("title") or cid),
                    "username": str(raw.get("username") or ""),
                    "invite_link": str(raw.get("invite_link") or ""),
                    "created_at": int(raw.get("created_at") or 0),
                }

        # 11. Banned users
        self._banned_users.clear()
        for uid_s, raw in _as_dict(snapshot.get("banned_users")).items():
            if isinstance(raw, dict):
                self._banned_users[uid_s] = {
                    "user_id": int(raw.get("user_id") or uid_s),
                    "full_name": str(raw.get("full_name") or ""),
                    "reason": str(raw.get("reason") or ""),
                    "banned_by": int(raw.get("banned_by") or 0),
                    "created_at": int(raw.get("created_at") or 0),
                }

        log.info(
            "Firebase RTDB ulandi: %d user, %d guruh, %d admin, %d kanal",
            len(self._users),
            len(self._groups),
            len(self._admins),
            len(self._force_channels),
        )

    async def close(self) -> None:
        if self._session:
            await self._session.close()
            self._session = None

    async def ping_firebase(self) -> float:
        t0 = time.perf_counter()
        await self._fb_get(f"meta/{_encode_key('_ping')}")
        return (time.perf_counter() - t0) * 1000.0

    @staticmethod
    def _normalize_user(user_id: int, raw: dict[str, Any] | None = None) -> dict[str, Any]:
        r = raw or {}
        return {
            "user_id": int(r.get("user_id") or user_id),
            "username": str(r.get("username") or ""),
            "full_name": str(r.get("full_name") or f"User {user_id}"),
            "pro_name": str(r.get("pro_name") or ""),
            "pro_tier": int(r.get("pro_tier") or 0),
            "pro_until": int(r.get("pro_until") or 0),
            "dollars": int(r.get("dollars") or 0),
            "diamonds": int(r.get("diamonds") or 0),
            "wins": int(r.get("wins") or 0),
            "games": int(r.get("games") or 0),
            "daily_last": int(r.get("daily_last") or 0),
            "leave_ban_until": int(r.get("leave_ban_until") or 0),
            "next_role": str(r.get("next_role") or ""),
            "created_at": int(r.get("created_at") or 0),
            "last_active": int(r.get("last_active") or r.get("created_at") or 0),
        }

    @staticmethod
    def _normalize_group(chat_id: int, raw: dict[str, Any] | None = None) -> dict[str, Any]:
        r = raw or {}
        raw_cfg = r.get("settings") or {}
        if not isinstance(raw_cfg, dict):
            raw_cfg = {}
        return {
            "chat_id": int(r.get("chat_id") or chat_id),
            "title": str(r.get("title") or ""),
            "username": str(r.get("username") or ""),
            "settings": {**DEFAULT_GROUP_SETTINGS, **raw_cfg},
            "diamonds_donated": int(r.get("diamonds_donated") or 0),
            "games_played": int(r.get("games_played") or 0),
            "created_at": int(r.get("created_at") or 0),
        }

    # ── Meta / Cache ──────────────────────────────────────────────────────────
    async def get_meta(self, key: str, default: str = "") -> str:
        return self._meta.get(key, default)

    async def set_meta(self, key: str, value: str) -> None:
        val = str(value)
        self._meta[key] = val
        await self._fb_put(f"meta/{_encode_key(key)}", val)

    # ── Users ─────────────────────────────────────────────────────────────────
    async def ensure_user(self, user_id: int, full_name: str = "", username: str = "") -> dict[str, Any]:
        now = int(time.time())
        uid_s = str(user_id)
        clean_name = (full_name or "").strip()[:64]
        clean_un = (username or "").strip().lstrip("@")[:64]

        existing = self._users.get(uid_s)
        if not existing:
            user = self._normalize_user(
                user_id,
                {
                    "user_id": user_id,
                    "username": clean_un,
                    "full_name": clean_name or f"User {user_id}",
                    "created_at": now,
                    "last_active": now,
                },
            )
            self._users[uid_s] = user
            await self._fb_put(f"users/{uid_s}", user)
            return await self.get_user(user_id)

        patch: dict[str, Any] = {}
        if clean_un and clean_un != existing["username"]:
            existing["username"] = clean_un
            patch["username"] = clean_un
        if clean_name and clean_name != existing["full_name"]:
            existing["full_name"] = clean_name
            patch["full_name"] = clean_name
        if now - int(existing.get("last_active") or 0) >= 300:
            existing["last_active"] = now
            patch["last_active"] = now

        if patch:
            await self._fb_patch(f"users/{uid_s}", patch)
        return await self.get_user(user_id)

    async def get_user(self, user_id: int) -> dict[str, Any]:
        uid_s = str(user_id)
        row = self._users.get(uid_s)
        if not row:
            return await self.ensure_user(user_id)
        d = dict(row)
        if d["pro_tier"] > 0 and d["pro_until"] < int(time.time()):
            d["pro_tier"] = 0
        return d

    async def find_user(self, query: str) -> dict[str, Any] | None:
        q = (query or "").strip()
        if not q:
            return None
        if q.lstrip("-").isdigit():
            uid_s = str(int(q))
            if uid_s in self._users:
                return await self.get_user(int(uid_s))
            return None
        un = q.lstrip("@").lower()
        for uid_s, u in self._users.items():
            if (u.get("username") or "").lower() == un:
                return await self.get_user(int(uid_s))
        return None

    async def get_display_name(self, user_id: int, fallback: str = "") -> str:
        u = await self.get_user(user_id)
        base = u["pro_name"] if (u["pro_tier"] > 0 and u["pro_name"]) else (u["full_name"] or fallback or str(user_id))
        if u["pro_tier"] > 0:
            badge = PRO_TIERS.get(u["pro_tier"], {}).get("badge", "⭐")
            return f"{badge} {base} {badge}"
        return base

    async def add_balance(self, user_id: int, dollars: int = 0, diamonds: int = 0) -> None:
        await self.ensure_user(user_id)
        async with self._lock:
            u = self._users[str(user_id)]
            u["dollars"] = max(0, int(u["dollars"]) + int(dollars))
            u["diamonds"] = max(0, int(u["diamonds"]) + int(diamonds))
            await self._fb_patch(
                f"users/{user_id}",
                {"dollars": u["dollars"], "diamonds": u["diamonds"]},
            )

    async def deduct_balance(self, user_id: int, dollars: int = 0, diamonds: int = 0) -> bool:
        """Atomar tarzda balansdan yechadi (double-click poygasini oldini oladi)."""
        if dollars < 0 or diamonds < 0:
            return False
        await self.ensure_user(user_id)
        async with self._lock:
            u = self._users[str(user_id)]
            if u["dollars"] < dollars or u["diamonds"] < diamonds:
                return False
            u["dollars"] -= dollars
            u["diamonds"] -= diamonds
            await self._fb_patch(
                f"users/{user_id}",
                {"dollars": u["dollars"], "diamonds": u["diamonds"]},
            )
            return True

    async def record_game_result(self, user_id: int, won: bool, reward_dollars: int) -> None:
        await self.ensure_user(user_id)
        async with self._lock:
            u = self._users[str(user_id)]
            u["games"] = int(u["games"]) + 1
            if won:
                u["wins"] = int(u["wins"]) + 1
            u["dollars"] = int(u["dollars"]) + max(0, int(reward_dollars))
            u["last_active"] = int(time.time())
            await self._fb_patch(
                f"users/{user_id}",
                {
                    "games": u["games"],
                    "wins": u["wins"],
                    "dollars": u["dollars"],
                    "last_active": u["last_active"],
                },
            )

    async def reset_stats(self, user_id: int) -> None:
        await self.ensure_user(user_id)
        async with self._lock:
            u = self._users[str(user_id)]
            u["wins"] = 0
            u["games"] = 0
            await self._fb_patch(f"users/{user_id}", {"wins": 0, "games": 0})

    async def set_leave_ban(self, user_id: int, minutes: int) -> None:
        if minutes <= 0:
            return
        await self.ensure_user(user_id)
        until = int(time.time()) + minutes * 60
        self._users[str(user_id)]["leave_ban_until"] = until
        await self._fb_patch(f"users/{user_id}", {"leave_ban_until": until})

    async def set_pro(self, user_id: int, tier: int, days: int) -> None:
        now = int(time.time())
        u = await self.get_user(user_id)
        cur_until = int(u.get("pro_until") or 0)
        cur_tier = int(u.get("pro_tier") or 0) if cur_until > now else 0
        final_tier = max(cur_tier, tier)
        base = max(now, cur_until)
        until = base + days * 86400
        self._users[str(user_id)]["pro_tier"] = final_tier
        self._users[str(user_id)]["pro_until"] = until
        await self._fb_patch(f"users/{user_id}", {"pro_tier": final_tier, "pro_until": until})

    async def set_pro_name(self, user_id: int, pro_name: str) -> None:
        await self.ensure_user(user_id)
        clean = pro_name[:32]
        self._users[str(user_id)]["pro_name"] = clean
        await self._fb_patch(f"users/{user_id}", {"pro_name": clean})

    async def set_next_role(self, user_id: int, role_key: str) -> None:
        await self.ensure_user(user_id)
        self._users[str(user_id)]["next_role"] = role_key
        await self._fb_patch(f"users/{user_id}", {"next_role": role_key})

    async def claim_daily(self, user_id: int, reward: int) -> tuple[bool, int]:
        await self.ensure_user(user_id)
        async with self._lock:
            u = self._users[str(user_id)]
            now = int(time.time())
            wait = (int(u["daily_last"]) + 86400) - now
            if wait > 0:
                return False, wait
            u["daily_last"] = now
            u["dollars"] = int(u["dollars"]) + int(reward)
            await self._fb_patch(
                f"users/{user_id}",
                {"daily_last": now, "dollars": u["dollars"]},
            )
            return True, 0

    # ── Inventory & ON/OFF Toggles ────────────────────────────────────────────
    async def get_inventory(self, user_id: int) -> dict[str, dict[str, int]]:
        raw = self._inventory.get(str(user_id), {})
        inv: dict[str, dict[str, int]] = {}
        for k in SHOP_ITEMS:
            cur = raw.get(k)
            if cur:
                inv[k] = {"qty": int(cur.get("qty", 0)), "enabled": int(cur.get("enabled", 1))}
            else:
                inv[k] = {"qty": 0, "enabled": 1}
        return inv

    async def add_item(self, user_id: int, item_key: str, delta: int = 1) -> None:
        uid_s = str(user_id)
        async with self._lock:
            u_inv = self._inventory.setdefault(uid_s, {})
            cur = u_inv.get(item_key, {"qty": 0, "enabled": 1})
            new_qty = max(0, int(cur["qty"]) + int(delta))
            cur = {"qty": new_qty, "enabled": int(cur.get("enabled", 1))}
            u_inv[item_key] = cur
            await self._fb_put(f"inventory/{uid_s}/{item_key}", cur)

    async def toggle_item(self, user_id: int, item_key: str) -> int:
        uid_s = str(user_id)
        async with self._lock:
            u_inv = self._inventory.setdefault(uid_s, {})
            cur = u_inv.get(item_key, {"qty": 0, "enabled": 1})
            new_val = 0 if cur.get("enabled", 1) else 1
            cur = {"qty": int(cur.get("qty", 0)), "enabled": new_val}
            u_inv[item_key] = cur
            await self._fb_put(f"inventory/{uid_s}/{item_key}", cur)
            return new_val

    async def consume_active_item(self, user_id: int, item_key: str) -> bool:
        """Agar foydalanuvchida buyum >= 1 va ON bo'lsa, atomar 1 ta sarflaydi va True qaytaradi."""
        uid_s = str(user_id)
        async with self._lock:
            u_inv = self._inventory.get(uid_s)
            if not u_inv:
                return False
            cur = u_inv.get(item_key)
            if not cur or int(cur.get("qty", 0)) <= 0 or int(cur.get("enabled", 1)) != 1:
                return False
            cur["qty"] = int(cur["qty"]) - 1
            await self._fb_patch(f"inventory/{uid_s}/{item_key}", {"qty": cur["qty"]})
            return True

    # ── Groups & Settings & Members (for /call) ───────────────────────────────
    async def ensure_group(self, chat_id: int, title: str = "", username: str = "") -> dict[str, Any]:
        cid_s = str(chat_id)
        clean_title = (title or "")[:128]
        clean_un = (username or "").lstrip("@")[:64]
        existing = self._groups.get(cid_s)
        if not existing:
            grp = self._normalize_group(
                chat_id,
                {
                    "chat_id": chat_id,
                    "title": clean_title,
                    "username": clean_un,
                    "settings": dict(DEFAULT_GROUP_SETTINGS),
                    "diamonds_donated": 0,
                    "games_played": 0,
                    "created_at": int(time.time()),
                },
            )
            self._groups[cid_s] = grp
            await self._fb_put(f"groups/{cid_s}", grp)
            return await self.get_group(chat_id)

        patch: dict[str, Any] = {}
        if clean_title and clean_title != existing["title"]:
            existing["title"] = clean_title
            patch["title"] = clean_title
        if clean_un and clean_un != existing["username"]:
            existing["username"] = clean_un
            patch["username"] = clean_un
        if patch:
            await self._fb_patch(f"groups/{cid_s}", patch)
        return await self.get_group(chat_id)

    async def get_group(self, chat_id: int) -> dict[str, Any]:
        cid_s = str(chat_id)
        grp = self._groups.get(cid_s)
        if not grp:
            return await self.ensure_group(chat_id)
        res = dict(grp)
        res["settings"] = {**DEFAULT_GROUP_SETTINGS, **(grp.get("settings") or {})}
        return res

    async def update_group_settings(self, chat_id: int, patch: dict[str, Any]) -> dict[str, Any]:
        g = await self.get_group(chat_id)
        cfg = {**g["settings"], **patch}
        self._groups[str(chat_id)]["settings"] = cfg
        await self._fb_put(f"groups/{chat_id}/settings", cfg)
        return cfg

    async def inc_group_games(self, chat_id: int) -> None:
        await self.ensure_group(chat_id)
        g = self._groups[str(chat_id)]
        g["games_played"] = int(g["games_played"]) + 1
        await self._fb_patch(f"groups/{chat_id}", {"games_played": g["games_played"]})

    async def donate_group_diamonds(self, chat_id: int, amount: int) -> int:
        await self.ensure_group(chat_id)
        g = self._groups[str(chat_id)]
        g["diamonds_donated"] = int(g["diamonds_donated"]) + int(amount)
        await self._fb_patch(f"groups/{chat_id}", {"diamonds_donated": g["diamonds_donated"]})
        return int(g["diamonds_donated"])

    async def touch_group_member(self, chat_id: int, user_id: int, full_name: str, username: str = "") -> None:
        now_f = time.time()
        key = (chat_id, user_id)
        if now_f - self._touch_cache.get(key, 0.0) < 300.0:
            return
        if len(self._touch_cache) > 20_000:
            self._touch_cache.clear()
        self._touch_cache[key] = now_f

        cid_s, uid_s = str(chat_id), str(user_id)
        member = {
            "user_id": user_id,
            "username": (username or "").lstrip("@")[:64],
            "full_name": (full_name or "")[:64],
            "last_seen": int(now_f),
        }
        self._group_members.setdefault(cid_s, {})[uid_s] = member
        await self._fb_put(f"group_members/{cid_s}/{uid_s}", member)

    async def get_recent_group_members(self, chat_id: int, limit: int = 25) -> list[dict[str, Any]]:
        members = list(self._group_members.get(str(chat_id), {}).values())
        members.sort(key=lambda m: int(m.get("last_seen") or 0), reverse=True)
        return [
            {
                "user_id": int(m["user_id"]),
                "username": str(m.get("username") or ""),
                "full_name": str(m.get("full_name") or ""),
            }
            for m in members[:limit]
        ]

    # ── Couples (Para 💍) ────────────────────────────────────────────────────
    async def get_partner(self, user_id: int) -> int | None:
        return self._partner_map.get(user_id)

    async def set_couple(self, u1: int, u2: int) -> bool:
        if u1 == u2:
            return False
        async with self._lock:
            if u1 in self._partner_map or u2 in self._partner_map:
                return False
            a, b = (u1, u2) if u1 < u2 else (u2, u1)
            ckey = f"{a}_{b}"
            data = {"u1": a, "u2": b, "created_at": int(time.time())}
            self._partner_map[a] = b
            self._partner_map[b] = a
            self._couple_keys[a] = ckey
            self._couple_keys[b] = ckey
            await self._fb_put(f"couples/{ckey}", data)
            return True

    async def break_couple(self, user_id: int) -> bool:
        async with self._lock:
            partner = self._partner_map.pop(user_id, None)
            if partner is None:
                return False
            self._partner_map.pop(partner, None)
            ckey = self._couple_keys.pop(user_id, None)
            self._couple_keys.pop(partner, None)
            if ckey:
                await self._fb_delete(f"couples/{ckey}")
            return True

    # ── Giveaways (💎 ulashish) ───────────────────────────────────────────────
    async def create_giveaway(self, chat_id: int, creator_id: int, creator_name: str, amount: int) -> int:
        async with self._lock:
            seq = int(self._meta.get("giveaway_seq") or "0") + 1
            self._meta["giveaway_seq"] = str(seq)
            g = {
                "id": seq,
                "chat_id": chat_id,
                "creator_id": creator_id,
                "creator_name": creator_name[:64],
                "total_gems": amount,
                "remaining_gems": amount,
                "claimed": [],
                "created_at": int(time.time()),
            }
            self._giveaways[str(seq)] = g
            await self.set_meta("giveaway_seq", str(seq))
            await self._fb_put(f"giveaways/g_{seq}", g)
            return seq

    async def claim_giveaway(self, giveaway_id: int, user_id: int, user_name: str) -> tuple[bool, str, dict | None]:
        async with self._lock:
            g = self._giveaways.get(str(giveaway_id))
            if not g:
                return False, "Sovg'a topilmadi.", None
            claimed: list[dict] = list(g.get("claimed") or [])
            if int(g["remaining_gems"]) <= 0:
                return False, "Barcha olmoslar olib bo'lindi!", dict(g)
            if any(int(x["uid"]) == user_id for x in claimed):
                return False, "Siz bu sovg'adan allaqachon olgansiz!", dict(g)
            if int(g["creator_id"]) == user_id:
                return False, "O'zingiz ulashgan olmosni ololmaysiz :)", dict(g)
            claimed.append({"uid": user_id, "name": user_name[:32]})
            rem = int(g["remaining_gems"]) - 1
            g["remaining_gems"] = rem
            g["claimed"] = claimed
            await self._fb_patch(
                f"giveaways/g_{giveaway_id}",
                {"remaining_gems": rem, "claimed": claimed},
            )
        await self.add_balance(user_id, diamonds=1)
        out = dict(g)
        out["claimed"] = claimed
        return True, "Siz 1 💎 olmos oldingiz!", out

    # ── Promo Codes ───────────────────────────────────────────────────────────
    async def create_promo(self, code: str, dollars: int, diamonds: int, max_uses: int = 100) -> None:
        c = code.strip().upper()
        async with self._lock:
            existing = self._promo_codes.get(c)
            used = list(existing.get("used") or []) if existing else []
            promo = {
                "code": c,
                "dollars": int(dollars),
                "diamonds": int(diamonds),
                "max_uses": int(max_uses),
                "used": used,
                "created_at": int(time.time()),
            }
            self._promo_codes[c] = promo
            await self._fb_put(f"promo_codes/{_encode_key(c)}", promo)

    async def list_promos(self) -> list[dict[str, Any]]:
        items = [dict(p) for p in self._promo_codes.values()]
        items.sort(key=lambda x: int(x.get("created_at") or 0), reverse=True)
        return items

    async def delete_promo(self, code: str) -> bool:
        c = code.strip().upper()
        async with self._lock:
            if c not in self._promo_codes:
                return False
            self._promo_codes.pop(c, None)
            await self._fb_delete(f"promo_codes/{_encode_key(c)}")
            return True

    async def redeem_promo(self, code: str, user_id: int) -> tuple[bool, str]:
        c = code.strip().upper()
        async with self._lock:
            promo = self._promo_codes.get(c)
            if not promo:
                return False, "❌ Bunday promokod topilmadi."
            used: list[int] = [int(x) for x in (promo.get("used") or [])]
            if user_id in used:
                return False, "⚠️ Siz bu promokodni allaqachon ishlatgansiz."
            if len(used) >= int(promo["max_uses"]):
                return False, "⚠️ Bu promokodning foydalanish limiti tugagan."
            used.append(user_id)
            promo["used"] = used
            await self._fb_patch(f"promo_codes/{_encode_key(c)}", {"used": used})
        await self.add_balance(user_id, dollars=int(promo["dollars"]), diamonds=int(promo["diamonds"]))
        return True, f"🎉 Promokod faollashtirildi!\n➕ +{promo['dollars']} 💵 | +{promo['diamonds']} 💎"

    # ── Admins (Dynamic sub-admins stored in Firebase) ────────────────────────
    async def list_admins(self) -> list[dict[str, Any]]:
        items = [dict(a) for a in self._admins.values()]
        items.sort(key=lambda x: int(x.get("created_at") or 0))
        return items

    def is_dynamic_admin(self, user_id: int | None) -> bool:
        return bool(user_id and str(user_id) in self._admins)

    async def add_admin(self, user_id: int, full_name: str = "", username: str = "", added_by: int = 0) -> None:
        uid_s = str(user_id)
        u = self._users.get(uid_s)
        entry = {
            "user_id": int(user_id),
            "full_name": (full_name or (u.get("full_name") if u else "") or f"Admin {user_id}")[:64],
            "username": (username or (u.get("username") if u else "") or "").lstrip("@")[:64],
            "added_by": int(added_by),
            "created_at": int(time.time()),
        }
        self._admins[uid_s] = entry
        await self._fb_put(f"admins/{uid_s}", entry)

    async def remove_admin(self, user_id: int) -> bool:
        uid_s = str(user_id)
        if uid_s not in self._admins:
            return False
        self._admins.pop(uid_s, None)
        await self._fb_delete(f"admins/{uid_s}")
        return True

    # ── Force Subscription Channels ───────────────────────────────────────────
    async def list_force_channels(self) -> list[dict[str, Any]]:
        items = [dict(c) for c in self._force_channels.values()]
        items.sort(key=lambda x: int(x.get("created_at") or 0))
        return items

    async def add_force_channel(
        self,
        channel_id: str,
        title: str,
        username: str = "",
        invite_link: str = "",
    ) -> dict[str, Any]:
        cid = str(channel_id).strip()
        entry = {
            "id": cid,
            "chat_id": cid,
            "title": (title or cid)[:100],
            "username": (username or "").lstrip("@")[:64],
            "invite_link": (invite_link or "").strip(),
            "created_at": int(time.time()),
        }
        self._force_channels[cid] = entry
        await self._fb_put(f"force_channels/{_encode_key(cid)}", entry)
        return dict(entry)

    async def remove_force_channel(self, channel_id: str) -> bool:
        cid = str(channel_id).strip()
        if cid not in self._force_channels:
            return False
        self._force_channels.pop(cid, None)
        await self._fb_delete(f"force_channels/{_encode_key(cid)}")
        return True

    # ── Global Ban Management ─────────────────────────────────────────────────
    def is_banned(self, user_id: int | None) -> bool:
        return bool(user_id and str(user_id) in self._banned_users)

    async def get_ban(self, user_id: int) -> dict[str, Any] | None:
        b = self._banned_users.get(str(user_id))
        return dict(b) if b else None

    async def ban_user(self, user_id: int, full_name: str = "", reason: str = "", banned_by: int = 0) -> None:
        uid_s = str(user_id)
        u = self._users.get(uid_s)
        entry = {
            "user_id": int(user_id),
            "full_name": (full_name or (u.get("full_name") if u else "") or f"User {user_id}")[:64],
            "reason": (reason or "Admin qarori")[:200],
            "banned_by": int(banned_by),
            "created_at": int(time.time()),
        }
        self._banned_users[uid_s] = entry
        await self._fb_put(f"banned_users/{uid_s}", entry)

    async def unban_user(self, user_id: int) -> bool:
        uid_s = str(user_id)
        if uid_s not in self._banned_users:
            return False
        self._banned_users.pop(uid_s, None)
        await self._fb_delete(f"banned_users/{uid_s}")
        return True

    async def list_banned_users(self) -> list[dict[str, Any]]:
        items = [dict(b) for b in self._banned_users.values()]
        items.sort(key=lambda x: int(x.get("created_at") or 0), reverse=True)
        return items

    # ── Leaderboards & Admin Analytics ────────────────────────────────────────
    async def top_players(self, limit: int = 15) -> list[dict[str, Any]]:
        users = [dict(u) for u in self._users.values()]
        users.sort(key=lambda r: (int(r.get("wins") or 0), int(r.get("dollars") or 0)), reverse=True)
        return users[:limit]

    async def top_groups(self, limit: int = 15) -> list[dict[str, Any]]:
        groups = [dict(g) for g in self._groups.values()]
        groups.sort(key=lambda r: (int(r.get("diamonds_donated") or 0), int(r.get("games_played") or 0)), reverse=True)
        return groups[:limit]

    async def stats_summary(self) -> dict[str, int]:
        total_games = sum(int(g.get("games_played") or 0) for g in self._groups.values())
        return {
            "users": len(self._users),
            "groups": len(self._groups),
            "games": total_games,
        }

    async def detailed_stats(self) -> dict[str, Any]:
        now = int(time.time())
        active_24h = 0
        active_7d = 0
        pro_users = 0
        total_dollars = 0
        total_diamonds = 0
        for u in self._users.values():
            la = int(u.get("last_active") or u.get("created_at") or 0)
            if now - la <= 86400:
                active_24h += 1
            if now - la <= 7 * 86400:
                active_7d += 1
            if int(u.get("pro_tier") or 0) > 0 and int(u.get("pro_until") or 0) > now:
                pro_users += 1
            total_dollars += int(u.get("dollars") or 0)
            total_diamonds += int(u.get("diamonds") or 0)

        total_games = sum(int(g.get("games_played") or 0) for g in self._groups.values())
        total_donated_gems = sum(int(g.get("diamonds_donated") or 0) for g in self._groups.values())
        return {
            "users": len(self._users),
            "active_24h": active_24h,
            "active_7d": active_7d,
            "pro_users": pro_users,
            "banned_users": len(self._banned_users),
            "groups": len(self._groups),
            "games": total_games,
            "total_dollars": total_dollars,
            "total_diamonds": total_diamonds,
            "donated_diamonds": total_donated_gems,
            "couples": len(self._partner_map) // 2,
            "promos": len(self._promo_codes),
            "admins": len(self._admins),
            "force_channels": len(self._force_channels),
        }

    async def all_user_ids(self) -> list[int]:
        return [int(uid_s) for uid_s in self._users.keys()]

    async def all_group_ids(self) -> list[int]:
        return [int(cid_s) for cid_s in self._groups.keys()]


db = Database()

# ============================================================================
# © Abdurazokov (https://t.me/incsuz)
# ============================================================================
