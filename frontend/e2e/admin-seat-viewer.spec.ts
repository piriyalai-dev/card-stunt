import { expect, test } from '@playwright/test'
import { mockAdminSeatViewerApi } from './fixtures'

test('event workspace: เปิดตรวจโพยรายที่นั่งแล้วแสดงกริด 5×5 เต็มพื้นที่ทันทีโดยไม่ติด telemetry นักเรียน', async ({ page }) => {
  await page.setViewportSize({ width: 1280, height: 900 })
  const telemetryRequests: string[] = []
  page.on('request', (req) => {
    const url = req.url()
    if (/\/viewer\/events\/|\/my-seat|\/version(?:$|[/?#])|\/pong(?:$|[/?#])|\/ack(?:$|[/?#])/.test(url)) {
      telemetryRequests.push(`${req.method()} ${url}`)
    }
  })

  await mockAdminSeatViewerApi(page, { draftStunt: true })
  await page.goto('/admin/events/1')

  const moreBtn = page.getByRole('button', { name: 'เพิ่มเติม' })
  await expect(moreBtn).toBeVisible()
  await moreBtn.click()
  await expect(page).toHaveURL(/\/admin\/events\/1\/more$/)
  await expect(page.getByRole('heading', { name: 'เพิ่มเติม' })).toBeVisible()
  await page.getByRole('link', { name: 'ตรวจโพย', exact: true }).click()
  await expect(page).toHaveURL(/\/admin\/events\/1\/seat-viewer$/)

  // ค่าเริ่มต้น แถว A · ที่นั่ง 1 — ต้องเห็นกริด PlateGrid ทันทีโดยไม่ต้องกด "เปิดโหมดโฟกัส"
  await expect(page.getByRole('heading', { name: 'แถว A · ที่นั่ง 1' })).toBeVisible()
  await expect(page.getByText('นาย ตัวอย่าง')).toBeVisible()
  await expect(page.getByText(/ดูอย่างเดียว\s*·\s*ฉบับ v\.3/)).toBeVisible()
  await expect(page.getByRole('button', { name: 'เปิดโหมดโฟกัส' })).toHaveCount(0)

  const plate = page.getByTestId('admin-seat-plate')
  await expect(plate).toBeVisible()
  await expect(page.getByText('ด้าน A', { exact: true })).toBeVisible()
  await expect(page.getByText('01 แดงสด').first()).toBeVisible()

  // สลับฉากถัดไปบนกริดทันที
  await page.getByRole('button', { name: 'ฉากถัดไป' }).click()
  await expect(page.getByText('ด้าน B', { exact: true })).toBeVisible()
  await expect(page.getByText('02 ขาว').first()).toBeVisible()

  // กด "ทุกฉาก" เพื่อกางดูครบทุกฉากในที่นั่งนี้
  await page.getByRole('button', { name: /ทุกฉาก/ }).click()
  await expect(page.getByRole('heading', { name: /ทุกฉากของแถว A · ที่นั่ง 1/ })).toBeVisible()

  // เปลี่ยน dropdown แถว → B และ หลัก → 2
  await page.getByLabel('เลือกแถว').selectOption('1')
  await page.getByLabel('เลือกหลัก').selectOption('1')

  await expect(page.getByRole('heading', { name: 'แถว B · ที่นั่ง 2', exact: true })).toBeVisible()
  await expect(page.getByText('นางสาว ทดสอบ')).toBeVisible()

  // เปิดโหมดรวมร่าง → ต้องขึ้นป้ายเตือนค้าง + ฉากร่าง (ID บวก) ขึ้นป้าย "ฉบับร่าง"
  await page.getByLabel('รวมฉากที่ยังไม่เผยแพร่').check()
  await expect(page.getByText(/รวมร่าง · ดูอย่างเดียว\s*·\s*ฉบับ v\.3/)).toBeVisible()
  await expect(page.getByRole('status')).toContainText('ยังไม่เผยแพร่จริงให้นักเรียน')
  const cueSection = page.locator('section').first()
  await expect(cueSection.getByText('ฉบับร่าง', { exact: true })).toHaveCount(0)
  await page.getByLabel('เลือกฉาก').selectOption('2')
  await expect(page.getByText('D1 ฉากร่างทดสอบ', { exact: true })).toBeVisible()
  await expect(cueSection.getByText('ฉบับร่าง', { exact: true })).toBeVisible()

  // ไม่มีการยิง telemetry ฝั่งนักเรียนเลย
  expect(telemetryRequests).toEqual([])
})

test('event workspace: listRosters 500 แจ้งเตือนแต่ยังค้นพิกัดผ่าน stands ได้ / 403 ไม่กวน', async ({ page }) => {
  await mockAdminSeatViewerApi(page, { rosterErrorStatus: 500 })
  await page.goto('/admin/events/1/seat-viewer')
  await expect(page.getByRole('heading', { name: 'แถว A · ที่นั่ง 1' })).toBeVisible()
  await expect(page.getByText(/โหลดรายชื่อนักเรียนไม่ได้/)).toBeVisible()

  await page.unroute('**/api/v1/**')
  await mockAdminSeatViewerApi(page, { rosterErrorStatus: 403 })
  await page.goto('/admin/events/1/seat-viewer')
  await expect(page.getByRole('heading', { name: 'แถว A · ที่นั่ง 1' })).toBeVisible()
  await expect(page.getByText(/โหลดรายชื่อนักเรียนไม่ได้/)).toHaveCount(0)
})

test('event workspace: ฉาก ready แสดงป้ายพร้อมเผยแพร่ แยกจากฉบับร่าง', async ({ page }) => {
  await mockAdminSeatViewerApi(page, { draftStunt: true, readyStunt: true })
  await page.goto('/admin/events/1/seat-viewer')
  await page.getByLabel('รวมฉากที่ยังไม่เผยแพร่').check()
  await page.getByLabel('เลือกฉาก').selectOption('3')
  await expect(page.getByText('R1 ฉากพร้อมเผยแพร่', { exact: true })).toBeVisible()
  const cueSection = page.locator('section').first()
  await expect(cueSection.getByText('พร้อมเผยแพร่', { exact: true })).toBeVisible()
  await expect(cueSection.getByText('ฉบับร่าง', { exact: true })).toHaveCount(0)
})

test('event workspace: listStunts 500 แจ้งเตือนและไม่ถือสถานะฉากเป็นเผยแพร่', async ({ page }) => {
  await mockAdminSeatViewerApi(page, { draftStunt: true, stuntsErrorStatus: 500 })
  await page.goto('/admin/events/1/seat-viewer')
  await expect(page.getByRole('heading', { name: 'แถว A · ที่นั่ง 1' })).toBeVisible()
  await expect(page.getByText(/โหลดสถานะฉากไม่ได้/)).toBeVisible()

  await page.getByLabel('รวมฉากที่ยังไม่เผยแพร่').check()
  await page.getByLabel('เลือกฉาก').selectOption('2')
  await expect(page.getByText('D1 ฉากร่างทดสอบ', { exact: true })).toBeVisible()
  const cueSection = page.locator('section').first()
  await expect(cueSection.getByText('ไม่ทราบสถานะ', { exact: true })).toBeVisible()
  await expect(cueSection.getByText('ฉบับร่าง', { exact: true })).toHaveCount(0)
})

test('event workspace: เลือกช่องปิดและเปิด deep-link ?standId&row&col', async ({ page }) => {
  await mockAdminSeatViewerApi(page)
  await page.goto('/admin/events/1/seat-viewer?standId=11&row=1&col=1')

  await expect(page.getByRole('heading', { name: 'แถว B · ที่นั่ง 2', exact: true })).toBeVisible()
  await expect(page.getByText('นางสาว ทดสอบ')).toBeVisible()

  await page.getByLabel('เลือกแถว').selectOption('0')
  await page.getByLabel('เลือกหลัก').selectOption('2')

  await expect(page.getByText(/แถว A · ที่นั่ง 3 \(ช่องปิด\)/)).toBeVisible()
})

test.describe('mobile bottom nav', () => {
  test.use({ viewport: { width: 390, height: 844 } })

  test('มือถือ 360/390: เข้าตรวจโพยผ่านเพิ่มเติม แล้วกริดกว้างเต็มพื้นที่ ≥ 304px ทันที', async ({ page }) => {
    await page.setViewportSize({ width: 360, height: 800 })
    await mockAdminSeatViewerApi(page)
    await page.goto('/admin/events/1')

    const nav = page.getByRole('navigation', { name: 'เมนูงาน' })
    await expect(nav.getByRole('link', { name: 'ภาพรวม' })).toBeVisible()
    await expect(nav.getByRole('link', { name: 'ขอความช่วยเหลือ' })).toBeVisible()
    await expect(nav.getByRole('link', { name: 'คนและที่นั่ง' })).toBeVisible()
    await expect(nav.getByRole('link', { name: 'คิวสด' })).toBeVisible()
    await expect(nav.getByRole('link', { name: /ดูโพย/ })).toHaveCount(0)

    const moreBtn = nav.getByRole('button', { name: 'เพิ่มเติม' })
    await moreBtn.click()
    await expect(page).toHaveURL(/\/admin\/events\/1\/more$/)
    await expect(page.getByRole('heading', { name: 'เพิ่มเติม' })).toBeVisible()

    // ปุ่มย้อนกลับกลับเข้าหน้างานเดิม
    await page.goBack()
    await expect(page).toHaveURL(/\/admin\/events\/1$/)

    // เข้าหน้าเพิ่มเติมอีกครั้งแล้วเข้าตรวจโพยรายที่นั่ง
    await moreBtn.click()
    await page.getByRole('link', { name: 'ตรวจโพย', exact: true }).click()
    await expect(page).toHaveURL(/\/admin\/events\/1\/seat-viewer$/)
    await expect(page.getByRole('heading', { name: 'แถว A · ที่นั่ง 1' })).toBeVisible()

    const box = await page.getByTestId('admin-seat-plate').boundingBox()
    expect(box?.width ?? 0).toBeGreaterThanOrEqual(304)
  })
})
