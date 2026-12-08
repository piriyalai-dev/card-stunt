import { test, expect } from '@playwright/test'
import type { SongResponse } from '../src/services/stand/rehearsal'

/**
 * Real-Backend Browser Compatibility & Cache Security Gate (Phase 1 Subphase 1G / ADR-019).
 *
 * รันเมื่อตั้งค่า STAND_REAL_BACKEND_URL (เช่น http://localhost:8000) โดยไม่ mock /api/v1/stand/**
 * ใช้พิสูจน์ว่า shipped 030 frontend + cache security patch ทำงานกับ FastAPI 031 + PostgreSQL จริง
 */
const REAL_API = process.env.STAND_REAL_BACKEND_URL

if (REAL_API && process.env.VITE_STAND_CLEAN_WORKSPACE === 'true') {
  test('Clean Workspace round-trips a v1 draft across both modes and explicitly publishes it', async ({ page, request }) => {
    await page.setViewportSize({ width: 1280, height: 900 })
    const api = `${REAL_API}/api/v1`
    const login = await page.request.post(`${api}/auth/test-session`, {
      data: { user_id: Number(process.env.STAND_E2E_HEAD_USER_ID) },
    })
    expect(login.ok()).toBe(true)
    const headers = { Authorization: `Bearer ${(await login.json()).access_token}` }
    const projectResult = await request.post(`${api}/stand/projects`, {
      headers, data: { name: 'Clean Workspace round trip', slug: `clean-workspace-${Date.now()}` },
    })
    expect(projectResult.status()).toBe(201)
    const project = await projectResult.json()
    const layoutResult = await request.post(`${api}/stand/projects/${project.id}/layouts`, {
      headers, data: { name: 'Main Stand', rows: 2, cols: 3 },
    })
    expect(layoutResult.status()).toBe(201)
    const layout = await layoutResult.json()

    await page.goto(`/stand/${project.id}/studio/0?layout=${layout.id}`)
    await expect(page.getByTestId('studio-workspace-default')).toHaveAttribute('aria-pressed', 'true')
    await page.getByTestId('studio-title-input').fill('ร่างทดสอบสองโหมด')
    await page.getByTestId('default-cue-add').click()
    await page.getByTestId('inspector-clip-signal').fill('สัญญาณจากโหมดทั่วไป')
    await page.getByTestId('studio-workspace-advanced').click()
    await page.getByTestId('timeline-add-section').click()
    await page.getByTestId('studio-workspace-default').click()
    await page.getByTestId('studio-save-btn').click()
    await expect(page).toHaveURL(new RegExp(`/studio/[1-9][0-9]*\\?layout=${layout.id}`))
    const songId = Number(new URL(page.url()).pathname.split('/').pop())
    const savedUrl = `${api}/stand/layouts/${layout.id}/songs/${songId}`
    const saved = (await (await request.get(savedUrl, { headers })).json()) as SongResponse
    expect(saved.is_timeline_persisted).toBe(true)
    expect(saved.timeline?.main_clips.map((clip) => clip.signal)).toContain('สัญญาณจากโหมดทั่วไป')
    expect(saved.timeline?.sections).toHaveLength(1)

    await page.reload()
    await page.getByTestId('studio-workspace-advanced').click()
    await expect(page.getByTestId('timeline-sections-row')).toBeVisible()
    await page.getByTestId('studio-publish-btn').click()
    await expect(page.getByRole('dialog', { name: 'ตรวจและเผยแพร่เพลง' })).toBeVisible()
    const published = page.waitForResponse((response) => response.url().includes(`/songs/${songId}/publish?`))
    await page.getByTestId('studio-confirm-publish').click()
    const response = await published
    expect(response.ok()).toBe(true)
    expect((await response.json()).release_id).toEqual(expect.any(String))
  })
}

const sleepMs = (ms: number): Promise<void> =>
  new Promise((resolve) => {
    setTimeout(resolve, ms)
  })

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
    const headCtx = await browser.newContext({ viewport: { width: 1280, height: 800 } })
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
    await headPage.getByRole('button', { name: 'ตัวเลือกเพิ่มเติม' }).click()
    await headPage.getByRole('button', { name: 'สร้างเพลงรูปแบบเดิม' }).click()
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

    const headCtx = await browser.newContext({ viewport: { width: 1280, height: 800 } })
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
    await headPage.getByRole('button', { name: '+ เพิ่มเพลง', exact: true }).click()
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

  test('Phase 4 Real-Backend Advanced Studio Gate (Patterns OCC + Wave + Bake Wave + Sections + Ripple + Save/Publish -> Student SeatReview)', async ({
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

    const headCtx = await browser.newContext({ viewport: { width: 1280, height: 800 } })
    const headPage = await headCtx.newPage()
    const headLogin = await headCtx.request.post(`${apiBase}/auth/test-session`, {
      data: { user_id: headUserId },
    })
    expect(headLogin.ok()).toBeTruthy()
    const headToken = (await headLogin.json()).access_token as string
    const headAuth = { Authorization: `Bearer ${headToken}` }

    // 1. Seed project + 2x3 layout + equipment + zone + 2 students + rehearsal lifecycle
    const slug = `e2e-p4-${Date.now()}`
    const projRes = await request.post(`${apiBase}/stand/projects`, {
      headers: headAuth,
      data: { name: 'Phase 4 Real Gate', slug },
    })
    expect(projRes.status()).toBe(201)
    const project = await projRes.json()

    const layoutRes = await request.post(`${apiBase}/stand/projects/${project.id}/layouts`, {
      headers: headAuth,
      data: { name: 'Main', rows: 2, cols: 3 },
    })
    expect(layoutRes.status()).toBe(201)
    const layout = await layoutRes.json()

    const eqRes = await request.put(`${apiBase}/stand/layouts/${layout.id}/equipment`, {
      headers: headAuth,
      data: {
        version: 1,
        equipment: {
          items: {
            เพลท: { kind: 'สองหน้า', states: { แดง: '#ef4444', น้ำเงิน: '#3b82f6' } },
          },
          seats: {
            '0,0': [
              { item: 'เพลท', hand: 'ซ้าย' },
              { item: 'เพลท', hand: 'ขวา' },
            ],
            '0,1': [{ item: 'เพลท', hand: 'ขวา' }],
            '0,2': [{ item: 'เพลท', hand: 'ขวา' }],
          },
        },
      },
    })
    expect(eqRes.ok()).toBeTruthy()

    const zoneRes = await request.post(`${apiBase}/stand/layouts/${layout.id}/zones`, {
      headers: headAuth,
      data: {
        name: 'แถวหน้า',
        color_hex: '#3b82f6',
        cells: [
          { row: 0, col: 0 },
          { row: 0, col: 1 },
          { row: 0, col: 2 },
        ],
      },
    })
    expect(zoneRes.status()).toBe(201)

    const assign1 = await request.put(`${apiBase}/stand/layouts/${layout.id}/assignment`, {
      headers: headAuth,
      data: { code: studentCode, name: 'Wave Student A1', seat: '0,0' },
    })
    expect(assign1.ok()).toBeTruthy()
    const assign2 = await request.put(`${apiBase}/stand/layouts/${layout.id}/assignment`, {
      headers: headAuth,
      data: { code: secondStudentCode, name: 'Wave Student C1', seat: '0,2' },
    })
    expect(assign2.ok()).toBeTruthy()

    const lcRes = await request.patch(`${apiBase}/stand/projects/${project.id}`, {
      headers: headAuth,
      data: { lifecycle: 'rehearsal' },
    })
    expect(lcRes.ok()).toBeTruthy()

    // Seed initial Studio v1 song
    const songRes = await request.put(`${apiBase}/stand/layouts/${layout.id}/songs/0`, {
      headers: headAuth,
      data: {
        sheet: { title: 'เพลงเวฟเฟส 4', bpm: 120, meter: '4/4', lyrics: ['เฮ้ เฮ้'], cues: [] },
        timeline: {
          schema_version: 1,
          ticks_per_beat: 1,
          lyric_sync_locked: true,
          sections: [],
          lyric_blocks: [],
          main_clips: [
            {
              id: 'clip-1',
              duration_beats: 16,
              signal: 'เริ่มเพลงเวฟ',
              kind: 'นับ',
              line: null,
              highlight: '',
              movement_confirmed: true,
              moves: {
                '0,0': [
                  {
                    hand: 'ซ้าย',
                    item: 'เพลท',
                    action: 'เปิดแดงต้นแบบ',
                    state: 'แดง',
                    appearance: '#ef4444',
                    visible: true,
                    retrigger: false,
                  },
                ],
              },
              targets: {},
            },
            {
              id: 'clip-2',
              duration_beats: 8,
              signal: 'เปลี่ยนเป็นน้ำเงิน',
              kind: 'นับ',
              line: null,
              highlight: '',
              movement_confirmed: true,
              moves: {
                '0,0': [{ hand: 'ซ้าย', item: 'เพลท', action: 'พลิก', state: 'น้ำเงิน' }],
              },
              targets: {},
            },
          ],
          overlay_tracks: [],
        },
      },
    })
    expect(songRes.ok()).toBeTruthy()
    const song = await songRes.json()

    // 2. Open Stand Studio on real backend
    await headPage.goto(`/stand/${project.id}/studio/${song.id}?layout=${layout.id}`)
    await expect(headPage.locator('.stand-root .stand-studio-dark')).toBeVisible()
    await expect(headPage.getByTestId('studio-program-monitor')).toBeVisible()

    // 3. Save Pattern via real PUT /patterns (OCC version 1 -> 2, bumps layout.updated_at) & Copy-on-Apply
    await headPage.getByTestId('asset-tab-patterns').click()
    await headPage.getByTestId('pattern-name-input').fill('เปิดแดงเฟส 4')
    const patternPutPromise = headPage.waitForResponse(
      (r) => r.request().method() === 'PUT' && r.url().includes(`/layouts/${layout.id}/patterns`),
    )
    await headPage.getByTestId('pattern-save-btn').click()
    const patternPutResp = await patternPutPromise
    expect(patternPutResp.ok()).toBeTruthy()
    expect((await patternPutResp.json()).patterns_version).toBe(2)
    await expect(headPage.getByTestId('patterns-count-badge')).toHaveText('1 / 64')

    await headPage.getByTestId('timeline-add-clip').click()
    await headPage.locator('[data-testid^="pattern-apply-replace-"]').first().click()

    // 4. Open Wave Generator Modal -> create 3-column wave on zone "แถวหน้า" -> Bake Wave
    await headPage.getByTestId('timeline-open-wave-modal').click()
    await expect(headPage.getByTestId('wave-generator-modal')).toBeVisible()
    await headPage.getByTestId('wave-label-input').fill('เวฟแถวหน้า')
    await headPage.getByTestId('wave-target-zone').click()
    await headPage.getByTestId('wave-start-input').fill('16')
    await headPage.getByTestId('wave-duration-input').fill('8')
    await headPage.getByTestId('wave-step-input').fill('1')
    await headPage.getByTestId('wave-hold-mode-select').selectOption('fixed_beats')
    await headPage.getByTestId('wave-hold-beats-input').fill('2')
    await headPage.getByTestId('wave-hand-select').selectOption('ขวา')
    await headPage.getByTestId('wave-action-input').fill('โบก')
    await headPage.getByTestId('wave-item-select').selectOption('เพลท')
    await headPage.getByTestId('wave-state-select').selectOption('น้ำเงิน')
    await expect(headPage.getByTestId('wave-group-count')).toHaveText('3')
    await headPage.getByTestId('wave-submit-btn').click()

    await expect(headPage.getByTestId('inspector-overlay-form')).toBeVisible()
    await headPage.getByTestId('inspector-bake-wave').click()
    await expect(headPage.locator('[data-testid^="timeline-overlay-clip-"]')).toHaveCount(3)

    // 5. Add Section Marker + Ripple Trim on clip-1
    await headPage.getByTestId('timeline-add-section').click()
    await headPage.getByTestId('inspector-section-label').fill('ฮุคเวฟ')
    await headPage.getByTestId('inspector-section-label').press('Enter')

    await headPage.getByTestId('timeline-edit-mode-ripple').click()
    await headPage.getByTestId('timeline-clip-clip-1').click()
    await headPage.getByTestId('inspector-clip-duration').fill('18')
    await headPage.getByTestId('inspector-clip-duration').press('Enter')

    // 6. Save (200) + Publish (200 on first try — no spurious 409 after PUT /patterns!)
    const savePromise = headPage.waitForResponse(
      (r) => r.request().method() === 'PUT' && r.url().includes(`/songs/${song.id}`),
    )
    await headPage.getByTestId('studio-save-btn').click()
    expect((await savePromise).ok()).toBeTruthy()
    await expect(headPage.getByTestId('studio-save-status')).toContainText('บันทึกแล้ว v2')

    const persistedResponse = await request.get(`${apiBase}/stand/layouts/${layout.id}/songs/${song.id}`, {
      headers: headAuth,
    })
    expect(persistedResponse.ok()).toBeTruthy()
    const { timeline } = await persistedResponse.json() as SongResponse
    expect(timeline?.sections.map(({ label }) => label)).toEqual(['ฮุคเวฟ'])
    expect(timeline?.main_clips[0]?.duration_beats).toBe(18)
    expect(timeline?.main_clips[2]?.moves['0,0']).toEqual([
      expect.objectContaining({ hand: 'ซ้าย', action: 'เปิดแดงต้นแบบ', state: 'แดง' }),
    ])
    const bakedTracks = timeline?.overlay_tracks ?? []
    expect(bakedTracks).toHaveLength(2)
    expect(bakedTracks.every(({ sync_locked }) => sync_locked)).toBe(true)
    expect(bakedTracks.flatMap(({ clips }) => clips).sort((a, b) => a.start_beat - b.start_beat)).toEqual([
      expect.objectContaining({ start_beat: 18, duration_beats: 2, wave: null, target: { type: 'seats', zone_id: null, seats: ['0,0'] } }),
      expect.objectContaining({ start_beat: 19, duration_beats: 2, wave: null, target: { type: 'seats', zone_id: null, seats: ['0,1'] } }),
      expect.objectContaining({ start_beat: 20, duration_beats: 2, wave: null, target: { type: 'seats', zone_id: null, seats: ['0,2'] } }),
    ])

    const pubPromise = headPage.waitForResponse(
      (r) => r.request().method() === 'POST' && r.url().includes(`/songs/${song.id}/publish`),
    )
    await headPage.getByTestId('studio-publish-btn').click()
    expect((await pubPromise).status()).toBe(200)
    await expect(headPage.getByText('เผยแพร่แล้ว')).toBeVisible()

    // 7. Student A1 (0,0) and Student C1 (0,2) open SeatReview and verify baked wave cues
    const stuCtx = await browser.newContext()
    const stuPage = await stuCtx.newPage()
    const stu1Login = await stuCtx.request.post(`${apiBase}/auth/test-session`, {
      data: { user_id: studentUserId },
    })
    expect(stu1Login.ok()).toBeTruthy()

    await stuPage.goto(`/stand/e/${slug}`)
    await expect(stuPage.getByText('ที่นั่งของฉัน · A1')).toBeVisible()
    await stuPage.getByLabel('ใบเพลง', { exact: true }).selectOption(String(song.id))
    await expect(stuPage.getByRole('heading', { name: 'นับ · เริ่มเพลงเวฟ' })).toBeVisible()
    await stuPage.getByLabel('ข้ามไปยังคิว').selectOption('1')
    await expect(stuPage.locator('.sr-move-main').filter({ hasText: 'โบก' })).toHaveCount(1)
    const patternCue = stuPage.getByRole('option', { name: /^\d+ คิว 3$/ })
    await stuPage.getByLabel('ข้ามไปยังคิว').selectOption(await patternCue.getAttribute('value') ?? '')
    await expect(stuPage.getByRole('heading', { name: 'นับ · คิว 3' })).toBeVisible()
    await expect(stuPage.locator('.sr-move-main').filter({ hasText: 'เปิดแดงต้นแบบ' })).toHaveCount(1)

    const stu2Ctx = await browser.newContext()
    const stu2Login = await stu2Ctx.request.post(`${apiBase}/auth/test-session`, {
      data: { user_id: secondStudentId },
    })
    expect(stu2Login.ok()).toBeTruthy()
    const stu2Page = await stu2Ctx.newPage()
    await stu2Page.goto(`/stand/e/${slug}`)
    await expect(stu2Page.getByText('ที่นั่งของฉัน · C1')).toBeVisible()
    await stu2Page.getByLabel('ใบเพลง', { exact: true }).selectOption(String(song.id))
    await stu2Page.getByLabel('ข้ามไปยังคิว').selectOption('1')
    await expect(stu2Page.locator('.sr-move-main').filter({ hasText: 'โบก' })).toHaveCount(0)
    await stu2Page.getByLabel('ข้ามไปยังคิว').selectOption('3')
    await expect(stu2Page.locator('.sr-move-main').filter({ hasText: 'โบก' })).toHaveCount(1)

    await headCtx.close()
    await stuCtx.close()
    await stu2Ctx.close()
  })

  test('Phase 5 Real-Backend Gate: Live Conductor takeover & publish lock, multi-layout SeatReview live + Finding #2 overview revocation, release reload, seat swap & 3-mode row-sheet printing', async ({
    browser,
    request,
  }) => {
    const apiBase = `${REAL_API}/api/v1`
    const headUserId = Number(process.env.STAND_E2E_HEAD_USER_ID || 0)
    const studentUserId = Number(process.env.STAND_E2E_STUDENT_USER_ID || 0)
    const staffUserId = Number(
      process.env.STAND_E2E_STAFF_USER_ID || process.env.STAND_E2E_SECOND_STUDENT_USER_ID || 0,
    )
    const studentCode = process.env.STAND_E2E_STUDENT_CODE || 'E2E001'
    const secondStudentCode = process.env.STAND_E2E_SECOND_STUDENT_CODE || 'E2E002'
    expect(headUserId).toBeGreaterThan(0)
    expect(studentUserId).toBeGreaterThan(0)
    expect(staffUserId).toBeGreaterThan(0)
    expect(staffUserId).not.toBe(headUserId)
    expect(staffUserId).not.toBe(studentUserId)

    // 1. Login Head + seed project, staff member, 2 layouts, kit, published song + overview_enabled=true
    const headCtx = await browser.newContext({ viewport: { width: 1280, height: 800 } })
    const headPage = await headCtx.newPage()
    const headLogin = await headCtx.request.post(`${apiBase}/auth/test-session`, {
      data: { user_id: headUserId },
    })
    expect(headLogin.ok()).toBeTruthy()
    const headToken = (await headLogin.json()).access_token as string
    const headAuth = { Authorization: `Bearer ${headToken}` }

    const slug = `e2e-p5-${Date.now()}`
    const projRes = await request.post(`${apiBase}/stand/projects`, {
      headers: headAuth,
      data: { name: 'Phase 5 Real Live Gate', slug },
    })
    expect(projRes.status()).toBe(201)
    const project = await projRes.json()

    const addStaffRes = await request.post(`${apiBase}/stand/projects/${project.id}/members`, {
      headers: headAuth,
      data: { user_id: staffUserId, role: 'staff' },
    })
    expect(addStaffRes.status()).toBe(201)

    const l1Res = await request.post(`${apiBase}/stand/projects/${project.id}/layouts`, {
      headers: headAuth,
      data: { name: 'Main L1', rows: 1, cols: 2 },
    })
    expect(l1Res.status()).toBe(201)
    const l1 = await l1Res.json()

    const l2Res = await request.post(`${apiBase}/stand/projects/${project.id}/layouts`, {
      headers: headAuth,
      data: { name: 'Side L2', rows: 1, cols: 2 },
    })
    expect(l2Res.status()).toBe(201)
    const l2 = await l2Res.json()

    const kit = {
      items: { เพลท: { kind: 'สองหน้า', states: { หน้า: '#00ff00', หลัง: '#ffffff' } } },
      seats: {
        '0,0': [{ item: 'เพลท', hand: 'ขวา' }],
        '0,1': [{ item: 'เพลท', hand: 'ขวา' }],
      },
    }
    expect(
      (await request.put(`${apiBase}/stand/layouts/${l1.id}/equipment`, { headers: headAuth, data: { version: 1, equipment: kit } })).ok(),
    ).toBeTruthy()
    expect(
      (await request.put(`${apiBase}/stand/layouts/${l2.id}/equipment`, { headers: headAuth, data: { version: 1, equipment: kit } })).ok(),
    ).toBeTruthy()

    const moveFront = { hand: 'ขวา', item: 'เพลท', action: 'ยกหน้า', state: 'หน้า' }
    const moveBack = { hand: 'ขวา', item: 'เพลท', action: 'พลิกหลัง', state: 'หลัง' }
    const songCreateRes = await request.put(`${apiBase}/stand/layouts/${l1.id}/songs/0`, {
      headers: headAuth,
      data: {
        sheet: {
          title: 'เพลงซ้อมสด v1',
          bpm: 120,
          meter: '4/4',
          lyrics: ['พิริยาลัย'],
          cues: [
            { signal: 'คิวแรก', kind: 'คำร้อง', beats: 4, line: 1, highlight: 'พิริ', moves: { '0,0': [moveFront], '0,1': [moveBack] }, targets: { '0,0': '#00ff00', '0,1': '#ffffff' } },
            { signal: 'คิวสอง', kind: 'กลอง', beats: 4, line: null, highlight: '', moves: { '0,0': [moveBack], '0,1': [moveFront] }, targets: { '0,0': '#ffffff', '0,1': '#00ff00' } },
          ],
        },
      },
    })
    expect(songCreateRes.ok()).toBeTruthy()
    const song1 = await songCreateRes.json()
    const pub1 = await request.post(`${apiBase}/stand/layouts/${l1.id}/songs/${song1.id}/publish?version=1`, {
      headers: headAuth,
    })
    expect(pub1.status()).toBe(200)
    expect(
      (await request.put(`${apiBase}/stand/layouts/${l1.id}/songs/${song1.id}/overview?enabled=true`, { headers: headAuth })).ok(),
    ).toBeTruthy()

    // Assign student to BOTH L1 (0,0) and L2 (0,1), plus second student to L1 (0,1) for seat swap test
    expect(
      (await request.put(`${apiBase}/stand/layouts/${l1.id}/assignment`, { headers: headAuth, data: { code: studentCode, name: 'Real Student', seat: '0,0' } })).ok(),
    ).toBeTruthy()
    expect(
      (await request.put(`${apiBase}/stand/layouts/${l1.id}/assignment`, { headers: headAuth, data: { code: secondStudentCode, name: 'Swap Partner', seat: '0,1' } })).ok(),
    ).toBeTruthy()
    expect(
      (await request.put(`${apiBase}/stand/layouts/${l2.id}/assignment`, { headers: headAuth, data: { code: studentCode, name: 'Real Student', seat: '0,1' } })).ok(),
    ).toBeTruthy()
    expect(
      (await request.patch(`${apiBase}/stand/projects/${project.id}`, { headers: headAuth, data: { lifecycle: 'rehearsal' } })).ok(),
    ).toBeTruthy()

    // 2. Head opens StandView -> LiveConductorView -> starts live on L1
    await headPage.goto(`/stand/${project.id}/stand`)
    await headPage.getByRole('link', { name: 'คุมซ้อมสด' }).click()
    await expect(headPage.locator('.stand-root .stand-studio-dark')).toBeVisible()
    await headPage.getByRole('button', { name: 'เริ่มคุมสด' }).click()
    await expect(headPage.getByTestId('live-status-pill')).toContainText('กำลังคุมสด')

    // Single-release live lock: publish blocked with 409 ERR-STAND-LIVE-SONG-ACTIVE
    const blockedPub = await request.post(`${apiBase}/stand/layouts/${l1.id}/songs/${song1.id}/publish?version=1`, {
      headers: headAuth,
    })
    expect(blockedPub.status()).toBe(409)
    expect((await blockedPub.json()).detail.code).toBe('ERR-STAND-LIVE-SONG-ACTIVE')

    // 3. Staff opens LiveConductorView -> sees observer notice -> claims takeover & steps to cue 2
    const staffCtx = await browser.newContext({ viewport: { width: 1280, height: 800 } })
    const staffPage = await staffCtx.newPage()
    const staffLogin = await staffCtx.request.post(`${apiBase}/auth/test-session`, {
      data: { user_id: staffUserId },
    })
    expect(staffLogin.ok()).toBeTruthy()

    await staffPage.goto(`/stand/${project.id}/live?layoutId=${l1.id}`)
    await expect(staffPage.getByTestId('live-status-pill')).toContainText('โหมดดูสถานะ')
    await staffPage.getByRole('button', { name: 'รับช่วงคุมต่อ' }).click()
    await expect(staffPage.getByTestId('live-status-pill')).toContainText('กำลังคุมสด')
    await staffPage.getByRole('button', { name: 'คิวถัดไป ⏭' }).click()
    await expect(staffPage.getByText('คิว 2 / 2')).toBeVisible()

    // 4. Student opens SeatReview (multi-layout) -> enables live follow -> syncs cue 2 -> opens overview
    const stuCtx = await browser.newContext()
    const stuPage = await stuCtx.newPage()
    const stuLogin = await stuCtx.request.post(`${apiBase}/auth/test-session`, {
      data: { user_id: studentUserId },
    })
    expect(stuLogin.ok()).toBeTruthy()

    await stuPage.goto(`/stand/e/${slug}`)
    await expect(stuPage.getByLabel('เลือกผังที่นั่ง')).toBeVisible()
    await stuPage.getByLabel('เลือกผังที่นั่ง').selectOption(String(l1.id))
    await stuPage.getByTestId('live-follow-toggle').click()
    await expect(stuPage.getByRole('heading', { name: 'กลอง · คิวสอง' })).toBeVisible({ timeout: 5000 })

    await stuPage.getByRole('button', { name: 'ดูภาพทั้งแสตน' }).click()
    await expect(stuPage.getByTestId('student-overview-panel')).toBeVisible()

    // 5. Finding #2 Real-Backend Gate: Head disables overview_enabled while live stays active (live poll still 200!)
    expect(
      (await request.put(`${apiBase}/stand/layouts/${l1.id}/songs/${song1.id}/overview?enabled=false`, { headers: headAuth })).ok(),
    ).toBeTruthy()
    const livePollCheck = stuPage.waitForResponse(
      (r) => r.url().includes(`/review/${slug}/live`) && r.status() === 200,
    )
    await stuPage.evaluate(() => window.dispatchEvent(new Event('online')))
    expect((await livePollCheck).status()).toBe(200)
    await expect(stuPage.getByTestId('student-overview-panel')).toHaveCount(0)
    await expect(stuPage.getByText('ภาพรวมทั้งแสตนถูกปิดสิทธิ์การเข้าถึงแล้ว')).toBeVisible()
    await expect(stuPage.getByRole('heading', { name: 'กลอง · คิวสอง' })).toBeVisible()

    // 6. Staff stops live -> Head edits & republishes song (new release_id) -> Head starts live -> Student reloads new release!
    await staffPage.getByRole('button', { name: '⏹ หยุดคุมสด' }).click()
    await expect(staffPage.getByTestId('live-status-pill')).toContainText('ยังไม่เปิดคุมสด')

    const editRes = await request.put(`${apiBase}/stand/layouts/${l1.id}/songs/${song1.id}`, {
      headers: headAuth,
      data: {
        version: 1,
        sheet: {
          title: 'เพลงซ้อมสด v2',
          bpm: 120,
          meter: '4/4',
          lyrics: ['พิริยาลัย'],
          cues: [
            { signal: 'คิวใหม่ v2', kind: 'คำร้อง', beats: 4, line: 1, highlight: 'พิริ', moves: { '0,0': [moveFront], '0,1': [moveBack] }, targets: { '0,0': '#00ff00', '0,1': '#ffffff' } },
          ],
        },
      },
    })
    expect(editRes.ok()).toBeTruthy()
    expect(
      (await request.post(`${apiBase}/stand/layouts/${l1.id}/songs/${song1.id}/publish?version=2`, { headers: headAuth })).status(),
    ).toBe(200)

    await headPage.goto(`/stand/${project.id}/live?layoutId=${l1.id}`)
    await headPage.getByRole('button', { name: 'เริ่มคุมสด' }).click()
    await expect(stuPage.getByRole('heading', { name: 'เพลงซ้อมสด v2' })).toBeVisible({ timeout: 5000 })
    await expect(stuPage.getByRole('heading', { name: 'คำร้อง · คิวใหม่ v2' })).toBeVisible()

    // 7. Seat swap (0,0 <-> 0,1) -> Student live poll detects my_seat_key change & updates to seat B1 + seat 0,1 move
    expect(
      (await request.post(`${apiBase}/stand/layouts/${l1.id}/swap-seats`, { headers: headAuth, data: { seat_a: '0,0', seat_b: '0,1', reason: 'E2E P5' } })).ok(),
    ).toBeTruthy()
    await expect(stuPage.locator('.sr-now-card').getByText('ที่นั่ง B1')).toBeVisible({ timeout: 5000 })
    await expect(stuPage.locator('.sr-move-main').filter({ hasText: 'พลิกหลัง' })).toHaveCount(1)

    // 8. GalleryView 3-mode printing on real row-sheet?source=published and source=draft
    await headPage.goto(`/stand/${project.id}/gallery`)
    await headPage.getByRole('button', { name: 'ใบเช็กแถวพี่สตาฟ' }).click()
    await expect(headPage.getByText('Real Student')).toBeVisible()
    await expect(headPage.getByTestId('gallery-draft-banner')).toHaveCount(0)

    await headPage.getByRole('button', { name: 'ใบคิวพี่กลองและต้นเสียงทั้งโชว์' }).click()
    await expect(headPage.locator('.gv-printable').getByText('เพลงซ้อมสด v2')).toBeVisible()

    await headPage.getByTestId('gallery-source-draft').click()
    await expect(headPage.getByTestId('gallery-draft-banner')).toContainText('DRAFT — ยังไม่เผยแพร่')

    await headCtx.close()
    await staffCtx.close()
    await stuCtx.close()
  })

  test('Phase 6 Sustained Live Polling Latency (p95 <= 2.5s), Coalescing & NFR-PERF-2/3 on 150-Seat Show', async ({
    browser,
    request,
  }) => {
    test.setTimeout(120_000)
    const apiBase = `${REAL_API}/api/v1`
    const headUserId = Number(process.env.STAND_E2E_HEAD_USER_ID || 0)
    const studentUserId = Number(process.env.STAND_E2E_STUDENT_USER_ID || 0)
    const studentCode = process.env.STAND_E2E_STUDENT_CODE || 'E2E001'
    expect(headUserId).toBeGreaterThan(0)
    expect(studentUserId).toBeGreaterThan(0)

    const headCtx = await browser.newContext({ viewport: { width: 1280, height: 800 } })
    const headPage = await headCtx.newPage()
    const headLogin = await headCtx.request.post(`${apiBase}/auth/test-session`, {
      data: { user_id: headUserId },
    })
    expect(headLogin.ok()).toBeTruthy()
    const headToken = (await headLogin.json()).access_token as string
    const headAuth = { Authorization: `Bearer ${headToken}` }

    const stuCtx = await browser.newContext({ viewport: { width: 390, height: 844 } })
    const stuPage = await stuCtx.newPage()
    const stuLogin = await stuCtx.request.post(`${apiBase}/auth/test-session`, {
      data: { user_id: studentUserId },
    })
    expect(stuLogin.ok()).toBeTruthy()
    const stuToken = (await stuLogin.json()).access_token as string
    const stuAuth = { Authorization: `Bearer ${stuToken}` }

    // 1. Seed 10x15 (150-seat) layout + dual-hand kit + 25-cue v1 song
    const slug = `e2e-p6-live-${Date.now()}`
    const projRes = await request.post(`${apiBase}/stand/projects`, {
      headers: headAuth,
      data: { name: 'Phase 6 Sustained Live Bench', slug },
    })
    expect(projRes.status()).toBe(201)
    const project = await projRes.json()

    const layoutRes = await request.post(`${apiBase}/stand/projects/${project.id}/layouts`, {
      headers: headAuth,
      data: { name: 'Green 10x15', rows: 10, cols: 15 },
    })
    expect(layoutRes.status()).toBe(201)
    const layout = await layoutRes.json()

    const seatsKit: Record<string, Array<{ item: string; hand: string }>> = {}
    for (let r = 0; r < 10; r += 1) {
      for (let c = 0; c < 15; c += 1) {
        seatsKit[`${r},${c}`] = [{ item: 'เพลท', hand: 'ขวา' }]
      }
    }
    const eqRes = await request.put(`${apiBase}/stand/layouts/${layout.id}/equipment`, {
      headers: headAuth,
      data: {
        version: 1,
        equipment: {
          items: { เพลท: { kind: 'สองหน้า', states: { เขียว: '#16a34a', ขาว: '#f8fafc' } } },
          seats: seatsKit,
        },
      },
    })
    expect(eqRes.ok()).toBeTruthy()

    const moveGreen = {
      hand: 'ขวา',
      item: 'เพลท',
      action: 'ยกเขียว',
      state: 'เขียว',
      appearance: '#16a34a',
      visible: true,
      retrigger: false,
    }
    const moveWhite = {
      hand: 'ขวา',
      item: 'เพลท',
      action: 'พลิกขาว',
      state: 'ขาว',
      appearance: '#f8fafc',
      visible: true,
      retrigger: false,
    }
    const mainClips = Array.from({ length: 25 }, (_, idx) => {
      const isEven = idx % 2 === 0
      const mv = isEven ? moveGreen : moveWhite
      const hex = isEven ? '#16a34a' : '#f8fafc'
      const moves: Record<string, Array<typeof moveGreen>> = {}
      const targets: Record<string, string> = {}
      for (let r = 0; r < 10; r += 1) {
        for (let c = 0; c < 15; c += 1) {
          const k = `${r},${c}`
          moves[k] = [mv]
          targets[k] = hex
        }
      }
      return {
        id: `p6-clip-${idx + 1}`,
        duration_beats: 4,
        signal: `คิวที่ ${idx + 1}`,
        kind: 'นับ',
        line: null,
        highlight: '',
        movement_confirmed: true,
        moves,
        targets,
      }
    })

    const saveRes = await request.put(`${apiBase}/stand/layouts/${layout.id}/songs/0`, {
      headers: headAuth,
      data: {
        sheet: {
          title: 'เพลงวัดความหน่วง 150 ที่นั่ง',
          bpm: 120,
          meter: '4/4',
          lyrics: [],
          cues: mainClips.map((c) => ({
            signal: c.signal,
            kind: c.kind,
            beats: c.duration_beats,
            line: null,
            highlight: '',
            movement_confirmed: true,
            moves: c.moves,
            targets: c.targets,
          })),
        },
        timeline: {
          schema_version: 1,
          ticks_per_beat: 1,
          lyric_sync_locked: true,
          sections: [],
          lyric_blocks: [],
          main_clips: mainClips,
          overlay_tracks: [],
        },
      },
    })
    expect(saveRes.status()).toBe(200)
    const savedSong = await saveRes.json()

    const readSongRes = await request.get(
      `${apiBase}/stand/layouts/${layout.id}/songs/${savedSong.id}`,
      { headers: headAuth },
    )
    expect(readSongRes.status()).toBe(200)
    const readSong = await readSongRes.json()

    const pubParams = new URLSearchParams({
      version: String(readSong.version),
      equipment_version: String(readSong.equipment_version),
      zones_version: String(readSong.zones_version),
      layout_updated_at: String(readSong.layout_updated_at),
    })
    const pubRes = await request.post(
      `${apiBase}/stand/layouts/${layout.id}/songs/${savedSong.id}/publish?${pubParams.toString()}`,
      { headers: headAuth },
    )
    expect(pubRes.status()).toBe(200)

    expect(
      (
        await request.put(`${apiBase}/stand/layouts/${layout.id}/assignment`, {
          headers: headAuth,
          data: { code: studentCode, name: 'Bench Student', seat: '0,0' },
        })
      ).ok(),
    ).toBeTruthy()
    expect(
      (
        await request.patch(`${apiBase}/stand/projects/${project.id}`, {
          headers: headAuth,
          data: { lifecycle: 'rehearsal' },
        })
      ).ok(),
    ).toBeTruthy()

    // 2. NFR-PERF-2 (admin p95 < 300ms, student p95 < 400ms) & NFR-PERF-3 (<= 200 KB)
    const adminSamples: number[] = []
    const studentSamples: number[] = []
    let studentSheetBytes = 0
    for (let i = 0; i < 20; i += 1) {
      const a0 = performance.now()
      const dash = await request.get(`${apiBase}/stand/layouts/${layout.id}/rehearsal`, {
        headers: headAuth,
      })
      expect(dash.status()).toBe(200)
      adminSamples.push(performance.now() - a0)

      const s0 = performance.now()
      const sheetRes = await request.get(`${apiBase}/stand/review/${slug}/${savedSong.id}`, {
        headers: stuAuth,
      })
      expect(sheetRes.status()).toBe(200)
      const bodyBuf = await sheetRes.body()
      studentSheetBytes = bodyBuf.byteLength
      studentSamples.push(performance.now() - s0)
    }
    adminSamples.sort((a, b) => a - b)
    studentSamples.sort((a, b) => a - b)
    const adminP95 = adminSamples[18]!
    const studentP95 = studentSamples[18]!
    console.info(
      `[6D NFR-PERF-2/3] admin_p95=${adminP95.toFixed(1)}ms (<300ms) student_p95=${studentP95.toFixed(1)}ms (<400ms) student_payload=${studentSheetBytes}B (<=204800B)`,
    )
    expect(adminP95).toBeLessThan(300)
    expect(studentP95).toBeLessThan(400)
    expect(studentSheetBytes).toBeLessThanOrEqual(200 * 1024)

    // 3. Sustained 20-transition Live Polling Latency (p95 <= 2,500ms, zero 429)
    let rateLimitHits = 0
    headPage.on('response', (res) => {
      if (res.status() === 429) rateLimitHits += 1
    })
    stuPage.on('response', (res) => {
      if (res.status() === 429) rateLimitHits += 1
    })

    await headPage.goto(`/stand/${project.id}/live?layoutId=${layout.id}`)
    await headPage.getByRole('button', { name: 'เริ่มคุมสด' }).click()
    await expect(headPage.getByTestId('live-status-pill')).toContainText('กำลังคุมสด')

    await stuPage.goto(`/stand/e/${slug}`)
    await stuPage.getByTestId('live-follow-toggle').click()
    await expect(stuPage.getByRole('heading', { name: 'นับ · คิวที่ 1' })).toBeVisible({
      timeout: 5_000,
    })

    const latenciesMs: number[] = []
    for (let step = 0; step < 20; step += 1) {
      const targetCue = step + 2
      // Stagger click phase across the 2,000ms polling cycle so we sample the full phase distribution
      const phaseDelayMs = (step % 5) * 180
      await sleepMs(phaseDelayMs)

      const putDone = headPage.waitForResponse(
        (r) =>
          r.request().method() === 'PUT' &&
          r.url().includes(`/stand/layouts/${layout.id}/live`) &&
          r.status() === 200,
      )
      const t0 = Date.now()
      await headPage.getByRole('button', { name: 'คิวถัดไป ⏭' }).click()
      await putDone
      await expect(
        stuPage.getByRole('heading', { name: `นับ · คิวที่ ${targetCue}`, exact: true }),
      ).toBeVisible({ timeout: 5_000 })
      latenciesMs.push(Date.now() - t0)
    }

    // Rapid double-step latest-wins coalescing check (< 500ms between steps: cue 21 -> 22 -> 23)
    await headPage.getByRole('button', { name: 'คิวถัดไป ⏭' }).click()
    await sleepMs(120)
    await headPage.getByRole('button', { name: 'คิวถัดไป ⏭' }).click()
    await expect(
      stuPage.getByRole('heading', { name: 'นับ · คิวที่ 23', exact: true }),
    ).toBeVisible({ timeout: 5_000 })

    latenciesMs.sort((a, b) => a - b)
    const medianLat = latenciesMs[Math.floor(latenciesMs.length / 2)]!
    const p95Lat = latenciesMs[Math.min(latenciesMs.length - 1, Math.floor(latenciesMs.length * 0.95))]!
    console.info(
      `[6D Sustained Live Polling (20 transitions)] min=${latenciesMs[0]}ms median=${medianLat}ms p95=${p95Lat}ms max=${latenciesMs[latenciesMs.length - 1]}ms rateLimits=${rateLimitHits}`,
    )

    expect(rateLimitHits).toBe(0)
    expect(p95Lat).toBeLessThanOrEqual(2_500)

    await headCtx.close()
    await stuCtx.close()
  })

  test('Phase 6 5-Role End-to-End Sign-Off Journey (Head, Designer, Drummer/Vocal, Row Staff/Logistics, Student + Zero-Seat 403)', async ({
    browser,
    request,
  }) => {
    test.setTimeout(90_000)
    const apiBase = `${REAL_API}/api/v1`
    const headUserId = Number(process.env.STAND_E2E_HEAD_USER_ID || 0)
    const designerUserId = Number(process.env.STAND_E2E_DESIGNER_USER_ID || 0)
    const staffUserId = Number(process.env.STAND_E2E_STAFF_USER_ID || 0)
    const logisticsUserId = Number(process.env.STAND_E2E_LOGISTICS_USER_ID || staffUserId)
    const studentUserId = Number(process.env.STAND_E2E_STUDENT_USER_ID || 0)
    const unassignedStudentId = Number(process.env.STAND_E2E_SECOND_STUDENT_USER_ID || 0)
    const studentCode = process.env.STAND_E2E_STUDENT_CODE || 'E2E001'

    expect(headUserId).toBeGreaterThan(0)
    expect(designerUserId).toBeGreaterThan(0)
    expect(staffUserId).toBeGreaterThan(0)
    expect(logisticsUserId).toBeGreaterThan(0)
    expect(studentUserId).toBeGreaterThan(0)
    expect(unassignedStudentId).toBeGreaterThan(0)

    const loginContext = async (userId: number, viewport: { width: number; height: number }) => {
      const ctx = await browser.newContext({ viewport })
      const page = await ctx.newPage()
      const res = await ctx.request.post(`${apiBase}/auth/test-session`, {
        data: { user_id: userId },
      })
      expect(res.ok()).toBeTruthy()
      const token = (await res.json()).access_token as string
      return { ctx, page, auth: { Authorization: `Bearer ${token}` } }
    }

    const head = await loginContext(headUserId, { width: 1280, height: 800 })
    const designer = await loginContext(designerUserId, { width: 1280, height: 800 })
    const drummer = await loginContext(staffUserId, { width: 1280, height: 800 })
    const logistics = await loginContext(logisticsUserId, { width: 1280, height: 800 })
    const student = await loginContext(studentUserId, { width: 360, height: 740 })
    const unassigned = await loginContext(unassignedStudentId, { width: 360, height: 740 })

    // 1. HEAD: Create project, layout, equipment, zone, roster & memberships for all 5 personas
    const slug = `e2e-p6-roles-${Date.now()}`
    const projectName = 'Phase 6 Five-Role Secret Stand'
    const projRes = await request.post(`${apiBase}/stand/projects`, {
      headers: head.auth,
      data: { name: projectName, slug },
    })
    expect(projRes.status()).toBe(201)
    const project = await projRes.json()

    expect(
      (
        await request.post(`${apiBase}/stand/projects/${project.id}/members`, {
          headers: head.auth,
          data: { user_id: designerUserId, role: 'designer' },
        })
      ).status(),
    ).toBe(201)
    for (const uid of Array.from(new Set([staffUserId, logisticsUserId]))) {
      const memRes = await request.post(`${apiBase}/stand/projects/${project.id}/members`, {
        headers: head.auth,
        data: { user_id: uid, role: 'staff' },
      })
      expect(memRes.status()).toBe(201)
    }

    const layoutRes = await request.post(`${apiBase}/stand/projects/${project.id}/layouts`, {
      headers: head.auth,
      data: { name: 'Main Stand', rows: 2, cols: 3 },
    })
    expect(layoutRes.status()).toBe(201)
    const layout = await layoutRes.json()

    const kit = {
      items: { เพลท: { kind: 'สองหน้า', states: { เขียว: '#16a34a', ขาว: '#f8fafc' } } },
      seats: {
        '0,0': [{ item: 'เพลท', hand: 'ขวา' }],
        '0,1': [{ item: 'เพลท', hand: 'ขวา' }],
      },
    }
    expect(
      (
        await request.put(`${apiBase}/stand/layouts/${layout.id}/equipment`, {
          headers: head.auth,
          data: { version: 1, equipment: kit },
        })
      ).ok(),
    ).toBeTruthy()
    expect(
      (
        await request.put(`${apiBase}/stand/layouts/${layout.id}/assignment`, {
          headers: head.auth,
          data: { code: studentCode, name: 'Signoff Student', seat: '0,0' },
        })
      ).ok(),
    ).toBeTruthy()

    // Head uses SettingsView UI to transition preparation -> rehearsal and verifies no illegal back-to-preparation button
    await head.page.goto(`/stand/${project.id}/settings`)
    await head.page.getByRole('button', { name: 'เปิดช่วงทบทวน (ซ้อม)' }).click()
    await expect(head.page.getByRole('button', { name: 'ปิดช่วงทบทวน (ล็อก)' })).toBeVisible()
    await expect(head.page.getByRole('button', { name: 'เตรียมงาน', exact: true })).toHaveCount(0)

    // 2. DESIGNER: Authors a v1 song in StandStudioView (.stand-studio-dark), saves & publishes
    const seedSongRes = await request.put(`${apiBase}/stand/layouts/${layout.id}/songs/0`, {
      headers: designer.auth,
      data: {
        sheet: {
          title: 'เพลงตรวจรับ 5 บทบาท',
          bpm: 120,
          meter: '4/4',
          lyrics: ['พิริยาลัย'],
          cues: [
            {
              signal: 'คิวเปิด',
              kind: 'คำร้อง',
              beats: 4,
              line: 1,
              highlight: 'พิริ',
              moves: { '0,0': [{ hand: 'ขวา', item: 'เพลท', action: 'ยกเขียว', state: 'เขียว' }] },
              targets: { '0,0': '#16a34a' },
            },
            {
              signal: 'คิวกลองสอง',
              kind: 'กลอง',
              beats: 4,
              line: null,
              highlight: '',
              moves: { '0,0': [{ hand: 'ขวา', item: 'เพลท', action: 'พลิกขาว', state: 'ขาว' }] },
              targets: { '0,0': '#f8fafc' },
            },
          ],
        },
      },
    })
    expect(seedSongRes.status()).toBe(200)
    const song = await seedSongRes.json()

    await designer.page.goto(`/stand/${project.id}/studio/${song.id}`)
    await expect(designer.page.locator('.stand-root .stand-studio-dark')).toBeVisible()
    await designer.page.getByTestId('studio-save-btn').click()
    await expect(designer.page.getByTestId('studio-save-status')).toContainText('บันทึกแล้ว')
    const pubWait = designer.page.waitForResponse(
      (r) =>
        r.request().method() === 'POST' &&
        r.url().includes(`/stand/layouts/${layout.id}/songs/${song.id}/publish`),
    )
    await designer.page.getByTestId('studio-publish-btn').click()
    expect((await pubWait).status()).toBe(200)

    // 3. DRUMMER / VOCAL LEAD (staff): GalleryView Mode 3 + LiveConductorView (.stand-studio-dark)
    await drummer.page.goto(`/stand/${project.id}/gallery`)
    await drummer.page.getByRole('button', { name: 'ใบคิวพี่กลองและต้นเสียงทั้งโชว์' }).click()
    await expect(drummer.page.locator('.gv-printable')).toContainText('เพลงตรวจรับ 5 บทบาท')
    await expect(drummer.page.getByTestId('gallery-draft-banner')).toHaveCount(0)

    await drummer.page.goto(`/stand/${project.id}/live?layoutId=${layout.id}`)
    await expect(drummer.page.locator('.stand-root .stand-studio-dark')).toBeVisible()
    await drummer.page.getByRole('button', { name: 'เริ่มคุมสด' }).click()
    await expect(drummer.page.getByTestId('live-status-pill')).toContainText('กำลังคุมสด')
    await drummer.page.getByRole('button', { name: 'คิวถัดไป ⏭' }).click()
    await expect(drummer.page.getByText('คิว 2 / 2')).toBeVisible()

    // 4. ROW STAFF / LOGISTICS (staff): AnalyticsView + BadgesView read-only + GalleryView Mode 2
    await logistics.page.goto(`/stand/${project.id}/analytics`)
    await expect(logistics.page.getByText('คลังชนิดอุปกรณ์ของผัง')).toBeVisible()
    await expect(logistics.page.getByText('เพลท', { exact: true })).toBeVisible()

    await logistics.page.goto(`/stand/${project.id}/badges`)
    await expect(
      logistics.page.getByText('สิทธิ์ปัจจุบันสำหรับจัดรายชื่อเป็นแบบอ่านอย่างเดียว'),
    ).toBeVisible()
    await expect(
      logistics.page.getByRole('heading', { name: 'ประวัติการสลับที่นั่ง' }),
    ).toBeVisible()
    // Confirm backend enforces STAND_ROSTER 403 for staff
    const staffSwap = await request.post(`${apiBase}/stand/layouts/${layout.id}/swap-seats`, {
      headers: logistics.auth,
      data: { seat_a: '0,0', seat_b: '0,1', reason: 'Should fail' },
    })
    expect(staffSwap.status()).toBe(403)

    await logistics.page.goto(`/stand/${project.id}/gallery`)
    await logistics.page.getByRole('button', { name: 'ใบเช็กแถวพี่สตาฟ' }).click()
    await expect(logistics.page.locator('.gv-printable')).toContainText('Signoff Student')

    // 5. STUDENT (360px mobile) + Unassigned Zero-Seat 403 anti-leak check
    const zeroSeatRes = await request.get(`${apiBase}/stand/review/${slug}`, {
      headers: unassigned.auth,
    })
    expect(zeroSeatRes.status()).toBe(403)
    const zeroSeatText = await zeroSeatRes.text()
    expect(zeroSeatText).not.toContain(projectName)

    await student.page.goto(`/stand/e/${slug}`)
    await expect(student.page.getByText('ที่นั่งของฉัน · A1')).toBeVisible()
    // 360px mobile overflow sanity check
    const overflowPx = await student.page.evaluate(
      () => document.documentElement.scrollWidth - window.innerWidth,
    )
    expect(overflowPx).toBeLessThanOrEqual(4)

    await student.page.getByTestId('live-follow-toggle').click()
    await expect(student.page.getByRole('heading', { name: 'กลอง · คิวกลองสอง' })).toBeVisible({
      timeout: 5_000,
    })

    // 6. Unified Role x Lifecycle Matrix: lockdown & showcase enforcement
    expect(
      (
        await request.patch(`${apiBase}/stand/projects/${project.id}`, {
          headers: head.auth,
          data: { lifecycle: 'lockdown' },
        })
      ).ok(),
    ).toBeTruthy()

    // Student online revalidation gets 403 and wipes UI + v2 cache
    await student.page.evaluate(() => window.dispatchEvent(new Event('online')))
    await expect(student.page.getByRole('heading', { name: 'กลอง · คิวกลองสอง' })).toHaveCount(0)

    // In lockdown: staff can still run live, but staff edit is 403
    const staffEditInLockdown = await request.put(
      `${apiBase}/stand/layouts/${layout.id}/equipment`,
      { headers: drummer.auth, data: { version: 2, equipment: kit } },
    )
    expect(staffEditInLockdown.status()).toBe(403)
    await drummer.page.getByRole('button', { name: '⏹ หยุดคุมสด' }).click()
    await expect(drummer.page.getByTestId('live-status-pill')).toContainText('ยังไม่เปิดคุมสด')

    // Transition lockdown -> showcase: Designer write & staff live are BOTH 403; Head retains control
    expect(
      (
        await request.patch(`${apiBase}/stand/projects/${project.id}`, {
          headers: head.auth,
          data: { lifecycle: 'showcase' },
        })
      ).ok(),
    ).toBeTruthy()
    const designerEditShowcase = await request.put(
      `${apiBase}/stand/layouts/${layout.id}/equipment`,
      { headers: designer.auth, data: { version: 2, equipment: kit } },
    )
    expect(designerEditShowcase.status()).toBe(403)
    const staffLiveShowcase = await request.put(`${apiBase}/stand/layouts/${layout.id}/live`, {
      headers: drummer.auth,
      data: {
        is_active: true,
        song_id: song.id,
        frame_index: 0,
        mode: 'manual',
        expected_seq: 3,
        expected_release_id: '00000000-0000-4000-8000-000000000000',
        takeover: true,
      },
    })
    expect(staffLiveShowcase.status()).toBe(403)

    // Head can transition showcase -> rehearsal
    expect(
      (
        await request.patch(`${apiBase}/stand/projects/${project.id}`, {
          headers: head.auth,
          data: { lifecycle: 'rehearsal' },
        })
      ).ok(),
    ).toBeTruthy()

    await head.ctx.close()
    await designer.ctx.close()
    await drummer.ctx.close()
    await logistics.ctx.close()
    await student.ctx.close()
    await unassigned.ctx.close()
  })
})
