"""Phase 1 — stand projects/members/lifecycle."""

import pytest


def _h(token):
    return {"Authorization": f"Bearer {token}"}


def _create(client, user, **overrides):
    payload = {
        "name": "งานแสตนกีฬาสี",
        "house_name": "แดง",
        "color_hex": "#B91C1C",
        "academic_year": "2569",
    }
    payload.update(overrides)
    return client.post(
        "/api/v1/stand/projects", json=payload, headers=_h(user["token"])
    )


@pytest.mark.asyncio
async def test_create_project_creator_becomes_head(client, designer):
    res = _create(client, designer)
    assert res.status_code == 201, res.text
    project = res.json()
    assert project["lifecycle"] == "preparation"
    assert project["my_role"] == "head"
    assert project["song_count"] == 0
    assert project["frame_count"] == 0

    members = client.get(
        f"/api/v1/stand/projects/{project['id']}/members",
        headers=_h(designer["token"]),
    )
    assert members.status_code == 200, members.text
    rows = members.json()
    assert len(rows) == 1
    assert rows[0]["user_id"] == designer["id"]
    assert rows[0]["role"] == "head"


@pytest.mark.asyncio
async def test_project_list_scoped_to_membership(client, designer, staff, admin):
    project = _create(client, designer).json()

    staff_list = client.get(
        "/api/v1/stand/projects", headers=_h(staff["token"])
    )
    assert staff_list.status_code == 200
    assert staff_list.json() == []

    admin_list = client.get(
        "/api/v1/stand/projects", headers=_h(admin["token"])
    )
    assert admin_list.status_code == 200
    assert [p["id"] for p in admin_list.json()] == [project["id"]]


@pytest.mark.asyncio
async def test_get_project_requires_membership(client, designer, staff):
    project = _create(client, designer).json()

    denied = client.get(
        f"/api/v1/stand/projects/{project['id']}",
        headers=_h(staff["token"]),
    )
    assert denied.status_code == 403
    assert denied.json()["detail"]["code"] == "ERR-STAND-FORBIDDEN"

    allowed = client.get(
        f"/api/v1/stand/projects/{project['id']}",
        headers=_h(designer["token"]),
    )
    assert allowed.status_code == 200


@pytest.mark.asyncio
async def test_student_cannot_create_project(client, student):
    res = _create(client, student)
    assert res.status_code == 403
    assert res.json()["detail"]["code"] == "ERR-STAND-FORBIDDEN"


@pytest.mark.asyncio
async def test_update_project_permissions(client, designer, staff):
    project = _create(client, designer).json()

    added = client.post(
        f"/api/v1/stand/projects/{project['id']}/members",
        json={"user_id": staff["id"], "role": "staff"},
        headers=_h(designer["token"]),
    )
    assert added.status_code == 201, added.text

    # staff อ่านได้ (STAND_VIEW) แต่แก้ไม่ได้ (ไม่มี STAND_ADMIN)
    assert (
        client.get(
            f"/api/v1/stand/projects/{project['id']}",
            headers=_h(staff["token"]),
        ).status_code
        == 200
    )
    denied = client.patch(
        f"/api/v1/stand/projects/{project['id']}",
        json={"name": "เปลี่ยนชื่อ"},
        headers=_h(staff["token"]),
    )
    assert denied.status_code == 403

    updated = client.patch(
        f"/api/v1/stand/projects/{project['id']}",
        json={"name": "ชื่อใหม่", "watermark_enabled": False},
        headers=_h(designer["token"]),
    )
    assert updated.status_code == 200, updated.text
    assert updated.json()["name"] == "ชื่อใหม่"
    assert updated.json()["watermark_enabled"] is False


@pytest.mark.asyncio
async def test_lifecycle_transitions(client, designer):
    project = _create(client, designer).json()
    url = f"/api/v1/stand/projects/{project['id']}"

    def patch(value):
        return client.patch(
            url, json={"lifecycle": value}, headers=_h(designer["token"])
        )

    assert patch("rehearsal").status_code == 200
    invalid = patch("showcase")
    assert invalid.status_code == 422
    assert invalid.json()["detail"]["code"] == "ERR-STAND-LIFECYCLE-TRANSITION"

    assert patch("lockdown").status_code == 200
    assert patch("rehearsal").status_code == 200
    assert patch("lockdown").status_code == 200
    assert patch("showcase").status_code == 200
    assert patch("rehearsal").status_code == 200

    # preparation → lockdown ข้ามขั้นไม่ได้
    project2 = _create(client, designer).json()
    res = client.patch(
        f"/api/v1/stand/projects/{project2['id']}",
        json={"lifecycle": "lockdown"},
        headers=_h(designer["token"]),
    )
    assert res.status_code == 422


@pytest.mark.asyncio
async def test_members_crud_and_last_head_guard(client, designer, staff, admin):
    project = _create(client, designer).json()
    base = f"/api/v1/stand/projects/{project['id']}/members"

    added = client.post(
        base,
        json={"user_id": staff["id"], "role": "staff"},
        headers=_h(designer["token"]),
    )
    assert added.status_code == 201, added.text
    assert added.json()["role"] == "staff"
    assert added.json()["display_name"] == "Staff"

    duplicate = client.post(
        base,
        json={"user_id": staff["id"], "role": "designer"},
        headers=_h(designer["token"]),
    )
    assert duplicate.status_code == 409
    assert duplicate.json()["detail"]["code"] == "ERR-STAND-MEMBER-EXISTS"

    changed = client.patch(
        f"{base}/{staff['id']}",
        json={"role": "designer"},
        headers=_h(designer["token"]),
    )
    assert changed.status_code == 200
    assert changed.json()["role"] == "designer"

    removed = client.delete(f"{base}/{staff['id']}", headers=_h(designer["token"]))
    assert removed.status_code == 200
    assert len(client.get(base, headers=_h(designer["token"])).json()) == 1

    last_head = client.delete(f"{base}/{designer['id']}", headers=_h(designer["token"]))
    assert last_head.status_code == 409
    assert last_head.json()["detail"]["code"] == "ERR-STAND-LAST-HEAD"

    demote = client.patch(
        f"{base}/{designer['id']}",
        json={"role": "staff"},
        headers=_h(designer["token"]),
    )
    assert demote.status_code == 409

    # system admin bypass membership
    admin_get = client.get(base, headers=_h(admin["token"]))
    assert admin_get.status_code == 200


@pytest.mark.asyncio
async def test_slug_generation_and_duplicate(client, designer):
    first = _create(client, designer, slug="stand-annual")
    assert first.status_code == 201, first.text

    duplicate = _create(client, designer, slug="stand-annual")
    assert duplicate.status_code == 409
    assert duplicate.json()["detail"]["code"] == "ERR-STAND-PROJECT-SLUG-TAKEN"

    thai = _create(client, designer, name="งานกีฬาสี 69")
    assert thai.status_code == 201, thai.text
    slug = thai.json()["slug"]
    assert slug and slug[0].isalnum() and slug == slug.lower()


@pytest.mark.asyncio
async def test_soft_delete_project(client, designer):
    project = _create(client, designer).json()
    url = f"/api/v1/stand/projects/{project['id']}"

    deleted = client.delete(url, headers=_h(designer["token"]))
    assert deleted.status_code == 200

    assert client.get(url, headers=_h(designer["token"])).status_code == 404
    assert client.get(
        "/api/v1/stand/projects", headers=_h(designer["token"])
    ).json() == []
