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

const POSITION_FIELDS: ExportField[] = [
  { id: 'positions_summary', label: 'ตำแหน่ง/ฝ่าย' },
]

const SHIRT_FIELDS: ExportField[] = [
  { id: 'shirt_size', label: 'ไซส์เสื้อ' },
]

const SEAT_FIELDS: ExportField[] = [
  { id: 'seat_label', label: 'เลขที่นั่ง' },
]

/** หมวด + คอลัมน์สำหรับฟอร์ม export (ตำแหน่งรวมเป็นข้อความเดียว ไม่มีคอลัมน์ ✓ ต่อตำแหน่ง) */
export function buildPositionExportCategories(): ExportCategory[] {
  return [
    { id: 'student', name: 'ข้อมูลนักเรียน', icon: 'bi-person-badge-fill', fields: STUDENT_FIELDS },
    { id: 'positions', name: 'ตำแหน่ง/ฝ่าย', icon: 'bi-tags-fill', fields: POSITION_FIELDS },
    { id: 'shirt', name: 'ไซส์เสื้อ', icon: 'bi-rulers', fields: SHIRT_FIELDS },
    { id: 'seat', name: 'ที่นั่ง', icon: 'bi-person-check-fill', fields: SEAT_FIELDS },
  ]
}

/** ค่าเริ่มต้น: ข้อมูลหลัก + ตำแหน่ง/ฝ่าย + เลขที่นั่ง (เลขที่นั่งอยู่หลังตำแหน่ง) */
export const DEFAULT_EXPORT_FIELD_IDS = [
  'student_no',
  'full_name',
  'nickname',
  'shirt_size',
  'positions_summary',
  'seat_label',
]
