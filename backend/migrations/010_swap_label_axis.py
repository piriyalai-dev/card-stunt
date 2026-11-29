"""
010 — สลับแกนป้ายที่นั่ง: แถว = ตัวเลข, หลัก/ที่นั่ง = ตัวอักษร

เดิม (ก่อนนี้) มาตรฐานเป็น: rows (แกนลึก 9) → ตัวอักษร A..I, cols (แกนกว้าง 33) → ตัวเลข 1..33
แก้เป็น: rows (แกนลึก 9) → ตัวเลข 1..9, cols (แกนกว้าง 33) → ตัวอักษร A..AG

⇒ ป้ายที่นั่งอ่านแบบ "A1" = หลัก A (ซ้าย→ขวา) + แถว 1 (หน้า→หลัง) ตรงตามแถวหน้ากระดาน

⚠️ เขียน idempotent: เปลี่ยน default คอลัมน์ + สลับเฉพาะ stands ที่ยังใช้ default เดิม
   (row=alpha, col=numeric) — ไม่แตะ stands ที่ผู้ใช้ตั้งค่าเองเป็นอย่างอื่น
   แล้ว recompute ป้ายที่นั่ง (seat_rosters.row_label/seat_label) ที่ denormalize ไว้ให้ตรงแกนใหม่
"""
VERSION = "010_swap_label_axis"
DESCRIPTION = "สลับ default row/col label: rows=numeric, cols=alpha"


def _alpha(n: int) -> str:
    """0 → A, 25 → Z, 26 → AA ... (ตรงกับ core.grid._alpha)."""
    s = ""
    n += 1
    while n > 0:
        n, rem = divmod(n - 1, 26)
        s = chr(ord("A") + rem) + s
    return s


async def upgrade(conn) -> None:
    # 1. เปลี่ยน default ใหม่ (มีผลกับ stand ที่สร้างใหม่)
    await conn.execute("ALTER TABLE stands ALTER COLUMN row_label_style SET DEFAULT 'numeric'")
    await conn.execute("ALTER TABLE stands ALTER COLUMN col_label_style SET DEFAULT 'alpha'")

    # 2. สลับ stands ที่ยังใช้ default เดิม (row=alpha, col=numeric) → (numeric, alpha)
    await conn.execute(
        "UPDATE stands SET row_label_style = 'numeric', col_label_style = 'alpha'"
        " WHERE row_label_style = 'alpha' AND col_label_style = 'numeric'"
    )

    # 3. recompute ป้ายที่นั่งที่ denormalize ไว้ให้ตรงแกนใหม่ (อิง style หลัง swap ของแต่ละ stand)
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
