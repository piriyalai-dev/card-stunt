# HTTP และ Pydantic

## HTTP contracts

- Router ใช้ `routers/_common.py` แปลง domain exceptions. แยก input validation ของ FastAPI/Pydantic (422) จาก service validation (400).
- กำหนด `response_model` ให้ตรงผลจริง รวมค่าที่อาจเป็น `None` เช่น `PublicSeatStunt.plate` เมื่อฉากยังไม่มีกริด. ทดสอบ payload กรณีดังกล่าว แม้ browser จะรายงาน error จาก 500/CORS เพียงว่า Network Error.
- Encode ค่า enum ที่กำหนดแน่นอนด้วย `Literal` หรือ enum. ให้ 201 สื่อว่ามี record ใหม่จริงเมื่อ endpoint แยกผล create ออกจาก existing.
- ให้ preview และ action รับค่าขอบเขตและตัวเลือกชุดเดียวกัน. ถ้า background task สำคัญถูกสร้างใน process ให้จัดการการสิ้นสุดและบันทึก exception ของ task.

## Request handling

- สำหรับ PATCH ใช้ `model_dump(exclude_unset=True)` และรักษาความหมายของ `null` แบบชัดเจนใน field ที่ล้างได้. จำกัดคอลัมน์ตาม schema และ allowlist ของ service.
- เปรียบเทียบ datetime ที่ deserialize แล้วในการทดสอบ เพราะ UTC อาจ serialize เป็น `Z` หรือ `+00:00`.
- Upload ที่ใช้ `UploadFile` หรือ `Form` ต้องมี `python-multipart`. ใช้ multipart ที่ขอบ client หาก axios instance ตั้ง JSON เป็นค่าเริ่มต้น.
