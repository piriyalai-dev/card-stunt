"""B4 pilot setup: enroll event (legacy → closed) and manage field grants."""
import json

import pytest

from tests.test_publish_review import _headers

pytestmark = pytest.mark.asyncio


async def test_enroll_legacy_event_and_idempotent(client, admin, event_with_palettes, staff):
    eid = event_with_palettes["id"]
    base = f"/api/v1/events/{eid}"
    h = _headers(admin)

    # Admin (MANAGE_EVENTS) enrolls the legacy event into pilot control.
    r = client.post(f"{base}/field/enroll", headers=h)
    assert r.status_code == 200, r.text
    assert r.json()["field_state"] == "closed"
    assert r.json()["content_editable"] is True

    # Repeated enroll is idempotent.
    again = client.post(f"{base}/field/enroll", headers=h)
    assert again.status_code == 200 and again.json()["field_state"] == "closed"

    # Staff (no MANAGE_EVENTS) cannot enroll another event.
    other = client.post(
        "/api/v1/events", headers=h,
        json={"name": "Second", "slug": "second-enroll"},
    )
    assert other.status_code == 200, other.text
    other_id = other.json()["id"]
    assert client.post(
        f"/api/v1/events/{other_id}/field/enroll", headers=_headers(staff),
    ).status_code == 403


async def test_grant_crud_and_access_change(client, db_pool, admin, event_with_palettes, staff):
    eid = event_with_palettes["id"]
    base = f"/api/v1/events/{eid}"
    h = _headers(admin)
    assert client.post(f"{base}/field/enroll", headers=h).status_code == 200

    # Grants list starts empty; the field list is 403 until a grant exists.
    assert client.get(f"{base}/field/grants", headers=h).json()["items"] == []
    assert client.get(f"{base}/field/issues", headers=h).status_code == 403

    # Create conductor grant for the staff user.
    created = client.post(f"{base}/field/grants", headers=h, json={
        "user_id": staff["id"], "scope": "conductor",
    })
    assert created.status_code == 200, created.text
    grant = created.json()
    assert grant["scope"] == "conductor" and grant["user_id"] == staff["id"]

    # Duplicate grant conflicts; staff cannot list grants (no MANAGE_EVENTS).
    assert client.post(f"{base}/field/grants", headers=h, json={
        "user_id": staff["id"], "scope": "conductor",
    }).status_code == 409
    assert client.get(f"{base}/field/grants", headers=_headers(staff)).status_code == 403

    # Staff (now conductor) can read the issue list.
    assert client.get(f"{base}/field/issues", headers=_headers(staff)).status_code == 200

    # Revoke removes the grant → access closes again.
    revoked = client.delete(f"{base}/field/grants/{grant['id']}", headers=h)
    assert revoked.status_code == 200 and revoked.json()["revoked"] is True
    assert client.get(f"{base}/field/issues", headers=_headers(staff)).status_code == 403
    assert client.get(f"{base}/field/grants", headers=h).json()["items"] == []


async def test_grant_zone_scope_validates_stand(client, db_pool, admin, event_with_palettes, stand_row, staff):
    eid = event_with_palettes["id"]
    base = f"/api/v1/events/{eid}"
    h = _headers(admin)
    assert client.post(f"{base}/field/enroll", headers=h).status_code == 200

    await db_pool.execute("""
        UPDATE stands SET zones=$2::jsonb WHERE id=$1
    """, stand_row["id"], json.dumps([{"name": "North", "cells": [{"row": 0, "col": 0}]}]))

    ok = client.post(f"{base}/field/grants", headers=h, json={
        "user_id": staff["id"], "scope": "field.read",
        "stand_id": stand_row["id"], "zone_name": "North",
    })
    assert ok.status_code == 200, ok.text
    assert ok.json()["zone_name"] == "North" and ok.json()["stand_id"] == stand_row["id"]

    # Unknown zone is rejected by the DB trigger → 400.
    bad = client.post(f"{base}/field/grants", headers=h, json={
        "user_id": staff["id"], "scope": "field.read",
        "stand_id": stand_row["id"], "zone_name": "Nowhere",
    })
    assert bad.status_code == 400, bad.text
