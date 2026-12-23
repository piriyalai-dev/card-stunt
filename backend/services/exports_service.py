"""📦 Export jobs — สร้าง/ติดตาม/ดาวน์โหลด PDF · CSV · ZIP

- `create_export` เขียนแถว `export_jobs` แล้ว **enqueue ผ่าน ARQ** (best-effort)
- `run_export` คือตัวงานที่ worker เรียก — โหลดข้อมูล → builder → เขียนไฟล์ → อัปเดตสถานะ
- ไฟล์เก็บใต้ `EXPORT_STORAGE_DIR` แบบ relative path (`exports/<job_id>/export.<ext>`)
"""
import logging
import os
import shutil
import time
import uuid
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlsplit

import asyncpg
from jose import JWTError, jwt

from core import exports_io
from core.config import settings
from core.exceptions import ConflictError, ForbiddenError, NotFoundError, ValidationError
from core.logger import AuditLogger
from core.ratelimit import check_rate_limit
from core.rbac import is_pilot_event, require_event_permission, require_field_grant
from services import export_builders, export_sheet

logger = logging.getLogger("EXPORTS")

DOWNLOAD_GRANT_SECONDS = 24 * 60 * 60
_DOWNLOAD_GRANT_TYPE = "export_download"


@dataclass(frozen=True)
class ExportFile:
    path: str
    filename: str
    media_type: str
    format: str
    version: str

EXPORT_COLS = (
    "id, event_id, stand_id, format, scope, status, file_path, error,"
    " requested_by, created_at, completed_at, viewer_origin, sheet_stunt_ids, pdf_color_mode"
)

_MEDIA_TYPES = {
    "pdf": "application/pdf",
    "csv": "text/csv; charset=utf-8",
    "zip": "application/zip",
    "sheet": "application/pdf",
    "scene_pdf": "application/pdf",
}
_EXTENSIONS = {"pdf": "pdf", "csv": "csv", "zip": "zip", "sheet": "pdf", "scene_pdf": "pdf"}
_SCENE_SELECTION_FORMATS = ("pdf", "sheet", "scene_pdf")


def _viewer_origin(value: str | None) -> str | None:
    if not value:
        return None
    value = value.strip().removesuffix("/")
    if any(char.isspace() or ord(char) < 32 or char in "\\?#" for char in value):
        return None
    try:
        url = urlsplit(value)
        # อ่าน port เพื่อให้ urlsplit ตรวจช่วงและรูปแบบของเลข port ด้วย
        port = url.port
        if url.scheme in {"https", "http"} and url.hostname and not (url.path or url.username is not None):
            if port != 0:
                return f"{url.scheme}://{url.netloc}"
    except ValueError:
        pass
    return None


async def _require_export_grants(
    conn: asyncpg.Connection, actor_id: int, event_id: int, *,
    fmt: str | None = None, stunt_ids: list[int] | None = None, lock: bool = False,
) -> None:
    await require_event_permission(conn, actor_id, event_id, "EXPORT")
    if not await is_pilot_event(conn, event_id):
        return
    await require_event_permission(conn, actor_id, event_id, "VIEW_STUNTS")
    await require_field_grant(conn, actor_id, event_id, "seat.read", lock=lock)
    if fmt in ("pdf", "csv", "zip", "scene_pdf"):
        await require_event_permission(conn, actor_id, event_id, "VIEW_ROSTERS")
        await require_field_grant(conn, actor_id, event_id, "roster.read", lock=lock)
    if fmt in _SCENE_SELECTION_FORMATS and stunt_ids:
        has_unpublished = await conn.fetchval(
            "SELECT 1 FROM stunts WHERE event_id = $1 AND deleted_at IS NULL"
            " AND id = ANY($2::int[]) AND status <> 'published' LIMIT 1",
            event_id, stunt_ids,
        )
        if has_unpublished:
            await require_field_grant(conn, actor_id, event_id, "draft.read", lock=lock)


# ── create / list / retry ───────────────────────────────────────────

async def create_export(pool: asyncpg.Pool, actor_id: int, event_id: int, data: dict) -> dict:
    pdf_color_mode = data.get("pdf_color_mode", "color")
    if pdf_color_mode != "color" and data["format"] != "pdf":
        raise ValidationError("เลือกขาวดำได้เฉพาะใบโค้ดรายคน")
    await check_rate_limit(
        [f"pixelstand:ratelimit:export:user:{actor_id}"],
        settings.BULK_OP_RATE_LIMIT_MAX, settings.BULK_OP_RATE_LIMIT_WINDOW_SECONDS,
    )
    async with pool.acquire() as conn:
        async with conn.transaction():
            await _require_export_grants(
                conn, actor_id, event_id, fmt=data["format"], lock=True,
            )
            ok = await conn.fetchval("SELECT 1 FROM events WHERE id = $1 AND deleted_at IS NULL", event_id)
            if not ok:
                raise NotFoundError("ไม่พบ event")
            if data.get("stand_id"):
                sok = await conn.fetchval(
                    "SELECT 1 FROM stands WHERE id = $1 AND event_id = $2 AND deleted_at IS NULL",
                    data["stand_id"], event_id,
                )
                if not sok:
                    raise ValidationError("stand ไม่อยู่ใน event นี้")
            viewer_origin = None
            if data["format"] in ("pdf", "sheet"):
                viewer_origin = _viewer_origin(data.get("viewer_origin"))
                if data.get("viewer_origin") is not None and viewer_origin is None:
                    raise ValidationError("โดเมนของลิงก์ผู้ชมต้องเป็น HTTP หรือ HTTPS")
                if viewer_origin is None:
                    viewer_origin = _viewer_origin(settings.PUBLIC_WEB_ORIGIN)

            # เก็บ id ตามลำดับที่ผู้ใช้จัด
            #    NULL = job เก่า/ไม่ได้ระบุ (fallback is_main)
            sheet_stunt_ids: list[int] | None = None
            requested_ids = data.get("stunt_ids")
            if data["format"] == "scene_pdf" and not requested_ids:
                raise ValidationError("เลือกอย่างน้อย 1 ฉากสำหรับใบโค้ดรายภาพ")
            if requested_ids is not None:
                if data["format"] not in _SCENE_SELECTION_FORMATS:
                    raise ValidationError(
                        "stunt_ids ใช้ได้เฉพาะ export ใบโค้ดรายคน แผ่นรวมภาพ และใบโค้ดรายภาพ"
                    )
                sheet_stunt_ids = list(dict.fromkeys(int(sid) for sid in requested_ids))
                if not sheet_stunt_ids:
                    raise ValidationError("เลือกอย่างน้อย 1 โค้ด")
                params: list = [event_id, sheet_stunt_ids]
                stand_filter = ""
                if data.get("stand_id"):
                    stand_filter = " AND stand_id = $3"
                    params.append(data["stand_id"])
                found = await conn.fetch(
                    "SELECT id FROM stunts WHERE event_id = $1"
                    " AND deleted_at IS NULL AND id = ANY($2::int[])" + stand_filter,
                    *params,
                )
                if len(found) != len(sheet_stunt_ids):
                    raise ValidationError("มีโค้ดที่เลือกไม่อยู่ในงาน/แสตนนี้ หรือถูกลบไปแล้ว")

            await _require_export_grants(
                conn, actor_id, event_id, fmt=data["format"],
                stunt_ids=sheet_stunt_ids, lock=True,
            )
            jid = await conn.fetchval(
                "INSERT INTO export_jobs"
                " (event_id, stand_id, format, scope, requested_by, viewer_origin, sheet_stunt_ids, pdf_color_mode)"
                " VALUES ($1,$2,$3,$4,$5,$6,$7::int[],$8) RETURNING id",
                event_id, data.get("stand_id"), data["format"], data.get("scope", "event"),
                actor_id, viewer_origin, sheet_stunt_ids, pdf_color_mode,
            )
            await AuditLogger("exports").log(
                conn, "CREATE_EXPORT", str(actor_id), "web",
                user_id=actor_id, entity_type="export_job", entity_id=str(jid),
                new_values={
                    "format": data["format"],
                    "scope": data.get("scope", "event"),
                    "pdf_color_mode": pdf_color_mode,
                    "sheet_code_count": len(sheet_stunt_ids) if sheet_stunt_ids else 0,
                },
            )
            row = dict(await conn.fetchrow(f"SELECT {EXPORT_COLS} FROM export_jobs WHERE id = $1", jid))

    # enqueue หลัง commit — ถ้า Redis ล่ม job ยังอยู่ใน DB เป็น queued (retry ได้)
    await enqueue_export(jid)
    return row


async def list_exports(pool: asyncpg.Pool, actor_id: int, event_id: int, limit: int = 100) -> list:
    async with pool.acquire() as conn, conn.transaction(isolation="repeatable_read", readonly=True):
        await _require_export_grants(conn, actor_id, event_id)
        rows = await conn.fetch(
            f"SELECT {EXPORT_COLS} FROM export_jobs"
            " WHERE event_id = $1 AND deleted_at IS NULL ORDER BY id DESC LIMIT $2",
            event_id, max(1, min(500, limit)),
        )
    return [dict(r) for r in rows]


async def get_export(pool: asyncpg.Pool, job_id: int, actor_id: int | None = None):
    async with pool.acquire() as conn, conn.transaction(isolation="repeatable_read", readonly=True):
        row = await conn.fetchrow(
            f"SELECT {EXPORT_COLS} FROM export_jobs WHERE id = $1 AND deleted_at IS NULL", job_id,
        )
        if not row:
            raise NotFoundError("ไม่พบ export job")
        if actor_id is not None:
            await _require_export_grants(
                conn, actor_id, row["event_id"],
                fmt=row["format"], stunt_ids=row["sheet_stunt_ids"],
            )
        return dict(row)


async def retry_export(pool: asyncpg.Pool, actor_id: int, job_id: int) -> dict:
    async with pool.acquire() as conn:
        async with conn.transaction():
            row = await conn.fetchrow(
                "SELECT id, status, event_id, format, sheet_stunt_ids"
                " FROM export_jobs WHERE id = $1 AND deleted_at IS NULL", job_id,
            )
            if not row:
                raise NotFoundError("ไม่พบ export job")
            await _require_export_grants(
                conn, actor_id, row["event_id"],
                fmt=row["format"], stunt_ids=row["sheet_stunt_ids"], lock=True,
            )
            if row["status"] == "running":
                raise ConflictError("งานนี้กำลังสร้างไฟล์อยู่ — รอให้เสร็จก่อน")
            await conn.execute(
                "UPDATE export_jobs SET status = 'queued', error = NULL, file_path = NULL,"
                " completed_at = NULL WHERE id = $1", job_id,
            )
            await AuditLogger("exports").log(
                conn, "RETRY_EXPORT", str(actor_id), "web",
                user_id=actor_id, entity_type="export_job", entity_id=str(job_id),
            )
            out = dict(await conn.fetchrow(f"SELECT {EXPORT_COLS} FROM export_jobs WHERE id = $1", job_id))
    await enqueue_export(job_id)
    return out


async def _export_file(conn: asyncpg.Connection, actor_id: int, job_id: int) -> ExportFile:
    row = await conn.fetchrow(
        "SELECT j.status, j.file_path, j.format, j.event_id, j.sheet_stunt_ids, e.slug"
        " FROM export_jobs j JOIN events e ON e.id = j.event_id AND e.deleted_at IS NULL"
        " WHERE j.id = $1 AND j.deleted_at IS NULL", job_id,
    )
    if not row:
        raise NotFoundError("ไม่พบ export job")
    await _require_export_grants(
        conn, actor_id, row["event_id"],
        fmt=row["format"], stunt_ids=row["sheet_stunt_ids"],
    )
    if row["status"] != "done" or not row["file_path"]:
        raise ConflictError("export ยังไม่เสร็จ — ลองใหม่เมื่อสถานะเป็น done")

    path = exports_io.resolve(row["file_path"])
    stat = os.stat(path)
    fmt = row["format"]
    return ExportFile(
        path=path,
        filename=f"{row['slug']}-{fmt}-{job_id}.{_EXTENSIONS[fmt]}",
        media_type=_MEDIA_TYPES[fmt],
        format=fmt,
        version=f"{stat.st_mtime_ns:x}-{stat.st_size:x}",
    )


async def download_export(
    pool: asyncpg.Pool, actor_id: int, job_id: int, *,
    version: str | None = None, token_version: int | None = None,
) -> ExportFile:
    async with pool.acquire() as conn:
        if token_version is not None:
            actual = await conn.fetchval(
                "SELECT token_version FROM users WHERE id = $1 AND deleted_at IS NULL", actor_id,
            )
            if actual != token_version:
                raise ForbiddenError("สิทธิ์ดาวน์โหลดหมดอายุ กรุณากดดาวน์โหลดใหม่")
        file = await _export_file(conn, actor_id, job_id)
        if version is not None and version != file.version:
            raise NotFoundError("ไฟล์ฉบับนี้ถูกแทนที่แล้ว กรุณากดดาวน์โหลดใหม่")
        await AuditLogger("exports").log(
            conn, "DOWNLOAD_EXPORT", str(actor_id), "web",
            user_id=actor_id, entity_type="export_job", entity_id=str(job_id),
            new_values={"format": file.format},
        )
        return file


async def issue_download_grant(
    pool: asyncpg.Pool, actor_id: int, token_version: int, job_id: int,
) -> tuple[str, str]:
    async with pool.acquire() as conn:
        file = await _export_file(conn, actor_id, job_id)
    grant = jwt.encode(
        {
            "type": _DOWNLOAD_GRANT_TYPE, "job_id": job_id, "file": file.version,
            "user_id": actor_id, "ver": token_version, "exp": int(time.time()) + DOWNLOAD_GRANT_SECONDS,
        },
        settings.JWT_SECRET, algorithm=settings.JWT_ALGORITHM,
    )
    return file.version, grant


async def download_with_grant(
    pool: asyncpg.Pool, job_id: int, version: str, grant: str,
) -> ExportFile:
    try:
        payload = jwt.decode(
            grant, settings.JWT_SECRET, algorithms=[settings.JWT_ALGORITHM],
            options={"require_exp": True},
        )
    except JWTError as exc:
        raise ForbiddenError("สิทธิ์ดาวน์โหลดหมดอายุ กรุณากดดาวน์โหลดใหม่") from exc

    user_id, token_version = payload.get("user_id"), payload.get("ver")
    if (
        payload.get("type") != _DOWNLOAD_GRANT_TYPE
        or payload.get("job_id") != job_id
        or payload.get("file") != version
        or type(user_id) is not int
        or type(token_version) is not int
    ):
        raise ForbiddenError("สิทธิ์นี้ใช้ดาวน์โหลดไฟล์ดังกล่าวไม่ได้")

    return await download_export(pool, user_id, job_id, version=version, token_version=token_version)


# ── queue ───────────────────────────────────────────────────────────

async def enqueue_export(job_id: int) -> bool:
    """push งานเข้า ARQ — คืน False ถ้า Redis ยังไม่พร้อม (job ค้าง queued)."""
    if not settings.REDIS_URL:
        logger.info("REDIS_URL ว่าง — export job %s ค้าง queued", job_id)
        return False
    try:
        from arq.connections import RedisSettings, create_pool

        redis = await create_pool(RedisSettings.from_dsn(settings.REDIS_URL))
        try:
            await redis.enqueue_job(
                "generate_export", job_id,
                # job id ไม่ซ้ำ ⇒ กด retry ซ้ำได้ (ARQ ไม่ปฏิเสธเพราะคีย์เดิม)
                _job_id=f"export:{job_id}:{uuid.uuid4().hex}",
            )
        finally:
            await redis.aclose()
        return True
    except Exception as exc:  # noqa: BLE001 — queue ล่มต้องไม่ทำให้ API 500
        logger.warning("enqueue export %s ไม่สำเร็จ: %s", job_id, exc)
        return False


# ── worker entrypoint ───────────────────────────────────────────────

async def run_export(pool: asyncpg.Pool, job_id: int) -> None:
    """เรียกโดย ARQ worker (หรือเทสต์ตรง ๆ) — จบเสมอด้วย status done/failed."""
    job = await get_export(pool, job_id)
    if job["status"] == "done" and job["file_path"] and _file_exists(job["file_path"]):
        return

    async with pool.acquire() as conn:
        await conn.execute(
            "UPDATE export_jobs SET status = 'running', error = NULL WHERE id = $1", job_id,
        )

    try:
        data = await _load_data(pool, job)
        rel_path = f"exports/{job_id}/export.{_EXTENSIONS[job['format']]}"
        with exports_io.atomic_output(rel_path) as output:
            await _render(job, data, output)

        async with pool.acquire() as conn:
            async with conn.transaction():
                await conn.execute(
                    "UPDATE export_jobs SET status = 'done', file_path = $1, error = NULL,"
                    " completed_at = NOW() WHERE id = $2",
                    rel_path, job_id,
                )
                await AuditLogger("exports").log(
                    conn, "EXPORT_DONE", str(job.get("requested_by") or "-"), "worker",
                    user_id=job.get("requested_by"), entity_type="export_job", entity_id=str(job_id),
                    new_values={"format": job["format"], "file_path": rel_path},
                    endpoint_or_command="arq:generate_export",
                )
    except Exception as exc:  # noqa: BLE001 — ต้องบันทึกเหตุผลลง DB ให้ UI เห็น
        logger.exception("export job %s ล้มเหลว", job_id)
        async with pool.acquire() as conn:
            await conn.execute(
                "UPDATE export_jobs SET status = 'failed', error = $1, completed_at = NOW()"
                " WHERE id = $2", str(exc)[:1000], job_id,
            )
            await AuditLogger("exports").log(
                conn, "EXPORT_FAILED", str(job.get("requested_by") or "-"), "worker",
                user_id=job.get("requested_by"), entity_type="export_job", entity_id=str(job_id),
                status="error", error_detail=str(exc)[:500],
                endpoint_or_command="arq:generate_export",
            )


def _file_exists(rel_path: str) -> bool:
    try:
        exports_io.resolve(rel_path)
        return True
    except Exception:  # noqa: BLE001
        return False


# ── retention (worker cron) ─────────────────────────────────────────

async def purge_expired_exports(pool: asyncpg.Pool) -> int:
    """ลบโฟลเดอร์ export ที่เก่ากว่า `EXPORT_MAX_AGE_DAYS` แล้วเคลียร์ `file_path` ใน DB.

    ⚠️ ลบ **โฟลเดอร์ต่อ job** (`exports/<id>/`) ไม่ใช่ไล่ไฟล์ทีละไฟล์ — job หนึ่งมีไฟล์เดียว
    ในดีไซน์นี้ แต่การลบทั้งโฟลเดอร์กันไฟล์ `.tmp` ค้างจากการเขียนที่ล้มกลางทาง
    """
    days = settings.EXPORT_MAX_AGE_DAYS
    if days <= 0:
        return 0

    root = os.path.abspath(os.path.join(settings.EXPORT_STORAGE_DIR, "exports"))
    if not os.path.isdir(root):
        return 0

    cutoff = time.time() - days * 86400
    removed: list[int] = []
    for name in os.listdir(root):
        path = os.path.join(root, name)
        if not (os.path.isdir(path) and name.isdigit()):
            continue
        try:
            if os.path.getmtime(path) >= cutoff:
                continue
            shutil.rmtree(path, ignore_errors=True)
            removed.append(int(name))
        except OSError:
            continue

    if removed:
        async with pool.acquire() as conn:
            await conn.execute(
                "UPDATE export_jobs SET file_path = NULL,"
                " error = 'ไฟล์ถูกลบตาม retention (EXPORT_MAX_AGE_DAYS)'"
                " WHERE id = ANY($1::int[]) AND status = 'done'",
                removed,
            )
        logger.info("purge export: ลบ %s งานเก่า", len(removed))
    return len(removed)


async def _render(job: dict, data: dict, output: Path) -> None:
    event = data["event"]
    stands = data["stands"]
    palettes = data["palettes"]
    stunts = data["stunts"]
    rosters = data["rosters"]

    origin = job.get("viewer_origin") or _viewer_origin(settings.PUBLIC_WEB_ORIGIN)
    viewer_url = f"{origin}/e/{event['slug']}" if origin else None

    if job["format"] == "pdf":
        # job ใหม่ = ใช้โค้ดที่เลือก/จัดลำดับ (โหลดมาแล้วตามลำดับ)
        # job เก่าที่ยังไม่มี sheet_stunt_ids = fallback โค้ดหลักที่เผยแพร่
        if job.get("sheet_stunt_ids") is None:
            pdf_stunts = [stunt for stunt in stunts if stunt["is_main"]]
        else:
            pdf_stunts = stunts
        records = export_builders.seat_records(event, stands, palettes, pdf_stunts, rosters)
        if len(records) > settings.EXPORT_MAX_SEATS_PDF:
            raise ValidationError(
                f"ที่นั่ง {len(records)} เกินเพดาน PDF {settings.EXPORT_MAX_SEATS_PDF}"
                " — เลือก export เฉพาะ stand"
            )
        await export_sheet.build_individual_pdf(
            event, records, palettes, viewer_url, output=output,
            monochrome=job["pdf_color_mode"] == "monochrome",
        )
        return
    if job["format"] == "sheet":
        await export_sheet.build_overview_pdf(
            event, stands, palettes, stunts, viewer_url,
            stunt_ids=job.get("sheet_stunt_ids"), output=output,
        )
        return
    if job["format"] == "scene_pdf":
        if [stunt["id"] for stunt in stunts] != job.get("sheet_stunt_ids"):
            raise ValidationError("ฉากที่เลือกบางรายการไม่พร้อมส่งออก กรุณาเลือกฉากใหม่")
        await export_sheet.build_scene_pdf(event, stands, palettes, stunts, rosters, output=output)
        return

    records = export_builders.seat_records(event, stands, palettes, stunts, rosters)
    if job["format"] == "csv":
        output.write_bytes(export_builders.build_csv(records, palettes))
        return
    if job["format"] == "zip":
        output.write_bytes(export_builders.build_zip(event, stands, palettes, stunts, records))
        return
    raise ValidationError(f"ไม่รู้จัก format: {job['format']}")


async def _load_data(pool: asyncpg.Pool, job: dict) -> dict:
    async with pool.acquire() as conn:
        event = await conn.fetchrow(
            "SELECT id, slug, name, event_date FROM events"
            " WHERE id = $1 AND deleted_at IS NULL",
            job["event_id"],
        )
        if not event:
            raise NotFoundError("ไม่พบ event")
        event = dict(event)
        event["event_date"] = event["event_date"].isoformat() if event["event_date"] else None

        if job.get("stand_id"):
            stand_rows = await conn.fetch(
                "SELECT * FROM stands WHERE id = $1 AND event_id = $2 AND deleted_at IS NULL",
                job["stand_id"], event["id"],
            )
        else:
            stand_rows = await conn.fetch(
                "SELECT * FROM stands WHERE event_id = $1 AND deleted_at IS NULL ORDER BY id",
                event["id"],
            )
        stands = [dict(r) for r in stand_rows]

        # 🖨️ ใบโค้ด/แผ่นรวมภาพที่เลือกโค้ดเอง: โหลดตาม id โดยไม่กรอง status
        #    (รวม draft ที่เลือก) · NULL = job เก่า/ไม่ได้ระบุ → พฤติกรรมเดิม
        selected_ids = (
            job.get("sheet_stunt_ids")
            if job["format"] in _SCENE_SELECTION_FORMATS
            else None
        )
        if selected_ids is not None:
            if job.get("stand_id"):
                stunt_rows = await conn.fetch(
                    "SELECT * FROM stunts WHERE event_id = $1 AND stand_id = $2"
                    " AND deleted_at IS NULL AND id = ANY($3::int[])",
                    event["id"], job["stand_id"], selected_ids,
                )
            else:
                stunt_rows = await conn.fetch(
                    "SELECT * FROM stunts WHERE event_id = $1"
                    " AND deleted_at IS NULL AND id = ANY($2::int[])",
                    event["id"], selected_ids,
                )
            by_id = {int(r["id"]): dict(r) for r in stunt_rows}
            stunts = [by_id[int(sid)] for sid in selected_ids if int(sid) in by_id]
        elif job.get("stand_id"):
            stunt_rows = await conn.fetch(
                "SELECT * FROM stunts WHERE event_id = $1 AND stand_id = $2"
                " AND deleted_at IS NULL AND status = 'published' ORDER BY order_index, id",
                event["id"], job["stand_id"],
            )
            stunts = [dict(r) for r in stunt_rows]
        else:
            stunt_rows = await conn.fetch(
                "SELECT * FROM stunts WHERE event_id = $1 AND deleted_at IS NULL"
                " AND status = 'published' ORDER BY order_index, id",
                event["id"],
            )
            stunts = [dict(r) for r in stunt_rows]

        ev = await conn.fetchrow(
            "SELECT palette_a_id, palette_b_id FROM events WHERE id = $1", event["id"],
        )
        palette_ids = [pid for pid in (ev["palette_a_id"], ev["palette_b_id"]) if pid]
        palettes = []
        for pid in palette_ids:
            palette = await conn.fetchrow(
                "SELECT id, name FROM palettes WHERE id = $1 AND deleted_at IS NULL", pid,
            )
            if not palette:
                continue
            colors = await conn.fetch(
                "SELECT id, code, name_th, hex, text_color FROM palette_colors"
                " WHERE palette_id = $1 AND deleted_at IS NULL ORDER BY order_index, id",
                pid,
            )
            palettes.append({
                "id": palette["id"], "name": palette["name"],
                "colors": [dict(c) for c in colors],
            })

        roster_rows = await conn.fetch(
            "SELECT stand_id, row_index, col_index, row_label, seat_label, student_code, student_name"
            " FROM seat_rosters WHERE event_id = $1 AND deleted_at IS NULL"
            " ORDER BY stand_id, row_index, col_index",
            event["id"],
        )
        rosters = [dict(r) for r in roster_rows]

    return {"event": event, "stands": stands, "palettes": palettes,
            "stunts": stunts, "rosters": rosters}
