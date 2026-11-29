"""
🔗 PIRIvoice internal API client — shared httpx.AsyncClient (สร้างใน lifespan ครั้งเดียว)

ลอก contract ของ prsc_portal/backend/routers/sso_router.py 100%:
- POST {BASE}/api/internal/sso/exchange      → SsoIdentity (แลก ticket แบบ single-use)
- GET  {BASE}/api/internal/sso/users/search   → {"items": [InternalUserSearchItem]}
- GET  {BASE}/api/internal/sso/users/{id}     → SsoIdentity

auth = header `X-Internal-Service-Key: <SSO_INTERNAL_SECRET>` (shared secret, hmac.compare_digest ฝั่ง IdP)

⚠️ SSO_INTERNAL_SECRET / base ว่าง = ปิด SSO (ทุก method คืน None / [] โดยไม่ยิง network)
"""
from __future__ import annotations

import httpx

from core.config import settings


class PirivoiceClient:
    """httpx.AsyncClient ตัวเดียว reuse TCP/TLS connection pool ตลอดอายุโปรเซส."""

    def __init__(self) -> None:
        self._timeout = httpx.Timeout(connect=3.0, read=5.0, write=5.0, pool=5.0)
        self._client: httpx.AsyncClient | None = None

    # ── base URL / enable ──────────────────────────────────────────
    @property
    def base_url(self) -> str:
        if settings.PIRIVOICE_INTERNAL_BASE_URL:
            return settings.PIRIVOICE_INTERNAL_BASE_URL.rstrip("/")
        if settings.PIRIVOICE_SSO_EXCHANGE_URL:
            # derive base จาก exchange URL (…/api/internal/sso/exchange → …)
            idx = settings.PIRIVOICE_SSO_EXCHANGE_URL.find("/api/internal/sso/")
            if idx != -1:
                return settings.PIRIVOICE_SSO_EXCHANGE_URL[:idx].rstrip("/")
        return ""

    @property
    def enabled(self) -> bool:
        return bool(self.base_url and settings.SSO_INTERNAL_SECRET)

    def _headers(self) -> dict[str, str]:
        return {"X-Internal-Service-Key": settings.SSO_INTERNAL_SECRET}

    def _get_client(self) -> httpx.AsyncClient:
        if self._client is None or self._client.is_closed:
            self._client = httpx.AsyncClient(timeout=self._timeout)
        return self._client

    async def open(self) -> None:
        self._get_client()

    async def close(self) -> None:
        if self._client is not None and not self._client.is_closed:
            await self._client.aclose()
        self._client = None

    # ── endpoints ──────────────────────────────────────────────────
    async def exchange_ticket(self, ticket: str) -> dict | None:
        """แลก ticket → identity · None = ใช้แล้ว/หมดอายุ/ปิด SSO/network error."""
        if not self.enabled:
            return None
        try:
            resp = await self._get_client().post(
                f"{self.base_url}/api/internal/sso/exchange",
                json={"ticket": ticket},
                headers=self._headers(),
            )
        except httpx.HTTPError:
            return None
        if resp.status_code != 200:
            return None
        try:
            return resp.json()
        except ValueError:
            return None

    async def search_users(self, q: str, scope: str = "students", limit: int = 15) -> list[dict]:
        """ค้นผู้ใช้ PIRIvoice · คืน list ของ item · [] เมื่อ error/ว่าง/ปิด SSO."""
        if not self.enabled:
            return []
        try:
            resp = await self._get_client().get(
                f"{self.base_url}/api/internal/sso/users/search",
                params={"q": q, "scope": scope, "limit": limit},
                headers=self._headers(),
            )
        except httpx.HTTPError:
            return []
        if resp.status_code != 200:
            return []
        try:
            data = resp.json()
        except ValueError:
            return []
        return data.get("items", []) if isinstance(data, dict) else []

    async def get_user(self, pirivoice_user_id: int) -> dict | None:
        """ดึง identity ของผู้ใช้คนเดียว · None = ไม่พบ/ปิด SSO/network error."""
        if not self.enabled:
            return None
        try:
            resp = await self._get_client().get(
                f"{self.base_url}/api/internal/sso/users/{int(pirivoice_user_id)}",
                headers=self._headers(),
            )
        except httpx.HTTPError:
            return None
        if resp.status_code != 200:
            return None
        try:
            return resp.json()
        except ValueError:
            return None


# singleton ระดับโมดูล — main.py open()/close() (เทสต์ monkeypatch ได้)
client = PirivoiceClient()
