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
  const moveBody = (await moveReq).postDataJSON() as {
    conflict_mode?: string
    expected_occupant_roster_id?: number | null
    expected_version?: number
  }
  expect(moveBody.conflict_mode).toBe('move')
  expect('expected_occupant_roster_id' in moveBody).toBe(true)
  expect(moveBody.expected_occupant_roster_id).toBeNull()
  expect(moveBody.expected_version).toBe(4)
  await expect(page).toHaveURL(/roster\?tab=seats/)
  await expect(page.getByText('เด็ก หนึ่ง')).toBeVisible()
})

test('staff: ที่นั่งมีคนนั่งอยู่แล้วแสดงนำออก + สลับสองคนแยก ไม่มีฟอร์มลงชื่อทับ', async ({ page }) => {
  await mockStaffSeatsApi(page, { occupiedSeat: { row: 0, col: 0 } })
  await page.goto('/admin/events/1/roster/assign/11/0/0')

  await expect(page.getByText('เด็ก หนึ่ง').filter({ visible: true }).first()).toBeVisible()
  await expect(page.getByRole('button', { name: 'นำออกจากที่นั่ง' })).toBeVisible()
  await expect(page.getByText('ค้นชื่อนักเรียนจาก PIRIvoice')).toHaveCount(0)
  await expect(page.getByRole('button', { name: 'ลงชื่อที่นี่' })).toHaveCount(0)
  await expect(page.getByText(/ออก:.*เข้า:/)).toHaveCount(0)
  await expect(page.getByRole('heading', { name: 'สลับที่นั่งสองคน' })).toBeVisible()

  // เลือกคนที่นั่งอยู่ที่นี่แล้ว → เตือน ไม่มีปุ่มยืนยัน
  await page.getByPlaceholder(/พิมพ์ชื่อ/).fill('เด็ก หนึ่ง')
  await page.getByRole('button', { name: /เด็ก หนึ่ง/ }).click()
  await expect(page.getByText('นักเรียนคนนี้เป็นผู้ครองที่นั่งนี้อยู่แล้ว')).toBeVisible()
  await expect(page.getByRole('button', { name: 'ยืนยันสลับที่นั่ง' })).toHaveCount(0)

  // เลือกคนที่ยังไม่มีที่นั่ง → สลับไม่ได้
  await page.getByRole('button', { name: 'เลือกคนใหม่' }).click()
  await page.getByPlaceholder(/พิมพ์ชื่อ/).fill('เด็ก สาม')
  await page.getByRole('button', { name: /เด็ก สาม/ }).click()
  await expect(page.getByText('นักเรียนคนนี้ยังไม่มีที่นั่งในงานนี้ จึงสลับไม่ได้')).toBeVisible()
  await expect(page.getByRole('button', { name: 'ยืนยันสลับที่นั่ง' })).toHaveCount(0)

  page.once('dialog', (d) => void d.accept())
  await page.getByRole('button', { name: 'นำออกจากที่นั่ง' }).click()
  await expect(page).toHaveURL(/roster\?tab=seats&stand=11&col=0/)
})

test('staff: สลับสองคนที่มีที่นั่งอยู่แล้ว — แสดงก่อน/หลัง และส่ง expected occupant/version', async ({ page }) => {
  await mockStaffSeatsApi(page, { swapSeats: true })
  await page.goto('/admin/events/1/roster/assign/11/0/1')

  await expect(page.getByText('เด็ก สอง').filter({ visible: true }).first()).toBeVisible()
  await expect(page.getByRole('heading', { name: 'สลับที่นั่งสองคน' })).toBeVisible()
  await page.getByPlaceholder(/พิมพ์ชื่อ/).fill('เด็ก หนึ่ง')
  await page.getByRole('button', { name: /เด็ก หนึ่ง/ }).click()

  await expect(page.getByTestId('swap-preview-out')).toContainText('เด็ก หนึ่ง — A1 (โซนกลาง)')
  await expect(page.getByTestId('swap-preview-in')).toContainText('เด็ก หนึ่ง → A2')
  await expect(page.getByTestId('swap-preview-back')).toContainText('เด็ก สอง → A1 (โซนกลาง)')

  const swapReq = page.waitForRequest(
    (r) => r.method() === 'PUT' && r.url().includes('/seats/'),
  )
  await page.getByRole('button', { name: 'ยืนยันสลับที่นั่ง' }).click()
  const body = (await swapReq).postDataJSON() as {
    pirivoice_user_id?: number
    conflict_mode?: string
    expected_occupant_roster_id?: number | null
    expected_version?: number
  }
  expect(body).toMatchObject({
    pirivoice_user_id: 3001,
    conflict_mode: 'swap',
    expected_occupant_roster_id: 2,
    expected_version: 4,
  })
  await expect(page).toHaveURL(/roster\?tab=seats&stand=11&col=1&assigned=1/)

  await page.goto('/admin/events/1/roster/assign/11/0/1')
  await expect(page.getByText('เด็ก หนึ่ง').filter({ visible: true }).first()).toBeVisible()
  await expect(page.getByText('เด็ก สอง')).toHaveCount(0)
})

test('staff: สลับที่นั่งได้รับ SEAT_STATE_CHANGED → แสดงข้อความและโหลดข้อมูลใหม่', async ({ page }) => {
  await mockStaffSeatsApi(page, { swapSeats: true, staleSwapOnce: true })
  await page.goto('/admin/events/1/roster/assign/11/0/1')
  await page.getByPlaceholder(/พิมพ์ชื่อ/).fill('เด็ก หนึ่ง')
  await page.getByRole('button', { name: /เด็ก หนึ่ง/ }).click()
  await page.getByRole('button', { name: 'ยืนยันสลับที่นั่ง' }).click()

  await expect(page.getByText('ข้อมูลที่นั่งเปลี่ยนไปแล้ว — โหลดใหม่ก่อนยืนยัน')).toBeVisible()
  await expect(page.getByRole('button', { name: 'ยืนยันสลับที่นั่ง' })).toHaveCount(0)
  await expect(page.getByText('เด็ก สอง').filter({ visible: true }).first()).toBeVisible()

  await page.getByPlaceholder(/พิมพ์ชื่อ/).fill('เด็ก หนึ่ง')
  await page.getByRole('button', { name: /เด็ก หนึ่ง/ }).click()
  await page.getByRole('button', { name: 'ยืนยันสลับที่นั่ง' }).click()
  await expect(page).toHaveURL(/roster\?tab=seats&stand=11&col=1&assigned=1/)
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

test('นำออกจากหลักต้องส่งผู้ครองและรุ่นที่เห็น และตรวจใหม่เมื่อ 409', async ({ page }) => {
  await mockStaffSeatsApi(page, { occupiedSeat: { row: 0, col: 0 } })
  let deleted: URL | undefined
  await page.route('**/seats/0/0*', route => {
    if (route.request().method() !== 'DELETE') return route.fallback()
    deleted = new URL(route.request().url())
    return route.fulfill({ status: 409, json: { detail: { code: 'SEAT_STATE_CHANGED' } } })
  })
  await page.goto('/admin/events/1/roster?tab=seats&stand=11&col=0')
  page.once('dialog', d => void d.accept())
  await page.getByRole('button', { name: /นำ เด็ก หนึ่ง ออกจาก/ }).click()
  await expect(page.getByText(/กรุณาตรวจชื่อใหม่ก่อนนำออก/)).toBeVisible()
  expect(deleted?.searchParams.get('expected_version')).toBe('4')
  expect(deleted?.searchParams.get('expected_occupant_roster_id')).toBe('1')
  await expect(page.getByText('นำออกจากที่นั่งแล้ว')).toHaveCount(0)
})

test('หลัง 409 ต้องรอข้อมูลคอลัมน์ใหม่ และปิดการยืนยันเมื่อโหลดไม่สำเร็จ', async ({ page }) => {
  await mockStaffSeatsApi(page, { swapSeats: true, staleSwapOnce: true })
  await page.goto('/admin/events/1/roster/assign/11/0/1')
  await page.getByPlaceholder(/พิมพ์ชื่อ/).fill('เด็ก หนึ่ง')
  await page.getByRole('button', { name: /เด็ก หนึ่ง/ }).click()
  let resume!: () => void
  const hold = new Promise<void>(resolve => { resume = resolve })
  await page.route('**/stands/11/cols/1', async route => {
    await hold
    await route.fulfill({ status: 500, json: { detail: 'โหลดคอลัมน์ไม่ได้' } })
  }, { times: 1 })
  const pending = page.waitForRequest('**/stands/11/cols/1')
  const swap = page.getByRole('button', { name: 'ยืนยันสลับที่นั่ง' })
  await swap.click()
  await pending
  try {
    await expect(swap).toHaveCount(0)
    await expect(page.getByPlaceholder(/พิมพ์ชื่อ/)).toHaveCount(0)
  } finally {
    resume()
  }
  await expect(page.getByText('โหลดคอลัมน์ไม่ได้')).toBeVisible()
  await expect(page.getByRole('button', { name: 'นำออกจากที่นั่ง' })).toHaveCount(0)
  await page.getByRole('button', { name: 'ลองใหม่' }).click()
  await expect(page.getByPlaceholder(/พิมพ์ชื่อ/)).toBeVisible()
  await expect(swap).toHaveCount(0)
})

test('ตารางรายชื่อส่งรุ่นเดิมและไม่ลบซ้ำหลังเปลี่ยนตัวสำรอง', async ({ page }) => {
  await mockStaffSeatsApi(page, { occupiedSeat: { row: 0, col: 0 } })
  let attempts = 0
  await page.route('**/rosters/1*', route => {
    if (route.request().method() !== 'DELETE') return route.fallback()
    attempts++
    const url = new URL(route.request().url())
    expect(url.searchParams.get('expected_version')).toBe('4')
    return route.fulfill({ status: 409, json: { detail: 'กรุณาตรวจชื่อผู้ขึ้นแทน' } })
  })
  await page.goto('/admin/events/1/roster?tab=seats&stand=11')
  await page.getByRole('button', { name: 'ตารางรายชื่อ' }).click()
  page.once('dialog', d => void d.accept())
  await page.getByRole('button', { name: 'นำ เด็ก หนึ่ง ออกจากที่นั่ง' }).click()
  await expect(page.getByText('กรุณาตรวจชื่อผู้ขึ้นแทน')).toBeVisible()
  await expect(page.getByText('นำออกจากที่นั่งแล้ว')).toHaveCount(0)
  expect(attempts).toBe(1)
})
