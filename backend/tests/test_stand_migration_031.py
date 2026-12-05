"""Seeded PostgreSQL 030 -> 031 upgrade, Expand/Activate rollout & rollback tests (Subphase 1G)."""

from __future__ import annotations

import asyncio
import json
import os
import sys
import uuid
from pathlib import Path
from urllib.parse import urlparse

import asyncpg
import pytest

from core.config import settings
from core import migrations as migrations_mod
from core.init_db import init_db
from core.migrations import _discover_migrations, run_migrations
from core.stand.errors import StandError
from core.stand.rollout import is_valid_uuid4, repair_release_ids, verify_031_activation_ready
from models.stand.rehearsal_schemas import Cue, Equipment, Item, Move, Sheet, SongEdit
from models.stand.timeline_schemas import BaseStateClip, TimelineSourceDoc
from services.stand import rehearsal_service


async def _publish_from_030(backend: Path, database_url: str, actor_id: int, layout: int, song: int):
    process = await asyncio.create_subprocess_exec(
        sys.executable, "-c", """
import asyncio
import json
import sys
import asyncpg
from core.config import settings
from services.stand.rehearsal_service import publish_song

async def main():
    conn = await asyncpg.create_pool(settings.DATABASE_URL, min_size=1, max_size=1)
    try:
        print(json.dumps(await publish_song(conn, *map(int, sys.argv[1:]), 1)))
    finally:
        await conn.close()

asyncio.run(main())
""",
        str(actor_id), str(layout), str(song),
        cwd=backend,
        env={**os.environ, "DATABASE_URL": database_url, "PYTHONPATH": str(backend), "PYTHONDONTWRITEBYTECODE": "1"},
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE,
    )
    try:
        stdout, stderr = await asyncio.wait_for(process.communicate(), timeout=20)
    except TimeoutError:
        process.kill()
        await process.wait()
        raise
    assert process.returncode == 0, stderr.decode()
    assert json.loads(stdout) == {"published": True}


@pytest.mark.asyncio
async def test_seeded_030_to_031_upgrade_expand_repair_activate_and_rollback(
    monkeypatch, test_db_url
):
    """สร้าง PostgreSQL DB จริงเริ่มที่ Migration 030, seed ข้อมูล, expand 031, drain, repair 2 รอบ, activate."""
    parsed = urlparse(test_db_url)
    base = f"{parsed.scheme}://{parsed.username}:{parsed.password}@{parsed.hostname}:{parsed.port}"
    sys_url = f"{base}/postgres"
    mig_db = f"test_mig031_{uuid.uuid4().hex}"
    mig_url = f"{base}/{mig_db}"

    sys_conn = await asyncpg.connect(sys_url)
    try:
        await sys_conn.execute(f'CREATE DATABASE "{mig_db}"')
    finally:
        await sys_conn.close()

    pool = await asyncpg.create_pool(mig_url, min_size=1, max_size=4)
    try:
        # 1. Initialize REAL production schema + migrations 001..030 ONLY (stopping strictly before 031!)
        real_discover = _discover_migrations
        monkeypatch.setattr(
            migrations_mod,
            "_discover_migrations",
            lambda: [m for m in real_discover() if getattr(m, "VERSION", "") != "031_stand_studio_timeline"],
        )
        await init_db(pool)
        monkeypatch.setattr(migrations_mod, "_discover_migrations", real_discover)

        # Verify 031 is NOT yet applied
        async with pool.acquire() as conn:
            applied_before = {r["version"] for r in await conn.fetch("SELECT version FROM schema_migrations")}
            assert "030_stand_rehearsal" in applied_before
            assert "031_stand_studio_timeline" not in applied_before

        async with pool.acquire() as conn, conn.transaction():
            # Seed realistic 030 data: users, project, layout, equipment, roster, assignment, draft + published 030 release (no release_id!)
            head_id = await conn.fetchval(
                "INSERT INTO public.users(username, display_name, role, pirivoice_user_id) VALUES('head030', 'Head', 'designer', 800001) RETURNING id"
            )
            stu_id = await conn.fetchval(
                "INSERT INTO public.users(username, display_name, role, student_code, pirivoice_user_id) VALUES('stu030', 'Stu', 'student', '90001', 800002) RETURNING id"
            )
            pid = await conn.fetchval(
                "INSERT INTO stand.projects(slug, name, lifecycle, created_by) VALUES('mig030', 'Mig030', 'rehearsal', $1) RETURNING id",
                head_id,
            )
            await conn.execute(
                "INSERT INTO stand.members(project_id, user_id, role, assigned_by) VALUES($1, $2, 'head', $2)",
                pid,
                head_id,
            )
            kit_json = json.dumps(
                {
                    "items": {"plate": {"kind": "สองหน้า", "states": {"front": "#00ff00", "back": "#ffffff"}}},
                    "seats": {"0,0": [{"item": "plate", "hand": "ขวา"}]},
                }
            )
            lid = await conn.fetchval(
                """
                INSERT INTO stand.layouts(project_id, name, rows, cols, equipment, equipment_version)
                VALUES($1, 'Main', 1, 2, $2::jsonb, 1) RETURNING id
                """,
                pid,
                kit_json,
            )
            rm_id = await conn.fetchval(
                "INSERT INTO stand.roster_members(project_id, user_id, student_code, fullname, nickname) VALUES($1, $2, '90001', 'Stu 030', 'Stu') RETURNING id",
                pid,
                stu_id,
            )
            await conn.execute(
                "INSERT INTO stand.seat_assignments(layout_id, roster_member_id, row_index, col_index, assigned_by) VALUES($1, $2, 0, 0, $3)",
                lid,
                rm_id,
                head_id,
            )
            release_030 = {
                "published_version": 1,
                "sheet": {
                    "title": "Old 030 Release",
                    "bpm": 120,
                    "meter": "4/4",
                    "lyrics": [],
                    "cues": [
                        {
                            "signal": "s0",
                            "kind": "นับ",
                            "beats": 4,
                            "line": None,
                            "highlight": "",
                            "movement_confirmed": True,
                            "moves": {
                                "0,0": [
                                    {
                                        "action": "flip",
                                        "hand": "ขวา",
                                        "item": "plate",
                                        "state": "front",
                                        "appearance": "",
                                        "visible": True,
                                    }
                                ]
                            },
                            "targets": {"0,0": "#00ff00"},
                        }
                    ],
                },
                "frames": [{"0,0": "#00ff00"}],
                "rows": 1,
                "cols": 2,
                "row_direction": "bottom_to_top",
                "col_direction": "left_to_right",
                "equipment": json.loads(kit_json),
            }
            s_pub = await conn.fetchval(
                """
                INSERT INTO stand.songs(project_id, layout_id, code, title, bpm, release, status, created_by)
                VALUES($1, $2, 'old-pub', 'Old 030 Release', 120, $3::jsonb, 'published', $4) RETURNING id
                """,
                pid,
                lid,
                json.dumps(release_030),
                head_id,
            )
            s_draft = await conn.fetchval(
                """
                INSERT INTO stand.songs(project_id, layout_id, code, title, bpm, status, created_by)
                VALUES($1, $2, 'old-draft', 'Old 030 Draft', 120, 'draft', $3) RETURNING id
                """,
                pid,
                lid,
                head_id,
            )
            await conn.execute(
                """
                INSERT INTO stand.frames(song_id, order_index, cue, signal_type, beats, instructions, targets)
                VALUES($1, 0, 'draft-cue', 'นับ', 4, '{}'::jsonb, '{}'::jsonb)
                """,
                s_draft,
            )

        # 2. Apply 031 migration (additive) & re-run migration runner (idempotent)
        await run_migrations(pool)
        await run_migrations(pool)  # idempotent rerun!

        # 3. Expand phase (STAND_STUDIO_V1_WRITES_ENABLED=False):
        #    - 030 legacy publish still succeeds (without release_id!)
        #    - 031-only NLE write is rejected (503)
        #    - Legacy student review tolerates missing release_id before activation
        monkeypatch.setattr(settings, "STAND_STUDIO_V1_WRITES_ENABLED", False)
        monkeypatch.setattr(settings, "STAND_WRITES_PAUSED", False)

        baseline_path = os.environ.get("STAND_030_BACKEND_DIR")
        if baseline_path:
            await _publish_from_030(Path(baseline_path).resolve(), mig_url, head_id, lid, s_draft)
        else:
            pub_expand = await rehearsal_service.publish_song(pool, head_id, lid, s_draft, 1)
            assert pub_expand["published"] is True and pub_expand["release_id"] is None

        with pytest.raises(StandError) as exc_nle:
            await rehearsal_service.save_song(
                pool,
                head_id,
                lid,
                s_draft,
                SongEdit(
                    version=1,
                    sheet=Sheet(title="Try V1", bpm=120, meter="4/4", cues=[]),
                    timeline=TimelineSourceDoc(
                        main_clips=[BaseStateClip(id="c1", duration_beats=4, signal="s")]
                    ),
                ),
            )
        assert exc_nle.value.status_code == 503

        # Legacy student review reads 030 release cleanly even before ID repair
        rev_pre = await rehearsal_service.get_student_review(pool, stu_id, "mig030", s_pub, False)
        assert rev_pre["title"] == "Old 030 Release" and rev_pre["timing_mode"] == "legacy"

        # 4. Activation gate MUST fail before repair (releases lack IDs) and when active_legacy_writers > 0
        async with pool.acquire() as conn:
            with pytest.raises(StandError):
                await verify_031_activation_ready(conn)

        # 5. Step 2: Pause mutations -> verify reads OK, writes 503 -> run repair TWICE
        monkeypatch.setattr(settings, "STAND_WRITES_PAUSED", True)
        dash_paused = await rehearsal_service.get_dashboard(pool, head_id, lid)
        assert len(dash_paused["songs"]) == 2
        with pytest.raises(StandError) as exc_pause:
            await rehearsal_service.publish_song(pool, head_id, lid, s_draft, 1)
        assert exc_pause.value.status_code == 503

        async with pool.acquire() as conn:
            snapshots_before = await conn.fetch(
                "SELECT id, release FROM stand.songs WHERE release IS NOT NULL ORDER BY id"
            )
            assert len(snapshots_before) == 2
            assert all("release_id" not in json.loads(r["release"]) for r in snapshots_before)
            draft_before = await conn.fetch("SELECT * FROM stand.frames WHERE song_id = $1 ORDER BY id", s_draft)
            seats_before = await conn.fetch("SELECT * FROM stand.seat_assignments WHERE layout_id = $1 ORDER BY id", lid)
            roster_before = await conn.fetch("SELECT * FROM stand.roster_members WHERE project_id = $1 ORDER BY id", pid)
            r1 = await repair_release_ids(conn)
            assert r1["total_releases"] == 2 and r1["repaired"] == 2
            snap_after_r1 = await conn.fetch(
                "SELECT id, release FROM stand.songs WHERE release IS NOT NULL ORDER BY id"
            )
            # Second repair pass must preserve exact IDs and all prior cue/sheet/assignment data
            r2 = await repair_release_ids(conn)
            assert r2["repaired"] == 0 and r2["preserved"] == 2
            snap_after_r2 = await conn.fetch(
                "SELECT id, release FROM stand.songs WHERE release IS NOT NULL ORDER BY id"
            )
            assert [dict(x) for x in snap_after_r1] == [dict(x) for x in snap_after_r2]
            for original, repaired in zip(snapshots_before, snap_after_r2, strict=True):
                changed = json.loads(repaired["release"])
                assert is_valid_uuid4(changed.pop("release_id"))
                assert original["id"] == repaired["id"] and changed == json.loads(original["release"])
            assert await conn.fetch("SELECT * FROM stand.frames WHERE song_id = $1 ORDER BY id", s_draft) == draft_before
            assert await conn.fetch("SELECT * FROM stand.seat_assignments WHERE layout_id = $1 ORDER BY id", lid) == seats_before
            assert await conn.fetch("SELECT * FROM stand.roster_members WHERE project_id = $1 ORDER BY id", pid) == roster_before
            rel_old = json.loads(snap_after_r2[0]["release"])
            assert is_valid_uuid4(rel_old["release_id"])
            assert rel_old["sheet"] == release_030["sheet"]
            assert rel_old["frames"] == release_030["frames"]
            # Repair does NOT backfill missing revisions
            assert "zones_version" not in rel_old

            # Verify gate rejects if legacy writer > 0, passes at 0
            with pytest.raises(StandError):
                await verify_031_activation_ready(conn, active_legacy_writers=1)
            ok = await verify_031_activation_ready(conn, active_legacy_writers=0)
            assert ok["ok"] is True

        # 6. Step 3: Activate while paused, then resume -> EVERY publish (including legacy) gets fresh UUIDv4!
        monkeypatch.setattr(settings, "STAND_STUDIO_V1_WRITES_ENABLED", True)
        monkeypatch.setattr(settings, "STAND_WRITES_PAUSED", False)

        pub_legacy_post = await rehearsal_service.publish_song(pool, head_id, lid, s_draft, 1)
        assert is_valid_uuid4(pub_legacy_post["release_id"])
        pub_legacy_post2 = await rehearsal_service.publish_song(pool, head_id, lid, s_draft, 1)
        assert is_valid_uuid4(pub_legacy_post2["release_id"])
        assert pub_legacy_post2["release_id"] != pub_legacy_post["release_id"]

        # Compatible rollback invariant: persisted v1 song rejects legacy PUT with 409 ERR-STAND-TIMELINE-UPGRADED
        await rehearsal_service.save_song(
            pool,
            head_id,
            lid,
            s_draft,
            SongEdit(
                version=1,
                sheet=Sheet(title="Upgraded", bpm=120, meter="4/4", cues=[]),
                timeline=TimelineSourceDoc(
                    main_clips=[BaseStateClip(id="c1", duration_beats=4, signal="s")]
                ),
            ),
        )
        with pytest.raises(StandError) as exc_rb:
            await rehearsal_service.save_song(
                pool,
                head_id,
                lid,
                s_draft,
                SongEdit(version=2, sheet=Sheet(title="Downgrade", bpm=120, meter="4/4", cues=[])),
            )
        assert exc_rb.value.code == "ERR-STAND-TIMELINE-UPGRADED"
        draft = await rehearsal_service.get_song(pool, head_id, lid, s_draft)
        nle_args = {key: draft[key] for key in ("equipment_version", "zones_version", "layout_updated_at")}
        first = await rehearsal_service.publish_song(pool, head_id, lid, s_draft, draft["version"], **nle_args)
        second = await rehearsal_service.publish_song(pool, head_id, lid, s_draft, draft["version"], **nle_args)
        assert is_valid_uuid4(first["release_id"]) and is_valid_uuid4(second["release_id"])
        assert first["release_id"] != second["release_id"]
        assert (await rehearsal_service.get_published_release(pool, head_id, lid, s_draft))["release_id"] == second["release_id"]
    finally:
        await pool.close()
        sys_conn = await asyncpg.connect(sys_url)
        try:
            await sys_conn.execute(
                f"SELECT pg_terminate_backend(pid) FROM pg_stat_activity"
                f" WHERE datname = '{mig_db}' AND pid <> pg_backend_pid()"
            )
            await sys_conn.execute(f'DROP DATABASE IF EXISTS "{mig_db}"')
        finally:
            await sys_conn.close()
