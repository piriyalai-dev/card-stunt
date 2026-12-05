"""Rollout reconciliation และ activation fence สำหรับ Migration 031 (ADR-019, ARCHITECTURE §10)."""

from __future__ import annotations

import json
from uuid import UUID, uuid4

import asyncpg

from core.stand.errors import StandError

MIGRATION_031_VERSION = "031_stand_studio_timeline"
_REPAIR_LOCK_KEY = "stand_rollout_031_repair"


def is_valid_uuid4(value: object) -> bool:
    """ตรวจว่าเป็นสตริง UUIDv4 รูปแบบมาตรฐาน (canonical lowercase/valid version 4)."""
    if not isinstance(value, str) or not value:
        return False
    try:
        parsed = UUID(value)
    except ValueError:
        return False
    return parsed.version == 4 and str(parsed) == value.lower()


def _parse_release(raw) -> dict:
    if isinstance(raw, str):
        return json.loads(raw)
    if isinstance(raw, dict):
        return raw
    return {}


async def check_no_inflight_stand_writes(conn: asyncpg.Connection) -> list[dict]:
    """ตรวจว่าไม่มี transaction อื่นที่กำลังถือ lock บนตาราง stand.* (ใช้ในขั้น post-drain)."""
    rows = await conn.fetch(
        """
        SELECT a.pid, a.state, a.query_start, left(a.query, 160) AS query_snippet
        FROM pg_stat_activity a
        JOIN pg_locks l ON l.pid = a.pid
        JOIN pg_class c ON c.oid = l.relation
        JOIN pg_namespace n ON n.oid = c.relnamespace
        WHERE n.nspname = 'stand'
          AND a.pid <> pg_backend_pid()
          AND l.mode IN (
              'RowExclusiveLock',
              'ShareUpdateExclusiveLock',
              'ShareRowExclusiveLock',
              'ExclusiveLock',
              'AccessExclusiveLock'
          )
        ORDER BY a.pid
        """
    )
    return [dict(r) for r in rows]


async def repair_release_ids(conn: asyncpg.Connection) -> dict:
    """เติม/ซ่อม release_id (UUIDv4 ไม่ซ้ำ) บน stand.songs.release ที่ไม่เป็น NULL แบบ idempotent.

    - คง valid unique UUIDv4 เดิมไว้ 100%
    - คงเนื้อหา snapshot เดิมทั้งหมด (sheet, frames, equipment, geometry, revisions) ไม่เติม revisions ย้อนหลัง
    - ใช้ได้ทั้งใน transaction ที่ caller เปิดอยู่แล้ว หรือเปิด transaction ใหม่เอง
    """
    async def _run() -> dict:
        await conn.execute("SELECT pg_advisory_xact_lock(hashtext($1))", _REPAIR_LOCK_KEY)
        await conn.execute("LOCK TABLE stand.songs IN SHARE ROW EXCLUSIVE MODE")
        rows = await conn.fetch(
            """
            SELECT id, release
            FROM stand.songs
            WHERE release IS NOT NULL
            ORDER BY id
            """
        )
        seen: set[str] = set()
        repaired_ids: list[int] = []
        preserved = 0
        for row in rows:
            rel = _parse_release(row["release"])
            rid = rel.get("release_id")
            if is_valid_uuid4(rid) and rid.lower() not in seen:
                seen.add(rid.lower())
                preserved += 1
                continue
            new_id = str(uuid4())
            while new_id in seen:
                new_id = str(uuid4())
            seen.add(new_id)
            await conn.execute(
                """
                UPDATE stand.songs
                SET release = jsonb_set(release, '{release_id}', to_jsonb($2::text), true)
                WHERE id = $1
                """,
                row["id"],
                new_id,
            )
            repaired_ids.append(int(row["id"]))
        return {
            "total_releases": len(rows),
            "preserved": preserved,
            "repaired": len(repaired_ids),
            "repaired_song_ids": repaired_ids,
        }

    if conn.is_in_transaction():
        return await _run()
    async with conn.transaction():
        return await _run()


async def verify_release_ids(conn: asyncpg.Connection) -> dict:
    """ตรวจความพร้อมของฐานข้อมูลสำหรับเปิดใช้งาน 031 write contract."""
    mig_applied = bool(
        await conn.fetchval(
            "SELECT 1 FROM schema_migrations WHERE version = $1",
            MIGRATION_031_VERSION,
        )
    )
    rows = await conn.fetch(
        """
        SELECT id, release->>'release_id' AS release_id
        FROM stand.songs
        WHERE release IS NOT NULL
        ORDER BY id
        """
    )
    missing_or_invalid: list[int] = []
    duplicate_song_ids: list[int] = []
    seen: dict[str, int] = {}
    for row in rows:
        rid = row["release_id"]
        if not is_valid_uuid4(rid):
            missing_or_invalid.append(int(row["id"]))
            continue
        key = rid.lower()
        if key in seen:
            duplicate_song_ids.append(int(row["id"]))
        else:
            seen[key] = int(row["id"])

    invalid_live_rows = await conn.fetch(
        """
        SELECT ls.project_id, ls.layout_id, ls.song_id, ls.release_id,
               s.release->>'release_id' AS song_release_id
        FROM stand.live_state ls
        LEFT JOIN stand.songs s ON s.id = ls.song_id AND s.deleted_at IS NULL
        WHERE ls.is_active = TRUE
          AND (
              s.id IS NULL
              OR s.release IS NULL
              OR s.release->>'release_id' IS NULL
              OR ls.release_id IS DISTINCT FROM (s.release->>'release_id')
          )
        """
    )

    ok = (
        mig_applied
        and not missing_or_invalid
        and not duplicate_song_ids
        and not invalid_live_rows
    )
    return {
        "ok": ok,
        "migration_031_applied": mig_applied,
        "total_releases": len(rows),
        "missing_or_invalid_song_ids": missing_or_invalid,
        "duplicate_release_song_ids": duplicate_song_ids,
        "invalid_active_live_count": len(invalid_live_rows),
    }


async def verify_031_activation_ready(
    conn: asyncpg.Connection,
    *,
    active_legacy_writers: int = 0,
) -> dict:
    """Activation fence: ปฏิเสธหากยังมี 030 writer หรือ release_id ไม่ครบ/ซ้ำ/ผิดรูป."""
    if active_legacy_writers > 0:
        raise StandError(
            "ERR-STAND-ACTIVATION-BLOCKED",
            f"ยังพบ 030 writer ทำงานอยู่ {active_legacy_writers} replica — ต้อง drain ก่อนเปิด 031",
            503,
        )
    report = await verify_release_ids(conn)
    if not report["ok"]:
        raise StandError(
            "ERR-STAND-ACTIVATION-BLOCKED",
            "ฐานข้อมูลยังไม่ผ่านเงื่อนไขเปิดใช้งาน 031 (กรุณารัน scripts/stand_rollout_031.py repair && verify)",
            503,
        )
    return report
