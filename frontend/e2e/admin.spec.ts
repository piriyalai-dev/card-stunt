import { expect, test } from '@playwright/test'
import { authUser, eventAdmin, liveState, mockAdminApi } from './fixtures'

test('audit search debounces text and discards an older response', async ({ page }) => {
  await mockAdminApi(page)
  let resolveOld: () => void = () => undefined
  const waitForRelease = new Promise<void>((resolve) => { resolveOld = resolve })
  const queries: string[] = []
  await page.route('**/api/v1/audit-logs?**', async (route) => {
    const query = new URL(route.request().url()).searchParams.get('q')
    if (query) queries.push(query)
    if (query === 'ก่อน') await waitForRelease
    const items = query ? [{
      id: query === 'ก่อน' ? 11 : 12,
      action: query,
      status: 'success',
      service_name: 'audit-fixture',
      actor_identifier: 'test-operator',
      created_at: '2026-11-27T10:00:00Z',
    }] : []
    await route.fulfill({ json: { items, has_more: false, next_cursor: null } })
  })
  await page.goto('/admin/audit')
  const search = page.getByRole('searchbox')
  await search.evaluate((element) => {
    const input = element as HTMLInputElement
    for (const term of ['ก', 'ก่อ', 'ก่อน']) {
      input.value = term
      input.dispatchEvent(new Event('input', { bubbles: true }))
    }
  })
  await expect.poll(() => queries).toEqual(['ก่อน'])
  await search.fill('ล่าสุด')
  await expect(page.getByText('ล่าสุด', { exact: true })).toBeVisible()
  const oldResponse = page.waitForResponse((response) => new URL(response.url()).searchParams.get('q') === 'ก่อน')
  resolveOld()
  await oldResponse
  await expect(page.getByText('ล่าสุด', { exact: true })).toBeVisible()
  await expect(page.getByText('ก่อน', { exact: true })).toHaveCount(0)
  expect(queries).toEqual(['ก่อน', 'ล่าสุด'])
})

// ไม่ต้อง seed localStorage แล้ว — access token อยู่ใน memory · หน้าแรก bootstrap เรียก
// `POST /auth/refresh` (ถูก mock ใน fixtures.ts) เพื่อขอ token + user

test('staff: ศูนย์ส่งออกไฟล์ + สั่ง export แล้ว poll จนเสร็จ', async ({ page }) => {
  const mock = await mockAdminApi(page)
  await page.goto('/admin/events/1/exports')

  await expect(page.getByRole('heading', { name: 'ส่งออกไฟล์' })).toBeVisible()
  await expect(page.getByText('เสร็จ', { exact: true }).filter({ visible: true })).toHaveCount(1)

  const pdfRequest = page.waitForRequest(
    (request) =>
      request.method() === 'POST' &&
      new URL(request.url()).pathname === '/api/v1/events/1/exports',
  )
  await page.getByRole('combobox', { name: 'โหมดสีของใบโค้ดรายคน' }).selectOption('monochrome')
  await page.getByRole('button', { name: /สร้างใบโค้ดรายคน PDF/ }).click()
  const pdfPayload = (await pdfRequest).postDataJSON() as {
    format: string
    stunt_ids: number[]
    pdf_color_mode: string
  }
  expect(pdfPayload.format).toBe('pdf')
  expect(pdfPayload.pdf_color_mode).toBe('monochrome')
  expect(pdfPayload.stunt_ids).toEqual([101, 102])
  await expect(page.getByText(/สั่งสร้าง ใบโค้ดรายคน \(A4 PDF\) แล้ว/)).toBeVisible()
  await expect(page.getByText('รอคิว', { exact: true }).filter({ visible: true })).toHaveCount(1)

  // จำลอง worker สร้างเสร็จ แล้ว poll รอบถัดไป (2.5 วิ) เห็น done
  mock.setNewJobStatus('done')
  await expect(page.getByText('เสร็จ', { exact: true }).filter({ visible: true })).toHaveCount(2, { timeout: 15_000 })
  await expect(page.getByRole('button', { name: 'ดาวน์โหลด', exact: true }).filter({ visible: true })).toHaveCount(2)
})

test('ส่ง PDF เข้า Download Manager หลังได้รับสิทธิ์ดาวน์โหลด', async ({ page }) => {
  await mockAdminApi(page)
  const path = '/api/v1/exports/1/file/mock-revision'
  const filename = `${eventAdmin.slug}-pdf-1.pdf`
  let attempts = 0
  await page.route('**/api/v1/exports/1/download-link', async (route) => {
    attempts += 1
    if (attempts === 1) {
      await route.fulfill({ status: 403, json: { detail: 'ขอลิงก์ไม่สำเร็จ' } })
      return
    }
    await route.fulfill({
      json: { path },
      headers: { 'set-cookie': `pixel_export_grant=mock; Path=${path}; HttpOnly; SameSite=Lax` },
    })
  })
  await page.route(`**${path}`, async (route) => {
    const headers = await route.request().allHeaders()
    expect(headers.cookie).toContain('pixel_export_grant=mock')
    expect(headers.authorization).toBeUndefined()
    await route.fulfill({
      contentType: 'application/pdf',
      headers: { 'content-disposition': `attachment; filename="${filename}"` },
      body: '%PDF-1.4 mock',
    })
  })

  await page.goto('/admin/events/1/exports')
  await page.getByRole('button', { name: 'ดาวน์โหลด', exact: true }).click()
  await expect(page.getByRole('alert').filter({ hasText: 'ขอลิงก์ไม่สำเร็จ', visible: true })).toBeVisible()
  const saving = page.waitForEvent('download')
  await page.getByRole('button', { name: 'ดาวน์โหลดอีกครั้ง' }).click()
  expect((await saving).suggestedFilename()).toBe(filename)
  await expect(page.getByRole('status').filter({ hasText: 'รายการดาวน์โหลดของเบราว์เซอร์', visible: true })).toBeVisible()
  expect(attempts).toBe(2)
})

test('staff: ใบโค้ด/แผ่นรวมภาพ A4 เลือกและจัดลำดับโค้ดก่อน export', async ({ page }) => {
  await mockAdminApi(page)
  await page.goto('/admin/events/1/exports')

  await expect(page.getByRole('heading', { name: 'ใบโค้ดรายคน & แผ่นรวมภาพ A4' })).toBeVisible()
  // ค่าเริ่มต้น = โค้ดหลักทั้งสอง (01, 02) เรียงตาม order_index
  await expect(page.getByText('ลำดับบนแผ่น (2)')).toBeVisible()

  const requestPromise = page.waitForRequest(
    (request) =>
      request.method() === 'POST' &&
      new URL(request.url()).pathname === '/api/v1/events/1/exports',
  )

  // ลาก/เลื่อนโค้ด 02 ขึ้นก่อน 01 แล้วค่อยสร้างแผ่น
  await page.getByRole('button', { name: 'เลื่อนขึ้น 02' }).click()
  await page.getByRole('button', { name: 'สร้างแผ่นรวมภาพโค้ด PDF' }).click()

  const payload = (await requestPromise).postDataJSON() as {
    format: string
    stunt_ids: number[]
  }
  expect(payload.format).toBe('sheet')
  expect(payload.stunt_ids).toEqual([102, 101])
})

test('staff: คุมคิวสดแยกโหมดกับจัดลำดับคิว และปุ่มถัดไปเปลี่ยนฉาก', async ({ page }) => {
  await mockAdminApi(page)
  await page.goto('/admin/events/1/live')

  const nowPlaying = page.getByTestId('now-playing-title')
  await expect(nowPlaying).toContainText('เปิดตัว')
  // พรีวิวพิกเซลโผล่ในการ์ดบน + รายการคิว
  await expect(page.getByAltText('พรีวิวฉาก 01').first()).toBeVisible()
  await expect(page.getByAltText('พรีวิวฉาก 02').first()).toBeVisible()

  await page.getByRole('button', { name: 'ถัดไป' }).click()
  await expect(nowPlaying).toContainText('โลโก้โรงเรียน')
  await expect(page.getByText('ฉากที่ 2 จาก 2')).toBeVisible()

  // สลับแท็บไป "จัดลำดับคิว" เพื่อตรวจว่าปุ่มคุมสดถูกซ่อน และยังเห็นภาพพรีวิวในแถวคิว
  await page.getByRole('tab', { name: 'จัดลำดับคิว' }).click()
  await expect(page.getByRole('button', { name: 'ถัดไป' })).toBeHidden()
  await expect(page.getByAltText('พรีวิวฉาก 01').first()).toBeVisible()
})

test('staff can lock and unlock student screens from live control', async ({ page }) => {
  await mockAdminApi(page)
  const changes: boolean[] = []
  await page.route('**/api/v1/events/1/live/viewer-lock', (route) => {
    expect(route.request().method()).toBe('PUT')
    const { locked } = route.request().postDataJSON() as { locked: boolean }
    changes.push(locked)
    return route.fulfill({ json: { ...liveState(101), viewer_locked: locked, live_seq: changes.length } })
  })

  await page.goto('/admin/events/1/live')
  await page.getByRole('button', { name: 'ล็อกหน้าจอผู้ชม', exact: true }).click()
  await page.getByRole('button', { name: 'ปลดล็อกหน้าจอผู้ชม', exact: true }).click()
  await expect(page.getByRole('button', { name: 'ล็อกหน้าจอผู้ชม', exact: true })).toBeEnabled()
  expect(changes).toEqual([true, false])
})


test('stunts: หน้าฉากแสดงพรีวิวภาพพิกเซลจริงทั้งมุมมองกลุ่มและเรียงลำดับ', async ({ page }) => {
  await page.setViewportSize({ width: 1280, height: 900 })
  await mockAdminApi(page)
  await page.goto('/admin/events/1/stunts')

  await expect(page.getByRole('img', { name: 'พรีวิวฉาก 01' })).toBeVisible()
  await expect(page.getByRole('img', { name: 'พรีวิวฉาก 02' })).toBeVisible()
  await expect(page.getByText('เจ้าของ: ทีมออกแบบ')).toBeVisible()
  await expect(page.getByText('เพิ่มโดย ผู้สร้างฉาก')).toBeVisible()
  await expect(page.getByText(/แก้ล่าสุด .* โดย ผู้แก้ไขฉาก/)).toBeVisible()

  await page.getByRole('button', { name: 'เรียงลำดับ' }).click()
  await expect(page.getByRole('img', { name: 'พรีวิวฉาก 01' })).toBeVisible()
  await expect(page.getByText('เจ้าของ: ทีมออกแบบ · เพิ่มโดย ผู้สร้างฉาก')).toBeVisible()
})

test('งานทั้งหมด: การ์ดแสดงวันที่และสถานะเผยแพร่', async ({ page }) => {
  await mockAdminApi(page)
  const draft = { ...eventAdmin, id: 2, slug: 'upcoming', name: 'งานที่กำลังเตรียม', published_version: 0 }
  await page.route('**/api/v1/events', (route) => route.fulfill({ json: [eventAdmin, draft] }))
  await page.goto('/admin')
  await page.getByRole('button', { name: /ระบบแปรอักษรแผ่นป้าย \(Pixel Stand\)/ }).click()

  await expect(page.getByPlaceholder('ค้นหาชื่องาน…')).toBeVisible()
  const published = page.getByRole('button', { name: new RegExp(eventAdmin.name) })
  const unpublished = page.getByRole('button', { name: new RegExp(draft.name) })
  await expect(published.getByText('เผยแพร่แล้ว', { exact: true })).toBeVisible()
  await expect(unpublished.getByText('ยังไม่เผยแพร่', { exact: true })).toBeVisible()
  for (const card of [published, unpublished]) {
    await expect(card).toContainText(/27 พ\.ย\. 2569/)
    await expect(card).not.toContainText(/\/e\/|เวอร์ชัน|v\.\d+/)
  }
})

test('rbac: staff เข้างานได้และซ่อนเมนูตั้งค่าแสตน/ตั้งค่างาน', async ({ page }) => {
  await page.setViewportSize({ width: 1280, height: 900 })
  const staffUser = {
    ...authUser,
    id: 2,
    username: 'staff1',
    role: 'staff',
    is_admin: false,
    permissions: ['VIEW_EVENTS', 'VIEW_STUNTS', 'VIEW_ROSTERS', 'MANAGE_ROSTERS', 'CONTROL_LIVE', 'EXPORT'],
  }

  await mockAdminApi(page)
  await page.route('**/api/v1/auth/refresh', (route) =>
    route.fulfill({ status: 200, contentType: 'application/json', body: JSON.stringify({ access_token: 'e2e', user: staffUser }) }),
  )
  await page.route('**/api/v1/auth/me', (route) =>
    route.fulfill({ status: 200, contentType: 'application/json', body: JSON.stringify(staffUser) }),
  )

  await page.goto('/admin/events/1/live')
  await expect(page.getByRole('heading', { name: 'คิวสดวันแข่ง' })).toBeVisible()
  // Sidebar แสดงเมนูที่มีสิทธิ์ และซ่อนเมนูที่ไม่มีสิทธิ์
  await expect(page.getByRole('link', { name: 'จัดที่นั่งและห้องเรียน' })).toBeVisible()
  await expect(page.getByRole('link', { name: 'ผังแสตนและเพลท 5×5' })).toHaveCount(0)
  await expect(page.getByRole('link', { name: 'ตั้งค่ากิจกรรม' })).toHaveCount(0)
})

test('mobile shell: staff เห็นสิทธิ์ตรงกันในแถบล่างและเพิ่มเติม + Back ปิดแผ่นได้', async ({ page }) => {
  await page.setViewportSize({ width: 360, height: 800 })
  const staffUser = {
    ...authUser,
    id: 2,
    username: 'staff1',
    role: 'staff',
    is_admin: false,
    permissions: ['VIEW_EVENTS', 'VIEW_STUNTS', 'VIEW_ROSTERS', 'MANAGE_ROSTERS', 'CONTROL_LIVE', 'EXPORT'],
  }

  await mockAdminApi(page)
  await page.route('**/api/v1/auth/refresh', (route) =>
    route.fulfill({ status: 200, contentType: 'application/json', body: JSON.stringify({ access_token: 'e2e', user: staffUser }) }),
  )
  await page.route('**/api/v1/auth/me', (route) =>
    route.fulfill({ status: 200, contentType: 'application/json', body: JSON.stringify(staffUser) }),
  )

  await page.goto('/admin/events/1/live')
  await expect(page.getByRole('heading', { name: 'คิวสดวันแข่ง' })).toBeVisible()

  const nav = page.getByRole('navigation', { name: 'เมนูงาน' })
  await expect(nav.getByRole('link', { name: 'ภาพรวม' })).toBeVisible()
  await expect(nav.getByRole('link', { name: 'คนและที่นั่ง' })).toBeVisible()
  await expect(nav.getByRole('link', { name: 'คิวสด' })).toBeVisible()
  await expect(nav.getByRole('link', { name: 'ฉาก' })).toHaveCount(0)

  const moreBtn = nav.getByRole('button', { name: 'เพิ่มเติม' })
  await moreBtn.click()
  const sheet = page.getByRole('dialog', { name: 'เพิ่มเติม' })
  await expect(sheet).toBeVisible()
  await expect(sheet.getByRole('link', { name: /ตรวจโพยรายที่นั่ง/ })).toBeVisible()
  await expect(sheet.getByRole('link', { name: /พิมพ์และส่งออก/ })).toBeVisible()
  await expect(sheet.getByRole('link', { name: /ตั้งค่าแสตน/ })).toHaveCount(0)
  await expect(sheet.getByRole('link', { name: /ตั้งค่างาน/ })).toHaveCount(0)

  // กด Back ของเบราว์เซอร์ปิดแผงเพิ่มเติมโดยอยู่หน้าเดิม
  await page.goBack()
  await expect(sheet).toBeHidden()
  await expect(page).toHaveURL(/\/admin\/events\/1\/live$/)
})
