# pytest และ DB

## Integration and fixtures

- ใช้ `docker compose -f docker-compose.test.yml run --rm test_runner` กับ DB/Redis test. ตรวจ port mapping ใน compose เมื่อรันจาก host เพราะ service port ภายในอาจต่างกัน. ให้ fixture คืน IDs และ session ที่สร้างจริง.
- ตรวจผลใน DB ด้วย query ที่เป็นอิสระจาก service. สำหรับ soft delete ให้ตรวจ timestamp. เมื่อต้องรักษา count ข้าม endpoints ให้เทียบ values/filter ทีละ field ด้วยข้อมูลที่ตั้งใจทำให้กรณีผิดแยกออกได้.
- ใช้ DB และ schema สุ่มตาม test harness. เมื่อเทสต์ถอย schema เพื่อทดสอบ upgrade ให้ restore schema ล่าสุดใน teardown แม้ assertion จะ fail.
- Mock ตรงขอบ process เท่าที่จำเป็น. ใช้ session และ permission check จริงเมื่อเทสต์ auth/RBAC และแยก service 400 จาก request 422. ตรวจทั้ง status และผลที่อธิบายว่า fail จากกฎที่ตั้งใจทดสอบ.

## Error paths and streams

- ใช้ test case ที่เข้าถึง error branch จริง. เทสต์ที่ผ่านก่อนและหลังแก้อาจกำลังไปผิด branch. ใช้ revision แยกหรือเปลี่ยน implementation เฉพาะจุดใน worktree ชั่วคราวเพื่อยืนยันว่า assertion จับพฤติกรรมได้.
- แยก logic ที่ใช้จำแนกสถานะเป็น pure function หากต้องทดสอบ decision tree โดยตรง. สำหรับ SSE แบบไม่สิ้นสุด ให้ทดสอบ ASGI messages แบบจำกัดเวลาและยกเลิก stream หลังได้ข้อความที่ต้องการ. HTTP status สามารถมาถึงก่อน body.
