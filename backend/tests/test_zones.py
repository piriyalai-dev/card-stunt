"""Named zones บน stand (PATCH /stands/{id}/zones)."""
import pytest


def _h(token):
    return {"Authorization": f"Bearer {token}"}


@pytest.mark.asyncio
async def test_set_zones_roundtrip(client, admin, stand_row):
    zones = [
        {"name": "ฝั่งซ้าย", "cells": [{"row": 0, "col": 0}, {"row": 0, "col": 1}]},
        {"name": "แถวบน", "cells": [{"row": 8, "col": 0}]},
    ]
    r = client.patch(f"/api/v1/stands/{stand_row['id']}/zones", json={"zones": zones}, headers=_h(admin["token"]))
    assert r.status_code == 200, r.text
    body = r.json()
    assert len(body["zones"]) == 2
    assert body["zones"][0]["name"] == "ฝั่งซ้าย"
    # GET ยืนยัน persist
    g = client.get(f"/api/v1/stands/{stand_row['id']}", headers=_h(admin["token"])).json()
    assert [z["name"] for z in g["zones"]] == ["ฝั่งซ้าย", "แถวบน"]


@pytest.mark.asyncio
async def test_zone_requires_name(client, admin, stand_row):
    r = client.patch(f"/api/v1/stands/{stand_row['id']}/zones",
                     json={"zones": [{"name": "", "cells": [{"row": 0, "col": 0}]}]},
                     headers=_h(admin["token"]))
    assert r.status_code == 400


@pytest.mark.asyncio
async def test_zone_duplicate_name(client, admin, stand_row):
    r = client.patch(f"/api/v1/stands/{stand_row['id']}/zones",
                     json={"zones": [
                         {"name": "A", "cells": [{"row": 0, "col": 0}]},
                         {"name": "A", "cells": [{"row": 1, "col": 1}]},
                     ]},
                     headers=_h(admin["token"]))
    assert r.status_code == 400


@pytest.mark.asyncio
async def test_zone_out_of_bounds(client, admin, stand_row):
    # stand 9×33 → row 9 อยู่นอก (0-based ต้อง < 9)
    r = client.patch(f"/api/v1/stands/{stand_row['id']}/zones",
                     json={"zones": [{"name": "X", "cells": [{"row": 9, "col": 0}]}]},
                     headers=_h(admin["token"]))
    assert r.status_code == 400


@pytest.mark.asyncio
async def test_zone_over_blocked_rejected(client, admin, stand_row):
    # บล็อกช่อง (0,0) ก่อน
    client.patch(f"/api/v1/stands/{stand_row['id']}/blocked-seats",
                 json={"blocked_seats": [{"row": 0, "col": 0}]}, headers=_h(admin["token"]))
    r = client.patch(f"/api/v1/stands/{stand_row['id']}/zones",
                     json={"zones": [{"name": "X", "cells": [{"row": 0, "col": 0}]}]},
                     headers=_h(admin["token"]))
    assert r.status_code == 400


@pytest.mark.asyncio
async def test_zone_requires_permission(client, staff, stand_row):
    r = client.patch(f"/api/v1/stands/{stand_row['id']}/zones",
                     json={"zones": [{"name": "X", "cells": [{"row": 0, "col": 0}]}]},
                     headers=_h(staff["token"]))
    assert r.status_code == 403
