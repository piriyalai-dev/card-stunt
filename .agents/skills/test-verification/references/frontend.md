# Vitest และ Playwright

## Vitest

- ใช้ `npm run test:unit` กับ type-check และ production build ตาม CI. เมื่อแก้ test ให้รักษา type ของ fixture และเลือก assertion ที่แสดงค่าที่ผิด.
- คืน real timers หลังใช้ fake timers และสะสาง mocks/module state ให้ตรง lifecycle. แยก latch ที่ต้อง reset จาก listener ที่ผูกเพียงครั้งเดียว. หากต้อง mock browser navigation ใน jsdom ให้คืน global หลัง test.
- `router.resolve()` ใช้ตรวจ route record. ใช้ navigation จริงเมื่อเทสต์ redirect และ guard. ใน jsdom ที่ `import.meta.url` ไม่ใช่ file URL ให้ resolve fixture จาก Node ตาม module ที่ใช้งานจริง.
- หาก probe ไม่ให้หลักฐาน ให้ตรวจ reporter ที่ Vitest version ปัจจุบันรองรับและเก็บเฉพาะ assertion ที่ตรวจซ้ำจาก test ได้.

## Playwright

- ใช้ `npm run test:e2e` เพื่อ build และทดสอบ flows ด้วย mock API. ยืนยัน URL/route จริงและ payload ที่ใช้ ก่อนวัดผลการแสดงผล.
- ซ่อน element ด้วย CSS ยังทำให้ selector match ได้. ใช้ locator ตาม role, scope และ visibility เมื่อตัวทดสอบต้องการสิ่งที่ผู้ใช้กดได้. ตรวจ strict mode โดยนับ matches ก่อนสรุปเรื่อง visibility.
- วัด sticky หลัง scroll container อยู่ในตำแหน่งปลายทาง. `fullPage` ไม่ขยาย scroll container ภายใน. ควบคุม hover เมื่อวัด CSS และตรวจเฉพาะ property ที่ utility นั้นกำหนด.
