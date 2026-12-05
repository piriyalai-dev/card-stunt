import { test, expect } from '@playwright/test'

/**
 * Real-Backend Browser Compatibility & Cache Security Gate (Phase 1 Subphase 1G / ADR-019).
 *
 * รันเมื่อตั้งค่า STAND_REAL_BACKEND_URL (เช่น http://localhost:8000) โดยไม่ mock /api/v1/stand/**
 * ใช้พิสูจน์ว่า shipped 030 frontend + cache security patch ทำงานกับ FastAPI 031 + PostgreSQL จริง
 */
const REAL_API = process.env.STAND_REAL_BACKEND_URL

test.describe('Phase 1 Real-Backend Compatibility Gate (030 FE x 031 BE)', () => {
  test.skip(!REAL_API, 'Set STAND_REAL_BACKEND_URL to run real-backend Phase 1 browser gate')

  test('shipped 030 dashboard, equipment, song edit/publish, student review & lockdown cache revocation on real 031 backend', async ({
    browser,
    request,
  }) => {
    const apiBase = `${REAL_API}/api/v1`
    const headUserId = Number(process.env.STAND_E2E_HEAD_USER_ID || 0)
    const studentUserId = Number(process.env.STAND_E2E_STUDENT_USER_ID || 0)
    const secondStudentId = Number(process.env.STAND_E2E_SECOND_STUDENT_USER_ID || 0)
    const studentCode = process.env.STAND_E2E_STUDENT_CODE || 'E2E001'
    const secondStudentCode = process.env.STAND_E2E_SECOND_STUDENT_CODE || 'E2E002'
    expect(headUserId).toBeGreaterThan(0)
    expect(studentUserId).toBeGreaterThan(0)
    expect(secondStudentId).toBeGreaterThan(0)
    expect(secondStudentId).not.toBe(studentUserId)

    // 1. Mint real head session cookie in headContext via /auth/test-session
    const headCtx = await browser.newContext()
    const headPage = await headCtx.newPage()
    const headLogin = await headCtx.request.post(`${apiBase}/auth/test-session`, {
      data: { user_id: headUserId },
    })
    expect(headLogin.ok()).toBeTruthy()
    const headToken = (await headLogin.json()).access_token as string
    const headAuth = { Authorization: `Bearer ${headToken}` }

    // Seed project + layout via real 031 API
    const slug = `e2e-real-${Date.now()}`
    const projRes = await request.post(`${apiBase}/stand/projects`, {
      headers: headAuth,
      data: { name: 'Real Backend Gate', slug },
    })
    expect(projRes.status()).toBe(201)
    const project = await projRes.json()
    const layoutRes = await request.post(`${apiBase}/stand/projects/${project.id}/layouts`, {
      headers: headAuth,
      data: { name: 'Main', rows: 1, cols: 2 },
    })
    expect(layoutRes.status()).toBe(201)
    const layout = await layoutRes.json()

    // 2. Phase 2 AnalyticsView (Equipment catalog) + StandView readiness cards on real 031 backend
    await headPage.goto(`/stand/${project.id}/analytics`)
    await expect(headPage.getByText('คลังชนิดอุปกรณ์ของผัง')).toBeVisible()
    await headPage.getByLabel('ชื่ออุปกรณ์').fill('เพลท')
    await headPage.getByRole('button', { name: 'บันทึกชนิดอุปกรณ์' }).click()
    await expect(headPage.getByText('บันทึกอุปกรณ์ "เพลท" แล้ว')).toBeVisible()

    await headPage.goto(`/stand/${project.id}/stand`)
    await expect(headPage.getByText('คลังมี 1 ชนิดอุปกรณ์')).toBeVisible()

    // 3. Phase 2 SongbookView + LegacyCueSheetDrawer + PATCH /meta against real 031 backend
    await headPage.goto(`/stand/${project.id}/songs`)
    await headPage.getByRole('button', { name: '+ สร้างเพลงใหม่ (Legacy)' }).click()
    const drawer = headPage.getByRole('dialog', { name: 'ตัวแก้คิว Legacy' })
    await expect(drawer).toBeVisible()
    await drawer.getByLabel('ชื่อเพลง').fill('เพลงทดสอบจริง')
    await drawer.getByRole('button', { name: 'เพิ่มคิว' }).click()
    await drawer.getByLabel('สัญญาณเริ่ม').fill('เริ่มนับ')
    await drawer.getByRole('button', { name: 'ฝั่งซ้ายของพี่', exact: true }).click()
    await drawer.getByRole('button', { name: 'ใส่ท่าให้ที่เลือก' }).click()
    await drawer.getByRole('button', { name: 'บันทึกและเผยแพร่' }).click()
    await expect(drawer.getByText('เผยแพร่แล้ว')).toBeVisible()
    await drawer.getByRole('button', { name: 'ปิดหน้าต่าง' }).click()

    await headPage.reload()
    await expect(headPage.getByLabel('ชื่อเพลง')).toHaveValue('เพลงทดสอบจริง')
    await headPage.getByLabel('รหัสโชว์ (show_code)').fill('01-R')
    await headPage.getByLabel('นับเข้า (count_in_beats)').fill('4')
    await headPage.getByRole('button', { name: 'บันทึกข้อมูลเพลง' }).click()
    await expect(headPage.getByRole('status')).toHaveText('บันทึกข้อมูลเพลงและจังหวะแล้ว')

    await headPage.getByRole('button', { name: 'แก้คิว (Legacy)' }).first().click()
    await expect(drawer).toBeVisible()
    await expect(drawer.getByLabel('สัญญาณเริ่ม')).toHaveValue('เริ่มนับ')
    await drawer.getByLabel('สัญญาณเริ่ม').fill('นับรอบใหม่')
    const savedEdit = headPage.waitForResponse((response) =>
      response.request().method() === 'PUT' &&
      /\/songs\/[1-9]\d*$/.test(new URL(response.url()).pathname),
    )
    await drawer.getByRole('button', { name: 'บันทึกและเผยแพร่' }).click()
    expect((await savedEdit).ok()).toBeTruthy()
    await expect(drawer.getByText('เผยแพร่แล้ว')).toBeVisible()
    await drawer.getByRole('button', { name: 'ปิดหน้าต่าง' }).click()

    // Assign student & open rehearsal lifecycle
    const assignRes = await request.put(`${apiBase}/stand/layouts/${layout.id}/assignment`, {
      headers: headAuth,
      data: { code: studentCode, name: 'Real Student', seat: '0,0' },
    })
    expect(assignRes.ok()).toBeTruthy()
    const secondAssignment = await request.put(`${apiBase}/stand/layouts/${layout.id}/assignment`, {
      headers: headAuth,
      data: { code: secondStudentCode, name: 'Second Student', seat: '0,1' },
    })
    expect(secondAssignment.ok()).toBeTruthy()
    const lcRes = await request.patch(`${apiBase}/stand/projects/${project.id}`, {
      headers: headAuth,
      data: { lifecycle: 'rehearsal' },
    })
    expect(lcRes.ok()).toBeTruthy()

    // 4. Real student SeatReview: load song, verify v2 user-scoped cache, then lockdown revokes cache + UI!
    const stuCtx = await browser.newContext()
    const stuPage = await stuCtx.newPage()
    await stuPage.addInitScript(() => {
      localStorage.setItem('stand:review:v1:legacy:home', '{"value":{}}')
    })
    const stuLogin = await stuCtx.request.post(`${apiBase}/auth/test-session`, {
      data: { user_id: studentUserId },
    })
    expect(stuLogin.ok()).toBeTruthy()

    await stuPage.goto(`/stand/e/${slug}`)
    await expect(stuPage.getByText('ที่นั่งของฉัน · A1')).toBeVisible()
    await stuPage.getByLabel('ใบเพลง', { exact: true }).selectOption({ index: 1 })
    const updatedCue = stuPage.getByRole('heading', { name: 'นับ · นับรอบใหม่' })
    await expect(updatedCue).toBeVisible()

    // Confirm legacy v1 key purged and v2 user-scoped key created
    const keysBeforeLock = await stuPage.evaluate(() => Object.keys(localStorage))
    expect(keysBeforeLock.some((k) => k.startsWith('stand:review:v1:'))).toBe(false)
    expect(keysBeforeLock).toContain(`stand:review:v2:u${studentUserId}:${slug}:home`)

    const secondLogin = await stuCtx.request.post(`${apiBase}/auth/test-session`, {
      data: { user_id: secondStudentId },
    })
    expect(secondLogin.ok()).toBeTruthy()
    const secondPage = await stuCtx.newPage()
    await secondPage.goto(`/stand/e/${slug}`)
    await expect(secondPage.getByText('ที่นั่งของฉัน · B1')).toBeVisible()
    await expect(updatedCue).toHaveCount(0)
    await secondPage.getByLabel('ใบเพลง', { exact: true }).selectOption({ index: 1 })
    const secondUpdatedCue = secondPage.getByRole('heading', { name: 'นับ · นับรอบใหม่' })
    await expect(secondUpdatedCue).toBeVisible()
    const stored = await secondPage.evaluate(({ oldPrefix, newPrefix }) => {
      const keys = Object.keys(localStorage)
      const songKey = keys.find((key) => key.startsWith(`${newPrefix}song:`))
      return {
        oldKeys: keys.filter((key) => key.startsWith(oldPrefix)),
        seat: songKey ? JSON.parse(localStorage.getItem(songKey)!).value.my_seat_key : null,
      }
    }, {
      oldPrefix: `stand:review:v2:u${studentUserId}:${slug}:`,
      newPrefix: `stand:review:v2:u${secondStudentId}:${slug}:`,
    })
    expect(stored).toEqual({ oldKeys: [], seat: '0,1' })

    // Switch project to lockdown on real backend -> student online revalidation gets 403 and clears cache + UI!
    const lockRes = await request.patch(`${apiBase}/stand/projects/${project.id}`, {
      headers: headAuth,
      data: { lifecycle: 'lockdown' },
    })
    expect(lockRes.ok()).toBeTruthy()

    await secondPage.evaluate(() => window.dispatchEvent(new Event('online')))
    await expect(secondUpdatedCue).toHaveCount(0)
    const keysAfterLock = await secondPage.evaluate(
      (prefix) => Object.keys(localStorage).filter((k) => k.startsWith(prefix)),
      `stand:review:v2:u${secondStudentId}:${slug}:`,
    )
    expect(keysAfterLock).toEqual([])

    await headCtx.close()
    await stuCtx.close()
  })
})
