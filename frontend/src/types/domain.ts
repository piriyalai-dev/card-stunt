// 📦 ชนิดข้อมูลโดเมน — ตรงกับ backend `models/*_schemas.py`
//
// ⚠️ ตัวเลข `grid_*` มาจาก backend เป็น **จำนวนช่องจริง** (cols × sub_cols) ไม่ใช่จำนวนที่นั่ง
//    ⇒ อย่าเอาไปใช้แทน rows/cols ของ stand โดยตรง

export type EventStatus = 'draft' | 'active' | 'archived'
export type StuntStatus = 'draft' | 'ready' | 'published'
export type Side = 'A' | 'B'
export type FieldState = 'legacy' | 'unknown' | 'open' | 'closed'

export interface EventOut {
  id: number
  slug: string
  name: string
  description: string | null
  event_date: string | null
  status: EventStatus
  version: number
  published_version: number
  public_access_enabled: boolean
  watermark_enabled: boolean
  viewer_locked: boolean
  viewer_access_start: string | null
  viewer_access_end: string | null
  palette_a_id: number | null
  palette_b_id: number | null
  live_stunt_id: number | null
  live_is_active: boolean
  created_at: string
  updated_at: string
}

export interface PublishReviewScene {
  id: number
  code: string
  title: string
  side: Side
  status: StuntStatus
  stand_id: number
  stand_name: string | null
  preview_url: string | null
  queue_number: number | null
}

export type PublishReviewDiffKind =
  | 'scene_added' | 'scene_removed' | 'scene_changed' | 'scene_reordered'
  | 'queue_changed' | 'stands_changed' | 'palettes_changed' | 'settings_changed'

export interface PublishReviewDifference {
  kind: PublishReviewDiffKind
  stunt_id: number | null
  code: string | null
  title: string | null
}

export interface PublishReview extends Pick<EventOut,
  'name' | 'published_version' | 'public_access_enabled' | 'viewer_locked' |
  'viewer_access_start' | 'viewer_access_end'
> {
  event_id: number
  as_of: string
  projected_version: number | null
  live_viewer_locked: boolean
  field_state?: FieldState
  queue_source: 'library' | 'existing'
  queue_count: number
  invalid_queue_count: number
  palettes: { side: Side; name: string | null; color_count: number }[]
  scenes: PublishReviewScene[]
  snapshot_digest: string
  review_revision: string
  baseline_release_id: string | null
  comparison_available: boolean
  differences: PublishReviewDifference[]
}

export interface PublishReleaseBody {
  request_id: string
  expected_review_revision: string
}

export interface PublishReleaseResult {
  release_id: string
  event_id: number
  published_version: number
  content_hash: string
  published_at: string
}

export interface EventCreate {
  name: string
  slug?: string | null
  description?: string | null
  event_date?: string | null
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
  clear_access_window?: boolean
  palette_a_id?: number | null
  palette_b_id?: number | null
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
  owner_name?: string | null
  created_by?: number | null
  created_by_name?: string | null
  updated_by?: number | null
  updated_by_name?: string | null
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
  has_grid?: boolean
  preview_url?: string | null
  real_photo_count?: number
  created_at: string
  updated_at: string
}

export interface RealPhotoOut {
  id: number
  stunt_id: number
  event_id: number
  caption: string | null
  image_url: string
  thumbnail_url: string | null
  uploaded_by: number | null
  uploaded_by_name: string | null
  created_at: string
}

export interface StuntCreate {
  code?: string | null
  title: string
  owner_name?: string | null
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
  owner_name?: string | null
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

export type ExportFormat = 'pdf' | 'csv' | 'zip' | 'sheet' | 'scene_pdf'
export type PdfColorMode = 'color' | 'monochrome'
export type ExportStatus = 'queued' | 'running' | 'done' | 'failed'

export interface ExportJob {
  id: number
  event_id: number
  stand_id: number | null
  format: ExportFormat
  scope: 'event' | 'stand'
  status: ExportStatus
  pdf_color_mode?: PdfColorMode
  file_path: string | null
  error: string | null
  requested_by: number | null
  /** ID ฉากตามลำดับที่พิมพ์ */
  sheet_stunt_ids?: number[] | null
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
  viewer_locked?: boolean
  live_seq?: number
  stunt_ids: number[]
  field_state?: string
  run?: string | null
  dispatch?: string | null
  run_revision?: number | null
  release?: string | null
  ordinal?: number | null
  next?: number | null
  replayed?: boolean
}

export interface LiveQueueItem {
  stunt_id: number
  position: number
  code: string
  title: string
  side: Side
  status: StuntStatus
}

export interface FieldGuardStatus {
  event_id: number
  field_state: FieldState
  field_revision: number
  field_release_id: string | null
  field_queue_revision: number
  published_version: number
  content_editable: boolean
}

/** GET /events/{id}/field/snapshot + SSE `snapshot`/`ready.summary` — ยอด D/R/U ของการส่ง */
export interface FieldSnapshot {
  event_id: number
  state: 'legacy' | 'unknown' | 'open' | 'closed'
  run: string | null
  dispatch: string | null
  ordinal: number | null
  run_revision: number | null
  release: string | null
  collect: boolean | null
  required: number | null
  ready: number | null
  unready: number | null
  cases: number | null
  rev: number
  as_of: string
}

/** หนึ่งที่นั่งในผัง 3 ชั้น (ไม่มีชื่อ/รหัส — projection สำหรับผู้คุม/ทีมเดิน) */
export interface FieldSeat {
  stand_id: number
  row: number
  col: number
  required: boolean
  ready: boolean
  exception: string | null
  has_issue: boolean
}

/** GET /events/{id}/field/map — per-seat projection สำหรับผังแสตน */
export interface FieldSeatMap {
  event_id: number
  state: 'legacy' | 'unknown' | 'open' | 'closed'
  dispatch: string | null
  ordinal: number | null
  collect: boolean | null
  seats: FieldSeat[]
  as_of: string
}

/** GET /events/{id}/field/runs/current — สถานะรอบสนามสำหรับผู้คุม (conductor) */
export interface FieldRunState {
  event_id: number
  state: 'legacy' | 'unknown' | 'open' | 'closed'
  revision: number
  run_id: string | null
  conductor_id: number | null
  release_id: string | null
  queue_revision: number
  published_version: number
  collect: boolean
  help_enabled: boolean
}

/** รายการ field grant (admin) */
export interface FieldGrant {
  id: number
  user_id: number
  scope: string
  stand_id: number | null
  zone_name: string | null
  expires_at: string | null
  created_at: string | null
  username: string | null
  display_name: string | null
  stand_name: string | null
}

export type DispatchSkipReason =
  | 'draft' | 'unpublished' | 'deleted' | 'stand_missing' | 'unavailable'

export interface EffectiveQueueItem {
  position: number
  queue_number: number | null
  stunt_id: number
  code: string | null
  title: string | null
  side: Side | null
  status: StuntStatus | null
  dispatchable: boolean
  skip_reason: DispatchSkipReason | null
}

export interface EffectiveQueue {
  event_id: number
  current_stunt_id: number | null
  current_queue_number: number | null
  total: number
  published_version: number
  live_is_active: boolean
  live_seq: number
  items: EffectiveQueueItem[]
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

// ── Positions / roster (Pixel data management) ─────────────────────

export interface PositionOut {
  id: number
  name: string
  system_key: string | null
  is_system: boolean
  color: string | null
  sort_order: number
  note: string | null
  created_at: string
  updated_at: string
  member_count?: number
}

export interface PositionCreate {
  name: string
  color?: string | null
  sort_order?: number
  note?: string | null
}

export type PositionUpdate = Partial<PositionCreate>

export interface PositionMemberOut {
  pirivoice_user_id: number | null
  student_code: string | null
  student_name: string
  nickname: string | null
  classroom: string | null
  note: string | null
  seat_label: string | null
}

export interface PositionStateAssignment {
  pirivoice_user_id: number
  position_id: number
}

export interface PositionStateSeated {
  pirivoice_user_id: number | null
  student_code: string | null
  seat_label: string | null
  classroom: string | null
}

export interface PositionStateOut {
  assignments: PositionStateAssignment[]
  seated: PositionStateSeated[]
}

export interface PirivoiceRosterStudent {
  pirivoice_user_id: number | null
  has_account: boolean
  student_id: string | null
  student_no: number | null
  prefix: string | null
  first_name: string | null
  last_name: string | null
  full_name: string | null
  nickname: string | null
  room_code: string | null
  level: string | null
  class_role: string | null
}

export interface PirivoiceRosterRoom {
  room_code: string
  room_name: string | null
  level: string | null
  room_number: number | null
  students: PirivoiceRosterStudent[]
}

export interface PirivoiceGrade {
  level: string
  rooms: PirivoiceRosterRoom[]
}

export interface PositionSwapResult {
  event_id: number
  seat_label: string | null
  seated_user_id: number
  reserve_user_id: number
}

// ── Shirt sizes (ชุดไซส์ + ไซส์รายคนราย event) ─────────────────────

export interface ShirtSizeOut {
  id: number
  set_id: number
  label: string
  size_value: string | null
  sort_order: number
  note: string | null
  created_at: string
  updated_at: string
}

export interface ShirtSizeSetOut {
  id: number
  name: string
  note: string | null
  sort_order: number
  sizes: ShirtSizeOut[]
  event_count: number
  size_count: number
  created_at: string
  updated_at: string
}

export interface ShirtSizeSetCreate {
  name: string
  note?: string | null
  sort_order?: number
}

export type ShirtSizeSetUpdate = Partial<ShirtSizeSetCreate>

export interface ShirtSizeCreate {
  label: string
  size_value?: string | null
  sort_order?: number
  note?: string | null
}

export type ShirtSizeUpdate = Partial<ShirtSizeCreate>

export interface ShirtSizeEntry {
  pirivoice_user_id: number | null
  student_code: string | null
  student_name: string
  classroom: string | null
  size_id: number
}

export interface EventShirtSizeState {
  set: ShirtSizeSetOut | null
  entries: ShirtSizeEntry[]
}

export interface ShirtSizeCount {
  size_id: number
  count: number
}

export interface ShirtSizeRoomSummary {
  room_code: string
  counts: ShirtSizeCount[]
  unspecified: number
  total: number
}

export interface ShirtSizeSummary {
  level: string
  set: ShirtSizeSetOut | null
  sizes: ShirtSizeOut[]
  totals: {
    counts: ShirtSizeCount[]
    unspecified: number
    total: number
  }
  rooms: ShirtSizeRoomSummary[]
}

export interface StudentShirtSizeUpdate {
  pirivoice_user_id?: number | null
  student_code?: string | null
  student_name: string
  classroom?: string | null
  size_id: number | null
}

export interface BadgeExportRequest {
  level: string
  room_codes?: string[]
  position_ids?: number[]
}
