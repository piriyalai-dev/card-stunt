"""Grid helpers ของ stand — flat array ยาว rows*cols, ค่า = prop id หรือ null.

⚠️ เขียนใหม่สำหรับ stand โดยเฉพาะ — ห้าม import `core.grid` ของ Pixel (5×5 plates)
"""

import hashlib
import json


class GridValidationError(ValueError):
    pass


def validate_grid(
    values,
    rows: int,
    cols: int,
    valid_prop_ids: set[int] | None = None,
) -> list:
    """ตรวจว่า grid เป็น list ยาว rows*cols และค่าทุกตัวเป็น prop id ที่มีจริง/null."""
    if not isinstance(values, list):
        raise GridValidationError("grid ต้องเป็น list")
    if len(values) != rows * cols:
        raise GridValidationError(
            f"grid ยาวไม่ตรง: ได้ {len(values)} ต้องการ {rows * cols}"
        )
    for value in values:
        if value is None:
            continue
        if isinstance(value, bool) or not isinstance(value, int):
            raise GridValidationError("ค่าใน grid ต้องเป็นจำนวนเต็มหรือ null")
        if valid_prop_ids is not None and value not in valid_prop_ids:
            raise GridValidationError(f"ไม่พบ prop id {value} ในโปรเจกต์")
    return values


def canonical_grid_json(values) -> str:
    """JSON แบบ canonical (ไม่มีช่องว่าง, คงลำดับ) สำหรับ hash."""
    return json.dumps(values, separators=(",", ":"), ensure_ascii=False)


def content_hash(values) -> str:
    return hashlib.sha256(canonical_grid_json(values).encode("utf-8")).hexdigest()


def is_single_grid(values) -> bool:
    return isinstance(values, list) and all(v is None or isinstance(v, int) for v in values)
