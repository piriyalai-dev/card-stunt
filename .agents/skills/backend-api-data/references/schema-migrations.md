# Schema และ migration

## Existing data

- เพิ่ม migration ตามรูปแบบ `backend/migrations/NNN_*.py` และดูขั้นตอน bootstrap/upgrade ใน `backend/core/init_db.py` กับ `backend/core/migrations.py`. ทดสอบทั้ง DB ใหม่และ DB ที่มี schema เก่า ก่อนใช้ index หรือคอลัมน์ใหม่.
- เพิ่มตารางที่ test harness ต้อง clean ใน `backend/tests/conftest.py`. ถ้า batch retry หลัง rollback ให้คืนตัวนับและทิ้ง IDs ที่ cache จาก transaction ที่ rollback.
- รักษาประวัติ audit เมื่อ record ต้นทางถูกลบ. ตรวจ FK และ on-delete policy ใน migration จริง. หาก soft delete กับสถานะงานมีอิสระต่อกัน ให้ใช้ predicate และ timestamp ที่รักษาทั้งสองมิติเมื่อ restore.

## Index and constraints

- อ่าน SQL ใน migration จริงเพื่อประเมินความเข้ากันได้. ตรวจความกว้าง, CHECK, NOT NULL, index predicate และค่าที่ image เดิมส่ง. ค่า status จะปลด unique constraint ได้เมื่อ predicate ตัดค่านั้นออกจริง.
- ถ้า partial unique index เปลี่ยนคีย์หรือ predicate ให้ทดสอบ `ON CONFLICT` ของทั้ง image เดิมและ image ใหม่บน schema ใหม่ก่อนอ้างว่า rollback ได้.
