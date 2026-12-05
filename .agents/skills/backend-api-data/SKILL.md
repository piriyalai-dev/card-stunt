---
name: backend-api-data
description: Work on Pixel Stand's FastAPI routes, Pydantic contracts, asyncpg queries, transactions, permissions, and PostgreSQL migrations. Use when changing backend routes, services, models, auth, media, or persisted data.
---

# Backend API และข้อมูล

เริ่มจาก router, response model และ service ที่ endpoint เรียกจริง. ใช้ exception mapper และ permission helper ของงานนั้น. ให้ส่วนที่อ่านหรือเขียนต่อเนื่องกันใช้ connection และ transaction ตามขอบเขตของ caller.

| งาน | อ่านเมื่อ |
|---|---|
| [SQL และ transaction](references/sql-transactions.md) | แก้ query parameters, pagination, locking, upsert หรือ transaction |
| [HTTP และ Pydantic](references/http-models.md) | แก้ status, upload, serialization, PATCH หรือ response fields |
| [Auth และ media](references/auth-media.md) | เปลี่ยน auth, สิทธิ์, audit หรือ signed URL |
| [Schema และ migration](references/schema-migrations.md) | เปลี่ยน schema, index หรือความเข้ากันได้กับ DB เดิม |
| [Query และตัวนับ](references/queries.md) | แก้รายการที่ต้องนับตรงกับการ์ดหรือตัวกรอง |
