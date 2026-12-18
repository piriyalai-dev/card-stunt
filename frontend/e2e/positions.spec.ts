import { expect, test, type Page, type Route } from '@playwright/test'
import { authUser, eventAdmin, standAdmin } from './fixtures'

const now = '2026-12-02T10:00:00Z'

const position = (id: number, name: string, systemKey: string | null, count: number) => ({
  id, name, system_key: systemKey, is_system: systemKey !== null, color: null,
  sort_order: id, note: null, member_count: count,
  created_at: now, updated_at: now,
})

const positions = [
  position(1, 'ขึ้นนั่ง', 'seated', 1),
  position(2, 'สำรอง', 'reserve', 1),
  position(3, 'ฝ่ายดนตรี', null, 0),
]

const eventTwo = { ...eventAdmin, id: 2, slug: 'sport70', name: 'กีฬาสี 70 — โซนเหนือ' }

const shirtSet = {
  id: 9,
  name: 'ร้าน A',
  note: null,
  sort_order: 0,
  sizes: [
    {
      id: 91, set_id: 9, label: 'M', size_value: '38', sort_order: 0,
      note: null, created_at: now, updated_at: now,
    },
    {
      id: 92, set_id: 9, label: 'L', size_value: '40', sort_order: 1,
      note: null, created_at: now, updated_at: now,
    },
  ],
  event_count: 1,
  size_count: 2,
  created_at: now,
  updated_at: now,
}

const student = (uid: number, no: number, name: string, nickname: string) => ({
  pirivoice_user_id: uid,
  has_account: true,
  student_id: String(uid),
  student_no: no,
  prefix: 'นาย',
  first_name: name.split(' ')[0],
  last_name: name.split(' ')[1],
  full_name: name,
  nickname,
  room_code: 'ม.4/1',
  level: 'ม.4',
  class_role: 'student',
})

const grade = {
  level: 'ม.4',
  rooms: [
    {
      room_code: 'ม.4/1',
      room_name: 'ม.4/1',
      level: 'ม.4',
      room_number: 1,
      students: [student(1001, 1, 'สมชาย ใจดี', 'ชาย'), student(1002, 2, 'สมหญิง รักเรียน', 'หญิง')],
    },
    {
      room_code: 'ม.4/2',
      room_name: 'ม.4/2',
      level: 'ม.4',
      room_number: 2,
      students: [],
    },
  ],
}

async function json(route: Route, data: unknown, status = 200): Promise<void> {
  await route.fulfill({ status, contentType: 'application/json', body: JSON.stringify(data) })
}

async function mockPositionsApi(page: Page): Promise<void> {
  let assignments: { pirivoice_user_id: number; position_id: number }[] = []
  let shirtEntries: {
    pirivoice_user_id: number | null
    student_code: string | null
    student_name: string
    classroom: string | null
    size_id: number
  }[] = []

  await page.route('**/api/v1/**', async (route) => {
    const request = route.request()
    const url = new URL(request.url())
    const path = url.pathname
    const method = request.method()

    if (method === 'POST' && path === '/api/v1/auth/refresh') {
      return json(route, { access_token: 'e2e-token', user: authUser })
    }
    if (method === 'GET' && path === '/api/v1/auth/me') return json(route, authUser)
    if (method === 'GET' && path === '/api/v1/events') return json(route, [eventAdmin, eventTwo])
    if (method === 'GET' && path === '/api/v1/events/1') return json(route, eventAdmin)
    if (method === 'GET' && path === '/api/v1/events/2') return json(route, eventTwo)
    if (method === 'GET' && path === '/api/v1/events/1/stands') return json(route, [standAdmin])
    if (method === 'GET' && path === '/api/v1/events/2/stands') return json(route, [standAdmin])
    if (method === 'GET' && path === '/api/v1/events/1/exports') return json(route, [])
    if (method === 'GET' && path === '/api/v1/pirivoice-users/levels') {
      return json(route, { levels: ['ม.4'] })
    }
    if (method === 'GET' && path === '/api/v1/pirivoice-users/grade') {
      return json(route, grade)
    }
    if (method === 'GET' && path === '/api/v1/positions') return json(route, positions)
    if (method === 'GET' && path === '/api/v1/events/1/positions') return json(route, positions)
    if (method === 'GET' && path === '/api/v1/events/2/positions') return json(route, positions)
    if (method === 'GET' && path === '/api/v1/events/2/positions/state') {
      return json(route, { detail: 'state boom' }, 500)
    }
    if (method === 'GET' && path === '/api/v1/events/1/positions/state') {
      return json(route, {
        assignments,
        seated: [
          { pirivoice_user_id: 1001, student_code: '1001', seat_label: 'A1', classroom: 'ม.4/1' },
        ],
      })
    }
    if (method === 'GET' && path === '/api/v1/events/1/positions/2/members') {
      return json(route, [
        {
          pirivoice_user_id: 1002, student_code: '1002', student_name: 'สมหญิง รักเรียน',
          nickname: 'หญิง', classroom: 'ม.4/1', note: null, seat_label: null,
        },
      ])
    }
    if (method === 'PUT' && path === '/api/v1/events/1/students/1001/positions') {
      const body = request.postDataJSON() as { position_ids: number[] }
      assignments = body.position_ids.map((position_id) => ({
        pirivoice_user_id: 1001,
        position_id,
      }))
      return json(route, { pirivoice_user_id: 1001, position_ids: body.position_ids })
    }
    if (method === 'POST' && path === '/api/v1/events/1/positions/export') {
      return route.fulfill({
        status: 200,
        contentType: 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
        body: 'PK-mock-xlsx',
      })
    }
    if (method === 'GET' && path === '/api/v1/shirt-size-sets') {
      return json(route, [shirtSet])
    }
    if (
      method === 'GET'
      && (path === '/api/v1/events/1/shirt-sizes' || path === '/api/v1/events/2/shirt-sizes')
    ) {
      return json(route, {
        set: shirtSet,
        entries: path === '/api/v1/events/1/shirt-sizes' ? shirtEntries : [],
      })
    }
    if (method === 'PUT' && path === '/api/v1/events/1/shirt-sizes/entry') {
      const body = request.postDataJSON() as {
        pirivoice_user_id: number | null
        student_code: string | null
        student_name: string
        classroom: string | null
        size_id: number | null
      }
      shirtEntries = shirtEntries.filter((entry) => (
        body.pirivoice_user_id !== null
          ? entry.pirivoice_user_id !== body.pirivoice_user_id
          : entry.student_code !== body.student_code
      ))
      if (body.size_id !== null) {
        shirtEntries.push({
          pirivoice_user_id: body.pirivoice_user_id,
          student_code: body.student_code,
          student_name: body.student_name,
          classroom: body.classroom,
          size_id: body.size_id,
        })
      }
      return json(route, body)
    }
    if (method === 'GET' && path === '/api/v1/events/1/shirt-sizes/summary') {
      return json(route, {
        level: 'ม.4',
        set: shirtSet,
        sizes: shirtSet.sizes,
        totals: {
          counts: [{ size_id: 91, count: 1 }, { size_id: 92, count: 0 }],
          unspecified: 1,
          total: 2,
        },
        rooms: [{
          room_code: 'ม.4/1',
          counts: [{ size_id: 91, count: 1 }, { size_id: 92, count: 0 }],
          unspecified: 1,
          total: 2,
        }],
      })
    }
    if (method === 'POST' && path === '/api/v1/events/1/badges/pdf') {
      return route.fulfill({
        status: 200,
        contentType: 'application/pdf',
        body: '%PDF-1.4 mock badges',
      })
    }
    return json(route, { detail: `not mocked: ${method} ${path}` }, 404)
  })
}

test('students: เห็นรายชื่อ + เลขที่นั่ง และติ๊กตำแหน่งรายคนได้ (รวม redirect เดิม)', async ({ page }) => {
  await mockPositionsApi(page)
  await page.goto('/admin/students')
  await expect(page).toHaveURL(/\/admin\/events\/1\/roster\?tab=rooms/)

  await expect(page.getByRole('heading', { name: 'คนและที่นั่ง' })).toBeVisible()
  // ห้อง + รายชื่อ + badge ขึ้นนั่ง
  await expect(page.getByRole('button', { name: /ม\.4\/1/ })).toBeVisible()
  await expect(page.getByText('สมชาย ใจดี').filter({ visible: true })).toBeVisible()
  await expect(page.getByText('ขึ้นนั่ง · A1').filter({ visible: true })).toBeVisible()

  // เปิดรายละเอียดนักเรียนจากแถวกระชับ แล้วติ๊ก ฝ่ายดนตรี ให้ 1001 → PUT + message
  await page.getByRole('button', { name: /ดูรายละเอียด สมชาย ใจดี/ }).click()
  const studentSheet = page.getByRole('dialog', { name: 'สมชาย ใจดี' })
  await expect(studentSheet).toBeVisible()
  const musicCheckbox = studentSheet
    .getByRole('checkbox', { name: 'ฝ่ายดนตรี' })
    .filter({ visible: true })
    .first()
  const putReq = page.waitForRequest(
    (r) => r.method() === 'PUT' && r.url().includes('/students/1001/positions'),
  )
  await musicCheckbox.check()
  const putBody = (await putReq).postDataJSON() as { position_ids: number[] }
  expect(putBody.position_ids).toContain(3)
  await expect(page.getByText(/อัปเดตตำแหน่งของ สมชาย ใจดี แล้ว/)).toBeVisible()
})

test('students: งานที่ state โหลดไม่สำเร็จ → ติ๊กตำแหน่งไม่ได้ (fail-closed)', async ({ page }) => {
  await mockPositionsApi(page)
  // งาน 2 mock ให้ GET /positions/state ตอบ 500
  await page.goto('/admin/events/2/roster?tab=rooms')

  await expect(page.getByText('สมชาย ใจดี').filter({ visible: true })).toBeVisible()
  await page.getByRole('button', { name: /ดูรายละเอียด สมชาย ใจดี/ }).click()
  const studentSheet = page.getByRole('dialog', { name: 'สมชาย ใจดี' })
  await expect(studentSheet).toBeVisible()
  const music = studentSheet.getByRole('checkbox', { name: 'ฝ่ายดนตรี' }).filter({ visible: true }).first()
  await expect(music).toBeDisabled()
  await expect(page.getByText('state boom')).toBeVisible()
})

test('export form: เลือกคอลัมน์แล้วกดสร้างไฟล์ Excel ใน ExportCenter', async ({ page }) => {
  await mockPositionsApi(page)
  await page.goto('/admin/positions/export?event=1&level=ม.4')
  await expect(page).toHaveURL(/\/admin\/events\/1\/exports/)

  await expect(page.getByRole('heading', { name: 'พิมพ์และส่งออก' })).toBeVisible()
  await expect(page.getByRole('combobox', { name: 'เอกสาร' })).toHaveValue('positions')
  await expect(page.getByRole('heading', { name: 'Excel ตำแหน่ง/ฝ่ายรายห้อง' })).toBeVisible()
  await expect(page.getByText('ข้อมูลนักเรียน')).toBeVisible()
  // ค่าเริ่มต้นมี "เลขที่นั่ง" หลังคอลัมน์ตำแหน่ง/ฝ่าย
  await expect(page.getByText('เลขที่นั่ง').first()).toBeVisible()

  const exportReq = page.waitForRequest(
    (r) => r.method() === 'POST' && r.url().endsWith('/positions/export'),
  )
  await page.getByRole('button', { name: 'ตรวจสรุป' }).first().click()
  const summary = page.getByRole('dialog', { name: 'หน้าที่รายห้อง' })
  await expect(summary).toBeVisible()
  await summary.getByRole('button', { name: /สร้างไฟล์ Excel/ }).click()
  const exportBody = (await exportReq).postDataJSON() as { level: string; fields: string[] }
  expect(exportBody.level).toBe('ม.4')
  expect(exportBody.fields).toContain('positions_summary')
  expect(exportBody.fields).toContain('seat_label')
  expect(exportBody.fields.indexOf('seat_label')).toBeGreaterThan(
    exportBody.fields.indexOf('positions_summary'),
  )
  expect(exportBody.fields.some((field) => field.startsWith('pos:'))).toBe(false)
  await expect(page.getByText('สร้างไฟล์ Excel ตำแหน่ง/ฝ่ายแล้ว')).toBeVisible()
})

test('ดาวน์โหลดใบเช็กชื่อตามหลักของแสตนที่เลือก', async ({ page }) => {
  await mockPositionsApi(page)
  const secondStand = { ...standAdmin, id: standAdmin.id + 1, name: 'แสตนฝั่งซ้าย' }
  await page.route('**/api/v1/events/1/stands', (route) => json(route, [standAdmin, secondStand]))
  await page.route('**/positions/export-seat-checklist?*', (route) => route.fulfill({
    contentType: 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
    body: 'PK-mock-xlsx',
  }))
  await page.goto('/admin/events/1/exports')

  await page.getByRole('combobox', { name: 'เอกสาร' }).selectOption('checklist')
  await page.getByRole('combobox', { name: 'แสตน', exact: true }).selectOption(String(secondStand.id))
  await page.getByRole('button', { name: 'ตรวจสรุป' }).first().click()
  const summary = page.getByRole('dialog', { name: 'ใบเช็กชื่อเปล่า' })
  await expect(summary).toBeVisible()
  const [request, download] = await Promise.all([
    page.waitForRequest((req) => req.method() === 'POST' && req.url().includes('/export-seat-checklist?')),
    page.waitForEvent('download'),
    summary.getByRole('button', { name: 'ดาวน์โหลด Excel', exact: true }).click(),
  ])
  expect(new URL(request.url()).searchParams.get('stand_id')).toBe(String(secondStand.id))
  expect(download.suggestedFilename()).toMatch(new RegExp(`-${secondStand.id}-\\d{8}\\.xlsx$`))
  await expect(page.getByText('สร้างไฟล์ Excel ใบเช็กชื่อแยกตามหลักแล้ว')).toBeVisible()
})

test('positions: นิยามตำแหน่ง Global + ทะเบียนนักเรียน PIRIvoice (ดูอย่างเดียว)', async ({ page }) => {
  await mockPositionsApi(page)
  await page.goto('/admin/positions')

  await expect(page.getByRole('heading', { name: 'ตำแหน่ง & ทะเบียนนักเรียน' })).toBeVisible()
  await expect(page.getByText('ระบบ · สำรอง')).toBeVisible()
  await expect(page.getByText('ฝ่ายดนตรี')).toBeVisible()

  // สลับไปแท็บ "ทะเบียนนักเรียน (PIRIvoice)"
  await page.getByRole('tab', { name: /ทะเบียนนักเรียน/ }).click()
  await expect(page.getByText('สมชาย ใจดี').filter({ visible: true })).toBeVisible()
  await expect(page.getByText('สมหญิง รักเรียน').filter({ visible: true })).toBeVisible()
})

test('shirt sizes: กรองเฉพาะคนขึ้นแสตน + เลือกไซส์ + แท็บสรุป', async ({ page }) => {
  await mockPositionsApi(page)
  await page.goto('/admin/events/1/roster?tab=rooms')

  await expect(page.getByText('สมชาย ใจดี').filter({ visible: true })).toBeVisible()
  await expect(page.getByText('สมหญิง รักเรียน').filter({ visible: true })).toBeVisible()

  // ปุ่มกรองเฉพาะคนที่ขึ้นแสตน
  await page.getByRole('button', { name: 'เฉพาะคนที่ขึ้นแสตน' }).click()
  await expect(page.getByText('สมชาย ใจดี').filter({ visible: true })).toBeVisible()
  await expect(page.getByText('สมหญิง รักเรียน').filter({ visible: true })).toHaveCount(0)

  // เปิดรายละเอียดแล้วเลือกไซส์ L ให้ 1001 → PUT /shirt-sizes/entry
  await page.getByRole('button', { name: /ดูรายละเอียด สมชาย ใจดี/ }).click()
  const studentSheet = page.getByRole('dialog', { name: 'สมชาย ใจดี' })
  await expect(studentSheet).toBeVisible()
  const sizeSelect = studentSheet
    .getByLabel('ไซส์เสื้อของ สมชาย ใจดี')
    .filter({ visible: true })
    .first()
  const putReq = page.waitForRequest(
    (r) => r.method() === 'PUT' && r.url().includes('/shirt-sizes/entry'),
  )
  await sizeSelect.selectOption('92')
  const body = (await putReq).postDataJSON() as { size_id: number }
  expect(body.size_id).toBe(92)
  await expect(page.getByText(/อัปเดตไซส์เสื้อของ สมชาย ใจดี แล้ว/)).toBeVisible()
  await studentSheet.getByRole('button', { name: 'ปิด', exact: true }).click()

  // แท็บสรุปภาพรวม
  await page.getByRole('tab', { name: 'สรุปไซส์เสื้อ' }).click()
  await expect(page.getByText('สรุปไซส์เสื้อ — ม.4')).toBeVisible()
  await expect(page.getByText('ไม่ระบุ 1 คน')).toBeVisible()
})

test('badges: สร้าง PDF ป้ายชื่อ A4 แนวนอนจาก ExportCenter', async ({ page }) => {
  await mockPositionsApi(page)
  await page.goto('/admin/events/1/exports?level=ม.4&room=ม.4/1')

  await expect(page.getByRole('combobox', { name: 'เอกสาร' })).toHaveValue('badges')
  await expect(page.getByRole('heading', { name: 'ป้ายชื่อ (A4 แนวนอน)' })).toBeVisible()
  await expect(page.getByRole('combobox', { name: 'ห้อง' })).toHaveValue('ม.4/1')
  await page.getByRole('button', { name: 'ตรวจสรุป' }).first().click()
  const summary = page.getByRole('dialog', { name: 'ป้ายชื่อ · PDF' })
  await expect(summary).toBeVisible()
  const exportButton = summary.getByRole('button', { name: /สร้าง PDF ป้ายชื่อ/ })
  await expect(exportButton).toBeEnabled()

  const req = page.waitForRequest(
    (r) => r.method() === 'POST' && r.url().endsWith('/badges/pdf'),
  )
  const downloadPromise = page.waitForEvent('download')
  await exportButton.click()

  const reqBody = (await req).postDataJSON() as {
    level: string
    room_codes: string[]
    position_ids: number[]
  }
  expect(reqBody.level).toBe('ม.4')
  expect(reqBody.room_codes).toEqual(['ม.4/1'])
  expect(reqBody.position_ids).toEqual([1, 2])

  const download = await downloadPromise
  expect(download.suggestedFilename()).toContain('badges')
})

test('legacy redirect: ?event=999 ที่ไม่มีอยู่จริงต้องกลับ /admin/home ไม่ fallback ไปงานอื่น', async ({ page }) => {
  await page.addInitScript(() => {
    localStorage.setItem('pixelstand:app-choice:v1:1', 'pixel')
  })
  await mockPositionsApi(page)
  await page.goto('/admin/students?event=999')
  await expect(page).toHaveURL(/\/admin\/home$/)
})

test('students: แสดงคำเตือนชุดไซส์ทั้งงานและสรุปก่อน-หลังในโมดัลสลับกับสำรอง', async ({ page }) => {
  await mockPositionsApi(page)
  await page.goto('/admin/events/1/roster?tab=rooms')

  await expect(page.getByText('ชุดไซส์ทั้งงาน (กระทบทุกห้อง)')).toBeVisible()
  await expect(page.getByText('สมชาย ใจดี').filter({ visible: true })).toBeVisible()

  await page.getByRole('button', { name: /ดูรายละเอียด สมชาย ใจดี/ }).click()
  const studentSheet = page.getByRole('dialog', { name: 'สมชาย ใจดี' })
  await expect(studentSheet).toBeVisible()
  await studentSheet.getByRole('button', { name: 'สลับกับสำรอง' }).click()
  const modal = page.getByRole('dialog', { name: 'สลับกับคนสำรอง' })
  await expect(modal).toBeVisible()
  await expect(modal.getByText(/ออก:\s*สมชาย ใจดี/)).toBeVisible()
  await expect(modal.getByText(/สถานะความพร้อมของที่นั่งจะรีเซ็ตสำหรับคนใหม่/)).toBeVisible()
})
