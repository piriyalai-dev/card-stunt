# Docker Swarm

## Environment and health

- ใช้ `ENV_NAME` จาก environment ของ stack. Compose app/infra ระบุ image, named volumes และ `pixelstand-internal-${ENV_NAME}`; migration หรือ rebrand ต้องรักษา identifiers ของข้อมูลเดิม. อ่านชื่อ DB/user จาก config ของ stack ที่เลือก.
- Render/configure environment ให้เรียบร้อยก่อน `docker stack deploy`. ระบุ logical volume key คงที่และ interpolate ที่ชื่อจริง. เมื่อแก้ `env_file` ให้ deploy service spec ใหม่เพราะ container restart ยังใช้ค่าที่ snapshot ไว้.
- ตรวจ service และ task ตามชื่อเต็ม. หลาย `name` filters อาจใช้ OR และชื่อ Swarm task มี suffix. ถ้าสคริปต์ deploy อัปเดตตัวเอง ให้เรียก revision ใหม่ใน process แยก.
- `/health` ของ backend คืน 503 เมื่อ query ทดสอบ DB ล้ม. Frontend compose probe ใช้ `127.0.0.1` ให้ตรง nginx IPv4 listener. แยก proxy routing จาก app ด้วยการเทียบ known route, control route, status และ content type.

## Static delivery

- `frontend/Dockerfile` แยก hashed assets แบบ immutable จาก HTML และ cleanup script ที่ต้องสด. ตรวจ cache headers และ content type ที่ origin และที่ proxy/CDN. 200 จาก SPA fallback อาจเป็น HTML สำหรับไฟล์ที่ไม่มีอยู่.
- ตรวจว่า artifact ถูก deploy แล้วก่อนเปิด asset URL ผ่าน CDN. ตรวจ cache policy ที่ใช้อยู่และ URL ของ artifact จริงเมื่อผลจาก CDN ต่างจาก origin.

## Compatibility and data

- เทียบ API ของ backend ใหม่กับ frontend/worker ที่ยังรันอยู่. ก่อน rollback ให้ตรวจการอ่านและเขียนของ image เดิมบน schema ใหม่ รวม constraints, indexes และ conflicts. Migration ที่เพิ่มอย่างเดียวมักเข้ากันได้ แต่ต้องพิสูจน์กับ contract เดิม.
- สำหรับ backup ตรวจชื่อ container และ database ให้ตรง environment และ validate archive ด้วย `pg_restore --list`. ส่ง credential จาก environment ภายใน container และจำกัดสิทธิ์ไฟล์ secrets.
- เมื่อ shell ด้านนอกกำลังอ่าน heredoc ให้หลีกเลี่ยงการให้ process ลูกแย่ง stdin. หากคำสั่งใน container ตั้งใจอ่าน input จาก host ให้เปิด stdin ด้วย `-i` หรือส่งไฟล์ไปยัง path ที่ใช้ได้จาก container. ตรวจ exit status และผลลัพธ์ที่เกิดขึ้นจริง.
- เช็ก shell ของ host ก่อนใช้ syntax เฉพาะ Bash. เชื่อมต่อจาก proxy ที่เชื่อถือได้ตาม config จริงก่อนใช้ forwarded client headers.
