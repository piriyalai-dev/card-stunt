// 📦 ชนิดข้อมูลโดเมน — ตรงกับ backend `models/*_schemas.py`
//
// ⚠️ ตัวเลข `grid_*` มาจาก backend เป็น **จำนวนช่องจริง** (cols × sub_cols) ไม่ใช่จำนวนที่นั่ง
//    ⇒ อย่าเอาไปใช้แทน rows/cols ของ stand โดยตรง

export type EventStatus = 'draft' | 'active' | 'archived'
export type StuntStatus = 'draft' | 'ready' | 'published'
export type Side = 'A' | 'B'
export type ProjectMode = 'card_stunt' | 'cheering_stand'
export type HouseRole = 'head' | 'designer' | 'staff' | 'student'

export interface EventOut {
  id: number
  slug: string
  name: string
  description: string | null
  event_date: string | null
  status: EventStatus
  project_mode: ProjectMode
  house_id: number | null
  version: number
  published_version: number
  public_access_enabled: boolean
  watermark_enabled: boolean
  viewer_locked: boolean
  viewer_access_start: string | null
  viewer_access_end: string | null
  showcase_enabled: boolean
  palette_a_id: number | null
  palette_b_id: number | null
  live_stunt_id: number | null
  live_is_active: boolean
  created_at: string
  updated_at: string
}

export interface EventCreate {
  name: string
  slug?: string | null
  description?: string | null
  event_date?: string | null
  project_mode?: ProjectMode
  house_id?: number | null
}

export interface EventUpdate {
  name?: string
  slug?: string
  description?: string | null
  event_date?: string | null
  status?: EventStatus
  public_access_enabled?: boolean
  watermark_enabled?: boolean
  viewer_locked?: boolean
  viewer_access_start?: string | null
  viewer_access_end?: string | null
  showcase_enabled?: boolean
  clear_access_window?: boolean
  palette_a_id?: number | null
  palette_b_id?: number | null
  project_mode?: ProjectMode
  house_id?: number | null
}

export interface House {
  id: number
  slug: string
  name: string
  color_hex: string | null
  created_at: string
  updated_at: string
}

export interface HouseMember {
  house_id: number
  user_id: number
  role: HouseRole
  username: string | null
  display_name: string | null
  student_code: string | null
}

// ── Cheering: sections (ใบเพลง) ────────────────────────────────────
export type SectionKind = 'grid_timeline' | 'choreography' | 'transition'
export type SectionStatus = 'draft' | 'staff' | 'published'
export type SlotMode = 'single' | 'dual'

export interface SectionOut {
  id: number
  event_id: number
  stand_id: number
  order_index: number
  kind: SectionKind
  code: string
  title: string
  status: SectionStatus
  bpm: number
  default_beats: number
  time_signature: string
  slot_mode: SlotMode
  audio_path: string | null
  notes: string | null
  created_at: string
  updated_at: string
}

export interface SectionCreate {
  code: string
  title: string
  kind?: SectionKind
  stand_id?: number | null
  order_index?: number
  bpm?: number
  default_beats?: number
  time_signature?: string
  slot_mode?: SlotMode
  notes?: string | null
}

export interface SectionUpdate {
  code?: string
  title?: string
  kind?: SectionKind
  order_index?: number
  status?: SectionStatus
  bpm?: number
  default_beats?: number
  time_signature?: string
  slot_mode?: SlotMode
  audio_path?: string | null
  notes?: string | null
}

// ── Cheering: props (คลังอุปกรณ์) ──────────────────────────────────
export type PropKind = 'glove' | 'pompom' | 'placard' | 'flag' | 'hand' | 'other'

export interface Prop {
  id: number
  event_id: number
  name: string
  short: string | null
  color_hex: string | null
  icon: string | null
  kind: PropKind
  is_default: boolean
  order_index: number
  created_at: string
  updated_at: string
}

export interface PropCreate {
  name: string
  short?: string | null
  color_hex?: string | null
  icon?: string | null
  kind?: PropKind
  is_default?: boolean
  order_index?: number
}

export type PropUpdate = Partial<PropCreate>

// ── Cheering: actions (คลังท่าทาง) ─────────────────────────────────
export interface Action {
  id: number
  event_id: number
  name: string
  icon: string | null
  description: string | null
  order_index: number
  created_at: string
  updated_at: string
}

export interface ActionCreate {
  name: string
  icon?: string | null
  description?: string | null
  order_index?: number
}

export type ActionUpdate = Partial<ActionCreate>

// ── Cheering: timeline (frames + tracks/clips + lyrics) ───────────
export interface Frame {
  id: number
  section_id: number
  order_index: number
  code: string | null
  name: string | null
  cue: string | null
  insight: string | null
  beats: number | null
  lyric_line: number | null
  lyric_highlight: string | null
  grid_data: Array<number | null> | null
  grid_l: Array<number | null> | null
  grid_r: Array<number | null> | null
  notes: string | null
  created_at: string
  updated_at: string
}

export interface FrameCreate {
  code?: string | null
  name?: string | null
  cue?: string | null
  insight?: string | null
  beats?: number | null
  lyric_line?: number | null
  lyric_highlight?: string | null
  order_index?: number
  grid_data?: Array<number | null> | null
  grid_l?: Array<number | null> | null
  grid_r?: Array<number | null> | null
  notes?: string | null
}

export type FrameUpdate = Partial<FrameCreate>

export interface ActionTrack {
  id: number
  section_id: number
  name: string
  order_index: number
}

export type ClipTargetType = 'global' | 'zone' | 'individual'

export interface ActionClip {
  id: number
  track_id: number
  action_id: number
  target_type: ClipTargetType
  target: Record<string, unknown>
  start_ms: number
  duration_ms: number
}

export interface ActionClipCreate {
  action_id: number
  target_type?: ClipTargetType
  target?: Record<string, unknown>
  start_ms?: number
  duration_ms?: number
}

export type ActionClipUpdate = Partial<ActionClipCreate>

export type LyricKind = 'lyric' | 'count' | 'drum_cue'

export interface LyricClip {
  id: number
  section_id: number
  text: string
  kind: LyricKind
  start_ms: number
  duration_ms: number
  order_index: number
}

// ── Cheering: analytics (วิเคราะห์ & โลจิสติกส์) ────────────────────
export interface PropInventoryItem {
  id: number
  name: string
  color_hex: string | null
  total_uses: number
  max_simultaneous: number
  suggested_order: number
}

export interface SeatComplexity {
  stand_id: number
  row: number
  col: number
  label: string
  changes: number
}

export interface ImpossibleSwap {
  stand_id: number
  row: number
  col: number
  label: string
  from: number[]
  to: number[]
  duration_ms: number
}

export interface SeatPacking {
  stand_id: number
  row: number
  col: number
  label: string
  props: number[]
}

export interface CheeringLiveState {
  mode: 'cheering'
  section_id: number | null
  frame_index: number
  is_active: boolean
  published_version: number
}

export interface EventAnalytics {
  event_id: number
  event_name: string
  props: PropInventoryItem[]
  seat_complexity: SeatComplexity[]
  impossible_swaps: ImpossibleSwap[]
  seat_packing: SeatPacking[]
  readiness: { total_seats: number; assigned: number; percent: number }
}

export type RowDirection = 'bottom_to_top' | 'top_to_bottom'
export type ColDirection = 'left_to_right' | 'right_to_left'
export type LabelStyle = 'numeric' | 'alpha'

export interface SeatCell {
  row: number
  col: number
}

export interface StandZone {
  name: string
  cells: SeatCell[]
}

export interface StandOut {
  id: number
  event_id: number
  name: string
  rows: number
  cols: number
  sub_rows: number
  sub_cols: number
  seat_aspect_ratio: number
  row_direction: RowDirection
  col_direction: ColDirection
  row_label_style: LabelStyle
  col_label_style: LabelStyle
  row_label_prefix: string
  col_label_prefix: string
  blocked_seats: Array<{ row: number; col: number }>
  zones: StandZone[]
  grid_width: number
  grid_height: number
  created_at: string
  updated_at: string
}

export interface StandCreate {
  name: string
  rows: number
  cols: number
  sub_rows?: number
  sub_cols?: number
  seat_aspect_ratio?: number
  row_direction?: RowDirection
  col_direction?: ColDirection
  row_label_style?: LabelStyle
  col_label_style?: LabelStyle
  row_label_prefix?: string
  col_label_prefix?: string
  blocked_seats?: Array<{ row: number; col: number }>
  zones?: StandZone[]
}

export type StandUpdate = Partial<
  Pick<
    StandCreate,
    | 'name'
    | 'seat_aspect_ratio'
    | 'row_direction'
    | 'col_direction'
    | 'row_label_style'
    | 'col_label_style'
    | 'row_label_prefix'
    | 'col_label_prefix'
  >
>

export interface StandResize {
  rows: number
  cols: number
  sub_rows?: number
  sub_cols?: number
  allow_crop?: boolean
}

export interface ColorOut {
  id: number
  code: string
  name_th: string
  hex: string
  text_color: string
  order_index: number
}

export interface ColorCreate {
  code: string
  name_th: string
  hex: string
  text_color?: string
  order_index?: number
}

export interface ColorUpdate {
  code?: string
  name_th?: string
  hex?: string
  text_color?: string
  order_index?: number
}

export interface PaletteOut {
  id: number
  event_id: number | null
  name: string
  description: string | null
  is_default: boolean
  colors: ColorOut[]
  created_at: string
  updated_at: string
}

export interface PaletteCreate {
  name: string
  description?: string | null
  is_default?: boolean
  colors?: ColorCreate[]
}

export interface StuntOut {
  id: number
  event_id: number
  stand_id: number
  side: Side
  code: string
  title: string
  section: string | null
  notes: string | null
  order_index: number
  status: StuntStatus
  is_main: boolean
  grid_width: number
  grid_height: number
  reference_image_path: string | null
  reference_transform: Record<string, unknown> | null
  thumbnail_path: string | null
  created_at: string
  updated_at: string
}

export interface StuntCreate {
  code: string
  title: string
  section?: string | null
  notes?: string | null
  order_index?: number
  stand_id?: number | null
  side?: Side
  is_main?: boolean
}

export interface StuntUpdate {
  code?: string
  title?: string
  section?: string | null
  notes?: string | null
  order_index?: number
  status?: StuntStatus
  side?: Side
  is_main?: boolean
  reference_transform?: Record<string, unknown> | null
}

export interface StuntGrid {
  grid_width: number
  grid_height: number
  grid_data: Array<number | null>
}

export interface RevisionOut {
  id: number
  revision_no: number
  grid_width: number
  grid_height: number
  note: string | null
  created_by: number | null
  created_at: string
}

export interface StuntStats {
  total_cells: number
  filled: number
  color_counts: Record<string, number>
}

// ── Roster / Export (Phase 5 — staff) ─────────────────────────────

export interface RosterOut {
  id: number
  event_id: number
  stand_id: number
  row_index: number
  col_index: number
  row_label: string | null
  seat_label: string | null
  student_code: string | null
  student_name: string
  pirivoice_user_id: number | null
  classroom: string | null
  note: string | null
  created_at: string
  updated_at: string
}

export type ExportFormat = 'pdf' | 'csv' | 'zip' | 'sheet'
export type ExportStatus = 'queued' | 'running' | 'done' | 'failed'

export interface ExportJob {
  id: number
  event_id: number
  stand_id: number | null
  format: ExportFormat
  scope: 'event' | 'stand'
  status: ExportStatus
  file_path: string | null
  error: string | null
  requested_by: number | null
  created_at: string
  completed_at: string | null
}

export interface LiveAdminState {
  event_id: number
  slug: string
  current_stunt_id: number | null
  current_index: number | null
  total: number
  published_version: number
  is_active: boolean
  stunt_ids: number[]
}

export interface LiveQueueItem {
  stunt_id: number
  position: number
  code: string
  title: string
  side: Side
  status: StuntStatus
}

// ── User management (admin — MANAGE_USERS) ────────────────────────

export type UserRole = 'admin' | 'designer' | 'staff'

export interface UserOut {
  id: number
  username: string
  display_name: string | null
  role: UserRole
  is_admin: boolean
  permissions: string[]
  must_change_password: boolean
  pirivoice_user_id: number | null
}

export interface UserCreate {
  pirivoice_user_id: number
  role?: UserRole
}

export interface UserUpdate {
  display_name?: string | null
  role?: UserRole
}

/** ผลลัพธ์ search proxy ไป PIRIvoice (GET /pirivoice-users/search) */
export interface PirivoiceUserSearchItem {
  pirivoice_user_id: number
  username: string
  student_id?: string | null
  full_name?: string | null
  nickname?: string | null
  classroom?: string | null
  account_type?: string
  class_role?: string | null
  title_position?: string | null
}

// ── Audit log (admin — VIEW_AUDIT_LOG) ────────────────────────────

export interface AuditLogOut {
  id: number
  trace_id: string | null
  user_id: number | null
  actor_identifier: string
  client_source: string
  service_name: string
  action: string
  entity_type: string | null
  entity_id: string | null
  status: string
  error_detail: string | null
  old_values: unknown
  new_values: unknown
  endpoint_or_command: string | null
  ip_address: string | null
  user_agent: string | null
  execution_time_ms: number | null
  created_at: string
}

export interface AuditLogPage {
  items: AuditLogOut[]
  next_cursor: string | null
  has_more: boolean
}

export interface AuditLogOptions {
  actions: string[]
  statuses: string[]
  entity_types: string[]
  service_names: string[]
}
