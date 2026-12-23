"""Phase 5 — export builders + worker lifecycle (PDF/CSV/ZIP) + download."""
import csv
import io
import json
import os
import subprocess
import time
import zipfile

import pytest
from PIL import Image

from core import exports_io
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


def test_monochrome_matrix_uses_black_text_on_white_for_every_cell():
    colors = {1: {"hex": "#FDE047", "code": "L"}, 2: {"hex": "#172554", "code": "D"}}
    plate = [[1, 2, None]]
    colored = export_sheet._matrix_html(plate, colors, 1, 3, monochrome=False)
    mono = export_sheet._matrix_html(plate, colors, 1, 3, monochrome=True)
    assert "background:#FDE047;color:#000000" in colored
    assert "background:#172554;color:#FFFFFF" in colored
    assert mono.count('class="cell"') == mono.count("background:#FFFFFF;color:#000000") == 3
    css = export_sheet._css(monochrome=True)
    assert ".cell { border-color: #000000; }" in css
    assert "#8b2635" not in css


# ── worker / API ────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_individual_pdf_export_uses_seat_cues_and_viewer_origin(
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

    expected_origin = "https://audience.example.test"
    expected_url = f"{expected_origin}/e/{event_row['slug']}"
    monkeypatch.setattr(settings, "PUBLIC_WEB_ORIGIN", "https://fallback.example.test")
    captured: dict = {}

    async def fake_build(event, records, palettes, viewer_url=None, *, output, monochrome=False):
        captured["records"] = records
        captured["viewer_url"] = viewer_url
        captured["monochrome"] = monochrome
        output.write_bytes(b"%PDF-1.4 fake individual")

    monkeypatch.setattr(export_sheet, "build_individual_pdf", fake_build)
    job_id, content = await _run(
        client, admin, db_pool, event_row, "pdf", viewer_origin=expected_origin, pdf_color_mode="monochrome",
    )

    assert content[:4] == b"%PDF"
    assert captured["viewer_url"] == expected_url
    assert captured["monochrome"] is True
    assert await db_pool.fetchval("SELECT pdf_color_mode FROM export_jobs WHERE id = $1", job_id) == "monochrome"
    assert [rec["seat_label"] for rec in captured["records"]] == ["1", "3"]
    assert [rec["student_name"] for rec in captured["records"]] == ["นาย ตัวอย่าง", None]
    assert [[cue["code"] for cue in rec["cues"]] for rec in captured["records"]] == [["S1"], ["S1"]]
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
async def test_individual_pdf_export_uses_selected_order_and_paginates_per_person(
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

    captured: dict = {}

    async def fake_build(event, records, palettes, viewer_url=None, *, output, monochrome=False):
        captured["records"] = records
        output.write_bytes(b"%PDF-1.4 fake individual")

    monkeypatch.setattr(export_sheet, "build_individual_pdf", fake_build)
    job_id, content = await _run(
        client, admin, db_pool, event_row, "pdf", stunt_ids=selected,
    )

    assert content[:4] == b"%PDF"
    assert await db_pool.fetchval(
        "SELECT sheet_stunt_ids FROM export_jobs WHERE id = $1", job_id,
    ) == selected
    assert [cue["code"] for cue in captured["records"][0]["cues"]] == expected_codes

    html = export_sheet.build_individual_html(
        event_row, captured["records"], [palette_row], "https://x.example/e/sport69",
    )
    assert html.count('class="page"') == 2


@pytest.mark.asyncio
async def test_scene_pdf_groups_assigned_seats_by_scene(
    client, admin, db_pool, event_with_palettes, palette_row, monkeypatch,
):
    headers = AUTH(admin["token"])
    event = event_with_palettes
    base = f"/api/v1/events/{event['id']}"
    stand = client.post(
        f"{base}/stands",
        json={"name": "โซนกลาง", "rows": 1, "cols": 15, "sub_rows": 1, "sub_cols": 1,
              "blocked_seats": [{"r": 0, "c": 1}], "col_direction": "right_to_left"},
        headers=headers,
    )
    assert stand.status_code == 200, stand.text
    stand_id = stand.json()["id"]
    for col in [0, *range(2, 14)]:
        roster = client.post(
            f"{base}/rosters",
            json={"stand_id": stand_id, "row_index": 0, "col_index": col,
                  "student_name": f"ผู้ถือป้าย {col + 1}", "student_code": str(10001 + col)},
            headers=headers,
        )
        assert roster.status_code == 200, roster.text

    red, green = palette_row["colors"]
    scene_ids = []
    for index, color in enumerate((red, green), 1):
        scene = client.post(
            f"{base}/stunts",
            json={"code": f"S{index}", "title": f"ฉาก {index}", "stand_id": stand_id},
            headers=headers,
        )
        assert scene.status_code == 200, scene.text
        scene_id = scene.json()["id"]
        # Right-to-left places A-01 at the rightmost cell.
        grid = [None] * 14 + [color["id"]]
        saved = client.put(f"/api/v1/stunts/{scene_id}/grid", json={"grid_data": grid}, headers=headers)
        assert saved.status_code == 200, saved.text
        scene_ids.append(scene_id)

    missing_selection = client.post(f"{base}/exports", json={"format": "scene_pdf"}, headers=headers)
    assert missing_selection.status_code == 400, missing_selection.text

    documents = []

    async def fake_convert(html):
        documents.append(html)
        return b"%PDF-1.4 scene"

    monkeypatch.setattr(export_sheet, "html_to_pdf", fake_convert)
    selected = list(reversed(scene_ids))
    job_id, content = await _run(client, admin, db_pool, event, "scene_pdf", stunt_ids=selected)
    assert content == b"%PDF-1.4 scene"
    row = await db_pool.fetchrow("SELECT format, sheet_stunt_ids, pdf_color_mode FROM export_jobs WHERE id = $1", job_id)
    assert tuple(row) == ("scene_pdf", selected, "color")

    document, = documents
    pages = document.split('<section class="page">')[1:]
    assert [page.count('class="cue"') for page in pages] == [12, 1, 12, 1]
    assert ["ใบโค้ดรายภาพ · S2" in page for page in pages] == [True, True, False, False]
    assert ["ใบโค้ดรายภาพ · S1" in page for page in pages] == [False, False, True, True]
    assert [page.count("A-01</div>") for page in pages] == [1, 0, 1, 0]
    assert [page.count("A-14</div>") for page in pages] == [0, 1, 0, 1]
    assert "A-02</div>" not in document and "A-15</div>" not in document
    assert "background:#15803D" in pages[0] and "background:#B91C1C" in pages[2]
    assert "grid-template-columns: repeat(3," in document
    assert "grid-template-rows: repeat(4," in document


@pytest.mark.asyncio
async def test_sheet_export_persists_viewer_origin_for_qr(
    client, admin, db_pool, event_row,
):
    r = client.post(
        f"/api/v1/events/{event_row['id']}/exports",
        json={"format": "sheet", "viewer_origin": "https://audience.example.test"},
        headers=AUTH(admin["token"]),
    )
    assert r.status_code == 200, r.text
    assert await db_pool.fetchval(
        "SELECT viewer_origin FROM export_jobs WHERE id = $1", r.json()["id"],
    ) == "https://audience.example.test"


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
async def test_native_export_download_grant_supports_range(
    client, admin, student, db_pool, event_row, stand_row, palette_row, monkeypatch,
):
    monkeypatch.setattr(settings, "REFRESH_COOKIE_SECURE", False)
    _prepare_published(client, admin, event_row, stand_row, palette_row)
    job_id, content = await _run(client, admin, db_pool, event_row, "csv")
    grant_url = f"/api/v1/exports/{job_id}/download-link"
    assert client.post(grant_url, headers=AUTH(student["token"])).status_code == 403

    link = client.post(grant_url, headers=AUTH(admin["token"]))
    assert link.status_code == 200, link.text
    url = link.json()["path"]
    assert "HttpOnly" in link.headers["set-cookie"]
    assert f"Path={url}" in link.headers["set-cookie"]
    assert client.get(f"{url}-wrong").status_code == 403

    head = client.head(url)
    assert head.status_code == 200
    assert head.headers["accept-ranges"] == "bytes"
    assert int(head.headers["content-length"]) == len(content)

    midpoint = len(content) // 2
    tail = client.get(url, headers={"Range": f"bytes={midpoint}-", "If-Range": head.headers["etag"]})
    assert tail.status_code == 206
    assert tail.headers["content-range"] == f"bytes {midpoint}-{len(content) - 1}/{len(content)}"
    assert tail.content == content[midpoint:]

    filepath = exports_io.resolve(f"exports/{job_id}/export.csv")
    stat = os.stat(filepath)
    os.utime(filepath, ns=(stat.st_atime_ns, stat.st_mtime_ns + 1_000_000_000))
    assert client.get(url).status_code == 404

    updated_link = client.post(grant_url, headers=AUTH(admin["token"]))
    assert updated_link.status_code == 200
    new_url = updated_link.json()["path"]
    assert new_url != url
    await db_pool.execute("UPDATE users SET token_version = token_version + 1 WHERE id = $1", admin["id"])
    assert client.get(new_url).status_code == 403


@pytest.mark.asyncio
async def test_zip_export_has_grid_png_and_manifest(client, admin, db_pool, event_row, stand_row, palette_row):
    _prepare_published(client, admin, event_row, stand_row, palette_row)
    _, content = await _run(client, admin, db_pool, event_row, "zip")
    with zipfile.ZipFile(io.BytesIO(content)) as zf:
        names = zf.namelist()
        assert "seats.csv" in names
        assert "manifest.json" in names
        assert any(n.startswith("stunts/01-S1") and n.endswith(".png") for n in names)
        manifest = json.loads(zf.read("manifest.json"))
        assert "watermark" not in manifest
        assert "ลายน้ำ" not in zf.read("README.txt").decode("utf-8")


@pytest.mark.asyncio
async def test_zip_export_renders_side(client, admin, db_pool, event_row, stand_row, palette_row):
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


# ── overview sheet (pure HTML) ─────────────────────────────────────

def _overview_fixture():
    """ข้อมูลจำลองสำหรับ build_overview_html — ฉากหลัก 1 + ฉากด่วน 1."""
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
        {"id": 1, "stand_id": 1, "code": "M1", "title": "ฉากหลัก", "is_main": True, "side": "A",
         "grid_width": 4, "grid_height": 2, "grid_data": [1] * 8, "reference_image_path": None},
        {"id": 2, "stand_id": 1, "code": "Q1", "title": "ฉากด่วน", "is_main": False, "side": "B",
         "grid_width": 4, "grid_height": 2, "grid_data": [1] * 8, "reference_image_path": None},
    ]
    return event, stands, palettes, stunts


def test_overview_builder_filters_main_stunts_and_embeds_qr():
    event, stands, palettes, stunts = _overview_fixture()
    html = export_sheet.build_overview_html(event, stands, palettes, stunts, "https://x.example/e/sport69")

    assert "ฉากหลัก" in html      # ฉากหลักอยู่ในแผ่น (ชื่อภาษาไทย — ไม่ชน base64)
    assert "ฉากด่วน" not in html  # ฉากด่วนถูกกรองออก
    assert "<svg" in html          # QR (segno inline SVG)
    assert "viewBox=" in html      # ต้องมี viewBox ไม่งั้น QR ถูก clip ในกรอบ
    assert "data:image/png;base64," in html  # ภาพกริด fallback
    assert "watermark" not in html.lower()
    assert "ลายน้ำ" not in html


def test_overview_builder_empty_when_nothing_selected():
    event, stands, palettes, stunts = _overview_fixture()
    for s in stunts:
        s["is_main"] = False
    html = export_sheet.build_overview_html(event, stands, palettes, stunts, "https://x.example/e/sport69")
    assert "ยังไม่ได้เลือกโค้ด" in html


def test_overview_builder_uses_selected_order_and_allows_non_main():
    event, stands, palettes, stunts = _overview_fixture()
    html = export_sheet.build_overview_html(
        event, stands, palettes, stunts, "https://x.example/e/sport69",
        stunt_ids=[2, 1],
    )
    # ฉากด่วน (id 2) ถูกเลือกและต้องมาก่อนฉากหลัก (id 1) ตามลำดับที่ส่ง
    assert "ฉากด่วน" in html and "ฉากหลัก" in html
    assert html.index("ฉากด่วน") < html.index("ฉากหลัก")


def test_overview_builder_paginates_twelve_per_page():
    event, stands, palettes, fixture_stunts = _overview_fixture()
    template = fixture_stunts[0]
    stunts = [
        dict(template, id=i, code=f"C{i:02d}", title=f"โค้ด {i}", is_main=True)
        for i in range(1, 14)
    ]
    html = export_sheet.build_overview_html(event, stands, palettes, stunts, "https://x.example/e/sport69")

    assert html.count('class="overviewcue"') == 13
    assert html.count('class="page"') == 2
    assert "13 โค้ดทั้งหมด" in html
    assert "แสดง 12 โค้ดในหน้านี้" in html and "แสดง 1 โค้ดในหน้านี้" in html
    assert "grid-template-columns: repeat(2, minmax(0, 1fr))" in html
    assert "grid-template-rows: repeat(6, minmax(0, 1fr))" in html
    assert "12 ช่องภาพ" in html


def test_overview_uses_reference_image(tmp_path, monkeypatch):
    event, stands, palettes, stunts = _overview_fixture()
    monkeypatch.setattr(settings, "MEDIA_STORAGE_DIR", str(tmp_path))
    ref_dir = tmp_path / "stunts" / "1"
    ref_dir.mkdir(parents=True)
    Image.new("RGB", (360, 100), (10, 20, 30)).save(ref_dir / "reference.png")
    stunts[0]["reference_image_path"] = "stunts/1/reference.png"

    html = export_sheet.build_overview_html(
        event, stands, palettes, [stunts[0]], "https://x.example/e/sport69",
    )
    assert "data:image/jpeg;base64," in html
    assert "data:image/png;base64," not in html


# ── individual code sheet (pure HTML) ──────────────────────────────

def _individual_fixture(cue_count: int = 13):
    event = {"name": "กีฬาสี 69", "slug": "sport69", "event_date": "2026-12-11"}
    stand = {
        "id": 1, "name": "โซนกลาง", "rows": 1, "cols": 1,
        "sub_rows": 5, "sub_cols": 5,
        "row_direction": "bottom_to_top", "col_direction": "left_to_right",
        "row_label_style": "alpha", "col_label_style": "numeric",
    }
    palettes = [{
        "id": 1, "name": "A",
        "colors": [
            {"id": 1, "code": "A24", "name_th": "เขียว", "hex": "#00966b", "text_color": "#111111"},
            {"id": 2, "code": "A4", "name_th": "ดำ", "hex": "#191c20", "text_color": "#ffffff"},
        ],
    }]
    stunts = [
        {
            "id": i, "stand_id": 1, "code": f"C{i:02d}", "title": f"ฉาก {i}",
            "side": "A" if i % 2 else "B", "notes": None,
            "grid_data": [1 if (r + c) % 2 == 0 else 2 for r in range(5) for c in range(5)],
        }
        for i in range(1, cue_count + 1)
    ]
    rosters = [{
        "stand_id": 1, "row_index": 0, "col_index": 0,
        "student_code": "10001", "student_name": "นาย ตัวอย่าง",
    }]
    records = export_builders.seat_records(event, [stand], palettes, stunts, rosters)
    return event, records, palettes


def test_individual_sheet_layout_matrix_and_no_watermark():
    event, records, palettes = _individual_fixture()
    html = export_sheet.build_individual_html(
        event, records, palettes, "https://x.example/e/sport69",
    )

    assert html.count('class="page"') == 2
    assert html.count('class="cue"') == 13
    assert "นาย ตัวอย่าง" in html
    assert "A-01" in html
    assert "แถว A" in html
    assert "ตาราง 5 × 5" in html
    assert "grid-template-columns:repeat(5,1fr)" in html
    assert "background:#00966B" in html and "color:#000000" in html
    assert "A24" in html
    assert "<svg" in html
    assert "watermark" not in html.lower()
    assert "ลายน้ำ" not in html


def test_individual_sheet_empty_state():
    event = {"name": "กีฬาสี 69", "event_date": None}
    html = export_sheet.build_individual_html(event, [], [], "https://x.example/e/sport69")
    assert html.count('class="page"') == 1
    assert "ยังไม่มีที่นั่งสำหรับส่งออก" in html


# ── chunked Gotenberg rendering ────────────────────────────────────

@pytest.mark.asyncio
async def test_render_pages_chunks_and_merges(monkeypatch, tmp_path):
    calls: list[str] = []

    async def fake_html_to_pdf(html, **_kwargs):
        calls.append(html)
        # ใช้ขนาดหน้าต่างกันเพื่อเช็กลำดับหลังรวมด้วย qpdf จริง
        width = 100 if len(calls) == 1 else 120
        page = Image.new("RGB", (width, 100))
        pdf = io.BytesIO()
        page.save(pdf, "PDF")
        return pdf.getvalue()

    monkeypatch.setattr(export_sheet, "html_to_pdf", fake_html_to_pdf)

    pages = [f'<section class="page">P{i}</section>' for i in range(41)]
    output = tmp_path / "merged.pdf"
    await export_sheet._render_pages("title", pages, 40, output)

    assert len(calls) == 2
    assert "P0" in calls[0] and "P40" not in calls[0]
    assert "P40" in calls[1]

    result = subprocess.run(["qpdf", "--json", output], capture_output=True, check=True)
    document = json.loads(result.stdout)
    objects = document["qpdf"][1]
    page_boxes = [
        objects[f"obj:{page['object']}"]["value"]["/MediaBox"]
        for page in document["pages"]
    ]
    assert page_boxes == [[0, 0, 100, 100], [0, 0, 120, 100]]


@pytest.mark.asyncio
async def test_render_pages_single_chunk_skips_merge(monkeypatch, tmp_path):
    async def fake_html_to_pdf(html, **_kwargs):
        return b"%PDF-1.4 one"

    async def fake_merge(_parts, _output):  # pragma: no cover
        raise AssertionError("ไม่ควร merge เมื่อมี chunk เดียว")

    monkeypatch.setattr(export_sheet, "html_to_pdf", fake_html_to_pdf)
    monkeypatch.setattr(export_sheet, "_merge_pdf_files", fake_merge)

    output = tmp_path / "single.pdf"
    await export_sheet._render_pages("title", ['<section class="page">P0</section>'], 40, output)
    assert output.read_bytes() == b"%PDF-1.4 one"


@pytest.mark.asyncio
async def test_failed_pdf_merge_does_not_publish_a_file(
    client, admin, db_pool, event_row, stand_row, palette_row, monkeypatch, tmp_path,
):
    _prepare_published(client, admin, event_row, stand_row, palette_row)
    monkeypatch.setattr(settings, "EXPORT_STORAGE_DIR", str(tmp_path))

    async def invalid_pdf(_html, **_kwargs):
        return b"invalid PDF from renderer"

    monkeypatch.setattr(export_sheet, "html_to_pdf", invalid_pdf)
    headers = AUTH(admin["token"])
    res = client.post(f"/api/v1/events/{event_row['id']}/exports", json={"format": "pdf"}, headers=headers)
    assert res.status_code == 200, res.text
    job_id = res.json()["id"]

    await exports_service.run_export(db_pool, job_id)

    job = await db_pool.fetchrow("SELECT status, file_path, error FROM export_jobs WHERE id = $1", job_id)
    assert dict(job) == {"status": "failed", "file_path": None, "error": "รวมไฟล์ PDF ไม่สำเร็จ"}
    assert not list((tmp_path / "exports" / str(job_id)).iterdir())
    assert client.get(f"/api/v1/exports/{job_id}/download", headers=headers).status_code == 409


# ── sheet (overview) dispatch ──────────────────────────────────────

@pytest.mark.asyncio
async def test_sheet_export_dispatch_uses_overview_builder(
    client, admin, db_pool, event_row, stand_row, palette_row, monkeypatch,
):
    _prepare_published(client, admin, event_row, stand_row, palette_row)

    async def fake_html_to_pdf(html: str) -> bytes:
        assert '<div class="cuetitle">S1</div>' in html
        return b"%PDF-1.4 fake overview"

    monkeypatch.setattr(export_sheet, "html_to_pdf", fake_html_to_pdf)
    _, content = await _run(client, admin, db_pool, event_row, "sheet")
    assert content == b"%PDF-1.4 fake overview"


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
async def test_sheet_export_includes_selected_draft(
    client, admin, db_pool, event_row, stand_row, palette_row, monkeypatch,
):
    _prepare_published(client, admin, event_row, stand_row, palette_row)
    headers = AUTH(admin["token"])
    base = f"/api/v1/events/{event_row['id']}"
    draft = client.post(
        f"{base}/stunts",
        json={"code": "D1", "title": "ฉากดราฟต์", "stand_id": stand_row["id"]},
        headers=headers,
    ).json()
    assert draft["status"] == "draft"

    async def fake_html_to_pdf(html: str) -> bytes:
        assert '<div class="cuetitle">D1</div>' in html
        assert '<div class="cuetitle">S1</div>' not in html
        return b"%PDF-1.4 fake overview"

    monkeypatch.setattr(export_sheet, "html_to_pdf", fake_html_to_pdf)
    _, content = await _run(client, admin, db_pool, event_row, "sheet", stunt_ids=[draft["id"]])
    assert content == b"%PDF-1.4 fake overview"
