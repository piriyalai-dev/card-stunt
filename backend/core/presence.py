"""
👁️ Presence store — session-scoped evidence for the student viewer.

หลักการ (Batch 1):
- ไม่เขียน DB ต่อ heartbeat: ใช้ Redis (หรือ in-memory fallback ตอนเทสต์)
- แยก `http_reachable` / `sse_verified` / `cue_applied` — HTTP ไม่ทำให้ SSE เขียว
- probe nonce ออกโดย server, single-use, มี expiry; RTT ใช้ server-issued time
- ACK เก็บ per session; มี `received_seq`, `applied_seq`, `live_displayed`
  (อดีตที่เคย apply ≠ ตอนนี้กำลังแสดงฉากสด)
- identity record อยู่ตลอด event; session GC ไม่ลบ `ever_connected`/`last_verified`

⚠️ ฟีเจอร์นี้ถูกเปิดผ่าน `settings.PRESENCE_ENABLED` — router เป็นผู้ตรวจ flag
"""
from __future__ import annotations

import hashlib
import hmac
import logging
import secrets
import time
from typing import Any

from core.config import settings
from core.exceptions import ServiceUnavailableError

logger = logging.getLogger("PRESENCE")

PREFIX = settings.PRESENCE_KEY_PREFIX


# ── helpers ────────────────────────────────────────────────────────

def now_ms() -> int:
    return int(time.time() * 1000)


def identity_key(pirivoice_user_id: int | None, student_code: str | None) -> str | None:
    """stable identity: pv:<id> ก่อน; fallback sc:<code>; ไม่มีทั้งคู่ = None."""
    if pirivoice_user_id is not None:
        return f"pv:{int(pirivoice_user_id)}"
    sc = (student_code or "").strip()
    return f"sc:{sc}" if sc else None


def ewma(old: float, sample: float, alpha: float = settings.PRESENCE_RTT_EWMA_ALPHA) -> float:
    if old <= 0:
        return float(sample)
    return alpha * float(sample) + (1.0 - alpha) * float(old)


def jitter_next(old: float, sample: float, last: float) -> float:
    """RFC 3550-style jitter (approx.) — ใช้ใน in-memory path (Lua ทำแบบเดียวกัน)."""
    if last <= 0:
        return float(old)
    d = abs(float(sample) - float(last))
    return float(old) + (d - float(old)) / 16.0


# ── scoped presence token (HMAC; no DB / no Redis needed) ──────────

def _secret() -> bytes:
    raw = settings.JWT_SECRET or settings.SECRET_KEY or "pixelstand-presence-dev"
    return raw.encode("utf-8")


def sign_token(sid: str, event_id: int, user_id: int, identity: str, exp_ms: int) -> str:
    payload = f"p:{sid}:{int(event_id)}:{int(user_id)}:{identity}:{int(exp_ms)}"
    sig = hmac.new(_secret(), payload.encode("utf-8"), hashlib.sha256).hexdigest()[:40]
    return f"{int(exp_ms)}.{sig}"


def _verify_hmac(sid: str, event_id: int, user_id: int, identity: str, token: str | None) -> bool:
    if not token or "." not in token:
        return False
    exp_raw, sig = token.split(".", 1)
    try:
        exp_ms = int(exp_raw)
    except ValueError:
        return False
    if exp_ms <= now_ms():
        return False
    expected = hmac.new(
        _secret(),
        f"p:{sid}:{int(event_id)}:{int(user_id)}:{identity}:{exp_ms}".encode("utf-8"),
        hashlib.sha256,
    ).hexdigest()[:40]
    return hmac.compare_digest(expected, sig)


# ── pure classification (testable; ใช้ทั้ง memory/Redis snapshot) ─

def select_primary_session(sessions: list[dict], now: int, *, grace_ms: int = 5000) -> dict | None:
    """เลือก session ตัวแทน: freshest verified; ถ้า visible ใกล้เคียง ให้ visible."""
    if not sessions:
        return None
    open_sessions = [s for s in sessions if not int(s.get("closed", 0))]
    candidates = open_sessions or sessions
    verified = [s for s in candidates if int(s.get("last_verified_ms", 0)) > 0]
    pool = verified or candidates
    if not pool:
        return None
    # tie-break: verified ใหม่สุด → ตัวที่กำลังแสดง live → session ที่เปิดใหม่กว่า
    # (สองแท็บ pong ใน ms เดียวกันไม่ควรเลือกแท็บที่ไม่ได้ ACK)
    def freshness(s: dict) -> tuple[int, int, int]:
        return (
            int(s.get("last_verified_ms", 0) or 0),
            int(s.get("live_displayed", 0) or 0),
            int(s.get("opened_ms", 0) or 0),
        )

    best = max(pool, key=freshness)
    visible = [
        s for s in pool
        if (s.get("visibility") or "visible") == "visible"
        and int(s.get("last_verified_ms", 0)) > 0
    ]
    if visible:
        vbest = max(visible, key=freshness)
        if int(best.get("last_verified_ms", 0)) - int(vbest.get("last_verified_ms", 0)) <= grace_ms:
            return vbest
    return best


def classify_identity(identity: dict, sessions: list[dict], now: int) -> dict:
    """จัดสถานะ network ตาม precedence ที่กำหนดใน Revision 3 (finding 3)."""
    open_sessions = [s for s in sessions if not int(s.get("closed", 0))]
    verified = [s for s in sessions if int(s.get("last_verified_ms", 0)) > 0]
    last_verified = max((int(s.get("last_verified_ms", 0)) for s in verified), default=0)
    ever = bool(identity.get("ever_connected")) or bool(verified)
    last_http = int(identity.get("last_http_ms", 0))
    warn_ms = max(1, int(settings.PRESENCE_WARN_AFTER_SECONDS * 1000))
    offline_ms = max(warn_ms + 1, int(settings.PRESENCE_OFFLINE_AFTER_SECONDS * 1000))

    if not ever:
        if open_sessions:
            state, reason = "degraded", "unverified"
        elif last_http and now - last_http <= 60_000:
            state, reason = "degraded", "http_only"
        else:
            state, reason = "unknown", None
        next_at = None
    else:
        primary = select_primary_session(sessions, now)
        age = now - last_verified if last_verified else 10**18
        all_closed = bool(sessions) and not open_sessions
        if all_closed:
            # ปิดหน้าอย่างสุภาพ = red ทันที (ไม่ต้องรอ offline threshold)
            state, reason = "unreachable", "disconnected"
            next_at = None
        elif age > offline_ms:
            state, reason = "unreachable", "no_verified_sse"
            next_at = None
        else:
            reasons: list[str] = []
            if primary and (primary.get("visibility") or "visible") == "hidden":
                reasons.append("hidden")
            srtt = int(primary.get("srtt", 0)) if primary else 0
            jit = float(primary.get("jitter", 0)) if primary else 0.0
            probes = int(primary.get("probes_sent", 0)) if primary else 0
            timeouts = int(primary.get("timeouts", 0)) if primary else 0
            if srtt > settings.PRESENCE_RTT_WARN_MS:
                reasons.append("high_rtt")
            if jit > settings.PRESENCE_JITTER_WARN_MS:
                reasons.append("jitter")
            if probes and timeouts / max(1, probes) > 0.2:
                reasons.append("timeouts")
            bad = int(identity.get("bad_streak", 0))
            good = int(identity.get("good_streak", 0))
            if bad >= 2 or reasons:
                state, reason = "degraded", (reasons[0] if reasons else "unstable")
            elif good >= 2:
                state, reason = "healthy", None
            else:
                # ยังไม่ยืนยันพอ: ถ้าเคย healthy ให้คงไว้ ไม่ flicker
                prev = identity.get("state")
                state = prev if prev in ("healthy", "degraded") else "degraded"
                reason = None if state == "healthy" else "unverified"
            next_at = last_verified + offline_ms
    return {
        "state": state,
        "reason": reason,
        "ever_connected": ever,
        "last_verified_ms": last_verified,
        "last_http_ms": last_http,
        "next_state_at_ms": next_at,
        "primary_sid": (select_primary_session(sessions, now) or {}).get("sid"),
    }


# ── store ──────────────────────────────────────────────────────────

class PresenceStore:
    """Redis-backed ด้วย Lua atomicity; in-memory fallback สำหรับเทสต์/ไม่มี Redis."""

    def __init__(self) -> None:
        self._sessions: dict[str, dict] = {}
        self._identities: dict[tuple[int, str], dict] = {}
        self._event_sessions: dict[int, set[str]] = {}
        self._act: dict[tuple[int, str], int] = {}

    # -- mode / redis -------------------------------------------------
    @property
    def memory_mode(self) -> bool:
        # เทสต์ใช้ memory เสมอ เพื่อไม่แตะ Redis production โดยไม่ตั้งใจ
        return settings.ENV == "test" or not settings.REDIS_URL

    def _redis(self):
        from core.cache import _redis

        return _redis()

    def _need_redis(self):
        r = self._redis()
        if r is None:
            raise ServiceUnavailableError("presence store ไม่พร้อม (Redis)")
        return r

    # -- keys ---------------------------------------------------------
    @staticmethod
    def _sess_key(sid: str) -> str:
        return f"{PREFIX}:sess:{sid}"

    @staticmethod
    def _id_key(event_id: int, identity: str) -> str:
        return f"{PREFIX}:id:{int(event_id)}:{identity}"

    @staticmethod
    def _set_key(event_id: int) -> str:
        return f"{PREFIX}:sessions:{int(event_id)}"

    @staticmethod
    def _act_key(event_id: int) -> str:
        return f"{PREFIX}:act:{int(event_id)}"

    # -- sessions -----------------------------------------------------
    async def open_session(
        self, *, event_id: int, slug: str, user_id: int, identity: str, now: int | None = None,
    ) -> dict:
        now = now or now_ms()
        sid = secrets.token_urlsafe(18)
        exp = now + settings.PRESENCE_TOKEN_TTL_SECONDS * 1000
        ptoken = sign_token(sid, event_id, user_id, identity, exp)
        rec = {
            "sid": sid, "event_id": int(event_id), "slug": slug,
            "user_id": int(user_id), "identity": identity,
            "opened_ms": now, "last_verified_ms": 0, "last_disconnect_ms": 0,
            "closed": 0, "visibility": "visible", "mode": "list", "cache_ok": 0,
            "srtt": 0, "last_rtt": 0, "jitter": 0.0,
            "probes_sent": 0, "pongs_ok": 0, "pongs_late": 0, "timeouts": 0,
            "pending_n": "", "pending_issued_ms": 0, "pending_expires_ms": 0,
            "received_seq": 0, "applied_seq": 0, "live_displayed": 0,
            "ack_stunt_id": 0, "ack_received_ms": 0, "ack_applied_ms": 0,
        }
        id_rec = {
            "event_id": int(event_id), "identity": identity,
            "ever_connected": 0, "first_seen_ms": 0, "last_verified_ms": 0,
            "last_http_ms": 0, "last_disconnect_ms": 0, "open_sessions": 1,
            "good_streak": 0, "bad_streak": 0, "state": "unknown",
        }
        if self.memory_mode:
            self._sessions[sid] = rec
            self._event_sessions.setdefault(int(event_id), set()).add(sid)
            cur = self._identities.get((int(event_id), identity))
            if cur is None:
                self._identities[(int(event_id), identity)] = id_rec
            else:
                cur["open_sessions"] = int(cur.get("open_sessions", 0)) + 1
        else:
            r = self._need_redis()
            ttl = settings.PRESENCE_SESSION_TTL_SECONDS
            id_ttl = settings.PRESENCE_IDENTITY_TTL_SECONDS
            try:
                pipe = r.pipeline()
                pipe.hset(self._sess_key(sid), mapping=rec)
                pipe.expire(self._sess_key(sid), ttl)
                # ⚠️ identity record ต้องอยู่ตลอด event — ห้าม overwrite ever_connected/
                # last_verified ของ session ก่อนหน้า (HSETNX เฉพาะ field ที่ยังไม่มี)
                pipe.hsetnx(self._id_key(event_id, identity), "event_id", int(event_id))
                pipe.hsetnx(self._id_key(event_id, identity), "identity", identity)
                for field, value in (
                    ("ever_connected", 0), ("first_seen_ms", 0), ("last_verified_ms", 0),
                    ("last_http_ms", 0), ("last_disconnect_ms", 0),
                    ("good_streak", 0), ("bad_streak", 0), ("state", "unknown"),
                ):
                    pipe.hsetnx(self._id_key(event_id, identity), field, value)
                pipe.hincrby(self._id_key(event_id, identity), "open_sessions", 1)
                pipe.expire(self._id_key(event_id, identity), id_ttl)
                pipe.sadd(self._set_key(event_id), sid)
                pipe.expire(self._set_key(event_id), id_ttl)
                await pipe.execute()
            except Exception as e:  # noqa: BLE001
                logger.warning("presence open_session ล้มเหลว: %s", e)
                raise ServiceUnavailableError("presence store ไม่พร้อม (Redis)") from e
        return {"sid": sid, "ptoken": ptoken, "ptoken_exp_ms": exp}

    async def get_session(self, sid: str) -> dict | None:
        if self.memory_mode:
            rec = self._sessions.get(sid)
            return dict(rec) if rec else None
        r = self._need_redis()
        try:
            raw = await r.hgetall(self._sess_key(sid))
        except Exception as e:  # noqa: BLE001
            raise ServiceUnavailableError("presence store ไม่พร้อม (Redis)") from e
        return self._parse_session(raw) if raw else None

    async def close_session(self, sid: str, now: int | None = None) -> None:
        now = now or now_ms()
        if self.memory_mode:
            rec = self._sessions.get(sid)
            if not rec or int(rec.get("closed", 0)):
                return
            rec["closed"] = 1
            rec["last_disconnect_ms"] = now
            ident = self._identities.get((int(rec["event_id"]), rec["identity"]))
            if ident:
                ident["last_disconnect_ms"] = now
                ident["open_sessions"] = max(0, int(ident.get("open_sessions", 1)) - 1)
            return
        r = self._need_redis()
        try:
            raw = await r.hgetall(self._sess_key(sid))
            if not raw:
                return
            rec = self._parse_session(raw)
            if int(rec.get("closed", 0)):
                return
            pipe = r.pipeline()
            pipe.hset(self._sess_key(sid), mapping={"closed": 1, "last_disconnect_ms": now})
            pipe.expire(self._sess_key(sid), settings.PRESENCE_SESSION_TTL_SECONDS)
            pipe.hset(self._id_key(rec["event_id"], rec["identity"]), mapping={"last_disconnect_ms": now})
            pipe.hincrby(self._id_key(rec["event_id"], rec["identity"]), "open_sessions", -1)
            pipe.expire(self._id_key(rec["event_id"], rec["identity"]), settings.PRESENCE_IDENTITY_TTL_SECONDS)
            await pipe.execute()
        except Exception as e:  # noqa: BLE001
            logger.warning("presence close_session ล้มเหลว: %s", e)

    async def ensure_session(self, context: dict, sid: str, now: int | None = None) -> bool:
        """กู้ session หลัง Redis restart — generator มี context อยู่ในหน่วยความจำ."""
        existing = await self.get_session(sid)
        if existing:
            return True
        now = now or now_ms()
        exp = now + settings.PRESENCE_TOKEN_TTL_SECONDS * 1000
        ptoken = sign_token(sid, context["event_id"], context["user_id"], context["identity"], exp)
        rec = {
            "sid": sid, "event_id": int(context["event_id"]), "slug": context["slug"],
            "user_id": int(context["user_id"]), "identity": context["identity"],
            "opened_ms": now, "last_verified_ms": 0, "last_disconnect_ms": 0,
            "closed": 0, "visibility": "visible", "mode": "list", "cache_ok": 0,
            "srtt": 0, "last_rtt": 0, "jitter": 0.0,
            "probes_sent": 0, "pongs_ok": 0, "pongs_late": 0, "timeouts": 0,
            "pending_n": "", "pending_issued_ms": 0, "pending_expires_ms": 0,
            "received_seq": 0, "applied_seq": 0, "live_displayed": 0,
            "ack_stunt_id": 0, "ack_received_ms": 0, "ack_applied_ms": 0,
        }
        if self.memory_mode:
            self._sessions[sid] = rec
            self._event_sessions.setdefault(int(context["event_id"]), set()).add(sid)
            return True
        r = self._need_redis()
        try:
            pipe = r.pipeline()
            pipe.hset(self._sess_key(sid), mapping=rec)
            pipe.expire(self._sess_key(sid), settings.PRESENCE_SESSION_TTL_SECONDS)
            pipe.sadd(self._set_key(context["event_id"]), sid)
            await pipe.execute()
            return True
        except Exception:  # noqa: BLE001
            return False

    # -- probe / pong --------------------------------------------------
    async def issue_probe(
        self, sid: str, interval_ms: int, *, force: bool = False, now: int | None = None,
    ) -> dict | None:
        now = now or now_ms()
        nonce = secrets.token_urlsafe(9)
        nonce_ttl = settings.PRESENCE_NONCE_TTL_SECONDS
        ptoken = None
        if self.memory_mode:
            rec = self._sessions.get(sid)
            if not rec or int(rec.get("closed", 0)):
                return None
            pending = rec.get("pending_n") or ""
            if pending:
                if now <= int(rec.get("pending_expires_ms", 0)):
                    return None
                rec["timeouts"] = int(rec.get("timeouts", 0)) + 1
            lv = int(rec.get("last_verified_ms", 0))
            if not force and lv > 0 and (now - lv) < int(interval_ms * 0.8):
                return None
            rec.update({
                "pending_n": nonce, "pending_issued_ms": now,
                "pending_expires_ms": now + nonce_ttl * 1000,
                "probes_sent": int(rec.get("probes_sent", 0)) + 1,
            })
        else:
            r = self._need_redis()
            script = """
            local key = KEYS[1]
            local n = ARGV[1]
            local now = tonumber(ARGV[2])
            local interval = tonumber(ARGV[3])
            local force = tonumber(ARGV[4])
            local nonce_ttl = tonumber(ARGV[5])
            local ttl = tonumber(ARGV[6])
            if redis.call('EXISTS', key) == 0 then return {0, 'missing'} end
            if tonumber(redis.call('HGET', key, 'closed') or '0') == 1 then return {0, 'closed'} end
            local pending = redis.call('HGET', key, 'pending_n')
            if pending and pending ~= '' then
                local exp = tonumber(redis.call('HGET', key, 'pending_expires_ms') or '0')
                if now <= exp then return {0, 'pending'} end
                redis.call('HINCRBY', key, 'timeouts', 1)
            end
            local lv = tonumber(redis.call('HGET', key, 'last_verified_ms') or '0')
            if force == 0 and lv > 0 and (now - lv) < math.floor(interval * 0.8) then
                return {0, 'fresh'}
            end
            redis.call('HSET', key, 'pending_n', n, 'pending_issued_ms', now,
                       'pending_expires_ms', now + nonce_ttl)
            redis.call('HINCRBY', key, 'probes_sent', 1)
            redis.call('EXPIRE', key, ttl)
            return {1, n, now}
            """
            try:
                res = await r.eval(
                    script, 1, self._sess_key(sid), nonce, now, int(interval_ms),
                    1 if force else 0, nonce_ttl * 1000, settings.PRESENCE_SESSION_TTL_SECONDS,
                )
            except Exception as e:  # noqa: BLE001
                raise ServiceUnavailableError("presence store ไม่พร้อม (Redis)") from e
            if not res or int(res[0]) != 1:
                return None
        # token ใหม่ทุก probe — กันหมดอายุระหว่างงาน
        exp = now + settings.PRESENCE_TOKEN_TTL_SECONDS * 1000
        rec = self._sessions.get(sid) if self.memory_mode else None
        if rec:
            ptoken = sign_token(sid, rec["event_id"], rec["user_id"], rec["identity"], exp)
        else:
            # Redis path: caller ใส่ token จาก session context เอง (ดู router)
            ptoken = None
        return {
            "n": nonce, "issued_ms": now, "expires_ms": now + nonce_ttl * 1000,
            "ptoken": ptoken, "ptoken_exp_ms": exp if ptoken else None,
        }

    async def record_pong(
        self, sid: str, nonce: str, *, visibility: str, mode: str, cache_ok: bool,
        now: int | None = None,
    ) -> dict:
        now = now or now_ms()
        timeout_ms = int(settings.PRESENCE_PROBE_TIMEOUT_SECONDS * 1000)
        if self.memory_mode:
            rec = self._sessions.get(sid)
            if not rec:
                return {"ok": False, "reason": "missing"}
            if int(rec.get("closed", 0)):
                return {"ok": False, "reason": "closed"}
            if not rec.get("pending_n") or rec["pending_n"] != nonce:
                return {"ok": False, "reason": "invalid_nonce"}
            expires = int(rec.get("pending_expires_ms", 0))
            issued = int(rec.get("pending_issued_ms", 0))
            rec["pending_n"] = ""
            if now > expires:
                rec["timeouts"] = int(rec.get("timeouts", 0)) + 1
                return {"ok": False, "reason": "expired"}
            rtt = max(0, now - issued)
            rtt = min(rtt, settings.PRESENCE_MAX_RTT_MS)
            late = rtt > timeout_ms
            last_rtt = float(rec.get("last_rtt", 0))
            rec["jitter"] = jitter_next(float(rec.get("jitter", 0)), rtt, last_rtt)
            rec["last_rtt"] = rtt
            rec["srtt"] = int(ewma(rec.get("srtt", 0), rtt))
            rec["last_verified_ms"] = now
            rec["visibility"] = visibility
            rec["mode"] = mode
            rec["cache_ok"] = 1 if cache_ok else 0
            rec["pongs_late" if late else "pongs_ok"] = int(rec.get("pongs_late" if late else "pongs_ok", 0)) + 1
            ident = self._identities.get((int(rec["event_id"]), rec["identity"]))
            if ident is not None:
                self._touch_identity_pong(ident, rec, now)
            return {
                "ok": True, "rtt_ms": rtt, "srtt_ms": rec["srtt"],
                "jitter_ms": rec["jitter"], "late": late,
            }

        r = self._need_redis()
        # อ่าน session เพื่อเอา event/identity (1 GET) แล้วใช้ Lua atomic
        try:
            rec = await self.get_session(sid)
        except ServiceUnavailableError:
            raise
        if not rec:
            return {"ok": False, "reason": "missing"}
        if int(rec.get("closed", 0)):
            return {"ok": False, "reason": "closed"}
        script = """
        local key = KEYS[1]
        local idkey = KEYS[2]
        local n = ARGV[1]
        local now = tonumber(ARGV[2])
        local visibility = ARGV[3]
        local mode = ARGV[4]
        local cache_ok = ARGV[5]
        local timeout_ms = tonumber(ARGV[6])
        local ttl = tonumber(ARGV[7])
        local idttl = tonumber(ARGV[8])
        local rtt_warn = tonumber(ARGV[9])
        local jitter_warn = tonumber(ARGV[10])
        local alpha = tonumber(ARGV[11])
        local max_rtt = tonumber(ARGV[12])
        if redis.call('EXISTS', key) == 0 then return {0, 'missing'} end
        local pending = redis.call('HGET', key, 'pending_n')
        if not pending or pending ~= n then return {0, 'invalid_nonce'} end
        local issued = tonumber(redis.call('HGET', key, 'pending_issued_ms') or '0')
        local expires = tonumber(redis.call('HGET', key, 'pending_expires_ms') or '0')
        redis.call('HDEL', key, 'pending_n', 'pending_issued_ms', 'pending_expires_ms')
        if now > expires then
            redis.call('HINCRBY', key, 'timeouts', 1)
            redis.call('EXPIRE', key, ttl)
            return {0, 'expired'}
        end
        local rtt = math.max(0, now - issued)
        if rtt > max_rtt then rtt = max_rtt end
        local late = 0
        if rtt > timeout_ms then late = 1 end
        local old_srtt = tonumber(redis.call('HGET', key, 'srtt') or '0')
        local srtt = old_srtt
        if old_srtt <= 0 then srtt = rtt else srtt = math.floor(alpha * rtt + (1 - alpha) * old_srtt) end
        local last_rtt = tonumber(redis.call('HGET', key, 'last_rtt') or '0')
        local jit = tonumber(redis.call('HGET', key, 'jitter') or '0')
        if last_rtt > 0 then
            local d = math.abs(rtt - last_rtt)
            jit = jit + (d - jit) / 16
        end
        redis.call('HSET', key, 'last_rtt', rtt, 'srtt', srtt, 'jitter', jit,
                   'last_verified_ms', now, 'visibility', visibility, 'mode', mode,
                   'cache_ok', cache_ok)
        redis.call('HINCRBY', key, late == 1 and 'pongs_late' or 'pongs_ok', 1)
        redis.call('EXPIRE', key, ttl)
        local ever = tonumber(redis.call('HGET', idkey, 'ever_connected') or '0')
        local first = tonumber(redis.call('HGET', idkey, 'first_seen_ms') or '0')
        if first == 0 then first = now end
        local good = 0
        if visibility == 'visible' and srtt <= rtt_warn and jit <= jitter_warn then good = 1 end
        local good_streak = tonumber(redis.call('HGET', idkey, 'good_streak') or '0')
        local bad_streak = tonumber(redis.call('HGET', idkey, 'bad_streak') or '0')
        if good == 1 then good_streak = good_streak + 1; bad_streak = 0
        else good_streak = 0; bad_streak = bad_streak + 1 end
        redis.call('HSET', idkey, 'ever_connected', 1, 'first_seen_ms', first,
                   'last_verified_ms', now, 'good_streak', good_streak, 'bad_streak', bad_streak)
        redis.call('EXPIRE', idkey, idttl)
        return {1, tostring(rtt), tostring(srtt), tostring(jit), tostring(late)}
        """
        try:
            res = await r.eval(
                script, 2, self._sess_key(sid), self._id_key(rec["event_id"], rec["identity"]),
                nonce, now, visibility, mode, 1 if cache_ok else 0, timeout_ms,
                settings.PRESENCE_SESSION_TTL_SECONDS, settings.PRESENCE_IDENTITY_TTL_SECONDS,
                settings.PRESENCE_RTT_WARN_MS, settings.PRESENCE_JITTER_WARN_MS,
                settings.PRESENCE_RTT_EWMA_ALPHA, settings.PRESENCE_MAX_RTT_MS,
            )
        except Exception as e:  # noqa: BLE001
            raise ServiceUnavailableError("presence store ไม่พร้อม (Redis)") from e
        if not res or int(res[0]) != 1:
            reason = res[1] if len(res) > 1 else "invalid"
            return {"ok": False, "reason": str(reason)}
        return {
            "ok": True, "rtt_ms": int(res[1]), "srtt_ms": int(res[2]),
            "jitter_ms": float(res[3]), "late": bool(int(res[4])),
        }

    @staticmethod
    def _touch_identity_pong(ident: dict, rec: dict, now: int) -> None:
        ident["ever_connected"] = 1
        if not ident.get("first_seen_ms"):
            ident["first_seen_ms"] = now
        ident["last_verified_ms"] = max(int(ident.get("last_verified_ms", 0)), now)
        good = (
            (rec.get("visibility") or "visible") == "visible"
            and int(rec.get("srtt", 0)) <= settings.PRESENCE_RTT_WARN_MS
            and float(rec.get("jitter", 0)) <= settings.PRESENCE_JITTER_WARN_MS
        )
        if good:
            ident["good_streak"] = int(ident.get("good_streak", 0)) + 1
            ident["bad_streak"] = 0
        else:
            ident["good_streak"] = 0
            ident["bad_streak"] = int(ident.get("bad_streak", 0)) + 1

    # -- cue ack -------------------------------------------------------
    async def record_cue_ack(
        self, sid: str, *, received_seq: int, applied_seq: int, stunt_id: int | None,
        applied: bool, mode: str, cache_ok: bool, now: int | None = None,
    ) -> dict:
        now = now or now_ms()
        if self.memory_mode:
            rec = self._sessions.get(sid)
            if not rec:
                return {"ok": False, "reason": "missing"}
            if int(rec.get("closed", 0)):
                return {"ok": False, "reason": "closed"}
            changed = self._apply_ack(rec, received_seq, applied_seq, stunt_id, applied, now)
            ident = self._identities.get((int(rec["event_id"]), rec["identity"]))
            if ident is not None:
                ident["last_http_ms"] = now
            rec["mode"] = mode
            rec["cache_ok"] = 1 if cache_ok else 0
            return {"ok": True, "changed": changed}

        r = self._need_redis()
        try:
            rec = await self.get_session(sid)
        except ServiceUnavailableError:
            raise
        if not rec:
            return {"ok": False, "reason": "missing"}
        if int(rec.get("closed", 0)):
            return {"ok": False, "reason": "closed"}
        script = """
        local key = KEYS[1]
        local idkey = KEYS[2]
        local received = tonumber(ARGV[1])
        local applied_seq = tonumber(ARGV[2])
        local stunt = tonumber(ARGV[3])
        local applied = tonumber(ARGV[4])
        local now = tonumber(ARGV[5])
        local ttl = tonumber(ARGV[6])
        local idttl = tonumber(ARGV[7])
        local mode = ARGV[8]
        local cache_ok = ARGV[9]
        if redis.call('EXISTS', key) == 0 then return {0, 'missing'} end
        if tonumber(redis.call('HGET', key, 'closed') or '0') == 1 then return {0, 'closed'} end
        local old_received = tonumber(redis.call('HGET', key, 'received_seq') or '0')
        local old_applied = tonumber(redis.call('HGET', key, 'applied_seq') or '0')
        local old_displayed = tonumber(redis.call('HGET', key, 'live_displayed') or '0')
        local changed = 0
        if received > old_received then
            redis.call('HSET', key, 'received_seq', received, 'ack_received_ms', now)
            changed = 1
        end
        if applied == 1 then
            if applied_seq > old_applied then
                redis.call('HSET', key, 'applied_seq', applied_seq, 'ack_applied_ms', now)
                changed = 1
            end
            if old_displayed == 0 then
                redis.call('HSET', key, 'ack_applied_ms', now)
                changed = 1
            end
            redis.call('HSET', key, 'live_displayed', 1, 'ack_stunt_id', stunt)
        else
            if old_displayed ~= 0 then changed = 1 end
            redis.call('HSET', key, 'live_displayed', 0)
        end
        redis.call('HSET', key, 'mode', mode, 'cache_ok', cache_ok)
        redis.call('EXPIRE', key, ttl)
        redis.call('HSET', idkey, 'last_http_ms', now)
        redis.call('EXPIRE', idkey, idttl)
        return {1, changed}
        """
        try:
            res = await r.eval(
                script, 2, self._sess_key(sid), self._id_key(rec["event_id"], rec["identity"]),
                int(received_seq), int(applied_seq), int(stunt_id or 0), 1 if applied else 0,
                now, settings.PRESENCE_SESSION_TTL_SECONDS, settings.PRESENCE_IDENTITY_TTL_SECONDS,
                mode, 1 if cache_ok else 0,
            )
        except Exception as e:  # noqa: BLE001
            raise ServiceUnavailableError("presence store ไม่พร้อม (Redis)") from e
        if not res or int(res[0]) != 1:
            return {"ok": False, "reason": str(res[1]) if len(res) > 1 else "invalid"}
        return {"ok": True, "changed": bool(int(res[1]))}

    @staticmethod
    def _apply_ack(
        rec: dict, received_seq: int, applied_seq: int, stunt_id: int | None,
        applied: bool, now: int,
    ) -> bool:
        changed = False
        if received_seq > int(rec.get("received_seq", 0)):
            rec["received_seq"] = int(received_seq)
            rec["ack_received_ms"] = now
            changed = True
        if applied:
            if applied_seq > int(rec.get("applied_seq", 0)):
                rec["applied_seq"] = int(applied_seq)
                rec["ack_applied_ms"] = now
                changed = True
            if not int(rec.get("live_displayed", 0)):
                rec["ack_applied_ms"] = now
                changed = True
            rec["live_displayed"] = 1
            rec["ack_stunt_id"] = int(stunt_id or 0)
        else:
            if int(rec.get("live_displayed", 0)):
                changed = True
            rec["live_displayed"] = 0
        return changed

    # -- HTTP evidence --------------------------------------------------
    async def touch_http(self, event_id: int, identity: str, now: int | None = None) -> None:
        now = now or now_ms()
        if self.memory_mode:
            self._act[(int(event_id), identity)] = now
            ident = self._identities.get((int(event_id), identity))
            if ident is not None:
                ident["last_http_ms"] = now
            return
        r = self._redis()
        if r is None:
            return
        try:
            pipe = r.pipeline()
            pipe.hset(self._act_key(event_id), identity, now)
            pipe.expire(self._act_key(event_id), settings.PRESENCE_IDENTITY_TTL_SECONDS)
            pipe.hset(self._id_key(event_id, identity), "last_http_ms", now)
            pipe.expire(self._id_key(event_id, identity), settings.PRESENCE_IDENTITY_TTL_SECONDS)
            await pipe.execute()
        except Exception:  # noqa: BLE001 — HTTP evidence เป็นของเสริม
            logger.debug("presence touch_http ล้มเหลว", exc_info=True)

    # -- snapshot (สำหรับ test/readiness ในอนาคต) ----------------------
    async def snapshot(self, event_id: int, now: int | None = None) -> dict:
        now = now or now_ms()
        sessions: list[dict] = []
        identities: list[dict] = []
        if self.memory_mode:
            sids = list(self._event_sessions.get(int(event_id), ()))
            sessions = [dict(self._sessions[s]) for s in sids if s in self._sessions]
            identities = [
                dict(v) for (eid, _), v in self._identities.items() if eid == int(event_id)
            ]
        else:
            r = self._need_redis()
            try:
                sids = await r.smembers(self._set_key(event_id))
                if sids:
                    pipe = r.pipeline()
                    for sid in sids:
                        pipe.hgetall(self._sess_key(sid))
                    for raw in await pipe.execute():
                        if raw:
                            sessions.append(self._parse_session(raw))
                cursor = 0
                prefix = f"{PREFIX}:id:{int(event_id)}:"
                keys: list[str] = []
                while True:
                    cursor, batch = await r.scan(cursor=cursor, match=prefix + "*", count=200)
                    keys.extend(batch)
                    if cursor == 0:
                        break
                if keys:
                    pipe = r.pipeline()
                    for key in keys:
                        pipe.hgetall(key)
                    for key, raw in zip(keys, await pipe.execute()):
                        if raw:
                            identities.append(self._parse_identity(raw, key[len(prefix):], event_id))
            except Exception as e:  # noqa: BLE001
                raise ServiceUnavailableError("presence store ไม่พร้อม (Redis)") from e

        by_identity: dict[str, list[dict]] = {}
        for s in sessions:
            by_identity.setdefault(s.get("identity", ""), []).append(s)
        # HTTP evidence ที่ไม่เคยเปิด SSE: memory mode ไม่มี identity record
        # (Redis มี hset ใน touch_http) ⇒ union `_act` ให้พฤติกรรมเท่ากัน
        if self.memory_mode:
            for (eid, ident) in self._act:
                if eid == int(event_id):
                    by_identity.setdefault(ident, [])
        id_by_identity = {i.get("identity"): i for i in identities}
        # identity ที่ session ถูก GC ไปแล้วต้องยังอยู่ใน snapshot (ever_connected/last_seen)
        for ident in id_by_identity:
            by_identity.setdefault(ident, [])
        out = []
        for ident, group in by_identity.items():
            id_rec = id_by_identity.get(ident, {
                "event_id": int(event_id), "identity": ident,
                "ever_connected": 1 if any(int(s.get("last_verified_ms", 0)) for s in group) else 0,
                "first_seen_ms": 0, "last_verified_ms": 0, "last_http_ms": 0,
                "last_disconnect_ms": 0, "open_sessions": 0,
                "good_streak": 0, "bad_streak": 0, "state": "unknown",
            })
            # HTTP evidence จาก act (memory)
            if self.memory_mode:
                id_rec["last_http_ms"] = max(
                    int(id_rec.get("last_http_ms", 0)),
                    int(self._act.get((int(event_id), ident), 0)),
                )
            cls = classify_identity(id_rec, group, now)
            primary = select_primary_session(group, now)
            out.append({
                **cls,
                "identity": ident,
                "sessions": sorted(
                    group,
                    key=lambda s: (s.get("sid") != (primary or {}).get("sid"),
                                   -int(s.get("last_verified_ms", 0))),
                ),
            })
        return {"event_id": int(event_id), "generated_ms": now, "identities": out}

    # -- parsing -------------------------------------------------------
    @staticmethod
    def _parse_int(v: Any, default: int = 0) -> int:
        try:
            return int(v)
        except (TypeError, ValueError):
            return default

    @classmethod
    def _parse_session(cls, raw: dict) -> dict:
        ints = (
            "event_id", "user_id", "opened_ms", "last_verified_ms", "last_disconnect_ms",
            "closed", "cache_ok", "srtt", "last_rtt", "probes_sent", "pongs_ok",
            "pongs_late", "timeouts", "pending_issued_ms", "pending_expires_ms",
            "received_seq", "applied_seq", "live_displayed", "ack_stunt_id",
            "ack_received_ms", "ack_applied_ms",
        )
        rec = {k: (v.decode() if isinstance(v, bytes) else v) for k, v in raw.items()}
        for k in ints:
            rec[k] = cls._parse_int(rec.get(k, 0))
        rec["jitter"] = float(rec.get("jitter", 0) or 0)
        rec["pending_n"] = rec.get("pending_n", "") or ""
        return rec

    @classmethod
    def _parse_identity(cls, raw: dict, identity: str, event_id: int) -> dict:
        rec = {k: (v.decode() if isinstance(v, bytes) else v) for k, v in raw.items()}
        rec["event_id"] = event_id
        rec["identity"] = identity
        for k in (
            "ever_connected", "first_seen_ms", "last_verified_ms", "last_http_ms",
            "last_disconnect_ms", "open_sessions", "good_streak", "bad_streak",
        ):
            rec[k] = cls._parse_int(rec.get(k, 0))
        return rec


store = PresenceStore()


# ── module-level API (router เรียกได้ตรง ๆ) ─────────────────────────

async def open_session(**kwargs) -> dict:
    return await store.open_session(**kwargs)


async def get_session(sid: str) -> dict | None:
    return await store.get_session(sid)


async def close_session(sid: str, now: int | None = None) -> None:
    await store.close_session(sid, now)


async def ensure_session(context: dict, sid: str) -> bool:
    return await store.ensure_session(context, sid)


async def issue_probe(sid: str, interval_ms: int, *, force: bool = False) -> dict | None:
    return await store.issue_probe(sid, interval_ms, force=force)


async def record_pong(
    sid: str, nonce: str, *, visibility: str, mode: str, cache_ok: bool,
    now: int | None = None,
) -> dict:
    return await store.record_pong(
        sid, nonce, visibility=visibility, mode=mode, cache_ok=cache_ok, now=now,
    )


async def record_cue_ack(
    sid: str, *, received_seq: int, applied_seq: int, stunt_id: int | None,
    applied: bool, mode: str, cache_ok: bool, now: int | None = None,
) -> dict:
    return await store.record_cue_ack(
        sid, received_seq=received_seq, applied_seq=applied_seq, stunt_id=stunt_id,
        applied=applied, mode=mode, cache_ok=cache_ok, now=now,
    )


async def touch_http(event_id: int, identity: str) -> None:
    await store.touch_http(event_id, identity)


async def snapshot(event_id: int, now: int | None = None) -> dict:
    return await store.snapshot(event_id, now)


def verify_session_token(token: str | None, session: dict) -> bool:
    """ตรวจ scoped token ให้ตรงกับ session (sid/event/user/identity)."""
    if not session:
        return False
    return _verify_hmac(
        session.get("sid", ""), int(session.get("event_id", 0)),
        int(session.get("user_id", 0)), session.get("identity", ""), token,
    )


def reset() -> None:
    store._sessions.clear()
    store._identities.clear()
    store._event_sessions.clear()
    store._act.clear()
