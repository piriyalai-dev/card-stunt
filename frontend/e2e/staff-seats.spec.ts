import { expect, test } from '@playwright/test'
import { mockStaffSeatsApi } from './fixtures'

test('staff: จัดที่นั่ง — เลือกหลัก → ค้นชื่อ → วางลงที่นั่ง (ผ่าน /roster และ redirect เดิม)', async ({ page }) => {
  await mockStaffSeatsApi(page)
  await page.goto('/admin/staff-seats')
  await expect(page).toHaveURL(/\/admin\/events\/1\/roster\?tab=seats/)

  // Wrapping Mini-Map โผล่ (หลัก 1, หลัก 2, หลัก 3)
  await expect(page.getByRole('button', { name: /หลัก 1/ })).toBeVisible()
  // แถว B1 อยู่บนสุดในหลัก 1 และมีปุ่ม "จัดคน"
  await expect(page.getByText('B1')).toBeVisible()

  await page.getByRole('button', { name: /หลัก 2/ }).click()
  await expect(page.getByText('B2')).toBeVisible()
  await page.getByRole('button', { name: 'จัดคน', exact: true }).first().click()
  await expect(page).toHaveURL(/events\/1\/roster\/assign\/11\/1\/1/)

  await page.getByPlaceholder(/พิมพ์ชื่อ/).fill('เด็ก')
  await page.getByRole('button', { name: /เด็ก หนึ่ง/ }).click()
  await expect(page.getByRole('button', { name: 'เลือกคนใหม่' })).toBeVisible()
  await page.getByRole('button', { name: 'ลงชื่อที่นี่' }).click()
  await expect(page).toHaveURL(/roster\?tab=seats&stand=11&col=1/)
  await expect(page.getByRole('heading', { name: /หลัก 2/ })).toBeVisible()
  await expect(page.getByText('เด็ก หนึ่ง')).toBeVisible()
  await expect(page.getByRole('button', { name: 'จัดคนที่นั่งนี้' })).toBeVisible()

  // ค้นหาพิกัดว่าง A02 → ชี้ไปที่นั่งว่าง A2 และเปิดหน้าจัดคนได้
  await page.getByLabel('ค้นหาตำแหน่งหรือรายชื่อ').fill('A02')
  await expect(page.getByText('ที่นั่งว่าง')).toBeVisible()
  const searchCard = page.locator('section').filter({ hasText: 'ที่นั่งว่าง' }).first()
  await searchCard.getByRole('button', { name: 'จัดคน', exact: true }).first().click()
  await expect(page).toHaveURL(/events\/1\/roster\/assign\/11\/0\/1/)
})

test('staff: a legacy seat assignment forwards its context through the event shell', async ({ page }) => {
  await mockStaffSeatsApi(page)
  await page.goto('/admin/staff-seats/assign/1/11/0/0?view=table#seat')
  await expect(page).toHaveURL(/events\/1\/roster\/assign\/11\/0\/0\?view=table#seat$/)
  await expect(page.getByPlaceholder(/พิมพ์ชื่อ/)).toBeVisible()
  await page.reload()
  await expect(page.getByPlaceholder(/พิมพ์ชื่อ/)).toBeVisible()
})

test('staff: ชนที่นั่งเดิม → หน้าลงชื่อแสดงตัวเลือกย้าย → ย้าย (conflict_mode=move)', async ({ page }) => {
  await mockStaffSeatsApi(page, { conflictOnFirstAssign: true })
  await page.goto('/admin/events/1/roster?tab=seats')

  await page.getByRole('button', { name: 'จัดคน', exact: true }).first().click()
  await page.getByPlaceholder(/พิมพ์ชื่อ/).fill('เด็ก')
  await page.getByRole('button', { name: /เด็ก หนึ่ง/ }).click()
  await page.getByRole('button', { name: 'ลงชื่อที่นี่' }).click()

  await expect(page.getByText('นักเรียนนั่งอยู่แล้ว')).toBeVisible()

  const moveReq = page.waitForRequest(
    (r) => r.method() === 'PUT' && r.url().includes('/seats/'),
  )
  await page.getByRole('button', { name: 'ย้ายมาที่นี่' }).click()
  expect(((await moveReq).postDataJSON() as { conflict_mode?: string }).conflict_mode).toBe('move')
  await expect(page).toHaveURL(/roster\?tab=seats/)
  await expect(page.getByText('เด็ก หนึ่ง')).toBeVisible()
})

test('staff: ที่นั่งมีคนนั่งอยู่แล้วแสดงเฉพาะนำออก ไม่มีฟอร์มลงชื่อทับซ้อน', async ({ page }) => {
  await mockStaffSeatsApi(page, { occupiedSeat: { row: 0, col: 0 } })
  await page.goto('/admin/events/1/roster/assign/11/0/0')

  await expect(page.getByText('เด็ก หนึ่ง').filter({ visible: true }).first()).toBeVisible()
  await expect(page.getByRole('button', { name: 'นำออกจากที่นั่ง' })).toBeVisible()
  await expect(page.getByText('ค้นชื่อนักเรียนจาก PIRIvoice')).toHaveCount(0)
  await expect(page.getByPlaceholder(/พิมพ์ชื่อ/)).toHaveCount(0)
  await expect(page.getByRole('button', { name: 'ลงชื่อที่นี่' })).toHaveCount(0)
  await expect(page.getByText(/ออก:.*เข้า:/)).toHaveCount(0)

  page.once('dialog', (d) => void d.accept())
  await page.getByRole('button', { name: 'นำออกจากที่นั่ง' }).click()
  await expect(page).toHaveURL(/roster\?tab=seats&stand=11&col=0/)
})

test('mobile 390×844: Wrapping Mini-Map 33 หลักไม่ล้นจอแนวนอนและเลือกหลัก 33 ได้', async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 })
  await mockStaffSeatsApi(page, { colsCount: 33 })
  await page.goto('/admin/events/1/roster?tab=seats')

  const col33 = page.getByRole('button', { name: /หลัก 33/ })
  await expect(col33).toBeVisible()
  await col33.click()
  await expect(page.getByRole('heading', { name: /หลัก 33/ })).toBeVisible()

  const noOverflow = await page.evaluate(
    () => document.documentElement.scrollWidth <= window.innerWidth + 1,
  )
  expect(noOverflow).toBe(true)
})
