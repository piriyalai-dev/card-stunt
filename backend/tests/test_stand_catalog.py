"""Phase 1 — stand props + actions."""

import json

import pytest


def _h(token):
    return {"Authorization": f"Bearer {token}"}


def _create_project(client, user):
    res = client.post(
        "/api/v1/stand/projects",
        json={"name": "งานคลัง", "color_hex": "#548235"},
        headers=_h(user["token"]),
    )
    assert res.status_code == 201, res.text
    return res.json()


@pytest.mark.asyncio
async def test_props_crud_permissions_and_single_default(client, designer, staff):
    project = _create_project(client, designer)
    base = f"/api/v1/stand/projects/{project['id']}/props"

    first = client.post(
        base,
        json={
            "name": "ถุงมือขาว",
            "kind": "glove",
            "hold_type": "pair",
            "color_hex": "#FFFFFF",
            "is_default": True,
        },
        headers=_h(designer["token"]),
    )
    assert first.status_code == 201, first.text
    prop_a = first.json()
    assert prop_a["is_default"] is True

    second = client.post(
        base,
        json={"name": "พู่แดง", "kind": "pompom", "is_default": True},
        headers=_h(designer["token"]),
    )
    assert second.status_code == 201, second.text
    prop_b = second.json()

    listed = client.get(base, headers=_h(designer["token"])).json()
    defaults = [p for p in listed if p["is_default"]]
    assert [p["id"] for p in defaults] == [prop_b["id"]]

    duplicate = client.post(
        base,
        json={"name": "ถุงมือขาว", "kind": "glove"},
        headers=_h(designer["token"]),
    )
    assert duplicate.status_code == 409
    assert duplicate.json()["detail"]["code"] == "ERR-STAND-PROP-NAME-TAKEN"

    updated = client.patch(
        f"/api/v1/stand/props/{prop_a['id']}",
        json={"short": "ขาว", "order_index": 3},
        headers=_h(designer["token"]),
    )
    assert updated.status_code == 200, updated.text
    assert updated.json()["short"] == "ขาว"

    # staff เป็นสมาชิกอ่านได้ แต่เพิ่มไม่ได้
    client.post(
        f"/api/v1/stand/projects/{project['id']}/members",
        json={"user_id": staff["id"], "role": "staff"},
        headers=_h(designer["token"]),
    )
    assert client.get(base, headers=_h(staff["token"])).status_code == 200
    denied = client.post(
        base,
        json={"name": "ของสตาฟ", "kind": "other"},
        headers=_h(staff["token"]),
    )
    assert denied.status_code == 403


@pytest.mark.asyncio
async def test_actions_crud(client, designer):
    project = _create_project(client, designer)
    base = f"/api/v1/stand/projects/{project['id']}/actions"

    created = client.post(
        base,
        json={"name": "ยกมือ", "icon": "bi-hand-index", "description": "ยกมือขึ้น"},
        headers=_h(designer["token"]),
    )
    assert created.status_code == 201, created.text
    action = created.json()

    duplicate = client.post(
        base, json={"name": "ยกมือ"}, headers=_h(designer["token"])
    )
    assert duplicate.status_code == 409
    assert duplicate.json()["detail"]["code"] == "ERR-STAND-ACTION-NAME-TAKEN"

    updated = client.patch(
        f"/api/v1/stand/actions/{action['id']}",
        json={"description": "ยกมือขึ้นสูง"},
        headers=_h(designer["token"]),
    )
    assert updated.status_code == 200
    assert updated.json()["description"] == "ยกมือขึ้นสูง"

    listed = client.get(base, headers=_h(designer["token"]))
    assert listed.status_code == 200
    assert [a["id"] for a in listed.json()] == [action["id"]]


@pytest.mark.asyncio
async def test_delete_prop_in_use_with_replacement(
    client, designer, db_pool
):
    project = _create_project(client, designer)
    base = f"/api/v1/stand/projects/{project['id']}/props"

    old = client.post(
        base, json={"name": "ของเก่า", "kind": "other"}, headers=_h(designer["token"])
    ).json()
    new = client.post(
        base, json={"name": "ของใหม่", "kind": "other"}, headers=_h(designer["token"])
    ).json()

    async with db_pool.acquire() as conn:
        song_id = await conn.fetchval(
            "INSERT INTO stand.songs (project_id, code, title, kind)"
            " VALUES ($1, 'S1', 'เพลง', 'choreography') RETURNING id",
            project["id"],
        )
        frame_id = await conn.fetchval(
            "INSERT INTO stand.frames (song_id, order_index, grid_data)"
            " VALUES ($1, 0, $2::jsonb) RETURNING id",
            song_id,
            json.dumps([old["id"], None, new["id"]]),
        )

    blocked = client.delete(
        f"/api/v1/stand/props/{old['id']}", headers=_h(designer["token"])
    )
    assert blocked.status_code == 409
    assert blocked.json()["detail"]["code"] == "ERR-STAND-PROP-IN-USE"

    replaced = client.request(
        "DELETE",
        f"/api/v1/stand/props/{old['id']}",
        json={"replacement_prop_id": new["id"]},
        headers=_h(designer["token"]),
    )
    assert replaced.status_code == 200, replaced.text

    async with db_pool.acquire() as conn:
        grid = await conn.fetchval(
            "SELECT grid_data FROM stand.frames WHERE id = $1", frame_id
        )
        assert json.loads(grid) == [new["id"], None, new["id"]]

    remaining = [
        p["id"] for p in client.get(base, headers=_h(designer["token"])).json()
    ]
    assert old["id"] not in remaining
    assert new["id"] in remaining


@pytest.mark.asyncio
async def test_delete_action_in_use(client, designer, db_pool):
    project = _create_project(client, designer)
    base = f"/api/v1/stand/projects/{project['id']}/actions"

    action = client.post(
        base, json={"name": "โบกมือ"}, headers=_h(designer["token"])
    ).json()

    async with db_pool.acquire() as conn:
        song_id = await conn.fetchval(
            "INSERT INTO stand.songs (project_id, code, title, kind)"
            " VALUES ($1, 'S1', 'เพลง', 'choreography') RETURNING id",
            project["id"],
        )
        track_id = await conn.fetchval(
            "INSERT INTO stand.action_tracks (song_id, name) VALUES ($1, 'track') RETURNING id",
            song_id,
        )
        await conn.execute(
            "INSERT INTO stand.action_clips"
            " (track_id, action_id, target_type, start_ms, duration_ms)"
            " VALUES ($1, $2, 'global', 0, 500)",
            track_id,
            action["id"],
        )

    blocked = client.delete(
        f"/api/v1/stand/actions/{action['id']}", headers=_h(designer["token"])
    )
    assert blocked.status_code == 409
    assert blocked.json()["detail"]["code"] == "ERR-STAND-ACTION-IN-USE"
