"""Phase 5 — media serving ผ่าน signed URL (reference image + thumbnail)."""
import io

import pytest
from PIL import Image

from core import media


def _png(size=(24, 24), color=(185, 28, 28)) -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", size, color).save(buf, format="PNG")
    return buf.getvalue()


def _stunt(client, admin, event_row, stand_row):
    r = client.post(
        f"/api/v1/events/{event_row['id']}/stunts",
        json={"code": "M1", "title": "รูปอ้างอิง", "stand_id": stand_row["id"]},
        headers={"Authorization": f"Bearer {admin['token']}"},
    )
    assert r.status_code == 200, r.text
    return r.json()["id"]


@pytest.mark.asyncio
async def test_upload_then_signed_url_serves_image(client, admin, event_row, stand_row):
    sid = _stunt(client, admin, event_row, stand_row)
    up = client.post(
        f"/api/v1/stunts/{sid}/reference-image",
        files={"file": ("ref.png", _png(), "image/png")},
        headers={"Authorization": f"Bearer {admin['token']}"},
    )
    assert up.status_code == 200, up.text

    resp = client.get(
        f"/api/v1/stunts/{sid}/media-urls",
        headers={"Authorization": f"Bearer {admin['token']}"},
    )
    assert resp.status_code == 200, resp.text
    urls = resp.json()
    assert urls["reference_url"] and urls["thumbnail_url"]

    r = client.get(urls["reference_url"])
    assert r.status_code == 200
    assert r.headers["content-type"].startswith("image/png")
    assert r.content == _png()

    thumb = client.get(urls["thumbnail_url"])
    assert thumb.status_code == 200
    assert thumb.headers["content-type"] == "image/webp"


@pytest.mark.asyncio
async def test_media_urls_without_file_return_null(client, admin, event_row, stand_row):
    sid = _stunt(client, admin, event_row, stand_row)
    urls = client.get(
        f"/api/v1/stunts/{sid}/media-urls",
        headers={"Authorization": f"Bearer {admin['token']}"},
    ).json()
    assert urls == {"reference_url": None, "thumbnail_url": None}


def test_signed_url_rejects_tampering_and_expiry():
    url = media.signed_url("stunts/1/reference.png", ttl=60)
    assert url
    from urllib.parse import parse_qs, urlparse

    parsed = urlparse(url)
    exp = int(parse_qs(parsed.query)["exp"][0])
    sig = parse_qs(parsed.query)["sig"][0]

    assert media.verify_signed_path("stunts/1/reference.png", exp, sig)

    with pytest.raises(Exception):
        media.verify_signed_path("stunts/1/reference.png", exp, sig + "x")

    expired = media.signed_url("stunts/1/reference.png", ttl=-5)
    parsed = urlparse(expired)
    with pytest.raises(Exception):
        media.verify_signed_path(
            "stunts/1/reference.png",
            int(parse_qs(parsed.query)["exp"][0]),
            parse_qs(parsed.query)["sig"][0],
        )


@pytest.mark.asyncio
async def test_media_route_rejects_bad_signature(client, event_row):
    r = client.get("/api/v1/media/stunts/1/none.png?exp=9999999999&sig=bad")
    assert r.status_code == 403


@pytest.mark.asyncio
async def test_stunt_pixel_preview_renders_grid_and_rejects_bad_sig(
    client, admin, event_with_palettes, stand_row, palette_row
):
    sid = _stunt(client, admin, event_with_palettes, stand_row)
    headers = {"Authorization": f"Bearer {admin['token']}"}

    # 1. ฉากที่ยังไม่เคยบันทึก grid → has_grid=False, preview_url=None
    initial = client.get(f"/api/v1/stunts/{sid}", headers=headers).json()
    assert initial["has_grid"] is False
    assert initial["preview_url"] is None

    # 2. บันทึก grid ว่าง (None ทั้งหมด) → preview endpoint ตอบ 404
    size = stand_row["grid_width"] * stand_row["grid_height"]
    client.put(f"/api/v1/stunts/{sid}/grid", json={"grid_data": [None] * size}, headers=headers)
    blank_url = media.signed_stunt_preview_url(sid, "blank")
    assert client.get(blank_url).status_code == 404

    # 3. วาดสีแดง (#B91C1C) ลงจุด (0,0) → ได้ PNG ภาพพิกเซลจริง
    color_id = palette_row["colors"][0]["id"]
    grid = [None] * size
    grid[0] = color_id
    saved = client.put(f"/api/v1/stunts/{sid}/grid", json={"grid_data": grid}, headers=headers)
    assert saved.status_code == 200, saved.text
    stunt_data = saved.json()
    assert stunt_data["has_grid"] is True
    assert stunt_data["preview_url"]

    img_resp = client.get(stunt_data["preview_url"])
    assert img_resp.status_code == 200
    assert img_resp.headers["content-type"] == "image/png"
    decoded = Image.open(io.BytesIO(img_resp.content))
    assert decoded.getpixel((0, 0))[:3] == (185, 28, 28)

    # 4. แก้สี hex ใน palette → version ใน preview_url เปลี่ยนและภาพเปลี่ยนสีตาม
    patch_color = client.patch(
        f"/api/v1/palettes/{palette_row['id']}/colors/{color_id}",
        json={"hex": "#1D4ED8"},
        headers=headers,
    )
    assert patch_color.status_code == 200, patch_color.text
    listed = client.get(f"/api/v1/events/{event_with_palettes['id']}/stunts", headers=headers).json()
    next_preview_url = listed[0]["preview_url"]
    assert next_preview_url != stunt_data["preview_url"]
    updated_img = Image.open(io.BytesIO(client.get(next_preview_url).content))
    assert updated_img.getpixel((0, 0))[:3] == (29, 78, 216)

    # 5. signature ปลอม / หมดอายุ → 403
    assert client.get(f"/api/v1/stunts/{sid}/preview?exp=9999999999&sig=bad").status_code == 403
    expired_url = media.signed_stunt_preview_url(sid, "old", ttl=-5)
    assert client.get(expired_url).status_code == 403
