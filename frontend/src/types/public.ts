// 🌐 ชนิดข้อมูลฝั่ง viewer — ตรงกับ backend `services/viewer_service.py`
// (ไม่ใช้ `types/domain.ts` เพราะ endpoint viewer ส่งเฉพาะ subset ที่ปลอดภัย — ไม่มี id ภายในอื่น)

export interface PublicColor {
  /** id ของ palette_colors — `plate` ของเพลทเก็บค่านี้ ⇒ viewer ต้องใช้ resolve สี */
  id: number
  code: string
  name_th: string
  hex: string
  text_color: string
}

export interface PublicPalette {
  id: number
  name: string
  colors: PublicColor[]
}

export type Plate = Array<Array<number | null>> | null

export interface PublicSeatStunt {
  id: number
  code: string
  title: string
  notes: string | null
  side: 'A' | 'B'
  plate: Plate
}

export interface PublicSeat {
  slug: string
  name: string
  event_date: string | null
  published_version: number
  stand_id: number
  row_index: number
  col_index: number
  row_label: string
  seat_label: string
  student: { student_code: string | null; student_name: string } | null
  watermark?: WatermarkInfo
  palettes: PublicPalette[]
  stunts: PublicSeatStunt[]
  /** มีเฉพาะผู้แทนชั่วคราวที่กำลังปฏิบัติหน้าที่แทนที่นั่งนี้ */
  substitution?: PublicSeatSubstitution
}

export interface PublicSeatSubstitution {
  active: boolean
  status: 'waiting' | 'confirmed'
  coverage_id: string
  round_id: number
  period_key: string
  label: string
}

export interface PublicVersion {
  published_version: number
  updated_at: string
}

/** event ที่ student มีชื่อใน roster (GET /viewer/my-events) */
export interface MyEvent {
  slug: string
  name: string
  event_date: string | null
  row_label: string
  seat_label: string
  /** งานเปิดให้ผู้ชมแล้วหรือยัง (published + public access) — false = รอผู้ดูแลเผยแพร่ */
  is_open: boolean
  /** เจ้าของที่นั่ง (ไม่ระบุ = เจ้าของเดิม), สำรอง, หรือผู้แทน */
  role?: 'owner' | 'reserve'
  /** ผลการจัดสำรอง: waiting = รอสตาฟจัดที่นั่ง, assigned = ได้รับมอบหมายแล้ว */
  reserve_status?: 'waiting' | 'assigned'
  /** เจ้าของที่นั่งถูกพักสิทธิ์ชั่วคราวเพราะมีผู้แทนปฏิบัติหน้าที่อยู่ */
  substituted?: boolean
}

/** payload ของ SSE live (viewer) — ตัด stunt_ids/event_id/slug (ล็อกดาวน์) */
export interface LiveState {
  current_stunt_id: number | null
  current_index: number | null
  total: number
  published_version: number
  is_active: boolean
  viewer_locked?: boolean
  /** revision ของ authoritative live state (optional เพื่อรองรับ backend เก่า) */
  live_seq?: number
  /** pilot field context (optional — มีเฉพาะงานที่เปิดcontrolled field) */
  run?: string | null
  dispatch?: string | null
  run_revision?: number | null
  release?: string | null
  ordinal?: number | null
  next?: number | null
}

/** GET /viewer/events/{slug}/field/self — สถานะยืนยันของสมาชิกคนนั้น */
export type HelpCaseCategory = 'lost' | 'torn' | 'no_page' | 'mismatch' | 'other' | 'no_access'
export type HelpCaseStatus = 'waiting' | 'claimed' | 'resolved' | 'cancelled'

/** เรื่องช่วยเหลือของสมาชิก (ย่อ — จาก field/self.cases และ GET field/issues) */
export interface HelpCase {
  case: string
  status: HelpCaseStatus
  revision: number
  category: HelpCaseCategory
  assignee: number | null
  opened_at: string | null
  ended_at: string | null
}

export interface FieldSelf {
  enabled: boolean
  field_state: 'legacy' | 'unknown' | 'open' | 'closed'
  closed: boolean
  run: string | null
  dispatch: string | null
  ordinal: number | null
  run_revision: number | null
  release: string | null
  assignment: string | null
  seat: { stand_id: number; row: number; col: number } | null
  ready: boolean
  revision: number
  collect: boolean
  help_enabled: boolean
  cases: HelpCase[]
  as_of: string
}

export interface OwnChangedPayload {
  dispatch: string | null
  assignment: string | null
  ready: boolean | null
  revision: number | null
  release: string | null
  ordinal: number | null
  /** เรื่องช่วยเหลือเปลี่ยน — client ควร refetch field/self */
  case?: string
  issue_revision?: number
}

export interface FieldReadyResult {
  ready: boolean
  revision: number
  dispatch: string
}

/** ลายน้ำไดนามิก (Phase 5.1) — client เติมเวลาปัจจุบันของเครื่องผู้ชมเอง */
export interface WatermarkInfo {
  enabled: boolean
  seat_label?: string
  student_code?: string | null
  student_name?: string | null
}

/** meta ย่อที่ CueList/FocusMode ใช้โชว์หัว (มาจาก my-seat) */
export interface ViewerMeta {
  name: string
  published_version: number
}

/** ผลจาก admin seat viewer (/events/{id}/stands/{sid}/seats/{r}/{c}/viewer) */
export interface AdminSeatView extends PublicSeat {
  is_blocked: boolean
}

