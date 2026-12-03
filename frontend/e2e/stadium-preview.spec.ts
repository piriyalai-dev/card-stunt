import { expect, test } from '@playwright/test'
import type { Frame } from '@playwright/test'
import { mockAdminApi } from './fixtures'

// 3D iframe ใช้ main thread ร่วมกัน — เผื่อเวลาให้ scene สร้างเสร็จใน headless
test.setTimeout(60_000)

test.describe('desktop', () => {
  test.use({ viewport: { width: 1280, height: 900 } })

  test('event workspace: เปิดพรีวิว 3D จากเมนู และ controls ทำงาน', async ({ page }) => {
    await mockAdminApi(page)
    await page.goto('/admin/events/1')

    const navLink = page
      .getByRole('link', { name: /พรีวิว 3D/ })
      .filter({ visible: true })
      .first()
    await navLink.click()
    await expect(page).toHaveURL(/\/admin\/events\/1\/stadium$/)
    await expect(page.getByRole('heading', { name: 'พรีวิว 3D' })).toBeVisible()

    const iframe = page.locator('iframe[title="พรีวิว 3D"]')
    await expect(iframe).toHaveAttribute('src', /stadium-viewer\.html/)
    await expect(iframe).toBeVisible()

    const panel = page.locator('aside')

    // ค่าเริ่มต้น = ฉาก live (101 ด้าน A)
    await expect(panel.getByRole('combobox')).toHaveValue('101')
    await expect(
      panel.getByRole('button', { name: 'ด้าน A (หน้า)' }),
    ).toHaveAttribute('aria-pressed', 'true')

    // เปลี่ยนมุมกล้อง
    const overview = panel.getByRole('button', { name: 'ภาพรวม' })
    await overview.click()
    await expect(overview).toHaveAttribute('aria-pressed', 'true')

    // เปลี่ยนไปฉากด้าน B → ด้าน B ถูกเลือก (และ viewer จะหมุนป้าย)
    await panel.getByRole('combobox').selectOption('102')
    await expect(
      panel.getByRole('button', { name: 'ด้าน B (หลัง)' }),
    ).toHaveAttribute('aria-pressed', 'true')

    // สลับ visibility switch
    const students = panel.getByRole('switch', { name: /นักเรียน/ })
    await expect(students).toHaveAttribute('aria-checked', 'true')
    // viewer 3D ใช้ main thread ร่วมกัน — ใน headless (software WebGL) การรอ
    // actionability ของ Playwright อาจค้าง จึง dispatch click ตรงที่ element
    await students.dispatchEvent('click')
    await expect(students).toHaveAttribute('aria-checked', 'false')
  })

  test('คลิกป้าย 3D แล้วเห็นหลัก/แถวและป้าย 5×5', async ({ page }) => {
    await mockAdminApi(page)
    await page.goto('/admin/events/1/stadium')

    const iframe = page.locator('iframe[title="พรีวิว 3D"]')
    await iframe.waitFor()
    const frame = page.frames().find((f) => f.url().includes('stadium-viewer.html'))
    expect(frame).toBeTruthy()
    const viewer = frame as Frame

    await viewer.waitForFunction(
      () =>
        Boolean(
          (
            window as unknown as {
              Stand3D?: { getState(): { atlas: { A: boolean } } }
            }
          ).Stand3D?.getState().atlas.A,
        ),
      undefined,
      { timeout: 30_000 },
    )

    const position = await viewer.evaluate(() =>
      (
        window as unknown as {
          Stand3D: {
            projectBoard(col: number, row: number): { x: number; y: number }
          }
        }
      ).Stand3D.projectBoard(1, 1),
    )
    await viewer.locator('canvas').click({ position })
    await expect(page.getByText('หลัก 2 · แถว B')).toBeVisible()
  })

  test('deep link ?stunt=102 เลือกฉากด้าน B ให้ทันที', async ({ page }) => {
    await mockAdminApi(page)
    await page.goto('/admin/events/1/stadium?stunt=102')

    const panel = page.locator('aside')
    await expect(panel.getByRole('combobox')).toHaveValue('102')
    await expect(
      panel.getByRole('button', { name: 'ด้าน B (หลัง)' }),
    ).toHaveAttribute('aria-pressed', 'true')
    await expect(page.getByText('เลือกเอง').filter({ visible: true })).toBeVisible()
  })

  test('deep link ที่ไม่ถูกต้องถูกเพิกเฉยและกลับไปใช้ฉาก live', async ({ page }) => {
    await mockAdminApi(page)
    await page.goto('/admin/events/1/stadium?stunt=99999')

    const panel = page.locator('aside')
    await expect(panel.getByRole('combobox')).toHaveValue('101')
    await expect(
      panel.getByRole('button', { name: 'ด้าน A (หน้า)' }),
    ).toHaveAttribute('aria-pressed', 'true')
  })
})

test.describe('mobile', () => {
  test.use({ viewport: { width: 390, height: 844 } })

  test('มือถือ: เปิด sheet ตัวเลือกการแสดงผลได้', async ({ page }) => {
    await mockAdminApi(page)
    await page.goto('/admin/events/1/stadium')

    await expect(page.locator('iframe[title="พรีวิว 3D"]')).toBeVisible()
    await page.getByRole('button', { name: 'ตัวเลือกการแสดงผล' }).click()

    const sheet = page.getByRole('dialog', { name: 'ตัวเลือกการแสดงผล' })
    await expect(sheet).toBeVisible()
    await expect(sheet.getByRole('combobox')).toHaveValue('101')
    await expect(
      sheet.getByRole('button', { name: 'ด้าน A (หน้า)' }),
    ).toHaveAttribute('aria-pressed', 'true')
  })
})
