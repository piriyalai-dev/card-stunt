/**
 * Pure Advanced NLE Studio Operations สำหรับ Phase 4 (TIMELINE-SPEC §3, §4.1–§4.2, §5.2, §5.6, §7.2).
 *
 * ทุกฟังก์ชันเป็น pure/immutable:
 * - ไม่ mutate เอกสารต้นฉบับ
 * - รักษา continuation invariant บน OverlayTrack ทุกครั้งที่แก้ไขเพื่อไม่ให้เกิด payload 422
 * - บังคับเพดาน canonical (16 overlay tracks, 128 clips/track, 512 total overlay clips, 32 sections)
 * - ใช้ resolveOverlayTargetSeats + expandWaveGroups จาก timelineCompiler.ts เพื่อให้ Bake Wave ตรงกับ compiler 100%
 */

import {
  MAX_CLIPS_PER_TRACK,
  MAX_OVERLAY_TRACKS,
  MAX_SECTIONS,
  MAX_TOTAL_OVERLAY_CLIPS,
  compareCodePoints,
  expandWaveGroups,
  resolveOverlayTargetSeats,
  type BaseStateClip,
  type CompilerEquipment,
  type CompilerLayout,
  type CompilerMove,
  type CompilerMoveInput,
  type Hand,
  type LyricTimelineBlock,
  type OverlayClip,
  type OverlayTrack,
  type SectionColorKey,
  type SignalKind,
  type SongSectionMarker,
  type TargetSelector,
  type TimelineSourceDoc,
  type WaveSpec,
  type ZoneCellInput,
} from '@/lib/stand/timelineCompiler'
import {
  MAX_CLIP_BEATS,
  MIN_CLIP_BEATS,
  addBaseClip,
  computeBaseClipRanges,
  computeBaseHeldAfterClip,
  deleteBaseClip,
  trimBaseClip,
  type StudioOpResult,
} from '@/lib/stand/studioOps'
import type { Move, SavedPattern } from '@/services/stand/rehearsal'

export const MIN_SECTION_BEATS = 1
export const MAX_SECTION_BEATS = 1_024
export const MIN_WAVE_STEP_BEATS = 1
export const MAX_WAVE_STEP_BEATS = 16
export const MIN_WAVE_HOLD_BEATS = 1
export const MAX_WAVE_HOLD_BEATS = 64

const VALID_HANDS = new Set<Hand>(['ซ้าย', 'ขวา', 'สองมือ'])
const HAND_ORDER: readonly Hand[] = ['ซ้าย', 'ขวา', 'สองมือ']
const VALID_SECTION_COLORS = new Set<SectionColorKey>(['red', 'amber', 'blue', 'purple', 'slate'])

export type OverlayClipMutationResult =
  | { ok: true; doc: TimelineSourceDoc; affectedId: string; clearedContinuationIds: string[] }
  | { ok: false; reason: string }

export type BakeWaveResult =
  | {
      ok: true
      doc: TimelineSourceDoc
      affectedTrackIds: string[]
      createdClipIds: string[]
      droppedEmptyGroups: number
    }
  | { ok: false; reason: string }

export type CreatePatternResult =
  | { ok: true; pattern: SavedPattern }
  | { ok: false; reason: string }

function defaultIdFactory(): string {
  if (typeof crypto !== 'undefined' && typeof crypto.randomUUID === 'function') {
    return crypto.randomUUID()
  }
  return `adv-${Date.now()}-${Math.random().toString(36).slice(2, 10)}`
}

function clampInt(value: number, min: number, max: number): number {
  const n = Math.trunc(Number.isFinite(value) ? value : min)
  return Math.max(min, Math.min(max, n))
}

function clampStartBeat(value: number): number {
  const n = Math.trunc(Number.isFinite(value) ? value : 0)
  return Math.max(0, n)
}

function parseSeatCoord(seat: string): [number, number] {
  const parts = seat.split(',')
  return [Number(parts[0] ?? 0), Number(parts[1] ?? 0)]
}

function compareSeats(a: string, b: string): number {
  const [ar, ac] = parseSeatCoord(a)
  const [br, bc] = parseSeatCoord(b)
  if (ar !== br) return ar - br
  return ac - bc
}

function cloneMove(m: CompilerMove): CompilerMove {
  return {
    action: m.action,
    hand: m.hand,
    item: m.item,
    state: m.state,
    appearance: m.appearance,
    visible: m.visible,
    retrigger: m.retrigger,
  }
}

function normalizeMoveInput(input: CompilerMoveInput): CompilerMove {
  return {
    action: input.action.trim(),
    hand: input.hand,
    item: input.item ?? '',
    state: input.state ?? '',
    appearance: input.appearance ?? '',
    visible: input.visible ?? true,
    retrigger: input.retrigger ?? false,
  }
}

function normalizeRawPatternMove(m: Move): CompilerMove | null {
  if (!VALID_HANDS.has(m.hand as Hand)) return null
  const action = (m.action ?? '').trim()
  if (!action) return null
  return {
    action,
    hand: m.hand as Hand,
    item: m.item ?? '',
    state: m.state ?? '',
    appearance: m.appearance ?? '',
    visible: m.visible ?? true,
    retrigger: m.retrigger ?? false,
  }
}

function cloneTargetSelector(t: TargetSelector): TargetSelector {
  return {
    type: t.type,
    zone_id: t.zone_id,
    seats: [...t.seats],
  }
}

function normalizeAndValidateTarget(
  input: TargetSelector,
): { ok: true; value: TargetSelector } | { ok: false; reason: string } {
  if (input.type === 'global') {
    return { ok: true, value: { type: 'global', zone_id: null, seats: [] } }
  }
  if (input.type === 'zone') {
    if (input.zone_id === null || !Number.isFinite(input.zone_id)) {
      return { ok: false, reason: 'กรุณาเลือกโซนเป้าหมาย' }
    }
    return { ok: true, value: { type: 'zone', zone_id: Math.trunc(input.zone_id), seats: [] } }
  }
  const uniqueSeats = [...new Set(input.seats.filter(Boolean))].sort(compareSeats)
  if (uniqueSeats.length === 0) {
    return { ok: false, reason: 'กรุณาเลือกที่นั่งเป้าหมายอย่างน้อย 1 ที่นั่ง' }
  }
  return { ok: true, value: { type: 'seats', zone_id: null, seats: uniqueSeats } }
}

function cloneWaveSpec(w: WaveSpec | null): WaveSpec | null {
  if (!w) return null
  return {
    direction: w.direction,
    step_beats: w.step_beats,
    hold_mode: w.hold_mode,
    hold_beats: w.hold_beats,
  }
}

function normalizeWaveSpec(w: WaveSpec | null | undefined): WaveSpec | null {
  if (!w) return null
  const stepBeats = clampInt(w.step_beats, MIN_WAVE_STEP_BEATS, MAX_WAVE_STEP_BEATS)
  if (w.hold_mode === 'fixed_beats') {
    const holdBeats = clampInt(w.hold_beats ?? 1, MIN_WAVE_HOLD_BEATS, MAX_WAVE_HOLD_BEATS)
    return {
      direction: w.direction,
      step_beats: stepBeats,
      hold_mode: 'fixed_beats',
      hold_beats: holdBeats,
    }
  }
  return {
    direction: w.direction,
    step_beats: stepBeats,
    hold_mode: 'until_clip_end',
    hold_beats: null,
  }
}

function cloneOverlayClip(c: OverlayClip): OverlayClip {
  return {
    id: c.id,
    start_beat: c.start_beat,
    duration_beats: c.duration_beats,
    label: c.label,
    target: cloneTargetSelector(c.target),
    move: cloneMove(c.move),
    wave: cloneWaveSpec(c.wave),
    is_continuation: c.is_continuation,
  }
}

function cloneOverlayTrack(t: OverlayTrack): OverlayTrack {
  return {
    id: t.id,
    name: t.name,
    order_index: t.order_index,
    default_target: cloneTargetSelector(t.default_target),
    muted: t.muted,
    sync_locked: t.sync_locked,
    clips: t.clips.map(cloneOverlayClip),
  }
}

function cloneSectionMarker(s: SongSectionMarker): SongSectionMarker {
  return {
    id: s.id,
    label: s.label,
    start_beat: s.start_beat,
    duration_beats: s.duration_beats,
    color_key: s.color_key,
  }
}

function cloneLyricBlock(b: LyricTimelineBlock): LyricTimelineBlock {
  return {
    id: b.id,
    start_beat: b.start_beat,
    duration_beats: b.duration_beats,
    kind: b.kind,
    line_no: b.line_no,
    text: b.text,
    highlight: b.highlight,
  }
}

function cloneBaseClip(c: BaseStateClip): BaseStateClip {
  const moves: Record<string, CompilerMove[]> = {}
  for (const seat of Object.keys(c.moves).sort(compareSeats)) {
    const list = c.moves[seat]
    if (list && list.length > 0) {
      moves[seat] = list.map(cloneMove)
    }
  }
  const targets: Record<string, string> = {}
  for (const seat of Object.keys(c.targets).sort(compareSeats)) {
    const color = c.targets[seat]
    if (color) targets[seat] = color
  }
  return {
    id: c.id,
    duration_beats: c.duration_beats,
    signal: c.signal,
    kind: c.kind,
    line: c.line,
    highlight: c.highlight,
    movement_confirmed: c.movement_confirmed,
    moves,
    targets,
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

function compareOverlayClips(a: OverlayClip, b: OverlayClip): number {
  return a.start_beat !== b.start_beat ? a.start_beat - b.start_beat : compareCodePoints(a.id, b.id)
}

function compareOverlayTracks(a: OverlayTrack, b: OverlayTrack): number {
  return a.order_index !== b.order_index
    ? a.order_index - b.order_index
    : compareCodePoints(a.id, b.id)
}

export function countTotalOverlayClips(doc: TimelineSourceDoc): number {
  let total = 0
  for (const t of doc.overlay_tracks) {
    total += t.clips.length
  }
  return total
}

export function sortOverlayTracksByPrecedence(tracks: readonly OverlayTrack[]): OverlayTrack[] {
  return tracks.map(cloneOverlayTrack).sort(compareOverlayTracks)
}

// ── Continuation Invariant Reconciliation (TIMELINE-SPEC §4.2 #6) ────────────

/**
 * ตรวจและล้าง is_continuation บนคลิปที่ไม่ตรงเงื่อนไขต่อจากคลิปก่อนหน้าบนแทร็กเดียวกัน
 * (ตรงกับ validateTimelineReferences ใน timelineCompiler.ts และ timeline_compiler.py 100%)
 */
export function reconcileTrackContinuations(track: OverlayTrack): {
  track: OverlayTrack
  clearedIds: string[]
} {
  const ordered = track.clips.map(cloneOverlayClip).sort(compareOverlayClips)
  const clearedIds: string[] = []
  let prev: OverlayClip | null = null

  for (const clip of ordered) {
    if (clip.is_continuation) {
      const valid =
        prev !== null &&
        prev.start_beat + prev.duration_beats === clip.start_beat &&
        prev.wave === null &&
        clip.wave === null &&
        sameTargetSelector(prev.target, clip.target) &&
        sameMove(prev.move, clip.move)
      if (!valid) {
        clip.is_continuation = false
        clearedIds.push(clip.id)
      }
    }
    prev = clip
  }

  return {
    track: {
      ...cloneOverlayTrack(track),
      clips: ordered,
    },
    clearedIds,
  }
}

// ── Overlay Track Operations (TIMELINE-SPEC §3, §5.4, §7.2) ──────────────────

export function addOverlayTrack(
  doc: TimelineSourceDoc,
  opts: Partial<{
    name: string
    default_target: TargetSelector
    muted: boolean
    sync_locked: boolean
  }> = {},
  idFactory: () => string = defaultIdFactory,
): StudioOpResult {
  if (doc.overlay_tracks.length >= MAX_OVERLAY_TRACKS) {
    return {
      ok: false,
      reason: `ไม่สามารถเพิ่มแทร็กท่าเสริมได้ เนื่องจากครบเพดานสูงสุด ${MAX_OVERLAY_TRACKS} แทร็กแล้ว`,
    }
  }
  const targetCheck = normalizeAndValidateTarget(
    opts.default_target ?? { type: 'global', zone_id: null, seats: [] },
  )
  if (!targetCheck.ok) return targetCheck

  const maxOrder = doc.overlay_tracks.reduce(
    (max, t) => (t.order_index > max ? t.order_index : max),
    -1,
  )
  const trackId = idFactory()
  const name =
    (opts.name ?? `แทร็กเสริม ${doc.overlay_tracks.length + 1}`).trim().slice(0, 120) ||
    `แทร็กเสริม ${doc.overlay_tracks.length + 1}`

  const nextTrack: OverlayTrack = {
    id: trackId,
    name,
    order_index: maxOrder + 1,
    default_target: targetCheck.value,
    muted: opts.muted ?? false,
    sync_locked: opts.sync_locked ?? true,
    clips: [],
  }

  return {
    ok: true,
    doc: {
      ...doc,
      overlay_tracks: [...doc.overlay_tracks.map(cloneOverlayTrack), nextTrack],
    },
    affectedId: trackId,
  }
}

export function updateOverlayTrack(
  doc: TimelineSourceDoc,
  trackId: string,
  patch: Partial<Pick<OverlayTrack, 'name' | 'default_target' | 'muted' | 'sync_locked'>>,
): StudioOpResult {
  const idx = doc.overlay_tracks.findIndex((t) => t.id === trackId)
  if (idx < 0) {
    return { ok: false, reason: 'ไม่พบแทร็กท่าเสริมที่ต้องการแก้ไข' }
  }
  const tracks = doc.overlay_tracks.map(cloneOverlayTrack)
  const target = tracks[idx]!

  if (patch.name !== undefined) {
    const trimmed = patch.name.trim().slice(0, 120)
    if (!trimmed) {
      return { ok: false, reason: 'ชื่อแทร็กท่าเสริมต้องไม่ว่าง' }
    }
    target.name = trimmed
  }
  if (patch.default_target !== undefined) {
    const check = normalizeAndValidateTarget(patch.default_target)
    if (!check.ok) return check
    target.default_target = check.value
  }
  if (patch.muted !== undefined) target.muted = patch.muted
  if (patch.sync_locked !== undefined) target.sync_locked = patch.sync_locked

  return {
    ok: true,
    doc: { ...doc, overlay_tracks: tracks },
    affectedId: trackId,
  }
}

/**
 * จัดลำดับความสำคัญของแทร็กท่าเสริม (index ต่ำ = ความสำคัญล่าง, index สูง = ความสำคัญบนชนะเมื่อชนกัน)
 */
export function reorderOverlayTrack(
  doc: TimelineSourceDoc,
  trackId: string,
  targetIndex: number,
): TimelineSourceDoc {
  const sorted = sortOverlayTracksByPrecedence(doc.overlay_tracks)
  const fromIdx = sorted.findIndex((t) => t.id === trackId)
  if (fromIdx < 0) return doc
  const clampedTarget = clampInt(targetIndex, 0, Math.max(0, sorted.length - 1))
  if (fromIdx === clampedTarget) return doc

  const [moved] = sorted.splice(fromIdx, 1)
  sorted.splice(clampedTarget, 0, moved!)
  const normalized = sorted.map((t, idx) => ({ ...t, order_index: idx }))
  return { ...doc, overlay_tracks: normalized }
}

export function deleteOverlayTrack(doc: TimelineSourceDoc, trackId: string): TimelineSourceDoc {
  if (!doc.overlay_tracks.some((t) => t.id === trackId)) return doc
  return {
    ...doc,
    overlay_tracks: doc.overlay_tracks
      .filter((t) => t.id !== trackId)
      .map(cloneOverlayTrack),
  }
}

// ── Overlay Clip Operations (TIMELINE-SPEC §3, §4.2 #4/#6, §7.2) ─────────────

export interface AddOverlayClipInput {
  start_beat?: number
  duration_beats?: number
  label?: string
  target?: TargetSelector
  move: CompilerMoveInput
  wave?: WaveSpec | null
}

export function addOverlayClip(
  doc: TimelineSourceDoc,
  trackId: string,
  input: AddOverlayClipInput,
  idFactory: () => string = defaultIdFactory,
): OverlayClipMutationResult {
  const trackIdx = doc.overlay_tracks.findIndex((t) => t.id === trackId)
  if (trackIdx < 0) {
    return { ok: false, reason: 'ไม่พบแทร็กท่าเสริมที่ต้องการเพิ่มคลิป' }
  }
  const sourceTrack = doc.overlay_tracks[trackIdx]!
  if (sourceTrack.clips.length >= MAX_CLIPS_PER_TRACK) {
    return {
      ok: false,
      reason: `แทร็ก '${sourceTrack.name}' มีคลิปครบเพดาน ${MAX_CLIPS_PER_TRACK} คลิปแล้ว`,
    }
  }
  if (countTotalOverlayClips(doc) >= MAX_TOTAL_OVERLAY_CLIPS) {
    return {
      ok: false,
      reason: `จำนวนคลิปท่าเสริมรวมทั้งเพลงครบเพดาน ${MAX_TOTAL_OVERLAY_CLIPS} คลิปแล้ว`,
    }
  }

  const targetCheck = normalizeAndValidateTarget(input.target ?? sourceTrack.default_target)
  if (!targetCheck.ok) return targetCheck

  const move = normalizeMoveInput(input.move)
  if (!move.action) {
    return { ok: false, reason: 'กรุณาระบุคำสั่งท่าสำหรับคลิปเสริม' }
  }

  const clipId = idFactory()
  const newClip: OverlayClip = {
    id: clipId,
    start_beat: clampStartBeat(input.start_beat ?? 0),
    duration_beats: clampInt(input.duration_beats ?? 4, MIN_CLIP_BEATS, MAX_CLIP_BEATS),
    label: (input.label ?? '').trim(),
    target: targetCheck.value,
    move,
    wave: normalizeWaveSpec(input.wave ?? null),
    is_continuation: false,
  }

  const tracks = doc.overlay_tracks.map(cloneOverlayTrack)
  const updatedTrack = tracks[trackIdx]!
  updatedTrack.clips.push(newClip)
  const reconciled = reconcileTrackContinuations(updatedTrack)
  tracks[trackIdx] = reconciled.track

  return {
    ok: true,
    doc: { ...doc, overlay_tracks: tracks },
    affectedId: clipId,
    clearedContinuationIds: reconciled.clearedIds,
  }
}

export function updateOverlayClip(
  doc: TimelineSourceDoc,
  trackId: string,
  clipId: string,
  patch: Partial<{
    start_beat: number
    duration_beats: number
    label: string
    target: TargetSelector
    move: CompilerMoveInput
    wave: WaveSpec | null
    is_continuation: boolean
  }>,
): OverlayClipMutationResult {
  const trackIdx = doc.overlay_tracks.findIndex((t) => t.id === trackId)
  if (trackIdx < 0) {
    return { ok: false, reason: 'ไม่พบแทร็กท่าเสริมที่ต้องการแก้ไข' }
  }
  const tracks = doc.overlay_tracks.map(cloneOverlayTrack)
  const track = tracks[trackIdx]!
  const clipIdx = track.clips.findIndex((c) => c.id === clipId)
  if (clipIdx < 0) {
    return { ok: false, reason: 'ไม่พบคลิปเสริมที่ต้องการแก้ไข' }
  }

  const target = track.clips[clipIdx]!
  if (patch.start_beat !== undefined) {
    target.start_beat = clampStartBeat(patch.start_beat)
  }
  if (patch.duration_beats !== undefined) {
    target.duration_beats = clampInt(patch.duration_beats, MIN_CLIP_BEATS, MAX_CLIP_BEATS)
  }
  if (patch.label !== undefined) {
    target.label = patch.label
  }
  if (patch.target !== undefined) {
    const targetCheck = normalizeAndValidateTarget(patch.target)
    if (!targetCheck.ok) return targetCheck
    target.target = targetCheck.value
  }
  if (patch.move !== undefined) {
    const normalizedMove = normalizeMoveInput(patch.move)
    if (!normalizedMove.action) {
      return { ok: false, reason: 'กรุณาระบุคำสั่งท่าสำหรับคลิปเสริม' }
    }
    target.move = normalizedMove
  }
  if (patch.wave !== undefined) {
    target.wave = normalizeWaveSpec(patch.wave)
  }
  if (patch.is_continuation !== undefined) {
    target.is_continuation = patch.is_continuation
  }

  const reconciled = reconcileTrackContinuations(track)
  tracks[trackIdx] = reconciled.track

  return {
    ok: true,
    doc: { ...doc, overlay_tracks: tracks },
    affectedId: clipId,
    clearedContinuationIds: reconciled.clearedIds,
  }
}

export function moveOverlayClip(
  doc: TimelineSourceDoc,
  trackId: string,
  clipId: string,
  nextStartBeat: number,
): TimelineSourceDoc {
  const res = updateOverlayClip(doc, trackId, clipId, {
    start_beat: clampStartBeat(nextStartBeat),
  })
  return res.ok ? res.doc : doc
}

/** Trim ขอบขวาของ OverlayClip โดยไม่แตะต้อง move (TIMELINE-SPEC §4.2 #4) */
export function trimOverlayClip(
  doc: TimelineSourceDoc,
  trackId: string,
  clipId: string,
  nextDurationBeats: number,
): TimelineSourceDoc {
  const res = updateOverlayClip(doc, trackId, clipId, {
    duration_beats: clampInt(nextDurationBeats, MIN_CLIP_BEATS, MAX_CLIP_BEATS),
  })
  return res.ok ? res.doc : doc
}

/** Trim ขอบซ้ายของ OverlayClip โดยคง endBeat เดิมและไม่แตะต้อง move (TIMELINE-SPEC §4.2 #4) */
export function trimOverlayClipLeft(
  doc: TimelineSourceDoc,
  trackId: string,
  clipId: string,
  nextStartBeat: number,
): TimelineSourceDoc {
  const track = doc.overlay_tracks.find((t) => t.id === trackId)
  const clip = track?.clips.find((c) => c.id === clipId)
  if (!clip) return doc

  const endBeat = clip.start_beat + clip.duration_beats
  const minAllowedStart = Math.max(0, endBeat - MAX_CLIP_BEATS)
  const maxAllowedStart = endBeat - MIN_CLIP_BEATS
  const clampedStart = clampInt(nextStartBeat, minAllowedStart, maxAllowedStart)
  const nextDuration = endBeat - clampedStart

  const res = updateOverlayClip(doc, trackId, clipId, {
    start_beat: clampedStart,
    duration_beats: nextDuration,
  })
  return res.ok ? res.doc : doc
}

export function deleteOverlayClip(
  doc: TimelineSourceDoc,
  trackId: string,
  clipId: string,
): TimelineSourceDoc {
  const trackIdx = doc.overlay_tracks.findIndex((t) => t.id === trackId)
  if (trackIdx < 0) return doc
  const sourceTrack = doc.overlay_tracks[trackIdx]!
  if (!sourceTrack.clips.some((c) => c.id === clipId)) return doc

  const tracks = doc.overlay_tracks.map(cloneOverlayTrack)
  tracks[trackIdx]!.clips = tracks[trackIdx]!.clips.filter((c) => c.id !== clipId)
  tracks[trackIdx] = reconcileTrackContinuations(tracks[trackIdx]!).track
  return { ...doc, overlay_tracks: tracks }
}

/**
 * Split (✂) บน OverlayClip (TIMELINE-SPEC §4.2 #6):
 * - ถ้า wave != null -> ปฏิเสธเด็ดขาด (ต้องปรับขอบหรือกด Bake Wave ก่อน)
 * - ถ้า wave == null -> แบ่งเป็น [start, split) และ [split, end) โดยครึ่งหลัง is_continuation = true
 *   (แม้ move.retrigger == true ก็ไม่ยิงคำสั่งซ้ำที่รอยต่อ)
 */
export function splitOverlayClipAtBeat(
  doc: TimelineSourceDoc,
  trackId: string,
  clipId: string,
  splitBeat: number,
  idFactory: () => string = defaultIdFactory,
): StudioOpResult {
  const trackIdx = doc.overlay_tracks.findIndex((t) => t.id === trackId)
  if (trackIdx < 0) {
    return { ok: false, reason: 'ไม่พบแทร็กท่าเสริมที่ต้องการแบ่งครึ่ง' }
  }
  const sourceTrack = doc.overlay_tracks[trackIdx]!
  const clipIdx = sourceTrack.clips.findIndex((c) => c.id === clipId)
  if (clipIdx < 0) {
    return { ok: false, reason: 'ไม่พบคลิปเสริมที่ต้องการแบ่งครึ่ง' }
  }
  const clip = sourceTrack.clips[clipIdx]!

  if (clip.wave !== null) {
    return {
      ok: false,
      reason:
        'ไม่สามารถแบ่งครึ่งคลิปเวฟโดยตรงได้ กรุณาปรับขอบคลิป หรือกด "แตกเวฟเป็นคลิปแยก (Bake Wave)" ก่อน',
    }
  }

  if (sourceTrack.clips.length >= MAX_CLIPS_PER_TRACK) {
    return {
      ok: false,
      reason: `แทร็ก '${sourceTrack.name}' มีคลิปครบเพดาน ${MAX_CLIPS_PER_TRACK} คลิปแล้ว`,
    }
  }
  if (countTotalOverlayClips(doc) >= MAX_TOTAL_OVERLAY_CLIPS) {
    return {
      ok: false,
      reason: `จำนวนคลิปท่าเสริมรวมทั้งเพลงครบเพดาน ${MAX_TOTAL_OVERLAY_CLIPS} คลิปแล้ว`,
    }
  }

  const beatInt = Math.trunc(splitBeat)
  const k = beatInt - clip.start_beat
  if (k < MIN_CLIP_BEATS || k >= clip.duration_beats) {
    return {
      ok: false,
      reason: 'ต้องวางหัวอ่านภายในช่วงบีตของคลิปเสริม (ไม่ชิดขอบซ้ายหรือขวาสุด) เพื่อแบ่งครึ่ง',
    }
  }

  const first = cloneOverlayClip(clip)
  first.duration_beats = k

  const secondId = idFactory()
  const second: OverlayClip = {
    id: secondId,
    start_beat: clip.start_beat + k,
    duration_beats: clip.duration_beats - k,
    label: clip.label,
    target: cloneTargetSelector(clip.target),
    move: cloneMove(clip.move),
    wave: null,
    is_continuation: true,
  }

  const tracks = doc.overlay_tracks.map(cloneOverlayTrack)
  tracks[trackIdx]!.clips.splice(clipIdx, 1, first, second)
  tracks[trackIdx] = reconcileTrackContinuations(tracks[trackIdx]!).track

  return {
    ok: true,
    doc: { ...doc, overlay_tracks: tracks },
    affectedId: secondId,
  }
}

// ── Bake Wave (TIMELINE-SPEC §4.2 #6 & §5.2) ─────────────────────────────────

function overlapsAnyClip(clips: readonly OverlayClip[], startBeat: number, endBeat: number): boolean {
  for (const c of clips) {
    const cEnd = c.start_beat + c.duration_beats
    if (startBeat < cEnd && c.start_beat < endBeat) return true
  }
  return false
}

/**
 * แตกคลิปเวฟเป็นคลิปปกติลงแทร็กไม่ซ้อนทับจำนวนน้อยที่สุด (<= 16 แทร็ก, รักษาลำดับความสำคัญเทียบแทร็กอื่น)
 * ปฏิเสธก่อนแก้เอกสารหากเกินเพดาน 16 แทร็ก, 128 คลิป/แทร็ก หรือ 512 คลิปรวม
 */
export function bakeWaveOverlayClip(
  doc: TimelineSourceDoc,
  trackId: string,
  clipId: string,
  ctx: {
    layout: CompilerLayout
    zonesById?: Record<number, ZoneCellInput[]> | null
  },
  idFactory: () => string = defaultIdFactory,
): BakeWaveResult {
  const sourceTrack = doc.overlay_tracks.find((t) => t.id === trackId)
  if (!sourceTrack) {
    return { ok: false, reason: 'ไม่พบแทร็กท่าเสริมที่มีคลิปเวฟนี้' }
  }
  const waveClip = sourceTrack.clips.find((c) => c.id === clipId)
  if (!waveClip) {
    return { ok: false, reason: 'ไม่พบคลิปเวฟที่ต้องการแตก' }
  }
  if (waveClip.wave === null) {
    return { ok: false, reason: 'คลิปที่เลือกไม่ใช่คลิปเวฟ' }
  }

  const activeSeats = resolveOverlayTargetSeats(waveClip.target, ctx.layout, ctx.zonesById)
  if (activeSeats.length === 0) {
    return { ok: false, reason: 'ไม่พบที่นั่งเป้าหมายที่ใช้งานได้สำหรับแตกเวฟ' }
  }

  const totalBeats = doc.main_clips.reduce((acc, c) => acc + c.duration_beats, 0)
  const shouldClampToSong = totalBeats > 0 && waveClip.start_beat < totalBeats
  const rawGroups = expandWaveGroups(waveClip, activeSeats, ctx.layout)

  const bakedClips: OverlayClip[] = []
  let droppedEmptyGroups = 0
  const baseLabel = waveClip.label.trim() || 'เวฟ'

  for (let g = 0; g < rawGroups.length; g += 1) {
    const [rawStart, rawEnd, groupSeats] = rawGroups[g]!
    const subStart = shouldClampToSong ? Math.max(0, Math.min(totalBeats, rawStart)) : rawStart
    const subEnd = shouldClampToSong ? Math.max(0, Math.min(totalBeats, rawEnd)) : rawEnd
    if (subStart >= subEnd || groupSeats.length === 0) {
      droppedEmptyGroups += 1
      continue
    }
    bakedClips.push({
      id: idFactory(),
      start_beat: subStart,
      duration_beats: subEnd - subStart,
      label: `${baseLabel} #${g + 1}`,
      target: {
        type: 'seats',
        zone_id: null,
        seats: [...groupSeats].sort(compareSeats),
      },
      move: cloneMove(waveClip.move),
      wave: null,
      is_continuation: false,
    })
  }

  if (bakedClips.length === 0) {
    return { ok: false, reason: 'ช่วงเวลาของคลิปเวฟสั้นเกินไป ไม่มีกลุ่มย่อยที่ใช้งานได้' }
  }

  const nextTotalClips = countTotalOverlayClips(doc) - 1 + bakedClips.length
  if (nextTotalClips > MAX_TOTAL_OVERLAY_CLIPS) {
    return {
      ok: false,
      reason: `ไม่สามารถแตกเวฟได้ เพราะจำนวนคลิปเสริมรวม ${nextTotalClips} คลิป เกินเพดาน ${MAX_TOTAL_OVERLAY_CLIPS} คลิป`,
    }
  }

  // Greedy first-fit interval packing: lane 0 reuses sourceTrack minus waveClip
  const otherClips = sourceTrack.clips
    .filter((c) => c.id !== clipId)
    .map(cloneOverlayClip)
  const lanes: OverlayClip[][] = [otherClips]

  for (const baked of bakedClips) {
    const bakedEnd = baked.start_beat + baked.duration_beats
    let placed = false
    for (const lane of lanes) {
      if (
        lane.length < MAX_CLIPS_PER_TRACK &&
        !overlapsAnyClip(lane, baked.start_beat, bakedEnd)
      ) {
        lane.push(baked)
        placed = true
        break
      }
    }
    if (!placed) {
      lanes.push([baked])
    }
  }

  const extraTracks = lanes.length - 1
  if (doc.overlay_tracks.length + extraTracks > MAX_OVERLAY_TRACKS) {
    return {
      ok: false,
      reason: `ไม่สามารถแตกเวฟได้ เพราะต้องใช้แทร็กรวม ${doc.overlay_tracks.length + extraTracks} แทร็ก ซึ่งเกินเพดานสูงสุด ${MAX_OVERLAY_TRACKS} แทร็ก`,
    }
  }
  for (const lane of lanes) {
    if (lane.length > MAX_CLIPS_PER_TRACK) {
      return {
        ok: false,
        reason: `ไม่สามารถแตกเวฟได้ เพราะจำนวนคลิปต่อแทร็กเกินเพดาน ${MAX_CLIPS_PER_TRACK} คลิป`,
      }
    }
  }

  // Insert sibling lanes right alongside sourceTrack in (order_index, id) order and re-normalize order_index
  const sortedTracks = sortOverlayTracksByPrecedence(doc.overlay_tracks)
  const sourceIdx = sortedTracks.findIndex((t) => t.id === trackId)
  const lane0Track = reconcileTrackContinuations({
    ...cloneOverlayTrack(sourceTrack),
    clips: lanes[0]!,
  }).track

  const affectedTrackIds: string[] = [lane0Track.id]
  const siblingTracks: OverlayTrack[] = []
  for (let i = 1; i < lanes.length; i += 1) {
    const siblingId = idFactory()
    affectedTrackIds.push(siblingId)
    siblingTracks.push(
      reconcileTrackContinuations({
        id: siblingId,
        name: `${sourceTrack.name} (เวฟ ${i + 1})`.slice(0, 120),
        order_index: sourceTrack.order_index,
        default_target: cloneTargetSelector(sourceTrack.default_target),
        muted: sourceTrack.muted,
        sync_locked: sourceTrack.sync_locked,
        clips: lanes[i]!,
      }).track,
    )
  }

  sortedTracks.splice(sourceIdx, 1, lane0Track, ...siblingTracks)
  const reindexed = sortedTracks.map((t, idx) => ({ ...t, order_index: idx }))

  return {
    ok: true,
    doc: { ...doc, overlay_tracks: reindexed },
    affectedTrackIds,
    createdClipIds: bakedClips.map((c) => c.id),
    droppedEmptyGroups,
  }
}

// ── SongSectionMarker Operations (TIMELINE-SPEC §3, §5.1, §7.2) ──────────────

export function addSectionMarker(
  doc: TimelineSourceDoc,
  input: Partial<Omit<SongSectionMarker, 'id'>> = {},
  idFactory: () => string = defaultIdFactory,
): StudioOpResult {
  if (doc.sections.length >= MAX_SECTIONS) {
    return {
      ok: false,
      reason: `ไม่สามารถเพิ่มมาร์กเกอร์ท่อนเพลงได้ เนื่องจากครบเพดานสูงสุด ${MAX_SECTIONS} รายการแล้ว`,
    }
  }
  const sectionId = idFactory()
  const label =
    (input.label ?? `ท่อน ${doc.sections.length + 1}`).trim().slice(0, 80) ||
    `ท่อน ${doc.sections.length + 1}`
  const colorKey: SectionColorKey =
    input.color_key && VALID_SECTION_COLORS.has(input.color_key) ? input.color_key : 'slate'

  const marker: SongSectionMarker = {
    id: sectionId,
    label,
    start_beat: clampStartBeat(input.start_beat ?? 0),
    duration_beats: clampInt(input.duration_beats ?? 8, MIN_SECTION_BEATS, MAX_SECTION_BEATS),
    color_key: colorKey,
  }

  return {
    ok: true,
    doc: {
      ...doc,
      sections: [...doc.sections.map(cloneSectionMarker), marker],
    },
    affectedId: sectionId,
  }
}

export function updateSectionMarker(
  doc: TimelineSourceDoc,
  sectionId: string,
  patch: Partial<Omit<SongSectionMarker, 'id'>>,
): TimelineSourceDoc {
  const idx = doc.sections.findIndex((s) => s.id === sectionId)
  if (idx < 0) return doc
  const sections = doc.sections.map(cloneSectionMarker)
  const target = sections[idx]!

  if (patch.label !== undefined) {
    const trimmed = patch.label.trim().slice(0, 80)
    if (trimmed) target.label = trimmed
  }
  if (patch.start_beat !== undefined) {
    target.start_beat = clampStartBeat(patch.start_beat)
  }
  if (patch.duration_beats !== undefined) {
    target.duration_beats = clampInt(patch.duration_beats, MIN_SECTION_BEATS, MAX_SECTION_BEATS)
  }
  if (patch.color_key !== undefined && VALID_SECTION_COLORS.has(patch.color_key)) {
    target.color_key = patch.color_key
  }

  return { ...doc, sections }
}

export function moveSectionMarker(
  doc: TimelineSourceDoc,
  sectionId: string,
  nextStartBeat: number,
): TimelineSourceDoc {
  return updateSectionMarker(doc, sectionId, { start_beat: clampStartBeat(nextStartBeat) })
}

export function trimSectionMarker(
  doc: TimelineSourceDoc,
  sectionId: string,
  nextDurationBeats: number,
): TimelineSourceDoc {
  return updateSectionMarker(doc, sectionId, {
    duration_beats: clampInt(nextDurationBeats, MIN_SECTION_BEATS, MAX_SECTION_BEATS),
  })
}

export function deleteSectionMarker(doc: TimelineSourceDoc, sectionId: string): TimelineSourceDoc {
  if (!doc.sections.some((s) => s.id === sectionId)) return doc
  return {
    ...doc,
    sections: doc.sections.filter((s) => s.id !== sectionId).map(cloneSectionMarker),
  }
}

// ── SavedPattern Snapshot & Copy-on-Apply (TIMELINE-SPEC §3) ─────────────────

/**
 * สร้าง SavedPattern Snapshot จาก BaseStateClip ปัจจุบัน (เก็บ base_held ด้วย retrigger=false + targets)
 * กรองเฉพาะที่นั่งใน validSeats (ถ้ามี) เพื่อไม่ให้ติด ERR-STAND-CLIP-TARGET-INVALID
 */
export function createPatternFromBaseClip(
  doc: TimelineSourceDoc,
  clipId: string,
  opts: {
    name: string
    category?: string
    kit?: Partial<CompilerEquipment> | null
    validSeats?: ReadonlySet<string>
  },
  idFactory: () => string = defaultIdFactory,
  nowIso: string = new Date().toISOString(),
): CreatePatternResult {
  const name = opts.name.trim().slice(0, 120)
  if (!name) {
    return { ok: false, reason: 'กรุณากรอกชื่อแพทเทิร์น' }
  }
  const idx = doc.main_clips.findIndex((c) => c.id === clipId)
  if (idx < 0) {
    return { ok: false, reason: 'ไม่พบคิวหลักที่ต้องการบันทึกเป็นแพทเทิร์น' }
  }
  const clip = doc.main_clips[idx]!
  const heldBySeat = computeBaseHeldAfterClip(doc.main_clips, idx, opts.kit)
  const moves: Record<string, Move[]> = {}

  for (const seat of [...heldBySeat.keys()].sort(compareSeats)) {
    if (opts.validSeats && !opts.validSeats.has(seat)) continue
    const reg = heldBySeat.get(seat)
    if (!reg) continue
    const list: Move[] = []
    for (const h of HAND_ORDER) {
      const m = reg[h]
      if (m) {
        list.push({
          ...cloneMove(m),
          retrigger: false,
        })
      }
    }
    if (list.length > 0) {
      moves[seat] = list
    }
  }

  const targets: Record<string, string> = {}
  for (const seat of Object.keys(clip.targets).sort(compareSeats)) {
    if (opts.validSeats && !opts.validSeats.has(seat)) continue
    const color = clip.targets[seat]
    if (color) targets[seat] = color
  }

  if (Object.keys(moves).length === 0 && Object.keys(targets).length === 0) {
    return { ok: false, reason: 'คิวนี้ยังไม่มีคำสั่งท่าหรือสีเป้าหมายสำหรับบันทึกเป็นแพทเทิร์น' }
  }

  return {
    ok: true,
    pattern: {
      id: idFactory(),
      name,
      category: (opts.category ?? '').trim().slice(0, 80),
      moves,
      targets,
      created_at: nowIso,
    },
  }
}

/**
 * วาง SavedPattern ลง BaseStateClip แบบ Copy-on-Apply (deep-clone snapshot แยกขาดจากคลัง)
 * - mode === 'replace' (ค่าเริ่มต้น): แทนที่ moves และ targets ของคิวด้วยแพทเทิร์น
 * - mode === 'merge': แปะทับเฉพาะที่นั่งที่มีอยู่ในแพทเทิร์น โดยคงที่นั่งอื่นของคิวไว้
 */
export function applyPatternToBaseClip(
  doc: TimelineSourceDoc,
  clipId: string,
  pattern: SavedPattern,
  opts: {
    mode?: 'replace' | 'merge'
    validSeats?: ReadonlySet<string>
  } = {},
): StudioOpResult {
  const idx = doc.main_clips.findIndex((c) => c.id === clipId)
  if (idx < 0) {
    return { ok: false, reason: 'ไม่พบคิวหลักที่ต้องการวางแพทเทิร์น' }
  }
  const mode = opts.mode ?? 'replace'
  const clips = doc.main_clips.map(cloneBaseClip)
  const target = clips[idx]!

  const nextMoves: Record<string, CompilerMove[]> = mode === 'merge' ? { ...target.moves } : {}
  for (const seat of Object.keys(pattern.moves).sort(compareSeats)) {
    if (opts.validSeats && !opts.validSeats.has(seat)) continue
    const rawList = pattern.moves[seat] ?? []
    const normalized: CompilerMove[] = []
    for (const raw of rawList) {
      const m = normalizeRawPatternMove(raw)
      if (m) normalized.push(m)
    }
    if (normalized.length > 0) {
      nextMoves[seat] = normalized.sort(
        (a, b) => HAND_ORDER.indexOf(a.hand) - HAND_ORDER.indexOf(b.hand),
      )
    }
  }

  const nextTargets: Record<string, string> = mode === 'merge' ? { ...target.targets } : {}
  for (const seat of Object.keys(pattern.targets).sort(compareSeats)) {
    if (opts.validSeats && !opts.validSeats.has(seat)) continue
    const color = pattern.targets[seat]
    if (color) nextTargets[seat] = color
  }

  target.moves = nextMoves
  target.targets = nextTargets

  return {
    ok: true,
    doc: { ...doc, main_clips: clips },
    affectedId: clipId,
  }
}

// ── Ripple Edit, Rolling Trim & Sync-Lock (TIMELINE-SPEC §5.6) ───────────────

export interface RippledInterval {
  start_beat: number
  duration_beats: number
}

/**
 * กฎ Ripple Edit สำหรับหนึ่งช่วง [startBeat, startBeat + durationBeats) เทียบกับการแก้ [rangeStart, pivotEnd) ด้วย deltaBeats
 * (ตรงตามสูตร TIMELINE-SPEC §5.6 ทุกเคส; คืน null หากเหลือความยาว <= 0)
 */
export function applyRippleToInterval(
  startBeat: number,
  durationBeats: number,
  rangeStart: number,
  pivotEnd: number,
  deltaBeats: number,
  maxDuration = MAX_CLIP_BEATS,
): RippledInterval | null {
  if (deltaBeats === 0) {
    return { start_beat: startBeat, duration_beats: durationBeats }
  }
  const s = startBeat
  const e = startBeat + durationBeats
  const P = pivotEnd
  const shiftedP = P + deltaBeats

  // 1. ก่อนช่วงแก้: คงเดิม
  if (e <= rangeStart || (deltaBeats > 0 && e <= P) || (deltaBeats < 0 && e <= shiftedP)) {
    return { start_beat: s, duration_beats: durationBeats }
  }

  // 2. หลังจุดอ้างอิง (s >= P): เลื่อนตาม delta
  if (s >= P) {
    return {
      start_beat: Math.max(0, s + deltaBeats),
      duration_beats: durationBeats,
    }
  }

  // 3. คร่อมช่วงที่แก้ (s < P และ e > min(P, P + delta))
  if (deltaBeats > 0) {
    return {
      start_beat: s,
      duration_beats: Math.min(maxDuration, durationBeats + deltaBeats),
    }
  }

  const overlapRemoved = Math.max(0, Math.min(e, P) - Math.max(s, shiftedP))
  const nextDuration = durationBeats - overlapRemoved
  if (nextDuration <= 0) return null
  const nextStart = Math.max(0, Math.min(s, shiftedP))
  return {
    start_beat: nextStart,
    duration_beats: Math.min(maxDuration, nextDuration),
  }
}

export function applyRippleToSyncedTracks(
  doc: TimelineSourceDoc,
  rangeStart: number,
  pivotEnd: number,
  deltaBeats: number,
  opts: { rippleSections?: boolean } = {},
): TimelineSourceDoc {
  if (deltaBeats === 0) return doc

  const nextLyrics: LyricTimelineBlock[] = doc.lyric_sync_locked
    ? doc.lyric_blocks.reduce<LyricTimelineBlock[]>((acc, block) => {
        const res = applyRippleToInterval(
          block.start_beat,
          block.duration_beats,
          rangeStart,
          pivotEnd,
          deltaBeats,
          MAX_CLIP_BEATS,
        )
        if (res) {
          acc.push({
            ...cloneLyricBlock(block),
            start_beat: res.start_beat,
            duration_beats: res.duration_beats,
          })
        }
        return acc
      }, [])
    : doc.lyric_blocks.map(cloneLyricBlock)

  const nextTracks: OverlayTrack[] = doc.overlay_tracks.map((track) => {
    if (!track.sync_locked) return cloneOverlayTrack(track)
    const rippledClips: OverlayClip[] = []
    for (const clip of track.clips) {
      const res = applyRippleToInterval(
        clip.start_beat,
        clip.duration_beats,
        rangeStart,
        pivotEnd,
        deltaBeats,
        MAX_CLIP_BEATS,
      )
      if (res) {
        rippledClips.push({
          ...cloneOverlayClip(clip),
          start_beat: res.start_beat,
          duration_beats: res.duration_beats,
        })
      }
    }
    return reconcileTrackContinuations({
      ...cloneOverlayTrack(track),
      clips: rippledClips,
    }).track
  })

  const shouldRippleSections = opts.rippleSections ?? true
  const nextSections: SongSectionMarker[] = shouldRippleSections
    ? doc.sections.reduce<SongSectionMarker[]>((acc, sec) => {
        const res = applyRippleToInterval(
          sec.start_beat,
          sec.duration_beats,
          rangeStart,
          pivotEnd,
          deltaBeats,
          MAX_SECTION_BEATS,
        )
        if (res) {
          acc.push({
            ...cloneSectionMarker(sec),
            start_beat: res.start_beat,
            duration_beats: res.duration_beats,
          })
        }
        return acc
      }, [])
    : doc.sections.map(cloneSectionMarker)

  return {
    ...doc,
    lyric_blocks: nextLyrics,
    overlay_tracks: nextTracks,
    sections: nextSections,
  }
}

export function setLyricSyncLocked(doc: TimelineSourceDoc, locked: boolean): TimelineSourceDoc {
  if (doc.lyric_sync_locked === locked) return doc
  return { ...doc, lyric_sync_locked: locked }
}

/** Ripple Trim บน BaseStateClip: ปรับความยาวคลิปฐานและเลื่อน/ปรับแทร็กที่ sync_locked ตาม TIMELINE-SPEC §5.6 */
export function rippleTrimBaseClip(
  doc: TimelineSourceDoc,
  clipId: string,
  nextDurationBeats: number,
): TimelineSourceDoc {
  const ranges = computeBaseClipRanges(doc.main_clips)
  const found = ranges.find((r) => r.clip.id === clipId)
  if (!found) return doc

  const clampedNext = clampInt(nextDurationBeats, MIN_CLIP_BEATS, MAX_CLIP_BEATS)
  const delta = clampedNext - found.clip.duration_beats
  if (delta === 0) return doc

  const trimmed = trimBaseClip(doc, clipId, clampedNext)
  return applyRippleToSyncedTracks(trimmed, found.startBeat, found.endBeat, delta)
}

/** Ripple Insert บน BaseStateClip: แทรกคิวใหม่และเลื่อนแทร็กที่ sync_locked หลังจุดแทรก */
export function rippleAddBaseClip(
  doc: TimelineSourceDoc,
  opts: Partial<{
    duration_beats: number
    signal: string
    kind: SignalKind
    line: number | null
    highlight: string
    movement_confirmed: boolean
    insertAfterId: string | null
  }> = {},
  idFactory: () => string = defaultIdFactory,
): { doc: TimelineSourceDoc; clipId: string } {
  const ranges = computeBaseClipRanges(doc.main_clips)
  let pivot = ranges.length > 0 ? ranges[ranges.length - 1]!.endBeat : 0
  if (opts.insertAfterId) {
    const afterRange = ranges.find((r) => r.clip.id === opts.insertAfterId)
    if (afterRange) pivot = afterRange.endBeat
  }

  const added = addBaseClip(doc, opts, idFactory)
  const insertedClip = added.doc.main_clips.find((c) => c.id === added.clipId)
  const delta = insertedClip?.duration_beats ?? 0
  return {
    doc: applyRippleToSyncedTracks(added.doc, pivot, pivot, delta),
    clipId: added.clipId,
  }
}

/** Ripple Delete บน BaseStateClip: ลบคิวหลักและหด/เลื่อนแทร็กที่ sync_locked ตาม TIMELINE-SPEC §5.6 */
export function rippleDeleteBaseClip(doc: TimelineSourceDoc, clipId: string): TimelineSourceDoc {
  const ranges = computeBaseClipRanges(doc.main_clips)
  const found = ranges.find((r) => r.clip.id === clipId)
  if (!found) return doc

  const deleted = deleteBaseClip(doc, clipId)
  return applyRippleToSyncedTracks(
    deleted,
    found.startBeat,
    found.endBeat,
    -found.clip.duration_beats,
  )
}

/**
 * Rolling Trim ขอบติดกันของ main_clips[i] และ main_clips[i+1] (TIMELINE-SPEC §5.6):
 * ปรับซ้าย +delta, ขวา -delta (บังคับทั้งสองฝั่งอยู่ใน 1..512 บีต), ความยาวรวมคงเดิม และแทร็กอื่นไม่ขยับ
 */
export function rollingTrimBaseClips(
  doc: TimelineSourceDoc,
  leftClipId: string,
  deltaBeats: number,
): TimelineSourceDoc {
  const idx = doc.main_clips.findIndex((c) => c.id === leftClipId)
  if (idx < 0 || idx + 1 >= doc.main_clips.length) return doc

  const left = doc.main_clips[idx]!
  const right = doc.main_clips[idx + 1]!
  const minDelta = Math.max(MIN_CLIP_BEATS - left.duration_beats, right.duration_beats - MAX_CLIP_BEATS)
  const maxDelta = Math.min(MAX_CLIP_BEATS - left.duration_beats, right.duration_beats - MIN_CLIP_BEATS)
  const clampedDelta = clampInt(deltaBeats, minDelta, maxDelta)
  if (clampedDelta === 0) return doc

  const clips = doc.main_clips.map(cloneBaseClip)
  clips[idx]!.duration_beats = left.duration_beats + clampedDelta
  clips[idx + 1]!.duration_beats = right.duration_beats - clampedDelta
  return { ...doc, main_clips: clips }
}
