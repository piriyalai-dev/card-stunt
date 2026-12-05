---
name: test-verification
description: Verify Pixel Stand changes with pytest, Vue type-checking, Vitest, and Playwright. Use when choosing checks, writing regression tests, or diagnosing failures and false positives in local or CI runs.
---

# การทดสอบ Pixel Stand

เริ่มจากเส้นทางจริงที่เปลี่ยนและผู้บริโภคของมัน. ระบุสิ่งที่ควรเสียเมื่อ regression เกิด แล้วใช้ fixture และ assertion ที่สังเกตผลนั้นได้. ใช้คำสั่งและ environment ตาม `.github/workflows/ci-tests.yml`.

- [pytest และ DB](references/backend.md) สำหรับ integration, transactions, fixtures, auth และ SSE
- [Vitest และ Playwright](references/frontend.md) สำหรับ component, navigation, browser และ test doubles
- [คำสั่งและ worktree](references/tooling.md) สำหรับ isolation, exit status และการตรวจ release
