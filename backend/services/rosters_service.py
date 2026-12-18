import csv
import io
import json

import asyncpg

from core.config import settings
from core.exceptions import ConflictError, NotFoundError, PayloadTooLargeError, ValidationError, SeatConflictError, SeatStateConflictError
from core.grid import StandGeometry, is_blocked, seat_labels, normalize_blocked
from core.logger import AuditLogger
from core.ratelimit import check_rate_limit
from core.rbac import require_event_permission, require_pilot_grant
from services import field_assignments_service, pirivoice_client, sso_service
from services.events_service import _bump_version

ROSTER_COLS = "id, event_id, stand_id, row_index, col_index, row_label, seat_label, student_code, student_name, pirivoice_user_id, classroom, note, created_at, updated_at"
# readiness ต้องใช้ pirivoice_user_id เพื่อจับคู่ presence identity
ROSTER_IDENTITY_COLS = (
    "id, stand_id, row_index, col_index, row_label, seat_label,"
    " student_code, student_name, pirivoice_user_id"
)


async def list_roster_identities(pool: asyncpg.Pool, event_id: int) -> list:
    """แถว roster ที่มีข้อมูล identity สำหรับ map presence (ไม่เปลี่ยนสัญญา RosterOut)."""
    async with pool.acquire() as conn:
        rows = await conn.fetch(
            f"SELECT {ROSTER_IDENTITY_COLS} FROM seat_rosters"
            " WHERE event_id = $1 AND deleted_at IS NULL"
            " ORDER BY stand_id, row_index, col_index, id",
            event_id,
        )
    return [dict(r) for r in rows]


async def get_roster(pool: asyncpg.Pool, roster_id: int, *, actor_id: int | None = None) -> dict:
    async with pool.acquire() as conn, conn.transaction(isolation="repeatable_read", readonly=True):
        row = await conn.fetchrow(
            f"SELECT {ROSTER_COLS} FROM seat_rosters WHERE id = $1 AND deleted_at IS NULL", roster_id,
        )
        if not row:
            raise NotFoundError("ไม่พบ roster")
        if actor_id is not None:
            await require_event_permission(conn, actor_id, row["event_id"], "VIEW_ROSTERS")
            await require_pilot_grant(
                conn, actor_id, row["event_id"], "roster.read",
                seat=(row["stand_id"], row["row_index"], row["col_index"]),
            )
        return dict(row)


async def list_rosters(
    pool: asyncpg.Pool, event_id: int, stand_id=None, *, actor_id: int | None = None,
) -> list:
    async with pool.acquire() as conn, conn.transaction(isolation="repeatable_read", readonly=True):
        if actor_id is not None:
            await require_event_permission(conn, actor_id, event_id, "VIEW_ROSTERS")
            await require_pilot_grant(conn, actor_id, event_id, "roster.read")
        if stand_id:
            rows = await conn.fetch(
                f"SELECT {ROSTER_COLS} FROM seat_rosters WHERE event_id = $1 AND stand_id = $2 AND deleted_at IS NULL"
                " ORDER BY row_index, col_index", event_id, stand_id,
            )
        else:
            rows = await conn.fetch(
                f"SELECT {ROSTER_COLS} FROM seat_rosters WHERE event_id = $1 AND deleted_at IS NULL"
                " ORDER BY stand_id, row_index, col_index", event_id,
            )
    return [dict(r) for r in rows]


async def create_roster(pool: asyncpg.Pool, actor_id: int, event_id: int, data: dict) -> dict:
    effects = None
    async with pool.acquire() as conn:
        async with conn.transaction():
            await require_event_permission(conn, actor_id, event_id, "MANAGE_ROSTERS")
            await _lock_event_seat_state(conn, event_id)
            await require_pilot_grant(conn, actor_id, event_id, "roster.manage", lock=True)
            row = await _validate_seat(conn, event_id, data["stand_id"], data["row_index"], data["col_index"])
            g = _geom(row)
            rl, sl = seat_labels(data["row_index"], data["col_index"], g,
                                 row["row_label_style"], row["col_label_style"],
                                 row["row_label_prefix"], row["col_label_prefix"])
            try:
                rid = await conn.fetchval(
                    "INSERT INTO seat_rosters (event_id, stand_id, row_index, col_index, row_label, seat_label,"
                    " student_code, student_name, note) VALUES ($1,$2,$3,$4,$5,$6,$7,$8,$9) RETURNING id",
                    event_id, data["stand_id"], data["row_index"], data["col_index"], rl, sl,
                    data.get("student_code"), data["student_name"], data.get("note"),
                )
            except asyncpg.UniqueViolationError:
                raise ConflictError("ที่นั่งนี้มีนักเรียนอยู่แล้ว (หรือ student_code ซ้ำ)")
            await _bump_version(conn, event_id)
            await AuditLogger("rosters").log(
                conn, "CREATE_ROSTER", str(actor_id), "web",
                user_id=actor_id, entity_type="roster", entity_id=str(rid),
                new_values={"stand_id": data["stand_id"], "row": data["row_index"], "col": data["col_index"]},
            )
            effects = await field_assignments_service.reconcile_assignments(
                conn, event_id, actor_id, reason="roster_create",
            )
            out = await conn.fetchrow(f"SELECT {ROSTER_COLS} FROM seat_rosters WHERE id = $1", rid)
    await field_assignments_service.publish_effects(event_id, effects)
    return dict(out)


async def update_roster(pool: asyncpg.Pool, actor_id: int, roster_id: int, data: dict) -> dict:
    effects = None
    async with pool.acquire() as conn:
        async with conn.transaction():
            row = await conn.fetchrow(
                f"SELECT {ROSTER_COLS} FROM seat_rosters WHERE id = $1 AND deleted_at IS NULL", roster_id,
            )
            if not row:
                raise NotFoundError("ไม่พบ roster")
            await require_event_permission(conn, actor_id, row["event_id"], "MANAGE_ROSTERS")
            await _lock_event_seat_state(conn, row["event_id"])
            await require_pilot_grant(conn, actor_id, row["event_id"], "roster.manage", lock=True)
            if not await conn.fetchval(
                "SELECT id FROM seat_rosters WHERE id=$1 AND deleted_at IS NULL FOR UPDATE", roster_id,
            ):
                raise NotFoundError("ไม่พบ roster")
            sets, params = [], []
            for col in ("student_code", "student_name", "note"):
                if data.get(col) is not None:
                    params.append(data[col])
                    sets.append(f"{col} = ${len(params)}")
            if sets:
                sets.append("updated_at = NOW()")
                params.append(roster_id)
                try:
                    await conn.execute(f"UPDATE seat_rosters SET {', '.join(sets)} WHERE id = ${len(params)}", *params)
                except asyncpg.UniqueViolationError:
                    raise ConflictError("student_code ซ้ำใน event นี้")
                await _bump_version(conn, row["event_id"])
            await AuditLogger("rosters").log(
                conn, "UPDATE_ROSTER", str(actor_id), "web",
                user_id=actor_id, entity_type="roster", entity_id=str(roster_id), new_values=data,
            )
            effects = await field_assignments_service.reconcile_assignments(
                conn, row["event_id"], actor_id, reason="roster_update",
            )
            out = await conn.fetchrow(f"SELECT {ROSTER_COLS} FROM seat_rosters WHERE id = $1", roster_id)
    await field_assignments_service.publish_effects(row["event_id"], effects)
    return dict(out)


async def delete_roster(
    pool: asyncpg.Pool, actor_id: int, roster_id: int, *, expected_version: int | None = None,
) -> None:
    effects = None
    async with pool.acquire() as conn:
        async with conn.transaction():
            row = await conn.fetchrow(
                "SELECT id, event_id FROM seat_rosters WHERE id = $1 AND deleted_at IS NULL", roster_id,
            )
            if not row:
                raise NotFoundError("ไม่พบ roster")
            await require_event_permission(conn, actor_id, row["event_id"], "MANAGE_ROSTERS")
            version = await _lock_event_seat_state(conn, row["event_id"])
            await require_pilot_grant(conn, actor_id, row["event_id"], "roster.manage", lock=True)
            current = await conn.fetchrow(
                "SELECT pirivoice_user_id FROM seat_rosters WHERE id=$1 AND deleted_at IS NULL FOR UPDATE", roster_id,
            )
            if not current:
                raise NotFoundError("ไม่พบ roster")
            # A reserve can replace a linked occupant in place, retaining the roster id.
            # Legacy manual CSV rows have no linked account.
            if (current["pirivoice_user_id"] is not None or expected_version is not None) and expected_version != version:
                raise ConflictError("ข้อมูลที่นั่งเปลี่ยนไปแล้ว กรุณาตรวจชื่อใหม่ก่อนนำออก")
            await conn.execute("UPDATE seat_rosters SET deleted_at = NOW() WHERE id = $1", roster_id)
            await _bump_version(conn, row["event_id"])
            await AuditLogger("rosters").log(
                conn, "DELETE_ROSTER", str(actor_id), "web",
                user_id=actor_id, entity_type="roster", entity_id=str(roster_id),
            )
            effects = await field_assignments_service.reconcile_assignments(
                conn, row["event_id"], actor_id, reason="roster_delete",
            )
    await field_assignments_service.publish_effects(row["event_id"], effects)


async def import_roster(pool: asyncpg.Pool, actor_id: int, event_id: int, stand_id: int, content: bytes, filename: str) -> dict:
    """import CSV/XLSX — คอลัมน์ row/col (0-based หรือ 1-based ตาม label), student_code, student_name, note."""
    await check_rate_limit(
        [f"pixelstand:ratelimit:import:user:{actor_id}"],
        settings.BULK_OP_RATE_LIMIT_MAX, settings.BULK_OP_RATE_LIMIT_WINDOW_SECONDS,
    )
    if len(content) > settings.ROSTER_FILE_SIZE_LIMIT_MB * 1024 * 1024:
        raise PayloadTooLargeError(f"ไฟล์เกิน {settings.ROSTER_FILE_SIZE_LIMIT_MB} MB")

    rows = _parse_file(content, filename)
    if len(rows) > settings.ROSTER_MAX_ROWS:
        raise ValidationError(f"เกิน {settings.ROSTER_MAX_ROWS} แถว")

    inserted = 0
    errors = []
    effects = None
    async with pool.acquire() as conn:
        async with conn.transaction():
            await require_event_permission(conn, actor_id, event_id, "MANAGE_ROSTERS")
            await _lock_event_seat_state(conn, event_id)
            await require_pilot_grant(conn, actor_id, event_id, "roster.manage", lock=True)
            stand = await conn.fetchrow(
                "SELECT * FROM stands WHERE id = $1 AND event_id = $2 AND deleted_at IS NULL", stand_id, event_id,
            )
            if not stand:
                raise NotFoundError("ไม่พบ stand")
            g = _geom(stand)
            blocked = json.loads(stand["blocked_seats"]) if isinstance(stand["blocked_seats"], str) else stand["blocked_seats"]

            for i, r in enumerate(rows):
                try:
                    row_index, col_index = _parse_seat(r, g)
                    if is_blocked(row_index, col_index, blocked):
                        raise ValidationError(f"ช่อง ({row_index},{col_index}) เป็นช่องปิด")
                    rl, sl = seat_labels(row_index, col_index, g, stand["row_label_style"], stand["col_label_style"],
                                         stand["row_label_prefix"], stand["col_label_prefix"])
                    student_code = _normalize_code(r.get("student_code") or r.get("code"))
                    student_name = (_cell_text(r.get("student_name")) or _cell_text(r.get("name")))
                    if not student_name:
                        raise ValidationError("student_name ห้ามว่าง")
                    if not student_code:
                        raise ValidationError("student_code ห้ามว่าง — นักเรียนจะดูโพยที่นั่งของตัวเองไม่ได้")
                    rid = await conn.fetchval(
                        "INSERT INTO seat_rosters (event_id, stand_id, row_index, col_index, row_label,"
                        " seat_label, student_code, student_name, note)"
                        " VALUES ($1,$2,$3,$4,$5,$6,$7,$8,$9) ON CONFLICT DO NOTHING RETURNING id",
                        event_id, stand_id, row_index, col_index, rl, sl, student_code,
                        student_name, r.get("note"),
                    )
                    if rid is not None:
                        inserted += 1
                    else:
                        errors.append(f"แถว {i + 1}: ที่นั่งซ้ำหรือ student_code ซ้ำ")
                except ValidationError as e:
                    errors.append(f"แถว {i + 1}: {e}")

            if inserted:
                await _bump_version(conn, event_id)
            await AuditLogger("rosters").log(
                conn, "IMPORT_ROSTER", str(actor_id), "web",
                user_id=actor_id, entity_type="event", entity_id=str(event_id),
                new_values={"stand_id": stand_id, "inserted": inserted, "errors": len(errors)},
            )
            effects = await field_assignments_service.reconcile_assignments(
                conn, event_id, actor_id, reason="roster_import",
            )
    await field_assignments_service.publish_effects(event_id, effects)
    return {"inserted": inserted, "errors": errors, "total": len(rows)}


def _parse_file(content: bytes, filename: str) -> list:
    lower = filename.lower()
    if lower.endswith(".xlsx"):
        import openpyxl
        wb = openpyxl.load_workbook(io.BytesIO(content), read_only=True)
        ws = wb.active
        it = ws.iter_rows(values_only=True)
        header = [str(c).strip() if c is not None else "" for c in next(it)]
        out = []
        for row in it:
            out.append(dict(zip(header, row)))
        return out
    if lower.endswith(".xls"):
        # BIFF/OLE .xls ตอบ 400 ตามสัญญา roster ใน docs/2-staff-operations/README.md#roster-file-format
        raise ValidationError("ไฟล์ .xls (BIFF/OLE) ไม่รองรับ — เซฟเป็น .xlsx หรือ CSV แล้วลองใหม่")
    # CSV
    text = content.decode("utf-8-sig", errors="replace")
    reader = csv.DictReader(io.StringIO(text))
    return [dict(r) for r in reader]


def _cell_text(v) -> str:
    """แปลงค่าเซลล์ (int/float/str/None) → str · ตัด `.0` ของ float ที่ลงตัว (40000.0 → "40000")."""
    if v is None:
        return ""
    if isinstance(v, float) and v.is_integer():
        return str(int(v))
    return str(v).strip()


def _normalize_code(v) -> str | None:
    """student_code → str ที่ normalize แล้ว (ตัดช่องว่าง + ตัด '.0' ท้ายจาก Excel) — None ถ้าว่าง."""
    s = _cell_text(v).strip()
    if not s:
        return None
    # "47075.0" (Excel float เป็นข้อความ) → "47075"
    if "." in s and s.replace(".", "", 1).isdigit():
        s = s.rstrip("0").rstrip(".")
    return s


def _parse_seat(r: dict, g: StandGeometry):
    """รับ row/col แบบ 1-based (label) หรือ 0-based (row_index) — ตามชื่อคอลัมน์."""
    def to_int(v):
        if v is None:
            return None
        if isinstance(v, (int, float)):
            return int(v)
        s = str(v).strip()
        return int(s) if s else None

    # ยอมรับชื่อคอลัมน์ได้หลายแบบ (ไทย/อังกฤษ)
    row_v = r.get("row_index", r.get("row", r.get("แถว")))
    col_v = r.get("col_index", r.get("col", r.get("col_seat", r.get("ที่นั่ง"))))
    row = to_int(row_v)
    col = to_int(col_v)
    if row is None or col is None:
        raise ValidationError("ไม่มีคอลัมน์ row/col")

    # label (1-based) ถ้าใช้ชื่อ row/col ตรง ๆ → แปลงเป็น 0-based
    if "row_index" in r or "col_index" in r:
        return row, col  # 0-based อยู่แล้ว
    # ค่าแบบ 1-based label → ลบ 1
    row = row - 1
    col = col - 1
    if not (0 <= row < g.rows and 0 <= col < g.cols):
        raise ValidationError(f"พิกัด ({row},{col}) อยู่นอกแสตน")
    return row, col


def _geom(row) -> StandGeometry:
    return StandGeometry(rows=row["rows"], cols=row["cols"], sub_rows=row["sub_rows"],
                         sub_cols=row["sub_cols"], row_direction=row["row_direction"],
                         col_direction=row["col_direction"])


async def _validate_seat(conn, event_id, stand_id, row_index, col_index):
    row = await conn.fetchrow(
        "SELECT * FROM stands WHERE id = $1 AND event_id = $2 AND deleted_at IS NULL", stand_id, event_id,
    )
    if not row:
        raise NotFoundError("ไม่พบ stand")
    g = _geom(row)
    if not (0 <= row_index < g.rows and 0 <= col_index < g.cols):
        raise ValidationError("พิกัดอยู่นอกแสตน")
    blocked = json.loads(row["blocked_seats"]) if isinstance(row["blocked_seats"], str) else row["blocked_seats"]
    if is_blocked(row_index, col_index, blocked):
        raise ValidationError("ช่องนี้เป็นช่องปิด (blocked)")
    return row


# ── Staff Row Seat Manager (A4.3) ───────────────────────────────────

_ROSTER_VIEW_COLS = (
    "id, stand_id, row_index, col_index, row_label, seat_label,"
    " student_code, student_name, classroom, note, pirivoice_user_id"
)


def _blocked(stand) -> list:
    return json.loads(stand["blocked_seats"]) if isinstance(stand["blocked_seats"], str) else (stand["blocked_seats"] or [])


async def _get_stand(conn, event_id, stand_id):
    row = await conn.fetchrow(
        "SELECT * FROM stands WHERE id = $1 AND event_id = $2 AND deleted_at IS NULL", stand_id, event_id,
    )
    if not row:
        raise NotFoundError("ไม่พบ stand")
    return row


def _roster_view(r) -> dict:
    return {
        "id": r["id"], "pirivoice_user_id": r["pirivoice_user_id"],
        "student_code": r["student_code"], "student_name": r["student_name"],
        "classroom": r["classroom"], "note": r["note"],
    }


async def _lock_event_seat_state(conn, event_id: int) -> int:
    """Serialize all seat_rosters writers per event (same order before row locks) + read version."""
    await conn.execute("SELECT pg_advisory_xact_lock(73002, $1)", event_id)
    version = await conn.fetchval(
        "SELECT version FROM events WHERE id = $1 AND deleted_at IS NULL FOR UPDATE", event_id,
    )
    if version is None:
        raise NotFoundError("ไม่พบ event")
    return int(version)


def _seat_state_payload(version: int, occupant) -> dict:
    return {
        "version": version,
        "occupant": _roster_view(occupant) if occupant is not None else None,
    }


async def rows_summary(pool: asyncpg.Pool, actor_id: int, event_id: int, stand_id: int) -> list:
    """รายการทุกแถวของแสตน — total_seats / blocked_count / assigned_count."""
    async with pool.acquire() as conn, conn.transaction(isolation="repeatable_read", readonly=True):
        await require_event_permission(conn, actor_id, event_id, "VIEW_ROSTERS")
        await require_pilot_grant(conn, actor_id, event_id, "roster.read")
        stand = await _get_stand(conn, event_id, stand_id)
        g = _geom(stand)
        blocked = set(tuple(b) for b in normalize_blocked(_blocked(stand)))
        assigned = {}
        for r in await conn.fetch(
            "SELECT row_index, COUNT(*)::int AS n FROM seat_rosters"
            " WHERE stand_id = $1 AND event_id = $2 AND deleted_at IS NULL GROUP BY row_index",
            stand_id, event_id,
        ):
            assigned[r["row_index"]] = r["n"]
        out = []
        for row_index in range(g.rows):
            rl, _ = seat_labels(row_index, 0, g, stand["row_label_style"], stand["col_label_style"],
                                stand["row_label_prefix"], stand["col_label_prefix"])
            out.append({
                "row_index": row_index,
                "row_label": rl,
                "total_seats": g.cols,
                "blocked_count": sum(1 for c in range(g.cols) if (row_index, c) in blocked),
                "assigned_count": assigned.get(row_index, 0),
            })
    return out


async def cols_summary(pool: asyncpg.Pool, actor_id: int, event_id: int, stand_id: int) -> list:
    """รายการทุกหลัก (คอลัมน์) ของแสตน — total_seats / blocked_count / assigned_count.

    แสตนจริงมีหลักมากกว่าแถว (default 33×9) ⇒ หน้างานดูแลกันเป็น "หลัก" (1 คน/หลัก)
    """
    async with pool.acquire() as conn, conn.transaction(isolation="repeatable_read", readonly=True):
        await require_event_permission(conn, actor_id, event_id, "VIEW_ROSTERS")
        await require_pilot_grant(conn, actor_id, event_id, "roster.read")
        stand = await _get_stand(conn, event_id, stand_id)
        g = _geom(stand)
        blocked = set(tuple(b) for b in normalize_blocked(_blocked(stand)))
        assigned = {}
        for r in await conn.fetch(
            "SELECT col_index, COUNT(*)::int AS n FROM seat_rosters"
            " WHERE stand_id = $1 AND event_id = $2 AND deleted_at IS NULL GROUP BY col_index",
            stand_id, event_id,
        ):
            assigned[r["col_index"]] = r["n"]
        out = []
        for col_index in range(g.cols):
            _, cl = seat_labels(0, col_index, g, stand["row_label_style"], stand["col_label_style"],
                                stand["row_label_prefix"], stand["col_label_prefix"])
            out.append({
                "col_index": col_index,
                "col_label": cl,
                "total_seats": g.rows,
                "blocked_count": sum(1 for r in range(g.rows) if (r, col_index) in blocked),
                "assigned_count": assigned.get(col_index, 0),
            })
    return out


async def col_seats(pool: asyncpg.Pool, actor_id: int, event_id: int, stand_id: int, col_index: int) -> list:
    """ทุกตำแหน่งในหลักนั้น เรียงจากแถวบนสุดลงมา (ตาม row_direction) —
    row_index / seat_label (เต็ม เช่น A1) / is_blocked / roster|null.
    """
    async with pool.acquire() as conn, conn.transaction(isolation="repeatable_read", readonly=True):
        await require_event_permission(conn, actor_id, event_id, "VIEW_ROSTERS")
        await require_pilot_grant(conn, actor_id, event_id, "roster.read")
        stand = await _get_stand(conn, event_id, stand_id)
        g = _geom(stand)
        if not (0 <= col_index < g.cols):
            raise ValidationError("หลักอยู่นอกแสตน")
        blocked = _blocked(stand)
        rosters = {}
        for r in await conn.fetch(
            f"SELECT {_ROSTER_VIEW_COLS} FROM seat_rosters"
            " WHERE stand_id = $1 AND event_id = $2 AND deleted_at IS NULL AND col_index = $3",
            stand_id, event_id, col_index,
        ):
            rosters[r["row_index"]] = r
        # bottom_to_top: row 0 = แถวล่างสุด ⇒ ไล่ลงมาคือ row_index มาก → น้อย
        row_order = range(g.rows - 1, -1, -1) if g.row_direction == "bottom_to_top" else range(g.rows)
        out = []
        for row_index in row_order:
            rl, cl = seat_labels(row_index, col_index, g, stand["row_label_style"], stand["col_label_style"],
                                 stand["row_label_prefix"], stand["col_label_prefix"])
            r = rosters.get(row_index)
            out.append({
                "row_index": row_index,
                # ป้ายเต็มสำหรับลิสต์รายหลัก — ในมุมนี้ไม่มีแท็บแถวให้ context จึงต้องมีทั้งแถว+หลัก
                "seat_label": f"{rl}{cl}",
                "is_blocked": is_blocked(row_index, col_index, blocked),
                "roster": None if r is None else _roster_view(r),
            })
    return out


async def row_seats(pool: asyncpg.Pool, actor_id: int, event_id: int, stand_id: int, row_index: int) -> list:
    """ทุกตำแหน่งในแถวนั้นเรียงตาม col_index — col_index / seat_label / is_blocked / roster|null."""
    async with pool.acquire() as conn, conn.transaction(isolation="repeatable_read", readonly=True):
        await require_event_permission(conn, actor_id, event_id, "VIEW_ROSTERS")
        await require_pilot_grant(conn, actor_id, event_id, "roster.read")
        stand = await _get_stand(conn, event_id, stand_id)
        g = _geom(stand)
        if not (0 <= row_index < g.rows):
            raise ValidationError("แถวอยู่นอกแสตน")
        blocked = _blocked(stand)
        rosters = {}
        for r in await conn.fetch(
            f"SELECT {_ROSTER_VIEW_COLS} FROM seat_rosters"
            " WHERE stand_id = $1 AND event_id = $2 AND deleted_at IS NULL AND row_index = $3",
            stand_id, event_id, row_index,
        ):
            rosters[r["col_index"]] = r
        out = []
        for col_index in range(g.cols):
            _, sl = seat_labels(row_index, col_index, g, stand["row_label_style"], stand["col_label_style"],
                                stand["row_label_prefix"], stand["col_label_prefix"])
            r = rosters.get(col_index)
            out.append({
                "col_index": col_index,
                "seat_label": sl,
                "is_blocked": is_blocked(row_index, col_index, blocked),
                "roster": None if r is None else _roster_view(r),
            })
    return out


async def _insert_roster(conn, event_id, stand, row_index, col_index, student_code, student_name, classroom, note, pirivoice_user_id) -> int:
    g = _geom(stand)
    rl, sl = seat_labels(row_index, col_index, g, stand["row_label_style"], stand["col_label_style"],
                         stand["row_label_prefix"], stand["col_label_prefix"])
    return await conn.fetchval(
        "INSERT INTO seat_rosters (event_id, stand_id, row_index, col_index, row_label, seat_label,"
        " student_code, student_name, classroom, note, pirivoice_user_id)"
        " VALUES ($1,$2,$3,$4,$5,$6,$7,$8,$9,$10,$11) RETURNING id",
        event_id, stand["id"], row_index, col_index, rl, sl, student_code, student_name, classroom, note, pirivoice_user_id,
    )


async def assign_seat(
    pool: asyncpg.Pool, actor_id: int, event_id: int, stand_id: int,
    row_index: int, col_index: int, pirivoice_user_id: int,
    conflict_mode: str = "reject", note: str | None = None,
    *, expected_occupant_roster_id: int | None = None,
    expected_version: int | None = None,
    expected_occupant_provided: bool = False,
) -> dict:
    """วางนักเรียนลงตำแหน่ง — reject (409) / move / swap · ห้ามลงทับ blocked (400).

    move/swap ต้องส่ง expected_occupant_roster_id + expected_version ของสถานะที่ผู้ใช้เห็น
    เพื่อป้องกันการสลับ/ย้ายทับ occupant ที่เปลี่ยนไประหว่างยืนยัน (409 SEAT_STATE_CHANGED).
    """
    if conflict_mode not in ("reject", "move", "swap"):
        raise ValidationError("conflict_mode ต้องเป็น reject/move/swap")
    if conflict_mode in ("move", "swap"):
        if expected_version is None:
            raise ValidationError("ต้องระบุ expected_version สำหรับ conflict_mode นี้")
        if not expected_occupant_provided:
            raise ValidationError("ต้องระบุ expected_occupant_roster_id (null หากที่นั่งว่าง)")

    async with pool.acquire() as conn:
        await require_event_permission(conn, actor_id, event_id, "MANAGE_ROSTERS")
        await require_pilot_grant(conn, actor_id, event_id, "roster.manage")

    effects = None
    identity = await pirivoice_client.client.get_user(pirivoice_user_id)
    if identity is None:
        raise NotFoundError("ไม่พบผู้ใช้ใน PIRIvoice")
    student_code = sso_service.normalize_student_code(identity.get("student_id") or identity.get("username"))
    student_name = identity.get("full_name") or identity.get("username") or f"pv_{pirivoice_user_id}"
    classroom = identity.get("classroom")


    async with pool.acquire() as conn:
        async with conn.transaction():
            await require_event_permission(conn, actor_id, event_id, "MANAGE_ROSTERS")
            current_version = await _lock_event_seat_state(conn, event_id)
            await require_pilot_grant(conn, actor_id, event_id, "roster.manage", lock=True)
            stand = await _get_stand(conn, event_id, stand_id)
            g = _geom(stand)
            if not (0 <= row_index < g.rows and 0 <= col_index < g.cols):
                raise ValidationError("พิกัดอยู่นอกแสตน")
            if is_blocked(row_index, col_index, _blocked(stand)):
                raise ValidationError("ช่องนี้เป็นช่องปิด (blocked)")

            existing = await conn.fetchrow(
                "SELECT id, stand_id, row_index, col_index, row_label, seat_label FROM seat_rosters"
                " WHERE event_id = $1 AND deleted_at IS NULL AND ("
                " (pirivoice_user_id = $2 AND $2::int IS NOT NULL)"
                " OR (student_code = $3 AND $3::text IS NOT NULL)) LIMIT 1",
                event_id, pirivoice_user_id, student_code,
            )
            occupant = await conn.fetchrow(
                f"SELECT {_ROSTER_VIEW_COLS} FROM seat_rosters"
                " WHERE event_id = $1 AND stand_id = $2 AND row_index = $3 AND col_index = $4"
                " AND deleted_at IS NULL AND id <> $5 LIMIT 1",
                event_id, stand_id, row_index, col_index, (existing["id"] if existing else -1),
            )
            if expected_version is not None and int(expected_version) != current_version:
                raise SeatStateConflictError(
                    "ข้อมูลที่นั่งเปลี่ยนไปแล้ว — โหลดใหม่ก่อนยืนยัน",
                    _seat_state_payload(current_version, occupant),
                )
            actual_occupant_id = occupant["id"] if occupant is not None else None
            if (expected_occupant_provided or conflict_mode in ("move", "swap")) and expected_occupant_roster_id != actual_occupant_id:
                raise SeatStateConflictError(
                    "ที่นั่งเป้าหมายเปลี่ยนจากที่เห็น — โหลดใหม่ก่อนยืนยัน",
                    _seat_state_payload(current_version, occupant),
                )

            if existing is None:
                if occupant is not None:
                    raise ConflictError("ที่นั่งนี้มีนักเรียนคนอื่นอยู่แล้ว")
                rid = await _insert_roster(conn, event_id, stand, row_index, col_index,
                                           student_code, student_name, classroom, note, pirivoice_user_id)
                await _bump_version(conn, event_id)
                await AuditLogger("rosters").log(
                    conn, "ASSIGN_SEAT", str(actor_id), "web",
                    user_id=actor_id, entity_type="roster", entity_id=str(rid),
                    new_values={"pirivoice_user_id": pirivoice_user_id, "stand_id": stand_id,
                                "row": row_index, "col": col_index},
                )
            else:
                same_seat = (existing["stand_id"] == stand_id and existing["row_index"] == row_index
                             and existing["col_index"] == col_index)
                if same_seat:
                    await conn.execute(
                        "UPDATE seat_rosters SET student_code=$1, student_name=$2, classroom=$3,"
                        " note=$4, pirivoice_user_id=$5, updated_at=NOW() WHERE id=$6",
                        student_code, student_name, classroom, note, pirivoice_user_id, existing["id"],
                    )
                    await _bump_version(conn, event_id)
                elif conflict_mode == "reject":
                    raise SeatConflictError({
                        "stand_id": existing["stand_id"], "row_index": existing["row_index"],
                        "col_index": existing["col_index"], "row_label": existing["row_label"],
                        "seat_label": existing["seat_label"],
                    })
                elif conflict_mode == "move":
                    if occupant is not None:
                        raise ConflictError("ที่นั่งเป้าหมายมีนักเรียนคนอื่นอยู่แล้ว — ใช้ swap แทน")
                    await conn.execute("UPDATE seat_rosters SET deleted_at = NOW() WHERE id = $1", existing["id"])
                    rid = await _insert_roster(conn, event_id, stand, row_index, col_index,
                                               student_code, student_name, classroom, note, pirivoice_user_id)
                    await _bump_version(conn, event_id)
                    await AuditLogger("rosters").log(
                        conn, "MOVE_SEAT", str(actor_id), "web",
                        user_id=actor_id, entity_type="roster", entity_id=str(rid),
                        new_values={"from": existing["id"], "pirivoice_user_id": pirivoice_user_id},
                    )
                else:  # swap
                    await conn.execute("UPDATE seat_rosters SET deleted_at = NOW() WHERE id = $1", existing["id"])
                    if occupant is not None:
                        await conn.execute("UPDATE seat_rosters SET deleted_at = NOW() WHERE id = $1", occupant["id"])
                    rid = await _insert_roster(conn, event_id, stand, row_index, col_index,
                                               student_code, student_name, classroom, note, pirivoice_user_id)
                    if occupant is not None:
                        old_stand = stand if existing["stand_id"] == stand_id else await _get_stand(conn, event_id, existing["stand_id"])
                        await _insert_roster(conn, event_id, old_stand, existing["row_index"], existing["col_index"],
                                             occupant["student_code"], occupant["student_name"],
                                             occupant["classroom"], occupant["note"], occupant["pirivoice_user_id"])
                    await _bump_version(conn, event_id)
                    await AuditLogger("rosters").log(
                        conn, "SWAP_SEAT", str(actor_id), "web",
                        user_id=actor_id, entity_type="roster", entity_id=str(rid),
                        new_values={"pirivoice_user_id": pirivoice_user_id, "swapped_with": occupant["id"] if occupant else None},
                    )

            # คนที่ขึ้นนั่งแล้วไม่ควรค้างในตำแหน่ง "สำรอง" (ใช้สลับกับคนขึ้นนั่ง)
            await conn.execute(
                "UPDATE position_assignments pa SET deleted_at = NOW(), updated_at = NOW()"
                " FROM positions p"
                " WHERE pa.position_id = p.id AND p.system_key = 'reserve'"
                " AND pa.event_id = $1 AND pa.pirivoice_user_id = $2"
                " AND pa.deleted_at IS NULL",
                event_id, pirivoice_user_id,
            )

            effects = await field_assignments_service.reconcile_assignments(
                conn, event_id, actor_id, reason=f"seat_{conflict_mode}",
            )
            row = await conn.fetchrow(
                f"SELECT {_ROSTER_VIEW_COLS} FROM seat_rosters"
                " WHERE event_id = $1 AND stand_id = $2 AND row_index = $3 AND col_index = $4 AND deleted_at IS NULL",
                event_id, stand_id, row_index, col_index,
            )
    await field_assignments_service.publish_effects(event_id, effects)
    return {"row_index": row_index, "col_index": col_index, "stand_id": stand_id,
            "roster": _roster_view(row) if row else None}


async def unassign_seat(
    pool: asyncpg.Pool, actor_id: int, event_id: int, stand_id: int, row_index: int, col_index: int,
    *, expected_occupant_roster_id: int, expected_version: int,
) -> None:
    """ถอดเฉพาะผู้ครองที่นั่งและเวอร์ชันที่ยืนยันไว้ภายใต้ล็อกเดียวกัน"""
    effects = None
    async with pool.acquire() as conn:
        async with conn.transaction():
            await require_event_permission(conn, actor_id, event_id, "MANAGE_ROSTERS")
            current_version = await _lock_event_seat_state(conn, event_id)
            await require_pilot_grant(conn, actor_id, event_id, "roster.manage", lock=True)
            row = await conn.fetchrow(
                f"SELECT {_ROSTER_VIEW_COLS} FROM seat_rosters"
                " WHERE event_id = $1 AND stand_id = $2 AND row_index = $3 AND col_index = $4 AND deleted_at IS NULL",
                event_id, stand_id, row_index, col_index,
            )
            if expected_version != current_version:
                raise SeatStateConflictError(
                    "ข้อมูลที่นั่งเปลี่ยนไปแล้ว — โหลดใหม่ก่อนยืนยัน",
                    _seat_state_payload(current_version, row),
                )
            actual_occupant_id = row["id"] if row is not None else None
            if expected_occupant_roster_id != actual_occupant_id:
                raise SeatStateConflictError(
                    "ที่นั่งเป้าหมายเปลี่ยนจากที่เห็น — โหลดใหม่ก่อนยืนยัน",
                    _seat_state_payload(current_version, row),
                )
            if not row:
                raise NotFoundError("ไม่มีนักเรียนนั่งอยู่ตำแหน่งนี้")
            await conn.execute("UPDATE seat_rosters SET deleted_at = NOW() WHERE id = $1", row["id"])
            await _bump_version(conn, event_id)
            await AuditLogger("rosters").log(
                conn, "UNASSIGN_SEAT", str(actor_id), "web",
                user_id=actor_id, entity_type="roster", entity_id=str(row["id"]),
                new_values={"stand_id": stand_id, "row": row_index, "col": col_index},
            )
            effects = await field_assignments_service.reconcile_assignments(
                conn, event_id, actor_id, reason="seat_unassign",
            )
    await field_assignments_service.publish_effects(event_id, effects)
