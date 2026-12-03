"""Phase 1 — stand layouts + zones."""

import json

import pytest


def _h(token):
    return {"Authorization": f"Bearer {token}"}


def _create_project(client, user):
    res = client.post(
        "/api/v1/stand/projects",
        json={"name": "งานผัง", "color_hex": "#548235"},
        headers=_h(user["token"]),
    )
    assert res.status_code == 201, res.text
    return res.json()


def _create_layout(client, user, project_id, **overrides):
    payload = {"name": "ผังหลัก", "rows": 10, "cols": 15}
    payload.update(overrides)
    return client.post(
        f"/api/v1/stand/projects/{project_id}/layouts",
        json=payload,
        headers=_h(user["token"]),
    )


@pytest.mark.asyncio
async def test_layout_crud_defaults_and_permissions(client, designer, staff):
    project = _create_project(client, designer)

    created = _create_layout(client, designer, project["id"])
    assert created.status_code == 201, created.text
    layout = created.json()
    assert layout["row_label_style"] == "numeric"
    assert layout["col_label_style"] == "alpha"
    assert layout["row_direction"] == "bottom_to_top"
    assert layout["col_direction"] == "left_to_right"
    assert layout["blocked_seats"] == []

    listed = client.get(
        f"/api/v1/stand/projects/{project['id']}/layouts",
        headers=_h(designer["token"]),
    )
    assert listed.status_code == 200
    assert [row["id"] for row in listed.json()] == [layout["id"]]

    # ไม่ใช่สมาชิก → 403
    denied = client.get(
        f"/api/v1/stand/layouts/{layout['id']}", headers=_h(staff["token"])
    )
    assert denied.status_code == 403

    updated = client.patch(
        f"/api/v1/stand/layouts/{layout['id']}",
        json={"name": "ผังใหม่", "row_label_prefix": "R"},
        headers=_h(designer["token"]),
    )
    assert updated.status_code == 200, updated.text
    assert updated.json()["name"] == "ผังใหม่"
    assert updated.json()["row_label_prefix"] == "R"


@pytest.mark.asyncio
async def test_blocked_seats_validation_and_resize_guard(client, designer):
    project = _create_project(client, designer)
    layout = _create_layout(client, designer, project["id"]).json()
    url = f"/api/v1/stand/layouts/{layout['id']}"

    blocked = client.patch(
        f"{url}/blocked-seats",
        json={"seats": [{"row": 9, "col": 14}]},
        headers=_h(designer["token"]),
    )
    assert blocked.status_code == 200, blocked.text
    assert blocked.json()["blocked_seats"] == [{"row": 9, "col": 14}]

    out_of_bounds = client.patch(
        f"{url}/blocked-seats",
        json={"seats": [{"row": 10, "col": 0}]},
        headers=_h(designer["token"]),
    )
    assert out_of_bounds.status_code == 422
    assert (
        out_of_bounds.json()["detail"]["code"] == "ERR-STAND-LAYOUT-INVALID"
    )

    too_small = client.post(
        f"{url}/resize",
        json={"rows": 5, "cols": 5},
        headers=_h(designer["token"]),
    )
    assert too_small.status_code == 409
    assert too_small.json()["detail"]["code"] == "ERR-STAND-LAYOUT-RESIZE"

    bigger = client.post(
        f"{url}/resize",
        json={"rows": 12, "cols": 20},
        headers=_h(designer["token"]),
    )
    assert bigger.status_code == 200, bigger.text
    assert bigger.json()["rows"] == 12
    assert bigger.json()["cols"] == 20


@pytest.mark.asyncio
async def test_zones_crud_and_validation(client, designer, db_pool):
    project = _create_project(client, designer)
    layout = _create_layout(client, designer, project["id"], rows=5, cols=5).json()
    base = f"/api/v1/stand/layouts/{layout['id']}/zones"

    created = client.post(
        base,
        json={"name": "โซนหน้า", "cells": [{"row": 0, "col": 0}, {"row": 0, "col": 1}]},
        headers=_h(designer["token"]),
    )
    assert created.status_code == 201, created.text
    zone = created.json()

    duplicate = client.post(
        base,
        json={"name": "โซนหน้า", "cells": []},
        headers=_h(designer["token"]),
    )
    assert duplicate.status_code == 409
    assert duplicate.json()["detail"]["code"] == "ERR-STAND-ZONE-NAME-TAKEN"

    outside = client.post(
        base,
        json={"name": "โซนนอก", "cells": [{"row": 5, "col": 0}]},
        headers=_h(designer["token"]),
    )
    assert outside.status_code == 422
    assert outside.json()["detail"]["code"] == "ERR-STAND-ZONE-INVALID"

    duplicate_cell = client.post(
        base,
        json={"name": "โซนซ้ำ", "cells": [{"row": 1, "col": 1}, {"row": 1, "col": 1}]},
        headers=_h(designer["token"]),
    )
    assert duplicate_cell.status_code == 422

    # โซนทับที่นั่งบล็อกไม่ได้
    client.patch(
        f"/api/v1/stand/layouts/{layout['id']}/blocked-seats",
        json={"seats": [{"row": 2, "col": 2}]},
        headers=_h(designer["token"]),
    )
    over_blocked = client.post(
        base,
        json={"name": "โซนทับ", "cells": [{"row": 2, "col": 2}]},
        headers=_h(designer["token"]),
    )
    assert over_blocked.status_code == 422
    assert over_blocked.json()["detail"]["code"] == "ERR-STAND-ZONE-INVALID"

    updated = client.patch(
        f"/api/v1/stand/zones/{zone['id']}",
        json={"name": "โซนหน้าใหม่", "color_hex": "#60A5FA"},
        headers=_h(designer["token"]),
    )
    assert updated.status_code == 200, updated.text
    assert updated.json()["name"] == "โซนหน้าใหม่"
    assert updated.json()["color_hex"] == "#60A5FA"

    # ลบโซนที่ถูกอ้างใน clip → 409
    async with db_pool.acquire() as conn:
        action_id = await conn.fetchval(
            "INSERT INTO stand.actions (project_id, name) VALUES ($1, 'ท่า') RETURNING id",
            project["id"],
        )
        song_id = await conn.fetchval(
            "INSERT INTO stand.songs (project_id, layout_id, code, title)"
            " VALUES ($1, $2, 'S1', 'เพลง') RETURNING id",
            project["id"],
            layout["id"],
        )
        track_id = await conn.fetchval(
            "INSERT INTO stand.action_tracks (song_id, name) VALUES ($1, 'track') RETURNING id",
            song_id,
        )
        await conn.execute(
            "INSERT INTO stand.action_clips"
            " (track_id, action_id, target_type, target, start_ms, duration_ms)"
            " VALUES ($1, $2, 'zone', $3::jsonb, 0, 1000)",
            track_id,
            action_id,
            json.dumps({"zone_id": zone["id"]}),
        )

    in_use = client.delete(
        f"/api/v1/stand/zones/{zone['id']}", headers=_h(designer["token"])
    )
    assert in_use.status_code == 409
    assert in_use.json()["detail"]["code"] == "ERR-STAND-ZONE-IN-USE"


@pytest.mark.asyncio
async def test_delete_layout_guard(client, designer, db_pool):
    project = _create_project(client, designer)
    layout = _create_layout(client, designer, project["id"]).json()

    async with db_pool.acquire() as conn:
        await conn.execute(
            "INSERT INTO stand.songs (project_id, layout_id, code, title)"
            " VALUES ($1, $2, 'S1', 'เพลง')",
            project["id"],
            layout["id"],
        )

    blocked = client.delete(
        f"/api/v1/stand/layouts/{layout['id']}", headers=_h(designer["token"])
    )
    assert blocked.status_code == 409
    assert blocked.json()["detail"]["code"] == "ERR-STAND-LAYOUT-IN-USE"

    async with db_pool.acquire() as conn:
        await conn.execute("DELETE FROM stand.songs WHERE layout_id = $1", layout["id"])

    deleted = client.delete(
        f"/api/v1/stand/layouts/{layout['id']}", headers=_h(designer["token"])
    )
    assert deleted.status_code == 200
    assert (
        client.get(
            f"/api/v1/stand/layouts/{layout['id']}",
            headers=_h(designer["token"]),
        ).status_code
        == 404
    )
