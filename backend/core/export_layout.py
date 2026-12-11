"""ค่าคงที่ร่วมของกริด Export A4 — 3 คอลัมน์ × 4 แถว = 12 ช่อง/หน้า

ใช้ร่วมกันระหว่าง "แผ่นโค้ด" (`services/export_sheet.py`) และ "โพยรายที่นั่ง"
(`services/export_builders.build_pdf`) เพื่อไม่ให้ layout สองฝั่งหลุดกัน
"""

EXPORT_COLS = 3
EXPORT_ROWS = 4
EXPORT_CELLS_PER_PAGE = EXPORT_COLS * EXPORT_ROWS  # 12
