import { expect, test } from '@playwright/test'
import { mockStaffSeatsApi } from './fixtures'

test('staff: จัดที่นั่ง — เลือกหลัก → ค้นชื่อ → วางลงที่นั่ง (ผ่าน /roster และ redirect เดิม)', async ({ page }) => {
  await mockStaffSeatsApi(page)
  await page.goto('/admin/staff-seats')
  await expect(page).toHaveURL(/\/admin\/events\/1\/roster\?tab=seats/)

  // Wrapping Mini-Map โผล่ (หลัก 1, หลัก 2, หลัก 3)
  await expect(page.getByRole('button', { name: /หลัก 1/ })).toBeVisible()
  // แถว B1 อยู่บนสุดในหลัก 1 และมีปุ่ม "ลงชื่อ"
  await expect(page.getByText('B1')).toBeVisible()

  await page.getByRole('button', { name: 'ลงชื่อ' }).first().click()

  // AppModal เปิด → ค้นชื่อ (พิมพ์ ≥2 ตัวอักษร)
  const dialog = page.getByRole('dialog')
  await expect(dialog).toBeVisible()
  await dialog.getByPlaceholder(/พิมพ์ชื่อ/).fill('เด็ก')
  await dialog.getByRole('button', { name: /เด็ก หนึ่ง/ }).click()

  // หลัง assign สำเร็จ → ชื่อโผล่ในลิสต์ตำแหน่ง
  await expect(page.getByText('เด็ก หนึ่ง')).toBeVisible()
})

test('staff: ชนที่นั่งเดิม → conflict modal → ย้าย', async ({ page }) => {
  await mockStaffSeatsApi(page, { conflictOnFirstAssign: true })
  await page.goto('/admin/events/1/roster?tab=seats')

  await page.getByRole('button', { name: 'ลงชื่อ' }).first().click()
  const dialog = page.getByRole('dialog')
  await dialog.getByPlaceholder(/พิมพ์ชื่อ/).fill('เด็ก')
  await dialog.getByRole('button', { name: /เด็ก หนึ่ง/ }).click()

  // conflict modal ขึ้น — "นักเรียนนั่งอยู่แล้ว"
  await expect(page.getByText('นักเรียนนั่งอยู่แล้ว')).toBeVisible()

  // กด "ย้ายมาที่นี่" → resolve → modal ปิด
  await page.getByRole('button', { name: 'ย้ายมาที่นี่' }).click()
  await expect(page.getByText('นักเรียนนั่งอยู่แล้ว')).toBeHidden()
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
