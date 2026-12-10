"""
034 — เก็บโค้ดที่เลือก/ลำดับของ export "แผ่นโค้ด" (sheet)

- `export_jobs.sheet_stunt_ids INT[]` = รายการ stunt id ตามลำดับที่จะพิมพ์บนแผ่น
  · NULL = job เก่า/ไม่ได้ระบุ → ใช้ fallback `is_main` + published เหมือนเดิม
  · array รักษาลำดับ (Postgres array มี order) → ใช้ทั้งพิมพ์และ prefill ครั้งถัดไป
"""
VERSION = "034_export_sheet_selection"
DESCRIPTION = "export_jobs.sheet_stunt_ids — เลือก/จัดลำดับโค้ดของแผ่นโค้ด"


async def upgrade(conn) -> None:
    await conn.execute(
        "ALTER TABLE export_jobs ADD COLUMN IF NOT EXISTS sheet_stunt_ids INT[]"
    )
