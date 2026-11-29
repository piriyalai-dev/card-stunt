"""Anti-Dump — student/designer ต้อง 403 · claim 404 · SSO login ปฏิเสธ · my-seat gate roster."""
import pytest
import pytest_asyncio

from services.auth_service import hash_password


def _auth(token):
    return {"Authorization": f"Bearer {token}"}


@pytest_asyncio.fixture
async def student(db_pool, client):
    """นักเรียน (auth_provider='local' สำหรับ test — login ได้) + student_code=10001."""
    async with db_pool.acquire() as conn:
        uid = await conn.fetchval(
            "INSERT INTO users (username, password_hash, display_name, role, student_code)"
            " VALUES ($1, $2, 'Student', 'student', '10001') RETURNING id",
            "student", hash_password("secret123"),
        )
    res = client.post("/api/v1/auth/login", json={"username": "student", "password": "secret123"})
    assert res.status_code == 200, res.text
    return {"id": uid, "token": res.json()["access_token"]}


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


# ── designer ไม่ได้อยู่ใน event_members → 403 ───────────────────────

@pytest.mark.asyncio
async def test_designer_cannot_access_other_event(client, designer, event_row):
    r = client.get(f"/api/v1/events/{event_row['id']}", headers=_auth(designer["token"]))
    assert r.status_code == 403


# ── claim ต้องหายไป (404) ──────────────────────────────────────────

@pytest.mark.asyncio
async def test_claim_endpoint_gone(client):
    r = client.post("/api/v1/public/events/sport69/claim", json={"access_code": "ABC12345"})
    assert r.status_code == 404


# ── student ไม่มีชื่อใน roster → my-seat 403 ───────────────────────

@pytest.mark.asyncio
async def test_my_seat_not_in_roster_403(client, student, admin, event_row, stand_row, db_pool):
    headers = _auth(admin["token"])
    # roster คนอื่น (student_code 99999) — student (10001) ไม่ตรง
    assert client.post(
        f"/api/v1/events/{event_row['id']}/rosters",
        json={"stand_id": stand_row["id"], "row_index": 0, "col_index": 0,
              "student_name": "นาย ก", "student_code": "99999"},
        headers=headers,
    ).status_code == 200
    # ทำให้ event "เผยแพร่แล้ว" ตรง ๆ (ไม่ต้องผ่าน publish flow ที่ต้องมี grid)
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
    # roster ผูกกับ student_code ของ student (10001)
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

    seat = client.get("/api/v1/viewer/events/sport69/my-seat", headers=_auth(student["token"]))
    assert seat.status_code == 200, seat.text
    assert seat.json()["student"]["student_code"] == "10001"
    assert seat.json()["seat_label"] == "1"


# ── SSO account login ต้องถูกปฏิเสธ ────────────────────────────────

@pytest.mark.asyncio
async def test_sso_account_cannot_password_login(client, db_pool):
    async with db_pool.acquire() as conn:
        await conn.execute(
            "INSERT INTO users (username, password_hash, display_name, role,"
            " pirivoice_user_id, student_code, auth_provider)"
            " VALUES ('sso_user', NULL, 'SSO', 'student', 999, '20001', 'pirivoice')"
        )
    r = client.post("/api/v1/auth/login", json={"username": "sso_user", "password": "whatever"})
    assert r.status_code in (401, 403)
