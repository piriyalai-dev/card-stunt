/** ข้อมูล mock ของ E2E — ตรงกับ shape ของ backend public/admin API */
import type { Page, Route } from '@playwright/test'

const now = '2026-11-27T10:00:00Z'

const plate = (colorId: number) => Array.from({ length: 5 }, () => Array.from({ length: 5 }, () => colorId))

export const palettes = [
  {
    id: 5,
    name: 'ชุดหลัก',
    colors: [
      { id: 1, code: '01', name_th: 'แดงสด', hex: '#B91C1C', text_color: '#FFFFFF' },
      { id: 2, code: '02', name_th: 'ขาว', hex: '#FFFFFF', text_color: '#1F2328' },
    ],
  },
]

export const meta = {
  slug: 'sport69',
  name: 'กีฬาสี 69 — โซนกลาง',
  published_version: 3,
  event_date: '2026-11-27',
  live: { stunt_id: 101, stunt_index: 0, total: 2, is_active: false, published_version: 3 },
}

/** หน้าเลือกงาน `/e` — ทุกงานที่บัญชีนี้มีชื่อ (is_open=false = ยังไม่เผยแพร่) */
export const myEvents = [
  { slug: 'sport69', name: 'กีฬาสี 69 — โซนกลาง', event_date: '2026-11-27', row_label: 'A', seat_label: '1', is_open: true },
  { slug: 'sport70', name: 'กีฬาสี 70 — โซนเหนือ', event_date: '2026-12-10', row_label: 'C', seat_label: '4', is_open: false },
]

export const seat = {
  slug: 'sport69',
  name: 'กีฬาสี 69 — โซนกลาง',
  event_date: '2026-11-27',
  published_version: 3,
  stand_id: 11,
  row_index: 0,
  col_index: 0,
  row_label: 'A',
  seat_label: '1',
  student: { student_code: '10001', student_name: 'นาย ตัวอย่าง' },
  palettes,
  stunts: [
    { id: 101, code: '01', title: 'เปิดตัว', notes: 'ยกค้าง 8 จังหวะ', side: 'A', plate: plate(1) },
    { id: 102, code: '02', title: 'โลโก้โรงเรียน', notes: null, side: 'B', plate: plate(2) },
  ],
}

export const authUser = {
  id: 1,
  username: 'admin',
  display_name: 'Admin E2E',
  role: 'admin',
  is_admin: true,
  permissions: [
    'MANAGE_USERS', 'MANAGE_EVENTS', 'MANAGE_STANDS', 'MANAGE_PALETTES', 'MANAGE_STUNTS',
    'MANAGE_REVISIONS', 'PUBLISH_STUNTS', 'CONTROL_LIVE', 'MANAGE_ROSTERS', 'EXPORT', 'VIEW_AUDIT_LOG',
  ],
  must_change_password: false,
}

export const eventAdmin = {
  id: 1,
  slug: 'sport69',
  name: 'กีฬาสี 69 — โซนกลาง',
  description: null,
  event_date: '2026-11-27',
  status: 'active',
  version: 4,
  published_version: 3,
  public_access_enabled: true,
  watermark_enabled: true,
  viewer_locked: false,
  viewer_access_start: null,
  viewer_access_end: null,
  palette_a_id: 5,
  palette_b_id: 5,
  live_stunt_id: 101,
  live_is_active: false,
  created_at: now,
  updated_at: now,
}

export const standAdmin = {
  id: 11,
  event_id: 1,
  name: 'โซนกลาง',
  rows: 2,
  cols: 3,
  sub_rows: 5,
  sub_cols: 5,
  seat_aspect_ratio: 1,
  row_direction: 'bottom_to_top',
  col_direction: 'left_to_right',
  row_label_style: 'alpha',
  col_label_style: 'numeric',
  row_label_prefix: '',
  col_label_prefix: '',
  blocked_seats: [{ row: 0, col: 2 }],
  zones: [],
  grid_width: 15,
  grid_height: 10,
  created_at: now,
  updated_at: now,
}

export const roster = {
  id: 7,
  event_id: 1,
  stand_id: 11,
  row_index: 0,
  col_index: 0,
  row_label: 'A',
  seat_label: '1',
  student_code: '10001',
  access_code: 'ABCD1234',
  student_name: 'นาย ตัวอย่าง',
  note: null,
  created_at: now,
  updated_at: now,
}

export const exportJob = (id: number, status: string) => ({
  id,
  event_id: 1,
  stand_id: null,
  format: 'pdf',
  scope: 'event',
  status,
  file_path: status === 'done' ? `exports/${id}/export.pdf` : null,
  error: null,
  requested_by: 1,
  sheet_stunt_ids: null,
  created_at: now,
  completed_at: status === 'done' ? now : null,
})

export const stuntsAdmin = [
  {
    id: 101, event_id: 1, stand_id: 11, side: 'A',
    code: '01', title: 'เปิดตัว', section: null, notes: null, order_index: 1,
    owner_name: 'ทีมออกแบบ', created_by_name: 'ผู้สร้างฉาก', updated_by_name: 'ผู้แก้ไขฉาก',
    status: 'published', is_main: true, grid_width: 15, grid_height: 10,
    reference_image_path: null, reference_transform: null, thumbnail_path: null,
    has_grid: true,
    preview_url: '/api/v1/stunts/101/preview?v=1&exp=9999999999&sig=ok',
    created_at: now, updated_at: now,
  },
  {
    id: 102, event_id: 1, stand_id: 11, side: 'B',
    code: '02', title: 'โลโก้โรงเรียน', section: null, notes: null, order_index: 2,
    owner_name: null, created_by_name: null, updated_by_name: null,
    status: 'published', is_main: true, grid_width: 15, grid_height: 10,
    reference_image_path: null, reference_transform: null, thumbnail_path: null,
    has_grid: true,
    preview_url: '/api/v1/stunts/102/preview?v=1&exp=9999999999&sig=ok',
    created_at: now, updated_at: now,
  },
]

/** grid 15×10 ของ standAdmin — ครึ่งบน/ครึ่งล่างคนละสี */
export const gridAdmin = (topColor: number, bottomColor: number) => ({
  grid_width: 15,
  grid_height: 10,
  grid_data: Array.from({ length: 150 }, (_, i) => (i < 75 ? topColor : bottomColor)),
})

export const queue = [
  { stunt_id: 101, position: 0, code: '01', title: 'เปิดตัว', side: 'A', status: 'published' },
  { stunt_id: 102, position: 1, code: '02', title: 'โลโก้โรงเรียน', side: 'B', status: 'published' },
]

export const liveState = (currentId: number | null) => ({
  event_id: 1,
  slug: 'sport69',
  current_stunt_id: currentId,
  current_index: currentId === 101 ? 0 : currentId === 102 ? 1 : null,
  total: 2,
  published_version: 3,
  is_active: currentId !== null,
  stunt_ids: [101, 102],
})

export const fieldGuardStatus = {
  event_id: 1,
  field_state: 'legacy',
  field_revision: 0,
  field_release_id: null,
  field_queue_revision: 0,
  published_version: 3,
  content_editable: true,
}

export const effectiveQueue = (currentId: number | null) => {
  const items = queue.map((item, index) => {
    const dispatchable = item.status === 'published'
    return {
      position: item.position,
      queue_number: index + 1,
      stunt_id: item.stunt_id,
      code: item.code,
      title: item.title,
      side: item.side,
      status: item.status,
      dispatchable,
      skip_reason: dispatchable ? null : item.status === 'draft' ? 'draft' : 'unpublished',
    }
  })
  const current = items.find((item) => item.dispatchable && item.stunt_id === currentId)
  return {
    event_id: 1,
    current_stunt_id: currentId,
    current_queue_number: current?.queue_number ?? null,
    total: items.filter((item) => item.dispatchable).length,
    published_version: 3,
    live_is_active: currentId !== null,
    live_seq: 0,
    items,
  }
}

// ── route installers ────────────────────────────────────────────────

type Handler = (route: Route) => Promise<void>

async function fulfillJson(route: Route, data: unknown, status = 200): Promise<void> {
  await route.fulfill({ status, contentType: 'application/json', body: JSON.stringify(data) })
}

/** viewer: auth (refresh/me) + my-seat + public meta/version — `/live` ถูก abort (ไม่เปิด SSE จริง) */
export async function mockPublicApi(page: Page): Promise<void> {
  await page.route('**/api/v1/**', async (route) => {
    const request = route.request()
    const url = new URL(request.url())
    const path = url.pathname
    const method = request.method()

    // viewer ต้อง bootstrap (silent refresh) ตอนเข้า /e — ไม่มี access token ใน memory
    if (method === 'POST' && path === '/api/v1/auth/refresh') {
      return fulfillJson(route, { access_token: 'e2e-token', user: authUser })
    }
    if (method === 'GET' && path === '/api/v1/auth/me') return fulfillJson(route, authUser)
    // โพยที่นั่งตัวเอง (auth'd) — แทน claim เดิม
    if (method === 'GET' && path.endsWith('/my-seat')) return fulfillJson(route, seat)
    // /e (ไม่มี slug) — รายการงานทั้งหมดที่บัญชีนี้มีชื่อ
    if (method === 'GET' && path === '/api/v1/viewer/my-events') return fulfillJson(route, myEvents)
    if (path.endsWith('/meta')) return fulfillJson(route, meta)
    if (path.endsWith('/version')) {
      return fulfillJson(route, { published_version: 3, updated_at: now })
    }
    if (path.endsWith('/live')) return route.abort()
    return fulfillJson(route, { detail: 'not mocked' }, 404)
  })
}

export interface AdminMock {
  /** เปลี่ยนผล GET /exports/2 ระหว่างเทสต์ (polling) */
  setNewJobStatus: (status: 'queued' | 'running' | 'done' | 'failed') => void
}

export async function mockAdminApi(page: Page): Promise<AdminMock> {
  let newJobStatus: 'queued' | 'running' | 'done' | 'failed' = 'queued'
  let liveCurrent: number | null = 101

  const handlers: Record<string, Handler> = {
    // bootstrap (silent refresh) — หน้าแรกไม่มี access token ใน memory
    'POST /api/v1/auth/refresh': (route) =>
      fulfillJson(route, { access_token: 'e2e-token', user: authUser }),
    'GET /api/v1/auth/me': (route) => fulfillJson(route, authUser),
    'GET /api/v1/events/1': (route) => fulfillJson(route, eventAdmin),
    'GET /api/v1/events/1/stands': (route) => fulfillJson(route, [standAdmin]),
    'GET /api/v1/events/1/rosters': (route) => fulfillJson(route, [roster]),
    'GET /api/v1/events/1/exports': (route) => fulfillJson(route, [exportJob(1, 'done')]),
    'POST /api/v1/events/1/exports': (route) => fulfillJson(route, exportJob(2, 'queued')),
    'GET /api/v1/events/1/live': (route) => fulfillJson(route, liveState(liveCurrent)),
    'GET /api/v1/events/1/field/status': (route) => fulfillJson(route, fieldGuardStatus),
    'GET /api/v1/events/1/queue/effective': (route) => fulfillJson(route, effectiveQueue(liveCurrent)),
    'GET /api/v1/events/1/stunts': (route) => fulfillJson(route, stuntsAdmin),
    'GET /api/v1/events/1/palettes': (route) => fulfillJson(route, palettes),
    'GET /api/v1/stunts/101/grid': (route) => fulfillJson(route, gridAdmin(1, 2)),
    'GET /api/v1/stunts/102/grid': (route) => fulfillJson(route, gridAdmin(2, 1)),
    'GET /api/v1/events/1/positions': (route) => fulfillJson(route, []),
    'GET /api/v1/pirivoice-users/levels': (route) => fulfillJson(route, { levels: [] }),
    'GET /api/v1/events/1/queue': (route) => fulfillJson(route, queue),
    'PUT /api/v1/events/1/queue': (route) => fulfillJson(route, queue),
    'POST /api/v1/events/1/queue/insert': (route) => fulfillJson(route, queue),
    'DELETE /api/v1/events/1/queue/101': (route) => fulfillJson(route, [queue[1]]),
    'DELETE /api/v1/events/1/queue/102': (route) => fulfillJson(route, [queue[0]]),
    'POST /api/v1/events/1/live/advance': async (route) => {
      const body = route.request().postDataJSON() as { action: string; stunt_id?: number }
      if (body.action === 'next') liveCurrent = 102
      else if (body.action === 'prev') liveCurrent = 101
      else if (body.action === 'goto' && body.stunt_id) liveCurrent = body.stunt_id
      await fulfillJson(route, liveState(liveCurrent))
    },
  }

  await page.route('**/api/v1/**', async (route) => {
    const request = route.request()
    const url = new URL(request.url())
    const key = `${request.method()} ${url.pathname}`

    if (key === 'GET /api/v1/exports/2') {
      return fulfillJson(route, exportJob(2, newJobStatus))
    }
    if (key === 'GET /api/v1/exports/2/download') {
      return route.fulfill({ status: 200, contentType: 'application/pdf', body: '%PDF-1.4 mock' })
    }
    if (key === 'POST /api/v1/events/1/rosters/import') {
      return fulfillJson(route, { inserted: 1, errors: [], total: 1 })
    }
    if (request.method() === 'GET' && /^\/api\/v1\/stunts\/\d+\/preview$/.test(url.pathname)) {
      const png1x1 = Buffer.from(
        'iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg==',
        'base64',
      )
      return route.fulfill({ status: 200, contentType: 'image/png', body: png1x1 })
    }

    const handler = handlers[key]
    if (handler) return handler(route)
    return fulfillJson(route, { detail: `not mocked: ${key}` }, 404)
  })

  return {
    setNewJobStatus(status) {
      newJobStatus = status
    },
  }
}

/** Staff Seat Manager — mock list/cols-summary/cols/seats + PIRIvoice search */
export async function mockStaffSeatsApi(
  page: Page,
  opts: {
    conflictOnFirstAssign?: boolean
    colsCount?: number
    occupiedSeat?: { row: number; col: number }
    swapSeats?: boolean
    staleSwapOnce?: boolean
  } = {},
): Promise<void> {
  const colsCount = opts.colsCount ?? 3
  // แสตน mock = 2 แถว (A ล่าง, B บน) × N หลัก ⇒ หลักละ 2 ที่ (บน→ล่าง = B, A)
  const colsSummary = Array.from({ length: colsCount }, (_, colIndex) => ({
    col_index: colIndex,
    col_label: String(colIndex + 1),
    total_seats: 2,
    blocked_count: colIndex === 2 ? 1 : 0,
    assigned_count: 0,
  }))
  const searchItems = [
    { pirivoice_user_id: 3001, username: 'pv_3001', student_id: '3001', full_name: 'เด็ก หนึ่ง', classroom: 'ม.6/1' },
    { pirivoice_user_id: 3002, username: 'pv_3002', student_id: '3002', full_name: 'เด็ก สอง', classroom: 'ม.6/1' },
    { pirivoice_user_id: 3003, username: 'pv_3003', student_id: '3003', full_name: 'เด็ก สาม', classroom: 'ม.6/1' },
  ]
  type SeatUser = (typeof searchItems)[number]
  interface MockOccupant {
    rosterId: number
    row: number
    col: number
    user: SeatUser
  }
  let nextRosterId = 1
  const occupants: MockOccupant[] = []
  const addOccupant = (row: number, col: number, userId: number) => {
    const user = searchItems.find((u) => u.pirivoice_user_id === userId)!
    const occ: MockOccupant = { rosterId: nextRosterId++, row, col, user }
    occupants.push(occ)
    return occ
  }
  if (opts.swapSeats) {
    addOccupant(0, 0, 3001)
    addOccupant(0, 1, 3002)
  } else if (opts.occupiedSeat) {
    addOccupant(opts.occupiedSeat.row, opts.occupiedSeat.col, 3001)
  }
  let eventVersion = eventAdmin.version
  let firstAssign = true
  let staleSwapPending = Boolean(opts.staleSwapOnce)

  const rowLabelOf = (row: number) => (row === 0 ? 'A' : 'B')
  const seatFullLabel = (row: number, col: number) => `${rowLabelOf(row)}${col + 1}`
  const occupantAt = (row: number, col: number, exclude?: MockOccupant) =>
    occupants.find((o) => o !== exclude && o.row === row && o.col === col) ?? null
  const rosterView = (o: MockOccupant | null) =>
    o
      ? {
          id: o.rosterId,
          pirivoice_user_id: o.user.pirivoice_user_id,
          student_code: o.user.student_id ?? null,
          student_name: o.user.full_name ?? o.user.username,
          classroom: o.user.classroom ?? null,
          note: null,
        }
      : null
  const rosterOut = (o: MockOccupant) => ({
    ...roster,
    id: o.rosterId,
    stand_id: 11,
    row_index: o.row,
    col_index: o.col,
    row_label: rowLabelOf(o.row),
    seat_label: String(o.col + 1),
    student_code: o.user.student_id ?? null,
    student_name: o.user.full_name ?? o.user.username,
    pirivoice_user_id: o.user.pirivoice_user_id,
    classroom: o.user.classroom ?? null,
    note: null,
  })
  const seatAt = (row: number, col: number) => ({
    row_index: row,
    seat_label: seatFullLabel(row, col),
    is_blocked: row === 0 && col === 2,
    roster: rosterView(occupantAt(row, col)),
  })
  const colSeats = (col: number) => [seatAt(1, col), seatAt(0, col)] // bottom_to_top: บน → ล่าง

  await page.route('**/api/v1/**', async (route) => {
    const request = route.request()
    const url = new URL(request.url())
    const path = url.pathname
    const method = request.method()
    const stateConflict = (row: number, col: number) =>
      fulfillJson(route, {
        detail: {
          code: 'SEAT_STATE_CHANGED',
          message: 'ข้อมูลที่นั่งเปลี่ยนไปแล้ว — โหลดใหม่ก่อนยืนยัน',
          current: { version: eventVersion, occupant: rosterView(occupantAt(row, col)) },
        },
      }, 409)

    if (method === 'POST' && path === '/api/v1/auth/refresh') return fulfillJson(route, { access_token: 'e2e-token', user: authUser })
    if (method === 'GET' && path === '/api/v1/auth/me') return fulfillJson(route, authUser)
    if (method === 'GET' && path === '/api/v1/events') return fulfillJson(route, [{ ...eventAdmin, version: eventVersion }])
    if (method === 'GET' && path === '/api/v1/events/1') return fulfillJson(route, { ...eventAdmin, version: eventVersion })
    if (method === 'GET' && path === '/api/v1/events/1/stands') {
      return fulfillJson(route, [{ ...standAdmin, cols: colsCount }])
    }
    if (method === 'GET' && path === '/api/v1/events/1/rosters') {
      return fulfillJson(route, occupants.map(rosterOut))
    }
    if (path.endsWith('/cols-summary')) {
      return fulfillJson(route, colsSummary.map((c) => ({
        ...c,
        assigned_count: occupants.filter((o) => o.col === c.col_index).length,
      })))
    }
    const colMatch = path.match(/\/cols\/(\d+)$/)
    if (colMatch) return fulfillJson(route, colSeats(Number(colMatch[1])))
    if (method === 'GET' && path === '/api/v1/pirivoice-users/search') return fulfillJson(route, { items: searchItems })
    if (method === 'PUT' && path.includes('/seats/')) {
      const seg = path.split('/')
      const col = Number(seg[seg.length - 1])
      const row = Number(seg[seg.length - 2])
      const body = request.postDataJSON() as {
        pirivoice_user_id: number
        conflict_mode?: 'reject' | 'move' | 'swap'
        expected_occupant_roster_id?: number | null
        expected_version?: number
      }
      const mode = body.conflict_mode ?? 'reject'
      const existing = occupants.find((o) => o.user.pirivoice_user_id === body.pirivoice_user_id) ?? null
      const targetOcc = occupantAt(row, col, existing ?? undefined)
      if (mode === 'move' || mode === 'swap') {
        if (typeof body.expected_version !== 'number' || !('expected_occupant_roster_id' in body)) {
          return fulfillJson(route, { detail: 'ต้องระบุ expected_occupant_roster_id และ expected_version' }, 422)
        }
        if (body.expected_version !== eventVersion) return stateConflict(row, col)
        const actualId = targetOcc ? targetOcc.rosterId : null
        if ((body.expected_occupant_roster_id ?? null) !== actualId) return stateConflict(row, col)
      }
      if (staleSwapPending && mode === 'swap') {
        staleSwapPending = false
        return stateConflict(row, col)
      }
      if (firstAssign && opts.conflictOnFirstAssign) {
        firstAssign = false
        return fulfillJson(route, {
          detail: {
            code: 'STUDENT_ALREADY_ASSIGNED',
            conflict_seat: { stand_id: 11, row_index: 1, col_index: 0, row_label: 'B', seat_label: '1' },
          },
        }, 409)
      }
      if (!existing) {
        if (targetOcc) return fulfillJson(route, { detail: 'ที่นั่งนี้มีนักเรียนคนอื่นอยู่แล้ว' }, 409)
        const user = searchItems.find((u) => u.pirivoice_user_id === body.pirivoice_user_id)!
        const occ: MockOccupant = { rosterId: nextRosterId++, row, col, user }
        occupants.push(occ)
        eventVersion += 1
        return fulfillJson(route, {
          row_index: row, col_index: col, stand_id: 11, roster: rosterView(occ),
        })
      }
      const sameSeat = existing.row === row && existing.col === col
      if (sameSeat) {
        eventVersion += 1
        return fulfillJson(route, {
          row_index: row, col_index: col, stand_id: 11, roster: rosterView(existing),
        })
      }
      if (mode === 'reject') {
        return fulfillJson(route, {
          detail: {
            code: 'STUDENT_ALREADY_ASSIGNED',
            conflict_seat: {
              stand_id: 11, row_index: existing.row, col_index: existing.col,
              row_label: rowLabelOf(existing.row), seat_label: seatFullLabel(existing.row, existing.col),
            },
          },
        }, 409)
      }
      if (mode === 'move') {
        if (targetOcc) return fulfillJson(route, { detail: 'ที่นั่งเป้าหมายมีนักเรียนคนอื่นอยู่แล้ว — ใช้ swap แทน' }, 409)
        existing.row = row
        existing.col = col
        eventVersion += 1
        return fulfillJson(route, {
          row_index: row, col_index: col, stand_id: 11, roster: rosterView(existing),
        })
      }
      // swap
      if (targetOcc) {
        const oldRow = existing.row
        const oldCol = existing.col
        existing.row = row
        existing.col = col
        targetOcc.row = oldRow
        targetOcc.col = oldCol
      } else {
        existing.row = row
        existing.col = col
      }
      eventVersion += 1
      return fulfillJson(route, {
        row_index: row, col_index: col, stand_id: 11, roster: rosterView(existing),
      })
    }
    if (method === 'DELETE' && path.includes('/seats/')) {
      const seg = path.split('/')
      const col = Number(seg[seg.length - 1])
      const row = Number(seg[seg.length - 2])
      const occ = occupantAt(row, col)
      if (!occ) return fulfillJson(route, { detail: 'ไม่มีนักเรียนนั่งอยู่ตำแหน่งนี้' }, 404)
      const expVersion = url.searchParams.get('expected_version')
      const expOcc = url.searchParams.get('expected_occupant_roster_id')
      if ((expVersion !== null && Number(expVersion) !== eventVersion)
        || (expOcc !== null && Number(expOcc) !== occ.rosterId)) {
        return stateConflict(row, col)
      }
      const idx = occupants.indexOf(occ)
      if (idx >= 0) occupants.splice(idx, 1)
      eventVersion += 1
      return fulfillJson(route, { status: 'ok' })
    }
    return fulfillJson(route, { detail: `not mocked: ${method} ${path}` }, 404)
  })
}

/** Admin Seat Viewer — mock events/stands + /seats/{row}/{col}/viewer */
export async function mockAdminSeatViewerApi(
  page: Page,
  opts: {
    draftStunt?: boolean
    readyStunt?: boolean
    rosterErrorStatus?: number
    stuntsErrorStatus?: number
  } = {},
): Promise<void> {
  const draftStunt = {
    ...stuntsAdmin[1]!,
    id: 103,
    code: 'D1',
    title: 'ฉากร่างทดสอบ',
    status: 'draft' as const,
    side: 'B' as const,
  }
  const readyStunt = {
    ...stuntsAdmin[1]!,
    id: 104,
    code: 'R1',
    title: 'ฉากพร้อมเผยแพร่',
    status: 'ready' as const,
    side: 'B' as const,
  }
  const extraStunts = [
    ...(opts.draftStunt ? [draftStunt] : []),
    ...(opts.readyStunt ? [readyStunt] : []),
  ]
  const stuntsList = [...stuntsAdmin, ...extraStunts]
  await page.route('**/api/v1/**', async (route) => {
    const request = route.request()
    const url = new URL(request.url())
    const path = url.pathname
    const method = request.method()

    if (method === 'POST' && path === '/api/v1/auth/refresh') {
      return fulfillJson(route, { access_token: 'e2e-token', user: authUser })
    }
    if (method === 'GET' && path === '/api/v1/auth/me') return fulfillJson(route, authUser)
    if (method === 'GET' && path === '/api/v1/events') return fulfillJson(route, [eventAdmin])
    if (method === 'GET' && path === '/api/v1/events/1') return fulfillJson(route, eventAdmin)
    if (method === 'GET' && path === '/api/v1/events/1/stands') return fulfillJson(route, [standAdmin])
    if (method === 'GET' && path === '/api/v1/events/1/palettes') return fulfillJson(route, [])
    if (method === 'GET' && path === '/api/v1/events/1/stunts') {
      if (opts.stuntsErrorStatus) {
        return fulfillJson(route, { detail: 'stunts error' }, opts.stuntsErrorStatus)
      }
      return fulfillJson(route, stuntsList)
    }
    if (method === 'GET' && path === '/api/v1/events/1/live') return fulfillJson(route, liveState(101))
    if (method === 'GET' && path === '/api/v1/events/1/rosters') {
      if (opts.rosterErrorStatus) {
        return fulfillJson(route, { detail: 'roster error' }, opts.rosterErrorStatus)
      }
      return fulfillJson(route, [roster])
    }

    const seatMatch = path.match(/^\/api\/v1\/events\/1\/stands\/11\/seats\/(\d+)\/(\d+)\/viewer$/)
    if (method === 'GET' && seatMatch) {
      const rowIndex = Number(seatMatch[1])
      const colIndex = Number(seatMatch[2])
      const rowLabel = rowIndex === 0 ? 'A' : 'B'
      const seatLabel = String(colIndex + 1)
      const isBlocked = rowIndex === 0 && colIndex === 2
      if (isBlocked) {
        return fulfillJson(route, {
          ...seat,
          row_index: rowIndex,
          col_index: colIndex,
          row_label: rowLabel,
          seat_label: seatLabel,
          student: null,
          palettes: [],
          stunts: [],
          is_blocked: true,
        })
      }
      const isSecondSeat = rowIndex === 1 && colIndex === 1
      const includeUnpublished = url.searchParams.get('include_unpublished') === 'true'
      const baseStunts = isSecondSeat
        ? [
            { id: 101, code: '01', title: 'เปิดตัว', notes: 'ยกค้าง 8 จังหวะ', side: 'A', plate: plate(2) },
            { id: 102, code: '02', title: 'โลโก้โรงเรียน', notes: null, side: 'B', plate: plate(1) },
          ]
        : seat.stunts
      return fulfillJson(route, {
        ...seat,
        row_index: rowIndex,
        col_index: colIndex,
        row_label: rowLabel,
        seat_label: seatLabel,
        student: isSecondSeat
          ? { student_code: '10002', student_name: 'นางสาว ทดสอบ' }
          : seat.student,
        stunts:
          includeUnpublished && extraStunts.length > 0
            ? [
                ...baseStunts,
                ...(opts.draftStunt ? [{ id: 103, code: 'D1', title: 'ฉากร่างทดสอบ', notes: null, side: 'B', plate: plate(1) }] : []),
                ...(opts.readyStunt ? [{ id: 104, code: 'R1', title: 'ฉากพร้อมเผยแพร่', notes: null, side: 'B', plate: plate(1) }] : []),
              ]
            : baseStunts,
        is_blocked: false,
      })
    }

    return fulfillJson(route, { detail: `not mocked: ${method} ${path}` }, 404)
  })
}
