"""Anti-Dump — student 403 ทุกทาง · /public/* 404 · search 403 · cross-event 403 · viewer gate."""
import pytest
import pytest_asyncio


def _auth(token):
    return {"Authorization": f"Bearer {token}"}


async def _add_member(pool, event_id, user_id, role="staff"):
    async with pool.acquire() as conn:
        await conn.execute(
            "INSERT INTO event_members (event_id, user_id, role) VALUES ($1,$2,$3)"
            " ON CONFLICT (event_id, user_id) DO NOTHING",
            event_id, user_id, role,
        )


@pytest_asyncio.fixture
async def stunt_row(admin, client, event_row, stand_row, event_with_palettes):
    """สร้าง stunt 1 ตัว (ไม่ต้องมี grid — แค่เอา id ไปยิง GET)."""
    s = client.post(
        f"/api/v1/events/{event_row['id']}/stunts",
        json={"code": "S1", "title": "ฉาก", "side": "A", "stand_id": stand_row["id"]},
        headers=_auth(admin["token"]),
    )
    assert s.status_code == 200, s.text
    return s.json()


# ── /public/* ต้องหายไป (404) ──────────────────────────────────────

@pytest.mark.asyncio
async def test_public_endpoints_gone(client):
    assert client.get("/api/v1/public/events/sport69/meta").status_code == 404
    assert client.get("/api/v1/public/events/sport69/version").status_code == 404
    assert client.get("/api/v1/public/events/sport69/live").status_code == 404
    assert client.post("/api/v1/public/events/sport69/claim", json={"access_code": "X"}).status_code == 404


# ── student ต้อง 403 ทุกทางฝั่ง admin/studio ────────────────────────

@pytest.mark.asyncio
async def test_student_cannot_list_events(client, student):
    assert client.get("/api/v1/events", headers=_auth(student["token"])).status_code == 403


@pytest.mark.asyncio
async def test_student_cannot_list_rosters(client, student, event_row):
    r = client.get(f"/api/v1/events/{event_row['id']}/rosters", headers=_auth(student["token"]))
    assert r.status_code == 403


@pytest.mark.asyncio
async def test_student_cannot_get_stunt_grid(client, student, stunt_row):
    r = client.get(f"/api/v1/stunts/{stunt_row['id']}/grid", headers=_auth(student["token"]))
    assert r.status_code == 403


@pytest.mark.asyncio
async def test_student_cannot_get_media_urls(client, student, stunt_row):
    r = client.get(f"/api/v1/stunts/{stunt_row['id']}/media-urls", headers=_auth(student["token"]))
    assert r.status_code == 403


@pytest.mark.asyncio
async def test_student_cannot_get_stand(client, student, stand_row):
    r = client.get(f"/api/v1/stands/{stand_row['id']}", headers=_auth(student["token"]))
    assert r.status_code == 403


@pytest.mark.asyncio
async def test_student_cannot_get_palette(client, student, palette_row):
    r = client.get(f"/api/v1/palettes/{palette_row['id']}", headers=_auth(student["token"]))
    assert r.status_code == 403


@pytest.mark.asyncio
async def test_student_cannot_search_pirivoice(client, student):
    r = client.get("/api/v1/pirivoice-users/search", params={"q": "ab"},
                   headers=_auth(student["token"]))
    assert r.status_code == 403


# ── designer/staff ไม่ได้อยู่ใน event_members → 403 ─────────────────

@pytest.mark.asyncio
async def test_designer_cannot_access_other_event(client, designer, event_row):
    r = client.get(f"/api/v1/events/{event_row['id']}", headers=_auth(designer["token"]))
    assert r.status_code == 403


@pytest.mark.asyncio
async def test_staff_cannot_mutate_other_event(client, staff, event_row):
    # staff ไม่ได้อยู่ใน event_members ของ event_row → แก้ roster ไม่ได้
    r = client.post(f"/api/v1/events/{event_row['id']}/rosters",
                    json={"stand_id": 1, "row_index": 0, "col_index": 0, "student_name": "X"},
                    headers=_auth(staff["token"]))
    assert r.status_code == 403


@pytest.mark.asyncio
async def test_designer_cannot_read_other_event(client, db_pool, designer, admin, event_row):
    # designer เป็น member ของ event A → อ่าน event B ต้อง 403
    other = client.post("/api/v1/events", json={"name": "อีกงาน", "slug": "other"},
                        headers=_auth(admin["token"]))
    assert other.status_code == 200, other.text
    await _add_member(db_pool, event_row["id"], designer["id"], "designer")
    # อ่าน event ของตัวเอง (member) → 200
    assert client.get(f"/api/v1/events/{event_row['id']}", headers=_auth(designer["token"])).status_code == 200
    # อ่าน event อื่น → 403
    assert client.get(f"/api/v1/events/{other.json()['id']}", headers=_auth(designer["token"])).status_code == 403


# ── student ไม่มีชื่อใน roster → my-seat 403 ───────────────────────

@pytest.mark.asyncio
async def test_my_seat_not_in_roster_403(client, student, admin, event_row, stand_row, db_pool):
    headers = _auth(admin["token"])
    assert client.post(
        f"/api/v1/events/{event_row['id']}/rosters",
        json={"stand_id": stand_row["id"], "row_index": 0, "col_index": 0,
              "student_name": "นาย ก", "student_code": "99999"},
        headers=headers,
    ).status_code == 200
    async with db_pool.acquire() as conn:
        await conn.execute(
            "UPDATE events SET public_access_enabled = TRUE, published_version = 1,"
            " status = 'active' WHERE id = $1", event_row["id"],
        )
    r = client.get("/api/v1/viewer/events/sport69/my-seat", headers=_auth(student["token"]))
    assert r.status_code == 403


# ── Viewer happy path: student เห็นเฉพาะที่นั่งตัวเอง ───────────────

@pytest.mark.asyncio
async def test_viewer_my_events_and_my_seat(client, student, admin, event_row, stand_row, db_pool):
    headers = _auth(admin["token"])
    assert client.post(
        f"/api/v1/events/{event_row['id']}/rosters",
        json={"stand_id": stand_row["id"], "row_index": 0, "col_index": 0,
              "student_name": "Student", "student_code": "10001"},
        headers=headers,
    ).status_code == 200
    async with db_pool.acquire() as conn:
        await conn.execute(
            "UPDATE events SET public_access_enabled = TRUE, published_version = 1,"
            " status = 'active' WHERE id = $1", event_row["id"],
        )

    my = client.get("/api/v1/viewer/my-events", headers=_auth(student["token"]))
    assert my.status_code == 200, my.text
    assert my.json()[0]["slug"] == "sport69"
    assert my.json()[0]["is_open"] is True

    seat = client.get("/api/v1/viewer/events/sport69/my-seat", headers=_auth(student["token"]))
    assert seat.status_code == 200, seat.text
    assert seat.json()["student"]["student_code"] == "10001"
    assert seat.json()["seat_label"] == "A"


@pytest.mark.asyncio
async def test_my_events_lists_unpublished_with_is_open_false(
    client, student, admin, event_row, stand_row,
):
    """งานที่ยังไม่เผยแพร่ต้องยัง *เห็น* ในรายการ (is_open=false) — ไม่งั้นนักเรียนจะเข้าใจผิดว่าไม่มีชื่อ."""
    headers = _auth(admin["token"])
    assert client.post(
        f"/api/v1/events/{event_row['id']}/rosters",
        json={"stand_id": stand_row["id"], "row_index": 0, "col_index": 0,
              "student_name": "Student", "student_code": "10001"},
        headers=headers,
    ).status_code == 200

    my = client.get("/api/v1/viewer/my-events", headers=_auth(student["token"]))
    assert my.status_code == 200, my.text
    row = next(r for r in my.json() if r["slug"] == "sport69")
    assert row["is_open"] is False

    # ยังเปิดโพยไม่ได้จนกว่าจะเผยแพร่
    seat = client.get("/api/v1/viewer/events/sport69/my-seat", headers=_auth(student["token"]))
    assert seat.status_code == 404
