# Vue UI และ forms

## Layout and interaction

- ใช้ shared UI components และ design tokens. แยกสี focus, error และ success ตามความหมาย. ก่อนเปลี่ยนสีที่ผู้ใช้เห็น ดู [ค่าและเงื่อนไขทบทวนโทเคนสี](../../../../docs/4-developer-playbook/design-tokens.md).
- ให้ transition อยู่รอบเนื้อหาที่เปลี่ยน. ตรวจ `overflow` ของบรรพบุรุษทุกตัวเมื่อ sticky หลุด และตรวจ stacking context ก่อนเพิ่ม z-index.
- `AppSheet` สำหรับเลือกหรือยืนยัน ใช้ `Teleport` ไปที่ body และอยู่เหนือ fixed nav. ให้ฟอร์มอยู่หน้าเต็มพร้อม dirty guards สำหรับ in-app navigation, browser unload และปุ่มออกที่ UI ควบคุม. ตั้ง saved state ก่อน navigate หลัง mutation สำเร็จ.
- บนมือถือให้ input อ่านได้โดยไม่ trigger iOS zoom. ทดสอบ dropdown ใน container ที่ clip, ตารางแคบ, flex item ที่หดจนอ่านไม่ได้ และกริดที่มี label ยาวต่างกัน. ให้ SVG ที่มีรูปทรงสำคัญคง aspect ratio.
- หลังย้ายหรือลบทางเข้าเมนู ให้ลองเข้า route ที่ซ่อนจากเมนูผ่านทางเข้าที่เหลือ. ตรวจ route จริงและ guard เมื่อย้าย UI ระหว่าง EventWorkspace กับ Studio/Converter.

## Forms and state

- Normalize snapshot ตอนเริ่มแก้ไขและใช้รูปแบบเดียวกันตอนสร้าง PATCH. เก็บความต่างระหว่าง `null`, สตริงว่างและ field ที่ไม่ได้ส่ง. Date picker ใช้ค่าท้องถิ่นตามสัญญา field และแยกข้อความ พ.ศ. ที่แสดงออกจาก payload.
- เมื่อหน้าปัจจุบันไม่มีรายการหลัง mutation ให้ loader จัดการกลับหน้าที่มีข้อมูล. แยก error, loading และ empty. สำหรับ polling ให้มี error state และหยุดเมื่อไม่ควร retry. ให้ผล revalidation อัปเดต UI ผ่าน reactive state.
- สร้าง record ก่อน upload ไฟล์ที่ต้องใช้ ID. แยกสถานะ upload ออกจาก saved state และหลีกเลี่ยงปุ่มซ้อนลิงก์. เมื่อ signed URL หมดอายุ ให้ขอ URL ใหม่ผ่านเจ้าของข้อมูลและ invalidate cache ตามผู้บริโภคที่เกี่ยวข้อง.
- ใช้ own-property check เมื่อตรวจ query parameter กับ object map. เมื่อจำเป็นต้องเทียบ identity ของ object ใน reactive state ให้ใช้ stable ID หรือเลือก `shallowRef` ที่ขอบที่ตั้งใจเก็บ raw object.
- รักษา type ที่แคบของผู้บริโภคเมื่อเพิ่มสมาชิกใน union. ให้ state เก็บ diagnostics ที่จุดเกิดเหตุเพื่อตรวจกรณีที่ downstream ทำข้อมูลหาย. รอให้ element render ก่อนเริ่ม animation ที่ต้องจับ DOM.

## Studio rendering

- Grid engine อยู่ใน `src/lib/`; geometry ต้องสอดคล้องกับ `backend/core/grid.py`. วาดกริดผ่าน ImageData และ nearest-neighbor. เก็บค่าเซลล์ว่างของ `Int32Array` เป็น `-1` และแปลงเป็น null ที่ขอบ API.
- ใช้ grid endpoints สำหรับ payload เต็ม. รักษาการบันทึก draft แบบ RLE, undo แบบ diff และการส่งผล converter ให้เข้าเป็น undo step เดียวตาม Studio ที่ใช้อยู่.
