import { expect, test, type Route } from '@playwright/test'
import { authUser, eventAdmin } from './fixtures'

async function fulfillJson(route: Route, data: unknown, status = 200): Promise<void> {
  await route.fulfill({ status, contentType: 'application/json', body: JSON.stringify(data) })
}

test.use({ viewport: { width: 1280, height: 900 } })

test('settings: การ์ดความปลอดภัย + kill switch บันทึกจริง', async ({ page }) => {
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
