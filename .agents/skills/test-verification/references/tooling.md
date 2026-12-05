# Test tooling

## Runs and release checks

- ใช้ worktree แยกเมื่อ test runner bind-mount checkout ที่กำลังใช้งาน หรือต้องเทียบ revision. ให้ cwd และ path ของแต่ละคำสั่งชัดเจน.
- เก็บ exit status ของคำสั่งต้นทางเมื่อ pipe เข้า logger หรือ `tail`. แยก timeout, ยังรันอยู่ และ inspect ไม่ได้จากผลจริงของ session. การถาม PID ไม่สำเร็จอาจเกิดจาก sandbox.
- สคริปต์แก้ไฟล์แบบกลุ่มต้องตรวจจำนวน anchor และตำแหน่งก่อนเขียน. ในการตรวจ input ให้แยก missing entry ออกจาก entry ที่ว่าง. ใช้ multiset หรือการเทียบ semantic content เมื่อจำเป็นต้องพิสูจน์ว่ารายการเดิมไม่หาย.
- สำหรับ release ให้ validate version manifest และ release notes ก่อนสร้าง tag. ใช้ตัวอ่านที่เคารพขอบเขต section และส่ง error ทันทีเมื่อข้อมูลบังคับหาย.
