# Redis และ ARQ export worker

## Job lifecycle

- ตามจาก `backend/services/exports_service.py` ไปยัง `backend/workers/export_worker.py`. จุด enqueue อยู่หลัง commit. งานที่ Redis ยังรับไม่ได้คงเป็น `queued` และ retry ผ่าน endpoint ได้ ส่วนงาน `running` จะถูกปฏิเสธ. ทุก enqueue ใช้ ARQ job ID ใหม่ จึงต้องตรวจการเรียกซ้ำจากสถานะและไฟล์ใน DB ด้วย. ปัจจุบัน worker startup เตรียม DB; หากเพิ่ม recovery ต้องระบุว่าคืนงานสถานะใดและป้องกัน enqueue ซ้ำอย่างไร.
- ตรวจให้ producer และ worker ชี้ Redis DB และ queue เดียวกัน. แยก queue เมื่อตั้ง worker ใหม่ที่รับงานคนละชุด. อ่านชื่อจริงจาก worker settings และ compose.

## Worker health

- ตรวจ task status, log startup และ job ที่ผ่าน worker จนได้ไฟล์จริง. ชื่อและ TTL ของ Redis ARQ health key ขึ้นกับ queue และ worker lifecycle.
- ยืนยัน logging config ของ process worker เมื่อคาดว่าจะเห็น INFO. ใช้ job ID เชื่อม log ของ API, queue และผลที่บันทึกใน DB.
