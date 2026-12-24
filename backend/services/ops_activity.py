"""Collect request metadata without putting activity writes on the request path."""

import asyncio
from datetime import datetime, timedelta, timezone
import logging
from unicodedata import category
from uuid import uuid4

import asyncpg

from services.ops_activity_labels import FAMILIES, LOGIN, PAGES, ROUTES


RETENTION = timedelta(days=30)
BATCH_SIZE = 250
QUEUE_SIZE = 8192
LOGGER = logging.getLogger(__name__)
METHODS = {
    "GET": "เปิดดูข้อมูล", "HEAD": "ตรวจข้อมูล", "OPTIONS": "ตรวจการเชื่อมต่อ",
    "POST": "ส่งข้อมูล", "PUT": "บันทึกข้อมูล", "PATCH": "แก้ไขข้อมูล",
    "DELETE": "ขอลบข้อมูล",
}
INSERT = """
    INSERT INTO ops_activity_events(event_id,occurred_at,actor_id,kind,action_key,result)
    VALUES($1,$2,$3,$4,$5,$6) ON CONFLICT (event_id) DO NOTHING
"""
PRUNE = """
    WITH expired AS (
        SELECT id FROM ops_activity_events
        WHERE occurred_at < CURRENT_TIMESTAMP - INTERVAL '30 days'
        ORDER BY occurred_at, id LIMIT 20000 FOR UPDATE SKIP LOCKED
    )
    DELETE FROM ops_activity_events AS event USING expired WHERE event.id = expired.id
"""


class ActivityWriter:
    def __init__(self, dsn: str, write: bool):
        self.pool = asyncpg.create_pool(dsn, min_size=0, max_size=2, command_timeout=3)
        self.write = write
        self.queue = asyncio.Queue(maxsize=QUEUE_SIZE)
        self.dropped = 0
        self._reported = 0
        self._task: asyncio.Task | None = None

    async def start(self):
        await self.pool
        self._task = asyncio.create_task(self._run(), name="ops-activity-writer")

    def record(self, actor_id: int | None, kind: str, key: str, result: int | None) -> None:
        if not self.write:
            return
        try:
            self.queue.put_nowait((uuid4(), datetime.now(timezone.utc), actor_id, kind, key, result))
        except asyncio.QueueFull:
            self.dropped += 1

    async def _run(self):
        # Prune even when collection is off, so turning a flag off does not extend retention.
        loop = asyncio.get_running_loop()
        next_prune = 0.0
        batch = []
        while True:
            try:
                if not batch:
                    try:
                        batch.append(await asyncio.wait_for(self.queue.get(), timeout=1))
                    except TimeoutError:
                        pass
                    while len(batch) < BATCH_SIZE and not self.queue.empty():
                        batch.append(self.queue.get_nowait())
                if batch:
                    async with asyncio.timeout(4):
                        await self.pool.executemany(INSERT, batch)
                    for _ in batch:
                        self.queue.task_done()
                    batch.clear()
                if loop.time() >= next_prune:
                    next_prune = loop.time() + 30
                    async with asyncio.timeout(4):
                        await self.pool.execute(PRUNE)
                    if self.dropped != self._reported:
                        LOGGER.warning("Activity history queue dropped %d events", self.dropped - self._reported)
                        self._reported = self.dropped
            except (TimeoutError, OSError, asyncpg.PostgresError, asyncpg.InterfaceError):
                LOGGER.warning("Activity history database operation unavailable")
                await asyncio.sleep(2)

    async def stop(self):
        try:
            await asyncio.wait_for(self.queue.join(), timeout=5)
        except TimeoutError:
            LOGGER.warning("Activity history shutdown with unwritten events")
        if self._task is not None:
            self._task.cancel()
            await asyncio.gather(self._task, return_exceptions=True)
        self.pool.terminate()


def capture_request(request, status: int) -> None:
    writer = getattr(request.app.state, "ops_activity", None)
    if writer is None or not writer.write or not request.url.path.startswith("/api/"):
        return
    if request.url.path.startswith(("/api/ops/logs", "/api/v1/internal/ops/logs", "/api/v1/ops/activity")):
        return
    # Only the framework's route template is retained. Rejected paths can contain arbitrary data.
    route = getattr(request.scope.get("route"), "path", None)
    method = request.method if request.method in METHODS else "OTHER"
    key = f"{method} {route}" if route else f"{method} #"
    writer.record(getattr(request.state, "ops_actor_id", None), "api", key[:200], status)


def capture_page(request, actor_id: int | None, route: str) -> None:
    writer = getattr(request.app.state, "ops_activity", None)
    if writer is not None:
        writer.record(actor_id, "page", route if route in PAGES else "#", None)


def action_label(kind: str, key: str, result: int | None) -> str:
    if kind == "page":
        return f"เปิด{PAGES.get(key, 'หน้าอื่นของระบบ')}"
    if key == LOGIN:
        return "เข้าสู่ระบบสำเร็จ" if result is not None and result < 400 else "เข้าสู่ระบบไม่สำเร็จ"
    method, _, route = key.partition(" ")
    parts = route.strip("/").split("/")
    family = next((FAMILIES[part] for part in reversed(parts) if part in FAMILIES), None)
    verb = METHODS.get(method, "ใช้ฟังก์ชัน")
    label = ROUTES.get(key) or f"{verb} · {family or 'ระบบ'}"
    if result is not None and result >= 500:
        return f"{label} · ระบบขัดข้อง"
    if result is not None and result >= 400:
        return f"{label} · ไม่สำเร็จ"
    if result == 202:
        return f"{label} · รับคำขอแล้ว"
    return label


def parse_cursor(cursor: str | None) -> tuple[datetime | None, int | None]:
    if not cursor:
        return None, None
    raw_date, _, raw_id = cursor.partition("|")
    moment = datetime.fromisoformat(raw_date)
    identifier = int(raw_id)
    if moment.tzinfo is None or not 0 < identifier <= 2**63 - 1:
        raise ValueError("invalid activity cursor")
    return moment, identifier


def display_name(name: str | None) -> str | None:
    if not name:
        return None
    plain_text = "".join(" " if category(char) in ("Cc", "Cf") else char for char in name)
    return " ".join(plain_text.split())[:180] or None


async def history(conn, days: int, cursor: str | None) -> dict:
    before, identifier = parse_cursor(cursor)
    after = datetime.now(timezone.utc) - timedelta(days=days)
    rows = await conn.fetch(
        HISTORY_QUERY, after, before, identifier,
    )
    items = [{
        "id": str(row["id"]), "time": row["occurred_at"].isoformat(),
        "actor": display_name(row["actor_name"]), "kind": row["kind"],
        "action": action_label(row["kind"], row["action_key"], row["result"]),
        "status": row["result"],
    } for row in rows[:100]]
    next_cursor = f"{items[-1]['time']}|{items[-1]['id']}" if len(rows) > 100 else None
    return {"items": items, "next_cursor": next_cursor}


HISTORY_QUERY = """
    SELECT e.id,e.occurred_at,e.kind,e.action_key,e.result,
        NULLIF(u.display_name,'') AS actor_name
    FROM ops_activity_events e LEFT JOIN users u ON u.id=e.actor_id AND u.deleted_at IS NULL
    WHERE e.occurred_at >= $1
      AND ($2::timestamptz IS NULL OR (e.occurred_at,e.id) < ($2::timestamptz,$3::bigint))
    ORDER BY e.occurred_at DESC,e.id DESC LIMIT 101
"""


async def read_live_activity(conn, start: datetime, now: datetime, environment: str, limit: int) -> list[dict]:
    rows = await conn.fetch("""
        SELECT e.event_id, e.occurred_at, e.kind, e.action_key, e.result, u.display_name AS actor_name
        FROM ops_activity_events e
        LEFT JOIN users u ON u.id = e.actor_id AND u.deleted_at IS NULL
        WHERE e.occurred_at > $1 AND e.occurred_at <= $2
        ORDER BY e.occurred_at DESC, e.id DESC LIMIT $3
    """, start, now, limit)
    events = []
    for row in rows:
        kind = row["kind"]
        status = row["result"]
        failed = status is not None and status >= 400
        actor = display_name(row["actor_name"])
        action = action_label(kind, row["action_key"], status)
        events.append({
            "event_id": row["event_id"],
            "occurred_at": row["occurred_at"],
            "ingested_at": now,
            "environment": environment,
            "code": f"pixel.activity.{kind}",
            "level": "error" if failed else "info",
            "outcome": "reported" if kind == "page" else ("error" if failed else "success"),
            "activity_text": f"{actor} {action}" if actor else action,
        })
    return events
