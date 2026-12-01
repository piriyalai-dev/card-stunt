import { expect, test, type Page, type Route } from '@playwright/test'
import { authUser, eventAdmin } from './fixtures'

const analytics = {
  event_id: 1,
  event_name: 'แสตน 70',
  props: [
    { id: 50, name: 'ถุงมือแดง', color_hex: '#ff0000', total_uses: 3, max_simultaneous: 2, suggested_order: 3 },
  ],
  seat_complexity: [{ stand_id: 11, row: 0, col: 0, label: 'A1', changes: 2 }],
  impossible_swaps: [{ stand_id: 11, row: 0, col: 0, label: 'A1', from: [50], to: [51], duration_ms: 1000 }],
  seat_packing: [{ stand_id: 11, row: 0, col: 0, label: 'A1', props: [50] }],
  readiness: { total_seats: 4, assigned: 1, percent: 25 },
}

const sections = [
  { id: 5, event_id: 1, stand_id: 11, order_index: 0, kind: 'grid_timeline', code: '01',
    title: 'เพลงเปิด', status: 'published', bpm: 120, default_beats: 4, time_signature: '4/4',
    slot_mode: 'single', audio_path: null, notes: null, created_at: '2026-12-01T00:00:00Z', updated_at: '2026-12-01T00:00:00Z' },
]

const frames = [
  { id: 9, section_id: 5, order_index: 0, code: null, name: 'เฟรมแรก', cue: 'ยกมือ', insight: null, beats: 4,
    lyric_line: null, lyric_highlight: null, grid_data: [null, null, null, null], grid_l: null, grid_r: null,
    notes: null, created_at: '2026-12-01T00:00:00Z', updated_at: '2026-12-01T00:00:00Z' },
  { id: 10, section_id: 5, order_index: 1, code: null, name: 'เฟรมสอง', cue: 'ก้ม', insight: null, beats: 4,
    lyric_line: null, lyric_highlight: null, grid_data: [null, null, null, null], grid_l: null, grid_r: null,
    notes: null, created_at: '2026-12-01T00:00:00Z', updated_at: '2026-12-01T00:00:00Z' },
]

async function fulfillJson(route: Route, data: unknown, status = 200): Promise<void> {
  await route.fulfill({ status, contentType: 'application/json', body: JSON.stringify(data) })
}

async function mockPhase4(page: Page): Promise<void> {
  await page.route('**/api/v1/**', async (route) => {
    const req = route.request()
    const url = new URL(req.url())
    const path = url.pathname
    const key = `${req.method()} ${path}`
    if (key === 'POST /api/v1/auth/refresh') return fulfillJson(route, { access_token: 'e2e-token', user: authUser })
    if (key === 'GET /api/v1/auth/me') return fulfillJson(route, authUser)
    if (key === 'GET /api/v1/events/1') return fulfillJson(route, { ...eventAdmin, project_mode: 'cheering_stand' })
    if (key === 'GET /api/v1/events/1/analytics') return fulfillJson(route, analytics)
    if (key === 'GET /api/v1/events/1/sections') return fulfillJson(route, sections)
    if (key === 'GET /api/v1/sections/5/frames') return fulfillJson(route, frames)
    if (key === 'POST /api/v1/events/1/cheering-live')
      return fulfillJson(route, { mode: 'cheering', section_id: 5, frame_index: 1, is_active: true, published_version: 1 })
    if (key === 'GET /api/v1/events/1/live') return fulfillJson(route, { event_id: 1, slug: 'sport69', current_stunt_id: null, current_index: null, total: 0, published_version: 1, is_active: false, stunt_ids: [] })
    if (path.endsWith('/live')) return route.abort()
    return fulfillJson(route, { detail: `not mocked: ${key}` }, 404)
  })
}

test.use({ viewport: { width: 1280, height: 900 } })

test('cheering: หน้าวิเคราะห์แสดง inventory + readiness', async ({ page }) => {
  await mockPhase4(page)
  await page.goto('/admin/events/1/analytics')
  await expect(page.getByText('ยอดอุปกรณ์ (คำนวณทั้งงาน)')).toBeVisible()
  await expect(page.getByText('ถุงมือแดง').first()).toBeVisible()
  await expect(page.getByText('25%')).toBeVisible()
  await expect(page.getByText(/จุดเปลี่ยนอุปกรณ์ไม่ทัน/)).toBeVisible()
})

test('cheering: conductor — เลื่อนเฟรม + ออกอากาศ', async ({ page }) => {
  await mockPhase4(page)
  await page.goto('/admin/events/1/conductor')
  await expect(page.getByText('เฟรมแรก')).toBeVisible()

  await page.getByRole('button', { name: /ถัดไป/ }).click()
  await expect(page.getByText('เฟรมสอง')).toBeVisible()

  const post = page.waitForRequest((r) => r.method() === 'POST' && r.url().endsWith('/events/1/cheering-live'))
  await page.getByRole('button', { name: /ออกอากาศ/ }).click()
  await post
})
