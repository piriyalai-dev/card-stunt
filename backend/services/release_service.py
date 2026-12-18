"""Canonical snapshots for publish review and field run validation."""
import hashlib
import json
import os
from datetime import date, datetime, timezone
from decimal import Decimal
from uuid import UUID

import asyncpg

from core import media
from core.exceptions import NotFoundError, ValidationError

SNAPSHOT_SCHEMA = 1


def _json(value):
    if isinstance(value, str):
        try:
            return json.loads(value)
        except ValueError:
            return value
    return value


def _jsonable(value):
    if isinstance(value, dict):
        return {str(k): _jsonable(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_jsonable(v) for v in value]
    if isinstance(value, datetime):
        if value.tzinfo is None:
            value = value.replace(tzinfo=timezone.utc)
        return value.astimezone(timezone.utc).isoformat()
    if isinstance(value, date):
        return value.isoformat()
    if isinstance(value, UUID):
        return str(value)
    if isinstance(value, Decimal):
        return str(value)
    return value


def canonical_json(value) -> str:
    return json.dumps(
        _jsonable(value), sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False,
    )


def digest(value) -> str:
    return hashlib.sha256(canonical_json(value).encode("utf-8")).hexdigest()


def _reference_fingerprint(rel_path: str | None) -> dict | None:
    if not rel_path:
        return None
    try:
        path = media.resolve_relative(rel_path)
        stat = os.stat(path)
    except (OSError, ValidationError, ValueError):
        return {"path": rel_path, "missing": True}
    # No content digest is stored at upload time; size+mtime detect replacing the
    # fixed reference path. Revisit if replicas stop sharing one media volume.
    return {"path": rel_path, "size": stat.st_size, "mtime_ns": stat.st_mtime_ns}


def _palette_entry(side: str, palette_id, rows: dict, colors: dict) -> dict:
    row = rows.get(palette_id) if palette_id is not None else None
    if row is None:
        return {
            "side": side, "palette_id": palette_id, "available": False,
            "name": None, "description": None, "colors": [],
        }
    return {
        "side": side, "palette_id": palette_id, "available": True,
        "name": row["name"], "description": row["description"],
        "colors": colors.get(palette_id, []),
    }


async def build_snapshot(conn, event_id: int) -> dict:
    """Read the publishable content in the caller's transaction. Never writes."""
    event = await conn.fetchrow("""
        SELECT id, slug, name, description, event_date, status,
               watermark_enabled, showcase_enabled, viewer_locked, live_viewer_locked,
               viewer_access_start, viewer_access_end, palette_a_id, palette_b_id
        FROM events
        WHERE id = $1 AND deleted_at IS NULL AND project_mode = 'card_stunt'
    """, event_id)
    if event is None:
        raise NotFoundError("ไม่พบ event")

    settings = {
        "slug": event["slug"],
        "name": event["name"],
        "description": event["description"],
        "event_date": _jsonable(event["event_date"]),
        "status": event["status"],
        "watermark_enabled": bool(event["watermark_enabled"]),
        "showcase_enabled": bool(event["showcase_enabled"]),
        "viewer_locked": bool(event["viewer_locked"]),
        "live_viewer_locked": bool(event["live_viewer_locked"]),
        "viewer_access_start": _jsonable(event["viewer_access_start"]),
        "viewer_access_end": _jsonable(event["viewer_access_end"]),
        "palette_a_id": event["palette_a_id"],
        "palette_b_id": event["palette_b_id"],
    }

    stands = [{
        "id": row["id"],
        "name": row["name"],
        "rows": row["rows"],
        "cols": row["cols"],
        "sub_rows": row["sub_rows"],
        "sub_cols": row["sub_cols"],
        "seat_aspect_ratio": row["seat_aspect_ratio"],
        "row_direction": row["row_direction"],
        "col_direction": row["col_direction"],
        "row_label_style": row["row_label_style"],
        "col_label_style": row["col_label_style"],
        "row_label_prefix": row["row_label_prefix"],
        "col_label_prefix": row["col_label_prefix"],
        "blocked_seats": _json(row["blocked_seats"]),
        "zones": _json(row["zones"]),
    } for row in await conn.fetch("""
        SELECT id, name, rows, cols, sub_rows, sub_cols, seat_aspect_ratio,
               row_direction, col_direction, row_label_style, col_label_style,
               row_label_prefix, col_label_prefix, blocked_seats, zones
        FROM stands
        WHERE event_id = $1 AND deleted_at IS NULL
        ORDER BY id
    """, event_id)]

    palette_ids = [pid for pid in (event["palette_a_id"], event["palette_b_id"]) if pid is not None]
    palette_rows, palette_colors = {}, {}
    if palette_ids:
        for row in await conn.fetch("""
            SELECT id, name, description
            FROM palettes
            WHERE id = ANY($1::int[]) AND deleted_at IS NULL
              AND (event_id = $2 OR event_id IS NULL)
        """, palette_ids, event_id):
            palette_rows[row["id"]] = row
        for row in await conn.fetch("""
            SELECT palette_id, code, name_th, hex, text_color
            FROM palette_colors
            WHERE palette_id = ANY($1::int[]) AND deleted_at IS NULL
            ORDER BY palette_id, order_index, id
        """, list(palette_rows)):
            palette_colors.setdefault(row["palette_id"], []).append({
                "code": row["code"], "name_th": row["name_th"],
                "hex": row["hex"], "text_color": row["text_color"],
            })
    palettes = [
        _palette_entry("A", event["palette_a_id"], palette_rows, palette_colors),
        _palette_entry("B", event["palette_b_id"], palette_rows, palette_colors),
    ]

    scene_rows = await conn.fetch("""
        SELECT id, stand_id, side, code, title, section, notes, owner_name, order_index,
               is_main, grid_width, grid_height, grid_data,
               reference_image_path, reference_transform
        FROM stunts
        WHERE event_id = $1 AND deleted_at IS NULL
        ORDER BY order_index, id
    """, event_id)

    items = []
    for row in scene_rows:
        reference = _reference_fingerprint(row["reference_image_path"])
        scene_content = {
            "stunt_id": row["id"],
            "stand_id": row["stand_id"],
            "side": row["side"],
            "code": row["code"],
            "title": row["title"],
            "section": row["section"],
            "notes": row["notes"],
            "owner_name": row["owner_name"],
            "is_main": bool(row["is_main"]),
            "grid_width": row["grid_width"],
            "grid_height": row["grid_height"],
            "grid_data": _json(row["grid_data"]),
            "reference_image_path": row["reference_image_path"],
            "reference_transform": _json(row["reference_transform"]),
            "reference_file": reference,
        }
        items.append({
            "stunt_id": row["id"],
            "code": row["code"],
            "title": row["title"],
            "side": row["side"],
            "stand_id": row["stand_id"],
            "order_index": row["order_index"],
            "digest": digest(scene_content),
        })

    raw_queue = await conn.fetch(
        "SELECT stunt_id FROM live_queue WHERE event_id = $1 ORDER BY position, id", event_id,
    )
    if raw_queue:
        queue = [{"position": i, "stunt_id": row["stunt_id"]} for i, row in enumerate(raw_queue, 1)]
    else:
        queue = [{"position": i, "stunt_id": row["id"]} for i, row in enumerate(scene_rows, 1)]
    queue_position = {entry["stunt_id"]: entry["position"] for entry in queue}
    for item in items:
        item["queue_position"] = queue_position.get(item["stunt_id"])

    content = {
        "schema": SNAPSHOT_SCHEMA,
        "settings": settings,
        "stands": stands,
        "palettes": palettes,
        "queue": queue,
        "scenes": [{"stunt_id": item["stunt_id"], "digest": item["digest"]} for item in items],
    }
    return {
        "content_hash": digest(content),
        "items": items,
        "queue": queue,
        "settings": settings,
        "stand_ids": [stand["id"] for stand in stands],
        "stand_geometry_hash": digest(stands),
        "palette_hash": digest(palettes),
    }


def _valid_manifest(row) -> dict | None:
    if row is None:
        return None
    try:
        items = _json(row["items"])
        queue = _json(row["queue"])
        settings = _json(row["settings"])
    except (KeyError, TypeError, ValueError):
        return None
    if not isinstance(items, list) or not isinstance(queue, list) or not isinstance(settings, dict):
        return None
    for item in items:
        if (not isinstance(item, dict)
                or not isinstance(item.get("stunt_id"), int)
                or not isinstance(item.get("digest"), str)):
            return None
    return {
        "release_id": str(row["release_id"]),
        "published_version": row["published_version"],
        "content_hash": row["content_hash"],
        "items": items,
        "queue": queue,
        "settings": settings,
        "stand_geometry_hash": row["stand_geometry_hash"],
        "palette_hash": row["palette_hash"],
    }


async def ensure_release_manifest(conn, event_id: int, actor_id: int) -> UUID:
    """Create a release manifest for the current published content (legacy events).

    Used when a run starts on an event that was published before guard release
    existed. Caller holds the event lock and has validated the queue.
    """
    from uuid import uuid4

    snapshot = await build_snapshot(conn, event_id)
    scene_ids = {item["stunt_id"] for item in snapshot["items"]}
    stand_ids = set(snapshot["stand_ids"])
    if (not scene_ids or not stand_ids
            or any(item["stand_id"] not in stand_ids for item in snapshot["items"])):
        raise ValidationError("ต้องมีแสตนและฉากที่สมบูรณ์ก่อนเปิดรอบ")
    if not snapshot["queue"] or any(entry["stunt_id"] not in scene_ids for entry in snapshot["queue"]):
        raise ValidationError("ชุดคิวมีฉากที่เผยแพร่ไม่ได้")
    published_version = await conn.fetchval(
        "SELECT published_version FROM events WHERE id=$1", event_id,
    )
    if not published_version:
        raise ValidationError("ยังไม่มีฉบับที่เผยแพร่")
    release_id = uuid4()
    await conn.execute("""
        INSERT INTO release_manifests (
            release_id, event_id, published_version, content_hash, items, queue,
            settings, stand_geometry_hash, palette_hash, created_by
        ) VALUES ($1,$2,$3,$4,$5::jsonb,$6::jsonb,$7::jsonb,$8,$9,$10)
    """, release_id, event_id, published_version, snapshot["content_hash"],
        json.dumps(snapshot["items"], ensure_ascii=False),
        json.dumps(snapshot["queue"], ensure_ascii=False),
        json.dumps(snapshot["settings"], ensure_ascii=False),
        snapshot["stand_geometry_hash"], snapshot["palette_hash"], actor_id)
    await conn.execute(
        "UPDATE events SET field_release_id=$2, updated_at=now() WHERE id=$1",
        event_id, release_id,
    )
    return release_id


async def matches_release(
    conn: asyncpg.Connection, event_id: int, release_id: UUID, published_version: int,
) -> bool:
    """Caller holds the event lock. A fresh queue revision alone cannot attest a release."""
    manifest = _valid_manifest(await conn.fetchrow("""
        SELECT release_id, published_version, content_hash, items, queue, settings,
               stand_geometry_hash, palette_hash
        FROM release_manifests
        WHERE event_id=$1 AND release_id=$2 AND published_version=$3
    """, event_id, release_id, published_version))
    if manifest is None:
        return False
    current = await build_snapshot(conn, event_id)
    return all(manifest[key] == current[key] for key in (
        "content_hash", "items", "queue", "settings", "stand_geometry_hash", "palette_hash",
    ))


async def latest_manifest(conn, event_id: int) -> dict | None:
    row = await conn.fetchrow("""
        SELECT release_id, published_version, content_hash, items, queue, settings,
               stand_geometry_hash, palette_hash
        FROM release_manifests
        WHERE event_id = $1
        ORDER BY published_version DESC, created_at DESC, release_id DESC
        LIMIT 1
    """, event_id)
    return _valid_manifest(row)


def _diff(kind: str, item: dict | None = None) -> dict:
    return {
        "kind": kind,
        "stunt_id": item.get("stunt_id") if item else None,
        "code": item.get("code") if item else None,
        "title": item.get("title") if item else None,
    }


def compare_manifest(baseline: dict | None, current: dict) -> tuple[bool, list[dict]]:
    if baseline is None:
        return False, []
    base_items = baseline["items"]
    cur_items = current["items"]
    base_map = {item["stunt_id"]: item for item in base_items}
    cur_map = {item["stunt_id"]: item for item in cur_items}
    out = []

    for item in cur_items:
        if item["stunt_id"] not in base_map:
            out.append(_diff("scene_added", item))
    for item in base_items:
        if item["stunt_id"] not in cur_map:
            out.append(_diff("scene_removed", item))
    for item in cur_items:
        prior = base_map.get(item["stunt_id"])
        if prior is not None and prior["digest"] != item["digest"]:
            out.append(_diff("scene_changed", item))

    common_cur = [item["stunt_id"] for item in cur_items if item["stunt_id"] in base_map]
    common_base = [item["stunt_id"] for item in base_items if item["stunt_id"] in cur_map]
    if common_cur != common_base:
        out.append(_diff("scene_reordered"))
    if canonical_json(baseline["queue"]) != canonical_json(current["queue"]):
        out.append(_diff("queue_changed"))
    if baseline["stand_geometry_hash"] != current["stand_geometry_hash"]:
        out.append(_diff("stands_changed"))
    if baseline["palette_hash"] != current["palette_hash"]:
        out.append(_diff("palettes_changed"))
    if canonical_json(baseline["settings"]) != canonical_json(current["settings"]):
        out.append(_diff("settings_changed"))
    return True, out


def review_revision(*, content_hash: str, field_state: str, field_revision: int,
                    queue_revision: int, published_version: int, event_version: int,
                    release_id: str | None = None) -> str:
    """Server-issued value that changes with content and field-control state."""
    return digest({
        "schema": SNAPSHOT_SCHEMA,
        "content_hash": content_hash,
        "field_state": field_state,
        "field_revision": field_revision,
        "queue_revision": queue_revision,
        "published_version": published_version,
        "event_version": event_version,
        "release_id": release_id,
    })
