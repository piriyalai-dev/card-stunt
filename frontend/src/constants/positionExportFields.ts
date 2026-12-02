import type { PositionOut } from '@/types/domain'

export interface ExportField {
  id: string
  label: string
}

export interface ExportCategory {
  id: string
  name: string
  icon: string
  fields: ExportField[]
}

const STUDENT_FIELDS: ExportField[] = [
  { id: 'student_no', label: 'เลขที่' },
  { id: 'student_id', label: 'รหัสนักเรียน' },
  { id: 'full_name', label: 'ชื่อ-นามสกุล' },
  { id: 'nickname', label: 'ชื่อเล่น' },
  { id: 'room_code', label: 'ห้อง' },
  { id: 'level', label: 'ระดับชั้น' },
]

const SEAT_FIELDS: ExportField[] = [
  { id: 'is_seated', label: 'ขึ้นนั่ง (✓/—)' },
  { id: 'seat_label', label: 'ขึ้นนั่ง (เลขที่นั่ง)' },
]

/** หมวด + คอลัมน์สำหรับฟอร์ม export (1 คอลัมน์ต่อตำแหน่ง dynamic) */
export function buildPositionExportCategories(positions: PositionOut[]): ExportCategory[] {
  const positionFields: ExportField[] = [
    { id: 'positions_summary', label: 'รวมตำแหน่ง/ฝ่าย (ข้อความ)' },
    ...positions
      .filter((p) => p.system_key !== 'seated')
      .map((p) => ({ id: `pos:${p.id}`, label: p.name })),
  ]

  return [
    { id: 'student', name: 'ข้อมูลนักเรียน', icon: 'bi-person-badge-fill', fields: STUDENT_FIELDS },
    { id: 'seat', name: 'การขึ้นนั่ง', icon: 'bi-person-check-fill', fields: SEAT_FIELDS },
    { id: 'positions', name: 'ตำแหน่ง/ฝ่าย', icon: 'bi-tags-fill', fields: positionFields },
  ]
}

/** ค่าเริ่มต้น: ข้อมูลหลัก + เลขที่นั่ง + ขึ้นนั่ง + ตำแหน่งรวม */
export const DEFAULT_EXPORT_FIELD_IDS = [
  'student_no',
  'full_name',
  'nickname',
  'seat_label',
  'is_seated',
  'positions_summary',
]
