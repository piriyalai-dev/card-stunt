import { expect, test, type Route } from '@playwright/test'
import { authUser, eventAdmin, mockAdminApi, mockPublicApi } from './fixtures'

async function fulfillJson(route: Route, data: unknown, status = 200): Promise<void> {
  await route.fulfill({ status, contentType: 'application/json', body: JSON.stringify(data) })
}

test('settings: การ์ดความปลอดภัย + kill switch บันทึกจริง', async ({ page }) => {
  await page.setViewportSize({ width: 1280, height: 900 })
  let patchBody: Record<string, unknown> | null = null

  await page.route('**/api/v1/**', async (route) => {
    const key = `${route.request().method()} ${new URL(route.request().url()).pathname}`
    if (key === 'POST /api/v1/auth/refresh')
      return fulfillJson(route, { access_token: 'e2e-token', user: authUser })
    if (key === 'GET /api/v1/auth/me') return fulfillJson(route, authUser)
    if (key === 'GET /api/v1/events/1') return fulfillJson(route, eventAdmin)
    if (key === 'GET /api/v1/events/1/palettes') return fulfillJson(route, [])
    if (key === 'PATCH /api/v1/events/1') {
      patchBody = route.request().postDataJSON() as Record<string, unknown>
      return fulfillJson(route, {
        ...eventAdmin,
        viewer_locked: Boolean(patchBody.viewer_locked),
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

test('iframe route memory: จำ route ล่าสุดเมื่อรีโหลด /admin ใน iframe', async ({ page }) => {
  await mockAdminApi(page)
  await page.route('**/api/v1/events', (route) => fulfillJson(route, [eventAdmin]))
  await page.route('**/e2e-host', (route) =>
    route.fulfill({
      status: 200,
      contentType: 'text/html',
      body: '<!doctype html><html><body style="margin:0"><iframe id="app-frame" src="/admin" style="width:1280px;height:800px;border:0"></iframe></body></html>',
    }),
  )
  await page.addInitScript(() => {
    if (!sessionStorage.getItem('pixelstand:e2e-seeded')) {
      localStorage.setItem('pixelstand:app-choice:v1:1', 'pixel')
      sessionStorage.setItem('pixelstand:last-route:v1', '/admin/events/1/live')
      sessionStorage.setItem('pixelstand:e2e-seeded', '1')
    }
  })

  // รันภายใต้ <iframe> เพื่อให้ isEmbedded() เป็น true เหมือน PIRIvoice
  await page.goto('/e2e-host')
  const frame = page.frameLocator('#app-frame')
  await expect(frame.getByRole('heading', { name: 'คิวสดวันแข่ง' })).toBeVisible()
})

test('mobile 390×844 viewer: เปิดหน้าเข้าโฟกัสอัตโนมัติ ไม่มีปุ่มเปิดโฟกัสซ้ำ', async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 })
  await mockPublicApi(page)

  await page.goto('/e/sport69')
  await expect(page.getByRole('button', { name: 'ปิดโหมดโฟกัส' })).toBeVisible()
  await expect(page.getByRole('button', { name: 'เปิดโหมดโฟกัส' })).toHaveCount(0)
  await expect(page.getByRole('navigation', { name: 'เมนูงาน' })).toHaveCount(0)
  await expect(page.getByTestId('focus-code')).toHaveText('ด้าน A')
})
