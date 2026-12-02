import asyncpg

from core import media
from core.cheering import assert_cheering_event
from core.exceptions import ConflictError, NotFoundError, ValidationError
from core.logger import AuditLogger
from core.rbac import require_event_permission

SECTION_COLS = (
    "id, event_id, stand_id, order_index, kind, code, title, status, bpm, default_beats,"
    " time_signature, slot_mode, audio_path, notes, created_at, updated_at"
)


async def _assert_cheering_event(conn: asyncpg.Connection, event_id: int) -> None:
    await assert_cheering_event(conn, event_id)


async def list_sections(pool: asyncpg.Pool, event_id: int) -> list:
    async with pool.acquire() as conn:
        rows = await conn.fetch(
            f"SELECT {SECTION_COLS} FROM sections WHERE event_id = $1 AND deleted_at IS NULL"
            " ORDER BY order_index, id", event_id,
        )
        return [dict(r) for r in rows]


async def get_section(pool: asyncpg.Pool, section_id: int) -> dict:
    async with pool.acquire() as conn:
        row = await conn.fetchrow(
            f"SELECT {SECTION_COLS} FROM sections WHERE id = $1 AND deleted_at IS NULL", section_id,
        )
        if not row:
            raise NotFoundError("ไม่พบ section")
        return dict(row)


async def create_section(pool: asyncpg.Pool, actor_id: int, event_id: int, data: dict) -> dict:
    async with pool.acquire() as conn:
        async with conn.transaction():
            await require_event_permission(conn, actor_id, event_id, "MANAGE_SECTIONS")
            await _assert_cheering_event(conn, event_id)

            stand_id = data.get("stand_id")
            if not stand_id:
                stand_id = await conn.fetchval(
                    "SELECT id FROM stands WHERE event_id = $1 AND deleted_at IS NULL ORDER BY id LIMIT 1",
                    event_id,
                )
                if not stand_id:
                    raise ValidationError("ต้องสร้าง stand ก่อน")
            stand_ok = await conn.fetchval(
                "SELECT 1 FROM stands WHERE id = $1 AND event_id = $2 AND deleted_at IS NULL",
                stand_id, event_id,
            )
            if not stand_ok:
                raise ValidationError("stand ไม่อยู่ใน event นี้")

            try:
                sid = await conn.fetchval(
                    "INSERT INTO sections (event_id, stand_id, order_index, kind, code, title,"
                    " bpm, default_beats, time_signature, slot_mode, notes, created_by, updated_by)"
                    " VALUES ($1,$2,$3,$4,$5,$6,$7,$8,$9,$10,$11,$12,$12) RETURNING id",
                    event_id, stand_id, data.get("order_index", 0), data["kind"], data["code"],
                    data["title"], data["bpm"], data["default_beats"], data["time_signature"],
                    data["slot_mode"], data.get("notes"), actor_id,
                )
            except asyncpg.UniqueViolationError:
                raise ConflictError("code ซ้ำใน event นี้")

            from services.events_service import _bump_version
            await _bump_version(conn, event_id)
            await AuditLogger("sections").log(
                conn, "CREATE_SECTION", str(actor_id), "web",
                user_id=actor_id, entity_type="section", entity_id=str(sid),
                new_values={"event_id": event_id, "code": data["code"]},
            )
            return dict(await conn.fetchrow(f"SELECT {SECTION_COLS} FROM sections WHERE id = $1", sid))


async def update_section(pool: asyncpg.Pool, actor_id: int, section_id: int, data: dict) -> dict:
    async with pool.acquire() as conn:
        async with conn.transaction():
            row = await conn.fetchrow(
                "SELECT id, event_id FROM sections WHERE id = $1 AND deleted_at IS NULL", section_id,
            )
            if not row:
                raise NotFoundError("ไม่พบ section")
            await require_event_permission(conn, actor_id, row["event_id"], "MANAGE_SECTIONS")
            await _assert_cheering_event(conn, row["event_id"])
            sets, params = [], []
            for col in ("code", "title", "kind", "order_index", "status", "bpm", "default_beats",
                        "time_signature", "slot_mode", "audio_path", "notes"):
                if data.get(col) is not None:
                    params.append(data[col])
                    sets.append(f"{col} = ${len(params)}")
            if sets:
                from services.events_service import _bump_version
                await _bump_version(conn, row["event_id"])
                sets.append("updated_by = $" + str(len(params) + 1))
                params.append(actor_id)
                sets.append("updated_at = NOW()")
                params.append(section_id)
                try:
                    await conn.execute(
                        f"UPDATE sections SET {', '.join(sets)} WHERE id = ${len(params)}", *params,
                    )
                except asyncpg.UniqueViolationError:
                    raise ConflictError("code ซ้ำใน event นี้")
            await AuditLogger("sections").log(
                conn, "UPDATE_SECTION", str(actor_id), "web",
                user_id=actor_id, entity_type="section", entity_id=str(section_id),
                old_values={"id": section_id}, new_values=data,
            )
            return dict(await conn.fetchrow(f"SELECT {SECTION_COLS} FROM sections WHERE id = $1", section_id))


async def delete_section(pool: asyncpg.Pool, actor_id: int, section_id: int) -> None:
    async with pool.acquire() as conn:
        async with conn.transaction():
            row = await conn.fetchrow(
                "SELECT id, event_id FROM sections WHERE id = $1 AND deleted_at IS NULL", section_id,
            )
            if not row:
                raise NotFoundError("ไม่พบ section")
            await require_event_permission(conn, actor_id, row["event_id"], "MANAGE_SECTIONS")
            await _assert_cheering_event(conn, row["event_id"])
            from services.events_service import _bump_version
            await _bump_version(conn, row["event_id"])
            await conn.execute("UPDATE sections SET deleted_at = NOW() WHERE id = $1", section_id)
            await AuditLogger("sections").log(
                conn, "DELETE_SECTION", str(actor_id), "web",
                user_id=actor_id, entity_type="section", entity_id=str(section_id),
            )


async def upload_audio(pool: asyncpg.Pool, actor_id: int, section_id: int, content: bytes, filename: str) -> dict:
    """อัปโหลดไฟล์เสียงเข้า section (แทนที่ของเดิม) — คืน SectionOut."""
    async with pool.acquire() as conn:
        async with conn.transaction():
            row = await conn.fetchrow(
                "SELECT id, event_id FROM sections WHERE id = $1 AND deleted_at IS NULL", section_id,
            )
            if not row:
                raise NotFoundError("ไม่พบ section")
            await require_event_permission(conn, actor_id, row["event_id"], "MANAGE_SECTIONS")
            await _assert_cheering_event(conn, row["event_id"])
            rel = media.save_section_audio(section_id, content, filename)
            await conn.execute(
                "UPDATE sections SET audio_path = $1, updated_by = $2, updated_at = NOW() WHERE id = $3",
                rel, actor_id, section_id,
            )
            from services.events_service import _bump_version
            await _bump_version(conn, row["event_id"])
            await AuditLogger("sections").log(
                conn, "UPLOAD_AUDIO", str(actor_id), "web",
                user_id=actor_id, entity_type="section", entity_id=str(section_id),
                new_values={"audio_path": rel},
            )
            return dict(await conn.fetchrow(f"SELECT {SECTION_COLS} FROM sections WHERE id = $1", section_id))


async def audio_url(pool: asyncpg.Pool, section_id: int) -> dict:
    async with pool.acquire() as conn:
        rel = await conn.fetchval(
            "SELECT audio_path FROM sections WHERE id = $1 AND deleted_at IS NULL", section_id,
        )
        if rel is None:
            raise NotFoundError("ไม่พบ section")
    return {"audio_url": media.signed_url(rel)}


async def reorder_sections(pool: asyncpg.Pool, actor_id: int, event_id: int, order: list) -> None:
    async with pool.acquire() as conn:
        async with conn.transaction():
            await require_event_permission(conn, actor_id, event_id, "MANAGE_SECTIONS")
            await _assert_cheering_event(conn, event_id)
            existing = {
                r["id"] for r in await conn.fetch(
                    "SELECT id FROM sections WHERE event_id = $1 AND deleted_at IS NULL", event_id,
                )
            }
            if set(order) != existing:
                raise ValidationError("order ต้องครอบคลุมทุก section ใน event นี้แบบไม่ซ้ำ")
            for i, sid in enumerate(order):
                await conn.execute(
                    "UPDATE sections SET order_index = $1, updated_at = NOW() WHERE id = $2", i, sid,
                )
            await AuditLogger("sections").log(
                conn, "REORDER_SECTIONS", str(actor_id), "web",
                user_id=actor_id, entity_type="event", entity_id=str(event_id),
                new_values={"order": order},
            )
            from services.events_service import _bump_version
            await _bump_version(conn, event_id)
