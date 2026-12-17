import { blockedKeys, labelStyleOf, seatLabels } from '@/lib/geometry'
import type { RosterOut, StandOut } from '@/types/domain'

export interface SeatCoordinateResolution {
  rowIndex: number
  colIndex: number
  rowLabel: string
  colLabel: string
  code: string
}

export interface SeatSearchHit {
  standId: number
  standName: string
  rowIndex: number
  colIndex: number
  rowLabel: string
  colLabel: string
  seatCode: string
  isBlocked: boolean
  roster: RosterOut | null
}

/**
 * เงื่อนไขเดียวที่ยอมให้ตัดศูนย์นำหน้าในรหัสหลัก (A01 -> A1):
 * ต้องเป็นแกน alpha × numeric และไม่มี prefix ทั้งสองแกน
 */
export function canStripLeadingZero(stand: Pick<
  StandOut,
  'row_label_style' | 'col_label_style' | 'row_label_prefix' | 'col_label_prefix'
>): boolean {
  return (
    stand.row_label_style === 'alpha'
    && stand.col_label_style === 'numeric'
    && !stand.row_label_prefix
    && !stand.col_label_prefix
  )
}

function normalizeLeadingZero(queryUpper: string, stand: StandOut): string | null {
  if (!canStripLeadingZero(stand)) return null
  const match = /^([A-Z]+)0+(\d+)$/.exec(queryUpper)
  if (!match) return null
  const normalized = `${match[1]}${match[2]}`
  return normalized === queryUpper ? null : normalized
}

/**
 * แปลงรหัสที่นั่ง (เช่น E17 หรือ A01 -> A1) เป็นพิกัด 0-based
 * แปลงเลขนำหน้าศูนย์เฉพาะเมื่อแกนเป็น alpha × numeric, ไม่มี prefix และระบุพิกัดได้เพียงช่องเดียว
 */
export function resolveSeatCoordinate(
  rawQuery: string,
  stand: StandOut,
): SeatCoordinateResolution | null {
  const q = rawQuery.trim().toUpperCase().replace(/\s+/g, '')
  if (!q || stand.rows <= 0 || stand.cols <= 0) return null

  const style = labelStyleOf(stand)
  const exactMatches: SeatCoordinateResolution[] = []

  for (let r = 0; r < stand.rows; r += 1) {
    for (let c = 0; c < stand.cols; c += 1) {
      const { row: rowLabel, col: colLabel } = seatLabels(r, c, style)
      const code = `${rowLabel}${colLabel}`.toUpperCase()
      if (code === q) {
        exactMatches.push({ rowIndex: r, colIndex: c, rowLabel, colLabel, code: `${rowLabel}${colLabel}` })
      }
    }
  }
  if (exactMatches.length === 1) return exactMatches[0]!
  if (exactMatches.length > 1) return null

  const normalized = normalizeLeadingZero(q, stand)
  if (normalized === null) return null

  const normMatches: SeatCoordinateResolution[] = []
  for (let r = 0; r < stand.rows; r += 1) {
    for (let c = 0; c < stand.cols; c += 1) {
      const { row: rowLabel, col: colLabel } = seatLabels(r, c, style)
      const code = `${rowLabel}${colLabel}`.toUpperCase()
      if (code === normalized) {
        normMatches.push({ rowIndex: r, colIndex: c, rowLabel, colLabel, code: `${rowLabel}${colLabel}` })
      }
    }
  }
  return normMatches.length === 1 ? normMatches[0]! : null
}

/**
 * ค้นหาที่นั่งและรายชื่อในแสตน รองรับทั้งพิกัดว่าง ช่องปิด และรายชื่อนักเรียน
 */
export function searchStandSeats(
  rawQuery: string,
  stands: ReadonlyArray<StandOut>,
  rosters: ReadonlyArray<RosterOut>,
  limit = 16,
): SeatSearchHit[] {
  const q = rawQuery.trim()
  if (!q) return []

  const qLower = q.toLowerCase()
  const qUpper = q.toUpperCase().replace(/\s+/g, '')

  const rosterByKey = new Map<string, RosterOut>()
  for (const r of rosters) {
    rosterByKey.set(`${r.stand_id}:${r.row_index}:${r.col_index}`, r)
  }

  const hits: SeatSearchHit[] = []
  const seen = new Set<string>()

  const pushHit = (
    stand: StandOut,
    rowIndex: number,
    colIndex: number,
    rowLabel: string,
    colLabel: string,
    blocked: ReadonlySet<string>,
  ) => {
    const key = `${stand.id}:${rowIndex}:${colIndex}`
    if (seen.has(key)) return
    seen.add(key)
    hits.push({
      standId: stand.id,
      standName: stand.name,
      rowIndex,
      colIndex,
      rowLabel,
      colLabel,
      seatCode: `${rowLabel}${colLabel}`,
      isBlocked: blocked.has(`${rowIndex},${colIndex}`),
      roster: rosterByKey.get(key) ?? null,
    })
  }

  // 1) พิกัดตรงเป๊ะมาก่อน (แม้ยังไม่มีชื่อคนนั่ง)
  for (const stand of stands) {
    const blocked = blockedKeys(stand.blocked_seats)
    const exact = resolveSeatCoordinate(q, stand)
    if (exact) {
      pushHit(stand, exact.rowIndex, exact.colIndex, exact.rowLabel, exact.colLabel, blocked)
    }
  }

  // 2) รายชื่อ/รหัส/หมายเหตุใน roster
  for (const r of rosters) {
    if (hits.length >= limit) break
    const stand = stands.find((s) => s.id === r.stand_id)
    if (!stand) continue
    const blocked = blockedKeys(stand.blocked_seats)
    const rowLabel = r.row_label ?? seatLabels(r.row_index, r.col_index, labelStyleOf(stand)).row
    const colLabel = r.seat_label ?? seatLabels(r.row_index, r.col_index, labelStyleOf(stand)).col
    const seatKey = `${rowLabel}${colLabel}`.toUpperCase()
    const strippedQuery = normalizeLeadingZero(qUpper, stand)
    const matchesRoster =
      seatKey.includes(qUpper)
      // A01 -> A1 ต้องตรงพิกัดเดียวกับ resolved coordinate ไม่ใช่ substring (กัน A10..A19)
      || (strippedQuery !== null && seatKey === strippedQuery)
      || [r.student_name, r.student_code, r.note]
        .filter(Boolean)
        .some((v) => String(v).toLowerCase().includes(qLower))
    if (matchesRoster) {
      pushHit(stand, r.row_index, r.col_index, rowLabel, colLabel, blocked)
    }
  }

  // 3) พิกัดบางส่วน (เช่น พิมพ์ "17" หรือ "E") รวมถึงที่นั่งว่าง
  for (const stand of stands) {
    if (hits.length >= limit) break
    const blocked = blockedKeys(stand.blocked_seats)
    const style = labelStyleOf(stand)
    for (let r = 0; r < stand.rows && hits.length < limit; r += 1) {
      for (let c = 0; c < stand.cols && hits.length < limit; c += 1) {
        const { row: rowLabel, col: colLabel } = seatLabels(r, c, style)
        const codeUpper = `${rowLabel}${colLabel}`.toUpperCase()
        if (
          rowLabel.toUpperCase() === qUpper
          || colLabel.toUpperCase() === qUpper
          || codeUpper.includes(qUpper)
        ) {
          pushHit(stand, r, c, rowLabel, colLabel, blocked)
        }
      }
    }
  }

  return hits.slice(0, limit)
}
