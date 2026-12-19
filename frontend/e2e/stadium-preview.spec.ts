import { expect, test } from '@playwright/test'
import type { Frame } from '@playwright/test'
import { mockAdminApi, standAdmin } from './fixtures'

// 3D iframe ใช้ main thread ร่วมกัน — เผื่อเวลาให้ scene สร้างเสร็จใน headless
test.setTimeout(60_000)

test.describe('desktop', () => {
  test.use({ viewport: { width: 1280, height: 900 }, deviceScaleFactor: 1, isMobile: false, hasTouch: false })

  test('event workspace: เปิดพรีวิว 3D จากเมนู และ controls ทำงาน', async ({ page }) => {
    await mockAdminApi(page)
    await page.goto('/admin/events/1')

    await page
      .getByRole('button', { name: 'เพิ่มเติม', exact: true })
      .filter({ visible: true })
      .first()
      .click()
    await expect(page).toHaveURL(/\/admin\/events\/1\/more$/)
    await page.getByRole('button', { name: /เอกสารและรายงาน/ }).click()
    const more = page.getByRole('dialog', { name: 'เอกสารและรายงาน' })
    await more.getByRole('link', { name: /พรีวิวแสตน 3D/ }).click()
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
    await expect
      .poll(() => page.frames().some((f) => f.url().includes('stadium-viewer.html')))
      .toBe(true)
    const viewer = page
      .frames()
      .find((f) => f.url().includes('stadium-viewer.html')) as Frame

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

  test('พับแผงควบคุม แสดงชื่อผู้ดู และซูมด้วยลูกกลิ้งครั้งเดียว', async ({ page }) => {
    await mockAdminApi(page)
    await page.addInitScript(() => {
      const paintedPanels = new Set<HTMLCanvasElement>()
      Object.assign(window, { paintedPanels })
      const fillText = CanvasRenderingContext2D.prototype.fillText
      CanvasRenderingContext2D.prototype.fillText = function (text, x, y, maxWidth) {
        if (text === 'Admin E2E' || text === 'Admin' || text === 'E2E') paintedPanels.add(this.canvas)
        if (maxWidth === undefined) fillText.call(this, text, x, y)
        else fillText.call(this, text, x, y, maxWidth)
      }
    })
    await page.goto('/admin/events/1/stadium')
    const iframe = page.locator('iframe[title="พรีวิว 3D"]')
    const panel = page.locator('#stadium-sidebar')
    const close = page.getByRole('button', { name: 'ซ่อนแผงควบคุม' })
    await expect(close).toHaveAttribute('aria-pressed', 'true')
    await expect(iframe).toBeVisible()
    const panelWidth = await iframe.evaluate((el) => el.clientWidth)
    await close.click()
    await expect(panel).toBeHidden()
    await expect.poll(() => iframe.evaluate((el) => el.clientWidth)).toBeGreaterThan(panelWidth)
    const open = page.getByRole('button', { name: 'แสดงแผงควบคุม' })
    await expect(open).toHaveAttribute('aria-pressed', 'false')
    await open.click()
    await expect(panel).toBeVisible()

    const frame = iframe.contentFrame()
    const canvas = frame.locator('canvas')
    const getState = () => canvas.evaluate(() =>
      (window as unknown as {
        Stand3D: { getState(): { visual: { viewerName?: string }; cameraDistance: number } }
      }).Stand3D.getState(),
    )
    await expect.poll(async () => (await getState()).visual.viewerName).toBe('Admin E2E')
    expect(await canvas.evaluate(() =>
      (window as unknown as { paintedPanels: Set<HTMLCanvasElement> }).paintedPanels.size,
    )).toBe(4)

    const { cameraDistance: before } = await getState()
    const target = before * Math.exp(-90 * 0.00055)
    await canvas.dispatchEvent('wheel', { deltaY: -120, deltaMode: 0, cancelable: true })
    await expect
      .poll(async () => Math.abs((await getState()).cameraDistance - target), { timeout: 25_000 })
      .toBeLessThan(0.01)
  })

  test('ทิศทางแถวบนลงล่าง: ภาพไม่พลิก และ A อยู่บน', async ({ page }) => {
    await mockAdminApi(page)
    await page.route('**/api/v1/events/1/stands', (route) =>
      route.fulfill({
        status: 200,
        contentType: 'application/json',
        body: JSON.stringify([
          {
            ...standAdmin,
            row_direction: 'top_to_bottom',
            col_direction: 'right_to_left',
          },
        ]),
      }),
    )
    await page.goto('/admin/events/1/stadium')

    const iframe = page.locator('iframe[title="พรีวิว 3D"]')
    await iframe.waitFor()
    await expect
      .poll(() => page.frames().some((f) => f.url().includes('stadium-viewer.html')))
      .toBe(true)
    const viewer = page
      .frames()
      .find((f) => f.url().includes('stadium-viewer.html')) as Frame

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

    const state = await viewer.evaluate(() =>
      (
        window as unknown as {
          Stand3D: { getState(): { arch: { rowDirection: string; colDirection: string } } }
        }
      ).Stand3D.getState(),
    )
    expect(state.arch.rowDirection).toBe('top_to_bottom')
    expect(state.arch.colDirection).toBe('right_to_left')

    // logical seat (0,0) = แถว A หลัก 1 → อยู่บนขวา
    const position = await viewer.evaluate(() =>
      (
        window as unknown as {
          Stand3D: { projectBoard(col: number, row: number): { x: number; y: number } }
        }
      ).Stand3D.projectBoard(0, 0),
    )
    await viewer.locator('canvas').click({ position })
    await expect(page.getByText('หลัก 1 · แถว A')).toBeVisible()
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
