"""init_db ต้อง idempotent บน DB ที่มีตารางอยู่แล้ว (ไม่ใช่แค่ DB ใหม่)

แก้บั๊กที่ deploy staging ล้ม: `dispatches.fk_dispatch_stunt` อ้าง `stunts(id,event_id)`
ซึ่ง `uq_stunts_id_event` ถูกเพิ่มใน migration 043 (รันหลัง schema creation) ⇒ บน DB ที่มี
`stunts` อยู่แล้วโดยไม่มี constraint นั้น `init_db` จะพังก่อนถึง migration. ต้องมี
`ALTER TABLE stunts ADD CONSTRAINT uq_stunts_id_event` แบบ idempotent ก่อนสร้าง `dispatches`.
"""
import uuid
from urllib.parse import urlparse

import asyncpg
import pytest
import pytest_asyncio

from core.config import settings
from core.init_db import init_db

pytestmark = pytest.mark.asyncio


@pytest_asyncio.fixture
async def existing_db():
    """DB ใหม่ → init_db → จำลองตารางเก่า (drop constraint + drop dispatches) → คืน pool."""
    parsed = urlparse(settings.DATABASE_URL)
    base = f"{parsed.scheme}://{parsed.username}:{parsed.password}@{parsed.hostname}:{parsed.port}"
    db_name = f"test_existing_{uuid.uuid4().hex[:12]}"
    sys_conn = await asyncpg.connect(f"{base}/postgres")
    try:
        await sys_conn.execute(f'CREATE DATABASE "{db_name}"')
    finally:
        await sys_conn.close()

    pool = await asyncpg.create_pool(f"{base}/{db_name}")
    try:
        await init_db(pool)
        async with pool.acquire() as conn:
            # จำลองตาราง stunts เก่า (ไม่มี uq_stunts_id_event) + dispatches ยังไม่ถูกสร้าง
            await conn.execute("DROP TABLE IF EXISTS dispatch_members CASCADE")
            await conn.execute("DROP TABLE IF EXISTS field_changes CASCADE")
            await conn.execute("DROP TABLE IF EXISTS field_requests CASCADE")
            await conn.execute("DROP TABLE IF EXISTS dispatches CASCADE")
            await conn.execute("ALTER TABLE stunts DROP CONSTRAINT IF EXISTS uq_stunts_id_event")
        yield pool
    finally:
        await pool.close()
        sys_conn = await asyncpg.connect(f"{base}/postgres")
        try:
            await sys_conn.execute(f'DROP DATABASE "{db_name}"')
        finally:
            await sys_conn.close()


async def test_init_db_readds_stunts_unique_on_existing_db(existing_db):
    """init_db ซ้ำบน DB เดิมต้องเพิ่ม uq_stunts_id_event และสร้าง dispatches ได้."""
    await init_db(existing_db)
    async with existing_db.acquire() as conn:
        has_constraint = await conn.fetchval(
            "SELECT 1 FROM pg_constraint WHERE conname = 'uq_stunts_id_event'",
        )
        has_dispatches = await conn.fetchval("SELECT to_regclass('dispatches')")
    assert has_constraint == 1
    assert has_dispatches == "dispatches"
