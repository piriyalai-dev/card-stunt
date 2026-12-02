"""Section audio upload + signed url (Phase 2.5)."""
import pytest


def _h(token):
    return {"Authorization": f"Bearer {token}"}


async def _section(client, admin, designer=None):
    ev = client.post("/api/v1/events",
                     json={"name": "แสตน 70", "project_mode": "cheering_stand"},
                     headers=_h(admin["token"])).json()
    client.post(f"/api/v1/events/{ev['id']}/stands", json={"name": "s", "rows": 3, "cols": 4},
                headers=_h(admin["token"]))
    sec = client.post(f"/api/v1/events/{ev['id']}/sections", json={"code": "01", "title": "เปิด"},
                      headers=_h(admin["token"])).json()
    return ev, sec


@pytest.mark.asyncio
async def test_upload_and_get_audio_url(client, admin):
    _, sec = await _section(client, admin)
    files = {"file": ("song.mp3", b"ID3\x03\x00\x00\x00fakeaudio", "audio/mpeg")}
    r = client.post(f"/api/v1/sections/{sec['id']}/audio", files=files, headers=_h(admin["token"]))
    assert r.status_code == 200, r.text
    assert r.json()["audio_path"]
    url = client.get(f"/api/v1/sections/{sec['id']}/audio-url", headers=_h(admin["token"]))
    assert url.status_code == 200, url.text
    assert "/api/v1/media/" in url.json()["audio_url"]


@pytest.mark.asyncio
async def test_upload_rejects_non_audio(client, admin):
    _, sec = await _section(client, admin)
    files = {"file": ("notes.txt", b"hello", "text/plain")}
    r = client.post(f"/api/v1/sections/{sec['id']}/audio", files=files, headers=_h(admin["token"]))
    assert r.status_code == 400


@pytest.mark.asyncio
async def test_upload_requires_permission(client, admin, designer, staff):
    _, sec = await _section(client, admin)
    files = {"file": ("song.mp3", b"ID3fake", "audio/mpeg")}
    # designer มี MANAGE_SECTIONS → อัปโหลดได้
    ok = client.post(f"/api/v1/sections/{sec['id']}/audio", files=files, headers=_h(designer["token"]))
    assert ok.status_code == 200, ok.text
    # staff ไม่มีสิทธิ์แก้เนื้อหาใบเพลง
    r = client.post(f"/api/v1/sections/{sec['id']}/audio", files=files, headers=_h(staff["token"]))
    assert r.status_code == 403
