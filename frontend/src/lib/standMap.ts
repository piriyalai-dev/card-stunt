import { blockedKeys, seatLabels } from '@/lib/geometry'
import type { ColDirection, LabelStyle, RowDirection } from '@/types/domain'
import type { AttendanceMember } from '@/types/attendance'
import type { ReadinessSeatState } from '@/types/presence'

export interface StandMapGeometry {
  id?: number
  name: string
  rows: number
  cols: number
  row_direction: RowDirection
  col_direction: ColDirection
  row_label_style: LabelStyle
  col_label_style: LabelStyle
  row_label_prefix: string
  col_label_prefix: string
  blocked_seats: Array<{ row: number; col: number }>
}

export type StandCellVisualState =
  | 'healthy'
  | 'degraded'
  | 'unreachable'
  | 'unknown'
  | 'empty'
  | 'blocked'

export interface StandMapCellData {
  state: StandCellVisualState
  statusText: string
  studentName?: string
  studentCode?: string | null
  alert?: boolean
  badge?: string
  /** เช่น 'มีปัญหา' / 'รอตรวจสอบ' ใช้ในข้อความเข้าถึงและรายการ */
  note?: string
}

export interface StandColGroup {
  index: number
  label: string
  colIndices: number[]
  firstColIndex: number
}

export interface StandLegendItem {
  state: StandCellVisualState
  label: string
  symbol?: string
}

export function visualToLogical(
  vRow: number,
  vCol: number,
  stand: Pick<StandMapGeometry, 'rows' | 'cols' | 'row_direction' | 'col_direction'>,
): { row: number; col: number } {
  const row = stand.row_direction === 'bottom_to_top' ? stand.rows - 1 - vRow : vRow
  const col = stand.col_direction === 'left_to_right' ? vCol : stand.cols - 1 - vCol
  return { row, col }
}

export function formatSeatCode(
  row: number,
  col: number,
  stand: Pick<
    StandMapGeometry,
    'row_label_style' | 'col_label_style' | 'row_label_prefix' | 'col_label_prefix'
  >,
): { rowLabel: string; colLabel: string; code: string } {
  const { row: rowLabel, col: colLabel } = seatLabels(row, col, {
    rowStyle: stand.row_label_style,
    colStyle: stand.col_label_style,
    rowPrefix: stand.row_label_prefix,
    colPrefix: stand.col_label_prefix,
  })
  return { rowLabel, colLabel, code: `${rowLabel}${colLabel}` }
}

export function buildVisualCols(
  stand: Pick<
    StandMapGeometry,
    'cols' | 'col_direction' | 'row_label_style' | 'col_label_style' | 'row_label_prefix' | 'col_label_prefix'
  >,
): Array<{ vCol: number; colIndex: number; label: string }> {
  const out: Array<{ vCol: number; colIndex: number; label: string }> = []
  for (let vCol = 0; vCol < stand.cols; vCol += 1) {
    const colIndex = stand.col_direction === 'left_to_right' ? vCol : stand.cols - 1 - vCol
    const { colLabel } = formatSeatCode(0, colIndex, stand)
    out.push({ vCol, colIndex, label: colLabel })
  }
  return out
}

/**
 * แบ่งหลักเป็นกลุ่มขนาดเหมาะสมกับการแตะ (เช่น 1–11, 12–22, 23–33 สำหรับ 33 หลัก)
 */
export function buildColGroups(
  stand: Pick<
    StandMapGeometry,
    'cols' | 'col_direction' | 'row_label_style' | 'col_label_style' | 'row_label_prefix' | 'col_label_prefix'
  >,
): StandColGroup[] {
  const visualCols = buildVisualCols(stand)
  if (visualCols.length === 0) return []

  const groupCount = visualCols.length <= 6 ? 1 : visualCols.length <= 16 ? 2 : 3
  const chunkSize = Math.ceil(visualCols.length / groupCount)
  const groups: StandColGroup[] = []

  for (let i = 0; i < visualCols.length; i += chunkSize) {
    const slice = visualCols.slice(i, i + chunkSize)
    const first = slice[0]!
    const last = slice[slice.length - 1]!
    groups.push({
      index: groups.length,
      label: first.colIndex === last.colIndex ? first.label : `${first.label}–${last.label}`,
      colIndices: slice.map((c) => c.colIndex),
      firstColIndex: first.colIndex,
    })
  }
  return groups
}

/**
 * เลือกตำแหน่งเลขแกนหลักที่แสดงใต้กริดภาพรวมไม่ให้ตัวเลขเบียดหรือตัดบรรทัด
 */
export function buildOverviewTicks(
  stand: Pick<
    StandMapGeometry,
    'cols' | 'col_direction' | 'row_label_style' | 'col_label_style' | 'row_label_prefix' | 'col_label_prefix'
  >,
): Array<{ vCol: number; colIndex: number; label: string; show: boolean }> {
  const visualCols = buildVisualCols(stand)
  const n = visualCols.length
  if (n === 0) return []

  const shown = new Set<number>()
  if (n <= 9) {
    for (let i = 0; i < n; i += 1) shown.add(i)
  } else if (n === 33) {
    for (const idx of [0, 5, 10, 16, 22, 27, 32]) shown.add(idx)
  } else {
    shown.add(0)
    shown.add(n - 1)
    const slots = 6
    const minGap = Math.max(2, Math.floor(n / slots))
    for (let pos = minGap; pos < n - 1; pos += minGap) {
      if (n - 1 - pos >= Math.max(2, Math.floor(minGap / 2))) {
        shown.add(pos)
      }
    }
  }

  return visualCols.map((c) => ({
    ...c,
    show: shown.has(c.vCol),
  }))
}

export function describeStandOrientation(stand: StandMapGeometry): string {
  if (stand.rows <= 0 || stand.cols <= 0) return 'มองจากสนาม'
  const bottomRow = visualToLogical(stand.rows - 1, 0, stand).row
  const topRow = visualToLogical(0, 0, stand).row
  const leftCol = visualToLogical(0, 0, stand).col

  const bottomLabel = formatSeatCode(bottomRow, 0, stand).rowLabel
  const topLabel = formatSeatCode(topRow, 0, stand).rowLabel
  const leftColLabel = formatSeatCode(0, leftCol, stand).colLabel

  const rowDesc =
    stand.row_direction === 'bottom_to_top'
      ? `${bottomLabel} ล่าง`
      : `${topLabel} บน`
  const colDesc = `${leftColLabel} ซ้าย`
  return `มองจากสนาม · ${rowDesc} · ${colDesc}`
}

export function buildBlockedSet(
  blocked: ReadonlyArray<{ row: number; col: number }>,
): Set<string> {
  return blockedKeys(blocked)
}

export interface AttendanceSnapshotSummary {
  total: number
  present: number
  missing: number
  abnormalInPresent: number
}

/**
 * คำนวณยอดรอบเช็กชื่อจาก snapshot และสถานะของสมาชิกเท่านั้น
 * ใช้ได้ทั้งรอบปิดแล้ว (snapshot ล้วน) และรอบที่เปิดอยู่ (นับเข้าจาก first_seen_at)
 */
export function summarizeAttendanceSnapshot(
  members: ReadonlyArray<AttendanceMember>,
  statesByRoster: ReadonlyMap<number, ReadinessSeatState>,
): AttendanceSnapshotSummary {
  let present = 0
  let abnormalInPresent = 0
  for (const member of members) {
    if (!member.first_seen_at) continue
    present += 1
    const state = statesByRoster.get(member.roster_id)
    if (state === 'degraded' || state === 'unreachable') {
      abnormalInPresent += 1
    }
  }
  return {
    total: members.length,
    present,
    missing: members.length - present,
    abnormalInPresent,
  }
}
