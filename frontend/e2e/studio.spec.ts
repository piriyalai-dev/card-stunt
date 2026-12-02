import { expect, test, type Page, type Route } from '@playwright/test'
import { authUser, standAdmin } from './fixtures'

// studio tests ใช้ desktop viewport (เห็นทั้งแสตน + ไทม์ไลน์พร้อมกัน) · มี mobile test แยกด้านล่าง
test.use({ viewport: { width: 1280, height: 900 } })

const now = '2026-12-01T00:00:00Z'

const section = {
  id: 5, event_id: 1, stand_id: 11, order_index: 0, kind: 'grid_timeline',
  code: '01', title: 'เพลงเปิด', status: 'draft', bpm: 120, default_beats: 4,
  time_signature: '4/4', slot_mode: 'single', audio_path: null, notes: null,
  created_at: now, updated_at: now,
}

const prop = {
  id: 50, event_id: 1, name: 'ถุงมือแดง', short: 'แดง', color_hex: '#ff0000',
  icon: null, kind: 'glove', is_default: true, order_index: 0, created_at: now, updated_at: now,
}

const action = {
  id: 60, event_id: 1, name: 'ก้ม', icon: null, description: null, order_index: 0,
  created_at: now, updated_at: now,
}

const frame = (id: number, order: number, name: string) => ({
  id, section_id: 5, order_index: order, code: null, name, cue: null, insight: null,
  beats: null, lyric_line: null, lyric_highlight: null,
  grid_data: [null, null, null, null, null, null], grid_l: null, grid_r: null, notes: null,
  created_at: now, updated_at: now,
})

async function fulfillJson(route: Route, data: unknown, status = 200): Promise<void> {
  await route.fulfill({ status, contentType: 'application/json', body: JSON.stringify(data) })
}

async function mockStudio(page: Page): Promise<void> {
  await page.route('**/api/v1/**', async (route) => {
    const req = route.request()
    const url = new URL(req.url())
    const path = url.pathname
    const method = req.method()
    const key = `${method} ${path}`

    if (key === 'POST /api/v1/auth/refresh') return fulfillJson(route, { access_token: 'e2e-token', user: authUser })
    if (key === 'GET /api/v1/auth/me') return fulfillJson(route, authUser)
    if (key === 'GET /api/v1/sections/5') return fulfillJson(route, section)
    if (key === 'GET /api/v1/stands/11') return fulfillJson(route, standAdmin)
    if (key === 'GET /api/v1/events/1/props') return fulfillJson(route, [prop])
    if (key === 'GET /api/v1/events/1/actions') return fulfillJson(route, [action])
    if (key === 'GET /api/v1/sections/5/frames') return fulfillJson(route, [frame(9, 0, 'เฟรม 1')])
    if (key === 'GET /api/v1/sections/5/tracks') return fulfillJson(route, [])
    if (key === 'GET /api/v1/sections/5/lyrics') return fulfillJson(route, [])
    if (key === 'POST /api/v1/sections/5/frames') return fulfillJson(route, frame(10, 1, 'เฟรม 2'))
    if (key === 'POST /api/v1/sections/5/tracks')
      return fulfillJson(route, { id: 3, section_id: 5, name: 'แทร็กท่า 1', order_index: 0 })
    if (key === 'GET /api/v1/tracks/3/clips') return fulfillJson(route, [])
    if (key === 'POST /api/v1/tracks/3/clips')
      return fulfillJson(route, {
        id: 77, track_id: 3, action_id: 60, target_type: 'global', target: {},
        start_ms: 0, duration_ms: 2000,
      })
    if (key === 'POST /api/v1/sections/5/lyrics')
      return fulfillJson(route, {
        id: 90, section_id: 5, text: 'พวกเรา', kind: 'lyric', start_ms: 0, duration_ms: 2000, order_index: 0,
      })
    if (key === 'PATCH /api/v1/frames/9') {
      const body = req.postDataJSON() as { grid_data?: Array<number | null> }
      return fulfillJson(route, { ...frame(9, 0, 'เฟรม 1'), grid_data: body.grid_data ?? frame(9, 0, 'f').grid_data })
    }
    if (key === 'PATCH /api/v1/sections/5') {
      const body = req.postDataJSON() as { bpm?: number }
      return fulfillJson(route, { ...section, bpm: body.bpm ?? section.bpm })
    }
    if (key === 'POST /api/v1/sections/5/audio')
      return fulfillJson(route, { ...section, audio_path: 'sections/5/audio.mp3' })
    if (key === 'GET /api/v1/sections/5/audio-url')
      return fulfillJson(route, { audio_url: '/api/v1/media/sections/5/audio.mp3?exp=1&sig=x' })
    if (path.startsWith('/api/v1/media/')) return route.fulfill({ status: 404, body: '' })
    return fulfillJson(route, { detail: `not mocked: ${key}` }, 404)
  })
}

test('cheering: timeline studio — ลงอุปกรณ์ที่ที่นั่ง + เพิ่มเฟรม', async ({ page }) => {
  await mockStudio(page)
  await page.goto('/admin/sections/5/studio')

  await expect(page.getByText('01 · เพลงเปิด')).toBeVisible()

  const patchReq = page.waitForRequest((r) => r.method() === 'PATCH' && r.url().endsWith('/frames/9'))
  await page.getByTitle('A1').click()
  const req = await patchReq
  const body = JSON.parse(req.postData() ?? '{}') as { grid_data?: Array<number | null> }
  expect(body.grid_data?.[0]).toBe(50)

  const postReq = page.waitForRequest(
    (r) => r.method() === 'POST' && r.url().endsWith('/sections/5/frames'),
  )
  await page.getByRole('button', { name: /เพิ่มเฟรม/ }).click()
  await postReq
})

test('cheering: timeline studio — undo การวาด + ทำสำเนาเฟรม', async ({ page }) => {
  await mockStudio(page)
  await page.goto('/admin/sections/5/studio')
  await expect(page.getByText('01 · เพลงเปิด')).toBeVisible()

  // วาดช่อง A1
  const paintReq = page.waitForRequest((r) => r.method() === 'PATCH' && r.url().endsWith('/frames/9'))
  await page.getByTitle('A1').click()
  await paintReq

  // undo → PATCH เดิมกลับเป็น grid ว่าง (ค่าแรก null)
  const undoReq = page.waitForRequest((r) => r.method() === 'PATCH' && r.url().endsWith('/frames/9'))
  await page.getByTitle('ย้อนกลับ (Ctrl+Z)').click()
  const req = await undoReq
  const body = JSON.parse(req.postData() ?? '{}') as { grid_data?: Array<number | null> }
  expect(body.grid_data?.[0]).toBeNull()

  // ทำสำเนาเฟรม → POST create frame
  const cloneReq = page.waitForRequest(
    (r) => r.method() === 'POST' && r.url().endsWith('/sections/5/frames'),
  )
  await page.getByTitle('ทำสำเนาเฟรม').click()
  await cloneReq
})

test('cheering: mobile — สลับแท็บแสตน/ไทม์ไลน์', async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 })
  await mockStudio(page)
  await page.goto('/admin/sections/5/studio')
  await expect(page.getByText('01 · เพลงเปิด')).toBeVisible()

  // เริ่มที่แท็บ "แสตน" → ไทม์ไลน์ซ่อน
  await expect(page.getByText('เฟรมสี/อุปกรณ์')).toBeHidden()
  await page.getByRole('button', { name: /ไทม์ไลน์/ }).click()
  await expect(page.getByText('เฟรมสี/อุปกรณ์')).toBeVisible()
  await page.getByRole('button', { name: /^แสตน$/ }).click()
  await expect(page.getByText('เฟรมสี/อุปกรณ์')).toBeHidden()
})

test('cheering: timeline studio — อัปโหลดไฟล์เสียง', async ({ page }) => {
  await mockStudio(page)
  await page.goto('/admin/sections/5/studio')
  await expect(page.getByText('01 · เพลงเปิด')).toBeVisible()

  const upReq = page.waitForRequest((r) => r.method() === 'POST' && r.url().endsWith('/sections/5/audio'))
  await page.locator('input[type=file]').setInputFiles({
    name: 'song.mp3',
    mimeType: 'audio/mpeg',
    buffer: Buffer.from('ID3fakeaudio'),
  })
  await upReq
  await expect(page.getByRole('button', { name: /เปลี่ยนเสียง/ })).toBeVisible()
})

test('cheering: timeline studio — เคาะจังหวะแล้วใช้ BPM', async ({ page }) => {
  await mockStudio(page)
  await page.goto('/admin/sections/5/studio')
  await expect(page.getByText('01 · เพลงเปิด')).toBeVisible()

  const tap = page.getByRole('button', { name: 'เคาะจังหวะ' })
  await tap.click()
  await tap.click()
  await tap.click()
  await expect(page.getByText(/≈ \d+ BPM/)).toBeVisible()

  const patchReq = page.waitForRequest(
    (r) => r.method() === 'PATCH' && r.url().endsWith('/sections/5'),
  )
  await page.getByRole('button', { name: 'ใช้ BPM นี้' }).click()
  await patchReq
})

test('cheering: timeline studio — เพิ่มแทร็กท่า + วางคลิป + คำร้อง', async ({ page }) => {
  await mockStudio(page)
  await page.goto('/admin/sections/5/studio')
  await expect(page.getByText('01 · เพลงเปิด')).toBeVisible()

  // เพิ่มแทร็ก
  const trackReq = page.waitForRequest((r) => r.method() === 'POST' && r.url().endsWith('/sections/5/tracks'))
  await page.getByRole('button', { name: /เพิ่มแทร็ก/ }).click()
  await trackReq
  await expect(page.getByText('แทร็กท่า 1')).toBeVisible()

  // วางคลิป (เลือก action ถูกตั้งค่าเริ่มต้นแล้ว, target=global)
  await page.getByRole('button', { name: /คลิป/ }).click()
  const clipReq = page.waitForRequest((r) => r.method() === 'POST' && r.url().endsWith('/tracks/3/clips'))
  await page.getByRole('button', { name: 'วางคลิป' }).click()
  await clipReq

  // เพิ่มคำร้อง
  await page.getByRole('button', { name: 'เพิ่ม', exact: true }).click()
  await page.getByPlaceholder(/ข้อความ/).fill('พวกเรา')
  const lyricReq = page.waitForRequest((r) => r.method() === 'POST' && r.url().endsWith('/sections/5/lyrics'))
  await page.getByRole('button', { name: 'เพิ่ม', exact: true }).last().click()
  await lyricReq
})
