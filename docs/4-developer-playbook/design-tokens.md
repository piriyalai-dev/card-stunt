# Design tokens

## Success colors

`frontend/tailwind.config.js` เป็นแหล่งค่าที่ใช้ build. ใช้ชื่อ token ใน UI ตามบทบาทของสี

| Token | ค่า | ความหมายในการเปลี่ยน theme |
|---|---|---|
| `ok` (DEFAULT) | `#15803D` | สี success เดิม |
| `ok-strong` | `#047857` | สี emerald เข้ม ใช้แยกจากค่า default |
| `ok-faint` | `#ECFDF5` | พื้นอ่อน emerald |
| `ok-soft` | `#F0FDF4` | พื้นอ่อนเดิม |

ทั้งสองคู่มีค่าต่างกันและยังใช้เป็นคนละ token. เมื่อต้องการรวมค่า ให้ตรวจผู้ใช้ token และเปรียบเทียบภาพก่อนและหลังในหน้าที่ได้รับผลกระทบก่อนตัดสินใจ.
