---
name: swarm-operations
description: Diagnose Pixel Stand's Docker Swarm services, health checks, static delivery, deployment compatibility, and ARQ export worker. Use when working on Compose, nginx, deploy or rollback checks, backups, Redis, or worker lifecycle.
---

# Swarm และ worker

อ่าน compose ของ revision ที่จะ deploy และตรวจ `ENV_NAME` ก่อนใช้ชื่อ service, network หรือ volume. เทียบ backend, frontend, worker และ schema ที่กำลังรันกับ revision เป้าหมาย.

- [Swarm](references/swarm.md) สำหรับ environment, health checks, rollback, static delivery และ backups
- [ARQ](references/queues.md) สำหรับสถานะ job, queue name, logging และ health
