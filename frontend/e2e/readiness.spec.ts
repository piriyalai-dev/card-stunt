import { expect, test, type Page, type Route } from '@playwright/test'
import { mockAdminApi } from './fixtures'

const readinessPayload = {
  event_id: 1,
  slug: 'sport69',
  generated_ms: 1_760_000_000_000,
  data_age_ms: 120,
  presence_enabled: true,
  presence_available: true,
  cue_ack_enabled: true,
  live: {
    live_seq: 5,
    current_stunt_id: 101,
    current_index: 0,
    total: 2,
    is_active: true,
    published_version: 3,
  },
  summary: {
    seats_total: 5,
    blocked: 1,
    assigned: 5,
    empty: 0,
    unmapped: 0,
    healthy: 2,
    degraded: 1,
    unreachable: 1,
    unknown: 1,
    unassigned_identities: 0,
    cue: { synced: 2, received_not_applied: 1, stale: 1, none: 1 },
  },
  stands: [
    {
      id: 11,
      name: 'โซนกลาง',
      rows: 2,
      cols: 3,
      sub_rows: 5,
      sub_cols: 5,
      row_direction: 'bottom_to_top',
      col_direction: 'left_to_right',
      row_label_style: 'alpha',
      col_label_style: 'numeric',
      row_label_prefix: '',
      col_label_prefix: '',
      blocked_seats: [{ row: 0, col: 2 }],
      seats: [
        {
          row_index: 0, col_index: 0, row_label: 'A', seat_label: '1',
          student_name: 'นาย ตัวอย่าง', student_code: '10001',
          state: 'healthy', reason: null, ever_connected: true,
          last_verified_ms: 1_760_000_000_000, last_http_ms: 1_760_000_000_000,
          next_state_at_ms: 1_760_000_055_000,
          cue: { state: 'synced', received_seq: 5, applied_seq: 5, live_displayed: true, ack_stunt_id: 101, ack_age_ms: 50 },
          network: { visibility: 'visible', mode: 'focus', cache_ok: true, srtt_ms: 80, jitter_ms: 10 },
          sessions: [{ sid_short: 'aaaa1111', primary: true, visibility: 'visible', mode: 'focus', cue_state: 'synced', last_verified_ms: 1_760_000_000_000 }],
        },
        {
          row_index: 0, col_index: 1, row_label: 'A', seat_label: '2',
          student_name: 'นางสาว ทดสอบ', student_code: '10002',
          state: 'degraded', reason: 'hidden', ever_connected: true,
          last_verified_ms: 1_760_000_000_000, last_http_ms: null,
          next_state_at_ms: null,
          cue: { state: 'received_not_applied', received_seq: 5, applied_seq: 0, live_displayed: false, ack_stunt_id: null, ack_age_ms: 40 },
          network: { visibility: 'hidden', mode: 'list', cache_ok: true, srtt_ms: 400, jitter_ms: 90 },
          sessions: [{ sid_short: 'bbbb2222', primary: true, visibility: 'hidden', mode: 'list', cue_state: 'received_not_applied', last_verified_ms: 1_760_000_000_000 }],
        },
        {
          row_index: 1, col_index: 0, row_label: 'B', seat_label: '1',
          student_name: 'นาย หายไป', student_code: '10003',
          state: 'unreachable', reason: 'no_verified_sse', ever_connected: true,
          last_verified_ms: 1_759_999_900_000, last_http_ms: null,
          next_state_at_ms: null,
          cue: { state: 'stale', received_seq: 4, applied_seq: 4, live_displayed: true, ack_stunt_id: 100, ack_age_ms: 900 },
          network: { visibility: 'visible', mode: 'focus', cache_ok: true, srtt_ms: 1200, jitter_ms: 400 },
          sessions: [{ sid_short: 'cccc3333', primary: true, visibility: 'visible', mode: 'focus', cue_state: 'stale', last_verified_ms: 1_759_999_900_000 }],
        },
        {
          row_index: 1, col_index: 1, row_label: 'B', seat_label: '2',
          student_name: 'นาย ยังไม่เปิด', student_code: '10004',
          state: 'unknown', reason: null, ever_connected: false,
          last_verified_ms: null, last_http_ms: null, next_state_at_ms: null,
          cue: { state: 'none', received_seq: 0, applied_seq: 0, live_displayed: false, ack_stunt_id: null, ack_age_ms: null },
          network: { visibility: null, mode: null, cache_ok: null, srtt_ms: null, jitter_ms: null },
          sessions: [],
        },
        {
          row_index: 1, col_index: 2, row_label: 'B', seat_label: '3',
          student_name: 'นางสาว พร้อม', student_code: '10005',
          state: 'healthy', reason: null, ever_connected: true,
          last_verified_ms: 1_760_000_000_000, last_http_ms: 1_760_000_000_000,
          next_state_at_ms: 1_760_000_055_000,
          cue: { state: 'synced', received_seq: 5, applied_seq: 5, live_displayed: true, ack_stunt_id: 101, ack_age_ms: 30 },
          network: { visibility: 'visible', mode: 'focus', cache_ok: true, srtt_ms: 90, jitter_ms: 12 },
          sessions: [{ sid_short: 'dddd4444', primary: true, visibility: 'visible', mode: 'focus', cue_state: 'synced', last_verified_ms: 1_760_000_000_000 }],
        },
      ],
    },
  ],
}

async function fulfillJson(route: Route, data: unknown, status = 200, headers: Record<string, string> = {}) {
  await route.fulfill({
    status,
    contentType: 'application/json',
    headers,
    body: JSON.stringify(data),
  })
}

async function mockReadiness(page: Page) {
  let requests = 0
  let sawIfNoneMatch = false

  // bootstrap + layout ใช้ mock ชุดเดียวกับหน้า admin อื่น (auth/refresh, me, event, stands, …)
  await mockAdminApi(page)
  await page.route('**/api/v1/events/1/readiness', async (route) => {
    const request = route.request()
    requests += 1
    const inm = request.headers()['if-none-match']
    if (inm) sawIfNoneMatch = true
    if (inm === '"r1"') {
      return route.fulfill({ status: 304, headers: { ETag: '"r1"' } })
    }
    return route.fulfill({
      status: 200,
      contentType: 'application/json',
      headers: { ETag: '"r1"', 'Access-Control-Expose-Headers': 'ETag' },
      body: JSON.stringify(readinessPayload),
    })
  })

  return {
    get requests() {
      return requests
    },
    get sawIfNoneMatch() {
      return sawIfNoneMatch
    },
  }
}

test('readiness: แสดง summary + ผัง 2 ระดับ + เลือกรายการเปิดรายละเอียดเครื่องและลิงก์ตรวจโพย', async ({ page }) => {
  await mockReadiness(page)
  await page.goto('/admin/events/1/readiness')

  await expect(page.getByRole('heading', { name: 'การเชื่อมต่อ' })).toBeVisible()
  await expect(page.getByText('เชื่อมต่อดี', { exact: true }).first()).toBeVisible()
  await expect(page.getByText('ไม่เสถียร', { exact: true }).first()).toBeVisible()
  await expect(page.getByText('ติดต่อไม่ได้', { exact: true }).first()).toBeVisible()
  await expect(page.getByText('ยังไม่มีหลักฐาน', { exact: true }).first()).toBeVisible()

  const map = page.getByTestId('readiness-map')
  await expect(map).toBeVisible()

  // ไม่มีปุ่ม zoom/fullscreen บนหน้าปกติ
  await expect(page.getByRole('button', { name: /ย่อช่อง|ขยายช่อง|พอดีจอ/ })).toHaveCount(0)

  // คลิกแถว A1 ในระดับที่ 2 ของผัง เพื่อเปิดแผงรายละเอียด
  await page.getByRole('button', { name: 'A1 นาย ตัวอย่าง เชื่อมต่อดี', exact: true }).click()
  const dialog = page.getByRole('dialog')
  await expect(dialog).toBeVisible()
  await expect(dialog.getByText('แถว A · ที่นั่ง 1')).toBeVisible()
  await expect(dialog.getByText('นาย ตัวอย่าง')).toBeVisible()
  await expect(dialog.getByRole('link', { name: /ตรวจโพยที่นั่งนี้/ })).toBeVisible()

  // ค่า seq/ACK ซ่อนอยู่ใต้ "รายละเอียดเครื่อง" จนกว่าจะกดเปิด
  await expect(dialog.getByText(/received seq 5/)).toBeHidden()
  await dialog.getByText('รายละเอียดเครื่อง').click()
  await expect(dialog.getByText('แสดงฉากสดแล้ว').first()).toBeVisible()
  await expect(dialog.getByText(/received seq 5/)).toBeVisible()

  await page.keyboard.press('Escape')
  await expect(dialog).toHaveCount(0)
})

test('readiness: poll ด้วย If-None-Match และ 304 ไม่ทำให้ข้อมูลหาย', async ({ page }) => {
  const mock = await mockReadiness(page)
  await page.goto('/admin/events/1/readiness')
  await expect(page.getByRole('heading', { name: 'การเชื่อมต่อ' })).toBeVisible()

  await expect.poll(() => mock.requests).toBeGreaterThanOrEqual(1)
  await expect.poll(() => mock.sawIfNoneMatch, { timeout: 6000 }).toBe(true)
  // 304 ยังคงแสดงผัง/สรุป
  await expect(page.getByTestId('readiness-map')).toBeVisible()
  await expect(page.getByText('นาย ตัวอย่าง').first()).toBeVisible()
})

test('readiness: mobile เข้าผ่านเมนูเพิ่มเติมแล้วเข้าถึงหน้าการเชื่อมต่อ', async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 })
  await mockReadiness(page)
  await page.goto('/admin/events/1')

  await page.getByRole('navigation', { name: 'เมนูงาน' }).getByRole('button', { name: 'เพิ่มเติม', exact: true }).click()
  await page.getByRole('button', { name: /รอบและอุปกรณ์/ }).click()
  await page.getByRole('dialog').getByRole('link', { name: /การเชื่อมต่อ/ }).click()

  await expect(page).toHaveURL(/\/admin\/events\/1\/readiness$/)
  await expect(page.getByRole('heading', { name: 'การเชื่อมต่อ' })).toBeVisible()
})

test('readiness: 404 → แสดงสถานะไม่พบ ไม่จอขาว', async ({ page }) => {
  await mockAdminApi(page)
  await page.route('**/api/v1/events/1/readiness', (route) =>
    fulfillJson(route, { detail: 'ไม่พบ event' }, 404),
  )

  await page.goto('/admin/events/1/readiness')
  await expect(page.getByText(/ไม่พบงานนี้/)).toBeVisible()
})
