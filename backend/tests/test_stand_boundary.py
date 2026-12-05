"""SEP boundary tests — โมดูล stand ต้องไม่แตะ import/ตารางของ Pixel (Phase 1 AST + Case-Insensitive SQL)."""

from __future__ import annotations

import ast
import re
import textwrap
from pathlib import Path
from uuid import uuid4

import pytest

from core.stand.errors import StandError
from core.stand.rbac import clear_role_cache, role_permissions
from core.stand.rollout import (
    is_valid_uuid4,
    repair_release_ids,
    verify_031_activation_ready,
)

BACKEND = Path(__file__).resolve().parents[1]
STAND_DIRS = [
    BACKEND / "core" / "stand",
    BACKEND / "models" / "stand",
    BACKEND / "services" / "stand",
    BACKEND / "routers" / "stand",
]

ALLOWED_TABLE_FUNCS = {
    "jsonb_array_elements",
    "jsonb_array_elements_text",
    "generate_series",
    "unnest",
}

ALLOWED_SYSTEM_TABLES = {
    "public.users",
    "schema_migrations",
}

_SQL_START_RE = re.compile(
    r"\b(?:SELECT|INSERT\s+INTO|UPDATE|DELETE\s+FROM|WITH|ALTER\s+TABLE|LOCK\s+TABLE)\b",
    re.IGNORECASE,
)
_CTE_RE = re.compile(
    r"(?:\bWITH\s+(?:RECURSIVE\s+)?|,\s*)([A-Za-z_]\w*)\s+AS\s*\(",
    re.IGNORECASE,
)
_FOR_UPDATE_RE = re.compile(
    r"\bFOR\s+(?:NO\s+KEY\s+)?UPDATE(?:\s+OF\s+[A-Za-z_][\w.]*(?:\s*,\s*[A-Za-z_][\w.]*)*)?",
    re.IGNORECASE,
)
_DO_UPDATE_RE = re.compile(r"\bDO\s+UPDATE\s+SET\b", re.IGNORECASE)
_EXTRACT_FROM_RE = re.compile(r"\bEXTRACT\s*\([^)]*\)", re.IGNORECASE)
_TABLE_REF_RE = re.compile(
    r"\b(?:FROM|JOIN|UPDATE|INTO|LOCK\s+TABLE)\s+([A-Za-z_][\w.]*)",
    re.IGNORECASE,
)
_DDL_TABLE_RE = re.compile(
    r"\b(?:ALTER\s+TABLE(?:\s+IF\s+EXISTS)?|CREATE\s+TABLE(?:\s+IF\s+NOT\s+EXISTS)?|CREATE\s+(?:UNIQUE\s+)?INDEX(?:\s+IF\s+NOT\s+EXISTS)?\s+\S+\s+ON)\s+([A-Za-z_][\w.]*)",
    re.IGNORECASE,
)


def _stand_files():
    for directory in STAND_DIRS:
        for path in sorted(directory.rglob("*.py")):
            yield path


def _is_forbidden_target(dotted: str) -> bool:
    parts = [p for p in dotted.split(".") if p]
    if not parts:
        return False
    head = parts[0]
    second = parts[1] if len(parts) > 1 else ""
    if head in ("services", "routers") and second and second != "stand":
        return True
    if head == "core" and second in ("grid", "cheering", "rbac"):
        return True
    if head == "models" and second == "stand_schemas":
        return True
    return False


def find_forbidden_imports(source: str, module_parts: tuple[str, ...] = ()) -> list[str]:
    """ตรวจ import ของ Pixel ด้วย ast.parse() ครอบทั้ง alias และ relative imports."""
    tree = ast.parse(source)
    violations: list[str] = []
    # package context ของไฟล์ปัจจุบัน (ตัดชื่อไฟล์ออก เหลือ package path)
    pkg_parts = list(module_parts[:-1]) if module_parts else []

    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                if _is_forbidden_target(alias.name):
                    violations.append(alias.name)
        elif isinstance(node, ast.ImportFrom):
            if node.level > 0:
                up = node.level - 1
                base = pkg_parts[: len(pkg_parts) - up] if up <= len(pkg_parts) else []
                rel_mod = node.module.split(".") if node.module else []
                resolved_parts = base + rel_mod
                base_mod = ".".join(resolved_parts)
            else:
                base_mod = node.module or ""

            if base_mod and _is_forbidden_target(base_mod):
                violations.append(base_mod)
                continue
            for alias in node.names:
                candidate = f"{base_mod}.{alias.name}" if base_mod else alias.name
                if _is_forbidden_target(candidate):
                    violations.append(candidate)
    return violations


def _extract_non_docstring_strings(tree: ast.AST) -> list[str]:
    """ดึง string literals ทั้งหมดจาก AST ยกเว้น docstring ของ module/class/function."""
    docstring_ids: set[int] = set()
    for node in ast.walk(tree):
        if isinstance(node, (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)):
            if (
                node.body
                and isinstance(node.body[0], ast.Expr)
                and isinstance(node.body[0].value, ast.Constant)
                and isinstance(node.body[0].value.value, str)
            ):
                docstring_ids.add(id(node.body[0].value))

    strings: list[str] = []
    joined_child_ids: set[int] = set()

    for node in ast.walk(tree):
        if isinstance(node, ast.JoinedStr):
            parts: list[str] = []
            for v in node.values:
                if isinstance(v, ast.Constant) and isinstance(v.value, str):
                    joined_child_ids.add(id(v))
                    parts.append(v.value)
                else:
                    parts.append(" __expr__ ")
            strings.append("".join(parts))

    for node in ast.walk(tree):
        if (
            isinstance(node, ast.Constant)
            and isinstance(node.value, str)
            and id(node) not in docstring_ids
            and id(node) not in joined_child_ids
        ):
            strings.append(node.value)
    return strings


def find_forbidden_sql_tables(source: str) -> list[str]:
    """ตรวจ SQL string literals แบบ case-insensitive รองรับ CTE, FOR UPDATE OF, DO UPDATE SET."""
    tree = ast.parse(source)
    violations: list[str] = []
    for literal in _extract_non_docstring_strings(tree):
        if not _SQL_START_RE.search(literal):
            continue
        ctes = {m.group(1).lower() for m in _CTE_RE.finditer(literal)}
        cleaned = _FOR_UPDATE_RE.sub(" ", literal)
        cleaned = _DO_UPDATE_RE.sub(" ", cleaned)
        cleaned = _EXTRACT_FROM_RE.sub(" ", cleaned)
        for match in _TABLE_REF_RE.finditer(cleaned):
            table = match.group(1)
            lowered = table.lower()
            if lowered == "__expr__":
                continue
            if lowered in ALLOWED_TABLE_FUNCS or lowered in ALLOWED_SYSTEM_TABLES:
                continue
            if lowered in ctes:
                continue
            if lowered.startswith("stand.") or lowered.startswith("pg_"):
                continue
            violations.append(table)
    return violations


@pytest.mark.parametrize("path", list(_stand_files()), ids=lambda p: str(p.relative_to(BACKEND)))
def test_no_pixel_imports(path: Path):
    rel = path.relative_to(BACKEND).with_suffix("")
    violations = find_forbidden_imports(path.read_text(encoding="utf-8"), rel.parts)
    assert not violations, f"{path}: ห้าม import ของ Pixel — พบ {violations}"


@pytest.mark.parametrize("path", list(_stand_files()), ids=lambda p: str(p.relative_to(BACKEND)))
def test_sql_tables_are_stand_or_public_users(path: Path):
    violations = find_forbidden_sql_tables(path.read_text(encoding="utf-8"))
    assert not violations, f"{path}: SQL อ้างตารางที่ไม่อยู่ใน schema stand: {violations}"


def test_boundary_import_scanner_positive_and_negative():
    assert find_forbidden_imports("import services.events_service as ev") == ["services.events_service"]
    assert find_forbidden_imports("from routers import stunts_router") == ["routers.stunts_router"]
    assert find_forbidden_imports("from core import grid, rbac") == ["core.grid", "core.rbac"]
    assert find_forbidden_imports("import models.stand_schemas as ms") == ["models.stand_schemas"]
    assert find_forbidden_imports(
        "from .. import events_service", ("services", "stand", "rehearsal_service")
    ) == ["services.events_service"]
    assert find_forbidden_imports(
        "from services.stand import rehearsal_service\nfrom core.dependencies import get_db_pool",
        ("routers", "stand", "rehearsal_router"),
    ) == []


def test_boundary_sql_scanner_positive_and_negative():
    # Negative: จับ lowercase Pixel table references
    assert find_forbidden_sql_tables('q = "select * from events where id = $1"') == ["events"]
    assert find_forbidden_sql_tables('q = "update stands set name = $1"') == ["stands"]
    assert find_forbidden_sql_tables('q = "INSERT INTO public.events(name) VALUES ($1)"') == ["public.events"]
    # Positive: รองรับ FOR UPDATE OF, DO UPDATE SET, CTE, ALLOWED_TABLE_FUNCS, stand.*, public.users
    valid_sql = textwrap.dedent('''
        q = """
            WITH active_seats AS (
                SELECT a.row_index, a.col_index
                FROM stand.seat_assignments a
                JOIN stand.layouts l ON l.id = a.layout_id
                JOIN public.users u ON u.id = $1
                WHERE a.valid_to IS NULL
                FOR update OF l
            )
            SELECT * FROM active_seats, jsonb_array_elements($2::jsonb)
        """
        q2 = """
            INSERT INTO stand.roster_members(project_id, student_code)
            VALUES($1, $2)
            ON CONFLICT(project_id, student_code)
            DO update SET fullname = excluded.fullname
        """
    ''')
    assert find_forbidden_sql_tables(valid_sql) == []


def test_migration_031_ddl_stays_in_stand_schema_without_concurrently():
    mig_path = BACKEND / "migrations" / "031_stand_studio_timeline.py"
    text = mig_path.read_text(encoding="utf-8")
    sql_literals = _extract_non_docstring_strings(ast.parse(text))
    combined_sql = "\n".join(sql_literals)
    assert "CONCURRENTLY" not in combined_sql.upper(), "ห้ามใช้ CREATE INDEX CONCURRENTLY ใน core/migrations.py"
    ddl_targets = _DDL_TABLE_RE.findall(combined_sql)
    assert ddl_targets, "ไม่พบ DDL statement ใน 031_stand_studio_timeline.py"
    for target in ddl_targets:
        assert target.lower().startswith("stand."), f"031 DDL นอก schema stand: {target}"


def test_openapi_stand_namespace_and_no_legacy_cheering_paths():
    from main import app

    paths = app.openapi()["paths"]
    stand_paths = [p for p in paths if p.startswith("/api/v1/stand")]
    assert stand_paths, "ไม่พบ endpoint ของ stand ใน OpenAPI"
    assert "/api/v1/stand/projects" in paths

    forbidden_legacy_segments = ("/sections", "/props", "/actions", "/cheering-live", "/my-cues")
    non_stand_paths = [p for p in paths if not p.startswith("/api/v1/stand")]
    for path in non_stand_paths:
        for seg in forbidden_legacy_segments:
            assert seg not in path, f"พบเส้นทาง cheering เก่านอก /api/v1/stand: {path}"


def test_designer_has_stand_live_permission():
    clear_role_cache()
    assert "STAND_LIVE" in role_permissions("designer")
    assert "STAND_LIVE" in role_permissions("staff")
    assert "STAND_LIVE" in role_permissions("head")
    assert "STAND_LIVE" not in role_permissions("student")


@pytest.mark.asyncio
async def test_rollout_repair_and_activation_fence_idempotent(db_pool, client, designer):
    base = "/api/v1/stand"
    headers = {"Authorization": f"Bearer {designer['token']}"}
    project = client.post(f"{base}/projects", headers=headers, json={"name": "Rollout"}).json()
    layout = client.post(
        f"{base}/projects/{project['id']}/layouts",
        headers=headers,
        json={"name": "Main", "rows": 1, "cols": 2},
    ).json()

    async with db_pool.acquire() as conn:
        dup_id = str(uuid4())
        valid_id = str(uuid4())
        # Insert 3 released songs: 1 valid, 1 missing release_id, 1 duplicate release_id
        s_valid = await conn.fetchval(
            """
            INSERT INTO stand.songs(project_id, layout_id, code, title, release, status)
            VALUES($1, $2, 'c1', 'Valid', $3::jsonb, 'published') RETURNING id
            """,
            project["id"],
            layout["id"],
            f'{{"release_id":"{valid_id}","sheet":{{"title":"Valid","cues":[]}},"frames":[]}}',
        )
        s_missing = await conn.fetchval(
            """
            INSERT INTO stand.songs(project_id, layout_id, code, title, release, status)
            VALUES($1, $2, 'c2', 'Missing', '{"sheet":{"title":"Missing","cues":[]},"frames":[]}'::jsonb, 'published')
            RETURNING id
            """,
            project["id"],
            layout["id"],
        )
        s_dup1 = await conn.fetchval(
            """
            INSERT INTO stand.songs(project_id, layout_id, code, title, release, status)
            VALUES($1, $2, 'c3', 'Dup1', $3::jsonb, 'published') RETURNING id
            """,
            project["id"],
            layout["id"],
            f'{{"release_id":"{dup_id}","sheet":{{"title":"Dup1","cues":[]}},"frames":[]}}',
        )
        s_dup2 = await conn.fetchval(
            """
            INSERT INTO stand.songs(project_id, layout_id, code, title, release, status)
            VALUES($1, $2, 'c4', 'Dup2', $3::jsonb, 'published') RETURNING id
            """,
            project["id"],
            layout["id"],
            f'{{"release_id":"{dup_id}","sheet":{{"title":"Dup2","cues":[]}},"frames":[]}}',
        )

        # Activation gate must fail before repair
        with pytest.raises(StandError) as exc_before:
            await verify_031_activation_ready(conn)
        assert exc_before.value.code == "ERR-STAND-ACTIVATION-BLOCKED"

        # Repair pass 1
        r1 = await repair_release_ids(conn)
        assert r1["total_releases"] == 4
        assert r1["preserved"] == 2  # s_valid + first dup (s_dup1)
        assert r1["repaired"] == 2
        assert set(r1["repaired_song_ids"]) == {s_missing, s_dup2}

        ids_after_r1 = {
            r["id"]: r["rid"]
            for r in await conn.fetch(
                "SELECT id, release->>'release_id' AS rid FROM stand.songs WHERE release IS NOT NULL"
            )
        }
        assert ids_after_r1[s_valid] == valid_id
        assert ids_after_r1[s_dup1] == dup_id
        assert is_valid_uuid4(ids_after_r1[s_missing])
        assert is_valid_uuid4(ids_after_r1[s_dup2])
        assert len(set(ids_after_r1.values())) == 4

        # Repair pass 2 must be a complete no-op
        r2 = await repair_release_ids(conn)
        assert r2["repaired"] == 0
        assert r2["preserved"] == 4

        # Activation gate fails when legacy writers remain, passes when 0
        with pytest.raises(StandError):
            await verify_031_activation_ready(conn, active_legacy_writers=1)
        ok_report = await verify_031_activation_ready(conn, active_legacy_writers=0)
        assert ok_report["ok"] is True
        assert ok_report["migration_031_applied"] is True
