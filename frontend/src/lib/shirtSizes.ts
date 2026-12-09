/** Pure helpers — merge ไซส์เสื้อกับรายชื่อ PIRIvoice (ใช้ได้ทั้งหน้าและเทสต์) */
import type {
  PirivoiceRosterStudent,
  ShirtSizeEntry,
  ShirtSizeOut,
} from '@/types/domain'

export interface ShirtSizeIndex {
  byUser: Map<number, number>
  byCode: Map<string, number>
}

export function buildShirtSizeIndex(entries: ShirtSizeEntry[]): ShirtSizeIndex {
  const byUser = new Map<number, number>()
  const byCode = new Map<string, number>()
  for (const entry of entries) {
    if (entry.pirivoice_user_id !== null) {
      byUser.set(entry.pirivoice_user_id, entry.size_id)
    }
    if (entry.student_code) {
      byCode.set(String(entry.student_code), entry.size_id)
    }
  }
  return { byUser, byCode }
}

/** ไซส์ของนักเรียน — ใช้ user id ก่อน fallback student_id/student_code */
export function resolveShirtSize(
  student: PirivoiceRosterStudent,
  index: ShirtSizeIndex,
): number | null {
  if (student.pirivoice_user_id !== null) {
    const byUser = index.byUser.get(student.pirivoice_user_id)
    if (byUser !== undefined) return byUser
  }
  if (student.student_id) {
    const byCode = index.byCode.get(String(student.student_id))
    if (byCode !== undefined) return byCode
  }
  return null
}

/** ตัวกรอง 'เฉพาะคนที่ขึ้นแสตน' — มีผลแค่การแสดงผล/กรอก */
export function matchesSeatedFilter(
  seatLabel: string | null,
  onlyOnStand: boolean,
): boolean {
  return !onlyOnStand || seatLabel !== null
}

/** จำนวนนักเรียนที่กรอกไซส์แล้ว (ใช้แสดงความคืบหน้าในห้อง) */
export function countFilledSizes(
  students: PirivoiceRosterStudent[],
  index: ShirtSizeIndex,
): number {
  let count = 0
  for (const student of students) {
    if (resolveShirtSize(student, index) !== null) count += 1
  }
  return count
}

/** 'M (38)' หรือ 'M' — ใช้ทั้ง dropdown, ตารางสรุป และ Excel */
export function formatSizeLabel(
  size: Pick<ShirtSizeOut, 'label' | 'size_value'>,
): string {
  return size.size_value ? `${size.label} (${size.size_value})` : size.label
}
