import { addBaseClip, computeBaseClipRanges, deleteBaseClip, reorderBaseClip, trimBaseClip } from './studioOps'
import { rippleAddBaseClip, rippleDeleteBaseClip, rippleTrimBaseClip, rollingTrimBaseClips } from './studioAdvancedOps'
import type { CompilerEquipment, TimelineSourceDoc } from './timelineCompiler'

export type DefaultTimingEdit =
  | { kind: 'add'; afterId: string | null }
  | { kind: 'trim'; clipId: string; duration: number }
  | { kind: 'delete'; clipId: string }
  | { kind: 'reorder'; clipId: string; index: number }

export type TimingChoice = 'normal' | 'ripple' | 'rolling'

interface TimedPart {
  key: string
  name: string
  start: number
  duration: number
}

export interface TimingOption {
  choice: TimingChoice
  doc: TimelineSourceDoc
  total: number
  effects: string[]
  mainDurations: { left: number; right: number } | null
}

export interface DefaultTimingPlan {
  source: TimelineSourceDoc
  cueId: string | null
  createdId: string | null
  boundary: number
  requiresReview: boolean
  options: TimingOption[]
}

function timedParts(doc: TimelineSourceDoc): TimedPart[] {
  return [
    ...doc.lyric_blocks.map((block) => ({ key: `lyric:${block.id}`, name: `คำร้อง ${block.text || ''}`.trim(), start: block.start_beat, duration: block.duration_beats })),
    ...doc.sections.map((section) => ({ key: `section:${section.id}`, name: `ท่อนเพลง ${section.label}`, start: section.start_beat, duration: section.duration_beats })),
    ...doc.overlay_tracks.flatMap((track) => track.clips.map((clip) => ({
      key: `overlay:${track.id}:${clip.id}`, name: `${clip.wave ? 'ท่าเวฟ' : 'ท่าเสริม'} ${clip.label || track.name}`, start: clip.start_beat, duration: clip.duration_beats,
    }))),
  ]
}

function alignment(part: TimedPart, ranges: ReturnType<typeof computeBaseClipRanges>): string {
  const end = part.start + part.duration
  return JSON.stringify(ranges.flatMap((range) => {
    const start = Math.max(part.start, range.startBeat)
    const overlapEnd = Math.min(end, range.endBeat)
    return start < overlapEnd ? [[range.clip.id, start - range.startBeat, overlapEnd - range.startBeat]] : []
  }))
}

function describeOption(
  choice: TimingChoice,
  doc: TimelineSourceDoc,
  previous: TimedPart[],
  originalRanges: ReturnType<typeof computeBaseClipRanges>,
  mainDurations: TimingOption['mainDurations'] = null,
): TimingOption {
  const ranges = computeBaseClipRanges(doc.main_clips)
  const total = ranges[ranges.length - 1]?.endBeat ?? 0
  const current = new Map(timedParts(doc).map((part) => [part.key, part]))
  const effects: string[] = []
  for (const before of previous) {
    const after = current.get(before.key)
    if (!after) {
      effects.push(`${before.name} · ถูกนำออกทั้งหมด`)
      continue
    }
    current.delete(before.key)
    const changes: string[] = []
    if (before.start !== after.start) changes.push(`ย้ายจากจังหวะ ${before.start + 1} ไป ${after.start + 1}`)
    if (before.duration !== after.duration) changes.push(`ความยาว ${before.duration} → ${after.duration} จังหวะ`)
    if (before.start === after.start && alignment(before, originalRanges) !== alignment(after, ranges)) {
      changes.push(`ยังเริ่มที่จังหวะ ${after.start + 1} แต่ตรงกับท่าเชียร์ต่างจากเดิม`)
    }
    if (after.start + after.duration > total) changes.push(`เลยจบเพลง ${after.start + after.duration - total} จังหวะ`)
    if (changes.length) effects.push(`${before.name} · ${changes.join(' · ')}`)
  }
  for (const part of current.values()) effects.push(`${part.name} · เพิ่มช่วงที่จังหวะ ${part.start + 1} (${part.duration} จังหวะ)`)
  return { choice, doc, total, effects, mainDurations }
}

export function preflightDefaultTiming(
  source: TimelineSourceDoc,
  edit: DefaultTimingEdit,
  kit: Partial<CompilerEquipment> | null,
  idFactory: () => string,
): DefaultTimingPlan {
  const originalRanges = computeBaseClipRanges(source.main_clips)
  const cueId = edit.kind === 'add' ? edit.afterId : edit.clipId
  const range = originalRanges.find((candidate) => candidate.clip.id === cueId)
  const boundary = edit.kind === 'add' || edit.kind === 'trim'
    ? range?.endBeat ?? originalRanges[originalRanges.length - 1]?.endBeat ?? 0
    : range?.startBeat ?? 0
  const previous = timedParts(source)
  let createdId: string | null = null
  let normal = source
  let ripple = source
  let rolling = source
  if (edit.kind === 'add') {
    const id = idFactory()
    const opts = { duration_beats: 8, insertAfterId: edit.afterId, signal: `ท่าที่ ${source.main_clips.length + 1}` }
    const result = addBaseClip(source, opts, () => id)
    normal = result.doc
    createdId = result.clipId
    ripple = rippleAddBaseClip(source, opts, () => id).doc
  } else if (edit.kind === 'trim' && range) {
    normal = trimBaseClip(source, edit.clipId, edit.duration)
    if (normal.main_clips[range.index]?.duration_beats === range.clip.duration_beats) normal = source
    ripple = rippleTrimBaseClip(source, edit.clipId, edit.duration)
    rolling = rollingTrimBaseClips(source, edit.clipId, edit.duration - range.clip.duration_beats)
  } else if (edit.kind === 'delete') {
    normal = deleteBaseClip(source, edit.clipId)
    ripple = rippleDeleteBaseClip(source, edit.clipId)
  } else if (edit.kind === 'reorder') {
    normal = reorderBaseClip(source, edit.clipId, edit.index, kit)
  }

  const normalOption = describeOption('normal', normal, previous, originalRanges)
  const rippleOption = ripple !== source ? describeOption('ripple', ripple, previous, originalRanges) : null
  const durations = range && rolling !== source ? {
    left: rolling.main_clips[range.index]!.duration_beats,
    right: rolling.main_clips[range.index + 1]!.duration_beats,
  } : null
  const options = [normalOption]
  if (rippleOption) options.push(rippleOption)
  if (durations) options.push(describeOption('rolling', rolling, previous, originalRanges, durations))
  return {
    source, cueId, createdId, boundary, options,
    requiresReview: normal !== source && Boolean(normalOption.effects.length || rippleOption?.effects.length),
  }
}
