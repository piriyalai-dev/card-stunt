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

  test('Phase 3 Legacy Continuity Gates (Gate A: convertible hydrate -> save v1 -> prior release intact -> publish; Gate B: oversized 260-cue fallback -> Legacy Drawer publish)', async ({
    browser,
    request,
  }) => {
    const apiBase = `${REAL_API}/api/v1`
    const headUserId = Number(process.env.STAND_E2E_HEAD_USER_ID || 0)
    const studentUserId = Number(process.env.STAND_E2E_STUDENT_USER_ID || 0)
    const studentCode = process.env.STAND_E2E_STUDENT_CODE || 'E2E001'
    expect(headUserId).toBeGreaterThan(0)
    expect(studentUserId).toBeGreaterThan(0)

    const headCtx = await browser.newContext()
    const headPage = await headCtx.newPage()
    const headLogin = await headCtx.request.post(`${apiBase}/auth/test-session`, {
      data: { user_id: headUserId },
    })
    expect(headLogin.ok()).toBeTruthy()
    const headToken = (await headLogin.json()).access_token as string
    const headAuth = { Authorization: `Bearer ${headToken}` }

    // Seed project + layout + equipment + student assignment + rehearsal lifecycle
    const slug = `e2e-p3-${Date.now()}`
    const projRes = await request.post(`${apiBase}/stand/projects`, {
      headers: headAuth,
      data: { name: 'Phase 3 Real Gate', slug },
    })
    expect(projRes.status()).toBe(201)
    const project = await projRes.json()

    const layoutRes = await request.post(`${apiBase}/stand/projects/${project.id}/layouts`, {
      headers: headAuth,
      data: { name: 'Main', rows: 1, cols: 2 },
    })
    expect(layoutRes.status()).toBe(201)
    const layout = await layoutRes.json()

    const eqRes = await request.put(`${apiBase}/stand/layouts/${layout.id}/equipment`, {
      headers: headAuth,
      data: {
        version: 1,
        equipment: {
          items: { เพลท: { kind: 'หน้าเดียว', states: { แดง: '#ef4444' } } },
          seats: { '0,0': [{ item: 'เพลท', hand: 'ซ้าย' }] },
        },
      },
    })
    expect(eqRes.ok()).toBeTruthy()

    const assignRes = await request.put(`${apiBase}/stand/layouts/${layout.id}/assignment`, {
      headers: headAuth,
      data: { code: studentCode, name: 'Phase3 Student', seat: '0,0' },
    })
    expect(assignRes.ok()).toBeTruthy()

    const lcRes = await request.patch(`${apiBase}/stand/projects/${project.id}`, {
      headers: headAuth,
      data: { lifecycle: 'rehearsal' },
    })
    expect(lcRes.ok()).toBeTruthy()

    // ── Gate A: Convertible Legacy Song Round-Trip ──
    const legacySaveRes = await request.put(`${apiBase}/stand/layouts/${layout.id}/songs/0`, {
      headers: headAuth,
      data: {
        sheet: {
          title: 'เพลงแปลง Studio',
          bpm: 120,
          meter: '4/4',
          lyrics: ['เฮ้ เฮ้'],
          cues: [
            {
              signal: 'นับรอบใหม่',
              kind: 'นับ',
              beats: 8,
              line: null,
              highlight: '',
              moves: {
                '0,0': [{ hand: 'ซ้าย', item: 'เพลท', action: 'ยก', state: 'แดง' }],
              },
              targets: {},
            },
          ],
        },
        count_in_beats: 48,
      },
    })
    expect(legacySaveRes.ok()).toBeTruthy()
    const legacySong = await legacySaveRes.json()

    const legacyPubRes = await request.post(
      `${apiBase}/stand/layouts/${layout.id}/songs/${legacySong.id}/publish?version=${legacySong.version}`,
      { headers: headAuth },
    )
    expect(legacyPubRes.ok()).toBeTruthy()

    // Student sees prior legacy release ("นับรอบใหม่")
    const stuCtx = await browser.newContext()
    const stuPage = await stuCtx.newPage()
    const stuLogin = await stuCtx.request.post(`${apiBase}/auth/test-session`, {
      data: { user_id: studentUserId },
    })
    expect(stuLogin.ok()).toBeTruthy()

    await stuPage.goto(`/stand/e/${slug}`)
    await expect(stuPage.getByText('ที่นั่งของฉัน · A1')).toBeVisible()
    await stuPage.getByLabel('ใบเพลง', { exact: true }).selectOption(String(legacySong.id))
    await expect(stuPage.getByRole('heading', { name: 'นับ · นับรอบใหม่' })).toBeVisible()

    // Head opens convertible song in Studio -> hydrated legacy preview (no write yet)
    await headPage.goto(`/stand/${project.id}/songs`)
    await headPage.getByRole('button', { name: 'เปิดใน Studio' }).first().click()
    await expect(headPage).toHaveURL(new RegExp(`/stand/${project.id}/studio/${legacySong.id}`))
    await expect(headPage.locator('.stand-root .stand-studio-dark')).toBeVisible()
    await expect(headPage.getByTestId('hydrated-legacy-banner')).toBeVisible()

    // Split clip + edit first clip signal in Quick Step Table -> Save draft (v1 persisted)
    await headPage.getByTestId('timeline-split-clip').click()
    await headPage.getByTestId('timeline-mode-table').click()
    const firstSignal = headPage.locator('[data-testid^="quick-table-signal-"]').first()
    await firstSignal.fill('คิวใหม่จาก Studio')

    const saveRespPromise = headPage.waitForResponse(
      (r) => r.request().method() === 'PUT' && r.url().includes(`/songs/${legacySong.id}`),
    )
    await headPage.getByTestId('studio-save-btn').click()
    const saveResp = await saveRespPromise
    expect(saveResp.ok()).toBeTruthy()
    const savedRead = await request.get(`${apiBase}/stand/layouts/${layout.id}/songs/${legacySong.id}`, {
      headers: headAuth,
    })
    expect(savedRead.ok()).toBeTruthy()
    expect((await savedRead.json()).count_in_beats).toBe(48)
    await expect(headPage.getByTestId('studio-save-status')).toContainText('บันทึกแล้ว v2')
    await expect(headPage.getByTestId('hydrated-legacy-banner')).toHaveCount(0)

    // Verify student STILL sees prior published release ("นับรอบใหม่") before Studio publish!
    await stuPage.reload()
    await stuPage.getByLabel('ใบเพลง', { exact: true }).selectOption(String(legacySong.id))
    await expect(stuPage.getByRole('heading', { name: 'นับ · นับรอบใหม่' })).toBeVisible()
    await expect(stuPage.getByRole('heading', { name: 'นับ · คิวใหม่จาก Studio' })).toHaveCount(0)

    // Change the equipment after the author reviewed the draft.
    await expect(headPage.locator('.rsg-seat[title*="#ef4444"]')).toBeVisible()
    const equipmentUpdate = await request.put(`${apiBase}/stand/layouts/${layout.id}/equipment`, {
      headers: headAuth,
      data: {
        version: await eqRes.json(),
        equipment: {
          items: { เพลท: { kind: 'หน้าเดียว', states: { แดง: '#22c55e' } } },
          seats: { '0,0': [{ item: 'เพลท', hand: 'ซ้าย' }] },
        },
      },
    })
    expect(equipmentUpdate.ok()).toBeTruthy()
    const rejectedPublish = headPage.waitForResponse(
      (r) => r.request().method() === 'POST' && r.url().includes(`/songs/${legacySong.id}/publish`),
    )
    await headPage.getByTestId('studio-publish-btn').click()
    expect((await rejectedPublish).status()).toBe(409)
    await expect(headPage.locator('.rsg-seat[title*="#22c55e"]')).toBeVisible()
    await expect(headPage.getByTestId('conflict-drift-banner')).toBeVisible()

    // Head reviews the refreshed preview and retries. The student now sees the new cue.
    const pubRespPromise = headPage.waitForResponse(
      (r) => r.request().method() === 'POST' && r.url().includes(`/songs/${legacySong.id}/publish`),
    )
    await headPage.getByTestId('studio-publish-btn').click()
    const pubResp = await pubRespPromise
    expect(pubResp.ok()).toBeTruthy()
    await expect(headPage.getByText('เผยแพร่แล้ว')).toBeVisible()

    await stuPage.getByRole('button', { name: 'โหลดล่าสุด' }).click()
    await stuPage.getByLabel('ใบเพลง', { exact: true }).selectOption(String(legacySong.id))
    await expect(stuPage.getByRole('heading', { name: 'นับ · คิวใหม่จาก Studio' })).toBeVisible()

    // ── Gate B: Oversized Legacy Continuity (260 cues > MAX_MAIN_CLIPS = 256) ──
    const oversizedCues = Array.from({ length: 260 }, (_, i) => ({
      signal: `คิวเดิม-${i + 1}`,
      kind: 'นับ',
      beats: 4,
      line: null,
      highlight: '',
      moves:
        i === 0
          ? { '0,0': [{ hand: 'ซ้าย', item: 'เพลท', action: 'ยก', state: 'แดง' }] }
          : {},
      targets: {},
    }))
    const bigSaveRes = await request.put(`${apiBase}/stand/layouts/${layout.id}/songs/0`, {
      headers: headAuth,
      data: {
        sheet: {
          title: 'เพลงเกินเพดาน 260 คิว',
          bpm: 120,
          meter: '4/4',
          lyrics: [],
          cues: oversizedCues,
        },
      },
    })
    expect(bigSaveRes.ok()).toBeTruthy()
    const bigSong = await bigSaveRes.json()

    // Open oversized song in Studio -> Blocker banner shown, Save/Publish disabled
    await headPage.goto(`/stand/${project.id}/studio/${bigSong.id}?layout=${layout.id}`)
    await expect(headPage.getByTestId('oversized-legacy-banner')).toBeVisible()
    await expect(headPage.getByTestId('studio-save-btn')).toBeDisabled()
    await expect(headPage.getByTestId('studio-publish-btn')).toBeDisabled()

    // Click fallback button -> Songbook opens LegacyCueSheetDrawer automatically
    await headPage.getByTestId('goto-legacy-drawer-btn').click()
    const drawer = headPage.getByRole('dialog', { name: 'ตัวแก้คิว Legacy' })
    await expect(drawer).toBeVisible()
    await expect(drawer.getByLabel('สัญญาณเริ่ม')).toHaveValue('คิวเดิม-1')
    await drawer.getByLabel('สัญญาณเริ่ม').fill('คิวเกินเพดานแก้แล้ว')

    const legacyPubPromise = headPage.waitForResponse(
      (r) => r.request().method() === 'POST' && r.url().includes(`/songs/${bigSong.id}/publish`),
    )
    await drawer.getByRole('button', { name: 'บันทึกและเผยแพร่' }).click()
    expect((await legacyPubPromise).ok()).toBeTruthy()
    await expect(drawer.getByText('เผยแพร่แล้ว')).toBeVisible()

    // Verify student SeatReview can open and read the published oversized legacy song!
    await stuPage.getByRole('button', { name: 'โหลดล่าสุด' }).click()
    await stuPage.getByLabel('ใบเพลง', { exact: true }).selectOption(String(bigSong.id))
    await expect(stuPage.getByRole('heading', { name: 'นับ · คิวเกินเพดานแก้แล้ว' })).toBeVisible()

    await headPage.goto(`/stand/${project.id}/songs`)
    await headPage.getByRole('button', { name: '+ สร้างเพลงใหม่ (Studio)', exact: true }).click()
    await headPage.getByTestId('studio-title-input').fill('เพลงใหม่หลังการตรวจทาน')
    const createdSongResponse = headPage.waitForResponse(
      (r) => r.request().method() === 'PUT' && r.url().endsWith('/songs/0'),
    )
    await headPage.getByTestId('studio-save-btn').click()
    const createdSong = await createdSongResponse
    expect(createdSong.ok()).toBeTruthy()
    const { id: createdId } = await createdSong.json()
    await expect(headPage).toHaveURL(new RegExp(`/studio/${createdId}\\?layout=${layout.id}`))
    await expect(headPage.getByTestId('studio-title-input')).toHaveValue('เพลงใหม่หลังการตรวจทาน')
    await expect(headPage.getByTestId('studio-save-status')).toContainText('บันทึกแล้ว v1')

    await headCtx.close()
    await stuCtx.close()
  })
})
