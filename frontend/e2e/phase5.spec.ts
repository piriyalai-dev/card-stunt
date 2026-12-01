import { expect, test, type Page, type Route } from '@playwright/test'
import { authUser, eventAdmin } from './fixtures'

const cheeringEvent = { ...eventAdmin, project_mode: 'cheering_stand', house_id: 3 }

const showcase = {
  slug: 'sport69',
  name: 'แสตน 70',
  event_date: '2026-12-01',
  published_version: 1,
  watermark: { enabled: true },
  props: [
    { id: 50, name: 'ถุงมือแดง', short: null, color_hex: '#ff0000', icon: null, kind: 'glove', order_index: 0 },
  ],
  sections: [
    {
      id: 5, code: '01', title: 'เพลงเปิด', kind: 'grid_timeline', bpm: 120, default_beats: 4,
      slot_mode: 'single', rows: 2, cols: 2, lyrics: [],
      frames: [
        {
          id: 9, name: 'เฟรมแรก', code: null, cue: 'ยกมือ', beats: 4, start_ms: 0, duration_ms: 2000,
          grid_data: [50, null, null, null], grid_l: null, grid_r: null,
          lyric_line: 'พวกเรา', lyric_highlight: null,
        },
        {
          id: 10, name: 'เฟรมสอง', code: null, cue: 'ก้ม', beats: 4, start_ms: 2000, duration_ms: 2000,
          grid_data: [null, 50, null, null], grid_l: null, grid_r: null,
          lyric_line: null, lyric_highlight: null,
        },
      ],
    },
  ],
}

async function fulfillJson(route: Route, data: unknown, status = 200): Promise<void> {
  await route.fulfill({ status, contentType: 'application/json', body: JSON.stringify(data) })
}

async function mockAuth(page: Page): Promise<void> {
  await page.route('**/api/v1/auth/refresh', (route) =>
    fulfillJson(route, { access_token: 'e2e-token', user: authUser }),
  )
  await page.route('**/api/v1/auth/me', (route) => fulfillJson(route, authUser))
}

test.use({ viewport: { width: 1280, height: 900 } })

test('settings: การ์ดความปลอดภัย + kill switch บันทึกจริง', async ({ page }) => {
  let patchBody: Record<string, unknown> | null = null

  await page.route('**/api/v1/**', async (route) => {
    const key = `${route.request().method()} ${new URL(route.request().url()).pathname}`
    if (key === 'POST /api/v1/auth/refresh')
      return fulfillJson(route, { access_token: 'e2e-token', user: authUser })
    if (key === 'GET /api/v1/auth/me') return fulfillJson(route, authUser)
    if (key === 'GET /api/v1/events/1') return fulfillJson(route, cheeringEvent)
    if (key === 'GET /api/v1/events/1/palettes') return fulfillJson(route, [])
    if (key === 'PATCH /api/v1/events/1') {
      patchBody = route.request().postDataJSON() as Record<string, unknown>
      return fulfillJson(route, {
        ...cheeringEvent,
        viewer_locked: Boolean(patchBody.viewer_locked),
        showcase_enabled: Boolean(patchBody.showcase_enabled),
      })
    }
    return fulfillJson(route, { detail: `not mocked: ${key}` }, 404)
  })

  await page.goto('/admin/events/1/settings')
  await expect(page.getByText('ความปลอดภัยของผู้ชม')).toBeVisible()
  await expect(page.getByText('ลายน้ำไดนามิก')).toBeVisible()

  await page.getByRole('switch', { name: 'ล็อกการเข้าดูทันที' }).click()
  await page.getByRole('button', { name: /บันทึกการตั้งค่า/ }).click()

  await expect.poll(() => patchBody?.viewer_locked).toBe(true)
})

test('showcase: แอนิเมชันรวม + ลายน้ำผู้ชม', async ({ page }) => {
  await mockAuth(page)
  await page.route('**/api/v1/viewer/events/sport69/showcase', (route) =>
    fulfillJson(route, showcase),
  )

  await page.goto('/showcase/sport69')

  await expect(page.getByText('แสตน 70')).toBeVisible()
  await expect(page.getByText('ยกมือ')).toBeVisible()
  await expect(page.getByText('ถุงมือแดง').first()).toBeVisible()
  // ลายน้ำไดนามิก = ชื่อแกลเลอรี + บัญชีผู้ชม (ซ้ำทั่วจอ)
  await expect(page.getByText(/Showcase · admin/).first()).toBeVisible()
})
