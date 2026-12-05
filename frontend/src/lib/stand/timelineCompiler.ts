/**
 * TypeScript Preview Compiler สำหรับ TimelineSourceDoc v1 (TIMELINE-SPEC.md, ADR-016/018/019).
 *
 * Pure domain module — ผลลัพธ์ต้องตรงกับ backend/core/stand/timeline_compiler.py แบบ canonical JSON 100%
 * ผ่าน shared golden fixtures ใน backend/tests/fixtures/stand_timeline_golden.json
 */

export type Hand = 'ซ้าย' | 'ขวา' | 'สองมือ'
export type ItemKind = 'หน้าเดียว' | 'สองหน้า' | 'เปิดปิด'
export type SignalKind = 'คำร้อง' | 'นับ' | 'กลอง' | 'กลองเปลี่ยนเพลง'

export type WaveDirection =
  | 'left_to_right'
  | 'right_to_left'
  | 'bottom_to_top'
  | 'top_to_bottom'
  | 'center_out'
  | 'edges_in'

export type WaveHoldMode = 'until_clip_end' | 'fixed_beats'
export type SectionColorKey = 'red' | 'amber' | 'blue' | 'purple' | 'slate'
export type IssueSeverity = 'error' | 'warning'

export interface EquipmentItem {
  kind: ItemKind
  states: Record<string, string>
}

export interface EquipmentHolding {
  item: string
  hand: Hand
}

export interface CompilerEquipment {
  items: Record<string, EquipmentItem>
  seats: Record<string, EquipmentHolding[]>
}

export interface CompilerMove {
  action: string
  hand: Hand
  item: string
  state: string
  appearance: string
  visible: boolean
  retrigger: boolean
}

export interface CompilerMoveInput {
  action: string
  hand: Hand
  item?: string
  state?: string
  appearance?: string
  visible?: boolean
  retrigger?: boolean
}

export interface CompilerCue {
  signal: string
  kind: SignalKind
  beats: number
  line: number | null
  highlight: string
  movement_confirmed: boolean
  moves: Record<string, CompilerMove[]>
  targets: Record<string, string>
}

export interface CompilerCueInput {
  signal: string
  kind?: SignalKind
  beats: number
  line?: number | null
  highlight?: string
  movement_confirmed?: boolean
  moves?: Record<string, CompilerMoveInput[]>
  targets?: Record<string, string>
}

export interface CompilerSheet {
  title: string
  bpm: number
  meter: string
  lyrics: string[]
  cues: CompilerCue[]
}

export interface CompilerSheetInput {
  title: string
  bpm?: number
  meter?: string
  lyrics?: string[]
  cues?: CompilerCueInput[]
}

export interface TargetSelector {
  type: 'global' | 'zone' | 'seats'
  zone_id: number | null
  seats: string[]
}

export interface TargetSelectorInput {
  type: 'global' | 'zone' | 'seats'
  zone_id?: number | null
  seats?: string[]
}

export interface BaseStateClip {
  id: string
  duration_beats: number
  signal: string
  kind: SignalKind
  line: number | null
  highlight: string
  movement_confirmed: boolean
  moves: Record<string, CompilerMove[]>
  targets: Record<string, string>
}

export interface BaseStateClipInput {
  id: string
  duration_beats: number
  signal: string
  kind?: SignalKind
  line?: number | null
  highlight?: string
  movement_confirmed?: boolean
  moves?: Record<string, CompilerMoveInput[]>
  targets?: Record<string, string>
}

export interface WaveSpec {
  direction: WaveDirection
  step_beats: number
  hold_mode: WaveHoldMode
  hold_beats: number | null
}

export interface WaveSpecInput {
  direction: WaveDirection
  step_beats?: number
  hold_mode?: WaveHoldMode
  hold_beats?: number | null
}

export interface OverlayClip {
  id: string
  start_beat: number
  duration_beats: number
  label: string
  target: TargetSelector
  move: CompilerMove
  wave: WaveSpec | null
  is_continuation: boolean
}

export interface OverlayClipInput {
  id: string
  start_beat: number
  duration_beats: number
  label?: string
  target: TargetSelectorInput
  move: CompilerMoveInput
  wave?: WaveSpecInput | null
  is_continuation?: boolean
}

export interface OverlayTrack {
  id: string
  name: string
  order_index: number
  default_target: TargetSelector
  muted: boolean
  sync_locked: boolean
  clips: OverlayClip[]
}

export interface OverlayTrackInput {
  id: string
  name: string
  order_index?: number
  default_target?: TargetSelectorInput
  muted?: boolean
  sync_locked?: boolean
  clips?: OverlayClipInput[]
}

export interface LyricTimelineBlock {
  id: string
  start_beat: number
  duration_beats: number
  kind: SignalKind
  line_no: number | null
  text: string
  highlight: string
}

export interface LyricTimelineBlockInput {
  id: string
  start_beat: number
  duration_beats: number
  kind?: SignalKind
  line_no?: number | null
  text?: string
  highlight?: string
}

export interface SongSectionMarker {
  id: string
  label: string
  start_beat: number
  duration_beats: number
  color_key: SectionColorKey
}

export interface SongSectionMarkerInput {
  id: string
  label: string
  start_beat: number
  duration_beats: number
  color_key?: SectionColorKey
}

export interface TimelineSourceDoc {
  schema_version: 1
  ticks_per_beat: 1
  main_clips: BaseStateClip[]
  lyric_blocks: LyricTimelineBlock[]
  lyric_sync_locked: boolean
  overlay_tracks: OverlayTrack[]
  sections: SongSectionMarker[]
}

export interface TimelineSourceDocInput {
  schema_version?: 1
  ticks_per_beat?: 1
  main_clips?: BaseStateClipInput[]
  lyric_blocks?: LyricTimelineBlockInput[]
  lyric_sync_locked?: boolean
  overlay_tracks?: OverlayTrackInput[]
  sections?: SongSectionMarkerInput[]
}

export interface SavedPattern {
  id: string
  name: string
  category: string
  moves: Record<string, CompilerMove[]>
  targets: Record<string, string>
  created_at: string
}

export interface CompiledIssue {
  severity: IssueSeverity
  code: string
  slice_index: number | null
  beat: number | null
  seat: string | null
  track_ids: string[]
  message: string
}

export interface CompiledCue {
  start_beat: number
  duration_beats: number
  start_ms: number
  duration_ms: number
  signal: string
  kind: SignalKind
  line: number | null
  highlight: string
  movement_confirmed: boolean
  moves: Record<string, CompilerMove[]>
  targets: Record<string, string>
}

export interface CompiledTimeline {
  total_beats: number
  total_ms: number
  pre_roll_ms: number
  cues: CompiledCue[]
  frames: Record<string, string>[]
  issues: CompiledIssue[]
  truncated_issues_count: number
  has_errors: boolean
}

export interface TimelineUpgradeBlocker {
  code: string
  message: string
}

export interface BlockedSeatCoord {
  row: number
  col: number
}

export interface CompilerLayout {
  rows: number
  cols: number
  row_direction?: string
  col_direction?: string
  blocked_seats: BlockedSeatCoord[]
}

export type ZoneCellInput = BlockedSeatCoord | string | [number, number]

export interface CompileTimelineOptions {
  bpm: number
  meter: string
  count_in_beats?: number
  lyrics?: string[] | null
  layout: CompilerLayout
  zones_by_id?: Record<number, ZoneCellInput[]> | null
  kit?: Partial<CompilerEquipment> | null
}

// เพดานเอกสารและการขยายตัว (TIMELINE-SPEC §7.2)
export const MAX_LYRIC_LINES = 200
export const MAX_LYRIC_LINE_CHARS = 500
export const MAX_MAIN_CLIPS = 256
export const MAX_TOTAL_BEATS = 4_096
export const MAX_OVERLAY_TRACKS = 16
export const MAX_CLIPS_PER_TRACK = 128
export const MAX_TOTAL_OVERLAY_CLIPS = 512
export const MAX_LYRIC_BLOCKS = 256
export const MAX_SECTIONS = 32
export const MAX_EQUIPMENT_ITEMS = 64
export const MAX_SAVED_PATTERNS = 64
export const MAX_COMPILED_SLICES = 1_024
export const MAX_WORK_OPS = 250_000
export const MAX_ISSUES_RETURNED = 200
export const MAX_FRAME_BEATS = 128
export const MAX_RELEASE_BYTES = 4 * 1024 * 1024 // 4 MiB

const HAND_ORDER: readonly Hand[] = ['ซ้าย', 'ขวา', 'สองมือ']
const COLOR_HAND_ORDER: readonly Hand[] = ['ขวา', 'สองมือ', 'ซ้าย']

export class TimelineCompilerError extends Error {
  readonly code: string
  readonly statusCode: number

  constructor(code: string, message: string, statusCode = 422) {
    super(message)
    this.name = 'TimelineCompilerError'
    this.code = code
    this.statusCode = statusCode
  }
}

/** Unicode code-point comparison matching Python str ordering (NEVER localeCompare). */
export function compareCodePoints(a: string, b: string): number {
  let ia = 0
  let ib = 0
  while (ia < a.length && ib < b.length) {
    const ca = a.codePointAt(ia)!
    const cb = b.codePointAt(ib)!
    if (ca !== cb) return ca < cb ? -1 : 1
    ia += ca > 0xffff ? 2 : 1
    ib += cb > 0xffff ? 2 : 1
  }
  if (ia === a.length && ib === b.length) return 0
  return ia === a.length ? -1 : 1
}

function compareStringTuples(a: readonly string[], b: readonly string[]): number {
  const minLen = Math.min(a.length, b.length)
  for (let i = 0; i < minLen; i += 1) {
    const cmp = compareCodePoints(a[i]!, b[i]!)
    if (cmp !== 0) return cmp
  }
  return a.length - b.length
}

/** Integer half-up boundary math จาก beat = 0 (TIMELINE-SPEC §1.2). */
export function beatToMs(beat: number, bpm: number): number {
  if (!Number.isInteger(bpm) || bpm <= 0) {
    throw new TimelineCompilerError('ERR-STAND-REHEARSAL-INVALID', 'bpm ต้องมากกว่า 0')
  }
  return Math.floor((beat * 60_000 + Math.floor(bpm / 2)) / bpm)
}

export function beatsPerBar(meter: string): number {
  const head = meter.split('/', 1)[0] ?? ''
  const val = Number.parseInt(head, 10)
  if (!Number.isFinite(val) || val <= 0) {
    throw new TimelineCompilerError('ERR-STAND-REHEARSAL-INVALID', 'สัดส่วนจังหวะไม่ถูกต้อง')
  }
  return val
}

function parseSeatCoord(seat: string): [number, number] {
  const idx = seat.indexOf(',')
  if (idx < 0) return [-1, -1]
  return [Number.parseInt(seat.slice(0, idx), 10), Number.parseInt(seat.slice(idx + 1), 10)]
}

function compareSeats(a: string, b: string): number {
  const [ar, ac] = parseSeatCoord(a)
  const [br, bc] = parseSeatCoord(b)
  if (ar !== br) return ar - br
  return ac - bc
}

function seatKeys(layout: CompilerLayout): Set<string> {
  const blocked = new Set<string>()
  for (const b of layout.blocked_seats) {
    blocked.add(`${b.row},${b.col}`)
  }
  const out = new Set<string>()
  for (let r = 0; r < layout.rows; r += 1) {
    for (let c = 0; c < layout.cols; c += 1) {
      const key = `${r},${c}`
      if (!blocked.has(key)) out.add(key)
    }
  }
  return out
}

function normalizeMove(raw: CompilerMoveInput): CompilerMove {
  return {
    action: raw.action,
    hand: raw.hand,
    item: raw.item ?? '',
    state: raw.state ?? '',
    appearance: raw.appearance ?? '',
    visible: raw.visible ?? true,
    retrigger: raw.retrigger ?? false,
  }
}

function normalizeEquipment(raw?: Partial<CompilerEquipment> | null): CompilerEquipment {
  return {
    items: raw?.items ?? {},
    seats: raw?.seats ?? {},
  }
}

export function validateTargetSelector(input: TargetSelectorInput): TargetSelector {
  const zoneId = input.zone_id ?? null
  const seats = input.seats ? [...input.seats] : []
  if (input.type === 'global') {
    if (zoneId !== null || seats.length > 0) {
      throw new TimelineCompilerError(
        'ERR-STAND-REHEARSAL-INVALID',
        "TargetSelector type='global' ต้องไม่มี zone_id หรือ seats",
      )
    }
  } else if (input.type === 'zone') {
    if (zoneId === null || seats.length > 0) {
      throw new TimelineCompilerError(
        'ERR-STAND-REHEARSAL-INVALID',
        "TargetSelector type='zone' ต้องระบุ zone_id และ seats ว่าง",
      )
    }
  } else if (input.type === 'seats') {
    if (zoneId !== null || seats.length === 0) {
      throw new TimelineCompilerError(
        'ERR-STAND-REHEARSAL-INVALID',
        "TargetSelector type='seats' ต้องระบุ seats อย่างน้อย 1 ที่นั่งและไม่มี zone_id",
      )
    }
    if (new Set(seats).size !== seats.length) {
      throw new TimelineCompilerError(
        'ERR-STAND-REHEARSAL-INVALID',
        "TargetSelector type='seats' ห้ามมีพิกัดซ้ำ",
      )
    }
  } else {
    throw new TimelineCompilerError('ERR-STAND-REHEARSAL-INVALID', 'TargetSelector type ไม่ถูกต้อง')
  }
  return { type: input.type, zone_id: zoneId, seats }
}

export function validateWaveSpec(input: WaveSpecInput): WaveSpec {
  const stepBeats = input.step_beats ?? 1
  const holdMode: WaveHoldMode = input.hold_mode ?? 'until_clip_end'
  const holdBeats = input.hold_beats ?? null

  if (!Number.isInteger(stepBeats) || stepBeats < 1 || stepBeats > 16) {
    throw new TimelineCompilerError(
      'ERR-STAND-REHEARSAL-INVALID',
      'WaveSpec step_beats ต้องอยู่ระหว่าง 1–16',
    )
  }
  if (holdMode === 'fixed_beats') {
    if (holdBeats === null || !Number.isInteger(holdBeats) || holdBeats < 1 || holdBeats > 64) {
      throw new TimelineCompilerError(
        'ERR-STAND-REHEARSAL-INVALID',
        "WaveSpec hold_mode='fixed_beats' ต้องระบุ hold_beats",
      )
    }
  } else if (holdMode === 'until_clip_end') {
    if (holdBeats !== null) {
      throw new TimelineCompilerError(
        'ERR-STAND-REHEARSAL-INVALID',
        "WaveSpec hold_mode='until_clip_end' ต้องไม่ระบุ hold_beats",
      )
    }
  }
  return {
    direction: input.direction,
    step_beats: stepBeats,
    hold_mode: holdMode,
    hold_beats: holdBeats,
  }
}

function normalizeTimelineDoc(input: TimelineSourceDocInput): TimelineSourceDoc {
  const mainClips: BaseStateClip[] = (input.main_clips ?? []).map((c) => {
    const moves: Record<string, CompilerMove[]> = {}
    if (c.moves) {
      for (const [seat, list] of Object.entries(c.moves)) {
        moves[seat] = list.map(normalizeMove)
      }
    }
    return {
      id: c.id,
      duration_beats: c.duration_beats,
      signal: c.signal,
      kind: c.kind ?? 'นับ',
      line: c.line ?? null,
      highlight: c.highlight ?? '',
      movement_confirmed: c.movement_confirmed ?? true,
      moves,
      targets: c.targets ? { ...c.targets } : {},
    }
  })

  const lyricBlocks: LyricTimelineBlock[] = (input.lyric_blocks ?? []).map((b) => ({
    id: b.id,
    start_beat: b.start_beat,
    duration_beats: b.duration_beats,
    kind: b.kind ?? 'คำร้อง',
    line_no: b.line_no ?? null,
    text: b.text ?? '',
    highlight: b.highlight ?? '',
  }))

  const overlayTracks: OverlayTrack[] = (input.overlay_tracks ?? []).map((t) => ({
    id: t.id,
    name: t.name,
    order_index: t.order_index ?? 0,
    default_target: validateTargetSelector(t.default_target ?? { type: 'global' }),
    muted: t.muted ?? false,
    sync_locked: t.sync_locked ?? true,
    clips: (t.clips ?? []).map((c) => ({
      id: c.id,
      start_beat: c.start_beat,
      duration_beats: c.duration_beats,
      label: c.label ?? '',
      target: validateTargetSelector(c.target),
      move: normalizeMove(c.move),
      wave: c.wave ? validateWaveSpec(c.wave) : null,
      is_continuation: c.is_continuation ?? false,
    })),
  }))

  const sections: SongSectionMarker[] = (input.sections ?? []).map((s) => ({
    id: s.id,
    label: s.label,
    start_beat: s.start_beat,
    duration_beats: s.duration_beats,
    color_key: s.color_key ?? 'slate',
  }))

  return {
    schema_version: 1,
    ticks_per_beat: 1,
    main_clips: mainClips,
    lyric_blocks: lyricBlocks,
    lyric_sync_locked: input.lyric_sync_locked ?? true,
    overlay_tracks: overlayTracks,
    sections,
  }
}

function makeIssue(partial: {
  severity: IssueSeverity
  code: string
  slice_index?: number | null
  beat?: number | null
  seat?: string | null
  track_ids?: string[]
  message: string
}): CompiledIssue {
  return {
    severity: partial.severity,
    code: partial.code,
    slice_index: partial.slice_index ?? null,
    beat: partial.beat ?? null,
    seat: partial.seat ?? null,
    track_ids: partial.track_ids ?? [],
    message: partial.message,
  }
}

function compareIssues(a: CompiledIssue, b: CompiledIssue): number {
  const sevA = a.severity === 'error' ? 0 : 1
  const sevB = b.severity === 'error' ? 0 : 1
  if (sevA !== sevB) return sevA - sevB

  const sliceA = a.slice_index === null ? -1 : a.slice_index
  const sliceB = b.slice_index === null ? -1 : b.slice_index
  if (sliceA !== sliceB) return sliceA - sliceB

  const beatA = a.beat === null ? -1 : a.beat
  const beatB = b.beat === null ? -1 : b.beat
  if (beatA !== beatB) return beatA - beatB

  const [rowA, colA] = a.seat && a.seat.includes(',') ? parseSeatCoord(a.seat) : [-1, -1]
  const [rowB, colB] = b.seat && b.seat.includes(',') ? parseSeatCoord(b.seat) : [-1, -1]
  if (rowA !== rowB) return rowA - rowB
  if (colA !== colB) return colA - colB

  const codeCmp = compareCodePoints(a.code, b.code)
  if (codeCmp !== 0) return codeCmp

  const trackCmp = compareStringTuples(a.track_ids, b.track_ids)
  if (trackCmp !== 0) return trackCmp

  return compareCodePoints(a.message, b.message)
}

function finalizeIssues(issues: CompiledIssue[]): {
  issues: CompiledIssue[]
  truncated: number
  hasErrors: boolean
} {
  const sorted = [...issues].sort(compareIssues)
  const hasErrors = sorted.some((i) => i.severity === 'error')
  if (sorted.length > MAX_ISSUES_RETURNED) {
    return {
      issues: sorted.slice(0, MAX_ISSUES_RETURNED),
      truncated: sorted.length - MAX_ISSUES_RETURNED,
      hasErrors,
    }
  }
  return { issues: sorted, truncated: 0, hasErrors }
}

function isEmptySlot(move: CompilerMove | undefined | null): boolean {
  return (
    move === undefined ||
    move === null ||
    (move.item === '' && move.state === '' && move.appearance === '' && move.visible === false)
  )
}

function sameHeldState(a: CompilerMove, b: CompilerMove): boolean {
  return (
    a.item === b.item &&
    a.state === b.state &&
    a.appearance === b.appearance &&
    a.visible === b.visible
  )
}

function applyMove(held: Partial<Record<Hand, CompilerMove>>, move: CompilerMove): void {
  if (move.hand === 'สองมือ') {
    delete held['ซ้าย']
    delete held['ขวา']
    delete held['สองมือ']
  } else {
    delete held['สองมือ']
  }
  if (isEmptySlot(move)) {
    delete held[move.hand]
  } else {
    held[move.hand] = move
  }
}

function seatColor(held: Partial<Record<Hand, CompilerMove>>): string {
  const colors: string[] = []
  for (const h of COLOR_HAND_ORDER) {
    const m = held[h]
    if (m && m.visible && m.appearance && !colors.includes(m.appearance)) {
      colors.push(m.appearance)
    }
  }
  return colors.join(' / ')
}

function syntheticHide(hand: Hand): CompilerMove {
  return {
    action: 'เก็บท่า',
    hand,
    item: '',
    state: '',
    appearance: '',
    visible: false,
    retrigger: false,
  }
}

function syntheticRestore(move: CompilerMove, fromOverlay: boolean): CompilerMove {
  return {
    action: fromOverlay ? 'กลับท่าเสริม' : 'กลับท่าหลัก',
    hand: move.hand,
    item: move.item,
    state: move.state,
    appearance: move.appearance,
    visible: move.visible,
    retrigger: false,
  }
}

function sameTargetSelector(a: TargetSelector, b: TargetSelector): boolean {
  if (a.type !== b.type || a.zone_id !== b.zone_id || a.seats.length !== b.seats.length) {
    return false
  }
  for (let i = 0; i < a.seats.length; i += 1) {
    if (a.seats[i] !== b.seats[i]) return false
  }
  return true
}

function sameMove(a: CompilerMove, b: CompilerMove): boolean {
  return (
    a.action === b.action &&
    a.hand === b.hand &&
    a.item === b.item &&
    a.state === b.state &&
    a.appearance === b.appearance &&
    a.visible === b.visible &&
    a.retrigger === b.retrigger
  )
}

export function validateTimelineLimits(
  doc: TimelineSourceDoc,
  lyrics: readonly string[],
  kit: CompilerEquipment,
): void {
  if (
    lyrics.length > MAX_LYRIC_LINES ||
    lyrics.some((line) =>
      line.length > 2 * MAX_LYRIC_LINE_CHARS ||
      (line.length > MAX_LYRIC_LINE_CHARS && [...line].length > MAX_LYRIC_LINE_CHARS),
    )
  ) {
    throw new TimelineCompilerError(
      'ERR-STAND-TIMELINE-LIMIT-EXCEEDED',
      `เนื้อร้องเกินเพดาน (${MAX_LYRIC_LINES} บรรทัด / ${MAX_LYRIC_LINE_CHARS} ตัวอักษรต่อบรรทัด)`,
    )
  }
  if (doc.main_clips.length > MAX_MAIN_CLIPS) {
    throw new TimelineCompilerError(
      'ERR-STAND-TIMELINE-LIMIT-EXCEEDED',
      `จำนวนคลิปหลักเกินเพดาน ${MAX_MAIN_CLIPS} คลิป`,
    )
  }
  const totalBeats = doc.main_clips.reduce((acc, c) => acc + c.duration_beats, 0)
  if (totalBeats > MAX_TOTAL_BEATS) {
    throw new TimelineCompilerError(
      'ERR-STAND-TIMELINE-LIMIT-EXCEEDED',
      `ความยาวรวม ${totalBeats} บีต เกินเพดาน ${MAX_TOTAL_BEATS} บีต`,
    )
  }
  if (doc.overlay_tracks.length > MAX_OVERLAY_TRACKS) {
    throw new TimelineCompilerError(
      'ERR-STAND-TIMELINE-LIMIT-EXCEEDED',
      `จำนวนแทร็กท่าเสริมเกินเพดาน ${MAX_OVERLAY_TRACKS} แทร็ก`,
    )
  }
  let totalOverlayClips = 0
  for (const track of doc.overlay_tracks) {
    if (track.clips.length > MAX_CLIPS_PER_TRACK) {
      throw new TimelineCompilerError(
        'ERR-STAND-TIMELINE-LIMIT-EXCEEDED',
        `แทร็ก '${track.name}' มีคลิปเกินเพดาน ${MAX_CLIPS_PER_TRACK} คลิป`,
      )
    }
    totalOverlayClips += track.clips.length
  }
  if (totalOverlayClips > MAX_TOTAL_OVERLAY_CLIPS) {
    throw new TimelineCompilerError(
      'ERR-STAND-TIMELINE-LIMIT-EXCEEDED',
      `จำนวนคลิปท่าเสริมรวมเกินเพดาน ${MAX_TOTAL_OVERLAY_CLIPS} คลิป`,
    )
  }
  if (doc.lyric_blocks.length > MAX_LYRIC_BLOCKS) {
    throw new TimelineCompilerError(
      'ERR-STAND-TIMELINE-LIMIT-EXCEEDED',
      `จำนวนบล็อกคำร้องเกินเพดาน ${MAX_LYRIC_BLOCKS} บล็อก`,
    )
  }
  if (doc.sections.length > MAX_SECTIONS) {
    throw new TimelineCompilerError(
      'ERR-STAND-TIMELINE-LIMIT-EXCEEDED',
      `จำนวนมาร์กเกอร์ท่อนเพลงเกินเพดาน ${MAX_SECTIONS} มาร์กเกอร์`,
    )
  }
  if (Object.keys(kit.items).length > MAX_EQUIPMENT_ITEMS) {
    throw new TimelineCompilerError(
      'ERR-STAND-TIMELINE-LIMIT-EXCEEDED',
      `จำนวนชนิดอุปกรณ์เกินเพดาน ${MAX_EQUIPMENT_ITEMS} ชนิดสำหรับคอมไพล์ v1`,
    )
  }
}

export function validateTimelineReferences(
  doc: TimelineSourceDoc,
  validSeats: ReadonlySet<string>,
  validZoneIds: ReadonlySet<number>,
  lyricCount: number,
): void {
  const seenIds = new Set<string>()
  const registerId = (entityId: string, label: string): void => {
    if (seenIds.has(entityId)) {
      throw new TimelineCompilerError(
        'ERR-STAND-REHEARSAL-INVALID',
        `พบ ID ซ้ำในเอกสารไทม์ไลน์: ${label} (${entityId})`,
      )
    }
    seenIds.add(entityId)
  }

  for (let i = 0; i < doc.main_clips.length; i += 1) {
    const clip = doc.main_clips[i]!
    const idx = i + 1
    registerId(clip.id, `main_clip[${idx}]`)
    if (clip.line !== null && clip.line > lyricCount) {
      throw new TimelineCompilerError(
        'ERR-STAND-REHEARSAL-INVALID',
        `คลิปหลัก ${idx} อ้างบรรทัดคำร้องที่ไม่มี (${clip.line})`,
      )
    }
    for (const s of Object.keys(clip.moves)) {
      if (!validSeats.has(s)) {
        throw new TimelineCompilerError(
          'ERR-STAND-CLIP-TARGET-INVALID',
          `คลิปหลัก ${idx} มีที่นั่งนอกผังหรือถูกบล็อก`,
        )
      }
    }
    for (const s of Object.keys(clip.targets)) {
      if (!validSeats.has(s)) {
        throw new TimelineCompilerError(
          'ERR-STAND-CLIP-TARGET-INVALID',
          `คลิปหลัก ${idx} มีที่นั่งนอกผังหรือถูกบล็อก`,
        )
      }
    }
  }

  for (let i = 0; i < doc.lyric_blocks.length; i += 1) {
    const block = doc.lyric_blocks[i]!
    const idx = i + 1
    registerId(block.id, `lyric_block[${idx}]`)
    if (block.line_no !== null && block.line_no > lyricCount) {
      throw new TimelineCompilerError(
        'ERR-STAND-REHEARSAL-INVALID',
        `บล็อกคำร้อง ${idx} อ้างบรรทัดที่ไม่มี (${block.line_no})`,
      )
    }
  }

  for (let i = 0; i < doc.sections.length; i += 1) {
    const section = doc.sections[i]!
    registerId(section.id, `section[${i + 1}]`)
  }

  const checkSelector = (selector: TargetSelector, context: string): void => {
    if (selector.type === 'zone') {
      if (selector.zone_id === null || !validZoneIds.has(selector.zone_id)) {
        throw new TimelineCompilerError(
          'ERR-STAND-CLIP-TARGET-INVALID',
          `${context} อ้างโซนที่ไม่มีในผัง (${String(selector.zone_id)})`,
        )
      }
    } else if (selector.type === 'seats') {
      for (const s of selector.seats) {
        if (!validSeats.has(s)) {
          throw new TimelineCompilerError(
            'ERR-STAND-CLIP-TARGET-INVALID',
            `${context} มีที่นั่งนอกผังหรือถูกบล็อก`,
          )
        }
      }
    }
  }

  for (const track of doc.overlay_tracks) {
    registerId(track.id, `overlay_track(${track.name})`)
    checkSelector(track.default_target, `แทร็ก '${track.name}' default_target`)
    const orderedClips = [...track.clips].sort((a, b) =>
      a.start_beat !== b.start_beat ? a.start_beat - b.start_beat : compareCodePoints(a.id, b.id),
    )
    let prevClip: OverlayClip | null = null
    for (const clip of orderedClips) {
      registerId(clip.id, `overlay_clip(${track.name})`)
      checkSelector(clip.target, `คลิป '${clip.id}' ในแทร็ก '${track.name}'`)
      if (clip.is_continuation) {
        if (
          prevClip === null ||
          prevClip.start_beat + prevClip.duration_beats !== clip.start_beat ||
          prevClip.wave !== null ||
          clip.wave !== null ||
          !sameTargetSelector(prevClip.target, clip.target) ||
          !sameMove(prevClip.move, clip.move)
        ) {
          throw new TimelineCompilerError(
            'ERR-STAND-REHEARSAL-INVALID',
            `คลิป continuation '${clip.id}' ไม่ตรงเงื่อนไขต่อจากคลิปก่อนหน้าบนแทร็ก '${track.name}'`,
          )
        }
      }
      prevClip = clip
    }
  }
}

export function hydrateLegacySheetToTimeline(
  songId: number,
  sheet: CompilerSheetInput,
  options?: { kit?: Partial<CompilerEquipment> | null; defaultBeats?: number },
): { doc: TimelineSourceDoc | null; blocker: TimelineUpgradeBlocker | null } {
  const defaultBeats = options?.defaultBeats ?? 16
  const cues = sheet.cues ?? []
  const lyrics = sheet.lyrics ?? []
  const kit = normalizeEquipment(options?.kit)

  const clips: BaseStateClip[] = []
  for (let i = 0; i < cues.length; i += 1) {
    const cue = cues[i]!
    const beats = Math.trunc(cue.beats || defaultBeats)
    if (beats < 1 || beats > 512) {
      return {
        doc: null,
        blocker: {
          code: 'ERR-STAND-TIMELINE-LIMIT-EXCEEDED',
          message: `คิวที่ ${i + 1} มีจำนวนบีต (${beats}) นอกช่วงที่ Studio v1 รองรับ (1–512)`,
        },
      }
    }
    const hydratedMoves: Record<string, CompilerMove[]> = {}
    const rawMoves = cue.moves ?? {}
    for (const seat of Object.keys(rawMoves).sort(compareSeats)) {
      const seatMoves = rawMoves[seat] ?? []
      hydratedMoves[seat] = seatMoves.map((m) => ({ ...normalizeMove(m), retrigger: true }))
    }
    const hydratedTargets: Record<string, string> = {}
    const rawTargets = cue.targets ?? {}
    for (const seat of Object.keys(rawTargets).sort(compareSeats)) {
      hydratedTargets[seat] = rawTargets[seat]!
    }
    clips.push({
      id: `legacy-clip-${songId}-${i}`,
      duration_beats: beats,
      signal: cue.signal,
      kind: cue.kind ?? 'นับ',
      line: cue.line ?? null,
      highlight: cue.highlight ?? '',
      movement_confirmed: cue.movement_confirmed ?? true,
      moves: hydratedMoves,
      targets: hydratedTargets,
    })
  }

  const doc: TimelineSourceDoc = {
    schema_version: 1,
    ticks_per_beat: 1,
    main_clips: clips,
    lyric_blocks: [],
    lyric_sync_locked: true,
    overlay_tracks: [],
    sections: [],
  }

  try {
    validateTimelineLimits(doc, lyrics, kit)
  } catch (err) {
    if (err instanceof TimelineCompilerError) {
      return { doc: null, blocker: { code: err.code, message: err.message } }
    }
    return {
      doc: null,
      blocker: {
        code: 'ERR-STAND-TIMELINE-LIMIT-EXCEEDED',
        message: err instanceof Error ? err.message : String(err),
      },
    }
  }
  return { doc, blocker: null }
}

interface OverlayInterval {
  trackOrder: number
  trackId: string
  clipId: string
  startBeat: number
  endBeat: number
  seats: Set<string>
  move: CompilerMove
  isContinuation: boolean
}

function resolveValidatedMove(
  move: CompilerMove,
  seat: string,
  kit: CompilerEquipment,
): CompilerMove | null {
  if (!move.item) return move
  const item = Object.prototype.hasOwnProperty.call(kit.items, move.item)
    ? kit.items[move.item]
    : undefined
  const holdings = kit.seats[seat] ?? []
  if (
    !item ||
    !Object.prototype.hasOwnProperty.call(item.states, move.state) ||
    !holdings.some((h) => h.item === move.item && h.hand === move.hand)
  ) {
    return null
  }
  const resolvedAppearance = item.states[move.state]!
  if (resolvedAppearance === move.appearance) return move
  return { ...move, appearance: resolvedAppearance }
}

function collectOverlapErrors(doc: TimelineSourceDoc): CompiledIssue[] {
  const issues: CompiledIssue[] = []

  // 1. LyricTimelineBlock overlap
  const orderedLyrics = [...doc.lyric_blocks].sort((a, b) =>
    a.start_beat !== b.start_beat ? a.start_beat - b.start_beat : compareCodePoints(a.id, b.id),
  )
  for (let i = 0; i < orderedLyrics.length; i += 1) {
    const a = orderedLyrics[i]!
    const aEnd = a.start_beat + a.duration_beats
    for (let j = i + 1; j < orderedLyrics.length; j += 1) {
      const b = orderedLyrics[j]!
      const bEnd = b.start_beat + b.duration_beats
      if (a.start_beat < bEnd && b.start_beat < aEnd) {
        const beat = Math.max(a.start_beat, b.start_beat)
        issues.push(
          makeIssue({
            severity: 'error',
            code: 'LYRIC_OVERLAP',
            beat,
            message: `บล็อกคำร้อง '${a.id}' และ '${b.id}' ซ้อนทับกันที่บีต ${beat}`,
          }),
        )
      }
    }
  }

  // 2. Within-track OverlayClip overlap (skip muted tracks)
  const sortedTracks = [...doc.overlay_tracks].sort((a, b) =>
    a.order_index !== b.order_index ? a.order_index - b.order_index : compareCodePoints(a.id, b.id),
  )
  for (const track of sortedTracks) {
    if (track.muted) continue
    const ordered = [...track.clips].sort((a, b) =>
      a.start_beat !== b.start_beat ? a.start_beat - b.start_beat : compareCodePoints(a.id, b.id),
    )
    for (let i = 0; i < ordered.length; i += 1) {
      const a = ordered[i]!
      const aEnd = a.start_beat + a.duration_beats
      for (let j = i + 1; j < ordered.length; j += 1) {
        const b = ordered[j]!
        const bEnd = b.start_beat + b.duration_beats
        if (a.start_beat < bEnd && b.start_beat < aEnd) {
          issues.push(
            makeIssue({
              severity: 'error',
              code: 'TRACK_OVERLAP',
              beat: Math.max(a.start_beat, b.start_beat),
              track_ids: [track.id],
              message: `คลิป '${a.id}' และ '${b.id}' บนแทร็ก '${track.name}' ซ้อนทับกัน`,
            }),
          )
        }
      }
    }
  }
  return issues
}

function normalizeZoneSeats(rawCells: readonly ZoneCellInput[]): string[] {
  const out: string[] = []
  for (const cell of rawCells) {
    if (typeof cell === 'string') {
      out.push(cell)
    } else if (Array.isArray(cell)) {
      out.push(`${Math.trunc(cell[0])},${Math.trunc(cell[1])}`)
    } else {
      out.push(`${Math.trunc(cell.row)},${Math.trunc(cell.col)}`)
    }
  }
  return out
}

function expandWaveGroups(
  clip: OverlayClip,
  targetSeats: readonly string[],
  layout: CompilerLayout,
): Array<[number, number, string[]]> {
  const clipEnd = clip.start_beat + clip.duration_beats
  if (clip.wave === null) {
    return [[clip.start_beat, clipEnd, [...targetSeats]]]
  }

  const rows = Math.trunc(layout.rows)
  const cols = Math.trunc(layout.cols)
  const colLtr = (layout.col_direction ?? 'left_to_right') === 'left_to_right'
  const rowBtt = (layout.row_direction ?? 'bottom_to_top') === 'bottom_to_top'

  const coords: Array<[string, number, number]> = []
  for (const s of targetSeats) {
    const [r, c] = parseSeatCoord(s)
    const vx = colLtr ? c : cols - 1 - c
    const vy = rowBtt ? r : rows - 1 - r
    coords.push([s, vx, vy])
  }

  const direction = clip.wave.direction
  let mid2 = 0
  if (direction === 'center_out' || direction === 'edges_in') {
    let minVx = Number.POSITIVE_INFINITY
    let maxVx = Number.NEGATIVE_INFINITY
    for (const [, vx] of coords) {
      if (vx < minVx) minVx = vx
      if (vx > maxVx) maxVx = vx
    }
    mid2 = minVx + maxVx
  }

  const ranked = new Map<number, string[]>()
  for (const [s, vx, vy] of coords) {
    let rank: number
    if (direction === 'left_to_right') {
      rank = vx
    } else if (direction === 'right_to_left') {
      rank = -vx
    } else if (direction === 'bottom_to_top') {
      rank = vy
    } else if (direction === 'top_to_bottom') {
      rank = -vy
    } else if (direction === 'center_out') {
      rank = Math.abs(2 * vx - mid2)
    } else {
      // edges_in
      rank = -Math.abs(2 * vx - mid2)
    }
    const bucket = ranked.get(rank)
    if (bucket) {
      bucket.push(s)
    } else {
      ranked.set(rank, [s])
    }
  }

  const sortedRanks = [...ranked.keys()].sort((a, b) => a - b)
  const groups: Array<[number, number, string[]]> = []
  for (let g = 0; g < sortedRanks.length; g += 1) {
    const rank = sortedRanks[g]!
    const subStart = clip.start_beat + g * clip.wave.step_beats
    const rawEnd =
      clip.wave.hold_mode === 'until_clip_end'
        ? clipEnd
        : Math.min(clipEnd, subStart + Math.trunc(clip.wave.hold_beats ?? 1))
    groups.push([subStart, rawEnd, ranked.get(rank)!])
  }
  return groups
}

function bisectLeft(sortedArr: readonly number[], target: number): number {
  let lo = 0
  let hi = sortedArr.length
  while (lo < hi) {
    const mid = (lo + hi) >> 1
    if (sortedArr[mid]! < target) {
      lo = mid + 1
    } else {
      hi = mid
    }
  }
  return lo
}

export function compileTimeline(
  docInput: TimelineSourceDocInput,
  options: CompileTimelineOptions,
): CompiledTimeline {
  const doc = normalizeTimelineDoc(docInput)
  const bpm = options.bpm
  const meter = options.meter
  const countInBeats = options.count_in_beats ?? 0
  const lyricList = options.lyrics ?? []
  const equipment = normalizeEquipment(options.kit)
  const zonesMap = options.zones_by_id ?? {}

  validateTimelineLimits(doc, lyricList, equipment)
  const validSeats = seatKeys(options.layout)
  const validZoneIds = new Set<number>(Object.keys(zonesMap).map((k) => Number.parseInt(k, 10)))
  validateTimelineReferences(doc, validSeats, validZoneIds, lyricList.length)

  const preRollMs = beatToMs(countInBeats, bpm)

  if (doc.main_clips.length === 0) {
    const fin = finalizeIssues([
      makeIssue({
        severity: 'error',
        code: 'EMPTY_TIMELINE',
        beat: 0,
        message: 'เพลงยังไม่มีคลิปบนไทม์ไลน์หลัก',
      }),
    ])
    return {
      total_beats: 0,
      total_ms: 0,
      pre_roll_ms: preRollMs,
      cues: [],
      frames: [],
      issues: fin.issues,
      truncated_issues_count: fin.truncated,
      has_errors: fin.hasErrors,
    }
  }

  const totalBeats = doc.main_clips.reduce((acc, c) => acc + c.duration_beats, 0)
  const totalMs = beatToMs(totalBeats, bpm)

  // Overlap pre-check (ADR-019): ถ้าพบ overlap คืน preview ว่าง + issues ทันที
  const overlapErrors = collectOverlapErrors(doc)
  if (overlapErrors.length > 0) {
    const fin = finalizeIssues(overlapErrors)
    return {
      total_beats: totalBeats,
      total_ms: totalMs,
      pre_roll_ms: preRollMs,
      cues: [],
      frames: [],
      issues: fin.issues,
      truncated_issues_count: fin.truncated,
      has_errors: fin.hasErrors,
    }
  }

  const issuesAll: CompiledIssue[] = []

  // Bar alignment warning (non-blocking, TIMELINE-SPEC §5.5)
  const bpb = beatsPerBar(meter)
  if (totalBeats % bpb !== 0) {
    issuesAll.push(
      makeIssue({
        severity: 'warning',
        code: 'BAR_ALIGNMENT_WARNING',
        beat: totalBeats,
        message: `ความยาวรวม ${totalBeats} บีต ไม่ลงตัวกับห้อง ${meter} (${bpb} บีต/ห้อง)`,
      }),
    )
  }

  const activeSeats = [...validSeats].sort(compareSeats)
  const rowsCount = Math.trunc(options.layout.rows)
  const colsCount = Math.trunc(options.layout.cols)
  let workOps = 0

  // 1. Pre-resolve overlays with Budget Component (1) BEFORE resolving/expanding wave
  const intervals: OverlayInterval[] = []
  const sortedTracks = [...doc.overlay_tracks].sort((a, b) =>
    a.order_index !== b.order_index ? a.order_index - b.order_index : compareCodePoints(a.id, b.id),
  )

  for (const track of sortedTracks) {
    if (track.muted) {
      if (track.clips.length > 0) {
        issuesAll.push(
          makeIssue({
            severity: 'warning',
            code: 'TRACK_MUTED',
            track_ids: [track.id],
            message: `แทร็ก '${track.name}' ถูกปิดเสียงและไม่ร่วมในผลคอมไพล์`,
          }),
        )
      }
      continue
    }

    const sortedClips = [...track.clips].sort((a, b) =>
      a.start_beat !== b.start_beat ? a.start_beat - b.start_beat : compareCodePoints(a.id, b.id),
    )

    for (const clip of sortedClips) {
      const clipEnd = clip.start_beat + clip.duration_beats
      if (clip.start_beat >= totalBeats) {
        issuesAll.push(
          makeIssue({
            severity: 'error',
            code: 'CLIP_OUT_OF_RANGE',
            beat: clip.start_beat,
            track_ids: [track.id],
            message: `คลิป '${clip.id}' อยู่นอกความยาวเพลง (${totalBeats} บีต)`,
          }),
        )
        continue
      }
      if (clipEnd > totalBeats) {
        issuesAll.push(
          makeIssue({
            severity: 'warning',
            code: 'CLIP_TRUNCATED',
            beat: totalBeats,
            track_ids: [track.id],
            message: `คลิป '${clip.id}' ยื่นเกินความยาวเพลงและถูกตัดที่บีต ${totalBeats}`,
          }),
        )
      }

      // Budget Component (1): candidate seats before filtering / wave expansion
      let candidateCount: number
      if (clip.target.type === 'global') {
        candidateCount = rowsCount * colsCount
      } else if (clip.target.type === 'zone') {
        candidateCount = (zonesMap[clip.target.zone_id ?? 0] ?? []).length
      } else {
        candidateCount = clip.target.seats.length
      }
      workOps += candidateCount
      if (workOps > MAX_WORK_OPS) {
        throw new TimelineCompilerError(
          'ERR-STAND-TIMELINE-LIMIT-EXCEEDED',
          `ปริมาณงานคอมไพล์เกินเพดาน ${MAX_WORK_OPS} seat operations`,
        )
      }

      let resolvedSeats: string[]
      if (clip.target.type === 'global') {
        resolvedSeats = activeSeats
      } else if (clip.target.type === 'zone') {
        const rawZoneSeats = normalizeZoneSeats(zonesMap[clip.target.zone_id ?? 0] ?? [])
        const filtered = new Set<string>()
        for (const s of rawZoneSeats) {
          if (validSeats.has(s)) filtered.add(s)
        }
        resolvedSeats = [...filtered].sort(compareSeats)
      } else {
        const filtered = new Set<string>()
        for (const s of clip.target.seats) {
          if (validSeats.has(s)) filtered.add(s)
        }
        resolvedSeats = [...filtered].sort(compareSeats)
      }

      if (resolvedSeats.length === 0) {
        issuesAll.push(
          makeIssue({
            severity: 'warning',
            code: 'EMPTY_TARGET',
            beat: clip.start_beat,
            track_ids: [track.id],
            message: `คลิป '${clip.id}' ไม่มีที่นั่งเป้าหมายที่ใช้งานได้`,
          }),
        )
        continue
      }

      const groups = expandWaveGroups(clip, resolvedSeats, options.layout)
      if (clip.wave !== null && clip.duration_beats <= (groups.length - 1) * clip.wave.step_beats) {
        issuesAll.push(
          makeIssue({
            severity: 'warning',
            code: 'WAVE_TOO_SHORT',
            beat: clip.start_beat,
            track_ids: [track.id],
            message: `คลิปเวฟ '${clip.id}' สั้นเกินไปสำหรับ ${groups.length} กลุ่ม`,
          }),
        )
      }

      for (const [subStart, rawEnd, groupSeats] of groups) {
        const clampedStart = Math.max(0, Math.min(subStart, totalBeats))
        const clampedEnd = Math.max(0, Math.min(rawEnd, totalBeats))
        // ADR-019: discard empty/inverted intervals BEFORE cut collection or evaluation
        if (clampedStart >= clampedEnd) continue
        intervals.push({
          trackOrder: track.order_index,
          trackId: track.id,
          clipId: clip.id,
          startBeat: clampedStart,
          endBeat: clampedEnd,
          seats: new Set(groupSeats),
          move: clip.move,
          isContinuation: clip.is_continuation,
        })
      }
    }
  }

  // 2. Pre-process LyricTimelineBlocks (truncate/out-of-range)
  const survivingLyrics: Array<[number, number, LyricTimelineBlock]> = []
  const sortedLyrics = [...doc.lyric_blocks].sort((a, b) =>
    a.start_beat !== b.start_beat ? a.start_beat - b.start_beat : compareCodePoints(a.id, b.id),
  )
  for (const block of sortedLyrics) {
    const blockEnd = block.start_beat + block.duration_beats
    if (block.start_beat >= totalBeats) {
      issuesAll.push(
        makeIssue({
          severity: 'error',
          code: 'CLIP_OUT_OF_RANGE',
          beat: block.start_beat,
          message: `บล็อกคำร้อง '${block.id}' อยู่นอกความยาวเพลง (${totalBeats} บีต)`,
        }),
      )
      continue
    }
    if (blockEnd > totalBeats) {
      issuesAll.push(
        makeIssue({
          severity: 'warning',
          code: 'CLIP_TRUNCATED',
          beat: totalBeats,
          message: `บล็อกคำร้อง '${block.id}' ยื่นเกินความยาวเพลงและถูกตัดที่บีต ${totalBeats}`,
        }),
      )
    }
    const clampedEnd = Math.min(blockEnd, totalBeats)
    if (block.start_beat < clampedEnd) {
      survivingLyrics.push([block.start_beat, clampedEnd, block])
    }
  }

  // 3. Collect exact cut points & auto-chunk (> 128 beats)
  const cutPoints = new Set<number>([0, totalBeats])
  const baseSpans: Array<[number, number, BaseStateClip]> = []
  let cursor = 0
  for (const clip of doc.main_clips) {
    const start = cursor
    const end = cursor + clip.duration_beats
    baseSpans.push([start, end, clip])
    cutPoints.add(start)
    cutPoints.add(end)
    cursor = end
  }

  for (const iv of intervals) {
    cutPoints.add(iv.startBeat)
    cutPoints.add(iv.endBeat)
  }
  for (const [lbStart, lbEnd] of survivingLyrics) {
    cutPoints.add(lbStart)
    cutPoints.add(lbEnd)
  }

  const sortedCuts = [...cutPoints].sort((a, b) => a - b)
  const slices: Array<[number, number]> = []
  for (let i = 0; i < sortedCuts.length - 1; i += 1) {
    const segStart = sortedCuts[i]!
    const segEnd = sortedCuts[i + 1]!
    let pos = segStart
    while (pos < segEnd) {
      const nxt = Math.min(segEnd, pos + MAX_FRAME_BEATS)
      slices.push([pos, nxt])
      pos = nxt
    }
  }

  if (slices.length > MAX_COMPILED_SLICES) {
    throw new TimelineCompilerError(
      'ERR-STAND-TIMELINE-LIMIT-EXCEEDED',
      `จำนวนช่วงหลังคอมไพล์ (${slices.length}) เกินเพดาน ${MAX_COMPILED_SLICES} ช่วง`,
    )
  }

  // 4. Budget Components (2) & (3) BEFORE materializing frames/cues
  workOps += activeSeats.length * slices.length
  if (workOps > MAX_WORK_OPS) {
    throw new TimelineCompilerError(
      'ERR-STAND-TIMELINE-LIMIT-EXCEEDED',
      `ปริมาณงานคอมไพล์เกินเพดาน ${MAX_WORK_OPS} seat operations`,
    )
  }

  const sliceStarts = slices.map((s) => s[0])
  for (const iv of intervals) {
    const lo = bisectLeft(sliceStarts, iv.startBeat)
    const hi = bisectLeft(sliceStarts, iv.endBeat)
    workOps += iv.seats.size * Math.max(0, hi - lo)
    if (workOps > MAX_WORK_OPS) {
      throw new TimelineCompilerError(
        'ERR-STAND-TIMELINE-LIMIT-EXCEEDED',
        `ปริมาณงานคอมไพล์เกินเพดาน ${MAX_WORK_OPS} seat operations`,
      )
    }
  }

  // 5. Two-register reducer evaluation per slice
  const baseHeld = new Map<string, Partial<Record<Hand, CompilerMove>>>()
  const effectiveHeld = new Map<string, Partial<Record<Hand, CompilerMove>>>()
  for (const s of activeSeats) {
    baseHeld.set(s, {})
    effectiveHeld.set(s, {})
  }

  // Index intervals descending by precedence (order_index, track_id, clip_id)
  const intervalsByPrecedence = [...intervals].sort((a, b) => {
    if (a.trackOrder !== b.trackOrder) return b.trackOrder - a.trackOrder
    const tCmp = compareCodePoints(b.trackId, a.trackId)
    if (tCmp !== 0) return tCmp
    return compareCodePoints(b.clipId, a.clipId)
  })

  const cuesOut: CompiledCue[] = []
  const framesOut: Record<string, string>[] = []

  let baseIdx = 0
  let lyricIdx = 0

  for (let sliceIdx = 0; sliceIdx < slices.length; sliceIdx += 1) {
    const [sStart, sEnd] = slices[sliceIdx]!
    while (baseIdx + 1 < baseSpans.length && baseSpans[baseIdx]![1] <= sStart) {
      baseIdx += 1
    }
    const [bStart, , baseClip] = baseSpans[baseIdx]!
    const isBaseStart = sStart === bStart

    while (lyricIdx < survivingLyrics.length && survivingLyrics[lyricIdx]![1] <= sStart) {
      lyricIdx += 1
    }
    let activeLyric: LyricTimelineBlock | null = null
    if (lyricIdx < survivingLyrics.length) {
      const [lbS, lbE, lbObj] = survivingLyrics[lyricIdx]!
      if (lbS <= sStart && sStart < lbE) {
        activeLyric = lbObj
      }
    }

    if (isBaseStart && !baseClip.movement_confirmed) {
      issuesAll.push(
        makeIssue({
          severity: 'error',
          code: 'MOVEMENT_UNCONFIRMED',
          slice_index: sliceIdx,
          beat: sStart,
          message: `คลิปหลัก '${baseClip.id}' ยังไม่ได้ตรวจท่าจากต้นฉบับ`,
        }),
      )
    }

    const activeIvs = intervalsByPrecedence.filter(
      (iv) => iv.startBeat <= sStart && sStart < iv.endBeat,
    )

    // winnersBySeat: seat -> hand -> [resolvedMove, isAuthoredEdge]
    const winnersBySeat = new Map<string, Partial<Record<Hand, [CompilerMove, boolean]>>>()
    const winnerTrackBySeatHand = new Map<string, string>()
    const overlayCoveredSeats = new Set<string>()

    for (const iv of activeIvs) {
      const isIvEdge = sStart === iv.startBeat && !iv.isContinuation
      const ivSeatsSorted = [...iv.seats].sort(compareSeats)
      for (const seat of ivSeatsSorted) {
        const resolvedOv = resolveValidatedMove(iv.move, seat, equipment)
        if (resolvedOv === null) {
          if (sStart === iv.startBeat) {
            issuesAll.push(
              makeIssue({
                severity: 'error',
                code: 'EQUIPMENT_MISMATCH',
                slice_index: sliceIdx,
                beat: sStart,
                seat,
                track_ids: [iv.trackId],
                message: `ที่นั่ง ${seat} ไม่มีอุปกรณ์ ${iv.move.item} (${iv.move.state}) ในมือ${iv.move.hand}`,
              }),
            )
          }
          continue
        }

        let seatWinners = winnersBySeat.get(seat)
        if (!seatWinners) {
          seatWinners = {}
          winnersBySeat.set(seat, seatWinners)
        }
        const hand = resolvedOv.hand
        const conflictTracks: string[] = []
        if (hand === 'สองมือ') {
          for (const existingH of HAND_ORDER) {
            if (seatWinners[existingH] !== undefined) {
              conflictTracks.push(winnerTrackBySeatHand.get(`${seat}|${existingH}`)!)
            }
          }
        } else {
          if (seatWinners[hand] !== undefined) {
            conflictTracks.push(winnerTrackBySeatHand.get(`${seat}|${hand}`)!)
          }
          if (seatWinners['สองมือ'] !== undefined) {
            conflictTracks.push(winnerTrackBySeatHand.get(`${seat}|สองมือ`)!)
          }
        }

        if (conflictTracks.length > 0) {
          const uniqueWinners = [...new Set(conflictTracks)].sort(compareCodePoints)
          for (const wt of uniqueWinners) {
            const pair = [wt, iv.trackId].sort(compareCodePoints)
            issuesAll.push(
              makeIssue({
                severity: 'error',
                code: 'HAND_CONFLICT',
                slice_index: sliceIdx,
                beat: sStart,
                seat,
                track_ids: pair,
                message: `ที่นั่ง ${seat} มือ${hand} ชนกันระหว่างแทร็ก ${pair[0]} และ ${pair[1]}`,
              }),
            )
          }
          continue
        }

        seatWinners[hand] = [resolvedOv, isIvEdge]
        winnerTrackBySeatHand.set(`${seat}|${hand}`, iv.trackId)
        overlayCoveredSeats.add(seat)
      }
    }

    const emittedMovesSlice: Record<string, CompilerMove[]> = {}
    const frameColors: Record<string, string> = {}

    for (const seat of activeSeats) {
      const seatBase = baseHeld.get(seat)!
      const seatEff = effectiveHeld.get(seat)!

      // Step A: Update base_held at BaseStateClip start
      const baseAuthoredEdges: Partial<Record<Hand, CompilerMove>> = {}
      const rawMoves = isBaseStart ? baseClip.moves[seat] : undefined
      if (rawMoves !== undefined) {
        const handsInBase = rawMoves.map((m) => m.hand)
        const hasDup = new Set(handsInBase).size !== handsInBase.length
        const hasMixedTwo = rawMoves.length > 1 && handsInBase.includes('สองมือ')
        if (hasDup || hasMixedTwo) {
          issuesAll.push(
            makeIssue({
              severity: 'error',
              code: 'HAND_DUPLICATE',
              slice_index: sliceIdx,
              beat: sStart,
              seat,
              message: `ที่นั่ง ${seat} มีคำสั่งมือซ้ำหรือใช้สองมือร่วมกับมือเดี่ยว`,
            }),
          )
        } else {
          for (const rawM of rawMoves) {
            const resolvedB = resolveValidatedMove(rawM, seat, equipment)
            if (resolvedB === null) {
              issuesAll.push(
                makeIssue({
                  severity: 'error',
                  code: 'EQUIPMENT_MISMATCH',
                  slice_index: sliceIdx,
                  beat: sStart,
                  seat,
                  message: `ที่นั่ง ${seat} ไม่มีอุปกรณ์ ${rawM.item} (${rawM.state}) ในมือ${rawM.hand}`,
                }),
              )
              continue
            }
            applyMove(seatBase, resolvedB)
            baseAuthoredEdges[resolvedB.hand] = resolvedB
          }
        }
      }

      // Step B: Compute desired_held + source + visible authored edges
      const desired: Partial<Record<Hand, CompilerMove>> = { ...seatBase }
      const desiredSource: Partial<Record<Hand, 'base' | 'overlay'>> = {}
      for (const h of HAND_ORDER) {
        if (desired[h] !== undefined) desiredSource[h] = 'base'
      }
      let visibleEdges: Partial<Record<Hand, CompilerMove>> = {}

      const seatOv = winnersBySeat.get(seat)
      const hasSeatOv = seatOv !== undefined && Object.keys(seatOv).length > 0
      if (!hasSeatOv) {
        visibleEdges = { ...baseAuthoredEdges }
      } else {
        const ovHasTwo = seatOv['สองมือ'] !== undefined
        for (const bh of HAND_ORDER) {
          const bm = baseAuthoredEdges[bh]
          if (bm === undefined) continue
          if (ovHasTwo || seatOv[bh] !== undefined || bh === 'สองมือ') continue
          visibleEdges[bh] = bm
        }
        for (const h of HAND_ORDER) {
          const ovEntry = seatOv[h]
          if (ovEntry === undefined) continue
          const [ovMove, isOvEdge] = ovEntry
          if (h === 'สองมือ') {
            delete desired['ซ้าย']
            delete desired['ขวา']
            delete desired['สองมือ']
            delete desiredSource['ซ้าย']
            delete desiredSource['ขวา']
            delete desiredSource['สองมือ']
          } else {
            delete desired['สองมือ']
            delete desiredSource['สองมือ']
          }
          if (isEmptySlot(ovMove)) {
            delete desired[h]
            delete desiredSource[h]
          } else {
            desired[h] = ovMove
            desiredSource[h] = 'overlay'
          }
          if (isOvEdge) {
            visibleEdges[h] = ovMove
          }
        }
      }

      // Step C: Compute minimal emitted_moves replaying effective_held -> desired
      const prev = seatEff
      const seatEmitted: CompilerMove[] = []

      const shouldKeepAuthored = (edge: CompilerMove): boolean => {
        if (edge.item === '' || edge.retrigger) return true
        const prevM = prev[edge.hand]
        if (prevM === undefined) return true
        if (!sameHeldState(prevM, edge)) return true
        return prevM.action !== edge.action
      }

      const desiredKeys = HAND_ORDER.filter((h) => desired[h] !== undefined)
      const prevKeys = HAND_ORDER.filter((h) => prev[h] !== undefined)

      if (desired['สองมือ'] !== undefined) {
        const targetTwo = desired['สองมือ']
        const edgeTwo = visibleEdges['สองมือ']
        const prevTwo = prev['สองมือ']
        const stateChanged =
          prevKeys.length !== 1 ||
          prevKeys[0] !== 'สองมือ' ||
          prevTwo === undefined ||
          !sameHeldState(prevTwo, targetTwo)
        if (edgeTwo !== undefined && (stateChanged || shouldKeepAuthored(edgeTwo))) {
          seatEmitted.push(edgeTwo)
        } else if (stateChanged) {
          seatEmitted.push(syntheticRestore(targetTwo, desiredSource['สองมือ'] === 'overlay'))
        }
      } else if (desiredKeys.length === 0) {
        const edgeTwo = visibleEdges['สองมือ']
        if (edgeTwo !== undefined && shouldKeepAuthored(edgeTwo)) {
          seatEmitted.push(edgeTwo)
        } else if (prev['สองมือ'] !== undefined) {
          const singleEdges: CompilerMove[] = []
          for (const h of ['ซ้าย', 'ขวา'] as const) {
            const eh = visibleEdges[h]
            if (eh !== undefined && shouldKeepAuthored(eh)) singleEdges.push(eh)
          }
          if (singleEdges.length > 0) {
            seatEmitted.push(...singleEdges)
          } else {
            seatEmitted.push(syntheticHide('สองมือ'))
          }
        } else {
          for (const h of ['ซ้าย', 'ขวา'] as const) {
            const edgeH = visibleEdges[h]
            if (edgeH !== undefined && shouldKeepAuthored(edgeH)) {
              seatEmitted.push(edgeH)
            } else if (prev[h] !== undefined) {
              seatEmitted.push(syntheticHide(h))
            }
          }
        }
      } else {
        const hadTwo = prev['สองมือ'] !== undefined
        for (const h of ['ซ้าย', 'ขวา'] as const) {
          const targetM = desired[h]
          if (targetM !== undefined) {
            const edgeM = visibleEdges[h]
            const prevM = prev[h]
            const stateChanged =
              hadTwo || prevM === undefined || !sameHeldState(prevM, targetM)
            if (edgeM !== undefined && (stateChanged || shouldKeepAuthored(edgeM))) {
              seatEmitted.push(edgeM)
            } else if (stateChanged) {
              seatEmitted.push(syntheticRestore(targetM, desiredSource[h] === 'overlay'))
            }
          } else {
            const edgeM = visibleEdges[h]
            if (edgeM !== undefined && shouldKeepAuthored(edgeM)) {
              seatEmitted.push(edgeM)
            } else if (prev[h] !== undefined) {
              seatEmitted.push(syntheticHide(h))
            }
          }
        }
      }

      // Step D: Replay seatEmitted onto effective_held[seat]
      for (const em of seatEmitted) {
        applyMove(seatEff, em)
      }
      if (seatEmitted.length > 0) {
        emittedMovesSlice[seat] = seatEmitted
      }
      const color = seatColor(seatEff)
      if (color) {
        frameColors[seat] = color
      }
    }

    // Step E: Check BaseStateClip.targets ONLY on seats NOT covered by active overlay
    const sortedTargetSeats = Object.keys(baseClip.targets).sort(compareSeats)
    for (const seat of sortedTargetSeats) {
      if (overlayCoveredSeats.has(seat)) continue
      const targetColor = baseClip.targets[seat]!
      if (targetColor !== frameColors[seat]) {
        issuesAll.push(
          makeIssue({
            severity: 'error',
            code: 'TARGET_MISMATCH',
            slice_index: sliceIdx,
            beat: sStart,
            seat,
            message: `คิวที่ ${sliceIdx + 1} ที่นั่ง ${seat} ต้องการสี ${targetColor}`,
          }),
        )
      }
    }

    // Lyric/signal resolution (TIMELINE-SPEC §5.3)
    const sig = activeLyric !== null ? activeLyric.text || baseClip.signal : baseClip.signal
    const sigKind: SignalKind = activeLyric !== null ? activeLyric.kind : baseClip.kind
    const sigLine = activeLyric !== null ? activeLyric.line_no : baseClip.line
    const sigHighlight = activeLyric !== null ? activeLyric.highlight : baseClip.highlight

    const startMs = beatToMs(sStart, bpm)
    const endMs = beatToMs(sEnd, bpm)

    const sortedTargets: Record<string, string> = {}
    for (const s of sortedTargetSeats) {
      sortedTargets[s] = baseClip.targets[s]!
    }

    cuesOut.push({
      start_beat: sStart,
      duration_beats: sEnd - sStart,
      start_ms: startMs,
      duration_ms: endMs - startMs,
      signal: sig,
      kind: sigKind,
      line: sigLine,
      highlight: sigHighlight,
      movement_confirmed: baseClip.movement_confirmed,
      moves: emittedMovesSlice,
      targets: sortedTargets,
    })
    framesOut.push(frameColors)
  }

  const fin = finalizeIssues(issuesAll)
  return {
    total_beats: totalBeats,
    total_ms: totalMs,
    pre_roll_ms: preRollMs,
    cues: cuesOut,
    frames: framesOut,
    issues: fin.issues,
    truncated_issues_count: fin.truncated,
    has_errors: fin.hasErrors,
  }
}

export function projectCompiledToSheet(
  title: string,
  bpm: number,
  meter: string,
  lyrics: readonly string[],
  compiled: CompiledTimeline,
): CompilerSheet {
  return {
    title,
    bpm,
    meter,
    lyrics: [...lyrics],
    cues: compiled.cues.map((c) => ({
      signal: c.signal,
      kind: c.kind,
      beats: c.duration_beats,
      line: c.line,
      highlight: c.highlight,
      movement_confirmed: c.movement_confirmed,
      moves: c.moves,
      targets: c.targets,
    })),
  }
}
