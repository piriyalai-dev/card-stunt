import { expect, test, type Page, type Route } from '@playwright/test'
import { authUser } from './fixtures'

const myEvents = [
  { slug: 'stand70', name: 'แสตน 70', event_date: null, row_label: 'A', seat_label: '1', is_open: true },
]

const myCues = {
  slug: 'stand70',
  name: 'แสตน 70',
  published_version: 1,
  row_index: 0,
  col_index: 0,
  row_label: 'A',
  seat_label: '1',
  student: { student_code: '10001', student_name: 'เด็กทดสอบ' },
  watermark: { enabled: true, seat_label: 'A1', student_code: '10001', student_name: 'เด็กทดสอบ' },
  sections: [
    {
      id: 5,
      code: '01',
      title: 'เพลงเปิด',
      kind: 'grid_timeline',
      slot_mode: 'single',
      bpm: 120,
      default_beats: 4,
      props_used: [{ id: 50, name: 'ถุงมือแดง', short: null, color_hex: '#ff0000' }],
      frames: [
        {
          code: null, name: 'เฟรม 1', cue: null, beats: 4, start_ms: 0, duration_ms: 2000,
          prop: 50, actions: ['ก้ม'], lyrics: ['พวกเรา'], neighbor_left: null, neighbor_right: null,
        },
        {
          code: null, name: 'เฟรม 2', cue: null, beats: 4, start_ms: 2000, duration_ms: 2000,
          prop: null, actions: [], lyrics: [], neighbor_left: 50, neighbor_right: null,
        },
      ],
    },
  ],
}

async function fulfillJson(route: Route, data: unknown, status = 200): Promise<void> {
  await route.fulfill({ status, contentType: 'application/json', body: JSON.stringify(data) })
}

async function mockCheering(page: Page): Promise<void> {
  await page.route('**/api/v1/**', async (route) => {
    const req = route.request()
    const url = new URL(req.url())
    const path = url.pathname
    const key = `${req.method()} ${path}`

    if (key === 'POST /api/v1/auth/refresh') return fulfillJson(route, { access_token: 'e2e-token', user: authUser })
    if (key === 'GET /api/v1/auth/me') return fulfillJson(route, authUser)
    if (key === 'GET /api/v1/viewer/my-events') return fulfillJson(route, myEvents)
    if (path.endsWith('/my-cues')) return fulfillJson(route, myCues)
    if (path.endsWith('/version')) return fulfillJson(route, { published_version: 1, updated_at: new Date().toISOString() })
    if (path.endsWith('/live')) return route.abort()
    return fulfillJson(route, { detail: `not mocked: ${key}` }, 404)
  })
}

test('cheering viewer: หน้าแรก → ศูนย์ซ้อม → NOW/NEXT', async ({ page }) => {
  await mockCheering(page)
  await page.goto('/e')

  // หน้าแรก: งานที่ชื่ออยู่ (cheering)
  await expect(page.getByText('แสตน 70').first()).toBeVisible()
  await page.getByRole('button', { name: /แสตน 70/ }).click()

  // เข้า practice hub — seat card A1 + เช็กลิสต์อุปกรณ์
  await expect(page.getByText('A1').first()).toBeVisible({ timeout: 10_000 })
  await expect(page.getByText('ถุงมือแดง').first()).toBeVisible()
  // 🔒 ลายน้ำไดนามิก (ที่นั่ง · รหัส · ชื่อ · เวลา)
  await expect(page.getByText(/A1 · 10001 · เด็กทดสอบ/).first()).toBeVisible()

  // เปิดโค้ด → player NOW/NEXT
  await page.getByRole('button', { name: /เพลงเปิด/ }).click()
  await expect(page.getByText(/NOW/)).toBeVisible()
  await expect(page.getByText(/NEXT/)).toBeVisible()
  await expect(page.getByText('ก้ม').first()).toBeVisible()

  // ตัวปรับความเร็ว
  await expect(page.getByRole('combobox')).toBeVisible()
})
