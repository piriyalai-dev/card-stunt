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
    return json(route, { detail: `not mocked: ${method} ${path}` }, 404)
  })
}

test('students: เห็นรายชื่อ + เลขที่นั่ง และติ๊กตำแหน่งรายคนได้ (รวม redirect เดิม)', async ({ page }) => {
  await mockPositionsApi(page)
  await page.goto('/admin/students')
  await expect(page).toHaveURL(/\/admin\/events\/1\/roster\?tab=rooms/)

  await expect(page.getByRole('heading', { name: 'ที่นั่ง & รายชื่อ' })).toBeVisible()
  // ห้อง + รายชื่อ + badge ขึ้นนั่ง
  await expect(page.getByRole('button', { name: /ม\.4\/1/ })).toBeVisible()
  await expect(page.getByText('สมชาย ใจดี').filter({ visible: true })).toBeVisible()
  await expect(page.getByText('ขึ้นนั่ง · A1').filter({ visible: true })).toBeVisible()

  // ติ๊ก ฝ่ายดนตรี ให้ 1001 → PUT + message
  const musicCheckbox = page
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
  const music = page.getByRole('checkbox', { name: 'ฝ่ายดนตรี' }).filter({ visible: true }).first()
  await expect(music).toBeDisabled()
  await expect(page.getByText('state boom')).toBeVisible()
})

test('export form: เลือกคอลัมน์แล้วกดสร้างไฟล์ Excel ใน ExportCenter', async ({ page }) => {
  await mockPositionsApi(page)
  await page.goto('/admin/positions/export?event=1&level=ม.4')
  await expect(page).toHaveURL(/\/admin\/events\/1\/exports/)

  await expect(page.getByRole('heading', { name: 'ส่งออกไฟล์' })).toBeVisible()
  await expect(page.getByRole('heading', { name: 'Excel ตำแหน่ง/ฝ่ายรายห้อง' })).toBeVisible()
  await expect(page.getByText('ข้อมูลนักเรียน')).toBeVisible()
  // ค่าเริ่มต้นมี "เลขที่นั่ง" หลังคอลัมน์ตำแหน่ง/ฝ่าย
  await expect(page.getByText('เลขที่นั่ง').first()).toBeVisible()

  const exportReq = page.waitForRequest(
    (r) => r.method() === 'POST' && r.url().endsWith('/positions/export'),
  )
  await page.getByRole('button', { name: /สร้างไฟล์ Excel/ }).click()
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
