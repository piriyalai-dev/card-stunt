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

// ── cheering: คิวเฉพาะที่นั่ง (GET /viewer/events/{slug}/my-cues) ──────

export interface MyCueProp {
  id: number
  name: string
  short: string | null
  color_hex: string | null
}

export interface MyCueFrame {
  code: string | null
  name: string | null
  cue: string | null
  beats: number
  start_ms: number
  duration_ms: number
  /** slot_mode=single */
  prop?: number | null
  /** slot_mode=dual — mirror เป็นมุมนักเรียนแล้ว (left/right ของเด็ก) */
  prop_student_left?: number | null
  prop_student_right?: number | null
  /** เพื่อนที่นั่งติดกัน (ซ้าย/ขวา) — prop id หรือ null */
  neighbor_left?: number | null
  neighbor_right?: number | null
  actions: string[]
  lyrics: string[]
}

export interface MyCueSection {
  id: number
  code: string
  title: string
  kind: 'grid_timeline' | 'choreography' | 'transition'
  slot_mode: 'single' | 'dual'
  bpm: number
  default_beats: number
  frames: MyCueFrame[]
  props_used: MyCueProp[]
}

export interface MyCues {
  slug: string
  name: string
  published_version: number
  row_index: number
  col_index: number
  row_label: string
  seat_label: string
  student: { student_code: string | null; student_name: string } | null
  watermark?: WatermarkInfo
  sections: MyCueSection[]
}

// ── showcase (GET /viewer/events/{slug}/showcase) ────────────────────

export interface ShowcaseProp {
  id: number
  name: string
  short: string | null
  color_hex: string | null
  icon: string | null
  kind: string
  order_index: number
}

export interface ShowcaseFrame {
  id: number
  name: string | null
  code: string | null
  cue: string | null
  beats: number
  start_ms: number
  duration_ms: number
  grid_data: (number | null)[] | null
  grid_l: (number | null)[] | null
  grid_r: (number | null)[] | null
  lyric_line: string | null
  lyric_highlight: string | null
}

export interface ShowcaseSection {
  id: number
  code: string
  title: string
  kind: 'grid_timeline' | 'choreography' | 'transition'
  bpm: number
  default_beats: number
  slot_mode: 'single' | 'dual'
  rows: number
  cols: number
  frames: ShowcaseFrame[]
  lyrics: { id: number; text: string; kind: string; start_ms: number; duration_ms: number }[]
}

export interface Showcase {
  slug: string
  name: string
  event_date: string | null
  published_version: number
  watermark: { enabled: boolean }
  props: ShowcaseProp[]
  sections: ShowcaseSection[]
}
