/** Pure helpers — merge สถานะตำแหน่ง/ที่นั่งกับรายชื่อ PIRIvoice (ใช้ได้ทั้งหน้าและเทสต์) */
import type {
  PirivoiceRosterStudent,
  PositionOut,
  PositionStateAssignment,
  PositionStateSeated,
} from '@/types/domain'

export interface SeatedIndex {
  byUser: Map<number, string>
  byCode: Map<string, string>
}

export function buildAssignmentIndex(
  assignments: PositionStateAssignment[],
): Map<number, Set<number>> {
  const index = new Map<number, Set<number>>()
  for (const a of assignments) {
    const set = index.get(a.pirivoice_user_id) ?? new Set<number>()
    set.add(a.position_id)
    index.set(a.pirivoice_user_id, set)
  }
  return index
}

export function buildSeatedIndex(seated: PositionStateSeated[]): SeatedIndex {
  const byUser = new Map<number, string>()
  const byCode = new Map<string, string>()
  for (const s of seated) {
    const label = s.seat_label || '✓'
    if (s.pirivoice_user_id !== null) byUser.set(s.pirivoice_user_id, label)
    if (s.student_code) byCode.set(String(s.student_code), label)
  }
  return { byUser, byCode }
}

/** เลขที่นั่งของนักเรียน — ใช้ user id ก่อน fallback student_code (รองรับ import เดิม) */
export function resolveSeat(
  student: PirivoiceRosterStudent,
  index: SeatedIndex,
): string | null {
  if (student.pirivoice_user_id !== null) {
    const byUser = index.byUser.get(student.pirivoice_user_id)
    if (byUser) return byUser
  }
  if (student.student_id) {
    return index.byCode.get(String(student.student_id)) ?? null
  }
  return null
}

export function positionsForStudent(
  index: Map<number, Set<number>>,
  userId: number | null,
): Set<number> {
  if (userId === null) return new Set<number>()
  return index.get(userId) ?? new Set<number>()
}

export function togglePosition(
  current: number[],
  positionId: number,
  checked: boolean,
): number[] {
  const set = new Set(current)
  if (checked) set.add(positionId)
  else set.delete(positionId)
  return [...set].sort((a, b) => a - b)
}

export function positionNames(ids: Iterable<number>, positions: PositionOut[]): string[] {
  const wanted = new Set(ids)
  return positions.filter((p) => wanted.has(p.id)).map((p) => p.name)
}

/** ใช้กับ export form — label ของ field id (รวม dynamic pos:{id}) */
export function fieldLabel(
  id: string,
  categories: { fields: { id: string; label: string }[] }[],
): string {
  for (const category of categories) {
    const match = category.fields.find((f) => f.id === id)
    if (match) return match.label
  }
  return id
}
