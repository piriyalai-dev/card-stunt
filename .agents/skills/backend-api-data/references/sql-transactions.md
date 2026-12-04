# SQL และ transaction

## Parameters

- ใช้ placeholders ของ asyncpg กับค่าทุกตัว. เริ่มที่ `$1` ของแต่ละ statement และให้ highest index ตรงกับจำนวน arguments. placeholder ที่อ้างซ้ำใช้ argument เดิมได้.
- ให้ PostgreSQL เห็น type ชัดเมื่อ argument ถูกใช้คนละชนิด หรืออยู่ใน expression ที่ infer ไม่ได้ เช่น `SELECT DISTINCT`. ส่ง parameter เท่าที่ statement ที่ประกอบจริงใช้.
- ให้ count และ list มี parameter lists แยกกัน. PATCH ใช้ allowlist ของคอลัมน์ คง parameter ของ WHERE ไว้ตรงตำแหน่ง และอัปเดตเฉพาะค่าที่ส่งมา.
- Decode JSONB เมื่อ driver คืน string ก่อนส่งต่อเป็น dict/list. ตรวจชนิดที่ asyncpg คืนจาก system catalogs ก่อนเทียบ เช่น `pg_trigger.tgenabled` อาจเป็น bytes.

## Transactions

- Reuse `conn` ของ caller ขณะถือ connection หรือ transaction. หลีกเลี่ยงการ acquire ซ้อนและการยิงคำสั่งพร้อมกันบน connection เดียว. ล็อกแถวที่ต้องใช้ใน read-then-write ด้วย `FOR UPDATE`.
- ใช้ `ON CONFLICT` สำหรับ upsert ที่ต้อง atomic. ตรวจ predicate ของ partial unique index และความหมายของค่าที่เป็น NULL.
- ถ้า operation ที่แตะ DDL ใช้ advisory lock ให้ล็อกเป็นคำสั่งแรกใน transaction ก่อนจับ table locks.
- ใช้ fallback สำหรับชื่อ snapshot ที่ยังต้องแสดงเมื่อผู้ใช้ถูกลบหรือเปลี่ยนชื่อ. แปลง `entity_id` เป็น string ที่ขอบ audit; ใช้คอลัมน์ตามชนิดจริงในตารางต้นทาง.

## Pagination and time

- ใส่ลำดับ tie-breaker ที่ unique. `CURRENT_TIMESTAMP` คงที่ตลอด transaction จึงเกิด timestamp ซ้ำได้. ใช้ cursor ที่รวม tie-breaker สำหรับประวัติที่เพิ่มตลอด.
- Count แบบแยกช่วยคืน total ได้แม้หน้าที่ขอว่าง. Escape wildcard ของ `ILIKE` เมื่อ UI ให้ค้นคำตามตัวอักษร. กรอง soft-deleted rows ตามสัญญาของ query.
- เมื่อขอบเขตเป็นวันที่ท้องถิ่น ใช้ขอบเขตแบบครึ่งเปิดใน `Asia/Bangkok`; วันสิ้นสุดแบบรวมวันให้คำนวณขอบบนจากวันถัดไป.
