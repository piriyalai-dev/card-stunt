# Fonts

| ไฟล์ | ใช้ทำอะไร | license |
|---|---|---|
| `NotoSansThai.ttf` | วาดข้อความไทยใน PDF export (Pillow + Raqm) และ fallback ของป้ายชื่อ | SIL Open Font License 1.1 — © Google LLC |
| `Prompt-Bold.ttf` | ฟอนต์ไทยหลักของป้ายชื่อ Pixel Crew (ชื่อนักเรียน/ชั้น/เลขที่) | SIL Open Font License 1.1 — © 2015 Cadson Demak |
| `ChakraPetch-Bold.ttf` | ฟอนต์อังกฤษ/ไทยของป้ายชื่อ (POSITION, ชื่องาน) | SIL Open Font License 1.1 — © 2018 The Chakra Petch Project Authors |
| `OFL-Prompt.txt`, `OFL-ChakraPetch.txt` | ข้อความ license ของฟอนต์ที่เพิ่ม | — |

ไฟล์ `NotoSansThai.ttf` ถูกคัดลอกมาจาก `~/.local/share/fonts/NotoSansThai.ttf` ของเครื่อง dev
เพื่อให้ Docker image มีฟอนต์เดียวกับที่ใช้ทดสอบ · ห้ามลบ — `services/export_builders.py`
จะ fallback ไป DejaVu (ไม่มีสระ/วรรณยุกต์ไทยครบ) ถ้าไม่พบไฟล์นี้

`Prompt-Bold.ttf` และ `ChakraPetch-Bold.ttf` ดาวน์โหลดจาก Google Fonts repository
(`ofl/prompt`, `ofl/chakrapetch`) — ใช้โดย `services/badge_render.py` ผ่าน `_font_data_uri()`
(ฝัง base64 ใน HTML ที่ส่งให้ Gotenberg) · อัปเดตฟอนต์เมื่อต้องการเปลี่ยนดีไซน์ป้ายชื่อเท่านั้น
