<script setup lang="ts">
import { computed, onBeforeUnmount, ref } from 'vue'
import type { StudioEditMode, StudioEditorMode } from '@/composables/stand/useStudioEditor'
import { MAX_SECTION_BEATS, sortOverlayTracksByPrecedence } from '@/lib/stand/studioAdvancedOps'
import {
  canMergeBaseClips,
  MAX_CLIP_BEATS,
  MIN_CLIP_BEATS,
  type BaseClipRange,
} from '@/lib/stand/studioOps'
import {
  MAX_OVERLAY_TRACKS,
  MAX_SECTIONS,
  beatsPerBar,
  beatToMs,
  type BaseStateClip,
  type CompiledTimeline,
  type OverlayClip,
  type OverlayTrack,
  type SignalKind,
  type SongSectionMarker,
  type TimelineSourceDoc,
} from '@/lib/stand/timelineCompiler'
import type { DashboardZone } from '@/services/stand/rehearsal'

const SIGNAL_KINDS: readonly SignalKind[] = ['นับ', 'คำร้อง', 'กลอง', 'กลองเปลี่ยนเพลง']
const MIN_PX_PER_BEAT = 16
const MAX_PX_PER_BEAT = 64

const props = withDefaults(
  defineProps<{
    doc: TimelineSourceDoc
    clipRanges: readonly BaseClipRange[]
    compiled: CompiledTimeline | null
    bpm: number
    meter: string
    countInBeats: number
    totalBeats: number
    totalMs: number
    playheadBeat: number
    selectedClipId: string
    selectedLyricBlockId: string
    selectedOverlayTrackId?: string
    selectedOverlayClipId?: string
    selectedSectionId?: string
    editorMode: StudioEditorMode
    editMode?: StudioEditMode
    zones?: readonly DashboardZone[]
    readOnly?: boolean
    resizable?: boolean
    cleanWorkspace?: boolean
  }>(),
  {
    selectedOverlayTrackId: '',
    selectedOverlayClipId: '',
    selectedSectionId: '',
    editMode: 'normal',
    zones: () => [],
    readOnly: false,
    resizable: true,
  },
)

const emit = defineEmits<{
  (e: 'update:editorMode', mode: StudioEditorMode): void
  (e: 'update:editMode', mode: StudioEditMode): void
  (e: 'select-clip', clipId: string, seekToStart?: boolean): void
  (e: 'select-lyric-block', blockId: string, seekToStart?: boolean): void
  (e: 'select-overlay-clip', trackId: string, clipId: string, seekToStart?: boolean): void
  (e: 'select-section', sectionId: string, seekToStart?: boolean): void
  (e: 'seek-beat', beat: number): void
  (e: 'add-clip'): void
  (e: 'duplicate-clip', clipId: string): void
  (e: 'split-clip', clipId: string, splitBeat: number): void
  (e: 'merge-next-clip', clipId: string): void
  (e: 'merge-rejected', payload: { clipId: string; reason: string }): void
  (e: 'delete-clip', clipId: string): void
  (e: 'reorder-clip', clipId: string, targetIndex: number): void
  (e: 'trim-clip', clipId: string, nextDurationBeats: number): void
  (e: 'rolling-trim', leftClipId: string, deltaBeats: number): void
  (
    e: 'update-clip-meta',
    clipId: string,
    patch: Partial<Pick<BaseStateClip, 'duration_beats' | 'signal' | 'kind'>>,
  ): void
  (e: 'add-lyric-block', startBeat: number): void
  (e: 'move-lyric', blockId: string, nextStartBeat: number): void
  (e: 'trim-lyric', blockId: string, nextDurationBeats: number): void
  (e: 'toggle-lyric-sync-lock'): void
  (e: 'open-wave-modal'): void
  (e: 'add-overlay-track'): void
  (e: 'reorder-overlay-track', trackId: string, targetIndex: number): void
  (e: 'toggle-overlay-mute', trackId: string): void
  (e: 'toggle-overlay-sync-lock', trackId: string): void
  (e: 'delete-overlay-track', trackId: string): void
  (e: 'add-overlay-clip', trackId: string, startBeat: number): void
  (e: 'move-overlay-clip', trackId: string, clipId: string, nextStartBeat: number): void
  (e: 'trim-overlay-clip', trackId: string, clipId: string, nextDurationBeats: number): void
  (e: 'trim-overlay-clip-left', trackId: string, clipId: string, nextStartBeat: number): void
  (e: 'split-overlay-clip', trackId: string, clipId: string, splitBeat: number): void
  (e: 'delete-overlay-clip', trackId: string, clipId: string): void
  (e: 'add-section', startBeat: number): void
  (e: 'move-section', sectionId: string, nextStartBeat: number): void
  (e: 'trim-section', sectionId: string, nextDurationBeats: number): void
  (e: 'delete-section', sectionId: string): void
  (e: 'begin-transaction'): void
  (e: 'commit-transaction'): void
  (e: 'cancel-transaction'): void
  (e: 'resize-height', deltaY: number): void
}>()

const pxPerBeat = ref(28)
const actionFeedback = ref<{ tone: 'error' | 'info'; text: string } | null>(null)
const rulerLaneRef = ref<HTMLElement | null>(null)

const preRollBeats = computed(() => Math.max(0, Math.trunc(props.countInBeats)))

const barSize = computed(() => {
  try {
    return beatsPerBar(props.meter)
  } catch {
    return 4
  }
})

const rulerEndBeat = computed(() => Math.max(props.totalBeats + barSize.value, 16))
const laneWidthPx = computed(() => (preRollBeats.value + rulerEndBeat.value) * pxPerBeat.value)

function beatToX(beat: number): number {
  return (beat + preRollBeats.value) * pxPerBeat.value
}

const playheadX = computed(() => beatToX(props.playheadBeat))

const formattedDuration = computed(() => {
  const safeMs =
    Number.isFinite(props.totalMs) && props.totalMs >= 0
      ? props.totalMs
      : props.bpm > 0
        ? beatToMs(props.totalBeats, props.bpm)
        : 0
  const totalSec = Math.round(safeMs / 1000)
  const mins = Math.floor(totalSec / 60)
  const secs = totalSec % 60
  return `${String(mins).padStart(2, '0')}:${String(secs).padStart(2, '0')}`
})

interface RulerTick {
  beat: number
  x: number
  isBar: boolean
  label: string
}

const rulerTicks = computed<RulerTick[]>(() => {
  const ticks: RulerTick[] = []
  const bpb = barSize.value
  for (let b = 0; b <= rulerEndBeat.value; b += 1) {
    const isBar = b % bpb === 0
    const barNum = Math.floor(b / bpb) + 1
    ticks.push({
      beat: b,
      x: beatToX(b),
      isBar,
      label: isBar ? `ห้อง ${barNum} (${b})` : '',
    })
  }
  return ticks
})

const selectedRange = computed<BaseClipRange | null>(
  () => props.clipRanges.find((r) => r.clip.id === props.selectedClipId) ?? null,
)

const nextRangeAfterSelected = computed<BaseClipRange | null>(() => {
  const cur = selectedRange.value
  if (!cur) return null
  return props.clipRanges[cur.index + 1] ?? null
})

// Overlay tracks displayed highest-precedence on top (descending order_index)
const overlayTracksAsc = computed<OverlayTrack[]>(() =>
  sortOverlayTracksByPrecedence(props.doc.overlay_tracks),
)
const overlayTracksDisplay = computed<Array<{ track: OverlayTrack; ascIndex: number }>>(() =>
  overlayTracksAsc.value
    .map((track, ascIndex) => ({ track, ascIndex }))
    .reverse(),
)

const selectedOverlayEntry = computed<{ track: OverlayTrack; clip: OverlayClip } | null>(() => {
  if (!props.selectedOverlayTrackId || !props.selectedOverlayClipId) return null
  const track = props.doc.overlay_tracks.find((t) => t.id === props.selectedOverlayTrackId)
  if (!track) return null
  const clip = track.clips.find((c) => c.id === props.selectedOverlayClipId)
  if (!clip) return null
  return { track, clip }
})

const zoneNameById = computed<Map<number, string>>(() => {
  const map = new Map<number, string>()
  for (const z of props.zones) {
    map.set(z.id, z.name)
  }
  return map
})

const issueCountByTrackId = computed<Map<string, { errors: number; warnings: number }>>(() => {
  const map = new Map<string, { errors: number; warnings: number }>()
  for (const issue of props.compiled?.issues ?? []) {
    for (const tid of issue.track_ids) {
      const entry = map.get(tid) ?? { errors: 0, warnings: 0 }
      if (issue.severity === 'error') entry.errors += 1
      else entry.warnings += 1
      map.set(tid, entry)
    }
  }
  return map
})

function overlayClipSeverity(trackId: string, clip: OverlayClip): 'error' | 'warning' | null {
  const clipEnd = clip.start_beat + clip.duration_beats
  let sev: 'error' | 'warning' | null = null
  for (const issue of props.compiled?.issues ?? []) {
    if (!issue.track_ids.includes(trackId)) continue
    if (issue.code === 'TRACK_MUTED') continue
    const matchesBeat =
      issue.beat === null ||
      (issue.beat >= clip.start_beat && issue.beat < clipEnd) ||
      issue.beat === clip.start_beat ||
      (issue.code === 'CLIP_TRUNCATED' && clipEnd > props.totalBeats)
    if (!matchesBeat) continue
    if (issue.severity === 'error') return 'error'
    sev = 'warning'
  }
  return sev
}

function formatOverlayTarget(clip: OverlayClip): string {
  if (clip.target.type === 'global') return 'ทั้งผัง'
  if (clip.target.type === 'zone') {
    const name = clip.target.zone_id !== null ? zoneNameById.value.get(clip.target.zone_id) : ''
    return name || `โซน #${clip.target.zone_id ?? '?'}`
  }
  return `${clip.target.seats.length} ที่นั่ง`
}

const issueCountByClipId = computed<Map<string, { errors: number; warnings: number }>>(() => {
  const map = new Map<string, { errors: number; warnings: number }>()
  const issues = props.compiled?.issues ?? []
  if (issues.length === 0 || props.clipRanges.length === 0) return map

  for (const issue of issues) {
    let targetBeat = issue.beat
    if (targetBeat === null && issue.slice_index !== null && props.compiled) {
      targetBeat = props.compiled.cues[issue.slice_index]?.start_beat ?? null
    }
    if (targetBeat === null) continue
    const range = props.clipRanges.find(
      (r) => targetBeat! >= r.startBeat && targetBeat! < r.endBeat,
    )
    if (!range) continue
    const entry = map.get(range.clip.id) ?? { errors: 0, warnings: 0 }
    if (issue.severity === 'error') entry.errors += 1
    else entry.warnings += 1
    map.set(range.clip.id, entry)
  }
  return map
})

function clampBeats(v: number): number {
  return Math.max(MIN_CLIP_BEATS, Math.min(MAX_CLIP_BEATS, Math.trunc(v)))
}

function adjustZoom(delta: number): void {
  pxPerBeat.value = Math.max(
    MIN_PX_PER_BEAT,
    Math.min(MAX_PX_PER_BEAT, pxPerBeat.value + delta),
  )
}

function onZoomSlider(ev: Event): void {
  const val = Number.parseInt((ev.target as HTMLInputElement).value, 10)
  if (!Number.isFinite(val)) return
  pxPerBeat.value = Math.max(MIN_PX_PER_BEAT, Math.min(MAX_PX_PER_BEAT, val))
}

function setMode(mode: StudioEditorMode): void {
  actionFeedback.value = null
  emit('update:editorMode', mode)
}

function resolveSplitBeatForRange(range: BaseClipRange): number {
  const floored = Math.floor(props.playheadBeat)
  if (floored > range.startBeat && floored < range.endBeat) return floored
  const rounded = Math.round(props.playheadBeat)
  if (rounded > range.startBeat && rounded < range.endBeat) return rounded
  return range.startBeat + Math.floor(range.clip.duration_beats / 2)
}

function handleSplitRange(range: BaseClipRange | null): void {
  if (props.readOnly || !range) return
  if (range.clip.duration_beats < 2) {
    actionFeedback.value = {
      tone: 'error',
      text: 'ไม่สามารถแบ่งครึ่งคิวความยาว 1 บีตได้',
    }
    return
  }
  const splitBeat = resolveSplitBeatForRange(range)
  actionFeedback.value = null
  emit('split-clip', range.clip.id, splitBeat)
}

function handleMergeNext(): void {
  if (props.readOnly) return
  const cur = selectedRange.value
  const next = nextRangeAfterSelected.value
  if (!cur || !next) {
    actionFeedback.value = {
      tone: 'error',
      text: 'ไม่มีคิวถัดไปให้รวมกับคิวนี้',
    }
    return
  }
  const check = canMergeBaseClips(cur.clip, next.clip)
  if (!check.ok) {
    actionFeedback.value = {
      tone: 'error',
      text: check.reason,
    }
    emit('merge-rejected', { clipId: cur.clip.id, reason: check.reason })
    return
  }
  actionFeedback.value = null
  emit('merge-next-clip', cur.clip.id)
}

function handleSplitActive(): void {
  if (props.readOnly) return
  if (selectedOverlayEntry.value) {
    const { track, clip } = selectedOverlayEntry.value
    if (clip.wave !== null) {
      actionFeedback.value = {
        tone: 'error',
        text: 'ไม่สามารถแบ่งครึ่งคลิปเวฟโดยตรงได้ กรุณาปรับขอบคลิป หรือกด "แตกเวฟเป็นคลิปแยก (Bake Wave)" ในแผงคุณสมบัติ',
      }
      return
    }
    if (clip.duration_beats < 2) {
      actionFeedback.value = {
        tone: 'error',
        text: 'ไม่สามารถแบ่งครึ่งคลิปเสริมความยาว 1 บีตได้',
      }
      return
    }
    const endBeat = clip.start_beat + clip.duration_beats
    const floored = Math.floor(props.playheadBeat)
    const splitBeat =
      floored > clip.start_beat && floored < endBeat
        ? floored
        : clip.start_beat + Math.floor(clip.duration_beats / 2)
    actionFeedback.value = null
    emit('split-overlay-clip', track.id, clip.id, splitBeat)
    return
  }
  handleSplitRange(selectedRange.value)
}

function handleAddSectionAtPlayhead(): void {
  if (props.readOnly) return
  actionFeedback.value = null
  emit('add-section', Math.max(0, Math.floor(props.playheadBeat)))
}

function handleAddOverlayClipOnTrack(trackId: string): void {
  if (props.readOnly) return
  actionFeedback.value = null
  emit('add-overlay-clip', trackId, Math.max(0, Math.floor(props.playheadBeat)))
}

function handleAddLyricAtPlayhead(): void {
  if (props.readOnly) return
  actionFeedback.value = null
  emit('add-lyric-block', Math.max(0, Math.floor(props.playheadBeat)))
}

const moveSeatCountByClipId = computed<Map<string, number>>(() => {
  const map = new Map<string, number>()
  for (const clip of props.doc.main_clips) {
    let count = 0
    for (const k in clip.moves) {
      if ((clip.moves[k]?.length ?? 0) > 0) count += 1
    }
    map.set(clip.id, count)
  }
  return map
})

function countMoveSeats(clip: BaseStateClip): number {
  return moveSeatCountByClipId.value.get(clip.id) ?? 0
}

// ── Quick Step Table Inline Handlers ─────────────────────────────────────────
function onTableDurationChange(clipId: string, ev: Event): void {
  if (props.readOnly) return
  const raw = Number.parseInt((ev.target as HTMLInputElement).value, 10)
  if (!Number.isFinite(raw)) return
  emit('update-clip-meta', clipId, { duration_beats: clampBeats(raw) })
}

function onTableKindChange(clipId: string, ev: Event): void {
  if (props.readOnly) return
  const kind = (ev.target as HTMLSelectElement).value as SignalKind
  emit('update-clip-meta', clipId, { kind })
}

function onTableSignalInput(clipId: string, ev: Event): void {
  if (props.readOnly) return
  const signal = (ev.target as HTMLInputElement).value
  emit('update-clip-meta', clipId, { signal })
}

// ── Pointer Drag & Transaction Coalescing ────────────────────────────────────
type DragState =
  | {
      kind: 'trim-clip'
      id: string
      startClientX: number
      origValue: number
      lastEmitted: number
    }
  | {
      kind: 'rolling-trim'
      id: string
      startClientX: number
      lastDelta: number
    }
  | {
      kind: 'move-lyric'
      id: string
      startClientX: number
      origValue: number
      lastEmitted: number
    }
  | {
      kind: 'trim-lyric'
      id: string
      startClientX: number
      origValue: number
      lastEmitted: number
    }
  | {
      kind: 'move-overlay'
      trackId: string
      id: string
      startClientX: number
      origValue: number
      lastEmitted: number
    }
  | {
      kind: 'trim-overlay'
      trackId: string
      id: string
      startClientX: number
      origValue: number
      lastEmitted: number
    }
  | {
      kind: 'trim-overlay-left'
      trackId: string
      id: string
      startClientX: number
      origValue: number
      endBeat: number
      lastEmitted: number
    }
  | {
      kind: 'move-section'
      id: string
      startClientX: number
      origValue: number
      lastEmitted: number
    }
  | {
      kind: 'trim-section'
      id: string
      startClientX: number
      origValue: number
      lastEmitted: number
    }
  | {
      kind: 'scrub'
    }
  | {
      kind: 'resize-panel'
      lastClientY: number
    }

let activeDrag: DragState | null = null

function isTransactionalDrag(kind: DragState['kind']): boolean {
  return (
    kind === 'trim-clip' ||
    kind === 'rolling-trim' ||
    kind === 'move-lyric' ||
    kind === 'trim-lyric' ||
    kind === 'move-overlay' ||
    kind === 'trim-overlay' ||
    kind === 'trim-overlay-left' ||
    kind === 'move-section' ||
    kind === 'trim-section'
  )
}

function detachDragListeners(): void {
  if (typeof window === 'undefined') return
  window.removeEventListener('pointermove', onWindowPointerMove)
  window.removeEventListener('pointerup', onWindowPointerUp)
  window.removeEventListener('pointercancel', onWindowPointerCancel)
  window.removeEventListener('keydown', onWindowKeyDown, true)
}

function attachDragListeners(): void {
  if (typeof window === 'undefined') return
  window.addEventListener('pointermove', onWindowPointerMove)
  window.addEventListener('pointerup', onWindowPointerUp)
  window.addEventListener('pointercancel', onWindowPointerCancel)
  window.addEventListener('keydown', onWindowKeyDown, true)
}

function seekFromClientX(clientX: number): void {
  const lane = rulerLaneRef.value
  if (!lane) return
  const rect = lane.getBoundingClientRect()
  const localX = clientX - rect.left
  const rawBeat = localX / pxPerBeat.value - preRollBeats.value
  const clamped = Math.max(-preRollBeats.value, Math.min(props.totalBeats, rawBeat))
  emit('seek-beat', Math.round(clamped * 4) / 4)
}

function onRulerPointerDown(ev: MouseEvent): void {
  if (ev.button !== 0) return
  seekFromClientX(ev.clientX)
  activeDrag = { kind: 'scrub' }
  attachDragListeners()
}

function startClipTrim(clip: BaseStateClip, ev: MouseEvent): void {
  if (props.readOnly || ev.button !== 0) return
  ev.stopPropagation()
  ev.preventDefault()
  actionFeedback.value = null
  emit('begin-transaction')
  activeDrag = {
    kind: 'trim-clip',
    id: clip.id,
    startClientX: ev.clientX,
    origValue: clip.duration_beats,
    lastEmitted: clip.duration_beats,
  }
  attachDragListeners()
}

function startLyricMove(blockId: string, startBeat: number, ev: MouseEvent): void {
  if (props.readOnly || ev.button !== 0) return
  ev.stopPropagation()
  actionFeedback.value = null
  emit('select-lyric-block', blockId, false)
  emit('begin-transaction')
  activeDrag = {
    kind: 'move-lyric',
    id: blockId,
    startClientX: ev.clientX,
    origValue: startBeat,
    lastEmitted: startBeat,
  }
  attachDragListeners()
}

function startLyricTrim(blockId: string, durationBeats: number, ev: MouseEvent): void {
  if (props.readOnly || ev.button !== 0) return
  ev.stopPropagation()
  ev.preventDefault()
  actionFeedback.value = null
  emit('select-lyric-block', blockId, false)
  emit('begin-transaction')
  activeDrag = {
    kind: 'trim-lyric',
    id: blockId,
    startClientX: ev.clientX,
    origValue: durationBeats,
    lastEmitted: durationBeats,
  }
  attachDragListeners()
}

function startRollingTrim(leftClipId: string, ev: MouseEvent): void {
  if (props.readOnly || ev.button !== 0) return
  ev.stopPropagation()
  ev.preventDefault()
  actionFeedback.value = null
  emit('begin-transaction')
  activeDrag = {
    kind: 'rolling-trim',
    id: leftClipId,
    startClientX: ev.clientX,
    lastDelta: 0,
  }
  attachDragListeners()
}

function startOverlayMove(trackId: string, clip: OverlayClip, ev: MouseEvent): void {
  if (props.readOnly || ev.button !== 0) return
  ev.stopPropagation()
  actionFeedback.value = null
  emit('select-overlay-clip', trackId, clip.id, false)
  emit('begin-transaction')
  activeDrag = {
    kind: 'move-overlay',
    trackId,
    id: clip.id,
    startClientX: ev.clientX,
    origValue: clip.start_beat,
    lastEmitted: clip.start_beat,
  }
  attachDragListeners()
}

function startOverlayTrim(trackId: string, clip: OverlayClip, ev: MouseEvent): void {
  if (props.readOnly || ev.button !== 0) return
  ev.stopPropagation()
  ev.preventDefault()
  actionFeedback.value = null
  emit('select-overlay-clip', trackId, clip.id, false)
  emit('begin-transaction')
  activeDrag = {
    kind: 'trim-overlay',
    trackId,
    id: clip.id,
    startClientX: ev.clientX,
    origValue: clip.duration_beats,
    lastEmitted: clip.duration_beats,
  }
  attachDragListeners()
}

function startOverlayTrimLeft(trackId: string, clip: OverlayClip, ev: MouseEvent): void {
  if (props.readOnly || ev.button !== 0) return
  ev.stopPropagation()
  ev.preventDefault()
  actionFeedback.value = null
  emit('select-overlay-clip', trackId, clip.id, false)
  emit('begin-transaction')
  activeDrag = {
    kind: 'trim-overlay-left',
    trackId,
    id: clip.id,
    startClientX: ev.clientX,
    origValue: clip.start_beat,
    endBeat: clip.start_beat + clip.duration_beats,
    lastEmitted: clip.start_beat,
  }
  attachDragListeners()
}

function startSectionMove(sec: SongSectionMarker, ev: MouseEvent): void {
  if (props.readOnly || ev.button !== 0) return
  ev.stopPropagation()
  actionFeedback.value = null
  emit('select-section', sec.id, false)
  emit('begin-transaction')
  activeDrag = {
    kind: 'move-section',
    id: sec.id,
    startClientX: ev.clientX,
    origValue: sec.start_beat,
    lastEmitted: sec.start_beat,
  }
  attachDragListeners()
}

function startSectionTrim(sec: SongSectionMarker, ev: MouseEvent): void {
  if (props.readOnly || ev.button !== 0) return
  ev.stopPropagation()
  ev.preventDefault()
  actionFeedback.value = null
  emit('select-section', sec.id, false)
  emit('begin-transaction')
  activeDrag = {
    kind: 'trim-section',
    id: sec.id,
    startClientX: ev.clientX,
    origValue: sec.duration_beats,
    lastEmitted: sec.duration_beats,
  }
  attachDragListeners()
}

function startPanelResize(ev: MouseEvent): void {
  if (!props.resizable || ev.button !== 0) return
  ev.preventDefault()
  activeDrag = { kind: 'resize-panel', lastClientY: ev.clientY }
  attachDragListeners()
}

function onWindowPointerMove(ev: MouseEvent): void {
  if (!activeDrag) return
  if (activeDrag.kind === 'scrub') {
    seekFromClientX(ev.clientX)
    return
  }
  if (activeDrag.kind === 'resize-panel') {
    const dy = activeDrag.lastClientY - ev.clientY
    activeDrag.lastClientY = ev.clientY
    if (dy !== 0) emit('resize-height', dy)
    return
  }

  const deltaBeats = Math.round((ev.clientX - activeDrag.startClientX) / pxPerBeat.value)
  if (activeDrag.kind === 'trim-clip') {
    const next = clampBeats(activeDrag.origValue + deltaBeats)
    if (next !== activeDrag.lastEmitted) {
      activeDrag.lastEmitted = next
      emit('trim-clip', activeDrag.id, next)
    }
  } else if (activeDrag.kind === 'rolling-trim') {
    if (deltaBeats !== activeDrag.lastDelta) {
      activeDrag.lastDelta = deltaBeats
      emit('rolling-trim', activeDrag.id, deltaBeats)
    }
  } else if (activeDrag.kind === 'move-lyric') {
    const next = Math.max(0, activeDrag.origValue + deltaBeats)
    if (next !== activeDrag.lastEmitted) {
      activeDrag.lastEmitted = next
      emit('move-lyric', activeDrag.id, next)
    }
  } else if (activeDrag.kind === 'trim-lyric') {
    const next = clampBeats(activeDrag.origValue + deltaBeats)
    if (next !== activeDrag.lastEmitted) {
      activeDrag.lastEmitted = next
      emit('trim-lyric', activeDrag.id, next)
    }
  } else if (activeDrag.kind === 'move-overlay') {
    const next = Math.max(0, activeDrag.origValue + deltaBeats)
    if (next !== activeDrag.lastEmitted) {
      activeDrag.lastEmitted = next
      emit('move-overlay-clip', activeDrag.trackId, activeDrag.id, next)
    }
  } else if (activeDrag.kind === 'trim-overlay') {
    const next = clampBeats(activeDrag.origValue + deltaBeats)
    if (next !== activeDrag.lastEmitted) {
      activeDrag.lastEmitted = next
      emit('trim-overlay-clip', activeDrag.trackId, activeDrag.id, next)
    }
  } else if (activeDrag.kind === 'trim-overlay-left') {
    const minStart = Math.max(0, activeDrag.endBeat - MAX_CLIP_BEATS)
    const maxStart = activeDrag.endBeat - MIN_CLIP_BEATS
    const next = Math.max(minStart, Math.min(maxStart, activeDrag.origValue + deltaBeats))
    if (next !== activeDrag.lastEmitted) {
      activeDrag.lastEmitted = next
      emit('trim-overlay-clip-left', activeDrag.trackId, activeDrag.id, next)
    }
  } else if (activeDrag.kind === 'move-section') {
    const next = Math.max(0, activeDrag.origValue + deltaBeats)
    if (next !== activeDrag.lastEmitted) {
      activeDrag.lastEmitted = next
      emit('move-section', activeDrag.id, next)
    }
  } else if (activeDrag.kind === 'trim-section') {
    const next = Math.max(1, Math.min(MAX_SECTION_BEATS, activeDrag.origValue + deltaBeats))
    if (next !== activeDrag.lastEmitted) {
      activeDrag.lastEmitted = next
      emit('trim-section', activeDrag.id, next)
    }
  }
}

function onWindowPointerUp(): void {
  if (!activeDrag) return
  const kind = activeDrag.kind
  activeDrag = null
  detachDragListeners()
  if (isTransactionalDrag(kind)) {
    emit('commit-transaction')
  }
}

function onWindowPointerCancel(): void {
  if (!activeDrag) return
  const kind = activeDrag.kind
  activeDrag = null
  detachDragListeners()
  if (isTransactionalDrag(kind)) {
    emit('cancel-transaction')
  }
}

function onWindowKeyDown(ev: KeyboardEvent): void {
  if (!activeDrag || ev.key !== 'Escape') return
  const kind = activeDrag.kind
  if (isTransactionalDrag(kind)) {
    ev.preventDefault()
    ev.stopPropagation()
    activeDrag = null
    detachDragListeners()
    emit('cancel-transaction')
  }
}

onBeforeUnmount(() => {
  if (activeDrag) {
    const kind = activeDrag.kind
    activeDrag = null
    detachDragListeners()
    if (isTransactionalDrag(kind)) {
      emit('cancel-transaction')
    }
  }
})
</script>

<template>
  <section class="stl-root" aria-label="ไทม์ไลน์และตารางคิว Studio">
    <div
      v-if="resizable"
      class="stl-resize-bar"
      role="separator"
      aria-orientation="horizontal"
      aria-label="ปรับความสูงพาเนลไทม์ไลน์"
      :tabindex="cleanWorkspace ? 0 : undefined"
      @pointerdown="startPanelResize"
      @keydown.up.prevent="emit('resize-height', -24)"
      @keydown.down.prevent="emit('resize-height', 24)"
    />

    <!-- ── Toolbar ด้านบน ── -->
    <header class="stl-toolbar">
      <div class="stl-mode-switch" role="tablist" aria-label="สลับมุมมองไทม์ไลน์">
        <button
          type="button"
          role="tab"
          class="stl-mode-btn"
          :class="{ 'stl-mode-btn--active': editorMode === 'timeline' }"
          :aria-selected="editorMode === 'timeline'"
          data-testid="timeline-mode-nle"
          @click="setMode('timeline')"
        >
          ไทม์ไลน์ (NLE)
        </button>
        <button
          type="button"
          role="tab"
          class="stl-mode-btn"
          :class="{ 'stl-mode-btn--active': editorMode === 'quick-table' }"
          :aria-selected="editorMode === 'quick-table'"
          data-testid="timeline-mode-table"
          @click="setMode('quick-table')"
        >
          ตารางคิวอย่างง่าย (Quick Step Table)
        </button>
      </div>

      <div v-if="editorMode === 'timeline'" class="stl-mode-switch" role="group" aria-label="โหมดตัดต่อไทม์ไลน์">
        <button
          type="button"
          class="stl-mode-btn"
          :class="{ 'stl-mode-btn--active': editMode === 'normal' }"
          :aria-pressed="editMode === 'normal'"
          data-testid="timeline-edit-mode-normal"
          @click="emit('update:editMode', 'normal')"
        >
          ปกติ
        </button>
        <button
          type="button"
          class="stl-mode-btn"
          :class="{ 'stl-mode-btn--active': editMode === 'ripple' }"
          :aria-pressed="editMode === 'ripple'"
          title="Ripple Edit: ยืด/หด/แทรก/ลบคิวหลักแล้วเลื่อนแทร็กที่ล็อกซิงก์ตาม"
          data-testid="timeline-edit-mode-ripple"
          @click="emit('update:editMode', 'ripple')"
        >
          {{ cleanWorkspace ? 'เลื่อนช่วงที่ล็อกตาม' : 'Ripple' }}
        </button>
        <button
          type="button"
          class="stl-mode-btn"
          :class="{ 'stl-mode-btn--active': editMode === 'rolling' }"
          :aria-pressed="editMode === 'rolling'"
          title="Rolling Trim: ลากรอยต่อระหว่าง 2 คิวติดกันโดยคงความยาวเพลงเดิม"
          data-testid="timeline-edit-mode-rolling"
          @click="emit('update:editMode', 'rolling')"
        >
          {{ cleanWorkspace ? 'ปรับขอบร่วม' : 'Rolling' }}
        </button>
      </div>

      <div class="stl-actions">
        <button
          type="button"
          class="st-btn st-btn--outline st-btn--sm"
          :disabled="readOnly"
          data-testid="timeline-add-clip"
          @click="actionFeedback = null; emit('add-clip')"
        >
          + เพิ่มคิวต่อท้าย
        </button>
        <button
          type="button"
          class="st-btn st-btn--ghost st-btn--sm"
          :disabled="readOnly || !selectedClipId"
          data-testid="timeline-duplicate-clip"
          @click="actionFeedback = null; emit('duplicate-clip', selectedClipId)"
        >
          คัดลอกคิวนี้
        </button>
        <button
          type="button"
          class="st-btn st-btn--ghost st-btn--sm"
          :disabled="readOnly || (!selectedRange && !selectedOverlayEntry)"
          data-testid="timeline-split-clip"
          @click="handleSplitActive"
        >
          ✂ แบ่งครึ่งที่หัวอ่าน
        </button>
        <button
          type="button"
          class="st-btn st-btn--ghost st-btn--sm"
          :disabled="readOnly || !selectedRange || !nextRangeAfterSelected"
          data-testid="timeline-merge-clip"
          @click="handleMergeNext"
        >
          รวมกับคิวถัดไป
        </button>
        <button
          type="button"
          class="st-btn st-btn--ghost st-btn--sm stl-btn-danger"
          :disabled="readOnly || !selectedClipId"
          data-testid="timeline-delete-clip"
          @click="actionFeedback = null; emit('delete-clip', selectedClipId)"
        >
          ลบคิว
        </button>
        <button
          type="button"
          class="st-btn st-btn--ghost st-btn--sm"
          :disabled="readOnly"
          data-testid="timeline-add-lyric"
          @click="handleAddLyricAtPlayhead"
        >
          + คำร้อง
        </button>
        <button
          type="button"
          class="st-btn st-btn--outline st-btn--sm"
          :disabled="readOnly"
          data-testid="timeline-open-wave-modal"
          @click="actionFeedback = null; emit('open-wave-modal')"
        >
          ⚡ สร้างท่าเวฟ
        </button>
        <button
          type="button"
          class="st-btn st-btn--ghost st-btn--sm"
          :disabled="readOnly || doc.overlay_tracks.length >= MAX_OVERLAY_TRACKS"
          data-testid="timeline-add-overlay-track"
          @click="actionFeedback = null; emit('add-overlay-track')"
        >
          + แทร็กเสริม
        </button>
        <button
          type="button"
          class="st-btn st-btn--ghost st-btn--sm"
          :disabled="readOnly || doc.sections.length >= MAX_SECTIONS"
          data-testid="timeline-add-section"
          @click="handleAddSectionAtPlayhead"
        >
          + ท่อนเพลง
        </button>
      </div>

      <div class="stl-meta-right">
        <div v-if="editorMode === 'timeline'" class="stl-zoom">
          <button
            type="button"
            class="st-btn st-btn--ghost st-btn--sm"
            aria-label="ย่อไทม์ไลน์"
            @click="adjustZoom(-4)"
          >
            -
          </button>
          <input
            type="range"
            :min="MIN_PX_PER_BEAT"
            :max="MAX_PX_PER_BEAT"
            :value="pxPerBeat"
            aria-label="ระดับซูมไทม์ไลน์"
            data-testid="timeline-zoom-slider"
            @input="onZoomSlider"
          />
          <button
            type="button"
            class="st-btn st-btn--ghost st-btn--sm"
            aria-label="ขยายไทม์ไลน์"
            @click="adjustZoom(4)"
          >
            +
          </button>
        </div>

        <span class="stl-total st-mono" data-testid="timeline-total-summary">
          รวม {{ totalBeats }} บีต ({{ formattedDuration }})
        </span>
      </div>
    </header>

    <div
      v-if="actionFeedback"
      class="stl-feedback"
      :class="{ 'stl-feedback--err': actionFeedback.tone === 'error' }"
      role="status"
      data-testid="timeline-action-feedback"
    >
      <span>{{ actionFeedback.text }}</span>
      <button
        type="button"
        class="st-btn st-btn--ghost st-btn--sm"
        aria-label="ปิดข้อความแจ้งเตือน"
        @click="actionFeedback = null"
      >
        ×
      </button>
    </div>

    <!-- ══ โหมด 1: NLE Multi-Track Timeline ══ -->
    <div v-if="editorMode === 'timeline'" class="stl-nle-wrap" data-testid="timeline-nle-view">
      <div class="stl-nle-scroll">
        <div class="stl-nle-grid">
          <!-- แถว 1: Beat Ruler -->
          <div class="stl-track-row stl-track-row--ruler">
            <div class="stl-track-head">
              <span class="stl-track-name">จังหวะ ({{ meter }})</span>
              <span v-if="preRollBeats > 0" class="stl-track-sub st-mono">
                นับเข้า -{{ preRollBeats }}
              </span>
            </div>
            <div
              ref="rulerLaneRef"
              class="stl-track-lane stl-ruler-lane"
              :style="{ width: `${laneWidthPx}px` }"
              data-testid="timeline-ruler"
              @pointerdown="onRulerPointerDown"
            >
              <div
                v-if="preRollBeats > 0"
                class="stl-preroll"
                :style="{ width: `${preRollBeats * pxPerBeat}px` }"
              >
                <span class="stl-preroll-label">นับเข้า (-{{ preRollBeats }}..0)</span>
              </div>
              <div
                v-for="tick in rulerTicks"
                :key="tick.beat"
                v-memo="[tick.x, tick.isBar, tick.label]"
                class="stl-tick"
                :class="{ 'stl-tick--bar': tick.isBar }"
                :style="{ left: `${tick.x}px` }"
              >
                <span v-if="tick.label" class="stl-tick-label st-mono">{{ tick.label }}</span>
              </div>
              <div
                class="stl-playhead stl-playhead--head"
                data-testid="timeline-playhead"
                :style="{ transform: `translate3d(${playheadX}px, 0, 0)` }"
              />
            </div>
          </div>

          <!-- แถว 1.5: Sections Lane (SongSectionMarker — visual/structural only) -->
          <div class="stl-track-row stl-track-row--sections" data-testid="timeline-sections-row">
            <div class="stl-track-head">
              <div class="stl-track-head-top">
                <span class="stl-track-name">ท่อนเพลง (Sections)</span>
                <button
                  v-if="!readOnly"
                  type="button"
                  class="stl-head-icon-btn"
                  :disabled="doc.sections.length >= MAX_SECTIONS"
                  title="เพิ่มมาร์กเกอร์ท่อนเพลงที่หัวอ่าน"
                  @click="handleAddSectionAtPlayhead"
                >
                  +
                </button>
              </div>
              <span class="stl-track-sub st-mono">{{ doc.sections.length }}/{{ MAX_SECTIONS }}</span>
            </div>
            <div class="stl-track-lane stl-sections-lane" :style="{ width: `${laneWidthPx}px` }">
              <div
                v-for="sec in doc.sections"
                :key="sec.id"
                class="stl-section-chip"
                :class="[
                  `stl-sec--${sec.color_key}`,
                  { 'stl-section-chip--active': sec.id === selectedSectionId },
                ]"
                :style="{
                  left: `${beatToX(sec.start_beat)}px`,
                  width: `${Math.max(sec.duration_beats * pxPerBeat, 32)}px`,
                }"
                :data-testid="`timeline-section-${sec.id}`"
                @pointerdown="startSectionMove(sec, $event)"
                @click.stop="emit('select-section', sec.id, true)"
              >
                <span class="stl-section-label">{{ sec.label }}</span>
                <span class="stl-section-dur st-mono">{{ sec.duration_beats }}♩</span>
                <div
                  v-if="!readOnly"
                  class="stl-resize-handle"
                  title="ลากเพื่อปรับความยาวมาร์กเกอร์ท่อนเพลง"
                  :data-testid="`timeline-section-trim-${sec.id}`"
                  @pointerdown="startSectionTrim(sec, $event)"
                />
              </div>
              <div
                class="stl-playhead"
                :style="{ transform: `translate3d(${playheadX}px, 0, 0)` }"
              />
            </div>
          </div>

          <!-- แถว 2: Lyrics Track -->
          <div class="stl-track-row">
            <div class="stl-track-head">
              <div class="stl-track-head-top">
                <span class="stl-track-name">คำร้อง (Lyrics)</span>
                <button
                  type="button"
                  class="stl-head-icon-btn"
                  :class="{ 'stl-head-icon-btn--on': doc.lyric_sync_locked }"
                  :disabled="readOnly"
                  :title="doc.lyric_sync_locked ? 'Sync-Lock เปิด: เลื่อนตาม Ripple Edit' : 'Sync-Lock ปิด: ไม่เลื่อนตาม Ripple Edit'"
                  data-testid="timeline-lyric-synclock"
                  @click="emit('toggle-lyric-sync-lock')"
                >
                  {{ doc.lyric_sync_locked ? '🔒' : '🔓' }}
                </button>
              </div>
              <span class="stl-track-sub st-mono">{{ doc.lyric_blocks.length }} บล็อก</span>
            </div>
            <div class="stl-track-lane stl-lyrics-lane" :style="{ width: `${laneWidthPx}px` }">
              <div
                v-for="block in doc.lyric_blocks"
                :key="block.id"
                class="stl-lyric-clip"
                :class="{ 'stl-lyric-clip--active': block.id === selectedLyricBlockId }"
                :style="{
                  left: `${beatToX(block.start_beat)}px`,
                  width: `${Math.max(block.duration_beats * pxPerBeat, 28)}px`,
                }"
                :data-testid="`timeline-lyric-${block.id}`"
                @pointerdown="startLyricMove(block.id, block.start_beat, $event)"
                @click.stop="emit('select-lyric-block', block.id, true)"
              >
                <span class="stl-lyric-kind">{{ block.kind }}</span>
                <span class="stl-lyric-text">{{ block.text || '(ไม่มีข้อความ)' }}</span>
                <span class="stl-lyric-dur st-mono">{{ block.duration_beats }}♩</span>
                <div
                  v-if="!readOnly"
                  class="stl-resize-handle"
                  title="ลากเพื่อปรับความยาวบล็อกคำร้อง (Esc ยกเลิก)"
                  :data-testid="`timeline-lyric-trim-${block.id}`"
                  @pointerdown="startLyricTrim(block.id, block.duration_beats, $event)"
                />
              </div>
              <div
                class="stl-playhead"
                :style="{ transform: `translate3d(${playheadX}px, 0, 0)` }"
              />
            </div>
          </div>

          <!-- แถว 3: Main Track (BaseStateClip gapless) -->
          <div class="stl-track-row stl-track-row--main">
            <div class="stl-track-head">
              <div class="stl-track-head-top">
                <span class="stl-track-name">คิวหลัก (Main)</span>
                <span v-if="editMode !== 'normal'" class="stl-mode-pill st-mono">
                  {{ editMode === 'ripple' ? 'RIPPLE' : 'ROLL' }}
                </span>
              </div>
              <span class="stl-track-sub st-mono">{{ clipRanges.length }} คิว</span>
            </div>
            <div class="stl-track-lane stl-main-lane" :style="{ width: `${laneWidthPx}px` }">
              <div
                v-for="r in clipRanges"
                :key="r.clip.id"
                v-memo="[
                  r.clip.id === selectedClipId &&
                    !selectedLyricBlockId &&
                    !selectedOverlayClipId &&
                    !selectedSectionId,
                  r.startBeat,
                  r.index,
                  r.clip.duration_beats,
                  r.clip.signal,
                  pxPerBeat,
                  readOnly,
                  editMode,
                  r.index === clipRanges.length - 1,
                  issueCountByClipId.get(r.clip.id)?.errors ?? 0,
                  issueCountByClipId.get(r.clip.id)?.warnings ?? 0,
                  countMoveSeats(r.clip),
                ]"
                class="stl-main-clip"
                :class="{
                  'stl-main-clip--active':
                    r.clip.id === selectedClipId &&
                    !selectedLyricBlockId &&
                    !selectedOverlayClipId &&
                    !selectedSectionId,
                  'stl-main-clip--error': (issueCountByClipId.get(r.clip.id)?.errors ?? 0) > 0,
                  'stl-main-clip--warn':
                    (issueCountByClipId.get(r.clip.id)?.errors ?? 0) === 0 &&
                    (issueCountByClipId.get(r.clip.id)?.warnings ?? 0) > 0,
                }"
                :style="{
                  left: `${beatToX(r.startBeat)}px`,
                  width: `${Math.max(r.clip.duration_beats * pxPerBeat, 36)}px`,
                }"
                :data-testid="`timeline-clip-${r.clip.id}`"
                tabindex="-1"
                @click="emit('select-clip', r.clip.id, true)"
              >
                <div class="stl-clip-top">
                  <span class="stl-clip-idx st-mono">#{{ r.index + 1 }}</span>
                  <span class="stl-clip-signal">{{ r.clip.signal || '(ไม่มีสัญญาณ)' }}</span>
                  <span
                    v-if="(issueCountByClipId.get(r.clip.id)?.errors ?? 0) > 0"
                    class="stl-issue-dot stl-issue-dot--err"
                    :title="`มีข้อผิดพลาด ${issueCountByClipId.get(r.clip.id)?.errors} จุด`"
                  />
                  <span
                    v-else-if="(issueCountByClipId.get(r.clip.id)?.warnings ?? 0) > 0"
                    class="stl-issue-dot stl-issue-dot--warn"
                    :title="`มีคำเตือน ${issueCountByClipId.get(r.clip.id)?.warnings} จุด`"
                  />
                </div>
                <div class="stl-clip-bot">
                  <span class="st-mono">{{ r.clip.duration_beats }}♩</span>
                  <span v-if="countMoveSeats(r.clip) > 0" class="stl-move-badge st-mono">
                    {{ countMoveSeats(r.clip) }} ท่า
                  </span>
                  <div
                    v-if="!readOnly && r.clip.id === selectedClipId"
                    class="stl-clip-order"
                    @click.stop
                  >
                    <button
                      type="button"
                      class="stl-order-btn"
                      :disabled="r.index === 0"
                      title="ย้ายไปทางซ้าย"
                      aria-label="เลื่อนคิวไปทางซ้าย"
                      @click="emit('reorder-clip', r.clip.id, r.index - 1)"
                    >
                      ←
                    </button>
                    <button
                      type="button"
                      class="stl-order-btn"
                      :disabled="r.index === clipRanges.length - 1"
                      title="ย้ายไปทางขวา"
                      aria-label="เลื่อนคิวไปทางขวา"
                      @click="emit('reorder-clip', r.clip.id, r.index + 1)"
                    >
                      →
                    </button>
                  </div>
                </div>
                <div
                  v-if="!readOnly && editMode === 'rolling' && r.index < clipRanges.length - 1"
                  class="stl-rolling-handle"
                  title="Rolling Trim: ลากขอบร่วมเพื่อปรับซ้าย+Δ / ขวา-Δ (Esc ยกเลิก)"
                  :tabindex="cleanWorkspace ? 0 : undefined"
                  :aria-label="`ปรับขอบร่วมท้ายคิว ${r.index + 1} ด้วยลูกศรซ้ายและขวา`"
                  :data-testid="`timeline-rolling-handle-${r.clip.id}`"
                  @pointerdown="startRollingTrim(r.clip.id, $event)"
                  @keydown.left.stop.prevent="emit('rolling-trim', r.clip.id, -1)"
                  @keydown.right.stop.prevent="emit('rolling-trim', r.clip.id, 1)"
                />
                <div
                  v-else-if="!readOnly"
                  class="stl-resize-handle stl-clip-trim-handle"
                  title="ลากขอบขวาเพื่อยืด/หดความยาวคิว (Esc ยกเลิก)"
                  :data-testid="`timeline-clip-trim-${r.clip.id}`"
                  @pointerdown="startClipTrim(r.clip, $event)"
                />
              </div>

              <div v-if="clipRanges.length === 0" class="stl-empty-lane">
                <span>ยังไม่มีคิวหลักในไทม์ไลน์</span>
                <button
                  v-if="!readOnly"
                  type="button"
                  class="st-btn st-btn--outline st-btn--sm"
                  @click="emit('add-clip')"
                >
                  + เพิ่มคิวแรก
                </button>
              </div>

              <div
                class="stl-playhead"
                :style="{ transform: `translate3d(${playheadX}px, 0, 0)` }"
              />
            </div>
          </div>

          <!-- แถว 4+: Interactive Overlay Tracks (Phase 4) -->
          <div
            v-for="{ track, ascIndex } in overlayTracksDisplay"
            :key="track.id"
            class="stl-track-row stl-track-row--overlay"
            :class="{ 'stl-track-row--muted': track.muted }"
            :data-testid="`timeline-overlay-track-${track.id}`"
          >
            <div class="stl-track-head">
              <div class="stl-track-head-top">
                <span class="stl-track-name" :title="track.name">{{ track.name }}</span>
                <span
                  v-if="(issueCountByTrackId.get(track.id)?.errors ?? 0) > 0"
                  class="stl-issue-dot stl-issue-dot--err"
                  :title="`ข้อผิดพลาด ${issueCountByTrackId.get(track.id)?.errors} จุด`"
                />
                <span
                  v-else-if="(issueCountByTrackId.get(track.id)?.warnings ?? 0) > 0"
                  class="stl-issue-dot stl-issue-dot--warn"
                  :title="`คำเตือน ${issueCountByTrackId.get(track.id)?.warnings} จุด`"
                />
              </div>
              <div class="stl-track-controls">
                <button
                  type="button"
                  class="stl-head-icon-btn"
                  :class="{ 'stl-head-icon-btn--on': track.sync_locked }"
                  :disabled="readOnly"
                  :title="track.sync_locked ? 'Sync-Lock เปิด' : 'Sync-Lock ปิด'"
                  :data-testid="`timeline-overlay-synclock-${track.id}`"
                  @click="emit('toggle-overlay-sync-lock', track.id)"
                >
                  {{ track.sync_locked ? '🔒' : '🔓' }}
                </button>
                <button
                  type="button"
                  class="stl-head-icon-btn"
                  :class="{ 'stl-head-icon-btn--warn': track.muted }"
                  :disabled="readOnly"
                  :title="track.muted ? 'เปิดเสียงแทร็ก' : 'ปิดเสียงแทร็ก (Mute)'"
                  :data-testid="`timeline-overlay-mute-${track.id}`"
                  @click="emit('toggle-overlay-mute', track.id)"
                >
                  {{ track.muted ? '🔇' : '🔊' }}
                </button>
                <button
                  type="button"
                  class="stl-head-icon-btn"
                  :disabled="readOnly || ascIndex === overlayTracksAsc.length - 1"
                  title="เพิ่มลำดับความสำคัญ (ขึ้นบน)"
                  :data-testid="`timeline-overlay-up-${track.id}`"
                  @click="emit('reorder-overlay-track', track.id, ascIndex + 1)"
                >
                  ↑
                </button>
                <button
                  type="button"
                  class="stl-head-icon-btn"
                  :disabled="readOnly || ascIndex === 0"
                  title="ลดลำดับความสำคัญ (ลงล่าง)"
                  :data-testid="`timeline-overlay-down-${track.id}`"
                  @click="emit('reorder-overlay-track', track.id, ascIndex - 1)"
                >
                  ↓
                </button>
                <button
                  v-if="!readOnly"
                  type="button"
                  class="stl-head-icon-btn"
                  title="เพิ่มคลิปเสริมบนแทร็กนี้ที่หัวอ่าน"
                  :data-testid="`timeline-overlay-add-clip-${track.id}`"
                  @click="handleAddOverlayClipOnTrack(track.id)"
                >
                  +
                </button>
                <button
                  v-if="!readOnly"
                  type="button"
                  class="stl-head-icon-btn stl-head-icon-btn--danger"
                  title="ลบแทร็กเสริม"
                  :data-testid="`timeline-overlay-delete-${track.id}`"
                  @click="emit('delete-overlay-track', track.id)"
                >
                  ×
                </button>
              </div>
            </div>
            <div class="stl-track-lane stl-overlay-lane-grid" :style="{ width: `${laneWidthPx}px` }">
              <div
                v-for="clip in track.clips"
                :key="clip.id"
                class="stl-overlay-clip"
                :class="{
                  'stl-overlay-clip--active':
                    track.id === selectedOverlayTrackId && clip.id === selectedOverlayClipId,
                  'stl-overlay-clip--wave': clip.wave !== null,
                  'stl-overlay-clip--cont': clip.is_continuation,
                  'stl-overlay-clip--err': overlayClipSeverity(track.id, clip) === 'error',
                  'stl-overlay-clip--warn': overlayClipSeverity(track.id, clip) === 'warning',
                }"
                :style="{
                  left: `${beatToX(clip.start_beat)}px`,
                  width: `${Math.max(clip.duration_beats * pxPerBeat, 32)}px`,
                }"
                :data-testid="`timeline-overlay-clip-${clip.id}`"
                @pointerdown="startOverlayMove(track.id, clip, $event)"
                @click.stop="emit('select-overlay-clip', track.id, clip.id, true)"
              >
                <div
                  v-if="!readOnly"
                  class="stl-resize-handle-left"
                  title="ลากขอบซ้ายเพื่อปรับบีตเริ่ม (Esc ยกเลิก)"
                  :data-testid="`timeline-overlay-trim-left-${clip.id}`"
                  @pointerdown="startOverlayTrimLeft(track.id, clip, $event)"
                />
                <span v-if="clip.wave" class="stl-ov-badge" title="คลิปเวฟ">⚡</span>
                <span v-else-if="clip.is_continuation" class="stl-ov-badge" title="คลิปต่อเนื่อง (is_continuation)">↳</span>
                <span class="stl-ov-label">
                  {{ clip.label || `${clip.move.action} (${clip.move.hand})` }}
                </span>
                <span class="stl-ov-target">{{ formatOverlayTarget(clip) }}</span>
                <span class="stl-ov-dur st-mono">{{ clip.duration_beats }}♩</span>
                <div
                  v-if="!readOnly"
                  class="stl-resize-handle"
                  title="ลากขอบขวาเพื่อยืด/หดความยาวคลิปเสริม (Esc ยกเลิก)"
                  :data-testid="`timeline-overlay-trim-${clip.id}`"
                  @pointerdown="startOverlayTrim(track.id, clip, $event)"
                />
              </div>
              <div
                class="stl-playhead"
                :style="{ transform: `translate3d(${playheadX}px, 0, 0)` }"
              />
            </div>
          </div>
        </div>
      </div>
    </div>

    <!-- ══ โหมด 2: ตารางคิวอย่างง่าย (Quick Step Table) ══ -->
    <div v-else class="stl-table-wrap" data-testid="timeline-quick-table">
      <table v-if="clipRanges.length > 0" class="stl-table">
        <thead>
          <tr>
            <th class="stl-col-num">#</th>
            <th class="stl-col-range">ช่วงบีต</th>
            <th class="stl-col-dur">ความยาว (บีต)</th>
            <th class="stl-col-kind">ประเภท</th>
            <th>สัญญาณ / คำร้อง</th>
            <th class="stl-col-moves">สั่งท่า (ที่นั่ง)</th>
            <th class="stl-col-acts">จัดการ</th>
          </tr>
        </thead>
        <tbody>
          <tr
            v-for="r in clipRanges"
            :key="r.clip.id"
            class="stl-table-row"
            :class="{ 'stl-table-row--active': r.clip.id === selectedClipId }"
            :data-testid="`quick-table-row-${r.clip.id}`"
            @click="emit('select-clip', r.clip.id, true)"
          >
            <td class="st-mono">{{ r.index + 1 }}</td>
            <td class="st-mono">{{ r.startBeat }}–{{ r.endBeat }}</td>
            <td @click.stop>
              <input
                type="number"
                :min="MIN_CLIP_BEATS"
                :max="MAX_CLIP_BEATS"
                class="st-field st-mono stl-table-input stl-table-num"
                :value="r.clip.duration_beats"
                :disabled="readOnly"
                :data-testid="`quick-table-duration-${r.clip.id}`"
                @focus="emit('select-clip', r.clip.id, false)"
                @change="onTableDurationChange(r.clip.id, $event)"
              />
            </td>
            <td @click.stop>
              <select
                class="st-field stl-table-input"
                :value="r.clip.kind"
                :disabled="readOnly"
                :data-testid="`quick-table-kind-${r.clip.id}`"
                @focus="emit('select-clip', r.clip.id, false)"
                @change="onTableKindChange(r.clip.id, $event)"
              >
                <option v-for="k in SIGNAL_KINDS" :key="k" :value="k">{{ k }}</option>
              </select>
            </td>
            <td @click.stop>
              <input
                type="text"
                class="st-field stl-table-input"
                :value="r.clip.signal"
                :disabled="readOnly"
                :data-testid="`quick-table-signal-${r.clip.id}`"
                @focus="emit('select-clip', r.clip.id, false)"
                @input="onTableSignalInput(r.clip.id, $event)"
              />
            </td>
            <td class="st-mono">{{ countMoveSeats(r.clip) }}</td>
            <td class="stl-table-actions" @click.stop>
              <button
                type="button"
                class="st-btn st-btn--ghost st-btn--sm"
                :disabled="readOnly"
                title="คัดลอกคิว"
                @click="emit('duplicate-clip', r.clip.id)"
              >
                คัดลอก
              </button>
              <button
                type="button"
                class="st-btn st-btn--ghost st-btn--sm"
                :disabled="readOnly"
                title="แบ่งครึ่งคิว"
                @click="handleSplitRange(r)"
              >
                ✂
              </button>
              <button
                type="button"
                class="st-btn st-btn--ghost st-btn--sm"
                :disabled="readOnly || r.index === 0"
                title="เลื่อนขึ้น"
                @click="emit('reorder-clip', r.clip.id, r.index - 1)"
              >
                ↑
              </button>
              <button
                type="button"
                class="st-btn st-btn--ghost st-btn--sm"
                :disabled="readOnly || r.index === clipRanges.length - 1"
                title="เลื่อนลง"
                @click="emit('reorder-clip', r.clip.id, r.index + 1)"
              >
                ↓
              </button>
              <button
                type="button"
                class="st-btn st-btn--ghost st-btn--sm stl-btn-danger"
                :disabled="readOnly"
                title="ลบคิว"
                @click="emit('delete-clip', r.clip.id)"
              >
                ลบ
              </button>
            </td>
          </tr>
        </tbody>
      </table>

      <div v-else class="stl-table-empty">
        <p>ยังไม่มีคิวในไทม์ไลน์</p>
        <button
          v-if="!readOnly"
          type="button"
          class="st-btn st-btn--outline st-btn--sm"
          @click="emit('add-clip')"
        >
          + เพิ่มคิวแรก
        </button>
      </div>
    </div>
  </section>
</template>

<style scoped>
.stl-root {
  display: flex;
  flex-direction: column;
  height: 100%;
  min-height: 0;
  background: var(--st-panel);
  border-top: 1px solid var(--st-line);
  color: var(--st-text);
}

.stl-resize-bar {
  height: 5px;
  flex-shrink: 0;
  cursor: row-resize;
  background: transparent;
  transition: background var(--st-fast) var(--st-ease);
}

.stl-resize-bar:hover {
  background: color-mix(in srgb, var(--st-accent) 45%, transparent);
}

.stl-toolbar {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  padding: 6px 10px;
  border-bottom: 1px solid var(--st-line);
  background: var(--st-panel-2);
}

.stl-mode-switch {
  display: inline-flex;
  border: 1px solid var(--st-line-strong);
  border-radius: var(--st-r-ctl);
  overflow: hidden;
  background: var(--st-bg);
}

.stl-mode-btn {
  padding: 5px 10px;
  font-size: 12px;
  color: var(--st-text-2);
  transition: background var(--st-fast) var(--st-ease), color var(--st-fast) var(--st-ease);
}

.stl-mode-btn:hover {
  color: var(--st-text);
}

.stl-mode-btn--active {
  background: color-mix(in srgb, var(--st-accent) 28%, transparent);
  color: var(--st-white);
  font-weight: 600;
}

.stl-actions {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 4px;
}

.stl-btn-danger {
  color: var(--st-danger);
}

.stl-meta-right {
  display: flex;
  align-items: center;
  gap: 10px;
}

.stl-zoom {
  display: flex;
  align-items: center;
  gap: 4px;
}

.stl-zoom input[type='range'] {
  width: 84px;
  border: 0;
  background: transparent;
}

.stl-total {
  font-size: 12px;
  color: var(--st-text-2);
  white-space: nowrap;
}

.stl-feedback {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  padding: 6px 12px;
  font-size: 12px;
  border-bottom: 1px solid var(--st-line);
  background: color-mix(in srgb, var(--st-info) 12%, transparent);
  color: var(--st-text);
}

.stl-feedback--err {
  background: color-mix(in srgb, var(--st-danger) 14%, transparent);
  color: var(--st-danger);
}

/* ── NLE Multi-Track ──────────────────────────────────────────────────────── */
.stl-nle-wrap {
  flex: 1;
  min-height: 0;
  display: flex;
  flex-direction: column;
}

.stl-nle-scroll {
  flex: 1;
  min-height: 0;
  overflow: auto;
}

.stl-nle-grid {
  display: flex;
  flex-direction: column;
  min-width: 100%;
}

.stl-track-row {
  display: flex;
  align-items: stretch;
  border-bottom: 1px solid var(--st-line);
  min-height: 44px;
}

.stl-track-row--ruler {
  min-height: 32px;
  background: var(--st-panel-2);
}

.stl-track-row--main {
  min-height: 62px;
}

.stl-track-row--overlay {
  min-height: 36px;
  background: color-mix(in srgb, var(--st-info) 6%, transparent);
}

.stl-track-head {
  position: sticky;
  left: 0;
  z-index: 6;
  width: 136px;
  flex: 0 0 136px;
  display: flex;
  flex-direction: column;
  justify-content: center;
  gap: 2px;
  padding: 4px 10px;
  background: var(--st-panel);
  border-right: 1px solid var(--st-line-strong);
}

.stl-track-name {
  font-size: 12px;
  font-weight: 600;
  color: var(--st-text);
}

.stl-track-sub {
  font-size: 10px;
  color: var(--st-text-3);
}

.stl-track-lane {
  position: relative;
  flex: 0 0 auto;
  overflow: hidden;
  background: var(--st-bg);
}

.stl-ruler-lane {
  cursor: ew-resize;
  background: var(--st-panel-2);
  user-select: none;
}

.stl-preroll {
  position: absolute;
  top: 0;
  bottom: 0;
  left: 0;
  background: color-mix(in srgb, var(--st-warn) 14%, transparent);
  border-right: 1px dashed var(--st-warn);
  display: flex;
  align-items: center;
  padding-left: 6px;
  pointer-events: none;
}

.stl-preroll-label {
  font-size: 10px;
  color: var(--st-warn);
  white-space: nowrap;
}

.stl-tick {
  position: absolute;
  top: 0;
  bottom: 0;
  width: 1px;
  background: color-mix(in srgb, var(--st-line) 70%, transparent);
  pointer-events: none;
}

.stl-tick--bar {
  background: var(--st-line-strong);
}

.stl-tick-label {
  position: absolute;
  top: 4px;
  left: 4px;
  font-size: 10px;
  color: var(--st-text-2);
  white-space: nowrap;
}

/* ── Lyrics Track Clips ───────────────────────────────────────────────────── */
.stl-lyric-clip {
  position: absolute;
  top: 5px;
  bottom: 5px;
  display: flex;
  align-items: center;
  gap: 5px;
  padding: 0 10px 0 6px;
  border: 1px solid color-mix(in srgb, var(--st-info) 55%, var(--st-line));
  border-radius: var(--st-r-tag);
  background: color-mix(in srgb, var(--st-info) 18%, var(--st-panel));
  cursor: grab;
  user-select: none;
  overflow: hidden;
}

.stl-lyric-clip--active {
  border-color: var(--st-info);
  box-shadow: 0 0 0 1px var(--st-info);
}

.stl-lyric-kind {
  font-size: 10px;
  color: var(--st-info);
  flex-shrink: 0;
}

.stl-lyric-text {
  font-size: 11px;
  color: var(--st-text);
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  flex: 1;
}

.stl-lyric-dur {
  font-size: 10px;
  color: var(--st-text-2);
  flex-shrink: 0;
}

/* ── Main Track Clips (Gapless) ───────────────────────────────────────────── */
.stl-main-clip {
  position: absolute;
  top: 5px;
  bottom: 5px;
  display: flex;
  flex-direction: column;
  justify-content: space-between;
  padding: 4px 10px 4px 6px;
  border: 1px solid var(--st-line-strong);
  border-radius: var(--st-r-tag);
  background: var(--st-panel);
  cursor: pointer;
  user-select: none;
  overflow: hidden;
  transition: border-color var(--st-fast) var(--st-ease), background var(--st-fast) var(--st-ease);
}

.stl-main-clip:hover {
  background: var(--st-hover);
}

.stl-main-clip--active {
  border-color: var(--st-accent);
  background: color-mix(in srgb, var(--st-accent) 18%, var(--st-panel));
  box-shadow: inset 0 0 0 1px var(--st-accent);
}

.stl-main-clip--error {
  border-bottom: 2px solid var(--st-danger);
}

.stl-main-clip--warn {
  border-bottom: 2px solid var(--st-warn);
}

.stl-clip-top {
  display: flex;
  align-items: center;
  gap: 5px;
  min-width: 0;
}

.stl-clip-idx {
  font-size: 10px;
  color: var(--st-text-3);
  flex-shrink: 0;
}

.stl-clip-signal {
  font-size: 12px;
  font-weight: 600;
  color: var(--st-text);
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  flex: 1;
}

.stl-issue-dot {
  width: 7px;
  height: 7px;
  border-radius: 999px;
  flex-shrink: 0;
}

.stl-issue-dot--err {
  background: var(--st-danger);
}

.stl-issue-dot--warn {
  background: var(--st-warn);
}

.stl-clip-bot {
  display: flex;
  align-items: center;
  gap: 6px;
  font-size: 10px;
  color: var(--st-text-2);
}

.stl-move-badge {
  border-radius: var(--st-r-tag);
  background: var(--st-panel-2);
  border: 1px solid var(--st-line);
  padding: 0 4px;
}

.stl-clip-order {
  margin-left: auto;
  display: inline-flex;
  gap: 2px;
}

.stl-order-btn {
  border: 1px solid var(--st-line-strong);
  border-radius: 3px;
  background: var(--st-panel-2);
  padding: 0 4px;
  font-size: 10px;
  line-height: 1.4;
  color: var(--st-text);
}

.stl-order-btn:disabled {
  opacity: 0.35;
  cursor: not-allowed;
}

.stl-resize-handle {
  position: absolute;
  top: 0;
  right: 0;
  bottom: 0;
  width: 8px;
  cursor: col-resize;
  background: transparent;
}

.stl-resize-handle:hover {
  background: color-mix(in srgb, var(--st-accent) 55%, transparent);
}

.stl-resize-handle-left {
  position: absolute;
  top: 0;
  left: 0;
  bottom: 0;
  width: 7px;
  cursor: col-resize;
  background: transparent;
}

.stl-resize-handle-left:hover {
  background: color-mix(in srgb, var(--st-info) 55%, transparent);
}

.stl-rolling-handle {
  position: absolute;
  top: 0;
  right: -4px;
  bottom: 0;
  width: 10px;
  cursor: ew-resize;
  z-index: 4;
  background: color-mix(in srgb, var(--st-warn) 45%, transparent);
  border-left: 1px solid var(--st-warn);
  border-right: 1px solid var(--st-warn);
}

.stl-track-head-top {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 4px;
}

.stl-mode-pill {
  font-size: 9px;
  padding: 1px 4px;
  border-radius: 3px;
  background: color-mix(in srgb, var(--st-warn) 22%, transparent);
  color: var(--st-warn);
  font-weight: 600;
}

.stl-track-controls {
  display: flex;
  align-items: center;
  gap: 2px;
  margin-top: 2px;
}

.stl-head-icon-btn {
  border: 1px solid var(--st-line);
  border-radius: 3px;
  background: var(--st-bg);
  color: var(--st-text-2);
  padding: 1px 4px;
  font-size: 10px;
  line-height: 1.3;
}

.stl-head-icon-btn:hover:not(:disabled) {
  border-color: var(--st-line-strong);
  color: var(--st-text);
}

.stl-head-icon-btn:disabled {
  opacity: 0.35;
  cursor: not-allowed;
}

.stl-head-icon-btn--on {
  border-color: var(--st-accent);
  color: var(--st-white);
}

.stl-head-icon-btn--warn {
  border-color: var(--st-warn);
  color: var(--st-warn);
}

.stl-head-icon-btn--danger {
  color: var(--st-danger);
}

.stl-track-row--sections {
  min-height: 30px;
}

.stl-sections-lane {
  min-height: 30px;
  background: var(--st-panel-2);
}

.stl-section-chip {
  position: absolute;
  top: 4px;
  bottom: 4px;
  display: flex;
  align-items: center;
  gap: 6px;
  padding: 0 10px 0 6px;
  border-radius: var(--st-r-tag);
  border: 1px solid var(--st-line-strong);
  font-size: 11px;
  color: var(--st-white);
  cursor: grab;
  overflow: hidden;
}

.stl-section-chip--active {
  outline: 1px solid var(--st-white);
  z-index: 3;
}

.stl-sec--slate {
  background: color-mix(in srgb, var(--st-text-3) 26%, var(--st-panel));
  border-color: var(--st-text-3);
}

.stl-sec--red {
  background: color-mix(in srgb, var(--st-danger) 24%, var(--st-panel));
  border-color: var(--st-danger);
}

.stl-sec--amber {
  background: color-mix(in srgb, var(--st-warn) 24%, var(--st-panel));
  border-color: var(--st-warn);
}

.stl-sec--blue {
  background: color-mix(in srgb, var(--st-info) 24%, var(--st-panel));
  border-color: var(--st-info);
}

.stl-sec--purple {
  background: color-mix(in srgb, var(--st-accent) 26%, var(--st-panel));
  border-color: var(--st-accent);
}

.stl-section-label {
  font-weight: 600;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.stl-section-dur {
  margin-left: auto;
  font-size: 10px;
  color: var(--st-text-2);
  flex-shrink: 0;
}

.stl-track-row--muted {
  opacity: 0.55;
}

.stl-overlay-lane-grid {
  min-height: 44px;
  background: var(--st-bg);
}

.stl-overlay-clip {
  position: absolute;
  top: 5px;
  bottom: 5px;
  display: flex;
  align-items: center;
  gap: 5px;
  padding: 0 10px 0 9px;
  border: 1px solid var(--st-info);
  border-radius: var(--st-r-ctl);
  background: color-mix(in srgb, var(--st-info) 18%, var(--st-panel));
  color: var(--st-text);
  font-size: 11px;
  cursor: grab;
  overflow: hidden;
}

.stl-overlay-clip--wave {
  border-color: var(--st-warn);
  background: color-mix(in srgb, var(--st-warn) 18%, var(--st-panel));
}

.stl-overlay-clip--cont {
  border-style: dashed;
}

.stl-overlay-clip--active {
  outline: 2px solid var(--st-white);
  z-index: 3;
}

.stl-overlay-clip--err {
  border-color: var(--st-danger);
  background: color-mix(in srgb, var(--st-danger) 20%, var(--st-panel));
}

.stl-overlay-clip--warn {
  border-color: var(--st-warn);
}

.stl-ov-badge {
  font-size: 11px;
  flex-shrink: 0;
}

.stl-ov-label {
  font-weight: 600;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.stl-ov-target {
  font-size: 10px;
  color: var(--st-text-2);
  white-space: nowrap;
  flex-shrink: 0;
}

.stl-ov-dur {
  margin-left: auto;
  font-size: 10px;
  color: var(--st-text-2);
  flex-shrink: 0;
}

.stl-empty-lane {
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 14px 16px;
  font-size: 12px;
  color: var(--st-text-2);
}

/* ── 60fps Playhead (transform: translate3d ONLY) ─────────────────────────── */
.stl-playhead {
  position: absolute;
  top: 0;
  bottom: 0;
  left: 0;
  width: 2px;
  background: var(--st-danger);
  pointer-events: none;
  z-index: 5;
  will-change: transform;
}

.stl-playhead--head::before {
  content: '';
  position: absolute;
  top: 0;
  left: -4px;
  border-left: 5px solid transparent;
  border-right: 5px solid transparent;
  border-top: 7px solid var(--st-danger);
}

/* ── Quick Step Table ─────────────────────────────────────────────────────── */
.stl-table-wrap {
  flex: 1;
  min-height: 0;
  overflow: auto;
  padding: 8px 10px;
}

.stl-table {
  width: 100%;
  border-collapse: collapse;
  font-size: 12px;
}

.stl-table th,
.stl-table td {
  border-bottom: 1px solid var(--st-line);
  padding: 5px 8px;
  text-align: left;
  vertical-align: middle;
}

.stl-table th {
  color: var(--st-text-2);
  font-weight: 600;
  background: var(--st-panel-2);
  position: sticky;
  top: 0;
  z-index: 2;
}

.stl-table-row {
  cursor: pointer;
}

.stl-table-row:hover {
  background: var(--st-hover);
}

.stl-table-row--active {
  background: color-mix(in srgb, var(--st-accent) 16%, transparent);
}

.stl-col-num {
  width: 40px;
}

.stl-col-range {
  width: 82px;
}

.stl-col-dur {
  width: 108px;
}

.stl-col-kind {
  width: 150px;
}

.stl-col-moves {
  width: 104px;
}

.stl-col-acts {
  width: 220px;
}

.stl-table-input {
  padding: 4px 6px;
  font-size: 12px;
}

.stl-table-num {
  width: 76px;
}

.stl-table-actions {
  display: flex;
  flex-wrap: nowrap;
  gap: 2px;
}

.stl-table-empty {
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 8px;
  padding: 24px;
  color: var(--st-text-2);
  font-size: 13px;
}
</style>
