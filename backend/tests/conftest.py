"""
Fixtures สำหรับ pytest integration tests ของ Pixel Stand.

Pattern ตาม prsc_portal:
- test_db_url: สร้าง DB ใหม่แบบสุ่มชื่อทุก session → init_db → drop ตอนจบ
- client: เปลี่ยน settings.DATABASE_URL ไปยัง test DB
- clean_database: TRUNCATE ทุกตารางก่อนทุก test
"""
import os
import tempfile
import uuid
from urllib.parse import urlparse

import asyncpg
import pytest
import pytest_asyncio
from fastapi.testclient import TestClient

from core.config import settings

# ⚠️ ต้อง set ENV=test ก่อน import main (auth_router guard `test-session` + hub in-memory fallback)
settings.ENV = "test"

from core.init_db import init_db
from main import app

# media ลง temp dir — กันเขียนลง /data/media ของ container
settings.MEDIA_STORAGE_DIR = tempfile.mkdtemp(prefix="pixel_media_test_")
# export ลง temp dir — กันเขียนลง /data/exports ของ container
settings.EXPORT_STORAGE_DIR = tempfile.mkdtemp(prefix="pixel_export_test_")

_PUBLIC_TABLES = (
    "ops_activity_events",
    "ops_viewer_samples",
    "users", "events", "stands", "palettes", "palette_colors", "stunts",
    "stunt_revisions", "seat_rosters", "export_jobs", "audit_logs", "live_queue",
    "event_members", "sections", "props", "actions",
    "frames", "action_tracks", "action_clips", "lyric_clips", "cheering_live",
    "positions", "position_assignments",
    "field_grants", "field_runs", "release_manifests",
    "assignments", "dispatches", "dispatch_members", "field_requests", "field_changes",
    "help_cases",
    "checkin_events", "seat_coverages", "checkin_seat_results", "checkin_room_results",
    "checkin_scopes", "checkin_people", "checkin_seats", "checkin_rounds",
    "attendance_rounds", "attendance_members", "attendance_network_samples",
    "shirt_size_sets", "shirt_sizes", "event_shirt_settings", "student_shirt_sizes",
)

# 🎭 stand tables อยู่ใน schema แยก (สร้างโดย migrations 023–026)
_STAND_TABLES = (
    "projects", "members", "layouts", "zones",
    "props", "actions", "songs", "patterns", "frames",
    "action_tracks", "action_clips", "lyric_lines", "lyric_clips",
    "import_batches", "import_rows", "export_jobs",
    "roster_members", "swap_batches", "seat_assignments", "live_state",
)


@pytest_asyncio.fixture(scope="session", loop_scope="session")
async def test_db_url():
    db_name = f"test_db_{uuid.uuid4().hex}"
    parsed = urlparse(settings.DATABASE_URL)
    base = f"{parsed.scheme}://{parsed.username}:{parsed.password}@{parsed.hostname}:{parsed.port}"
    sys_url = f"{base}/postgres"

    sys_conn = await asyncpg.connect(sys_url)
    try:
        await sys_conn.execute(f'CREATE DATABASE "{db_name}"')
    finally:
        await sys_conn.close()

    new_db_url = f"{base}/{db_name}"
    original = settings.DATABASE_URL
    settings.DATABASE_URL = new_db_url
    try:
        temp_pool = await asyncpg.create_pool(new_db_url)
        try:
            await init_db(temp_pool)
            existing = {
                r["tablename"]
                for r in await temp_pool.fetch("SELECT tablename FROM pg_tables WHERE schemaname = 'public'")
            }
            missing = [t for t in _PUBLIC_TABLES if t not in existing]
            assert not missing, f"init_db สร้าง schema ไม่ครบ — ขาดตาราง: {', '.join(missing)}"

            stand_existing = {
                r["tablename"]
                for r in await temp_pool.fetch("SELECT tablename FROM pg_tables WHERE schemaname = 'stand'")
            }
            stand_missing = [t for t in _STAND_TABLES if t not in stand_existing]
            assert not stand_missing, (
                f"init_db สร้าง schema stand ไม่ครบ — ขาดตาราง: {', '.join(stand_missing)}"
            )
        finally:
            await temp_pool.close()
    finally:
        settings.DATABASE_URL = original

    yield new_db_url

    sys_conn = await asyncpg.connect(sys_url)
    try:
        await sys_conn.execute(
            f"SELECT pg_terminate_backend(pg_stat_activity.pid) FROM pg_stat_activity"
            f" WHERE pg_stat_activity.datname = '{db_name}' AND pid <> pg_backend_pid()"
        )
        await sys_conn.execute(f'DROP DATABASE "{db_name}"')
    finally:
        await sys_conn.close()


@pytest_asyncio.fixture(scope="function")
async def db_pool(test_db_url):
    pool = await asyncpg.create_pool(test_db_url)
    yield pool
    await pool.close()


@pytest_asyncio.fixture(scope="function", autouse=True)
async def clean_database(db_pool):
    async with db_pool.acquire() as conn:
        truncate = list(_PUBLIC_TABLES) + [f"stand.{t}" for t in _STAND_TABLES]
        await conn.execute(f"TRUNCATE TABLE {', '.join(truncate)} RESTART IDENTITY CASCADE")
        # 🌟 TRUNCATE ลบ seed positions (ขึ้นนั่ง/สำรอง) — ปลูกกลับทุกเทสต์
        from core.seed_positions import ensure_system_positions
        await ensure_system_positions(conn)
    try:
        from core import cache
        await cache.flush_test_db()
    except Exception:
        pass
    try:
        from core import ratelimit
        ratelimit.reset()
    except Exception:
        pass
    try:
        from core.live_state_cache import live_state_cache
        live_state_cache.reset()
    except Exception:
        pass
    try:
        from core import presence
        presence.reset()
    except Exception:
        pass
    yield


@pytest.fixture(scope="function")
def client(test_db_url):
    original = settings.DATABASE_URL
    settings.DATABASE_URL = test_db_url
    with TestClient(app) as c:
        yield c
    settings.DATABASE_URL = original


# ── factories / helpers ────────────────────────────────────────────

_PVID = [10_000_000]


def _next_pvid() -> int:
    _PVID[0] += 1
    return _PVID[0]


async def _create_user(pool, username, role="admin", display_name="T", student_code=None, pirivoice_user_id=None):
    async with pool.acquire() as conn:
        return await conn.fetchval(
            "INSERT INTO users (username, display_name, role, pirivoice_user_id, student_code)"
            " VALUES ($1,$2,$3,$4,$5) RETURNING id",
            username, display_name, role, pirivoice_user_id or _next_pvid(), student_code,
        )


def _auth(token):
    return {"Authorization": f"Bearer {token}"}


async def _login(client, user_id):
    """mint token ผ่าน /auth/test-session (ENV=test เท่านั้น)."""
    res = client.post("/api/v1/auth/test-session", json={"user_id": user_id})
    assert res.status_code == 200, res.text
    return res.json()["access_token"]


@pytest_asyncio.fixture
async def admin(db_pool, client):
    uid = await _create_user(db_pool, "admin", "admin", "Admin")
    token = await _login(client, uid)
    return {"id": uid, "username": "admin", "token": token}


@pytest_asyncio.fixture
async def designer(db_pool, client):
    uid = await _create_user(db_pool, "designer", "designer", "Designer")
    token = await _login(client, uid)
    return {"id": uid, "username": "designer", "token": token}


@pytest_asyncio.fixture
async def staff(db_pool, client):
    uid = await _create_user(db_pool, "staff", "staff", "Staff")
    token = await _login(client, uid)
    return {"id": uid, "username": "staff", "token": token}


@pytest_asyncio.fixture
async def student(db_pool, client):
    uid = await _create_user(db_pool, "student", "student", "Student", student_code="10001")
    token = await _login(client, uid)
    return {"id": uid, "username": "student", "token": token, "student_code": "10001"}


@pytest_asyncio.fixture
async def event_row(admin, client):
    res = client.post("/api/v1/events", json={"name": "กีฬาสี 69", "slug": "sport69"},
                      headers=_auth(admin["token"]))
    assert res.status_code == 200, res.text
    return res.json()


@pytest_asyncio.fixture
async def stand_row(admin, client, event_row):
    res = client.post(f"/api/v1/events/{event_row['id']}/stands",
                      json={"name": "โซนกลาง", "rows": 9, "cols": 33},
                      headers=_auth(admin["token"]))
    assert res.status_code == 200, res.text
    return res.json()


@pytest_asyncio.fixture
async def palette_row(admin, client, event_row):
    res = client.post(f"/api/v1/events/{event_row['id']}/palettes",
                      json={"name": "ชุดสี 1", "colors": [
                          {"code": "01", "name_th": "แดงสด", "hex": "#B91C1C"},
                          {"code": "02", "name_th": "เขียว", "hex": "#15803D"},
                      ]},
                      headers=_auth(admin["token"]))
    assert res.status_code == 200, res.text
    return res.json()


@pytest_asyncio.fixture
async def event_with_palettes(admin, client, event_row, palette_row):
    """event ที่ตั้ง palette A/B ระดับงานแล้ว — จำเป็นก่อน save grid (validation อ่านจาก event)."""
    res = client.patch(
        f"/api/v1/events/{event_row['id']}",
        json={"palette_a_id": palette_row["id"], "palette_b_id": palette_row["id"]},
        headers=_auth(admin["token"]),
    )
    assert res.status_code == 200, res.text
    return event_row
