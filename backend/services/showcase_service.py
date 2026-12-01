"""
🎞️ Showcase — แกลเลอรี/แอนิเมชันรวมหลังจบงาน (Phase 5.3)

เปิดให้ดูได้โดยไม่ต้องมีชื่อใน roster (แต่ยังต้องล็อกอิน) เมื่อผู้ดูแลเปิด
`sections` ที่ status='published' · เฟรมใช้ผังมุมกรรมการ (ไม่ mirror) เพราะเป็นการชมย้อนหลัง
⚠️ kill switch (`viewer_locked`) ยังมีผลเสมอ — ปิดได้ทุกเมื่อ
"""
import asyncpg

from core.exceptions import ForbiddenError, NotFoundError
from core.logger import AuditLogger
from services import timeline_service


async def get_showcase(pool: asyncpg.Pool, user_id: int, slug: str) -> dict:
    async with pool.acquire() as conn:
        ev = await conn.fetchrow(
            "SELECT * FROM events WHERE slug = $1 AND deleted_at IS NULL", slug,
        )
        if not ev:
            raise NotFoundError("ไม่พบ event")
        if ev["project_mode"] != "cheering_stand":
            raise NotFoundError("งานนี้ไม่ใช่โหมดแสตนเชียร์")
        if ev["viewer_locked"]:
            await AuditLogger("viewer").log(
                conn, "VIEW_DENIED", str(user_id), "web",
                user_id=user_id, entity_type="event", entity_id=str(ev["id"]),
                status="error", error_detail="VIEWER_LOCKED",
            )
            raise ForbiddenError("VIEWER_LOCKED")
        if not ev["showcase_enabled"]:
            raise ForbiddenError("SHOWCASE_CLOSED")
        if ev["published_version"] <= 0:
            raise ForbiddenError("NOT_PUBLISHED")

        props = [
            dict(r) for r in await conn.fetch(
                "SELECT id, name, short, color_hex, icon, kind, order_index FROM props"
                " WHERE event_id = $1 AND deleted_at IS NULL ORDER BY order_index, id", ev["id"],
            )
        ]

        sections = []
        for s in await conn.fetch(
            "SELECT id FROM sections WHERE event_id = $1 AND status = 'published'"
            " AND deleted_at IS NULL ORDER BY order_index, id", ev["id"],
        ):
            ctx = await timeline_service._section_ctx(conn, s["id"])
            compiled = await timeline_service.compile_section(conn, ctx)
            sections.append({
                "id": ctx["id"], "code": ctx["code"], "title": ctx["title"], "kind": ctx["kind"],
                "bpm": ctx["bpm"], "default_beats": ctx["default_beats"],
                "slot_mode": ctx["slot_mode"], "rows": ctx["rows"], "cols": ctx["cols"],
                "frames": [
                    {
                        "id": f["id"], "name": f["name"], "code": f["code"], "cue": f["cue"],
                        "beats": f["beats"], "start_ms": f["start_ms"], "duration_ms": f["duration_ms"],
                        "grid_data": f["grid_data"], "grid_l": f["grid_l"], "grid_r": f["grid_r"],
                        "lyric_line": f["lyric_line"], "lyric_highlight": f["lyric_highlight"],
                    }
                    for f in compiled["timed_frames"]
                ],
                "lyrics": compiled["lyrics"],
            })

        await AuditLogger("viewer").log(
            conn, "VIEW_SHOWCASE", str(user_id), "web",
            user_id=user_id, entity_type="event", entity_id=str(ev["id"]),
        )

        return {
            "slug": ev["slug"], "name": ev["name"],
            "event_date": ev["event_date"].isoformat() if ev["event_date"] else None,
            "published_version": ev["published_version"],
            "watermark": {"enabled": bool(ev["watermark_enabled"])},
            "props": props,
            "sections": sections,
        }
