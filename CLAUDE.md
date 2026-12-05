# CLAUDE.md — Pixel Stand (card-stunt)

ระบบแปรอักษรกีฬาสีของโรงเรียน ใช้ FastAPI, PostgreSQL และ Vue 3

## Repo-wide rules

1. ให้ frontend ติดต่อผ่าน API และให้ backend ติดต่อ DB ผ่าน services กับ raw asyncpg. Router รับ input และแปลงผลเป็น HTTP.
2. รักษาสัญญา input/output และ type ของ production. เมื่อ payload เปลี่ยน ให้ปรับ fixture ให้ตรงกับ payload จริง.
3. ค้นผู้เรียกและผู้ใช้ข้อมูลของโมดูลก่อนเปลี่ยนชื่อ รูปแบบข้อมูล หรือพฤติกรรม. ตรวจสัญญาข้ามภาษาและ URL ที่ส่งระหว่าง producer กับ consumer.
4. ตรวจชื่อ field, route, คำสั่ง และจำนวนจาก source/config ของ revision ที่แก้. เมื่อแผนต่างจากโค้ด ให้แจ้งผลกระทบและปรับแผนตามหลักฐาน.
5. จำกัดการแก้และการจัดรูปแบบไว้ที่ไฟล์ที่เกี่ยวกับงาน. ตรวจ diff ก่อน commit.
6. เลือก verification จากเส้นทางที่เปลี่ยนและผู้บริโภคของมัน. งาน frontend ใช้ type-check และ build ร่วมกับเทสต์ที่เกี่ยวข้อง.
7. บันทึกข้อยกเว้นที่ยังมีผลไว้ใกล้กฎหรือส่วนที่พึ่งพามัน พร้อมเหตุผลและเงื่อนไขที่ต้องทบทวน.
8. ตรวจ environment และขอบเขตสิทธิ์ก่อนดำเนินงานกับระบบภายนอก. รักษา credentials ให้อยู่ในระบบที่ใช้งาน.

## Anti-bloat contract

ค้นกฎเดิมและอ่านปลายทางก่อนเพิ่มเอกสาร. ให้แต่ละกฎมีแหล่งอ้างอิงหลักหนึ่งแห่งและใช้ลิงก์เชื่อมจากจุดอื่น. เก็บคำสั่งที่ใช้ตามงานไว้ใน skill, รายละเอียดไว้ใน references และสัญญาผลิตภัณฑ์ไว้ใน domain docs. เพิ่มเฉพาะกฎหรือกับดักที่ยังเปลี่ยนการตัดสินใจในอนาคต. ให้เหตุการณ์เก่าอยู่ใน archive และเก็บ `SKILL.md` แต่ละไฟล์ไม่เกิน 200 บรรทัด.

## เอกสารตามงาน

- [Backend API และ PostgreSQL](.agents/skills/backend-api-data/SKILL.md)
- [Vue, UI และ browser](.agents/skills/frontend-vue/SKILL.md)
- [การทดสอบ](.agents/skills/test-verification/SKILL.md)
- [Swarm และ export worker](.agents/skills/swarm-operations/SKILL.md)
- [Developer playbook](docs/4-developer-playbook/README.md)
- [ระบบแสตนเชียร์ (Cheer Stand)](docs/5-cheer-stand/README.md)
