"""SEP boundary tests — โมดูล stand ต้องไม่แตะ import/ตารางของ Pixel."""

import re
from pathlib import Path

import pytest

BACKEND = Path(__file__).resolve().parents[1]
STAND_DIRS = [
    BACKEND / "core" / "stand",
    BACKEND / "models" / "stand",
    BACKEND / "services" / "stand",
    BACKEND / "routers" / "stand",
]

FORBIDDEN_IMPORT_PATTERNS = [
    r"from\s+services\.(?!stand\b)",
    r"from\s+routers\.(?!stand\b)",
    r"from\s+core\.grid\b",
    r"from\s+core\.cheering\b",
    r"from\s+core\.rbac\b",
    r"from\s+models\.stand_schemas\b",
    r"import\s+core\.grid\b",
    r"import\s+core\.cheering\b",
]

ALLOWED_TABLE_FUNCS = {
    "jsonb_array_elements",
    "jsonb_array_elements_text",
    "generate_series",
}

# ⚠️ case-sensitive: เก็บเฉพาะ SQL keyword ตัวใหญ่ — กันไปจับ Python `from ... import`
TABLE_REF = re.compile(r"\b(?:FROM|JOIN|UPDATE|INTO)\s+([A-Za-z_][\w.]*)")


def _stand_files():
    for directory in STAND_DIRS:
        for path in directory.rglob("*.py"):
            yield path


@pytest.mark.parametrize("path", list(_stand_files()), ids=lambda p: str(p))
def test_no_pixel_imports(path: Path):
    text = path.read_text(encoding="utf-8")
    for pattern in FORBIDDEN_IMPORT_PATTERNS:
        assert not re.search(pattern, text), (
            f"{path}: ห้าม import ของ Pixel — พบ pattern {pattern}"
        )


@pytest.mark.parametrize("path", list(_stand_files()), ids=lambda p: str(p))
def test_sql_tables_are_stand_or_public_users(path: Path):
    text = path.read_text(encoding="utf-8")
    for match in TABLE_REF.finditer(text):
        table = match.group(1)
        lowered = table.lower()
        if lowered in ALLOWED_TABLE_FUNCS:
            continue
        if lowered.startswith("stand."):
            continue
        assert lowered in {"public.users"}, (
            f"{path}: SQL อ้างตารางที่ไม่อยู่ใน schema stand: {table}"
        )


def test_openapi_stand_namespace():
    from main import app

    paths = app.openapi()["paths"]
    stand_paths = [p for p in paths if p.startswith("/api/v1/stand")]
    assert stand_paths, "ไม่พบ endpoint ของ stand ใน OpenAPI"
    assert "/api/v1/stand/projects" in paths
