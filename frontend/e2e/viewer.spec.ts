import { expect, test } from '@playwright/test'
import { mockPublicApi } from './fixtures'

test.beforeEach(async ({ page }) => {
  await mockPublicApi(page)
})

test('ผู้ชม: /e แสดงทุกงานของตัวเอง (ไม่ต้องกรอกรหัส) แล้วกดเข้าโพย', async ({ page }) => {
  await page.goto('/e')

  await expect(page.getByText('งานที่คุณมีชื่ออยู่ (2)')).toBeVisible()
  // งานที่ยังไม่เผยแพร่เห็นได้แต่ยังกดไม่ได้
  await expect(page.getByText('รอผู้ดูแลเผยแพร่')).toBeVisible()
  // ปุ่มออกจาก Pixel มีเฉพาะหน้าแรก
  await expect(page.getByRole('button', { name: 'ออกจาก Pixel' })).toBeVisible()

  await page.getByRole('button', { name: /กีฬาสี 69 — โซนกลาง/ }).click()
  await expect(page.getByRole('heading', { name: 'แถว A · ที่นั่ง 1' })).toBeVisible()
  await expect(page).toHaveURL(/\/e\/sport69/)
})

test('ผู้ชม: โพย → โฟกัส → ฉากถัดไป', async ({ page }) => {
  await page.goto('/e/sport69')

  // ตรงเข้าโพยที่นั่งตัวเอง (ไม่ต้องใส่รหัสล็อกอินแล้ว — ผูกกับบัญชีผ่าน SSO)
  await expect(page.getByRole('heading', { name: 'แถว A · ที่นั่ง 1' })).toBeVisible()
  await expect(page.getByText('นาย ตัวอย่าง')).toBeVisible()
  await expect(page.getByText('เปิดตัว').first()).toBeVisible()

  await page.getByRole('button', { name: 'เปิดโหมดโฟกัส' }).click()

  await expect(page.getByTestId('focus-code')).toHaveText('ด้าน A')
  await expect(page.getByTestId('next-cue')).toContainText('02 (ขาว)')

  await page.getByRole('button', { name: 'ฉากถัดไป' }).click()
  await expect(page.getByTestId('focus-code')).toHaveText('ด้าน B')
  await expect(page.getByTestId('next-cue')).toContainText('01 (แดงสด)')
})

test('ผู้ชม: ไม่มีชื่อใน roster (403) → แสดงข้อความ ไม่จอขาว', async ({ page }) => {
  // route ที่ลงทะเบียนทีหลังจะชนะ mockPublicApi ของ beforeEach
  await page.route('**/my-seat', (route) =>
    route.fulfill({ status: 403, contentType: 'application/json', body: JSON.stringify({ detail: 'NOT_IN_ROSTER' }) }),
  )
  await page.goto('/e/sport69')

  await expect(page.getByRole('heading', { name: 'ยังเห็นโพยไม่ได้' })).toBeVisible()
  await expect(page.getByText(/ยังไม่มีชื่อในรายชื่อที่นั่ง/)).toBeVisible()
})

test('ผู้ชม: งานยังไม่เผยแพร่ (404) → บอกให้ผู้ดูแลเผยแพร่ก่อน', async ({ page }) => {
  await page.route('**/my-seat', (route) =>
    route.fulfill({ status: 404, contentType: 'application/json', body: JSON.stringify({ detail: 'event ยังไม่เผยแพร่' }) }),
  )
  await page.goto('/e/sport69')

  await expect(page.getByRole('heading', { name: 'ยังเห็นโพยไม่ได้' })).toBeVisible()
  await expect(page.getByText(/ยังไม่เปิดให้ผู้ชม/)).toBeVisible()
})

test('ผู้ชม: ออฟไลน์แล้วยังเปิดโพยจาก cache ได้', async ({ page }) => {
  await page.goto('/e/sport69')
  await expect(page.getByRole('heading', { name: 'แถว A · ที่นั่ง 1' })).toBeVisible()

  // ตัด API ทั้งหมด (refresh + my-seat + meta) แล้ว reload — ต้องมาจาก localStorage cache
  await page.unroute('**/api/v1/**')
  await page.route('**/api/v1/**', (route) => route.abort())
  await page.reload()

  await expect(page.getByText(/กำลังใช้ข้อมูลออฟไลน์/)).toBeVisible()
  await expect(page.getByRole('heading', { name: 'แถว A · ที่นั่ง 1' })).toBeVisible()
  await expect(page.getByText('เปิดตัว').first()).toBeVisible()
})
