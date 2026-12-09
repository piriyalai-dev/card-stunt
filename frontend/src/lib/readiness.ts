import type {
  ReadinessCueState,
  ReadinessSeat,
  ReadinessSeatState,
  ReadinessStand,
} from '@/types/presence'

export function seatKey(row: number, col: number): string {
  return `${row},${col}`
}

/** map สถานะสำหรับ SeatMapEditor (ช่องที่ไม่มีใน map = ว่าง) */
export function standStatusMap(stand: ReadinessStand): Record<string, ReadinessSeatState> {
  return Object.fromEntries(
    stand.seats.map((seat) => [seatKey(seat.row_index, seat.col_index), seat.state]),
  )
}

export function standCueMap(stand: ReadinessStand): Record<string, ReadinessCueState> {
  return Object.fromEntries(
    stand.seats.map((seat) => [seatKey(seat.row_index, seat.col_index), seat.cue.state]),
  )
}

export function findSeat(
  stand: ReadinessStand | null,
  row: number | null,
  col: number | null,
): ReadinessSeat | null {
  if (!stand || row === null || col === null) return null
  return (
    stand.seats.find((seat) => seat.row_index === row && seat.col_index === col) ?? null
  )
}

/**
 * `received_not_applied` ที่ actually เป็น manual (เคยแสดงฉากอื่น) —
 * ใช้ข้อความแยกไม่ให้ admin อ่านว่า "ยังไม่ได้รับ"
 */
export function isManualCue(seat: ReadinessSeat, liveSeq: number): boolean {
  return (
    seat.cue.state === 'received_not_applied'
    && !seat.cue.live_displayed
    && seat.cue.applied_seq >= liveSeq
  )
}

export function formatAgeMs(ageMs: number | null): string {
  if (ageMs === null || !Number.isFinite(ageMs) || ageMs < 0) return '—'
  if (ageMs < 1000) return 'เมื่อสักครู่'
  const seconds = Math.floor(ageMs / 1000)
  if (seconds < 60) return `${seconds} วิที่แล้ว`
  const minutes = Math.floor(seconds / 60)
  if (minutes < 60) return `${minutes} นาทีที่แล้ว`
  const hours = Math.floor(minutes / 60)
  return `${hours} ชั่วโมงที่แล้ว`
}

/** ผู้ใช้เห็นเมนู readiness ได้ถ้ามีสิทธิ์ใดสิทธิ์หนึ่ง (admin ผ่าน hasPermission อยู่แล้ว) */
export function canSeeReadiness(has: (permission: string) => boolean): boolean {
  return has('CONTROL_LIVE') || has('VIEW_ROSTERS')
}
