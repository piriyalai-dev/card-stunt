import { expect, test, type Page } from '@playwright/test'
import { eventAdmin, mockAdminApi, standAdmin, stuntsAdmin } from './fixtures'

test.use({ viewport: { width: 1280, height: 900 }, isMobile: false })

const stand = { ...standAdmin, rows: 9, cols: 33, grid_width: 165, grid_height: 45, blocked_seats: [] }
const scene = { ...stuntsAdmin[0]!, grid_width: stand.grid_width, grid_height: stand.grid_height }

async function mockConversion(page: Page, geometry = stand) {
  await mockAdminApi(page)
  await page.route('**/api/v1/stands/11', (route) => route.fulfill({ json: geometry }))
  await page.route('**/api/v1/events/1/stands', (route) => route.fulfill({ json: [geometry] }))
  await page.route('**/api/v1/stunts/101', (route) => route.fulfill({
    json: { ...scene, grid_width: geometry.grid_width, grid_height: geometry.grid_height },
  }))
  await page.route('**/api/v1/stunts/101/grid', (route) => route.fulfill({
    json: { grid_width: stand.grid_width, grid_height: stand.grid_height, grid_data: Array(stand.grid_width * stand.grid_height).fill(2) },
  }))
}

async function dropImage(page: Page) {
  const files = await page.evaluateHandle(() => {
    const transfer = new DataTransfer()
    const image = '<svg xmlns="http://www.w3.org/2000/svg" width="165" height="45"><path fill="#a92132" d="M0 0h165v45H0z"/><path fill="#fff" d="M0 0h32v12H0z"/></svg>'
    transfer.items.add(new File([image], 'asymmetric.svg', { type: 'image/svg+xml' }))
    return transfer
  })
  await page.locator('[data-testid="pixel-converter-drop"]').dispatchEvent('drop', { dataTransfer: files })
  await files.dispose()
}

test('legacy scene converter forwards event context and imports through undo without a grid write', async ({ page }) => {
  await mockConversion(page)
  let gridWrites = 0
  page.on('request', (request) => {
    if (request.method() === 'PUT' && request.url().endsWith('/grid')) gridWrites += 1
  })
  await page.goto('/admin/stunts/101/convert?from=scene#crop')
  await expect(page).toHaveURL(/events\/1\/stunts\/101\/convert\?from=scene#crop$/)
  await expect(page.getByRole('heading', { name: /แปลงรูปเป็นพิกเซล/ })).toBeVisible()
  await page.reload()
  await dropImage(page)
  const apply = page.getByRole('button', { name: 'ส่งไปที่ Studio' })
  await expect(apply).toBeEnabled()
  await apply.click()
  await expect(page).toHaveURL(/stunts\/101\/studio$/)
  await expect(page.getByText('นำเข้าจากตัวแปลงเป็นพิกเซลแล้ว')).toBeVisible()
  const undo = page.getByRole('button', { name: 'Undo (Ctrl+Z)', exact: true })
  await expect(undo).toBeEnabled()
  await undo.click()
  await expect(page.getByRole('button', { name: 'Redo (Ctrl+Shift+Z)', exact: true })).toBeEnabled()
  expect(gridWrites).toBe(0)
})

test('legacy upload creates one scene and retries its failed grid write', async ({ page }) => {
  await mockConversion(page)
  const created = { ...scene, id: 404, code: 'WAVE', title: 'เวฟ' }
  let creates = 0
  const writes: number[] = []
  await page.route('**/api/v1/events/1/stunts', async (route) => {
    if (route.request().method() !== 'POST') return route.fallback()
    creates += 1
    return route.fulfill({ json: created })
  })
  await page.route('**/api/v1/stunts/404', (route) => route.fulfill({ json: created }))
  await page.route('**/api/v1/stunts/404/grid', async (route) => {
    if (route.request().method() !== 'PUT') return route.fallback()
    writes.push(route.request().postDataJSON().grid_data.length)
    return writes.length === 1 ? route.fulfill({ status: 503, json: { detail: 'ลองบันทึกใหม่' } }) : route.fulfill({ json: created })
  })
  await page.goto('/admin/stunts/upload/1?source=image#crop')
  await expect(page).toHaveURL(/events\/1\/stunts\/upload\?source=image#crop$/)
  await dropImage(page)
  await page.getByPlaceholder(/รหัสฉาก/).fill(created.code)
  await page.getByPlaceholder(/ชื่อฉาก/).fill(created.title)
  await page.getByRole('button', { name: 'สร้างเป็นด้าน A' }).click()
  await expect(page.getByText(/สร้างฉาก WAVE แล้ว/)).toBeVisible()
  await page.getByRole('button', { name: 'บันทึกรูปอีกครั้ง' }).click()
  await expect(page).toHaveURL(/stunts\/404\/studio$/)
  expect(creates).toBe(1)
  expect(writes).toEqual([7425, 7425])
})

test('an in-shell converter rejects a scene from a different event', async ({ page }) => {
  await mockConversion(page)
  await page.route('**/api/v1/events/2', (route) => route.fulfill({ json: { ...eventAdmin, id: 2 } }))
  await page.goto('/admin/events/2/stunts/101/convert')
  await expect(page.getByText('ฉากนี้ไม่อยู่ในกิจกรรมที่เปิด')).toBeVisible()
  await expect(page.locator('[data-testid="pixel-converter-drop"]')).toHaveCount(0)
})

test('the converter drops an obsolete worker reply after an allowlist change', async ({ page }) => {
  const alternate = { ...standAdmin, sub_rows: 3, sub_cols: 4, grid_width: 12, grid_height: 6 }
  await mockConversion(page, alternate)
  await page.addInitScript(() => {
    const replies: Array<(color: number) => void> = []
    class DelayedWorker extends EventTarget {
      postMessage(input: { id: number; gw: number; gh: number }) {
        replies.push((color) => {
          const grid = new Int32Array(input.gw * input.gh).fill(color)
          this.dispatchEvent(new MessageEvent('message', { data: { id: input.id, grid } }))
        })
      }
      terminate() {
        // Deliberately deliver queued replies after disposal to exercise the receiver guard.
      }
    }
    Reflect.set(window, 'Worker', DelayedWorker)
    Reflect.set(window, 'conversionReplies', replies)
  })
  await page.goto('/admin/events/1/stunts/101/convert')
  await dropImage(page)
  const replyCount = () => page.evaluate(() => Reflect.get(window, 'conversionReplies').length)
  await expect.poll(replyCount).toBe(1)
  await page.getByRole('button', { name: '01', exact: true }).click()
  await expect.poll(replyCount).toBe(2)
  const sendReply = (index: number, color: number) => page.evaluate(({ reply, id }) => {
    Reflect.get(window, 'conversionReplies')[reply](id)
  }, { reply: index, id: color })
  const apply = page.getByRole('button', { name: 'ส่งไปที่ Studio' })
  await sendReply(0, 1)
  await expect(apply).toHaveCount(0)
  await sendReply(1, 2)
  await expect(apply).toBeEnabled()
  await expect(page.getByText('72 / 72 ช่องมีสี')).toBeVisible()
})

test('upload can copy a scene from a different project into a destination stand', async ({ page }) => {
  await mockConversion(page)
  const sourceProject = { ...eventAdmin, id: 2, name: 'โครงการเทส' }
  const source = {
    ...scene, id: 221, event_id: sourceProject.id, code: 'TEST', title: 'รูปที่ทดลอง', has_grid: true,
    preview_url: '/api/v1/stunts/221/preview?v=test',
  }
  const copied = { ...source, id: 223, event_id: eventAdmin.id, code: 'FINAL', stand_id: stand.id, status: 'draft' }
  await page.route('**/api/v1/events', route => route.fulfill({ json: [eventAdmin, sourceProject] }))
  await page.route('**/api/v1/events/2/stunts', route => route.fulfill({ json: [source] }))
  await page.route('**/api/v1/events/1/stunts/copy', route => route.fulfill({ status: 201, json: copied }))
  await page.route('**/api/v1/stunts/223', route => route.fulfill({ json: copied }))
  await page.route('**/api/v1/stunts/223/grid', route => route.fulfill({
    json: { grid_width: stand.grid_width, grid_height: stand.grid_height, grid_data: [] },
  }))

  await page.goto('/admin/events/1/stunts/upload')
  const dialog = page.getByRole('dialog', { name: 'คัดลอกฉากจากโครงการอื่น' })
  async function selectSource() {
    await page.getByRole('button', { name: 'เลือกจากโครงการอื่น' }).click()
    await dialog.getByLabel('โครงการต้นทาง').selectOption({ label: sourceProject.name })
    await dialog.getByLabel('ฉากต้นทาง').selectOption(String(source.id))
  }
  await selectSource()
  await dialog.getByRole('button', { name: 'นำภาพไปแปลงใหม่' }).click()
  await expect(page.getByPlaceholder(/ชื่อฉาก/)).toHaveValue(source.title)
  await expect(page.getByRole('button', { name: 'สร้างเป็นด้าน A' })).toBeEnabled()
  await selectSource()
  await expect(dialog.getByLabel('แสตนปลายทาง')).toHaveValue(String(stand.id))
  await dialog.getByLabel('รหัสฉากใหม่').fill(copied.code)
  const request = page.waitForRequest('**/api/v1/events/1/stunts/copy')
  await dialog.getByRole('button', { name: 'คัดลอกฉาก', exact: true }).click()
  expect((await request).postDataJSON()).toEqual({
    source_event_id: sourceProject.id, source_stunt_id: source.id, stand_id: stand.id, code: copied.code,
  })
  await expect(page).toHaveURL(/stunts\/223\/studio$/)
})
