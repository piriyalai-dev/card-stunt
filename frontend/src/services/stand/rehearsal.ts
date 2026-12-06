import type { StandLayout } from '@/types/stand'
import type {
  CompiledIssue,
  CompiledTimeline,
  TimelineSourceDoc,
  TimelineUpgradeBlocker,
} from '@/lib/stand/timelineCompiler'
import { seatLabels } from '@/lib/geometry'
import api from '@/services/stand/api'

export type Hand = 'ซ้าย' | 'ขวา' | 'สองมือ'
export type ItemKind = 'หน้าเดียว' | 'สองหน้า' | 'เปิดปิด'
export type SignalKind = 'คำร้อง' | 'นับ' | 'กลอง' | 'กลองเปลี่ยนเพลง'
export type SongKind = 'grid_timeline' | 'choreography' | 'transition'
export type LiveMode = 'manual' | 'hold' | 'auto'
export type TimingMode = 'integer_beat_v1' | 'legacy'

export interface Move {
  visible?: boolean
  appearance?: string
  retrigger?: boolean
  hand: string
  action: string
  item: string
  state: string
}

export interface Cue {
  movement_confirmed?: boolean
  signal: string
  kind: string
  beats: number
  line: number | null
  highlight: string
  moves: Record<string, Move[]>
  targets: Record<string, string>
}

export interface Sheet {
  title: string
  bpm: number
  meter: string
  lyrics: string[]
  cues: Cue[]
}

export interface KitItem {
  kind: string
  states: Record<string, string>
}

export interface Kit {
  items: Record<string, KitItem>
  seats: Record<string, { item: string; hand: string }[]>
}

export interface DashboardSong {
  id: number
  title: string
  version: number
  overview_enabled: boolean
  published: boolean
  has_unpublished_changes?: boolean
  show_code?: string | null
  bpm?: number
  meter?: string
  count_in_beats?: number
  kind?: SongKind
  order_index?: number
  release_id?: string | null
  is_timeline_persisted?: boolean
  updated_at?: string | null
}

export interface DashboardRosterItem {
  id?: number
  fullname: string
  nickname?: string | null
  student_code: string | null
  row_index: number
  col_index: number
}

export interface DashboardZone {
  id: number
  name: string
  cells: { row: number; col: number }[]
  color_hex: string | null
}

export interface Dashboard {
  version: number
  equipment_version?: number
  zones_version?: number
  patterns_version?: number
  equipment: Kit
  songs: DashboardSong[]
  roster: DashboardRosterItem[]
  zones?: DashboardZone[]
}

export interface SeatEquipmentSummary {
  item: string
  hand: string
  kind: string
  states: Record<string, string>
}

export interface SongResponse {
  id?: number
  sheet: Sheet
  version: number
  issues: string[]
  frames: Record<string, string>[]
  suggestions?: Record<string, Move[]>[]
  equipment_version?: number
  zones_version?: number
  layout_updated_at?: string
  show_code?: string | null
  kind?: SongKind
  subtitle?: string | null
  notes?: string | null
  default_beats?: number
  count_in_beats?: number
  is_timeline_persisted?: boolean
  timeline?: TimelineSourceDoc | null
  compiled?: CompiledTimeline | null
  timeline_upgrade_blocker?: TimelineUpgradeBlocker | null
}

export interface PublishResponse {
  published: boolean
  release_id?: string | null
  warnings?: CompiledIssue[]
}

export interface PublishDependencyRevisions {
  equipment_version?: number
  zones_version?: number
  layout_updated_at?: string
}

export interface SongMetaPatch {
  version: number
  title?: string | null
  show_code?: string | null
  kind?: SongKind | null
  subtitle?: string | null
  notes?: string | null
  bpm?: number | null
  meter?: string | null
  default_beats?: number | null
  count_in_beats?: number | null
  lyrics?: string[] | null
  lyric_line_map?: Record<number, number | null> | null
  clear_orphan_line_refs?: boolean
}

export interface SongMetaResponse {
  id: number
  version: number
  title: string
  show_code?: string | null
  kind: SongKind
  subtitle?: string | null
  notes?: string | null
  bpm: number
  meter: string
  default_beats: number
  count_in_beats: number
  lyrics: string[]
  is_timeline_persisted: boolean
  updated_at?: string | null
}

export interface SongTrashItem {
  id: number
  show_code?: string | null
  title: string
  version: number
  deleted_at: string
  deleted_by?: number | null
}

export interface SongDeleteResponse {
  deleted: boolean
  id: number
  version: number
}

export interface SongRestoreResponse {
  restored: boolean
  id: number
  version: number
  status: string
}

export interface SwapHistoryMove {
  roster_member_id: number
  fullname: string
  nickname?: string | null
  student_code?: string | null
  to_row: number
  to_col: number
  to_seat: string
}

export interface SwapHistoryItem {
  batch_id: number
  reason?: string | null
  actor_user_id?: number | null
  actor_name?: string | null
  created_at: string
  moves: SwapHistoryMove[]
}

export interface SwapHistoryPage {
  items: SwapHistoryItem[]
  next_cursor: number | null
}

export interface SavedPattern {
  id: string
  name: string
  category: string
  moves: Record<string, Move[]>
  targets: Record<string, string>
  created_at: string
}

export interface PatternsResponse {
  patterns: SavedPattern[]
  patterns_version: number
}

export interface DeletedSongCollision {
  song_id?: number
  title?: string
  show_code?: string | null
}

export interface GreenImportResult {
  songs: number
  new_songs: number
  cues: number
  seats: number
  deleted_song_exists?: DeletedSongCollision[]
}

export interface LyricEditorRow {
  origLine: number | null
  text: string
}

export interface LyricLineMapResult {
  lyrics: string[]
  lyricLineMap: Record<number, number | null>
  removedOrigLines: number[]
}

export interface StudentCue {
  until: number | null
  signal: string
  kind: string
  line: number | null
  highlight: string
  beats: number
  moves: Move[]
  held: Move[]
}

export interface StudentReviewSheet {
  title: string
  bpm: number
  meter: string
  lyrics: string[]
  cues: StudentCue[]
  equipment?: SeatEquipmentSummary[]
  layout_id?: number
  my_seat_key?: string
  seat_label?: string | null
  release_id?: string | null
  count_in_beats?: number
  timing_mode?: TimingMode
}

export interface StudentReviewHome {
  name: string
  seats: Record<string, string>
  seat_keys?: Record<string, string>
  equipment?: Record<string, SeatEquipmentSummary[]>
  songs: { id: number; title: string; layout_id: number; overview_enabled: boolean; release_id?: string | null }[]
}

export interface StudentOverviewPayload extends Geometry {
  release_id?: string | null
  published_version?: number | null
  frames: Record<string, string>[]
  my_seat?: string
}

export interface PublishedLayoutMeta {
  rows: number
  cols: number
  row_direction: StandLayout['row_direction']
  col_direction: StandLayout['col_direction']
  row_label_style: StandLayout['row_label_style']
  col_label_style: StandLayout['col_label_style']
  row_label_prefix: string
  col_label_prefix: string
  blocked_seats?: Array<{ row: number; col: number }> | null
}

export interface PublishedReleaseSnapshot {
  layout_id: number
  song_id: number
  release_id: string
  published_version: number
  layout_meta: PublishedLayoutMeta
  count_in_beats: number
  timing_mode: TimingMode
  sheet: Sheet
  frames: Record<string, string>[]
}

export interface LiveState {
  layout_id: number
  is_active: boolean
  is_stale: boolean
  song_id: number | null
  release_id: string | null
  frame_index: number
  mode: LiveMode
  seq: number
  controller_id: number | null
  controller_name: string | null
  heartbeat_at: string | null
  updated_at: string | null
}

export interface LiveUpdatePayload {
  song_id: number | null
  expected_release_id: string | null
  frame_index: number
  is_active: boolean
  mode: LiveMode
  expected_seq: number
  takeover?: boolean
}

export interface LiveHeartbeatPayload {
  expected_seq: number
  expected_release_id: string
}

export interface LiveHeartbeatResponse {
  ok: boolean
  seq: number
  heartbeat_at: string
}

export interface StudentLivePollState {
  layout_id: number
  my_seat_key: string
  is_active: boolean
  is_stale: boolean
  song_id: number | null
  release_id: string | null
  frame_index: number
  seq: number
}

export interface StudentLivePollMap {
  layouts: Record<string, StudentLivePollState>
}

export interface RowSheetMember {
  id: number
  fullname: string
  nickname: string | null
  student_code: string | null
}

export interface RowSheetSeat {
  seat_key: string
  seat_label: string
  member: RowSheetMember | null
  equipment: SeatEquipmentSummary[]
}

export interface RowSheetRow {
  row_index: number
  row_label: string
  seats: RowSheetSeat[]
}

export interface RowSheetCue {
  index: number
  start_ms: number
  duration_ms: number
  beats: number
  kind: string
  signal: string
  line: number | null
  highlight: string
  row_summary: Record<string, string[]>
}

export interface RowSheetSong {
  song_id: number
  show_code: string | null
  title: string
  bpm: number
  meter: string
  count_in_beats: number
  release_id: string | null
  is_published: boolean
  layout_meta: PublishedLayoutMeta
  cues: RowSheetCue[]
}

export interface RowSheetResponse {
  layout_meta: PublishedLayoutMeta
  source: 'published' | 'draft'
  generated_at: string
  rows: RowSheetRow[]
  songs: RowSheetSong[]
}

export type Geometry = Pick<StandLayout, 'cols' | 'rows' | 'col_direction' | 'row_direction'>

export function keys(g: Geometry, reverse = false): string[] {
  return Array.from({ length: g.cols * g.rows }, (_, i) => {
    const r = Math.floor(i / g.cols)
    const c = i % g.cols
    return [
      g.row_direction === 'bottom_to_top' ? g.rows - 1 - r : r,
      (g.col_direction === 'left_to_right') !== reverse ? c : g.cols - 1 - c,
    ].join(',')
  })
}

export function rowIndices(g: Geometry): number[] {
  return Array.from({ length: g.rows }, (_, i) =>
    g.row_direction === 'bottom_to_top' ? g.rows - 1 - i : i,
  )
}

export function colIndices(g: Geometry, reverse = false): number[] {
  return Array.from({ length: g.cols }, (_, i) =>
    (g.col_direction === 'left_to_right') !== reverse ? i : g.cols - 1 - i,
  )
}

export function label(g: StandLayout, key: string): string {
  const [r, c] = key.split(',').map(Number)
  const l = seatLabels(r!, c!, {
    rowStyle: g.row_label_style,
    colStyle: g.col_label_style,
    rowPrefix: g.row_label_prefix,
    colPrefix: g.col_label_prefix,
  })
  return l.col + l.row
}

export function rowLabel(g: StandLayout, rowIndex: number): string {
  return seatLabels(rowIndex, 0, {
    rowStyle: g.row_label_style,
    colStyle: g.col_label_style,
    rowPrefix: g.row_label_prefix,
    colPrefix: g.col_label_prefix,
  }).row
}

export function colLabel(g: StandLayout, colIndex: number): string {
  return seatLabels(0, colIndex, {
    rowStyle: g.row_label_style,
    colStyle: g.col_label_style,
    rowPrefix: g.row_label_prefix,
    colPrefix: g.col_label_prefix,
  }).col
}

export const blankSheet = (): Sheet => ({ title: '', bpm: 120, meter: '4/4', lyrics: [], cues: [] })

export const blankCue = (): Cue => ({
  signal: '',
  kind: 'นับ',
  beats: 8,
  line: null,
  highlight: '',
  movement_confirmed: true,
  moves: {},
  targets: {},
})

export function describe(m: Move): string {
  return [m.action, 'มือ' + m.hand, m.item, m.state].filter(Boolean).join(' · ')
}

export function swatch(value?: string, reverse = false): Record<string, string> {
  if (!value) return {}
  const parts = value.split(' / ')
  if (!parts.every((v) => /^#[a-f0-9]{3,8}$/i.test(v))) return {}
  if (reverse) parts.reverse()
  return parts.length === 2
    ? { backgroundImage: 'linear-gradient(to right,' + parts[0] + ' 50%,' + parts[1] + ' 50%)' }
    : { backgroundColor: parts[0]! }
}

export interface HighlightSegment {
  text: string
  highlighted: boolean
}

/**
 * แยกคำร้องในบรรทัดเพื่อไฮไลต์คำสัญญาณ (รองรับ token ที่มี `#2` หรือ `|`)
 */
export function highlightLyricParts(line: string, highlight: string): HighlightSegment[] {
  if (!line) return []
  const raw = (highlight || '').trim()
  if (!raw) return [{ text: line, highlighted: false }]
  const tokens = raw
    .split('|')
    .map((t) => t.replace(/#\d+|#all/gi, '').trim())
    .filter(Boolean)
  if (!tokens.length) return [{ text: line, highlighted: false }]

  const escaped = tokens.map((t) => t.replace(/[.*+?^${}()|[\]\\]/g, '\\$&'))
  const regex = new RegExp(`(${escaped.join('|')})`, 'gi')
  const parts = line.split(regex).filter((p) => p.length > 0)
  const lowerTokens = new Set(tokens.map((t) => t.toLowerCase()))
  return parts.map((text) => ({
    text,
    highlighted: lowerTokens.has(text.toLowerCase()),
  }))
}

/**
 * ดึงพิกัดที่นั่งที่มีปัญหาในคิวที่กำหนด (1-based cueIndex) จากข้อความ issues
 */
export function extractIssueSeats(issues: string[], cueNumber: number): Set<string> {
  const result = new Set<string>()
  const prefix = `คิว ${cueNumber} ที่นั่ง `
  for (const issue of issues) {
    if (!issue.startsWith(prefix)) continue
    const rest = issue.slice(prefix.length)
    const match = rest.match(/^(\d+,\d+)/)
    if (match) result.add(match[1]!)
  }
  return result
}

/**
 * แปลงป้ายที่นั่ง (เช่น A1) เป็น key `row,col` ตามผังปัจจุบัน
 */
export function resolveSeatLabelToKey(layout: StandLayout, seatText: string): string | null {
  const target = seatText.trim().toUpperCase()
  if (!target) return null
  if (/^\d+,\d+$/.test(target)) return target
  for (let r = 0; r < layout.rows; r++) {
    for (let c = 0; c < layout.cols; c++) {
      const k = `${r},${c}`
      if (label(layout, k).toUpperCase() === target) return k
    }
  }
  return null
}

export interface ParsedRosterRow {
  code: string
  name: string
  nickname: string
  seat: string
}

/**
 * อ่านไฟล์ CSV รายชื่ออย่างง่าย (header: code/student_code, name/fullname, nickname, seat/position)
 */
export function parseRosterCsv(text: string, layout: StandLayout): ParsedRosterRow[] {
  const lines = text
    .replace(/^\ufeff/, '')
    .split(/\r?\n/)
    .map((l) => l.trim())
    .filter(Boolean)
  if (lines.length < 2) return []
  const headers = lines[0]!.split(',').map((h) => h.trim().toLowerCase())
  const idx = (names: string[]) => headers.findIndex((h) => names.includes(h))
  const codeIdx = idx(['code', 'student_code', 'รหัส', 'รหัสนักเรียน'])
  const nameIdx = idx(['name', 'fullname', 'ชื่อ', 'ชื่อ-สกุล'])
  const nickIdx = idx(['nickname', 'ชื่อเล่น'])
  const seatIdx = idx(['seat', 'position', 'ที่นั่ง', 'ตำแหน่ง'])
  if (codeIdx < 0 || nameIdx < 0 || seatIdx < 0) {
    throw new Error('CSV ต้องมีคอลัมน์ code, name, seat (เช่น A1)')
  }

  const out: ParsedRosterRow[] = []
  for (let i = 1; i < lines.length; i++) {
    const cols = lines[i]!.split(',').map((c) => c.trim().replace(/^"|"$/g, ''))
    const code = cols[codeIdx] || ''
    const name = cols[nameIdx] || ''
    const nickname = nickIdx >= 0 ? cols[nickIdx] || '' : ''
    const seatRaw = cols[seatIdx] || ''
    if (!code && !name && !seatRaw) continue
    const key = resolveSeatLabelToKey(layout, seatRaw)
    if (!key) throw new Error(`แถวที่ ${i + 1}: ไม่พบตำแหน่งที่นั่ง "${seatRaw}" ในผัง`)
    out.push({ code, name, nickname, seat: key })
  }
  return out
}

/**
 * สร้าง lyric_line_map (1-based) สำหรับ PATCH /songs/{song}/meta ตาม TIMELINE-SPEC §6 #5
 * - บรรทัดเดิมที่ยังอยู่ → แมปไปยังหมายเลขบรรทัดใหม่ (1-based)
 * - บรรทัดเดิมที่ถูกลบออก → แมปเป็น null และบันทึกลง removedOrigLines
 */
export function buildLyricLineMap(
  originalCount: number,
  rows: readonly LyricEditorRow[],
): LyricLineMapResult {
  const lyrics = rows.map((r) => r.text)
  const lyricLineMap: Record<number, number | null> = {}
  const survived = new Set<number>()

  for (let i = 0; i < rows.length; i += 1) {
    const orig = rows[i]!.origLine
    if (orig !== null && orig >= 1 && orig <= originalCount) {
      lyricLineMap[orig] = i + 1
      survived.add(orig)
    }
  }

  const removedOrigLines: number[] = []
  for (let orig = 1; orig <= originalCount; orig += 1) {
    if (!survived.has(orig)) {
      lyricLineMap[orig] = null
      removedOrigLines.push(orig)
    }
  }

  return { lyrics, lyricLineMap, removedOrigLines }
}

// ── API calls ──────────────────────────────────────────────────

export function fetchDashboard(layoutId: number): Promise<Dashboard> {
  return api.get<never, Dashboard>(`/layouts/${layoutId}/rehearsal`)
}

export function saveEquipment(
  layoutId: number,
  version: number,
  equipment: Kit,
): Promise<number> {
  return api.put<never, number>(`/layouts/${layoutId}/equipment`, { version, equipment })
}

export function fetchSong(layoutId: number, songId: number): Promise<SongResponse> {
  return api.get<never, SongResponse>(`/layouts/${layoutId}/songs/${songId}`)
}

export function saveSong(
  layoutId: number,
  songId: number,
  payload: {
    sheet: Sheet
    version: number
    creation_key?: string
    timeline?: TimelineSourceDoc | null
    count_in_beats?: number | null
  },
): Promise<SongResponse & { id: number }> {
  return api.put<never, SongResponse & { id: number }>(
    `/layouts/${layoutId}/songs/${songId}`,
    payload,
  )
}

export function patchSongMeta(
  layoutId: number,
  songId: number,
  payload: SongMetaPatch,
): Promise<SongMetaResponse> {
  return api.patch<never, SongMetaResponse>(`/layouts/${layoutId}/songs/${songId}/meta`, payload)
}

export function fetchTrashedSongs(layoutId: number): Promise<SongTrashItem[]> {
  return api.get<never, SongTrashItem[]>(`/layouts/${layoutId}/songs/trash`)
}

export function deleteSong(
  layoutId: number,
  songId: number,
  version: number,
): Promise<SongDeleteResponse> {
  return api.delete<never, SongDeleteResponse>(`/layouts/${layoutId}/songs/${songId}`, {
    params: { version },
  })
}

export function restoreSong(
  layoutId: number,
  songId: number,
  version: number,
): Promise<SongRestoreResponse> {
  return api.post<never, SongRestoreResponse>(`/layouts/${layoutId}/songs/${songId}/restore`, {
    version,
  })
}

export function publishSong(
  layoutId: number,
  songId: number,
  version: number,
  deps?: PublishDependencyRevisions,
): Promise<PublishResponse> {
  const params: Record<string, string | number> = { version }
  if (deps?.equipment_version !== undefined) params.equipment_version = deps.equipment_version
  if (deps?.zones_version !== undefined) params.zones_version = deps.zones_version
  if (deps?.layout_updated_at !== undefined) params.layout_updated_at = deps.layout_updated_at
  return api.post<never, PublishResponse>(`/layouts/${layoutId}/songs/${songId}/publish`, null, {
    params,
  })
}

export function setOverviewAccess(
  layoutId: number,
  songId: number,
  enabled: boolean,
): Promise<{ enabled: boolean }> {
  return api.put<never, { enabled: boolean }>(
    `/layouts/${layoutId}/songs/${songId}/overview`,
    null,
    { params: { enabled } },
  )
}

export function fetchSeatPreview(
  layoutId: number,
  songId: number,
  seat: string,
  source?: 'draft' | 'published',
): Promise<StudentReviewSheet> {
  const params: Record<string, string> = { seat }
  if (source) params.source = source
  return api.get<never, StudentReviewSheet>(
    `/layouts/${layoutId}/songs/${songId}/seat-preview`,
    { params },
  )
}

export function reorderSongs(
  layoutId: number,
  ids: number[],
  previous: number[],
): Promise<{ saved: boolean }> {
  return api.put<never, { saved: boolean }>(`/layouts/${layoutId}/song-order`, { ids, previous })
}

export function fetchPatterns(layoutId: number): Promise<PatternsResponse> {
  return api.get<never, PatternsResponse>(`/layouts/${layoutId}/patterns`)
}

export function savePatterns(
  layoutId: number,
  version: number,
  patterns: SavedPattern[],
): Promise<PatternsResponse> {
  return api.put<never, PatternsResponse>(`/layouts/${layoutId}/patterns`, {
    version,
    patterns,
  })
}

export function assignSeat(
  layoutId: number,
  payload: { code: string; name: string; seat: string },
): Promise<{ assigned: boolean }> {
  return api.put<never, { assigned: boolean }>(`/layouts/${layoutId}/assignment`, payload)
}

export function unassignSeat(layoutId: number, seat: string): Promise<{ unassigned: boolean }> {
  return api.delete<never, { unassigned: boolean }>(`/layouts/${layoutId}/assignment`, {
    params: { seat },
  })
}

export function swapSeats(
  layoutId: number,
  payload: { seat_a: string; seat_b: string; reason?: string },
): Promise<{ swapped: boolean; batch_id: number }> {
  return api.post<never, { swapped: boolean; batch_id: number }>(
    `/layouts/${layoutId}/swap-seats`,
    payload,
  )
}

export function fetchSwapHistory(
  layoutId: number,
  opts?: { limit?: number; cursor?: number },
): Promise<SwapHistoryPage> {
  const params: Record<string, number> = {}
  if (opts?.limit !== undefined) params.limit = opts.limit
  if (opts?.cursor !== undefined) params.cursor = opts.cursor
  return api.get<never, SwapHistoryPage>(`/layouts/${layoutId}/swap-history`, { params })
}

export function bulkImportRoster(
  layoutId: number,
  rows: ParsedRosterRow[],
): Promise<{ imported: number }> {
  return api.post<never, { imported: number }>(`/layouts/${layoutId}/roster-import`, { rows })
}

export function importGreenBundle(
  layoutId: number,
  files: Record<string, string>,
  opts: { commit: boolean; pilot: boolean },
): Promise<GreenImportResult> {
  return api.post<never, GreenImportResult>(`/layouts/${layoutId}/import-green`, files, {
    params: opts,
  })
}

export function fetchStudentReviewHome(slug: string): Promise<StudentReviewHome> {
  return api.get<never, StudentReviewHome>(`/review/${encodeURIComponent(slug)}`)
}

export function fetchStudentReviewSong(slug: string, songId: number): Promise<StudentReviewSheet> {
  return api.get<never, StudentReviewSheet>(`/review/${encodeURIComponent(slug)}/${songId}`)
}

export function fetchStudentReviewOverview(
  slug: string,
  songId: number,
): Promise<StudentOverviewPayload> {
  return api.get<never, StudentOverviewPayload>(`/review/${encodeURIComponent(slug)}/${songId}`, {
    params: { overview: true },
  })
}

export function fetchLiveState(layoutId: number): Promise<LiveState> {
  return api.get<never, LiveState>(`/layouts/${layoutId}/live`)
}

export function updateLiveState(layoutId: number, payload: LiveUpdatePayload): Promise<LiveState> {
  return api.put<never, LiveState>(`/layouts/${layoutId}/live`, payload)
}

export function sendLiveHeartbeat(
  layoutId: number,
  payload: LiveHeartbeatPayload,
): Promise<LiveHeartbeatResponse> {
  return api.post<never, LiveHeartbeatResponse>(`/layouts/${layoutId}/live/heartbeat`, payload)
}

export function fetchPublishedRelease(
  layoutId: number,
  songId: number,
): Promise<PublishedReleaseSnapshot> {
  return api.get<never, PublishedReleaseSnapshot>(`/layouts/${layoutId}/songs/${songId}/release`)
}

export function fetchRowSheet(
  layoutId: number,
  source: 'published' | 'draft' = 'published',
): Promise<RowSheetResponse> {
  return api.get<never, RowSheetResponse>(`/layouts/${layoutId}/row-sheet`, {
    params: { source },
  })
}

export function fetchStudentLiveState(
  slug: string,
  layoutId: number,
): Promise<StudentLivePollState> {
  return api.get<never, StudentLivePollState>(`/review/${encodeURIComponent(slug)}/live`, {
    params: { layout_id: layoutId },
  })
}

export function fetchStudentLiveMap(slug: string): Promise<StudentLivePollMap> {
  return api.get<never, StudentLivePollMap>(`/review/${encodeURIComponent(slug)}/live`)
}
