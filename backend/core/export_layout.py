"""ค่าคงที่ร่วมของกริด Export A4 — 3 คอลัมน์ × 4 แถว = 12 ช่อง/หน้า

ใช้กับ "ใบโค้ดรายคน" ใน `services/export_sheet.py` · "แผ่นรวมภาพโค้ด" ใช้ 2×6
(ค่าของตัวเองอยู่ใน export_sheet) แต่ยังใช้จำนวน 12 ช่อง/หน้าเท่ากัน
"""

EXPORT_COLS = 3
EXPORT_ROWS = 4
EXPORT_CELLS_PER_PAGE = EXPORT_COLS * EXPORT_ROWS  # 12
