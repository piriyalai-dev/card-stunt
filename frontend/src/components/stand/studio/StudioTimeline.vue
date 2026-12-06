<script setup lang="ts">
import { computed, onBeforeUnmount, ref } from 'vue'
import type { StudioEditorMode } from '@/composables/stand/useStudioEditor'
import {
  canMergeBaseClips,
  MAX_CLIP_BEATS,
  MIN_CLIP_BEATS,
  type BaseClipRange,
} from '@/lib/stand/studioOps'
import {
  beatsPerBar,
  beatToMs,
  type BaseStateClip,
  type CompiledTimeline,
  type SignalKind,
  type TimelineSourceDoc,
} from '@/lib/stand/timelineCompiler'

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
    editorMode: StudioEditorMode
    readOnly?: boolean
    resizable?: boolean
  }>(),
  {
    readOnly: false,
    resizable: true,
  },
)

const emit = defineEmits<{
  (e: 'update:editorMode', mode: StudioEditorMode): void
  (e: 'select-clip', clipId: string, seekToStart?: boolean): void
  (e: 'select-lyric-block', blockId: string, seekToStart?: boolean): void
  (e: 'seek-beat', beat: number): void
  (e: 'add-clip'): void
  (e: 'duplicate-clip', clipId: string): void
  (e: 'split-clip', clipId: string, splitBeat: number): void
  (e: 'merge-next-clip', clipId: string): void
  (e: 'merge-rejected', payload: { clipId: string; reason: string }): void
  (e: 'delete-clip', clipId: string): void
  (e: 'reorder-clip', clipId: string, targetIndex: number): void
  (e: 'trim-clip', clipId: string, nextDurationBeats: number): void
  (
    e: 'update-clip-meta',
    clipId: string,
    patch: Partial<Pick<BaseStateClip, 'duration_beats' | 'signal' | 'kind'>>,
  ): void
  (e: 'add-lyric-block', startBeat: number): void
  (e: 'move-lyric', blockId: string, nextStartBeat: number): void
  (e: 'trim-lyric', blockId: string, nextDurationBeats: number): void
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

function handleAddLyricAtPlayhead(): void {
  if (props.readOnly) return
  actionFeedback.value = null
  emit('add-lyric-block', Math.max(0, Math.floor(props.playheadBeat)))
}

function countMoveSeats(clip: BaseStateClip): number {
  return Object.keys(clip.moves).filter((k) => (clip.moves[k]?.length ?? 0) > 0).length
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
      kind: 'scrub'
    }
  | {
      kind: 'resize-panel'
      lastClientY: number
    }

let activeDrag: DragState | null = null

function detachDragListeners(): void {
  if (typeof window === 'undefined') return
  window.removeEventListener('pointermove', onWindowPointerMove)
  window.removeEventListener('pointerup', onWindowPointerUp)
  window.removeEventListener('pointercancel', onWindowPointerUp)
  window.removeEventListener('keydown', onWindowKeyDown, true)
}

function attachDragListeners(): void {
  if (typeof window === 'undefined') return
  window.addEventListener('pointermove', onWindowPointerMove)
  window.addEventListener('pointerup', onWindowPointerUp)
  window.addEventListener('pointercancel', onWindowPointerUp)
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
  }
}

function onWindowPointerUp(): void {
  if (!activeDrag) return
  const kind = activeDrag.kind
  activeDrag = null
  detachDragListeners()
  if (kind === 'trim-clip' || kind === 'move-lyric' || kind === 'trim-lyric') {
    emit('commit-transaction')
  }
}

function onWindowKeyDown(ev: KeyboardEvent): void {
  if (!activeDrag || ev.key !== 'Escape') return
  const kind = activeDrag.kind
  if (kind === 'trim-clip' || kind === 'move-lyric' || kind === 'trim-lyric') {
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
    if (kind === 'trim-clip' || kind === 'move-lyric' || kind === 'trim-lyric') {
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
      @pointerdown="startPanelResize"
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
          :disabled="readOnly || !selectedRange"
          data-testid="timeline-split-clip"
          @click="handleSplitRange(selectedRange)"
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
          + เพิ่มบล็อกคำร้อง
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

          <!-- แถว 2: Lyrics Track -->
          <div class="stl-track-row">
            <div class="stl-track-head">
              <span class="stl-track-name">คำร้อง (Lyrics)</span>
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
              <span class="stl-track-name">คิวหลัก (Main)</span>
              <span class="stl-track-sub st-mono">{{ clipRanges.length }} คิว</span>
            </div>
            <div class="stl-track-lane stl-main-lane" :style="{ width: `${laneWidthPx}px` }">
              <div
                v-for="r in clipRanges"
                :key="r.clip.id"
                class="stl-main-clip"
                :class="{
                  'stl-main-clip--active': r.clip.id === selectedClipId && !selectedLyricBlockId,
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
                  v-if="!readOnly"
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

          <!-- แถว 4 (Read-Only): แจ้งเมื่อมี overlay_tracks อยู่เดิม -->
          <div
            v-if="doc.overlay_tracks.length > 0"
            class="stl-track-row stl-track-row--overlay"
            data-testid="timeline-overlay-readonly"
          >
            <div class="stl-track-head">
              <span class="stl-track-name">แทร็กท่าเสริม</span>
              <span class="stl-track-sub st-mono">{{ doc.overlay_tracks.length }} แทร็ก</span>
            </div>
            <div class="stl-track-lane stl-overlay-lane" :style="{ width: `${laneWidthPx}px` }">
              <span class="stl-overlay-note">
                แทร็กท่าเสริมที่มีอยู่: {{ doc.overlay_tracks.length }} แทร็ก — คงค่าอัตโนมัติเมื่อบันทึก · แก้ไขได้ใน Phase 4
              </span>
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

.stl-overlay-lane {
  display: flex;
  align-items: center;
  padding: 0 12px;
}

.stl-overlay-note {
  font-size: 12px;
  color: var(--st-text-2);
  white-space: nowrap;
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
