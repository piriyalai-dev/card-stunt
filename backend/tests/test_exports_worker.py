"""Phase 5 — export builders + worker lifecycle (PDF/CSV/ZIP) + download."""
import csv
import io
import os
import time
import zipfile

import pytest

from core.config import settings
from services import export_builders, exports_service, export_sheet

AUTH = lambda token: {"Authorization": f"Bearer {token}"}  # noqa: E731


def _prepare_published(client, admin, event_row, stand_row, palette_row):
    """สร้างฉาก 1 ฉากที่ fill ทั้งกริด + roster ที่นั่ง A1 + publish."""
    headers = AUTH(admin["token"])
    color_a = palette_row["colors"][0]["id"]

    assert client.patch(
        f"/api/v1/events/{event_row['id']}",
        json={"palette_a_id": palette_row["id"], "palette_b_id": palette_row["id"]},
        headers=headers,
    ).status_code == 200

    stunt = client.post(
        f"/api/v1/events/{event_row['id']}/stunts",
        json={"code": "S1", "title": "เปิดตัว", "stand_id": stand_row["id"], "side": "A", "is_main": True},
        headers=headers,
    ).json()
    cells = stand_row["rows"] * stand_row["sub_rows"] * stand_row["cols"] * stand_row["sub_cols"]
    r = client.put(
        f"/api/v1/stunts/{stunt['id']}/grid",
        json={"grid_data": [color_a] * cells},
        headers=headers,
    )
    assert r.status_code == 200, r.text

    roster = client.post(
        f"/api/v1/events/{event_row['id']}/rosters",
        json={"stand_id": stand_row["id"], "row_index": 0, "col_index": 0,
              "student_name": "นาย ตัวอย่าง", "student_code": "10001"},
        headers=headers,
    )
    assert roster.status_code == 200, roster.text

    assert client.post(
        f"/api/v1/events/{event_row['id']}/publish", headers=headers,
    ).status_code == 200
    return stunt


async def _run(client, admin, db_pool, event_row, fmt: str, **options) -> tuple[int, bytes]:
    job = client.post(
        f"/api/v1/events/{event_row['id']}/exports",
        json={"format": fmt, **options}, headers=AUTH(admin["token"]),
    ).json()
    await exports_service.run_export(db_pool, job["id"])

    status = client.get(f"/api/v1/exports/{job['id']}", headers=AUTH(admin["token"])).json()
    assert status["status"] == "done", status
    download = client.get(
        f"/api/v1/exports/{job['id']}/download", headers=AUTH(admin["token"]),
    )
    assert download.status_code == 200, download.text
    return job["id"], download.content


@pytest.mark.asyncio
async def test_pdf_export_prints_one_page_per_seat_with_main_cues_and_viewer_qr(
    client, admin, db_pool, event_row, palette_row, monkeypatch,
):
    headers = AUTH(admin["token"])
    base = f"/api/v1/events/{event_row['id']}"
    stand = client.post(
        f"{base}/stands",
        json={"name": "โซนกลาง", "rows": 1, "cols": 3, "blocked_seats": [{"r": 0, "c": 1}]},
        headers=headers,
    )
    assert stand.status_code == 200, stand.text
    _prepare_published(client, admin, event_row, stand.json(), palette_row)
    extra = client.post(
        f"{base}/stunts",
        json={"code": "X1", "title": "ฉากเสริม", "stand_id": stand.json()["id"]},
        headers=headers,
    )
    assert extra.status_code == 200, extra.text
    await db_pool.execute("UPDATE stunts SET status = 'published' WHERE id = $1", extra.json()["id"])

    original = export_builders.build_pdf
    expected_origin = "https://audience.example.test"
    expected_url = f"{expected_origin}/e/{event_row['slug']}"
    monkeypatch.setattr(settings, "PUBLIC_WEB_ORIGIN", "https://fallback.example.test")

    def check_inputs(event, records, palettes, watermark, *, viewer_url):
        assert viewer_url == expected_url
        assert [rec["seat_label"] for rec in records] == ["1", "3"]
        assert [rec["student_name"] for rec in records] == ["นาย ตัวอย่าง", None]
        assert [[cue["code"] for cue in rec["cues"]] for rec in records] == [["S1"], ["S1"]]
        return original(event, records, palettes, watermark, viewer_url=viewer_url)

    monkeypatch.setattr(export_builders, "build_pdf", check_inputs)
    job_id, content = await _run(client, admin, db_pool, event_row, "pdf", viewer_origin=expected_origin)
    assert content[:4] == b"%PDF"
    assert content.count(b"/Type /Page\n") == 2
    assert await db_pool.fetchval("SELECT viewer_origin FROM export_jobs WHERE id = $1", job_id) == expected_origin


@pytest.mark.asyncio
async def test_create_pdf_export_persists_ordered_selection(
    client, admin, event_row, stand_row,
):
    headers = AUTH(admin["token"])
    base = f"/api/v1/events/{event_row['id']}"
    first = client.post(
        f"{base}/stunts",
        json={"code": "P1", "title": "โพยหนึ่ง", "stand_id": stand_row["id"]},
        headers=headers,
    ).json()
    second = client.post(
        f"{base}/stunts",
        json={"code": "P2", "title": "โพยสอง", "stand_id": stand_row["id"]},
        headers=headers,
    ).json()

    r = client.post(
        f"{base}/exports",
        json={"format": "pdf", "stunt_ids": [second["id"], first["id"]]},
        headers=headers,
    )
    assert r.status_code == 200, r.text
    assert r.json()["sheet_stunt_ids"] == [second["id"], first["id"]]


@pytest.mark.asyncio
async def test_pdf_export_uses_selected_order_and_paginates_per_person(
    client, admin, db_pool, event_row, palette_row, monkeypatch,
):
    headers = AUTH(admin["token"])
    base = f"/api/v1/events/{event_row['id']}"
    stand = client.post(
        f"{base}/stands", json={"name": "โซนโพย", "rows": 1, "cols": 1},
        headers=headers,
    )
    assert stand.status_code == 200, stand.text
    s1 = _prepare_published(client, admin, event_row, stand.json(), palette_row)

    extra = [
        client.post(
            f"{base}/stunts",
            json={"code": f"X{i:02d}", "title": f"ฉาก {i}", "stand_id": stand.json()["id"]},
            headers=headers,
        ).json()
        for i in range(1, 13)
    ]
    stunts = [s["id"] for s in extra]
    # 13 โค้ด (12 ใหม่ + S1) เรียงสลับ — ต้องได้ 2 แผ่นของคนเดิม
    selected = list(reversed(stunts)) + [s1["id"]]
    expected_codes = ["X12", "X11", "X10", "X09", "X08", "X07", "X06",
                      "X05", "X04", "X03", "X02", "X01", "S1"]

    original = export_builders.build_pdf
    captured: dict = {}

    def check_inputs(event, records, palettes, watermark, *, viewer_url=None):
        captured["records"] = records
        return original(event, records, palettes, watermark, viewer_url=viewer_url)

    monkeypatch.setattr(export_builders, "build_pdf", check_inputs)
    job_id, content = await _run(
        client, admin, db_pool, event_row, "pdf", stunt_ids=selected,
    )

    assert content[:4] == b"%PDF"
    assert content.count(b"/Type /Page\n") == 2
    assert await db_pool.fetchval(
        "SELECT sheet_stunt_ids FROM export_jobs WHERE id = $1", job_id,
    ) == selected
    assert [cue["code"] for cue in captured["records"][0]["cues"]] == expected_codes


@pytest.mark.asyncio
async def test_csv_export_contains_seat_and_cue(client, admin, db_pool, event_row, stand_row, palette_row):
    _prepare_published(client, admin, event_row, stand_row, palette_row)
    _, content = await _run(client, admin, db_pool, event_row, "csv")
    rows = list(csv.reader(io.StringIO(content.decode("utf-8-sig"))))
    assert rows[0][:4] == ["stand", "row", "seat", "row_index"]
    seat = next(r for r in rows[1:] if r[0] == "โซนกลาง" and r[1] == "A" and r[2] == "1")
    assert seat[5] == "10001"          # student_code
    assert seat[6] == "นาย ตัวอย่าง"   # student_name
    assert seat[7] == "S1"             # stunt_code
    assert seat[9] == "A"              # side
    assert seat[10].split()[0] == "01"  # รหัสสีช่องแรก


@pytest.mark.asyncio
async def test_zip_export_has_grid_png_and_manifest(client, admin, db_pool, event_row, stand_row, palette_row):
    _prepare_published(client, admin, event_row, stand_row, palette_row)
    _, content = await _run(client, admin, db_pool, event_row, "zip")
    with zipfile.ZipFile(io.BytesIO(content)) as zf:
        names = zf.namelist()
        assert "seats.csv" in names
        assert "manifest.json" in names
        assert any(n.startswith("stunts/01-S1") and n.endswith(".png") for n in names)


@pytest.mark.asyncio
async def test_zip_export_renders_side(client, admin, db_pool, event_row, stand_row, palette_row):
    import json

    _prepare_published(client, admin, event_row, stand_row, palette_row)
    _, content = await _run(client, admin, db_pool, event_row, "zip")
    with zipfile.ZipFile(io.BytesIO(content)) as zf:
        names = zf.namelist()
        assert "stunts/01-S1-a.png" in names
        manifest = json.loads(zf.read("manifest.json"))
        sides = {f["file"].split("/")[-1]: f.get("side") for f in manifest["files"]}
        assert sides["01-S1-a.png"] == "a"


@pytest.mark.asyncio
async def test_retry_requeues_finished_job(client, admin, db_pool, event_row, stand_row, palette_row):
    _prepare_published(client, admin, event_row, stand_row, palette_row)
    job_id, _ = await _run(client, admin, db_pool, event_row, "csv")
    r = client.post(f"/api/v1/exports/{job_id}/retry", headers=AUTH(admin["token"]))
    assert r.status_code == 200, r.text
    assert r.json()["status"] == "queued"


@pytest.mark.asyncio
async def test_download_requires_done(client, admin, event_row):
    job = client.post(
        f"/api/v1/events/{event_row['id']}/exports",
        json={"format": "csv"}, headers=AUTH(admin["token"]),
    ).json()
    r = client.get(f"/api/v1/exports/{job['id']}/download", headers=AUTH(admin["token"]))
    assert r.status_code == 409


@pytest.mark.asyncio
async def test_purge_expired_exports(client, admin, db_pool, event_row, stand_row, palette_row):
    _prepare_published(client, admin, event_row, stand_row, palette_row)
    job_id, _ = await _run(client, admin, db_pool, event_row, "csv")

    folder = os.path.join(settings.EXPORT_STORAGE_DIR, "exports", str(job_id))
    old = time.time() - (settings.EXPORT_MAX_AGE_DAYS + 1) * 86400
    os.utime(folder, (old, old))

    removed = await exports_service.purge_expired_exports(db_pool)
    assert removed == 1
    assert not os.path.isdir(folder)
    row = await db_pool.fetchrow("SELECT file_path, error FROM export_jobs WHERE id = $1", job_id)
    assert row["file_path"] is None
    assert "retention" in row["error"]

    # ไฟล์หายแล้ว → ดาวน์โหลดต้องไม่สำเร็จแบบ conflict
    r = client.get(f"/api/v1/exports/{job_id}/download", headers=AUTH(admin["token"]))
    assert r.status_code == 409


# ── แผ่นโค้ด (sheet) ────────────────────────────────────────────────

def _sheet_fixture():
    """ข้อมูลจำลองสำหรับ build_sheet_html — ฉากหลัก 1 + ฉากด่วน 1."""
    event = {"name": "กีฬาสี 69", "slug": "sport69", "event_date": None}
    stands = [{
        "id": 1, "rows": 1, "cols": 2, "sub_rows": 2, "sub_cols": 2,
        "row_direction": "bottom_to_top", "col_direction": "left_to_right",
    }]
    palettes = [{
        "id": 1, "name": "A",
        "colors": [{"id": 1, "code": "01", "name_th": "แดงสด", "hex": "#B91C1C", "text_color": "#FFFFFF"}],
    }]
    stunts = [
        {"id": 1, "stand_id": 1, "code": "M1", "title": "ฉากหลัก", "is_main": True,
         "grid_width": 4, "grid_height": 2, "grid_data": [1] * 8},
        {"id": 2, "stand_id": 1, "code": "Q1", "title": "ฉากด่วน", "is_main": False,
         "grid_width": 4, "grid_height": 2, "grid_data": [1] * 8},
    ]
    return event, stands, palettes, stunts


def test_sheet_builder_filters_main_stunts_and_embeds_qr():
    event, stands, palettes, stunts = _sheet_fixture()
    html = export_sheet.build_sheet_html(event, stands, palettes, stunts, "https://x.example/e/sport69")

    assert "ฉากหลัก" in html      # ฉากหลักอยู่ในแผ่น (ชื่อภาษาไทย — ไม่ชน base64)
    assert "ฉากด่วน" not in html  # ฉากด่วนถูกกรองออก
    assert "<svg" in html          # QR (segno inline SVG)
    assert "data:image/png;base64," in html  # thumbnail กริด


def test_sheet_builder_empty_when_nothing_selected():
    event, stands, palettes, stunts = _sheet_fixture()
    for s in stunts:
        s["is_main"] = False
    html = export_sheet.build_sheet_html(event, stands, palettes, stunts, "https://x.example/e/sport69")
    assert "ยังไม่ได้เลือกโค้ด" in html


def test_sheet_builder_uses_selected_order_and_allows_non_main():
    event, stands, palettes, stunts = _sheet_fixture()
    html = export_sheet.build_sheet_html(
        event, stands, palettes, stunts, "https://x.example/e/sport69",
        stunt_ids=[2, 1],
    )
    # ฉากด่วน (id 2) ถูกเลือกและต้องมาก่อนฉากหลัก (id 1) ตามลำดับที่ส่ง
    assert "ฉากด่วน" in html and "ฉากหลัก" in html
    assert html.index("ฉากด่วน") < html.index("ฉากหลัก")


def test_sheet_builder_paginates_twelve_per_page():
    event, stands, palettes, fixture_stunts = _sheet_fixture()
    template = fixture_stunts[0]
    stunts = [
        dict(template, id=i, code=f"C{i:02d}", title=f"โค้ด {i}", is_main=True)
        for i in range(1, 14)
    ]
    html = export_sheet.build_sheet_html(event, stands, palettes, stunts, "https://x.example/e/sport69")

    assert html.count('class="cell"') == 13
    assert html.count('class="page"') == 2
    assert "หน้า 1/2" in html and "หน้า 2/2" in html
    assert "grid-template-columns: repeat(3, 1fr)" in html
    assert "grid-template-rows: repeat(4, 1fr)" in html


@pytest.mark.asyncio
async def test_sheet_export_dispatch_uses_gotenberg(client, admin, db_pool, event_row, stand_row, palette_row, monkeypatch):
    """dispatch sheet → export_sheet.build_sheet (แทน Gotenberg จริงในเทสต์)."""
    _prepare_published(client, admin, event_row, stand_row, palette_row)

    async def fake_build_sheet(event, stands, palettes, stunts, watermark=None, stunt_ids=None):
        return b"%PDF-1.4 fake sheet"

    monkeypatch.setattr(export_sheet, "build_sheet", fake_build_sheet)
    _, content = await _run(client, admin, db_pool, event_row, "sheet")
    assert content[:4] == b"%PDF"


@pytest.mark.asyncio
async def test_create_sheet_export_persists_ordered_selection(client, admin, event_row, stand_row):
    headers = AUTH(admin["token"])
    base = f"/api/v1/events/{event_row['id']}"
    first = client.post(
        f"{base}/stunts",
        json={"code": "1A", "title": "โค้ดหนึ่ง", "stand_id": stand_row["id"], "order_index": 1},
        headers=headers,
    ).json()
    second = client.post(
        f"{base}/stunts",
        json={"code": "2B", "title": "โค้ดสอง", "stand_id": stand_row["id"], "order_index": 2},
        headers=headers,
    ).json()

    r = client.post(
        f"{base}/exports",
        json={"format": "sheet", "stunt_ids": [second["id"], first["id"]]},
        headers=headers,
    )
    assert r.status_code == 200, r.text
    assert r.json()["sheet_stunt_ids"] == [second["id"], first["id"]]


@pytest.mark.asyncio
async def test_create_sheet_export_rejects_invalid_selection(client, admin, event_row):
    headers = AUTH(admin["token"])
    base = f"/api/v1/events/{event_row['id']}"

    empty = client.post(f"{base}/exports", json={"format": "sheet", "stunt_ids": []}, headers=headers)
    assert empty.status_code == 400, empty.text

    missing = client.post(f"{base}/exports", json={"format": "sheet", "stunt_ids": [999999]}, headers=headers)
    assert missing.status_code == 400, missing.text

    empty_pdf = client.post(f"{base}/exports", json={"format": "pdf", "stunt_ids": []}, headers=headers)
    assert empty_pdf.status_code == 400, empty_pdf.text

    missing_pdf = client.post(f"{base}/exports", json={"format": "pdf", "stunt_ids": [999999]}, headers=headers)
    assert missing_pdf.status_code == 400, missing_pdf.text

    wrong_format = client.post(f"{base}/exports", json={"format": "csv", "stunt_ids": [1]}, headers=headers)
    assert wrong_format.status_code == 400, wrong_format.text


@pytest.mark.asyncio
async def test_sheet_export_includes_selected_draft(client, admin, db_pool, event_row, stand_row, palette_row, monkeypatch):
    _prepare_published(client, admin, event_row, stand_row, palette_row)
    headers = AUTH(admin["token"])
    base = f"/api/v1/events/{event_row['id']}"
    draft = client.post(
        f"{base}/stunts",
        json={"code": "D1", "title": "ฉากดราฟต์", "stand_id": stand_row["id"]},
        headers=headers,
    ).json()
    assert draft["status"] == "draft"

    captured: dict = {}

    async def fake_build_sheet(event, stands, palettes, stunts, watermark=None, stunt_ids=None):
        captured["stunts"] = stunts
        captured["ids"] = stunt_ids
        return b"%PDF-1.4 fake sheet"

    monkeypatch.setattr(export_sheet, "build_sheet", fake_build_sheet)
    _, content = await _run(client, admin, db_pool, event_row, "sheet", stunt_ids=[draft["id"]])

    assert content[:4] == b"%PDF"
    assert [s["id"] for s in captured["stunts"]] == [draft["id"]]
    assert captured["ids"] == [draft["id"]]
