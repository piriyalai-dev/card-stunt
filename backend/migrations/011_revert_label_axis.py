"""
011 — คืนค่าป้ายที่นั่งกลับ: rows = ตัวอักษร, cols = ตัวเลข (undo migration 010)

migration 010 สลับแกนผิด (ไปอิงคำอธิบายที่คลาดเคลื่อน) แล้วถูก revert โค้ดกลับ
แต่ 010 อาจรันไปแล้วบน DB ที่มีข้อมูล ⇒ ต้องสลับ **ข้อมูล** กลับด้วย

เดิมถูกต้องอยู่แล้ว: rows (แกนลึก 9) → ตัวอักษร A..I, cols (แกนกว้าง 33) → ตัวเลข 1..33
⇒ ป้ายที่นั่ง "A1" = แถว A + หลัก 1
"""
VERSION = "011_revert_label_axis"
DESCRIPTION = "คืนป้ายที่นั่ง: rows=alpha, cols=numeric (undo 010)"


def _alpha(n: int) -> str:
    """0 → A, 25 → Z, 26 → AA ... (ตรงกับ core.grid._alpha)."""
    s = ""
    n += 1
    while n > 0:
        n, rem = divmod(n - 1, 26)
        s = chr(ord("A") + rem) + s
    return s


async def upgrade(conn) -> None:
    # 1. คืน default คอลัมน์
    await conn.execute("ALTER TABLE stands ALTER COLUMN row_label_style SET DEFAULT 'alpha'")
    await conn.execute("ALTER TABLE stands ALTER COLUMN col_label_style SET DEFAULT 'numeric'")

    # 2. สลับ stands ที่ migration 010 เคยสลับไว้ (numeric/alpha) → กลับเป็น (alpha/numeric)
    await conn.execute(
        "UPDATE stands SET row_label_style = 'alpha', col_label_style = 'numeric'"
        " WHERE row_label_style = 'numeric' AND col_label_style = 'alpha'"
    )

    # 3. recompute ป้ายที่นั่งที่ denormalize ไว้ให้ตรง (rows=alpha, cols=numeric)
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
