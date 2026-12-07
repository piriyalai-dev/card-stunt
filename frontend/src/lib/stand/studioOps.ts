/**
 * Pure NLE Studio Operations สำหรับ Stand Studio MVP (Phase 3B, TIMELINE-SPEC §4.2, ADR-018/019).
 *
 * ทุกฟังก์ชันเป็น pure/immutable:
 * - ไม่ mutate เอกสารต้นฉบับ
 * - คงค่า overlay_tracks, sections และ lyric_sync_locked เดิมครบถ้วนเสมอ (lossless สำหรับเพลง Phase 4+)
 * - บังคับกฎ Split (ไม่สั่งท่าซ้ำ), Duplicate (snapshot base_held), และ strict Merge (ADR-019 Finding #5)
 */

import type {
  BaseStateClip,
  CompiledTimeline,
  CompilerEquipment,
  CompilerMove,
  CompilerMoveInput,
  Hand,
  LyricTimelineBlock,
  SignalKind,
  TimelineSourceDoc,
} from '@/lib/stand/timelineCompiler'

export const MIN_CLIP_BEATS = 1
export const MAX_CLIP_BEATS = 512

const SINGLE_HANDS = ['ซ้าย', 'ขวา'] as const
const HAND_ORDER: readonly Hand[] = [...SINGLE_HANDS, 'สองมือ']
type HeldHands = Partial<Record<Hand, CompilerMove>>

export interface BaseClipRange {
  clip: BaseStateClip
  index: number
  startBeat: number
  endBeat: number
}

export type StudioOpResult =
  | { ok: true; doc: TimelineSourceDoc; affectedId: string }
  | { ok: false; reason: string }

export interface AmbiguousSeatMatch {
  seat: string
  options: CompilerMove[]
}

export interface TargetMatchResult {
  doc: TimelineSourceDoc
  autoMatched: number
  ambiguous: AmbiguousSeatMatch[]
  impossible: number
}

function defaultIdFactory(): string {
  if (typeof crypto !== 'undefined' && typeof crypto.randomUUID === 'function') {
    return crypto.randomUUID()
  }
  return `clip-${Date.now()}-${Math.random().toString(36).slice(2, 10)}`
}

function clampDurationBeats(value: number): number {
  const n = Math.trunc(Number.isFinite(value) ? value : MIN_CLIP_BEATS)
  return Math.max(MIN_CLIP_BEATS, Math.min(MAX_CLIP_BEATS, n))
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

function normalizeMove(input: CompilerMoveInput): CompilerMove {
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

function cloneMovesRecord(moves: Record<string, CompilerMove[]>): Record<string, CompilerMove[]> {
  const out: Record<string, CompilerMove[]> = {}
  for (const seat of Object.keys(moves).sort(compareSeats)) {
    const list = moves[seat]
    if (list && list.length > 0) {
      out[seat] = list.map(cloneMove)
    }
  }
  return out
}

function cloneTargetsRecord(targets: Record<string, string>): Record<string, string> {
  const out: Record<string, string> = {}
  for (const seat of Object.keys(targets).sort(compareSeats)) {
    const color = targets[seat]
    if (color !== undefined && color !== '') {
      out[seat] = color
    }
  }
  return out
}

function cloneBaseClip(clip: BaseStateClip): BaseStateClip {
  return {
    id: clip.id,
    duration_beats: clip.duration_beats,
    signal: clip.signal,
    kind: clip.kind,
    line: clip.line,
    highlight: clip.highlight,
    movement_confirmed: clip.movement_confirmed,
    moves: cloneMovesRecord(clip.moves),
    targets: cloneTargetsRecord(clip.targets),
  }
}

function cloneLyricBlock(block: LyricTimelineBlock): LyricTimelineBlock {
  return {
    id: block.id,
    start_beat: block.start_beat,
    duration_beats: block.duration_beats,
    kind: block.kind,
    line_no: block.line_no,
    text: block.text,
    highlight: block.highlight,
  }
}

function withMainClips(doc: TimelineSourceDoc, mainClips: BaseStateClip[]): TimelineSourceDoc {
  return {
    ...doc,
    main_clips: mainClips,
  }
}

function withLyricBlocks(
  doc: TimelineSourceDoc,
  lyricBlocks: LyricTimelineBlock[],
): TimelineSourceDoc {
  return {
    ...doc,
    lyric_blocks: lyricBlocks,
  }
}

function isEmptySlot(move: CompilerMove): boolean {
  return move.item === '' && move.state === '' && move.appearance === '' && move.visible === false
}

function applyHandRegister(held: HeldHands, move: CompilerMove): void {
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

function resolveMoveAppearance(
  move: CompilerMove,
  seat: string,
  kit?: Partial<CompilerEquipment> | null,
): CompilerMove | null {
  if (!move.item) return cloneMove(move)
  if (!kit) return cloneMove(move)
  const items = kit.items ?? {}
  const seats = kit.seats ?? {}
  const itemDef = Object.prototype.hasOwnProperty.call(items, move.item)
    ? items[move.item]
    : undefined
  const holdings = seats[seat] ?? []
  if (
    !itemDef ||
    !Object.prototype.hasOwnProperty.call(itemDef.states, move.state) ||
    !holdings.some((h) => h.item === move.item && h.hand === move.hand)
  ) {
    return null
  }
  return {
    ...cloneMove(move),
    appearance: itemDef.states[move.state]!,
  }
}

function equalTargets(a: Record<string, string>, b: Record<string, string>): boolean {
  const keysA = Object.keys(a).filter((k) => Boolean(a[k]))
  const keysB = Object.keys(b).filter((k) => Boolean(b[k]))
  if (keysA.length !== keysB.length) return false
  for (const k of keysA) {
    if (a[k] !== b[k]) return false
  }
  return true
}

// ── Range & Lookup Helpers ───────────────────────────────────────────────────

/** คำนวณช่วงบีต [startBeat, endBeat) ของแต่ละ BaseStateClip แบบเรียงต่อกันจาก beat 0 */
export function computeBaseClipRanges(mainClips: readonly BaseStateClip[]): BaseClipRange[] {
  const ranges: BaseClipRange[] = []
  let cursor = 0
  for (let i = 0; i < mainClips.length; i += 1) {
    const clip = mainClips[i]!
    const endBeat = cursor + clip.duration_beats
    ranges.push({ clip, index: i, startBeat: cursor, endBeat })
    cursor = endBeat
  }
  return ranges
}

/** หา BaseStateClip ที่ครอบบีตที่กำหนด (บีตก่อน 0 คืนคลิปแรก, บีตเกินท้ายคืนคลิปสุดท้าย) */
export function findBaseClipAtBeat(
  mainClips: readonly BaseStateClip[],
  beat: number,
): BaseClipRange | null {
  if (mainClips.length === 0) return null
  const ranges = computeBaseClipRanges(mainClips)
  if (beat <= 0) return ranges[0] ?? null
  for (const r of ranges) {
    if (beat >= r.startBeat && beat < r.endBeat) return r
  }
  return ranges[ranges.length - 1] ?? null
}

/** หา slice index ใน CompiledTimeline สำหรับ playheadBeat (รองรับ pre-roll < 0 -> slice 0) */
export function findSliceIndexAtBeat(compiled: CompiledTimeline | null, beat: number): number {
  if (!compiled || compiled.cues.length === 0) return -1
  if (beat < 0) return 0
  for (let i = 0; i < compiled.cues.length; i += 1) {
    const cue = compiled.cues[i]!
    if (beat >= cue.start_beat && beat < cue.start_beat + cue.duration_beats) {
      return i
    }
  }
  return compiled.cues.length - 1
}

/** สร้าง TimelineSourceDoc v1 เริ่มต้นสำหรับเพลงใหม่ใน Studio */
export function createInitialStudioDoc(
  defaultBeats = 8,
  idFactory: () => string = defaultIdFactory,
): TimelineSourceDoc {
  return {
    schema_version: 1,
    ticks_per_beat: 1,
    main_clips: [
      {
        id: idFactory(),
        duration_beats: clampDurationBeats(defaultBeats),
        signal: 'คิว 1',
        kind: 'นับ',
        line: null,
        highlight: '',
        movement_confirmed: true,
        moves: {},
        targets: {},
      },
    ],
    lyric_blocks: [],
    lyric_sync_locked: true,
    overlay_tracks: [],
    sections: [],
  }
}

// ── BaseStateClip Operations (TIMELINE-SPEC §4.2) ────────────────────────────

export function addBaseClip(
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
  const clipId = idFactory()
  const nextIndex = doc.main_clips.length + 1
  const clip: BaseStateClip = {
    id: clipId,
    duration_beats: clampDurationBeats(opts.duration_beats ?? 8),
    signal: (opts.signal ?? `คิว ${nextIndex}`).trim() || `คิว ${nextIndex}`,
    kind: opts.kind ?? 'นับ',
    line: opts.line ?? null,
    highlight: opts.highlight ?? '',
    movement_confirmed: opts.movement_confirmed ?? true,
    moves: {},
    targets: {},
  }
  const clips = doc.main_clips.map(cloneBaseClip)
  if (opts.insertAfterId) {
    const idx = clips.findIndex((c) => c.id === opts.insertAfterId)
    if (idx >= 0) {
      clips.splice(idx + 1, 0, clip)
      return { doc: withMainClips(doc, clips), clipId }
    }
  }
  clips.push(clip)
  return { doc: withMainClips(doc, clips), clipId }
}

export function updateBaseClipMeta(
  doc: TimelineSourceDoc,
  clipId: string,
  patch: Partial<
    Pick<
      BaseStateClip,
      'duration_beats' | 'signal' | 'kind' | 'line' | 'highlight' | 'movement_confirmed'
    >
  >,
): TimelineSourceDoc {
  const idx = doc.main_clips.findIndex((c) => c.id === clipId)
  if (idx < 0) return doc
  const orig = doc.main_clips[idx]!
  const nextDuration =
    patch.duration_beats !== undefined
      ? clampDurationBeats(patch.duration_beats)
      : orig.duration_beats
  const nextSignal = patch.signal !== undefined ? patch.signal : orig.signal
  const nextKind = patch.kind !== undefined ? patch.kind : orig.kind
  const nextLine = patch.line !== undefined ? patch.line : orig.line
  const nextHighlight = patch.highlight !== undefined ? patch.highlight : orig.highlight
  const nextConfirmed =
    patch.movement_confirmed !== undefined ? patch.movement_confirmed : orig.movement_confirmed

  if (
    nextDuration === orig.duration_beats &&
    nextSignal === orig.signal &&
    nextKind === orig.kind &&
    nextLine === orig.line &&
    nextHighlight === orig.highlight &&
    nextConfirmed === orig.movement_confirmed
  ) {
    return doc
  }

  const clips = doc.main_clips.slice()
  clips[idx] = {
    ...orig,
    duration_beats: nextDuration,
    signal: nextSignal,
    kind: nextKind,
    line: nextLine,
    highlight: nextHighlight,
    movement_confirmed: nextConfirmed,
  }
  return withMainClips(doc, clips)
}

/** Trim ความยาว BaseStateClip โดยไม่แตะต้อง moves (TIMELINE-SPEC §4.2 #4) */
export function trimBaseClip(
  doc: TimelineSourceDoc,
  clipId: string,
  nextDurationBeats: number,
): TimelineSourceDoc {
  return updateBaseClipMeta(doc, clipId, {
    duration_beats: clampDurationBeats(nextDurationBeats),
  })
}

export function reorderBaseClip(
  doc: TimelineSourceDoc,
  clipId: string,
  targetIndex: number,
  kit?: Partial<CompilerEquipment> | null,
): TimelineSourceDoc {
  const fromIdx = doc.main_clips.findIndex((c) => c.id === clipId)
  if (fromIdx < 0) return doc
  const clampedTarget = Math.max(0, Math.min(doc.main_clips.length - 1, Math.trunc(targetIndex)))
  if (fromIdx === clampedTarget) return doc
  const clips = doc.main_clips.map(cloneBaseClip)
  const [moved] = clips.splice(fromIdx, 1)
  clips.splice(clampedTarget, 0, moved!)
  // Materialize the moved clip's original picture against the new incoming state.
  const original = computeBaseHeldAfterClip(doc.main_clips, fromIdx, kit)
  const relocated = computeBaseHeldAfterClip(clips, clampedTarget, kit)
  preserveMovedPicture(moved!, original, relocated, kit)
  return withMainClips(doc, clips)
}

export function deleteBaseClip(doc: TimelineSourceDoc, clipId: string): TimelineSourceDoc {
  if (!doc.main_clips.some((c) => c.id === clipId)) return doc
  return withMainClips(
    doc,
    doc.main_clips.filter((c) => c.id !== clipId).map(cloneBaseClip),
  )
}

/**
 * Split (✂) บน BaseStateClip ที่บีตสัมบูรณ์ splitBeat (TIMELINE-SPEC §4.2 #1):
 * - A1 คง id, moves และ targets เดิม (ยาว k = splitBeat - startBeat)
 * - A2 ตั้ง moves = {} (ค้างท่าต่อเนื่อง ไม่สั่งท่าซ้ำ) และคง targets/metadata เดิม (ยาว d - k)
 */
export function splitBaseClipAtBeat(
  doc: TimelineSourceDoc,
  clipId: string,
  splitBeat: number,
  idFactory: () => string = defaultIdFactory,
): StudioOpResult {
  const ranges = computeBaseClipRanges(doc.main_clips)
  const found = ranges.find((r) => r.clip.id === clipId)
  if (!found) {
    return { ok: false, reason: 'ไม่พบคิวที่ต้องการแบ่งครึ่ง' }
  }
  const beatInt = Math.trunc(splitBeat)
  const k = beatInt - found.startBeat
  if (k < MIN_CLIP_BEATS || k >= found.clip.duration_beats) {
    return {
      ok: false,
      reason: 'ต้องวางหัวอ่านภายในช่วงบีตของคิว (ไม่ชิดขอบซ้ายหรือขวาสุด) เพื่อแบ่งครึ่ง',
    }
  }

  const first = cloneBaseClip(found.clip)
  first.duration_beats = k

  const secondId = idFactory()
  const second: BaseStateClip = {
    id: secondId,
    duration_beats: found.clip.duration_beats - k,
    signal: found.clip.signal,
    kind: found.clip.kind,
    line: found.clip.line,
    highlight: found.clip.highlight,
    movement_confirmed: found.clip.movement_confirmed,
    moves: {},
    targets: cloneTargetsRecord(found.clip.targets),
  }

  const clips = doc.main_clips.map(cloneBaseClip)
  clips.splice(found.index, 1, first, second)
  return { ok: true, doc: withMainClips(doc, clips), affectedId: secondId }
}

/**
 * คำนวณสถานะ base_held สะสมของทุกที่นั่ง ณ ท้ายคลิป clipIndex
 * ใช้กฎ hand register เดียวกับ timelineCompiler.ts (TIMELINE-SPEC §4.1)
 */
export function computeBaseHeldAfterClip(
  mainClips: readonly BaseStateClip[],
  clipIndex: number,
  kit?: Partial<CompilerEquipment> | null,
): Map<string, HeldHands> {
  const heldBySeat = new Map<string, HeldHands>()
  const limit = Math.min(clipIndex, mainClips.length - 1)
  for (let i = 0; i <= limit; i += 1) {
    const clip = mainClips[i]!
    for (const seat of Object.keys(clip.moves).sort(compareSeats)) {
      const rawMoves = clip.moves[seat]
      if (!rawMoves || rawMoves.length === 0) continue
      const hands = rawMoves.map((m) => m.hand)
      const hasDup = new Set(hands).size !== hands.length
      const hasMixedTwo = rawMoves.length > 1 && hands.includes('สองมือ')
      if (hasDup || hasMixedTwo) continue

      let seatReg = heldBySeat.get(seat)
      if (!seatReg) {
        seatReg = {}
        heldBySeat.set(seat, seatReg)
      }
      for (const rawMove of rawMoves) {
        const resolved = resolveMoveAppearance(rawMove, seat, kit)
        if (!resolved) continue
        applyHandRegister(seatReg, resolved)
      }
      if (Object.keys(seatReg).length === 0) {
        heldBySeat.delete(seat)
      }
    }
  }
  return heldBySeat
}

function preserveMovedPicture(
  clip: BaseStateClip,
  original: Map<string, HeldHands>,
  relocated: Map<string, HeldHands>,
  kit?: Partial<CompilerEquipment> | null,
): void {
  for (const seat of new Set([...original.keys(), ...relocated.keys()])) {
    const desired = original.get(seat) ?? {}
    const current = relocated.get(seat) ?? {}
    const authored = clip.moves[seat] ?? []
    const hands = new Set(authored.map((move) => move.hand))
    // Leave invalid authored moves for the compiler to report as written.
    if (hands.size !== authored.length || (hands.has('สองมือ') && hands.size > 1) ||
        authored.some((move) => !resolveMoveAppearance(move, seat, kit))) continue
    const compareHands = desired['สองมือ'] ||
      (current['สองมือ'] && !desired['ซ้าย'] && !desired['ขวา'])
      ? ['สองมือ'] as const
      : SINGLE_HANDS
    const changes: CompilerMove[] = []
    for (const hand of compareHands) {
      const next = desired[hand]
      const prior = current[hand]
      if (hands.has(hand) || (prior?.item === next?.item && prior?.state === next?.state &&
          prior?.appearance === next?.appearance && prior?.visible === next?.visible)) continue
      changes.push(next
        ? { ...next, retrigger: false }
        : { hand, action: 'เก็บท่า', item: '', state: '', appearance: '', visible: false, retrigger: false })
    }
    if (changes.length) clip.moves[seat] = [...authored, ...changes]
  }
}

/**
 * Duplicate บน BaseStateClip (TIMELINE-SPEC §4.2 #2):
 * snapshot สถานะ base_held ณ ท้ายคลิป A ด้วย retrigger=false เพื่อให้ได้ภาพเต็มเมื่อย้ายไปตำแหน่งอื่น
 * และให้ Delta Normalization ตัดคำสั่งซ้ำเมื่อวางติดกับคลิปเดิม
 */
export function duplicateBaseClip(
  doc: TimelineSourceDoc,
  clipId: string,
  kit?: Partial<CompilerEquipment> | null,
  idFactory: () => string = defaultIdFactory,
): StudioOpResult {
  const idx = doc.main_clips.findIndex((c) => c.id === clipId)
  if (idx < 0) {
    return { ok: false, reason: 'ไม่พบคิวที่ต้องการคัดลอก' }
  }
  const source = doc.main_clips[idx]!
  const heldBySeat = computeBaseHeldAfterClip(doc.main_clips, idx, kit)
  const snapshotMoves: Record<string, CompilerMove[]> = {}

  for (const seat of [...heldBySeat.keys()].sort(compareSeats)) {
    const reg = heldBySeat.get(seat)
    if (!reg) continue
    const list: CompilerMove[] = []
    for (const h of HAND_ORDER) {
      const heldMove = reg[h]
      // Itemless moves are always treated as authored edges. The adjacent clip
      // already inherits their state; reorder materializes it if it changes.
      if (heldMove?.item) {
        list.push({
          ...cloneMove(heldMove),
          retrigger: false,
        })
      }
    }
    if (list.length > 0) {
      snapshotMoves[seat] = list
    }
  }

  const copyId = idFactory()
  const copy: BaseStateClip = {
    id: copyId,
    duration_beats: source.duration_beats,
    signal: source.signal,
    kind: source.kind,
    line: source.line,
    highlight: source.highlight,
    movement_confirmed: source.movement_confirmed,
    moves: snapshotMoves,
    targets: cloneTargetsRecord(source.targets),
  }

  const clips = doc.main_clips.map(cloneBaseClip)
  clips.splice(idx + 1, 0, copy)
  return { ok: true, doc: withMainClips(doc, clips), affectedId: copyId }
}

/**
 * ตรวจเงื่อนไข Merge คลิปฐานติดกันอย่างเคร่งครัดตาม TIMELINE-SPEC §4.2 #3 & ADR-019 Finding #5:
 * - คลิปหลังต้องไม่มี authored move ใดๆ
 * - signal, kind, line, highlight, movement_confirmed และ targets ต้องตรงกัน
 * - ความยาวรวมต้องไม่เกิน 512 บีต
 */
export function canMergeBaseClips(
  first: BaseStateClip,
  second: BaseStateClip,
): { ok: true } | { ok: false; reason: string } {
  const secondHasMoves = Object.values(second.moves).some((list) => list.length > 0)
  if (secondHasMoves) {
    return {
      ok: false,
      reason: 'ไม่สามารถรวมคิวได้ เพราะคิวถัดไปมีคำสั่งท่าอยู่ (การรวมจะทำให้คำสั่งท่าหายหรือเลื่อนจังหวะ)',
    }
  }
  if (
    first.signal !== second.signal ||
    first.kind !== second.kind ||
    first.line !== second.line ||
    first.highlight !== second.highlight ||
    first.movement_confirmed !== second.movement_confirmed
  ) {
    return {
      ok: false,
      reason: 'ไม่สามารถรวมคิวได้ เพราะสัญญาณ คำร้อง หรือสถานะยืนยันท่าของสองคิวไม่ตรงกัน',
    }
  }
  if (!equalTargets(first.targets, second.targets)) {
    return {
      ok: false,
      reason: 'ไม่สามารถรวมคิวได้ เพราะสีเป้าหมาย (targets) ของสองคิวไม่ตรงกัน',
    }
  }
  if (first.duration_beats + second.duration_beats > MAX_CLIP_BEATS) {
    return {
      ok: false,
      reason: `ไม่สามารถรวมคิวได้ เพราะความยาวรวมเกิน ${MAX_CLIP_BEATS} บีต`,
    }
  }
  return { ok: true }
}

export function mergeBaseClips(doc: TimelineSourceDoc, firstClipId: string): StudioOpResult {
  const idx = doc.main_clips.findIndex((c) => c.id === firstClipId)
  if (idx < 0 || idx + 1 >= doc.main_clips.length) {
    return { ok: false, reason: 'ไม่มีคิวถัดไปให้รวมกับคิวนี้' }
  }
  const first = doc.main_clips[idx]!
  const second = doc.main_clips[idx + 1]!
  const check = canMergeBaseClips(first, second)
  if (!check.ok) return check

  const merged = cloneBaseClip(first)
  merged.duration_beats = first.duration_beats + second.duration_beats

  const clips = doc.main_clips.map(cloneBaseClip)
  clips.splice(idx, 2, merged)
  return { ok: true, doc: withMainClips(doc, clips), affectedId: merged.id }
}

// ── LyricTimelineBlock Operations ────────────────────────────────────────────

export function addLyricBlock(
  doc: TimelineSourceDoc,
  input: Partial<Omit<LyricTimelineBlock, 'id'>> = {},
  idFactory: () => string = defaultIdFactory,
): { doc: TimelineSourceDoc; blockId: string } {
  const blockId = idFactory()
  const block: LyricTimelineBlock = {
    id: blockId,
    start_beat: clampStartBeat(input.start_beat ?? 0),
    duration_beats: clampDurationBeats(input.duration_beats ?? 4),
    kind: input.kind ?? 'คำร้อง',
    line_no: input.line_no ?? null,
    text: input.text ?? '',
    highlight: input.highlight ?? '',
  }
  const blocks = [...doc.lyric_blocks.map(cloneLyricBlock), block]
  return { doc: withLyricBlocks(doc, blocks), blockId }
}

export function updateLyricBlock(
  doc: TimelineSourceDoc,
  blockId: string,
  patch: Partial<Omit<LyricTimelineBlock, 'id'>>,
): TimelineSourceDoc {
  const idx = doc.lyric_blocks.findIndex((b) => b.id === blockId)
  if (idx < 0) return doc
  const blocks = doc.lyric_blocks.map(cloneLyricBlock)
  const target = blocks[idx]!
  if (patch.start_beat !== undefined) target.start_beat = clampStartBeat(patch.start_beat)
  if (patch.duration_beats !== undefined) {
    target.duration_beats = clampDurationBeats(patch.duration_beats)
  }
  if (patch.kind !== undefined) target.kind = patch.kind
  if (patch.line_no !== undefined) target.line_no = patch.line_no
  if (patch.text !== undefined) target.text = patch.text
  if (patch.highlight !== undefined) target.highlight = patch.highlight
  return withLyricBlocks(doc, blocks)
}

export function moveLyricBlock(
  doc: TimelineSourceDoc,
  blockId: string,
  nextStartBeat: number,
): TimelineSourceDoc {
  return updateLyricBlock(doc, blockId, { start_beat: clampStartBeat(nextStartBeat) })
}

export function trimLyricBlock(
  doc: TimelineSourceDoc,
  blockId: string,
  nextDurationBeats: number,
): TimelineSourceDoc {
  return updateLyricBlock(doc, blockId, {
    duration_beats: clampDurationBeats(nextDurationBeats),
  })
}

export function deleteLyricBlock(doc: TimelineSourceDoc, blockId: string): TimelineSourceDoc {
  if (!doc.lyric_blocks.some((b) => b.id === blockId)) return doc
  return withLyricBlocks(
    doc,
    doc.lyric_blocks.filter((b) => b.id !== blockId).map(cloneLyricBlock),
  )
}

// ── Seat Move & Target Color Authoring Helpers ───────────────────────────────

export function applyMoveToBaseClip(
  doc: TimelineSourceDoc,
  clipId: string,
  seats: readonly string[],
  moveInput: CompilerMoveInput,
): TimelineSourceDoc {
  const idx = doc.main_clips.findIndex((c) => c.id === clipId)
  if (idx < 0 || seats.length === 0) return doc
  const move = normalizeMove(moveInput)
  if (!move.action) return doc

  const clips = doc.main_clips.map(cloneBaseClip)
  const target = clips[idx]!

  for (const seat of seats) {
    const existing = target.moves[seat] ?? []
    const kept = existing.filter(
      (m) => move.hand !== 'สองมือ' && m.hand !== 'สองมือ' && m.hand !== move.hand,
    )
    const nextList = [...kept, cloneMove(move)].sort(
      (a, b) => HAND_ORDER.indexOf(a.hand) - HAND_ORDER.indexOf(b.hand),
    )
    target.moves[seat] = nextList
  }

  return withMainClips(doc, clips)
}

export function clearMovesOnBaseClip(
  doc: TimelineSourceDoc,
  clipId: string,
  seats: readonly string[],
): TimelineSourceDoc {
  const idx = doc.main_clips.findIndex((c) => c.id === clipId)
  if (idx < 0 || seats.length === 0) return doc
  const clips = doc.main_clips.map(cloneBaseClip)
  const target = clips[idx]!
  for (const seat of seats) {
    delete target.moves[seat]
  }
  return withMainClips(doc, clips)
}

export function paintTargetsOnBaseClip(
  doc: TimelineSourceDoc,
  clipId: string,
  seats: readonly string[],
  colorHex: string,
): TimelineSourceDoc {
  const idx = doc.main_clips.findIndex((c) => c.id === clipId)
  if (idx < 0 || seats.length === 0 || !colorHex) return doc
  const clips = doc.main_clips.map(cloneBaseClip)
  const target = clips[idx]!
  for (const seat of seats) {
    target.targets[seat] = colorHex
  }
  return withMainClips(doc, clips)
}

export function clearTargetsOnBaseClip(
  doc: TimelineSourceDoc,
  clipId: string,
  seats: readonly string[],
): TimelineSourceDoc {
  const idx = doc.main_clips.findIndex((c) => c.id === clipId)
  if (idx < 0 || seats.length === 0) return doc
  const clips = doc.main_clips.map(cloneBaseClip)
  const target = clips[idx]!
  for (const seat of seats) {
    delete target.targets[seat]
  }
  return withMainClips(doc, clips)
}

/**
 * จับคู่สีเป้าหมาย (targets) กับอุปกรณ์ประจำที่นั่งบน BaseStateClip (parity กับ LegacyCueSheetDrawer)
 */
export function matchTargetsOnBaseClip(
  doc: TimelineSourceDoc,
  clipId: string,
  seats: readonly string[],
  kit: Partial<CompilerEquipment>,
): TargetMatchResult {
  const idx = doc.main_clips.findIndex((c) => c.id === clipId)
  if (idx < 0) {
    return { doc, autoMatched: 0, ambiguous: [], impossible: 0 }
  }
  const clips = doc.main_clips.map(cloneBaseClip)
  const targetClip = clips[idx]!
  const targetSeats =
    seats.length > 0 ? [...seats] : Object.keys(targetClip.targets).sort(compareSeats)

  const items = kit.items ?? {}
  const seatHoldings = kit.seats ?? {}
  let autoMatched = 0
  let impossible = 0
  const ambiguous: AmbiguousSeatMatch[] = []

  for (const seat of targetSeats) {
    const targetColor = targetClip.targets[seat]
    if (!targetColor) continue

    const options: CompilerMove[] = []
    for (const holding of seatHoldings[seat] ?? []) {
      const def = items[holding.item]
      if (!def) continue
      for (const [face, col] of Object.entries(def.states)) {
        if (col === targetColor) {
          options.push({
            hand: holding.hand,
            item: holding.item,
            state: face,
            action: 'แสดง',
            appearance: col,
            visible: true,
            retrigger: false,
          })
        }
      }
    }

    if (options.length === 1) {
      targetClip.moves[seat] = [options[0]!]
      autoMatched += 1
    } else if (options.length > 1) {
      ambiguous.push({ seat, options })
    } else {
      impossible += 1
    }
  }

  return {
    doc: withMainClips(doc, clips),
    autoMatched,
    ambiguous,
    impossible,
  }
}
