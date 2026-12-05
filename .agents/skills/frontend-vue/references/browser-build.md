# Browser และ Vite

## API and assets

- ตรวจ API prefix และ base URL ของ client จริง. ให้ public viewer ใช้ client ของ viewer ที่จัดการ error ตาม flow ของผู้ชม เพราะ client admin มี interceptor ที่ redirect เมื่อได้ 401.
- หลังเริ่ม download ให้เลื่อน `URL.revokeObjectURL` จน browser มีโอกาสอ่าน URL. สำหรับข้อความที่ browser อ่านโดยตรง ให้ประกาศ UTF-8 ใน response/document.
- `__BUILD_ID__` ใช้ version URL ของ iframe Stadium Preview. `__APP_VERSION__` ใช้เวอร์ชันจาก package manifest สำหรับแสดงเวอร์ชันแอป.
- Vite ประมวลผล `new URL(..., import.meta.url)` ของ Web Worker เทียบกับตำแหน่ง SFC ต้นทาง. ทดสอบด้วย production build และให้ producer/consumer ส่ง URL ที่สร้างขึ้นจริงให้กัน.
- ตรวจ Tailwind token จาก computed style หรือภาพที่ render แล้ว. ไฟล์ CSS ที่ build อาจ serialize utility เป็น RGB จึงใช้จำนวนครั้งที่พบ hex เป็นหลักฐานเพียงอย่างเดียวไม่ได้.

## Service worker cleanup

`frontend/public/sw.js` และ startup ใน `frontend/src/main.ts` เป็นส่วนของการปลด registration/cache รุ่นเก่า. Viewer data cache อยู่ใน client ของ viewer. เมื่อแตะ static delivery ให้ตรวจการ revalidate ของ HTML และ cleanup script รวมถึง behavior เมื่อ asset ที่ขอไม่มีอยู่. ดู [Static delivery](../../swarm-operations/references/swarm.md#static-delivery) สำหรับ Nginx และ CDN.
