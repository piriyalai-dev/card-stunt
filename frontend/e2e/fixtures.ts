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
  opts: { conflictOnFirstAssign?: boolean; colsCount?: number; occupiedSeat?: { row: number; col: number } } = {},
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
  const searchItem = {
    pirivoice_user_id: 3001,
    username: 'pv_3001',
    student_id: '3001',
    full_name: 'เด็ก หนึ่ง',
    classroom: 'ม.6/1',
  }

  let firstAssign = true
  let assignedSeat: { row: number; col: number } | null = opts.occupiedSeat
    ? { ...opts.occupiedSeat }
    : null

  const seatAt = (row: number, col: number) => {
    const roster =
      assignedSeat && assignedSeat.row === row && assignedSeat.col === col
        ? { id: 1, pirivoice_user_id: 3001, student_code: '3001', student_name: 'เด็ก หนึ่ง', classroom: 'ม.6/1', note: null }
        : null
    return {
      row_index: row,
      seat_label: `${row === 0 ? 'A' : 'B'}${col + 1}`,
      is_blocked: row === 0 && col === 2,
      roster,
    }
  }
  const colSeats = (col: number) => [seatAt(1, col), seatAt(0, col)] // bottom_to_top: บน → ล่าง

  await page.route('**/api/v1/**', async (route) => {
    const request = route.request()
    const url = new URL(request.url())
    const path = url.pathname
    const method = request.method()

    if (method === 'POST' && path === '/api/v1/auth/refresh') return fulfillJson(route, { access_token: 'e2e-token', user: authUser })
    if (method === 'GET' && path === '/api/v1/auth/me') return fulfillJson(route, authUser)
    if (method === 'GET' && path === '/api/v1/events') return fulfillJson(route, [eventAdmin])
    if (method === 'GET' && path === '/api/v1/events/1') return fulfillJson(route, eventAdmin)
    if (method === 'GET' && path === '/api/v1/events/1/stands') {
      return fulfillJson(route, [{ ...standAdmin, cols: colsCount }])
    }
    if (method === 'GET' && path === '/api/v1/events/1/rosters') {
      if (!assignedSeat) return fulfillJson(route, [])
      return fulfillJson(route, [{
        ...roster,
        id: 1,
        row_index: assignedSeat.row,
        col_index: assignedSeat.col,
        row_label: assignedSeat.row === 0 ? 'A' : 'B',
        seat_label: String(assignedSeat.col + 1),
        student_code: '3001',
        student_name: 'เด็ก หนึ่ง',
      }])
    }
    if (path.endsWith('/cols-summary')) return fulfillJson(route, colsSummary)
    const colMatch = path.match(/\/cols\/(\d+)$/)
    if (colMatch) return fulfillJson(route, colSeats(Number(colMatch[1])))
    if (method === 'GET' && path === '/api/v1/pirivoice-users/search') return fulfillJson(route, { items: [searchItem] })
    if (method === 'PUT' && path.includes('/seats/')) {
      const seg = path.split('/')
      const col = Number(seg[seg.length - 1])
      const row = Number(seg[seg.length - 2])
      if (firstAssign && opts.conflictOnFirstAssign) {
        firstAssign = false
        return fulfillJson(route, {
          detail: {
            code: 'STUDENT_ALREADY_ASSIGNED',
            conflict_seat: { stand_id: 11, row_index: 1, col_index: 0, row_label: 'B', seat_label: '1' },
          },
        }, 409)
      }
      assignedSeat = { row, col }
      return fulfillJson(route, {
        row_index: row,
        col_index: col,
        stand_id: 11,
        roster: { id: 1, pirivoice_user_id: 3001, student_code: '3001', student_name: 'เด็ก หนึ่ง', classroom: 'ม.6/1', note: null },
      })
    }
    if (method === 'DELETE' && path.includes('/seats/')) {
      assignedSeat = null
      return fulfillJson(route, { status: 'ok' })
    }
    return fulfillJson(route, { detail: `not mocked: ${method} ${path}` }, 404)
  })
}

/** Admin Seat Viewer — mock events/stands + /seats/{row}/{col}/viewer */
export async function mockAdminSeatViewerApi(
  page: Page,
  opts: { draftStunt?: boolean; rosterErrorStatus?: number } = {},
): Promise<void> {
  const draftStunt = {
    ...stuntsAdmin[1]!,
    id: 103,
    code: 'D1',
    title: 'ฉากร่างทดสอบ',
    status: 'draft' as const,
    side: 'B' as const,
  }
  const stuntsList = opts.draftStunt ? [...stuntsAdmin, draftStunt] : stuntsAdmin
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
    if (method === 'GET' && path === '/api/v1/events/1/stunts') return fulfillJson(route, stuntsList)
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
          opts.draftStunt && includeUnpublished
            ? [...baseStunts, { id: 103, code: 'D1', title: 'ฉากร่างทดสอบ', notes: null, side: 'B', plate: plate(1) }]
            : baseStunts,
        is_blocked: false,
      })
    }

    return fulfillJson(route, { detail: `not mocked: ${method} ${path}` }, 404)
  })
}
