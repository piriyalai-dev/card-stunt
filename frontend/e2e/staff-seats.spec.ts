import { expect, test } from '@playwright/test'
import { mockStaffSeatsApi } from './fixtures'

test('staff: จัดที่นั่ง — เลือกแถว → เปิดหน้าลงชื่อ → ค้นชื่อ → วางลงที่นั่ง', async ({ page }) => {
  await mockStaffSeatsApi(page)
  await page.goto('/admin/staff-seats')

  // แถบเลือกแถวโผล่ (แถว A + แถว B)
  await expect(page.getByRole('button', { name: /แถว A/ })).toBeVisible()

  // คลิก "ลงชื่อ" ที่ตำแหน่งแรก (ไม่ blocked) → เปิดหน้าใหม่ (ไม่ใช่ popup)
  await page.getByRole('button', { name: 'ลงชื่อ' }).first().click()
  await expect(page).toHaveURL(/\/admin\/staff-seats\/assign\/1\/11\/0\/0$/)

  // หน้าใหม่มีช่องค้นชื่อ (พิมพ์ ≥2 ตัวอักษร)
  await page.getByPlaceholder(/พิมพ์ชื่อ/).fill('เด็ก')
  await page.getByRole('button', { name: /เด็ก หนึ่ง/ }).click()

  // เลือกแล้วต้องกดยืนยัน → กลับหน้าจัดที่นั่ง → ชื่อโผล่ในการ์ดตำแหน่ง
  await page.getByRole('button', { name: 'ลงชื่อที่นี้' }).click()
  await expect(page).toHaveURL(/\/admin\/staff-seats\?/)
  await expect(page.getByText('เด็ก หนึ่ง')).toBeVisible()
})

test('staff: ชนที่นั่งเดิม → แสดงกล่องย้าย/สลับในหน้า → ย้ายสำเร็จ', async ({ page }) => {
  await mockStaffSeatsApi(page, { conflictOnFirstAssign: true })
  await page.goto('/admin/staff-seats')

  await page.getByRole('button', { name: 'ลงชื่อ' }).first().click()
  await page.getByPlaceholder(/พิมพ์ชื่อ/).fill('เด็ก')
  await page.getByRole('button', { name: /เด็ก หนึ่ง/ }).click()
  await page.getByRole('button', { name: 'ลงชื่อที่นี้' }).click()

  // กล่อง conflict ขึ้น — "นักเรียนนั่งอยู่แล้ว"
  await expect(page.getByText('นักเรียนนั่งอยู่แล้ว')).toBeVisible()

  // กด "ย้ายมาที่นี่" → resolve → กลับหน้าจัดที่นั่ง
  await page.getByRole('button', { name: 'ย้ายมาที่นี่' }).click()
  await expect(page).toHaveURL(/\/admin\/staff-seats\?/)
  await expect(page.getByText('นักเรียนนั่งอยู่แล้ว')).toBeHidden()
})
