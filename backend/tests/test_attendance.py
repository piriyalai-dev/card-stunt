import asyncio
from datetime import datetime, timedelta
from io import BytesIO
from zoneinfo import ZoneInfo

import pytest
from openpyxl import load_workbook

from core import presence
from core.config import settings
from core.exceptions import ConflictError
from services import attendance_service
from tests.test_viewer import _publish


def auth(user):
    return {"Authorization": f"Bearer {user['token']}"}


@pytest.mark.asyncio
async def test_attendance_round_boundaries_and_verified_network(
    monkeypatch, client, db_pool, admin, student, event_row, stand_row,
):
    monkeypatch.setattr(settings, "PRESENCE_ENABLED", True)
    event_id, slug = event_row["id"], event_row["slug"]
    rounds = f"/api/v1/events/{event_id}/attendance/rounds"
    viewer = f"/api/v1/viewer/events/{slug}"
    admin_headers, student_headers = auth(admin), auth(student)
    assigned = []
    for col, code, name in [(0, student["student_code"], "มาแล้ว"), (1, "089901", "=1+1")]:
        response = client.post(
            f"/api/v1/events/{event_id}/rosters", headers=admin_headers,
            json={
                "stand_id": stand_row["id"], "row_index": 0, "col_index": col,
                "student_name": name, "student_code": code,
            },
        )
        assert response.status_code == 200, response.text
        assigned.append(response.json()["id"])
    roster_id, missing_id = assigned

    await _publish(client, admin, event_row, db_pool)
    session = await presence.open_session(
        event_id=event_id, slug=slug, user_id=student["id"], identity=f"sc:{student['student_code']}",
    )

    async def make_pong():
        probe = await presence.issue_probe(session["sid"], 20000, force=True)
        assert probe and probe.get("n")
        return {
            "sid": session["sid"], "ptoken": session["ptoken"], "n": probe["n"],
            "visibility": "hidden", "mode": "focus", "cache_ok": True,
        }

    assert client.get(f"{viewer}/my-seat", headers=student_headers).status_code == 200
    assert client.post(f"{viewer}/presence/pong", json=await make_pong()).status_code == 204
    assert await db_pool.fetchval("SELECT count(*) FROM attendance_members") == 0
    assert client.post(rounds, headers=student_headers).status_code == 403

    started = client.post(rounds, headers=admin_headers)
    assert started.status_code == 201, started.text
    round_id = started.json()["id"]
    url = f"{rounds}/{round_id}"
    network = f"{url}/members/{roster_id}/network"
    assert client.post(rounds, headers=admin_headers).status_code == 409
    assert client.get(url, headers=student_headers).status_code == 403
    assert client.get(network, headers=student_headers).status_code == 403
    assert client.get(f"{url}/export", headers=student_headers).status_code == 403

    opened = client.get(url, headers=admin_headers).json()
    assert opened["stands"][0]["name"] == stand_row["name"]
    assert all(member["first_seen_at"] is None for member in opened["members"])
    assert all(member["round_network"] is None for member in opened["members"])
    readiness = client.get(f"/api/v1/events/{event_id}/readiness", headers=admin_headers).json()
    assert {seat["roster_id"] for seat in readiness["stands"][0]["seats"]} == set(assigned)

    # The same authenticated Viewer can check in via HTTP even without a successful probe.
    seat = client.get(f"{viewer}/my-seat", headers=student_headers)
    assert seat.status_code == 200, seat.text
    first_seen = await db_pool.fetchval("""
        SELECT first_seen_at FROM attendance_members WHERE round_id = $1 AND roster_id = $2
    """, round_id, roster_id)
    assert first_seen >= datetime.fromisoformat(started.json()["started_at"])
    assert client.get(network, headers=admin_headers).json()["sample_count"] == 0

    # A failed or replayed probe cannot write history. A successful probe is saved once.
    valid = await make_pong()
    assert client.post(f"{viewer}/presence/pong", json={**valid, "n": "wrong-nonce"}).status_code == 409
    assert client.post(f"{viewer}/presence/pong", json=valid).status_code == 204
    assert client.post(f"{viewer}/presence/pong", json=valid).status_code == 409
    assert await db_pool.fetchval("""
        SELECT count(*) FROM attendance_network_samples WHERE round_id = $1 AND roster_id = $2
    """, round_id, roster_id) == 1
    history = client.get(network, headers=admin_headers).json()
    assert history["sample_count"] == 1
    assert history["avg_rtt_ms"] == history["items"][0]["rtt_ms"]
    assert history["items"][0]["visibility"] == "hidden"
    assert history["items"][0]["cache_ok"] is True

    await db_pool.execute("""
        UPDATE attendance_network_samples SET srtt_ms = $2
        WHERE round_id = $1 AND deleted_at IS NULL
    """, round_id, settings.PRESENCE_RTT_WARN_MS + 1)
    history = client.get(network, headers=admin_headers).json()

    stopped = client.post(f"{url}/stop", headers=admin_headers)
    assert stopped.status_code == 200 and stopped.json()["ended_at"]
    assert client.post(f"{url}/stop", headers=admin_headers).json() == stopped.json()
    await db_pool.execute("UPDATE seat_rosters SET student_name = 'ชื่อใหม่' WHERE id = $1", roster_id)
    await db_pool.execute("UPDATE stands SET name = 'ผังใหม่' WHERE id = $1", stand_row["id"])
    assert client.post(f"{viewer}/presence/pong", json=await make_pong()).status_code == 204
    assert client.get(f"{viewer}/version", headers=student_headers).status_code == 200

    historical = client.get(url, headers=admin_headers).json()
    assert historical["stands"][0]["name"] == stand_row["name"]
    by_id = {member["roster_id"]: member for member in historical["members"]}
    assert by_id[roster_id]["student_name"] == "มาแล้ว"
    assert datetime.fromisoformat(by_id[roster_id]["first_seen_at"]) == first_seen
    assert by_id[roster_id]["last_seen_at"] == history["items"][0]["observed_at"]
    assert by_id[missing_id]["first_seen_at"] is None
    assert by_id[roster_id]["round_network"] == "degraded"
    assert by_id[missing_id]["round_network"] is None
    assert client.get(network, headers=admin_headers).json() == history

    report = client.get(f"{url}/export", headers=admin_headers)
    assert report.status_code == 200, report.text
    assert report.headers["content-disposition"].endswith(f'round-{round_id}.xlsx"')
    assert "spreadsheetml" in report.headers["content-type"]
    with BytesIO(report.content) as buffer:
        book = load_workbook(buffer)
        assert book.sheetnames == ["สรุปรอบ", "รายชื่อนักเรียน"]
        summary = book["สรุปรอบ"]
        assert tuple(cell.value for cell in summary[8]) == ("รวม", 2, 1, 1)
        rows = book["รายชื่อนักเรียน"]
        assert rows["D2"].value == "มาแล้ว"
        assert abs(rows["F2"].value - first_seen.astimezone(ZoneInfo("Asia/Bangkok")).replace(tzinfo=None)) < timedelta(milliseconds=1)
        assert rows["H2"].value == 1 and rows["J2"].value == history["avg_rtt_ms"]
        assert rows["C3"].value == "089901" and rows["D3"].value == "=1+1"
        assert rows["D3"].data_type == "s"
        assert rows["H3"].value == 0 and rows["J3"].value is None
        book.close()

    second = client.post(rounds, headers=admin_headers).json()
    assert second["id"] != round_id
    # A previously timestamped observation must never be picked up by a later round.
    async with db_pool.acquire() as conn:
        await attendance_service.record_viewer_activity(
            conn, event_id, f"sc:{student['student_code']}", student["id"],
            datetime.fromisoformat(second["started_at"]) - timedelta(microseconds=1),
        )
    assert await db_pool.fetchval("""
        SELECT first_seen_at FROM attendance_members WHERE round_id = $1 AND roster_id = $2
    """, second["id"], roster_id) is None

    # A viewer already open can check in to the new round with a fresh valid response.
    assert client.post(f"{viewer}/presence/pong", json=await make_pong()).status_code == 204
    new_detail = client.get(f"{rounds}/{second['id']}", headers=admin_headers).json()
    assert new_detail["members"][0]["student_name"] == "ชื่อใหม่"
    assert new_detail["members"][0]["first_seen_at"] is not None
    assert new_detail["stands"][0]["name"] == "ผังใหม่"
    assert client.get(rounds, headers=admin_headers).json()["active_round_id"] == second["id"]
    assert await db_pool.fetchval("""
        SELECT count(*) FROM audit_logs
        WHERE service_name = 'attendance' AND entity_id = $1 AND action = 'STOP_ATTENDANCE_ROUND'
    """, str(round_id)) == 1


    # Removing a finished round hides its report while the currently open round stays active.
    assert client.delete(url, headers=student_headers).status_code == 403
    assert client.delete(url, headers=admin_headers).status_code == 204
    assert client.delete(url, headers=admin_headers).status_code == 404
    assert client.get(url, headers=admin_headers).status_code == 404
    assert client.get(network, headers=admin_headers).status_code == 404
    assert client.get(f"{url}/export", headers=admin_headers).status_code == 404
    after_delete = client.get(rounds, headers=admin_headers).json()
    assert after_delete["active_round_id"] == second["id"]
    assert [item["id"] for item in after_delete["items"]] == [second["id"]]
    assert await db_pool.fetchval("""
        SELECT deleted_at IS NOT NULL FROM attendance_rounds WHERE id = $1
    """, round_id)
    assert await db_pool.fetchval("""
        SELECT count(*) FROM attendance_network_samples WHERE round_id = $1
    """, round_id) == 1
    assert await db_pool.fetchval("""
        SELECT count(*) FROM audit_logs
        WHERE service_name = 'attendance' AND entity_id = $1 AND action = 'DELETE_ATTENDANCE_ROUND'
    """, str(round_id)) == 1

    # Deleting a round opened by mistake releases the active slot and stops further recording.
    assert client.delete(f"{rounds}/{second['id']}", headers=admin_headers).status_code == 204
    assert client.get(rounds, headers=admin_headers).json()["active_round_id"] is None
    assert client.post(f"{viewer}/presence/pong", json=await make_pong()).status_code == 204
    assert await db_pool.fetchval("""
        SELECT count(*) FROM attendance_network_samples WHERE round_id = $1
    """, second["id"]) == 1
    assert client.post(rounds, headers=admin_headers).status_code == 201


@pytest.mark.asyncio
async def test_only_one_concurrent_attendance_round_can_start(db_pool, admin, event_row):
    result = await asyncio.gather(
        attendance_service.start_round(db_pool, admin["id"], event_row["id"]),
        attendance_service.start_round(db_pool, admin["id"], event_row["id"]),
        return_exceptions=True,
    )
    assert sum(isinstance(item, ConflictError) for item in result) == 1
    assert sum(isinstance(item, dict) for item in result) == 1
    assert await db_pool.fetchval("""
        SELECT count(*) FROM attendance_rounds WHERE event_id = $1 AND ended_at IS NULL
    """, event_row["id"]) == 1
