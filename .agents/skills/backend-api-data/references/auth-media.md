# Auth, audit และ media

## Auth and permissions

- ใช้ identity ที่ตรวจจาก token และ role ปัจจุบันใน DB. ใช้ `backend/core/rbac.py` กับ `backend/config/roles.json`; เลือก `require_event_permission` กับงานที่ต้องใช้กติกา event และตรวจเงื่อนไขของ API จริงในการทำ route/menu gate.
- หาสัญญา auth จาก router/dependency ของ endpoint. เมื่อ endpoint ใช้ร่วมกัน ให้ส่ง context ของผู้เรียกชัดเจนและจำกัดข้อมูลเฉพาะผู้ใช้เป็นค่าเริ่มต้น.
- ป้องกันการเปิดเผยว่าบัญชีใดมีอยู่ผ่านข้อความ auth error. ตรวจสิทธิ์ผู้นำเข้าจาก session; payload และไฟล์อัปโหลดเป็น input ที่ต้อง validate. เมื่อเพิ่มช่องลิงก์ ให้ validate scheme ตาม contract และ render user input เป็นข้อความ.
- หากมี flow bootstrap/password เพิ่มเติม ให้ seed แบบ idempotent และจำกัดสิทธิ์. ตรวจ session ปัจจุบันใน [Developer playbook](../../../../docs/4-developer-playbook/README.md#authentication-sessions).

## Audit and media

- เขียน mutation audit ด้วย connection เดียวกับ transaction และใช้ request context สำหรับข้อมูลประกอบที่ middleware จัดให้. ตรวจ actor/subject, action และผลลัพธ์ที่ถูกบันทึก.
- Pixel Stand ผูก media signature กับ path หรือ preview subject และเวลาหมดอายุใน `backend/core/media.py`. ให้ endpoint ที่ออกลิงก์ตรวจสิทธิ์ก่อนเซ็นและตรวจ path ที่จุดเสิร์ฟ. หาก URL ของ endpoint ใดผูกผู้ดู ให้แยก cache ตามผู้ดู.
- ให้การลบ media ตามหลังการ commit ของการลบใน DB. สำหรับ overlay ที่วาดลง canvas ให้ตั้ง `crossOrigin` ก่อน `src`.
