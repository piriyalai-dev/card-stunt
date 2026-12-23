"""Viewer — my-seat ETag/304 + pirivoice_user_id matching."""
import pytest


def _auth(token):
    return {"Authorization": f"Bearer {token}"}


async def _publish(client, admin, event_row, db_pool):
    async with db_pool.acquire() as conn:
        await conn.execute(
            "UPDATE events SET public_access_enabled = TRUE, published_version = 1,"
            " status = 'active' WHERE id = $1", event_row["id"],
        )


@pytest.mark.asyncio
async def test_my_seat_etag_304(client, student, admin, event_row, stand_row, db_pool):
    assert client.post(
        f"/api/v1/events/{event_row['id']}/rosters",
        json={"stand_id": stand_row["id"], "row_index": 0, "col_index": 0,
              "student_name": "Student", "student_code": "10001"},
        headers=_auth(admin["token"]),
    ).status_code == 200
    await _publish(client, admin, event_row, db_pool)

    r1 = client.get("/api/v1/viewer/events/sport69/my-seat", headers=_auth(student["token"]))
    assert r1.status_code == 200, r1.text
    etag = r1.headers["ETag"]
    assert etag == f'W/"sport69-v1-u{student["id"]}-s{stand_row["id"]}-0-0"'

    r2 = client.get("/api/v1/viewer/events/sport69/my-seat",
                    headers={**_auth(student["token"]), "If-None-Match": etag})
    assert r2.status_code == 304


@pytest.mark.asyncio
async def test_my_seat_matches_pirivoice_user_id(client, event_row, stand_row, db_pool):
    # user มี pirivoice_user_id=555001 · student_code ต่างจาก roster ⇒ ต้อง match ผ่าน pirivoice_user_id
    async with db_pool.acquire() as conn:
        uid = await conn.fetchval(
            "INSERT INTO users (username, display_name, role, pirivoice_user_id, student_code)"
            " VALUES ('pvstudent','S','student', 555001, 'DIFFCODE') RETURNING id",
        )
    token = client.post("/api/v1/auth/test-session", json={"user_id": uid}).json()["access_token"]

    async with db_pool.acquire() as conn:
        await conn.execute(
            "INSERT INTO seat_rosters (event_id, stand_id, row_index, col_index, row_label, seat_label,"
            " student_code, student_name, pirivoice_user_id)"
            " VALUES ($1,$2,0,0,'A','1','OTHER','X', 555001)",
            event_row["id"], stand_row["id"],
        )
        await conn.execute(
            "UPDATE events SET public_access_enabled = TRUE, published_version = 1,"
            " status = 'active' WHERE id = $1", event_row["id"],
        )

    r = client.get("/api/v1/viewer/events/sport69/my-seat", headers=_auth(token))
    assert r.status_code == 200, r.text
    assert r.json()["student"]["student_code"] == "OTHER"


@pytest.mark.asyncio
async def test_code_card_served_rendered_and_cache_are_distinct(
    client, student, admin, event_row, stand_row, db_pool, monkeypatch,
):
    from core.config import settings

    monkeypatch.setattr(settings, "OPS_LOGS_DELEGATION_SECRET", "synthetic-test-viewer-samples")
    monkeypatch.setattr(settings, "OPS_LOGS_ENVIRONMENT", "development")
    seeded = client.post(
        f"/api/v1/events/{event_row['id']}/rosters",
        json={"stand_id": stand_row["id"], "row_index": 0, "col_index": 0,
              "student_name": "Synthetic private pupil", "student_code": "10001"},
        headers=_auth(admin["token"]),
    )
    assert seeded.status_code == 200
    await _publish(client, admin, event_row, db_pool)
    headers = _auth(student["token"])
    seat = client.get("/api/v1/viewer/events/sport69/my-seat", headers=headers)
    assert seat.status_code == 200 and seat.headers["X-Pixel-Ops-Render"] == "1"
    cached = client.get("/api/v1/viewer/events/sport69/my-seat",
                        headers={**headers, "If-None-Match": seat.headers["ETag"]})
    assert cached.status_code == 304
    render = client.post("/api/v1/viewer/ops-card-rendered", headers=headers)
    assert render.status_code == 204
    samples = await db_pool.fetch("SELECT code, request_id::text AS trace FROM ops_viewer_samples ORDER BY code")
    assert [(row["code"], row["trace"]) for row in samples] == [
        ("pixel.card.rendered", render.headers["X-Trace-Id"]),
        ("pixel.card.served", seat.headers["X-Trace-Id"]),
    ]
    assert await db_pool.fetchval("SELECT count(*) FROM checkin_events") == 0
