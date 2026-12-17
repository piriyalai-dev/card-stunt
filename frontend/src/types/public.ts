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

