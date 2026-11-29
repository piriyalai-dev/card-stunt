"""
012 — แถว (rows) = ตัวเลข 1.. · หลัก/ที่นั่ง (cols) = ตัวอักษร A..

มาตรฐานที่ถูก: ป้ายที่นั่งอ่านแบบ "A1" = หลัก A (ซ้าย→ขวา) + แถว 1 (หน้า→หลัง)
⇒ row_label_style = 'numeric' (แถว 1, 2, 3...) · col_label_style = 'alpha' (ที่นั่ง A, B, C...)
"""
VERSION = "012_numeric_rows_alpha_cols"
DESCRIPTION = "rows=numeric (แถว 1..), cols=alpha (ที่นั่ง A..)"


def _alpha(n: int) -> str:
    """0 → A, 25 → Z, 26 → AA ... (ตรงกับ core.grid._alpha)."""
    s = ""
    n += 1
    while n > 0:
        n, rem = divmod(n - 1, 26)
        s = chr(ord("A") + rem) + s
    return s


async def upgrade(conn) -> None:
    # 1. เปลี่ยน default ใหม่
    await conn.execute("ALTER TABLE stands ALTER COLUMN row_label_style SET DEFAULT 'numeric'")
    await conn.execute("ALTER TABLE stands ALTER COLUMN col_label_style SET DEFAULT 'alpha'")

    # 2. แก้ stands เดิม: row alpha→numeric, col numeric→alpha
    await conn.execute(
        "UPDATE stands SET row_label_style = 'numeric' WHERE row_label_style = 'alpha'"
    )
    await conn.execute(
        "UPDATE stands SET col_label_style = 'alpha' WHERE col_label_style = 'numeric'"
    )

    # 3. recompute ป้ายที่นั่งที่ denormalize ไว้ให้ตรง
    stands = await conn.fetch(
        "SELECT id, row_label_style, col_label_style, row_label_prefix, col_label_prefix FROM stands"
    )
    for stand in stands:
        rows = await conn.fetch(
            "SELECT id, row_index, col_index FROM seat_rosters"
            " WHERE stand_id = $1 AND deleted_at IS NULL",
            stand["id"],
        )
        for row in rows:
            if stand["row_label_style"] == "alpha":
                row_label = stand["row_label_prefix"] + _alpha(row["row_index"])
            else:
                row_label = stand["row_label_prefix"] + str(row["row_index"] + 1)
            if stand["col_label_style"] == "alpha":
                seat_label = stand["col_label_prefix"] + _alpha(row["col_index"])
            else:
                seat_label = stand["col_label_prefix"] + str(row["col_index"] + 1)
            await conn.execute(
                "UPDATE seat_rosters SET row_label = $1, seat_label = $2 WHERE id = $3",
                row_label, seat_label, row["id"],
            )
