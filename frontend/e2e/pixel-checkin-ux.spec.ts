import { expect, test } from '@playwright/test'
import { mockAdminApi } from './fixtures'

const now = '2026-12-19T09:00:00Z'

const summary = {
  can_summarize: true,
  complete: false,
  blockers: ['seat_unchecked'],
  result_blockers: ['seat_unchecked'],
  workflow_blockers: [],
  room_totals: { present: 1, absent: 0, leave: 0, activity: 0, unchecked: 0 },
  required_seats: 2,
  found_real: 1,
  missing_real: 1,
  on_stand: 1,
  must_assign: 1,
  waiting_arrival: 0,
  already_replaced: 0,
  reserves_free: 1,
  net_shortage: 0,
  released: false,
  rooms_total: 1,
  rooms_submitted: 0,
  rows_total: 1,
  rows_submitted: 0,
  people_total: 1,
  people_checked: 1,
  reserves_present: 1,
  reserves_total: 1,
}

const roundItem = {
  id: 5,
  event_id: 1,
  field_run_id: null,
  name: 'ซ้อมเช้า',
  state: 'open',
  mode: 'standard',
  period_key: 'run:1',
  version: 3,
  created_by: 1,
  created_by_name: 'Admin E2E',
  created_at: now,
  opened_at: now,
  released_at: null,
  closed_at: null,
  summary,
}

const seatE17 = {
  key: '11:0:0',
  label: 'A1',
  stand_id: 11,
  stand_name: 'โซนกลาง',
  row_index: 0,
  col_index: 0,
  row_label: 'A',
  col_label: '1',
  row_key: '11:0',
  col_key: '11:1',
  zone: 'A',
  required: true,
  owner_key: 'person:1',
  owner_name: 'สมชาย ใจดี',
  owner_room: 'ม.4/1',
  owner_room_status: 'present' as const,
  seat_result: 'missing' as const,
  seat_revision: 1,
  seat_reason: null,
  seat_recorded_at: now,
  seat_actor_name: 'Admin E2E',
  coverage: null,
}

function roundDetail(overrides: Record<string, unknown> = {}) {
  return {
    round: {
      id: 5,
      event_id: 1,
      field_run_id: null,
      name: 'ซ้อมเช้า',
      state: 'open',
      mode: 'standard',
      period_key: 'run:1',
      version: 3,
      created_by: 1,
      created_at: now,
      opened_at: now,
      released_at: null,
      closed_at: null,
      released_by: null,
      closed_by: null,
      meta: {},
    },
    access: {
      event: true,
      rooms: ['ม.4/1'],
      rows: ['11:0'],
      can_release_round: true,
      can_manage_coverage: true,
      scope_keys: [{ kind: 'event', scope_key: '', can_release: true }],
    },
    people: [
      {
        key: 'person:1',
        name: 'สมชาย ใจดี',
        room: 'ม.4/1',
        seat_id: 1,
        is_reserve: false,
        reserve_zone: null,
        user_id: null,
        room_result: { status: 'present', activity: null, revision: 1, reason: null, recorded_at: now, actor_name: 'Admin E2E' },
        active_seat_key: null,
        active_coverage_status: null,
      },
    ],
    seats: [seatE17],
    rooms: [
      { key: 'ม.4/1', submitted: false, submitted_at: null, counts: { present: 1, absent: 0, leave: 0, activity: 0, unchecked: 0 }, total: 1 },
    ],
    rows: [
      {
        key: '11:0',
        stand_id: 11,
        stand_name: 'โซนกลาง',
        col_index: 0,
        col_label: '1',
        row_index: 0,
        row_label: 'A',
        label: 'หลัก 1',
        total: 2,
        required: 2,
        counts: { found: 1, missing: 1, recheck: 0, none: 0 },
        submitted: false,
        submitted_at: null,
      },
    ],
    reserve_pool: [
      {
        key: 'reserve:1',
        name: 'สำรอง หนึ่ง',
        room: 'ม.4/2',
        room_status: 'present',
        present: true,
        seat_id: null,
        active_seat_key: null,
        active_seat_label: null,
        active_status: null,
        available: true,
      },
    ],
    conflicts: [],
    coverages: [],
    history: [],
    summary,
    ...overrides,
  }
}

function reserveOnlyDetail() {
  const base = roundDetail()
  return roundDetail({
    round: { ...base.round, mode: 'reserve_only' },
    people: base.people,
    seats: [{ ...seatE17, seat_result: 'found' }],
    rooms: [{ ...base.rooms[0], submitted: true, submitted_at: now }],
    rows: [{ ...base.rows[0], submitted: true, submitted_at: now, counts: { found: 2, missing: 0, recheck: 0, none: 0 } }],
    summary: {
      ...summary,
      complete: true,
      blockers: [],
      result_blockers: [],
      workflow_blockers: [],
      must_assign: 0,
      found_real: 2,
      missing_real: 0,
      on_stand: 2,
      rooms_submitted: 1,
      rows_submitted: 1,
    },
  })
}

async function mockCheckin(page: import('@playwright/test').Page, detail = roundDetail(), rounds: unknown[] = [roundItem]) {
  await page.route('**/api/v1/events/1/checkin/rounds', (route) => {
    if (route.request().method() === 'GET') return route.fulfill({ json: rounds })
    return route.fulfill({ status: 201, json: { id: 9, name: 'รอบใหม่', warnings: [] } })
  })
  await page.route('**/api/v1/events/1/checkin/rounds/5', (route) => {
    if (route.request().method() === 'DELETE') return route.fulfill({ json: { ok: true } })
    return route.fulfill({ json: detail })
  })
  await page.route('**/api/v1/events/1/checkin/rounds/5/coverages', (route) =>
    route.fulfill({ status: 201, json: { id: '8f61e6c4-45c5-4de0-9f6d-4aa1095c2ec1' } }),
  )
}

test.describe('pixel check-in UX', () => {
  test.use({ viewport: { width: 390, height: 844 } })

  test('overview: ความพร้อม then ขอความช่วยเหลือ under hero; bottom nav uses ขอความช่วยเหลือ', async ({ page }) => {
    await mockAdminApi(page)
    await page.goto('/admin/events/1')
    await expect(page.getByRole('heading', { name: 'ความพร้อม' })).toBeVisible()

    const order = await page.evaluate(() => {
      const texts = ['ความพร้อม', 'ขอความช่วยเหลือ', 'เตรียมงาน']
      const body = document.body.innerText
      return texts.map((t) => body.indexOf(t))
    })
    expect(order[0]).toBeGreaterThanOrEqual(0)
    expect(order[0]).toBeLessThan(order[1])
    expect(order[1]).toBeLessThan(order[2])

    const nav = page.getByRole('navigation', { name: 'เมนูงาน' })
    await expect(nav.getByRole('link', { name: 'ภาพรวม' })).toBeVisible()
    await expect(nav.getByRole('link', { name: 'ฉาก' })).toBeVisible()
    await expect(nav.getByRole('link', { name: 'คนและที่นั่ง' })).toBeVisible()
    await expect(nav.getByRole('link', { name: 'คิวสด' })).toBeVisible()
    await expect(nav.getByRole('link', { name: 'ขอความช่วยเหลือ' })).toHaveCount(0)
  })

  test('checkin list shows empty state without stuck loading and can create', async ({ page }) => {
    await mockAdminApi(page)
    await mockCheckin(page, roundDetail(), [])
    await page.goto('/admin/events/1/checkin')
    await expect(page.getByRole('heading', { name: 'เช็กชื่อ', exact: true })).toBeVisible()
    await expect(page.getByRole('heading', { name: 'ยังไม่มีรอบเช็กชื่อ' })).toBeVisible()
    await expect(page.getByText('กำลังโหลดรอบเช็กชื่อ…')).toHaveCount(0)
    await expect(page.getByRole('button', { name: 'สร้างรอบเช็กชื่อ' })).toBeVisible()
  })

  test('people > checkin tab lists rounds only and allows creating', async ({ page }) => {
    await mockAdminApi(page)
    await mockCheckin(page)
    await page.goto('/admin/events/1/people?tab=checkin')
    await expect(page.getByText('รอบเช็กชื่อทั้งหมด 1 รอบ')).toBeVisible()
    await expect(page.getByRole('link', { name: /ซ้อมเช้า/ })).toBeVisible()
    await expect(page.getByRole('button', { name: /สร้างรอบใหม่/ })).toBeVisible()
    await expect(page.getByText('ตามหลัก')).toHaveCount(0)
    await expect(page.getByText('ประวัติการแก้ไข')).toHaveCount(0)
    await expect(page.getByText('สถิติการเข้าใช้งาน')).toHaveCount(0)
  })

  test('checkin round requires choosing a room and a row before checking', async ({ page }) => {
    await mockAdminApi(page)
    await mockCheckin(page)

    // ตามห้อง: ต้องเลือกห้องก่อน ระบบไม่เลือกห้องบนสุดให้เอง
    await page.goto('/admin/events/1/checkin/5')
    await expect(page.getByRole('heading', { name: 'เลือกห้องที่จะเช็ก' })).toBeVisible()
    await expect(page.getByRole('button', { name: /แก้สถานะ สมชาย ใจดี/ })).toHaveCount(0)
    await page.getByRole('button', { name: /ม\.4\/1/ }).click()
    await expect(page.getByRole('button', { name: 'แก้สถานะ สมชาย ใจดี' })).toBeVisible()

    // ตามหลัก: ต้องเลือกหลักก่อนเช่นกัน
    await page.getByRole('button', { name: /ตามหลัก/ }).click()
    await expect(page.getByRole('heading', { name: 'เลือกหลักที่จะตรวจ' })).toBeVisible()
    await expect(page.getByRole('button', { name: /ยืนยันพบ/ })).toHaveCount(0)
    await page.getByRole('button', { name: /หลัก 1/ }).click()
    await expect(page.getByRole('button', { name: 'แก้ผล A1' })).toBeVisible()
  })

  test('round workspace: tools has round actions only; summary renders immediately; assign from missing list', async ({ page }) => {
    await mockAdminApi(page)
    await mockCheckin(page)
    let assignedBody: Record<string, unknown> | null = null
    await page.route('**/api/v1/events/1/checkin/rounds/5/coverages', (route) => {
      assignedBody = route.request().postDataJSON() as Record<string, unknown>
      return route.fulfill({ status: 201, json: { id: '8f61e6c4-45c5-4de0-9f6d-4aa1095c2ec1' } })
    })
    await page.goto('/admin/events/1/checkin/5?phase=2')
    await expect(page.getByRole('heading', { name: 'อยู่บนแสตน' })).toBeVisible()
    await expect(page.getByText('ยังตรวจไม่ครบ')).toBeVisible()
    await expect(page.getByText('สมชาย ใจดี').first()).toBeVisible()

    // direct assign from the missing list
    await page.getByRole('button', { name: 'จัดสำรอง' }).click()
    await page.getByRole('button', { name: /สำรอง หนึ่ง/ }).click()
    await page.getByRole('button', { name: 'ยืนยันให้ขึ้นแทน' }).click()
    await expect.poll(() => assignedBody).not.toBeNull()
    expect(assignedBody).toMatchObject({
      seat_key: '11:0:0',
      substitute_key: 'reserve:1',
      expected_version: 3,
    })

    // the assignment lands on the seat sheet; close it before opening tools
    await page.getByRole('dialog').getByRole('button', { name: 'ปิด' }).click()

    // three-dot menu has round commands only
    await page.getByRole('button', { name: 'ตัวเลือก' }).click()
    const dialog = page.getByRole('dialog')
    await expect(dialog.getByRole('button', { name: /ลบรอบเช็กชื่อ/ })).toBeVisible()
    await expect(dialog.getByRole('button', { name: /สิทธิ์การเช็กชื่อ/ })).toBeVisible()
    await expect(dialog.getByRole('link', { name: /คนและที่นั่ง/ })).toHaveCount(0)
    await expect(dialog.getByRole('link', { name: /สถิติการเข้าใช้งาน/ })).toHaveCount(0)
    await expect(dialog.getByText('ประวัติการเช็กชื่อ')).toHaveCount(0)
    await expect(dialog.getByText('รอบเช็กชื่อทั้งหมด')).toHaveCount(0)

    // delete round returns to list
    let deleted = false
    await page.route('**/api/v1/events/1/checkin/rounds/5', (route) => {
      if (route.request().method() === 'DELETE') {
        deleted = true
        return route.fulfill({ json: { ok: true } })
      }
      return route.fulfill({ json: roundDetail() })
    })
    await page.route('**/api/v1/events/1/checkin/rounds', (route) =>
      route.fulfill({ json: deleted ? [] : [roundItem] }),
    )
    await dialog.getByRole('button', { name: /ลบรอบเช็กชื่อ/ }).click()
    await page.getByRole('button', { name: 'ยืนยันลบรอบ' }).click()
    await expect(page).toHaveURL(/\/admin\/events\/1\/checkin$/)
    expect(deleted).toBe(true)
  })

  test('reserve-only round skips check-in tabs and assigns reserve from any seat', async ({ page }) => {
    await mockAdminApi(page)
    await mockCheckin(page, reserveOnlyDetail())
    let assignedBody: Record<string, unknown> | null = null
    await page.route('**/api/v1/events/1/checkin/rounds/5/coverages', (route) => {
      assignedBody = route.request().postDataJSON() as Record<string, unknown>
      return route.fulfill({ status: 201, json: { id: '8f61e6c4-45c5-4de0-9f6d-4aa1095c2ec1' } })
    })
    await page.goto('/admin/events/1/checkin/5')
    await expect(page.getByRole('heading', { name: 'อยู่บนแสตน' })).toBeVisible()
    await expect(page.getByText('โหมดจัดสำรองอย่างเดียว').first()).toBeVisible()
    await expect(page.getByRole('tablist', { name: 'ขั้นตอนเช็กชื่อ' })).toHaveCount(0)

    await page.getByRole('button', { name: /เลือกที่นั่งที่จะให้สำรองขึ้นแทน/ }).first().click()
    const dialog = page.getByRole('dialog')
    await dialog.getByRole('searchbox', { name: 'ค้นหาที่นั่ง' }).fill('สมชาย')
    await dialog.getByRole('button', { name: /A1/ }).click()
    await page.getByRole('button', { name: 'เลือกสำรองขึ้นแทน' }).click()
    await page.getByRole('button', { name: /สำรอง หนึ่ง/ }).click()
    await page.getByRole('button', { name: 'ยืนยันให้ขึ้นแทน' }).click()
    await expect.poll(() => assignedBody).not.toBeNull()
    expect(assignedBody).toMatchObject({ seat_key: '11:0:0', substitute_key: 'reserve:1' })
  })

  test('standard round without results can skip check-in from tools', async ({ page }) => {
    await mockAdminApi(page)
    const base = roundDetail()
    const noResults = roundDetail({
      people: [{ ...base.people[0], room_result: null }],
      seats: [{ ...seatE17, seat_result: null, seat_revision: 0 }],
      rooms: [{ ...base.rooms[0], submitted: false, submitted_at: null, counts: { present: 0, absent: 0, leave: 0, activity: 0, unchecked: 1 } }],
      rows: [{ ...base.rows[0], submitted: false, submitted_at: null, counts: { found: 0, missing: 0, recheck: 0, none: 2 } }],
      summary: {
        ...summary,
        complete: false,
        blockers: ['seat_unchecked'],
        result_blockers: ['seat_unchecked'],
        workflow_blockers: [],
        people_checked: 0,
      },
    })
    await mockCheckin(page, noResults)
    let skipBody: Record<string, unknown> | null = null
    let skipped = false
    await page.route('**/api/v1/events/1/checkin/rounds/5/skip-checkin', (route) => {
      skipBody = route.request().postDataJSON() as Record<string, unknown>
      skipped = true
      return route.fulfill({ json: { ok: true } })
    })
    await page.route('**/api/v1/events/1/checkin/rounds/5', (route) =>
      route.fulfill({ json: skipped ? reserveOnlyDetail() : noResults }),
    )
    await page.goto('/admin/events/1/checkin/5?phase=2')
    await page.getByRole('button', { name: 'ตัวเลือก' }).click()
    const dialog = page.getByRole('dialog')
    await dialog.getByRole('button', { name: /ข้ามการเช็กชื่อ/ }).click()
    await page.getByRole('button', { name: 'ยืนยันข้ามการเช็กชื่อ' }).click()
    await expect.poll(() => skipBody).not.toBeNull()
    expect(typeof skipBody?.request_id).toBe('string')
    await expect(page.getByText('โหมดจัดสำรองอย่างเดียว').first()).toBeVisible()
    await expect(page.getByRole('heading', { name: 'อยู่บนแสตน' })).toBeVisible()
  })

  test('seats: found seat can still assign reserve directly', async ({ page }) => {
    await mockAdminApi(page)
    const found = roundDetail({
      seats: [{ ...seatE17, seat_result: 'found', seat_revision: 1 }],
      rows: [
        {
          key: '11:0', stand_id: 11, stand_name: 'โซนกลาง', col_index: 0, col_label: '1',
          row_index: 0, row_label: 'A', label: 'หลัก 1', total: 2, required: 2,
          counts: { found: 2, missing: 0, recheck: 0, none: 0 }, submitted: true, submitted_at: now,
        },
      ],
      summary: { ...summary, complete: true, blockers: [], must_assign: 0, found_real: 2, missing_real: 0, on_stand: 2, rows_submitted: 1 },
    })
    await mockCheckin(page, found)
    let assignedBody: Record<string, unknown> | null = null
    await page.route('**/api/v1/events/1/checkin/rounds/5/coverages', (route) => {
      assignedBody = route.request().postDataJSON() as Record<string, unknown>
      return route.fulfill({ status: 201, json: { id: '8f61e6c4-45c5-4de0-9f6d-4aa1095c2ec1' } })
    })
    await page.goto('/admin/events/1/people')
    await expect(page.getByText('สมชาย ใจดี').first()).toBeVisible()
    await page.getByText('สมชาย ใจดี').first().click()
    const dialog = page.getByRole('dialog')
    await expect(dialog.getByText(/ผลหลักคือ “พบ”/)).toBeVisible()
    await dialog.getByRole('button', { name: 'เลือกสำรองขึ้นแทน' }).click()
    await page.getByRole('button', { name: /สำรอง หนึ่ง/ }).click()
    await expect.poll(() => assignedBody).not.toBeNull()
    expect(assignedBody).toMatchObject({ seat_key: '11:0:0', substitute_key: 'reserve:1' })
  })

  test('320px: staff bottom nav uses ขอความช่วยเหลือ instead of ฉาก and fits without overflow', async ({ page }) => {
    await page.setViewportSize({ width: 320, height: 700 })
    await mockAdminApi(page)
    const staffUser = {
      id: 2,
      username: 'staff1',
      display_name: 'สตาฟสนาม',
      role: 'staff',
      is_admin: false,
      must_change_password: false,
      permissions: ['VIEW_EVENTS', 'VIEW_STUNTS', 'VIEW_ROSTERS', 'MANAGE_ROSTERS', 'CONTROL_LIVE', 'EXPORT'],
    }
    await page.route('**/api/v1/auth/refresh', (route) =>
      route.fulfill({ status: 200, contentType: 'application/json', body: JSON.stringify({ access_token: 'e2e', user: staffUser }) }),
    )
    await page.route('**/api/v1/auth/me', (route) =>
      route.fulfill({ status: 200, contentType: 'application/json', body: JSON.stringify(staffUser) }),
    )
    await page.goto('/admin/events/1')
    const nav = page.getByRole('navigation', { name: 'เมนูงาน' })
    await expect(nav.getByRole('link', { name: 'ขอความช่วยเหลือ' })).toBeVisible()
    await expect(nav.getByRole('link', { name: 'ฉาก' })).toHaveCount(0)
    const metrics = await page.evaluate(() => {
      const nav = document.querySelector('nav[aria-label="เมนูงาน"]')!
      const items = Array.from(nav.querySelectorAll('a, button'))
      return {
        scrollWidth: document.documentElement.scrollWidth,
        innerWidth: window.innerWidth,
        boxes: items.map((el) => {
          const r = el.getBoundingClientRect()
          return { left: Math.round(r.left), right: Math.round(r.right) }
        }),
      }
    })
    expect(metrics.scrollWidth).toBeLessThanOrEqual(metrics.innerWidth)
    for (const box of metrics.boxes) {
      expect(box.left).toBeGreaterThanOrEqual(0)
      expect(box.right).toBeLessThanOrEqual(metrics.innerWidth)
    }
  })

  test('desktop More button navigates to the new page', async ({ page }) => {
    await page.setViewportSize({ width: 1366, height: 800 })
    await mockAdminApi(page)
    await page.goto('/admin/events/1')
    await page.getByRole('button', { name: 'เพิ่มเติม', exact: true }).first().click()
    await expect(page).toHaveURL(/\/admin\/events\/1\/more$/)
    await expect(page.getByRole('heading', { name: 'เพิ่มเติม' })).toBeVisible()
    await expect(page.getByRole('dialog', { name: 'เพิ่มเติม' })).toHaveCount(0)

    // desktop overview order also puts readiness and help first under the hero
    await page.goto('/admin/events/1')
    await expect(page.getByRole('heading', { name: 'ความพร้อม' })).toBeVisible()
    await expect(page.getByRole('heading', { name: 'เตรียมงาน' })).toBeVisible()
    const positions = await page.evaluate(() => {
      const body = document.body.innerText
      return ['ความพร้อม', 'ขอความช่วยเหลือ', 'เตรียมงาน'].map((t) => body.indexOf(t))
    })
    expect(positions[0]).toBeLessThan(positions[1])
    expect(positions[1]).toBeLessThan(positions[2])
  })
})
