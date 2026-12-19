import { expect, test } from '@playwright/test'
import { fieldGuardStatus, mockAdminApi, standAdmin, stuntsAdmin } from './fixtures'

const statusPath = '**/api/v1/events/1/field/status*'
const effectivePath = '**/api/v1/events/1/queue/effective*'

test('field guard open: รายการฉากล็อกการแก้ไขและแสดงสถานะจาก server', async ({ page }) => {
  await mockAdminApi(page)
  await page.route(statusPath, (route) => route.fulfill({
    json: { ...fieldGuardStatus, field_state: 'open', content_editable: false },
  }))
  await page.goto('/admin/events/1/stunts')
  await expect(page.getByRole('status').filter({ hasText: 'รอบสนามกำลังเปิดอยู่' })).toBeVisible()
  await expect(page.getByRole('button', { name: 'สร้างฉาก' })).toBeDisabled()
  await expect(page.getByRole('button', { name: 'อัปโหลดรูป' })).toBeDisabled()
  await page.getByRole('button', { name: 'การกระทำสำหรับฉาก 01' }).click()
  await expect(page.getByRole('menuitem', { name: 'แก้ไข' })).toHaveCount(0)
  await expect(page.getByRole('menuitem', { name: 'ลบฉาก' })).toHaveCount(0)
  await expect(page.getByRole('menuitem', { name: 'พรีวิว 3D' })).toBeVisible()
})

test('field guard unavailable: fail closed และภาพรวมแสดงสถานะล็อก', async ({ page }) => {
  await mockAdminApi(page)
  await page.route(statusPath, (route) => route.fulfill({ status: 500, json: { detail: 'failed' } }))
  await page.goto('/admin/events/1/stunts')
  await expect(page.getByRole('status').filter({ hasText: 'ตรวจสอบสถานะรอบสนามไม่ได้' })).toBeVisible()
  await expect(page.getByRole('button', { name: 'สร้างฉาก' })).toBeDisabled()
  await page.goto('/admin/events/1')
  await expect(page.getByRole('status').filter({ hasText: 'ตรวจสอบสถานะรอบสนามไม่ได้' })).toBeVisible()
})

test('field guard legacy: สถานะงานเดิมไม่บล็อกการสร้างฉาก', async ({ page }) => {
  await mockAdminApi(page)
  await page.goto('/admin/events/1/stunts')
  await expect(page.getByRole('status').filter({ hasText: 'รอบสนาม' })).toHaveCount(0)
  await expect(page.getByRole('button', { name: 'สร้างฉาก' })).toBeEnabled()
})

test('field guard closed: คุมคิวสดแบบเดิมถูกล็อกแต่แสดงสถานะรอบสนาม', async ({ page }) => {
  await mockAdminApi(page)
  await page.route(statusPath, (route) => route.fulfill({
    json: { ...fieldGuardStatus, field_state: 'closed', content_editable: true },
  }))
  await page.goto('/admin/events/1/live')
  await expect(page.getByRole('status').filter({ hasText: 'รอบสนามปิดอยู่' })).toBeVisible()
  await expect(page.getByRole('button', { name: /ส่งคิวถัดไป/ })).toBeDisabled()
  await page.getByRole('button', { name: 'ตั้งค่ารอบ' }).click()
  const tools = page.getByRole('dialog', { name: 'ตั้งค่ารอบ' })
  await expect(tools.getByRole('button', { name: 'ล็อกหน้าจอผู้ชม', exact: true })).toBeDisabled()
})

test('live control แสดงชุดคิวส่งได้จาก server และรายการที่ข้ามพร้อมเหตุผล', async ({ page }) => {
  await mockAdminApi(page)
  await page.route(effectivePath, (route) => route.fulfill({
    json: {
      event_id: 1,
      current_stunt_id: 101,
      current_queue_number: 1,
      total: 2,
      published_version: 3,
      live_is_active: true,
      live_seq: 4,
      items: [
        { position: 0, queue_number: null, stunt_id: 201, code: 'D1', title: 'ร่างค้างคิว',
          side: 'A', status: 'draft', dispatchable: false, skip_reason: 'draft' },
        { position: 1, queue_number: 1, stunt_id: 101, code: '01', title: 'เปิดตัว',
          side: 'A', status: 'published', dispatchable: true, skip_reason: null },
        { position: 2, queue_number: 2, stunt_id: 102, code: '02', title: 'โลโก้โรงเรียน',
          side: 'B', status: 'published', dispatchable: true, skip_reason: null },
        { position: 3, queue_number: null, stunt_id: 999, code: null, title: null,
          side: null, status: null, dispatchable: false, skip_reason: 'unavailable' },
      ],
    },
  }))
  await page.goto('/admin/events/1/live')
  await expect(page.getByText('มีรายการในคิวที่ยังส่งไม่ได้ 2 รายการ')).toBeVisible()
  await expect(page.getByText('คิว 1 / 2')).toBeVisible()
  await expect(page.getByTestId('now-playing-title')).toContainText('เปิดตัว')
  await expect(page.getByRole('button', { name: /ส่งคิวถัดไป/ })).toBeEnabled()

  await page.getByRole('button', { name: /เลือกคิว/ }).click()
  const picker = page.getByRole('dialog', { name: 'ชุดคิวแสดง' })
  await expect(picker).toBeVisible()
  await expect(picker.getByText('ส่งไม่ได้: ร่าง')).toBeVisible()
  await expect(picker.getByText('ส่งไม่ได้: ไม่พบฉาก')).toBeVisible()
  await expect(picker.getByText('เปิดตัว')).toBeVisible()
})

test('field guard open: แท็บจัดคิวล็อกปุ่มแก้ไขคิว', async ({ page }) => {
  await mockAdminApi(page)
  await page.route(statusPath, (route) => route.fulfill({
    json: { ...fieldGuardStatus, field_state: 'open', content_editable: false },
  }))
  await page.goto('/admin/events/1/live')
  await page.getByRole('button', { name: 'ตั้งค่ารอบ' }).click()
  const tools = page.getByRole('dialog', { name: 'ตั้งค่ารอบ' })
  await expect(tools.getByRole('button', { name: 'เพิ่มเข้าท้ายคิว' })).toBeDisabled()
  await expect(tools.getByRole('button', { name: 'นำฉาก 01 ออกจากคิว' })).toBeDisabled()
  await expect(tools.getByRole('button', { name: 'เลื่อนฉาก 01 ขึ้นหนึ่งลำดับ' })).toBeDisabled()
})

test('แก้ไขฉากช่วง race: 409 FIELD_RUN_LOCKED แสดงข้อความและโหลดสถานะล็อกใหม่', async ({ page }) => {
  await mockAdminApi(page)
  let statusCalls = 0
  await page.route(statusPath, (route) => {
    statusCalls += 1
    return route.fulfill({
      json: statusCalls === 1
        ? fieldGuardStatus
        : { ...fieldGuardStatus, field_state: 'open', content_editable: false },
    })
  })
  let patched = 0
  await page.route('**/api/v1/stunts/101', (route) => {
    if (route.request().method() !== 'PATCH') return route.fallback()
    patched += 1
    return route.fulfill({
      status: 409,
      json: { detail: {
        code: 'FIELD_RUN_LOCKED',
        message: 'งานนี้ยังไม่อนุญาตให้แก้ไข กรุณาตรวจรอบสนามอีกครั้ง',
      } },
    })
  })
  await page.goto('/admin/events/1/stunts')
  await expect(page.getByRole('button', { name: 'สร้างฉาก' })).toBeEnabled()
  await page.getByRole('button', { name: 'การกระทำสำหรับฉาก 01' }).click()
  await page.getByRole('menuitem', { name: 'แก้ไข' }).click()
  await page.getByPlaceholder('เปิดตัว').fill('เปลี่ยนชื่อ')
  await page.getByRole('button', { name: 'บันทึก', exact: true }).click()
  await expect(page.getByText('งานนี้ยังไม่อนุญาตให้แก้ไข กรุณาตรวจรอบสนามอีกครั้ง')).toBeVisible()
  await expect(page.getByRole('status').filter({ hasText: 'รอบสนามกำลังเปิดอยู่' })).toBeVisible()
  expect(patched).toBe(1)
})

test('Pixel Studio และตัวแปลงรูปแสดงสถานะล็อก', async ({ page }) => {
  await mockAdminApi(page)
  await page.route(statusPath, (route) => route.fulfill({
    json: { ...fieldGuardStatus, field_state: 'open', content_editable: false },
  }))
  await page.route('**/api/v1/stands/11', (route) => route.fulfill({ json: standAdmin }))
  await page.route('**/api/v1/stunts/101', (route) => route.fulfill({ json: stuntsAdmin[0] }))
  await page.route('**/api/v1/stunts/101/grid', (route) => route.fulfill({
    json: { grid_width: 15, grid_height: 10, grid_data: Array(150).fill(1) },
  }))

  await page.goto('/admin/stunts/101/studio')
  await expect(page.getByRole('status').filter({ hasText: 'รอบสนามกำลังเปิดอยู่' })).toBeVisible()
  await expect(page.getByRole('button', { name: 'บันทึก' })).toBeDisabled()

  await page.goto('/admin/stunts/101/convert?from=scene')
  await expect(page.getByRole('status').filter({ hasText: 'รอบสนามกำลังเปิดอยู่' })).toBeVisible()
})

test('งานช่วยเหลือเป็นหน้าเดียว: /field-issues redirect ไป /field และไม่มีเมนูซ้ำ', async ({ page }) => {
  await mockAdminApi(page)
  const asOf = new Date().toISOString()
  await page.route('**/api/v1/events/1/field/issues*', (route) => route.fulfill({
    json: { items: [], next_cursor: null, can_manage: false, as_of: asOf },
  }))
  await page.route('**/api/v1/events/1/field/map*', (route) => route.fulfill({
    json: { event_id: 1, state: 'legacy', dispatch: null, ordinal: null, collect: false, seats: [], as_of: asOf },
  }))
  await page.route('**/api/v1/events/1/field/snapshot*', (route) => route.fulfill({
    json: { event_id: 1, state: 'legacy', run: null, dispatch: null, ordinal: null, run_revision: 0, release: null, collect: false, required: null, ready: null, unready: null, cases: null, rev: 0, as_of: asOf },
  }))
  await page.route('**/api/v1/events/1/field/stream*', (route) => route.fulfill({
    status: 200, headers: { 'content-type': 'text/event-stream' }, body: ': connected\n\n',
  }))
  await page.route('**/api/v1/events/1/queue/effective*', (route) => route.fulfill({
    json: { event_id: 1, current_stunt_id: null, current_queue_number: null, total: 0, published_version: 3, live_is_active: false, live_seq: 0, items: [] },
  }))
  await page.route('**/api/v1/users', (route) => route.fulfill({ json: [] }))

  await page.goto('/admin/events/1/field-issues?foo=1#x')
  await expect(page).toHaveURL(/\/admin\/events\/1\/field\?foo=1#x$/)
  await expect(page.getByRole('heading', { name: 'งานช่วยเหลือ' })).toBeVisible()
  await expect(page.getByRole('heading', { name: 'เรื่องช่วยเหลือ' })).toHaveCount(0)

  await page.setViewportSize({ width: 360, height: 800 })
  await page.goto('/admin/events/1')
  await page.getByRole('button', { name: 'เพิ่มเติม', exact: true }).filter({ visible: true }).first().click()
  await expect(page).toHaveURL(/\/admin\/events\/1\/more$/)
  await expect(page.getByRole('link', { name: 'งานช่วยเหลือ', exact: true })).toHaveCount(1)
  await expect(page.getByRole('link', { name: /เรื่องช่วยเหลือ|Help Desk/ })).toHaveCount(0)
})

test('เริ่มรอบสนามจากรอบที่ปิดอยู่ต้องเปิดรับยืนยันและรับเรื่องช่วยเหลือเป็นค่าเริ่มต้น', async ({ page }) => {
  await mockAdminApi(page)
  let posted: { collect?: boolean; help?: boolean } | null = null
  const closedState = {
    event_id: 1, state: 'closed', revision: 1, run_id: null, conductor_id: null,
    release_id: 'rel-1', queue_revision: 0, published_version: 3,
    collect: false, help_enabled: false,
  }
  await page.route('**/api/v1/events/1/field/status', (route) => route.fulfill({
    json: { ...fieldGuardStatus, field_state: 'closed', content_editable: true },
  }))
  await page.route('**/api/v1/events/1/field/runs/current', (route) => route.fulfill({ json: closedState }))
  await page.route('**/api/v1/events/1/field/runs', (route) => {
    if (route.request().method() !== 'POST') return route.fallback()
    posted = route.request().postDataJSON()
    return route.fulfill({
      json: { ...closedState, state: 'open', revision: 2, run_id: 'run-2', collect: posted?.collect, help_enabled: posted?.help },
    })
  })
  await page.goto('/admin/events/1/live')
  await page.getByRole('button', { name: 'ตั้งค่ารอบ' }).click()
  const tools = page.getByRole('dialog', { name: 'ตั้งค่ารอบ' })
  await expect(tools.getByRole('button', { name: /ปิดรับการยืนยัน/ })).toBeVisible()
  await expect(tools.getByRole('button', { name: /ปิดรับเรื่องช่วยเหลือ/ })).toBeVisible()
  await tools.getByRole('button', { name: /เริ่มรอบสนาม/ }).click()
  await expect.poll(() => posted?.collect).toBe(true)
  await expect.poll(() => posted?.help).toBe(true)
})
