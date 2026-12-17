import { expect, test } from '@playwright/test'
import { mockAdminSeatViewerApi } from './fixtures'

test('event workspace: กดเมนูตรวจป้ายรายที่นั่งจากแถบข้าง → เลือกแถวและหลัก → เปิดโหมดโฟกัส', async ({ page }) => {
  await page.setViewportSize({ width: 1280, height: 900 })
  await mockAdminSeatViewerApi(page)
  await page.goto('/admin/events/1')

  const navLink = page.getByRole('link', { name: 'ตรวจป้ายรายที่นั่ง' })
  await expect(navLink).toBeVisible()
  await navLink.click()
  await expect(page).toHaveURL(/\/admin\/events\/1\/seat-viewer$/)

  // ค่าเริ่มต้น แถว A · ที่นั่ง 1
  await expect(page.getByRole('heading', { name: 'แถว A · ที่นั่ง 1' })).toBeVisible()
  await expect(page.getByText('นาย ตัวอย่าง')).toBeVisible()
  await expect(page.getByText('01 แดงสด').first()).toBeVisible()

  // เปลี่ยน dropdown แถว → B และ หลัก → 2
  await page.getByLabel('เลือกแถว').selectOption('1')
  await page.getByLabel('เลือกหลัก').selectOption('1')

  await expect(page.getByRole('heading', { name: 'แถว B · ที่นั่ง 2' })).toBeVisible()
  await expect(page.getByText('นางสาว ทดสอบ')).toBeVisible()
  await expect(page.getByText('02 ขาว').first()).toBeVisible()

  // เปิดโหมดโฟกัสเหมือนฝั่งนักเรียน
  await page.getByRole('button', { name: 'เปิดโหมดโฟกัส' }).click()
  await expect(page.getByTestId('focus-code')).toHaveText('ด้าน A')
  await expect(page.getByTestId('next-cue')).toContainText('02 (แดงสด)')

  await page.getByRole('button', { name: 'ฉากถัดไป' }).click()
  await expect(page.getByTestId('focus-code')).toHaveText('ด้าน B')
})

test('event workspace: เลือกช่องปิด → แสดงแจ้งเตือนช่องปิด', async ({ page }) => {
  await mockAdminSeatViewerApi(page)
  await page.goto('/admin/events/1/seat-viewer')

  await page.getByLabel('เลือกแถว').selectOption('0')
  await page.getByLabel('เลือกหลัก').selectOption('2')

  await expect(page.getByRole('heading', { name: /แถว A · ที่นั่ง 3 \(ช่องปิด\)/ })).toBeVisible()
})

test.describe('mobile bottom nav', () => {
  test.use({ viewport: { width: 390, height: 844 } })

  test('มือถือ: แถบล่างมี 5 ช่องและเข้าตรวจโพยผ่านเพิ่มเติมโดยไม่ทับปุ่มเปิดโหมดโฟกัส', async ({ page }) => {
    await mockAdminSeatViewerApi(page)
    await page.goto('/admin/events/1')

    const nav = page.getByRole('navigation', { name: 'เมนูงาน' })
    await expect(nav.getByRole('link', { name: 'ภาพรวม' })).toBeVisible()
    await expect(nav.getByRole('link', { name: 'ฉาก' })).toBeVisible()
    await expect(nav.getByRole('link', { name: 'คนและที่นั่ง' })).toBeVisible()
    await expect(nav.getByRole('link', { name: 'คิวสด' })).toBeVisible()
    await expect(nav.getByRole('link', { name: /ดูโพย/ })).toHaveCount(0)

    const moreBtn = nav.getByRole('button', { name: 'เพิ่มเติม' })
    await moreBtn.click()
    const sheet = page.getByRole('dialog', { name: 'เพิ่มเติม' })
    await expect(sheet).toBeVisible()

    // กด Escape ปิดแผ่นและคืน focus กลับปุ่มเพิ่มเติม
    await page.keyboard.press('Escape')
    await expect(sheet).toBeHidden()
    await expect(moreBtn).toBeFocused()

    // เปิดอีกครั้งแล้วเข้าตรวจโพยรายที่นั่ง
    await moreBtn.click()
    await sheet.getByRole('link', { name: /ตรวจโพยรายที่นั่ง/ }).click()
    await expect(page).toHaveURL(/\/admin\/events\/1\/seat-viewer$/)
    await expect(page.getByRole('heading', { name: 'แถว A · ที่นั่ง 1' })).toBeVisible()

    const focusBtn = page.getByRole('button', { name: 'เปิดโหมดโฟกัส' })
    await expect(focusBtn).toBeVisible()
    await focusBtn.click()
    await expect(page.getByTestId('focus-code')).toHaveText('ด้าน A')
  })
})
