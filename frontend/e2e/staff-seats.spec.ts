import { expect, test } from '@playwright/test'
import { mockStaffSeatsApi } from './fixtures'

test('staff: จัดที่นั่ง — เลือกแถว → ค้นชื่อ → วางลงที่นั่ง', async ({ page }) => {
  await mockStaffSeatsApi(page)
  await page.goto('/admin/staff-seats')

  // แถบเลือกแถวโผล่ (แถว A + แถว B)
  await expect(page.getByRole('button', { name: /แถว A/ })).toBeVisible()

  // คลิก "ลงชื่อ" ที่ตำแหน่งแรก (ไม่ blocked)
  await page.getByRole('button', { name: 'ลงชื่อ' }).first().click()

  // modal เปิด → ค้นชื่อ (พิมพ์ ≥2 ตัวอักษร)
  await page.getByPlaceholder(/พิมพ์ชื่อ/).fill('เด็ก')
  await page.getByRole('button', { name: /เด็ก หนึ่ง/ }).click()

  // หลัง assign สำเร็จ → ชื่อโผล่ในการ์ดตำแหน่ง
  await expect(page.getByText('เด็ก หนึ่ง')).toBeVisible()
})

test('staff: ชนที่นั่งเดิม → conflict modal → ย้าย', async ({ page }) => {
  await mockStaffSeatsApi(page, { conflictOnFirstAssign: true })
  await page.goto('/admin/staff-seats')

  await page.getByRole('button', { name: 'ลงชื่อ' }).first().click()
  await page.getByPlaceholder(/พิมพ์ชื่อ/).fill('เด็ก')
  await page.getByRole('button', { name: /เด็ก หนึ่ง/ }).click()

  // conflict modal ขึ้น — "นักเรียนนั่งอยู่แล้ว"
  await expect(page.getByText('นักเรียนนั่งอยู่แล้ว')).toBeVisible()

  // กด "ย้ายมาที่นี่" → resolve → modal ปิด
  await page.getByRole('button', { name: 'ย้ายมาที่นี่' }).click()
  await expect(page.getByText('นักเรียนนั่งอยู่แล้ว')).toBeHidden()
})
