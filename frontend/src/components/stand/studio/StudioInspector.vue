<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import StageButton from '@/components/stand/StageButton.vue'
import type { StudioMovePreset } from '@/components/stand/studio/StudioAssetBin.vue'
import type { AmbiguousSeatMatch } from '@/lib/stand/studioOps'
import type {
  BaseStateClip,
  CompiledIssue,
  CompiledTimeline,
  CompilerMove,
  CompilerMoveInput,
  Hand,
  LyricTimelineBlock,
  OverlayClip,
  OverlayTrack,
  SectionColorKey,
  SignalKind,
  SongSectionMarker,
  TargetSelector,
  WaveDirection,
  WaveHoldMode,
  WaveSpec,
} from '@/lib/stand/timelineCompiler'
import { describe, label, swatch, type Dashboard } from '@/services/stand/rehearsal'
import type { StandLayout } from '@/types/stand'

const HANDS: readonly Hand[] = ['ซ้าย', 'ขวา', 'สองมือ']
const SIGNAL_KINDS: readonly SignalKind[] = ['นับ', 'คำร้อง', 'กลอง', 'กลองเปลี่ยนเพลง']
const QUICK_ACTIONS: readonly string[] = ['ยก', 'พลิก', 'ลง', 'เก็บ']
const WAVE_DIRECTIONS: readonly { value: WaveDirection; label: string }[] = [
  { value: 'left_to_right', label: 'ซ้าย → ขวา' },
  { value: 'right_to_left', label: 'ขวา → ซ้าย' },
  { value: 'bottom_to_top', label: 'ล่าง → บน' },
  { value: 'top_to_bottom', label: 'บน → ล่าง' },
  { value: 'center_out', label: 'กลางออกข้าง' },
  { value: 'edges_in', label: 'ข้างเข้ากลาง' },
]
const SECTION_COLORS: readonly { value: SectionColorKey; label: string }[] = [
  { value: 'slate', label: 'เทา (Slate)' },
  { value: 'red', label: 'แดง (Red)' },
  { value: 'amber', label: 'เหลือง (Amber)' },
  { value: 'blue', label: 'น้ำเงิน (Blue)' },
  { value: 'purple', label: 'ม่วง/สีคณะ (Purple)' },
]

const props = withDefaults(
  defineProps<{
    layout: StandLayout | null
    dashboard: Dashboard | null
    lyrics: string[]
    selectedClip: BaseStateClip | null
    selectedClipIndex?: number
    selectedLyricBlock: LyricTimelineBlock | null
    selectedOverlayTrack?: OverlayTrack | null
    selectedOverlayClip?: OverlayClip | null
    selectedSection?: SongSectionMarker | null
    overlayTracks?: readonly OverlayTrack[]
    selectedSeats: readonly string[] | Set<string>
    compiled: CompiledTimeline | null
    compileFatalError?: string
    readOnly?: boolean
    activePreset?: Partial<StudioMovePreset> | null
    ambiguousSeats?: readonly AmbiguousSeatMatch[]
    matchSummary?: string
    collapsible?: boolean
    simple?: boolean
    bpm?: number
    useIssuesDrawer?: boolean
    compatibleMoveSeats?: (move: CompilerMoveInput, seats: readonly string[]) => string[]
  }>(),
  {
    selectedClipIndex: -1,
    selectedOverlayTrack: null,
    selectedOverlayClip: null,
    selectedSection: null,
    overlayTracks: () => [],
    compileFatalError: '',
    readOnly: false,
    activePreset: null,
    ambiguousSeats: () => [],
    matchSummary: '',
    collapsible: true,
    bpm: 120,
  },
)

const emit = defineEmits<{
  (
    e: 'update-clip-meta',
    clipId: string,
    patch: Partial<
      Pick<
        BaseStateClip,
        'duration_beats' | 'signal' | 'kind' | 'line' | 'highlight' | 'movement_confirmed'
      >
    >,
  ): void
  (e: 'apply-move', clipId: string, seats: string[], move: CompilerMoveInput): void
  (e: 'clear-moves', clipId: string, seats: string[]): void
  (e: 'paint-targets', clipId: string, seats: string[], colorHex: string): void
  (e: 'clear-targets', clipId: string, seats: string[]): void
  (e: 'match-targets', clipId: string, seats: string[]): void
  (e: 'resolve-ambiguous', clipId: string, seat: string, option: CompilerMove): void
  (
    e: 'update-lyric',
    blockId: string,
    patch: Partial<
      Pick<LyricTimelineBlock, 'start_beat' | 'duration_beats' | 'kind' | 'line_no' | 'text' | 'highlight'>
    >,
  ): void
  (e: 'delete-lyric', blockId: string): void
  (e: 'clear-lyric-selection'): void
  (
    e: 'update-overlay-track',
    trackId: string,
    patch: Partial<Pick<OverlayTrack, 'name' | 'muted' | 'sync_locked'>>,
  ): void
  (
    e: 'update-overlay-clip',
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
  ): void
  (e: 'split-overlay-clip', trackId: string, clipId: string): void
  (e: 'bake-wave-clip', trackId: string, clipId: string): void
  (e: 'delete-overlay-clip', trackId: string, clipId: string): void
  (e: 'clear-overlay-selection'): void
  (
    e: 'update-section',
    sectionId: string,
    patch: Partial<Omit<SongSectionMarker, 'id'>>,
  ): void
  (e: 'delete-section', sectionId: string): void
  (e: 'clear-section-selection'): void
  (e: 'save-clip-as-pattern', clipId: string): void
  (e: 'clear-selected-seats'): void
  (e: 'jump-to-issue', issue: CompiledIssue): void
  (e: 'collapse'): void
}>()

// ── Local Move Authoring State ───────────────────────────────────────────────
const hand = ref<Hand>('ซ้าย')
const item = ref('')
const state = ref('')
const action = ref('ยก')
const appearance = ref('')
const visible = ref(true)
const retrigger = ref(false)
const targetColor = ref('#3b82f6')
const localError = ref('')
const showMoreDetails = ref(false)

function stepClipDuration(delta: number): void {
  if (!props.selectedClip || props.readOnly) return
  const next = Math.max(1, Math.min(512, props.selectedClip.duration_beats + delta))
  if (next !== props.selectedClip.duration_beats) {
    emit('update-clip-meta', props.selectedClip.id, { duration_beats: next })
  }
}

const seatList = computed<string[]>(() =>
  props.selectedSeats instanceof Set ? [...props.selectedSeats] : [...props.selectedSeats],
)

const itemNames = computed(() => Object.keys(props.dashboard?.equipment?.items ?? {}))
const itemStates = computed(() => {
  const statesObj = props.dashboard?.equipment?.items?.[item.value]?.states ?? {}
  return Object.entries(statesObj).map(([face, color]) => ({ face, color }))
})

watch(item, () => {
  const validFaces = itemStates.value.map((s) => s.face)
  if (!validFaces.includes(state.value)) {
    state.value = validFaces[0] ?? ''
  }
})

watch(
  () => props.activePreset,
  (next) => {
    if (!next) return
    if (next.hand !== undefined) hand.value = next.hand
    if (next.item !== undefined) item.value = next.item
    if (next.state !== undefined) state.value = next.state
    if (next.action !== undefined) action.value = next.action
    if (next.visible !== undefined) visible.value = next.visible
    if (next.retrigger !== undefined) retrigger.value = next.retrigger
  },
  { deep: true },
)

const errorIssues = computed<CompiledIssue[]>(() =>
  (props.compiled?.issues ?? []).filter((i) => i.severity === 'error'),
)
const warningIssues = computed<CompiledIssue[]>(() =>
  (props.compiled?.issues ?? []).filter((i) => i.severity === 'warning'),
)
const truncatedIssuesCount = computed(() => props.compiled?.truncated_issues_count ?? 0)

function formatSeatLabel(seatKey: string): string {
  if (!props.layout) return seatKey
  try {
    return label(props.layout, seatKey)
  } catch {
    return seatKey
  }
}

function seatMovesSummary(clip: BaseStateClip, seatKey: string): string {
  const moves = clip.moves[seatKey]
  if (!moves || moves.length === 0) return 'ค้างท่าเดิม'
  return moves.map((m) => describe(m)).join(' / ')
}

// ── Clip Property Handlers ───────────────────────────────────────────────────
function onClipSignalInput(ev: Event): void {
  if (!props.selectedClip || props.readOnly) return
  const val = (ev.target as HTMLInputElement).value
  emit('update-clip-meta', props.selectedClip.id, { signal: val })
}

function onClipKindChange(ev: Event): void {
  if (!props.selectedClip || props.readOnly) return
  const val = (ev.target as HTMLSelectElement).value as SignalKind
  emit('update-clip-meta', props.selectedClip.id, { kind: val })
}

function onClipDurationChange(ev: Event): void {
  if (!props.selectedClip || props.readOnly) return
  const input = ev.target as HTMLInputElement
  const raw = Number.parseInt(input.value, 10)
  if (props.simple) input.value = String(props.selectedClip.duration_beats)
  if (!Number.isFinite(raw)) return
  const clamped = Math.max(1, Math.min(512, raw))
  emit('update-clip-meta', props.selectedClip.id, { duration_beats: clamped })
}

function onClipLineChange(ev: Event): void {
  if (!props.selectedClip || props.readOnly) return
  const raw = (ev.target as HTMLSelectElement).value
  const line = raw === '' ? null : Number.parseInt(raw, 10)
  emit('update-clip-meta', props.selectedClip.id, { line })
}

function onClipHighlightInput(ev: Event): void {
  if (!props.selectedClip || props.readOnly) return
  const val = (ev.target as HTMLInputElement).value
  emit('update-clip-meta', props.selectedClip.id, { highlight: val })
}

function onClipConfirmedChange(ev: Event): void {
  if (!props.selectedClip || props.readOnly) return
  const checked = (ev.target as HTMLInputElement).checked
  emit('update-clip-meta', props.selectedClip.id, { movement_confirmed: checked })
}

// ── Move & Target Handlers ───────────────────────────────────────────────────
const proposedMove = computed<CompilerMoveInput>(() => ({
  action: action.value.trim(),
  hand: hand.value,
  item: item.value,
  state: item.value ? state.value : '',
  appearance: item.value ? '' : appearance.value.trim(),
  visible: visible.value,
  retrigger: retrigger.value,
}))
const compatibleSeats = computed(() =>
  props.compatibleMoveSeats && seatList.value.length > 0 && proposedMove.value.action && (!item.value || state.value)
    ? props.compatibleMoveSeats(proposedMove.value, seatList.value)
    : null,
)
const partialCompatibility = computed(() => compatibleSeats.value !== null && compatibleSeats.value.length < seatList.value.length)

function handleApplyMove(subset = false): void {
  if (!props.selectedClip || props.readOnly) return
  if (seatList.value.length === 0) {
    localError.value = 'กรุณาเลือกที่นั่งบนผังก่อนใส่ท่า'
    return
  }
  if (!action.value.trim()) {
    localError.value = 'กรุณาระบุคำสั่งท่า'
    return
  }
  if (item.value && !state.value) {
    localError.value = 'กรุณาเลือกหน้า/สถานะของอุปกรณ์'
    return
  }
  localError.value = ''
  const seats = subset ? compatibleSeats.value : seatList.value
  if (!seats?.length || (!subset && partialCompatibility.value)) return
  emit('apply-move', props.selectedClip.id, seats, proposedMove.value)
}

function handleClearMoves(): void {
  if (!props.selectedClip || props.readOnly || seatList.value.length === 0) return
  localError.value = ''
  emit('clear-moves', props.selectedClip.id, seatList.value)
}

function handlePaintTargets(): void {
  if (!props.selectedClip || props.readOnly || seatList.value.length === 0) return
  emit('paint-targets', props.selectedClip.id, seatList.value, targetColor.value)
}

function handleClearTargets(): void {
  if (!props.selectedClip || props.readOnly || seatList.value.length === 0) return
  emit('clear-targets', props.selectedClip.id, seatList.value)
}

function handleMatchTargets(): void {
  if (!props.selectedClip || props.readOnly) return
  emit('match-targets', props.selectedClip.id, seatList.value)
}

// ── Lyric Block Handlers ─────────────────────────────────────────────────────
function onLyricStartChange(ev: Event): void {
  if (!props.selectedLyricBlock || props.readOnly) return
  const raw = Number.parseInt((ev.target as HTMLInputElement).value, 10)
  if (!Number.isFinite(raw)) return
  emit('update-lyric', props.selectedLyricBlock.id, { start_beat: Math.max(0, raw) })
}

function onLyricDurationChange(ev: Event): void {
  if (!props.selectedLyricBlock || props.readOnly) return
  const raw = Number.parseInt((ev.target as HTMLInputElement).value, 10)
  if (!Number.isFinite(raw)) return
  emit('update-lyric', props.selectedLyricBlock.id, {
    duration_beats: Math.max(1, Math.min(512, raw)),
  })
}

function onLyricKindChange(ev: Event): void {
  if (!props.selectedLyricBlock || props.readOnly) return
  const val = (ev.target as HTMLSelectElement).value as SignalKind
  emit('update-lyric', props.selectedLyricBlock.id, { kind: val })
}

function onLyricLineNoChange(ev: Event): void {
  if (!props.selectedLyricBlock || props.readOnly) return
  const raw = (ev.target as HTMLSelectElement).value
  const lineNo = raw === '' ? null : Number.parseInt(raw, 10)
  const patch: Partial<Pick<LyricTimelineBlock, 'line_no' | 'text'>> = { line_no: lineNo }
  if (lineNo !== null && props.lyrics[lineNo - 1] && !props.selectedLyricBlock.text.trim()) {
    patch.text = props.lyrics[lineNo - 1]!
  }
  emit('update-lyric', props.selectedLyricBlock.id, patch)
}

function onLyricTextInput(ev: Event): void {
  if (!props.selectedLyricBlock || props.readOnly) return
  const val = (ev.target as HTMLInputElement).value
  emit('update-lyric', props.selectedLyricBlock.id, { text: val })
}

function onLyricHighlightInput(ev: Event): void {
  if (!props.selectedLyricBlock || props.readOnly) return
  const val = (ev.target as HTMLInputElement).value
  emit('update-lyric', props.selectedLyricBlock.id, { highlight: val })
}

function handleDeleteLyric(): void {
  if (!props.selectedLyricBlock || props.readOnly) return
  emit('delete-lyric', props.selectedLyricBlock.id)
}

// ── Overlay Track / Clip & Wave Handlers (Phase 4) ───────────────────────────
const zonesList = computed(() => props.dashboard?.zones ?? [])

const trackNameById = computed<Map<string, string>>(() => {
  const map = new Map<string, string>()
  for (const t of props.overlayTracks) {
    map.set(t.id, t.name)
  }
  return map
})

function formatIssueTracks(trackIds: readonly string[]): string {
  if (trackIds.length === 0) return ''
  return trackIds.map((id) => trackNameById.value.get(id) ?? id).join(' ↔ ')
}

const overlayMoveStates = computed(() => {
  const itemName = props.selectedOverlayClip?.move.item ?? ''
  const statesObj = props.dashboard?.equipment?.items?.[itemName]?.states ?? {}
  return Object.entries(statesObj).map(([face, color]) => ({ face, color }))
})

function patchOverlayClip(
  patch: Partial<{
    start_beat: number
    duration_beats: number
    label: string
    target: TargetSelector
    move: CompilerMoveInput
    wave: WaveSpec | null
    is_continuation: boolean
  }>,
): void {
  if (!props.selectedOverlayTrack || !props.selectedOverlayClip || props.readOnly) return
  emit('update-overlay-clip', props.selectedOverlayTrack.id, props.selectedOverlayClip.id, patch)
}

function patchOverlayMove(movePatch: Partial<CompilerMoveInput>): void {
  if (!props.selectedOverlayClip) return
  const cur = props.selectedOverlayClip.move
  const nextItem = movePatch.item !== undefined ? movePatch.item : cur.item
  let nextState = movePatch.state !== undefined ? movePatch.state : cur.state
  if (nextItem) {
    const validFaces = Object.keys(props.dashboard?.equipment?.items?.[nextItem]?.states ?? {})
    if (!validFaces.includes(nextState)) {
      nextState = validFaces[0] ?? ''
    }
  } else {
    nextState = ''
  }
  patchOverlayClip({
    move: {
      ...cur,
      ...movePatch,
      item: nextItem,
      state: nextState,
    },
  })
}

function onOverlayTargetTypeChange(ev: Event): void {
  const nextType = (ev.target as HTMLSelectElement).value as TargetSelector['type']
  if (nextType === 'global') {
    patchOverlayClip({ target: { type: 'global', zone_id: null, seats: [] } })
  } else if (nextType === 'zone') {
    const firstZone = zonesList.value[0]
    if (!firstZone) return
    patchOverlayClip({ target: { type: 'zone', zone_id: firstZone.id, seats: [] } })
  } else if (seatList.value.length > 0) {
    patchOverlayClip({ target: { type: 'seats', zone_id: null, seats: [...seatList.value] } })
  }
}

function onOverlayZoneChange(ev: Event): void {
  const zid = Number.parseInt((ev.target as HTMLSelectElement).value, 10)
  if (!Number.isFinite(zid)) return
  patchOverlayClip({ target: { type: 'zone', zone_id: zid, seats: [] } })
}

function applySelectedSeatsToOverlay(): void {
  if (seatList.value.length === 0) return
  patchOverlayClip({ target: { type: 'seats', zone_id: null, seats: [...seatList.value] } })
}

function toggleOverlayWave(ev: Event): void {
  const checked = (ev.target as HTMLInputElement).checked
  if (checked) {
    patchOverlayClip({
      wave: {
        direction: 'left_to_right',
        step_beats: 1,
        hold_mode: 'until_clip_end',
        hold_beats: null,
      },
    })
  } else {
    patchOverlayClip({ wave: null })
  }
}

function patchOverlayWave(wavePatch: Partial<WaveSpec>): void {
  const cur = props.selectedOverlayClip?.wave
  if (!cur) return
  const nextMode: WaveHoldMode = wavePatch.hold_mode ?? cur.hold_mode
  const next: WaveSpec = {
    direction: wavePatch.direction ?? cur.direction,
    step_beats: wavePatch.step_beats ?? cur.step_beats,
    hold_mode: nextMode,
    hold_beats:
      nextMode === 'fixed_beats'
        ? Math.max(1, Math.min(64, wavePatch.hold_beats ?? cur.hold_beats ?? 2))
        : null,
  }
  patchOverlayClip({ wave: next })
}

// ── Section Marker Handlers (Phase 4) ────────────────────────────────────────
function patchSection(patch: Partial<Omit<SongSectionMarker, 'id'>>): void {
  if (!props.selectedSection || props.readOnly) return
  emit('update-section', props.selectedSection.id, patch)
}
</script>

<template>
  <aside class="sin-root" aria-label="ตัวตรวจและแก้ไขคุณสมบัติ Studio">
    <header class="sin-head">
      <div class="sin-head-title">
        <span class="sin-title">
          {{
            selectedOverlayClip
              ? 'คุณสมบัติคลิปท่าเสริม'
              : selectedSection
                ? 'คุณสมบัติท่อนเพลง'
                : selectedLyricBlock
                  ? 'คุณสมบัติบล็อกคำร้อง'
                  : 'คุณสมบัติคิว & ตรวจสอบ'
          }}
        </span>
        <span v-if="readOnly" class="sin-ro-badge">อ่านอย่างเดียว</span>
      </div>
      <button
        v-if="collapsible"
        type="button"
        class="st-btn st-btn--ghost st-btn--sm"
        title="พับแผงขวา (])"
        aria-label="พับแผงคุณสมบัติ"
        @click="emit('collapse')"
      >
        ⟩
      </button>
    </header>

    <div class="sin-body">
      <!-- ══ โหมด 0: แก้ไขคลิปท่าเสริม & เวฟ (OverlayClip) ══ -->
      <section
        v-if="selectedOverlayClip && selectedOverlayTrack"
        class="sin-section"
        data-testid="inspector-overlay-form"
      >
        <div class="sin-sec-head">
          <h3 class="sin-sec-title">
            คลิปท่าเสริม · <span class="sin-muted">{{ selectedOverlayTrack.name }}</span>
          </h3>
          <button
            type="button"
            class="st-btn st-btn--ghost st-btn--sm"
            @click="emit('clear-overlay-selection')"
          >
            กลับไปดูคิวหลัก
          </button>
        </div>

        <div class="sin-track-bar">
          <input
            type="text"
            maxlength="120"
            class="st-field"
            :value="selectedOverlayTrack.name"
            :disabled="readOnly"
            aria-label="ชื่อแทร็กท่าเสริม"
            data-testid="inspector-overlay-track-name"
            @change="
              emit('update-overlay-track', selectedOverlayTrack.id, {
                name: ($event.target as HTMLInputElement).value,
              })
            "
          />
          <div class="sin-check-row">
            <label class="sin-check">
              <input
                type="checkbox"
                :checked="selectedOverlayTrack.sync_locked"
                :disabled="readOnly"
                @change="
                  emit('update-overlay-track', selectedOverlayTrack.id, {
                    sync_locked: ($event.target as HTMLInputElement).checked,
                  })
                "
              />
              <span>🔒 Sync-Lock</span>
            </label>
            <label class="sin-check">
              <input
                type="checkbox"
                :checked="selectedOverlayTrack.muted"
                :disabled="readOnly"
                @change="
                  emit('update-overlay-track', selectedOverlayTrack.id, {
                    muted: ($event.target as HTMLInputElement).checked,
                  })
                "
              />
              <span>🔇 ปิดเสียงแทร็ก</span>
            </label>
          </div>
        </div>

        <div
          v-if="selectedOverlayClip.is_continuation"
          class="sin-cont-banner"
          data-testid="inspector-overlay-continuation-badge"
        >
          <span>↳ คลิปต่อเนื่อง (is_continuation) — ไม่สั่งท่าซ้ำที่รอยต่อ</span>
          <button
            type="button"
            class="st-btn st-btn--ghost st-btn--sm"
            :disabled="readOnly"
            data-testid="inspector-clear-continuation"
            @click="patchOverlayClip({ is_continuation: false })"
          >
            ยกเลิกต่อเนื่อง
          </button>
        </div>

        <div>
          <label class="st-label" for="sin-ov-label">ป้ายชื่อคลิปเสริม</label>
          <input
            id="sin-ov-label"
            type="text"
            class="st-field"
            :value="selectedOverlayClip.label"
            :disabled="readOnly"
            data-testid="inspector-overlay-label"
            @input="patchOverlayClip({ label: ($event.target as HTMLInputElement).value })"
          />
        </div>

        <div class="sin-grid-2">
          <div>
            <label class="st-label" for="sin-ov-start">เริ่มที่บีต</label>
            <input
              id="sin-ov-start"
              type="number"
              min="0"
              class="st-field st-mono"
              :value="selectedOverlayClip.start_beat"
              :disabled="readOnly"
              data-testid="inspector-overlay-start"
              @change="
                patchOverlayClip({
                  start_beat: Math.max(0, Number.parseInt(($event.target as HTMLInputElement).value, 10) || 0),
                })
              "
            />
          </div>
          <div>
            <label class="st-label" for="sin-ov-dur">ความยาว (บีต)</label>
            <input
              id="sin-ov-dur"
              type="number"
              min="1"
              max="512"
              class="st-field st-mono"
              :value="selectedOverlayClip.duration_beats"
              :disabled="readOnly"
              data-testid="inspector-overlay-duration"
              @change="
                patchOverlayClip({
                  duration_beats: Math.max(
                    1,
                    Math.min(512, Number.parseInt(($event.target as HTMLInputElement).value, 10) || 1),
                  ),
                })
              "
            />
          </div>
        </div>

        <!-- เป้าหมาย -->
        <div class="sin-subblock">
          <label class="st-label" for="sin-ov-target-type">เป้าหมาย (TargetSelector)</label>
          <select
            id="sin-ov-target-type"
            class="st-field"
            :value="selectedOverlayClip.target.type"
            :disabled="readOnly"
            data-testid="inspector-overlay-target-type"
            @change="onOverlayTargetTypeChange"
          >
            <option value="global">ทั้งผัง (global)</option>
            <option value="zone" :disabled="zonesList.length === 0">โซน (zone)</option>
            <option value="seats" :disabled="seatList.length === 0 && selectedOverlayClip.target.type !== 'seats'">
              เฉพาะที่นั่ง (seats)
            </option>
          </select>

          <select
            v-if="selectedOverlayClip.target.type === 'zone'"
            class="st-field"
            :value="selectedOverlayClip.target.zone_id ?? ''"
            :disabled="readOnly"
            data-testid="inspector-overlay-zone"
            @change="onOverlayZoneChange"
          >
            <option v-for="z in zonesList" :key="z.id" :value="z.id">
              {{ z.name }} ({{ z.cells.length }} ที่นั่ง)
            </option>
          </select>

          <div v-else-if="selectedOverlayClip.target.type === 'seats'" class="sin-btn-row">
            <span class="sin-muted st-mono">
              {{ selectedOverlayClip.target.seats.length }} ที่นั่ง
            </span>
            <StageButton
              size="sm"
              variant="outline"
              :disabled="readOnly || seatList.length === 0"
              @click="applySelectedSeatsToOverlay"
            >
              ใช้ที่นั่งที่เลือกบนผัง ({{ seatList.length }})
            </StageButton>
          </div>
        </div>

        <!-- คำสั่งท่าเสริม -->
        <div class="sin-subblock">
          <div class="sin-grid-2">
            <div>
              <label class="st-label" for="sin-ov-hand">มือ</label>
              <select
                id="sin-ov-hand"
                class="st-field"
                :value="selectedOverlayClip.move.hand"
                :disabled="readOnly"
                data-testid="inspector-overlay-hand"
                @change="patchOverlayMove({ hand: ($event.target as HTMLSelectElement).value as Hand })"
              >
                <option v-for="h in HANDS" :key="h" :value="h">{{ h }}</option>
              </select>
            </div>
            <div>
              <label class="st-label" for="sin-ov-action">คำสั่งท่า</label>
              <input
                id="sin-ov-action"
                type="text"
                class="st-field"
                :value="selectedOverlayClip.move.action"
                :disabled="readOnly"
                data-testid="inspector-overlay-action"
                @change="patchOverlayMove({ action: ($event.target as HTMLInputElement).value })"
              />
            </div>
          </div>

          <div class="sin-grid-2">
            <div>
              <label class="st-label" for="sin-ov-item">อุปกรณ์</label>
              <select
                id="sin-ov-item"
                class="st-field"
                :value="selectedOverlayClip.move.item"
                :disabled="readOnly"
                @change="patchOverlayMove({ item: ($event.target as HTMLSelectElement).value })"
              >
                <option value="">ท่าเปล่า</option>
                <option v-for="name in itemNames" :key="name" :value="name">{{ name }}</option>
              </select>
            </div>
            <div v-if="selectedOverlayClip.move.item">
              <label class="st-label" for="sin-ov-state">หน้า / สี</label>
              <select
                id="sin-ov-state"
                class="st-field"
                :value="selectedOverlayClip.move.state"
                :disabled="readOnly"
                @change="patchOverlayMove({ state: ($event.target as HTMLSelectElement).value })"
              >
                <option v-for="st in overlayMoveStates" :key="st.face" :value="st.face">
                  {{ st.face }} ({{ st.color }})
                </option>
              </select>
            </div>
          </div>

          <div class="sin-check-row">
            <label class="sin-check">
              <input
                type="checkbox"
                :checked="selectedOverlayClip.move.visible"
                :disabled="readOnly"
                @change="patchOverlayMove({ visible: ($event.target as HTMLInputElement).checked })"
              />
              <span>แสดงสี / ถือค้าง</span>
            </label>
            <label class="sin-check">
              <input
                type="checkbox"
                :checked="selectedOverlayClip.move.retrigger"
                :disabled="readOnly"
                @change="patchOverlayMove({ retrigger: ($event.target as HTMLInputElement).checked })"
              />
              <span>สั่งทำท่าซ้ำ</span>
            </label>
          </div>
        </div>

        <hr class="st-divider" />

        <!-- ตั้งค่าเวฟ & Bake Wave -->
        <div class="sin-subblock">
          <label class="sin-check">
            <input
              type="checkbox"
              :checked="selectedOverlayClip.wave !== null"
              :disabled="readOnly"
              data-testid="inspector-overlay-wave-toggle"
              @change="toggleOverlayWave"
            />
            <span>⚡ โหมดท่าเวฟ</span>
          </label>

          <template v-if="selectedOverlayClip.wave">
            <div class="sin-grid-2">
              <div>
                <label class="st-label" for="sin-ov-wdir">ทิศทางเวฟ</label>
                <select
                  id="sin-ov-wdir"
                  class="st-field"
                  :value="selectedOverlayClip.wave.direction"
                  :disabled="readOnly"
                  data-testid="inspector-wave-direction"
                  @change="
                    patchOverlayWave({
                      direction: ($event.target as HTMLSelectElement).value as WaveDirection,
                    })
                  "
                >
                  <option v-for="d in WAVE_DIRECTIONS" :key="d.value" :value="d.value">
                    {{ d.label }}
                  </option>
                </select>
              </div>
              <div>
                <label class="st-label" for="sin-ov-wstep">ไล่ทีละ (จังหวะ 1–16)</label>
                <input
                  id="sin-ov-wstep"
                  type="number"
                  min="1"
                  max="16"
                  class="st-field st-mono"
                  :value="selectedOverlayClip.wave.step_beats"
                  :disabled="readOnly"
                  @change="
                    patchOverlayWave({
                      step_beats: Math.max(
                        1,
                        Math.min(16, Number.parseInt(($event.target as HTMLInputElement).value, 10) || 1),
                      ),
                    })
                  "
                />
              </div>
            </div>

            <div class="sin-grid-2">
              <div>
                <label class="st-label" for="sin-ov-wholdmode">โหมดค้างท่า</label>
                <select
                  id="sin-ov-wholdmode"
                  class="st-field"
                  :value="selectedOverlayClip.wave.hold_mode"
                  :disabled="readOnly"
                  @change="
                    patchOverlayWave({
                      hold_mode: ($event.target as HTMLSelectElement).value as WaveHoldMode,
                    })
                  "
                >
                  <option value="until_clip_end">ค้างจนจบคลิป</option>
                  <option value="fixed_beats">ค้างตามบีต</option>
                </select>
              </div>
              <div v-if="selectedOverlayClip.wave.hold_mode === 'fixed_beats'">
                <label class="st-label" for="sin-ov-whold">ค้างท่า (จังหวะ 1–64)</label>
                <input
                  id="sin-ov-whold"
                  type="number"
                  min="1"
                  max="64"
                  class="st-field st-mono"
                  :value="selectedOverlayClip.wave.hold_beats ?? 2"
                  :disabled="readOnly"
                  @change="
                    patchOverlayWave({
                      hold_beats: Math.max(
                        1,
                        Math.min(64, Number.parseInt(($event.target as HTMLInputElement).value, 10) || 1),
                      ),
                    })
                  "
                />
              </div>
            </div>

            <StageButton
              size="sm"
              :disabled="readOnly"
              data-testid="inspector-bake-wave"
              @click="emit('bake-wave-clip', selectedOverlayTrack.id, selectedOverlayClip.id)"
            >
              ⚡ แตกเวฟเป็นคลิปแยก (Bake Wave)
            </StageButton>
          </template>
        </div>

        <div class="sin-btn-row">
          <StageButton
            size="sm"
            variant="outline"
            :disabled="
              readOnly || selectedOverlayClip.wave !== null || selectedOverlayClip.duration_beats < 2
            "
            :title="
              selectedOverlayClip.wave !== null
                ? 'ห้ามแบ่งครึ่งคลิปเวฟโดยตรง กรุณาใช้ Bake Wave'
                : 'แบ่งครึ่งคลิปเสริม (ครึ่งหลังตั้ง is_continuation=true)'
            "
            data-testid="inspector-split-overlay"
            @click="emit('split-overlay-clip', selectedOverlayTrack.id, selectedOverlayClip.id)"
          >
            ✂ แบ่งครึ่งคลิปนี้
          </StageButton>
          <button
            type="button"
            class="st-btn st-btn--outline st-btn--sm sin-btn-danger"
            :disabled="readOnly"
            data-testid="inspector-delete-overlay"
            @click="emit('delete-overlay-clip', selectedOverlayTrack.id, selectedOverlayClip.id)"
          >
            ลบคลิปเสริม
          </button>
        </div>
      </section>

      <!-- ══ โหมด 0.5: แก้ไขมาร์กเกอร์ท่อนเพลง (SongSectionMarker) ══ -->
      <section
        v-else-if="selectedSection"
        class="sin-section"
        data-testid="inspector-section-form"
      >
        <div class="sin-sec-head">
          <h3 class="sin-sec-title">มาร์กเกอร์ท่อนเพลง</h3>
          <button
            type="button"
            class="st-btn st-btn--ghost st-btn--sm"
            @click="emit('clear-section-selection')"
          >
            กลับไปดูคิวหลัก
          </button>
        </div>

        <div>
          <label class="st-label" for="sin-sec-label">ชื่อท่อนเพลง</label>
          <input
            id="sin-sec-label"
            type="text"
            maxlength="80"
            class="st-field"
            :value="selectedSection.label"
            :disabled="readOnly"
            data-testid="inspector-section-label"
            @input="patchSection({ label: ($event.target as HTMLInputElement).value })"
          />
        </div>

        <div class="sin-grid-2">
          <div>
            <label class="st-label" for="sin-sec-start">เริ่มที่บีต</label>
            <input
              id="sin-sec-start"
              type="number"
              min="0"
              class="st-field st-mono"
              :value="selectedSection.start_beat"
              :disabled="readOnly"
              data-testid="inspector-section-start"
              @change="
                patchSection({
                  start_beat: Math.max(0, Number.parseInt(($event.target as HTMLInputElement).value, 10) || 0),
                })
              "
            />
          </div>
          <div>
            <label class="st-label" for="sin-sec-dur">ความยาว (1–1024 บีต)</label>
            <input
              id="sin-sec-dur"
              type="number"
              min="1"
              max="1024"
              class="st-field st-mono"
              :value="selectedSection.duration_beats"
              :disabled="readOnly"
              data-testid="inspector-section-duration"
              @change="
                patchSection({
                  duration_beats: Math.max(
                    1,
                    Math.min(1024, Number.parseInt(($event.target as HTMLInputElement).value, 10) || 1),
                  ),
                })
              "
            />
          </div>
        </div>

        <div>
          <label class="st-label" for="sin-sec-color">สีแถบท่อนเพลง</label>
          <select
            id="sin-sec-color"
            class="st-field"
            :value="selectedSection.color_key"
            :disabled="readOnly"
            data-testid="inspector-section-color"
            @change="
              patchSection({
                color_key: ($event.target as HTMLSelectElement).value as SectionColorKey,
              })
            "
          >
            <option v-for="c in SECTION_COLORS" :key="c.value" :value="c.value">
              {{ c.label }}
            </option>
          </select>
        </div>

        <div class="sin-danger-row">
          <button
            type="button"
            class="st-btn st-btn--outline st-btn--sm sin-btn-danger"
            :disabled="readOnly"
            data-testid="inspector-delete-section"
            @click="emit('delete-section', selectedSection.id)"
          >
            ลบมาร์กเกอร์ท่อนเพลง
          </button>
        </div>
      </section>

      <!-- ══ โหมด 1: แก้ไขบล็อกคำร้อง (LyricTimelineBlock) ══ -->
      <section
        v-else-if="selectedLyricBlock"
        class="sin-section"
        data-testid="inspector-lyric-form"
      >
        <div class="sin-sec-head">
          <h3 class="sin-sec-title">บล็อกคำร้องที่เลือก</h3>
          <button
            type="button"
            class="st-btn st-btn--ghost st-btn--sm"
            @click="emit('clear-lyric-selection')"
          >
            กลับไปดูคิวหลัก
          </button>
        </div>

        <div class="sin-grid-2">
          <div>
            <label class="st-label" for="sin-lyric-start">เริ่มที่บีต</label>
            <input
              id="sin-lyric-start"
              type="number"
              min="0"
              class="st-field st-mono"
              :value="selectedLyricBlock.start_beat"
              :disabled="readOnly"
              data-testid="inspector-lyric-start"
              @change="onLyricStartChange"
            />
          </div>
          <div>
            <label class="st-label" for="sin-lyric-dur">ความยาว (บีต)</label>
            <input
              id="sin-lyric-dur"
              type="number"
              min="1"
              max="512"
              class="st-field st-mono"
              :value="selectedLyricBlock.duration_beats"
              :disabled="readOnly"
              data-testid="inspector-lyric-duration"
              @change="onLyricDurationChange"
            />
          </div>
        </div>

        <div>
          <label class="st-label" for="sin-lyric-kind">ประเภทสัญญาณ</label>
          <select
            id="sin-lyric-kind"
            class="st-field"
            :value="selectedLyricBlock.kind"
            :disabled="readOnly"
            data-testid="inspector-lyric-kind"
            @change="onLyricKindChange"
          >
            <option v-for="k in SIGNAL_KINDS" :key="k" :value="k">{{ k }}</option>
          </select>
        </div>

        <div>
          <label class="st-label" for="sin-lyric-line">ผูกบรรทัดเนื้อร้อง</label>
          <select
            id="sin-lyric-line"
            class="st-field"
            :value="selectedLyricBlock.line_no ?? ''"
            :disabled="readOnly"
            data-testid="inspector-lyric-line"
            @change="onLyricLineNoChange"
          >
            <option value="">ไม่ผูกบรรทัด</option>
            <option v-for="(lineText, idx) in lyrics" :key="idx + 1" :value="idx + 1">
              {{ idx + 1 }}. {{ lineText }}
            </option>
          </select>
        </div>

        <div>
          <label class="st-label" for="sin-lyric-text">ข้อความคำร้อง / สัญญาณ</label>
          <input
            id="sin-lyric-text"
            type="text"
            class="st-field"
            :value="selectedLyricBlock.text"
            :disabled="readOnly"
            placeholder="เช่น พิริยาลัยเกริกไกร..."
            data-testid="inspector-lyric-text"
            @input="onLyricTextInput"
          />
        </div>

        <div>
          <label class="st-label" for="sin-lyric-hl">คำเน้น (Highlight)</label>
          <input
            id="sin-lyric-hl"
            type="text"
            class="st-field"
            :value="selectedLyricBlock.highlight"
            :disabled="readOnly"
            placeholder="ระบุคำที่ต้องการไฮไลต์"
            data-testid="inspector-lyric-highlight"
            @input="onLyricHighlightInput"
          />
        </div>

        <div class="sin-danger-row">
          <button
            type="button"
            class="st-btn st-btn--outline st-btn--sm sin-btn-danger"
            :disabled="readOnly"
            data-testid="inspector-lyric-delete"
            @click="handleDeleteLyric"
          >
            ลบบล็อกคำร้อง
          </button>
        </div>
      </section>

      <!-- ══ โหมด 2: แก้ไขคลิปฐาน (BaseStateClip) ══ -->
      <section
        v-else-if="selectedClip"
        class="sin-section"
        data-testid="inspector-clip-form"
      >
        <div class="sin-sec-head">
          <h3 class="sin-sec-title">
            {{ simple ? 'ตั้งค่าท่าเชียร์' : 'คิวหลัก' }}
            <span v-if="selectedClipIndex >= 0" class="st-mono sin-muted">
              #{{ selectedClipIndex + 1 }}
            </span>
          </h3>
          <button
            v-if="!simple"
            type="button"
            class="st-btn st-btn--ghost st-btn--sm"
            :disabled="readOnly"
            data-testid="inspector-save-pattern"
            @click="emit('save-clip-as-pattern', selectedClip.id)"
          >
            + บันทึกแพทเทิร์น
          </button>
        </div>

        <div>
          <label class="st-label" for="sin-clip-signal">สัญญาณเริ่มท่า</label>
          <input
            id="sin-clip-signal"
            type="text"
            class="st-field"
            :value="selectedClip.signal"
            :disabled="readOnly"
            placeholder="เช่น นับ 1-8 หรือคำร้องเริ่ม"
            data-testid="inspector-clip-signal"
            @input="onClipSignalInput"
          />
        </div>

        <div class="sin-grid-2">
          <div>
            <label class="st-label" for="sin-clip-kind">{{ simple ? 'เริ่มเมื่อ' : 'ประเภท' }}</label>
            <select
              id="sin-clip-kind"
              class="st-field"
              :value="selectedClip.kind"
              :disabled="readOnly"
              data-testid="inspector-clip-kind"
              @change="onClipKindChange"
            >
              <option v-for="k in SIGNAL_KINDS" :key="k" :value="k">{{ k }}</option>
            </select>
          </div>
          <div>
            <label class="st-label" for="sin-clip-dur">{{ simple ? 'ระยะเวลา (จังหวะ)' : 'ความยาว (บีต)' }}</label>
            <div v-if="simple" class="sin-stepper">
              <button
                type="button"
                class="st-btn st-btn--outline st-btn--sm"
                aria-label="ลดจังหวะ"
                :disabled="readOnly || selectedClip.duration_beats <= 1"
                @click="stepClipDuration(-1)"
              >
                −
              </button>
              <input
                id="sin-clip-dur"
                type="number"
                min="1"
                max="512"
                class="st-field st-mono"
                :value="selectedClip.duration_beats"
                :disabled="readOnly"
                data-testid="inspector-clip-duration"
                @change="onClipDurationChange"
              />
              <button
                type="button"
                class="st-btn st-btn--outline st-btn--sm"
                aria-label="เพิ่มจังหวะ"
                :disabled="readOnly || selectedClip.duration_beats >= 512"
                @click="stepClipDuration(1)"
              >
                +
              </button>
            </div>
            <input
              v-else
              id="sin-clip-dur"
              type="number"
              min="1"
              max="512"
              class="st-field st-mono"
              :value="selectedClip.duration_beats"
              :disabled="readOnly"
              data-testid="inspector-clip-duration"
              @change="onClipDurationChange"
            />
            <span v-if="simple" class="sin-hint st-mono">
              ≈ {{ ((selectedClip.duration_beats * 60) / (bpm || 120)).toFixed(1) }} วินาที
            </span>
          </div>
        </div>

        <div>
          <label class="st-label" for="sin-clip-line">{{ simple ? 'ใช้คำร้องเป็นสัญญาณของท่านี้' : 'ผูกบรรทัดเนื้อร้อง' }}</label>
          <select
            id="sin-clip-line"
            class="st-field"
            :value="selectedClip.line ?? ''"
            :disabled="readOnly"
            data-testid="inspector-clip-line"
            @change="onClipLineChange"
          >
            <option value="">ไม่ผูกบรรทัด</option>
            <option v-for="(lineText, idx) in lyrics" :key="idx + 1" :value="idx + 1">
              {{ idx + 1 }}. {{ lineText }}
            </option>
          </select>
        </div>

        <template v-if="!simple">
          <div>
            <label class="st-label" for="sin-clip-hl">คำเน้นในบรรทัด</label>
            <input
              id="sin-clip-hl"
              type="text"
              class="st-field"
              :value="selectedClip.highlight"
              :disabled="readOnly"
              placeholder="เช่น คำ|สัญญาณ"
              data-testid="inspector-clip-highlight"
              @input="onClipHighlightInput"
            />
          </div>

          <label class="sin-check">
            <input
              type="checkbox"
              :checked="selectedClip.movement_confirmed"
              :disabled="readOnly"
              data-testid="inspector-clip-confirmed"
              @change="onClipConfirmedChange"
            />
            <span>ตรวจทานท่านี้แล้ว</span>
          </label>
        </template>

        <hr class="st-divider" />

        <!-- ── ส่วนใส่ท่าให้ที่นั่งที่เลือก ── -->
        <div class="sin-subblock">
          <div class="sin-sec-head">
            <h4 class="sin-sub-title">
              {{ simple ? 'คำสั่งสำหรับที่นั่งที่เลือก' : 'ใส่ท่าให้ที่นั่งที่เลือก' }}
              <span class="st-mono sin-pill">{{ seatList.length }}</span>
            </h4>
            <button
              v-if="seatList.length > 0"
              type="button"
              class="st-btn st-btn--ghost st-btn--sm"
              @click="emit('clear-selected-seats')"
            >
              ล้างที่เลือก
            </button>
          </div>

          <p v-if="simple && seatList.length === 0" class="sin-empty-seats">
            เลือกที่นั่งบนผังก่อน แล้วเลือกมือและอุปกรณ์ที่ต้องการให้นักเรียนยก
          </p>

          <template v-else>
          <div class="sin-grid-2">
            <div>
              <label class="st-label" for="sin-move-hand">มือ</label>
              <select
                id="sin-move-hand"
                v-model="hand"
                class="st-field"
                :disabled="readOnly"
                data-testid="inspector-move-hand"
              >
                <option v-for="h in HANDS" :key="h" :value="h">{{ h }}</option>
              </select>
            </div>
            <div>
              <label class="st-label" for="sin-move-action">คำสั่งท่า</label>
              <input
                id="sin-move-action"
                v-model="action"
                type="text"
                class="st-field"
                :disabled="readOnly"
                placeholder="ยก / พลิก / เก็บ"
                data-testid="inspector-move-action"
              />
            </div>
          </div>

          <div class="sin-chip-row">
            <button
              v-for="qa in QUICK_ACTIONS"
              :key="qa"
              type="button"
              class="sin-mini-chip"
              :disabled="readOnly"
              @click="action = qa; visible = qa !== 'เก็บ' && qa !== 'ลง'"
            >
              {{ qa }}
            </button>
          </div>

          <div>
            <label class="st-label" for="sin-move-item">อุปกรณ์</label>
            <select
              id="sin-move-item"
              v-model="item"
              class="st-field"
              :disabled="readOnly"
              data-testid="inspector-move-item"
            >
              <option value="">ไม่ใช้อุปกรณ์ (ท่าเปล่า)</option>
              <option v-for="name in itemNames" :key="name" :value="name">{{ name }}</option>
            </select>
          </div>

          <div v-if="item">
            <label class="st-label" for="sin-move-state">หน้า / สีของอุปกรณ์</label>
            <select
              id="sin-move-state"
              v-model="state"
              class="st-field"
              :disabled="readOnly"
              data-testid="inspector-move-state"
            >
              <option v-for="st in itemStates" :key="st.face" :value="st.face">
                {{ st.face }} ({{ st.color }})
              </option>
            </select>
          </div>

          <div v-else>
            <label class="st-label" for="sin-move-appearance">สีที่เห็น (กรณีไม่ใช้อุปกรณ์)</label>
            <input
              id="sin-move-appearance"
              v-model="appearance"
              type="text"
              class="st-field"
              :disabled="readOnly"
              placeholder="เว้นว่าง หรือระบุสี #rrggbb"
            />
          </div>

          <div v-if="!simple" class="sin-check-row">
            <label class="sin-check">
              <input v-model="visible" type="checkbox" :disabled="readOnly" />
              <span>แสดงสี / ถือค้าง</span>
            </label>
            <label class="sin-check">
              <input v-model="retrigger" type="checkbox" :disabled="readOnly" />
              <span>สั่งทำท่าซ้ำในคิวนี้</span>
            </label>
          </div>

          <p v-if="localError" class="sin-inline-err">{{ localError }}</p>
          <p v-if="compatibleSeats && seatList.length" class="sin-hint" role="status">
            ใช้ท่านี้ได้ {{ compatibleSeats.length }} จาก {{ seatList.length }} ที่นั่ง
          </p>

          <div class="sin-btn-row">
            <StageButton
              size="sm"
              :disabled="readOnly || seatList.length === 0 || partialCompatibility"
              data-testid="inspector-apply-move"
              @click="handleApplyMove()"
            >
              {{ simple ? `ใช้กับ ${seatList.length} ที่นั่ง` : 'ใส่ท่าให้ที่เลือก' }}
            </StageButton>
            <StageButton
              v-if="partialCompatibility && compatibleSeats?.length"
              size="sm"
              variant="outline"
              :disabled="readOnly"
              data-testid="inspector-apply-compatible"
              @click="handleApplyMove(true)"
            >
              ใช้กับ {{ compatibleSeats.length }} ที่นั่งที่อุปกรณ์ตรงกัน
            </StageButton>
            <StageButton
              size="sm"
              variant="outline"
              :disabled="readOnly || seatList.length === 0"
              data-testid="inspector-clear-moves"
              @click="handleClearMoves"
            >
              ตั้งเป็นค้างท่าเดิม
            </StageButton>
          </div>
          </template>
        </div>

        <button
          v-if="simple"
          type="button"
          class="st-btn st-btn--ghost st-btn--sm sin-more-btn"
          @click="showMoreDetails = !showMoreDetails"
        >
          รายละเอียดเพิ่มเติม {{ showMoreDetails ? '▴' : '▾' }}
        </button>

        <template v-if="!simple || showMoreDetails">
          <div v-if="simple" class="sin-subblock sin-more-box">
            <div>
              <label class="st-label" for="sin-clip-hl">คำเน้นในบรรทัด</label>
              <input
                id="sin-clip-hl"
                type="text"
                class="st-field"
                :value="selectedClip.highlight"
                :disabled="readOnly"
                placeholder="เช่น คำ|สัญญาณ"
                data-testid="inspector-clip-highlight"
                @input="onClipHighlightInput"
              />
            </div>

            <label class="sin-check">
              <input
                type="checkbox"
                :checked="selectedClip.movement_confirmed"
                :disabled="readOnly"
                data-testid="inspector-clip-confirmed"
                @change="onClipConfirmedChange"
              />
              <span>ตรวจทานท่านี้แล้ว</span>
            </label>

            <label class="sin-check">
              <input v-model="retrigger" type="checkbox" :disabled="readOnly" />
              <span>สั่งทำท่าซ้ำในคิวนี้</span>
            </label>

            <button
              type="button"
              class="st-btn st-btn--outline st-btn--sm"
              :disabled="readOnly"
              data-testid="inspector-save-pattern"
              @click="emit('save-clip-as-pattern', selectedClip.id)"
            >
              + บันทึกท่านี้ไว้ใช้ซ้ำ
            </button>
          </div>

          <hr class="st-divider" />

          <!-- ── ส่วนภาพที่ต้องการ (กำหนดสีร่าง) ── -->
          <div class="sin-subblock">
            <h4 class="sin-sub-title">ภาพที่ต้องการ (กำหนดสีร่าง)</h4>
            <div class="sin-color-row">
              <input
                v-model="targetColor"
                type="color"
                class="sin-color-input"
                :disabled="readOnly"
                aria-label="เลือกสีที่ต้องการ"
              />
              <span class="st-mono sin-muted">{{ targetColor }}</span>
              <StageButton
                size="sm"
                variant="outline"
                :disabled="readOnly || seatList.length === 0"
                data-testid="inspector-paint-targets"
                @click="handlePaintTargets"
              >
                ระบายสีที่ต้องการ
              </StageButton>
            </div>

            <div class="sin-btn-row">
              <StageButton
                size="sm"
                variant="ghost"
                :disabled="readOnly || seatList.length === 0"
                data-testid="inspector-clear-targets"
                @click="handleClearTargets"
              >
                ล้างสีที่ต้องการ
              </StageButton>
              <StageButton
                size="sm"
                variant="outline"
                :disabled="readOnly"
                data-testid="inspector-match-targets"
                @click="handleMatchTargets"
              >
                จับคู่สีกับอุปกรณ์
              </StageButton>
            </div>

            <p v-if="matchSummary" class="sin-hint">{{ matchSummary }}</p>

            <div v-if="ambiguousSeats.length > 0" class="sin-amb-box">
              <p class="sin-amb-title">
                เลือกวิธีจับคู่ที่นั่งที่มีหลายตัวเลือก ({{ ambiguousSeats.length }})
              </p>
              <div v-for="amb in ambiguousSeats" :key="amb.seat" class="sin-amb-row">
                <span class="st-mono sin-amb-seat">{{ formatSeatLabel(amb.seat) }}</span>
                <div class="sin-amb-opts">
                  <button
                    v-for="(opt, idx) in amb.options"
                    :key="idx"
                    type="button"
                    class="sin-mini-chip"
                    :disabled="readOnly"
                    @click="emit('resolve-ambiguous', selectedClip.id, amb.seat, opt)"
                  >
                    {{ describe(opt) }}
                  </button>
                </div>
              </div>
            </div>
          </div>
        </template>

        <!-- ── สรุปท่าของที่นั่งที่เลือกในคิวนี้ ── -->
        <div v-if="seatList.length > 0" class="sin-subblock">
          <hr class="st-divider" />
          <h4 class="sin-sub-title">ท่าของที่นั่งที่เลือกในคิวนี้</h4>
          <ul class="sin-seat-summary">
            <li v-for="sk in seatList.slice(0, 12)" :key="sk" class="sin-seat-item">
              <span class="st-mono sin-seat-code">{{ formatSeatLabel(sk) }}</span>
              <span class="sin-seat-desc">{{ seatMovesSummary(selectedClip, sk) }}</span>
              <span
                v-if="selectedClip.targets[sk]"
                class="sin-target-dot"
                :style="swatch(selectedClip.targets[sk])"
                :title="`สีเป้าหมาย: ${selectedClip.targets[sk]}`"
              />
            </li>
          </ul>
          <p v-if="seatList.length > 12" class="sin-hint">
            และอีก {{ seatList.length - 12 }} ที่นั่ง
          </p>
        </div>
      </section>

      <!-- ══ ยังไม่ได้เลือกคลิปหรือบล็อก ══ -->
      <section v-else class="sin-empty">
        <p class="sin-empty-title">ยังไม่ได้เลือกคิว</p>
        <p class="sin-hint">เลือกคิวบนไทม์ไลน์หรือเพิ่มคิวใหม่เพื่อแก้ไขคุณสมบัติและคำสั่งท่า</p>
      </section>

      <hr class="st-divider" />

      <!-- ══ ส่วนตรวจสอบ Issues (CompiledTimeline.issues) ══ -->
      <section v-if="!useIssuesDrawer" class="sin-issues" data-testid="inspector-issues-section">
        <div class="sin-sec-head">
          <h3 class="sin-sec-title">ตรวจสอบความพร้อม (Issues)</h3>
          <div class="sin-issue-counts st-mono">
            <span class="sin-cnt sin-cnt--err" data-testid="inspector-error-count">
              {{ errorIssues.length }} ผิดพลาด
            </span>
            <span class="sin-cnt sin-cnt--warn" data-testid="inspector-warn-count">
              {{ warningIssues.length }} เตือน
            </span>
          </div>
        </div>

        <div v-if="compileFatalError" class="st-error" role="alert">
          {{ compileFatalError }}
        </div>

        <div
          v-if="truncatedIssuesCount > 0"
          class="sin-truncated-badge"
          data-testid="inspector-truncated-badge"
        >
          +{{ truncatedIssuesCount }} รายการที่ถูกตัดแสดง
        </div>

        <div v-if="errorIssues.length > 0" class="sin-issue-group">
          <p class="sin-group-label sin-group-label--err">
            ข้อผิดพลาด (บล็อกการเผยแพร่ · {{ errorIssues.length }})
          </p>
          <button
            v-for="(issue, idx) in errorIssues"
            :key="`err-${idx}-${issue.code}-${issue.beat}-${issue.seat}`"
            type="button"
            class="sin-issue-item sin-issue-item--err"
            :data-testid="`inspector-issue-error-${idx}`"
            @click="emit('jump-to-issue', issue)"
          >
            <div class="sin-issue-meta st-mono">
              <span>{{ issue.code }}</span>
              <span v-if="issue.beat !== null">บีต {{ issue.beat }}</span>
              <span v-if="issue.seat">{{ formatSeatLabel(issue.seat) }}</span>
              <span v-if="issue.track_ids.length > 0">{{ formatIssueTracks(issue.track_ids) }}</span>
            </div>
            <div class="sin-issue-msg">{{ issue.message }}</div>
          </button>
        </div>

        <div v-if="warningIssues.length > 0" class="sin-issue-group">
          <p class="sin-group-label sin-group-label--warn">
            คำเตือน (ไม่บล็อกการเผยแพร่ · {{ warningIssues.length }})
          </p>
          <button
            v-for="(issue, idx) in warningIssues"
            :key="`warn-${idx}-${issue.code}-${issue.beat}-${issue.seat}`"
            type="button"
            class="sin-issue-item sin-issue-item--warn"
            :data-testid="`inspector-issue-warning-${idx}`"
            @click="emit('jump-to-issue', issue)"
          >
            <div class="sin-issue-meta st-mono">
              <span>{{ issue.code }}</span>
              <span v-if="issue.beat !== null">บีต {{ issue.beat }}</span>
              <span v-if="issue.seat">{{ formatSeatLabel(issue.seat) }}</span>
              <span v-if="issue.track_ids.length > 0">{{ formatIssueTracks(issue.track_ids) }}</span>
            </div>
            <div class="sin-issue-msg">{{ issue.message }}</div>
          </button>
        </div>

        <p
          v-if="!compileFatalError && errorIssues.length === 0 && warningIssues.length === 0"
          class="sin-ok-note"
        >
          ไม่พบข้อผิดพลาดหรือคำเตือนในไทม์ไลน์
        </p>
      </section>
    </div>
  </aside>
</template>

<style scoped>
.sin-root {
  display: flex;
  flex-direction: column;
  height: 100%;
  min-height: 0;
  background: var(--st-panel);
  border-left: 1px solid var(--st-line);
  color: var(--st-text);
}

.sin-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  padding: 8px 10px;
  border-bottom: 1px solid var(--st-line);
}

.sin-head-title {
  display: flex;
  align-items: center;
  gap: 6px;
  min-width: 0;
}

.sin-title {
  font-size: 13px;
  font-weight: 600;
}

.sin-ro-badge {
  border: 1px solid var(--st-line-strong);
  border-radius: var(--st-r-tag);
  padding: 1px 6px;
  font-size: 11px;
  color: var(--st-warn);
}

.sin-body {
  flex: 1;
  min-height: 0;
  overflow-y: auto;
  padding: 10px;
}

.sin-section,
.sin-subblock,
.sin-issues {
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.sin-sec-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 6px;
}

.sin-sec-title {
  font-size: 13px;
  font-weight: 600;
}

.sin-sub-title {
  margin: 0;
  font-size: 12px;
  font-weight: 600;
  color: var(--st-text);
  display: flex;
  align-items: center;
  gap: 6px;
}

.sin-muted {
  color: var(--st-text-3);
  font-size: 12px;
}

.sin-pill {
  border-radius: var(--st-r-tag);
  background: color-mix(in srgb, var(--st-accent) 22%, transparent);
  color: var(--st-white);
  padding: 1px 6px;
  font-size: 11px;
}

.sin-grid-2 {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 8px;
}

.sin-check-row {
  display: flex;
  flex-wrap: wrap;
  gap: 10px;
}

.sin-check {
  display: flex;
  align-items: center;
  gap: 6px;
  font-size: 12px;
  color: var(--st-text-2);
  cursor: pointer;
}

.sin-chip-row {
  display: flex;
  flex-wrap: wrap;
  gap: 4px;
}

.sin-mini-chip {
  border: 1px solid var(--st-line-strong);
  border-radius: var(--st-r-tag);
  background: var(--st-panel-2);
  padding: 3px 8px;
  font-size: 11px;
  color: var(--st-text-2);
}

.sin-mini-chip:hover:not(:disabled) {
  background: var(--st-hover);
  color: var(--st-text);
}

.sin-mini-chip:disabled {
  opacity: 0.5;
  cursor: not-allowed;
}

.sin-btn-row {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
}

.sin-color-row {
  display: flex;
  align-items: center;
  gap: 8px;
}

.sin-color-input {
  width: 34px;
  height: 30px;
  padding: 2px;
  cursor: pointer;
}

.sin-inline-err {
  font-size: 12px;
  color: var(--st-danger);
}

.sin-danger-row {
  padding-top: 4px;
}

.sin-btn-danger {
  color: var(--st-danger);
  border-color: color-mix(in srgb, var(--st-danger) 45%, transparent);
}

.sin-amb-box {
  border: 1px solid var(--st-line-strong);
  border-radius: var(--st-r-ctl);
  background: var(--st-panel-2);
  padding: 8px;
  display: flex;
  flex-direction: column;
  gap: 6px;
}

.sin-amb-title {
  font-size: 12px;
  font-weight: 600;
  color: var(--st-warn);
}

.sin-amb-row {
  display: flex;
  flex-direction: column;
  gap: 4px;
}

.sin-amb-seat {
  font-size: 11px;
  color: var(--st-text-2);
}

.sin-amb-opts {
  display: flex;
  flex-wrap: wrap;
  gap: 4px;
}

.sin-seat-summary {
  list-style: none;
  margin: 0;
  padding: 0;
  display: flex;
  flex-direction: column;
  gap: 4px;
}

.sin-seat-item {
  display: flex;
  align-items: center;
  gap: 6px;
  border: 1px solid var(--st-line);
  border-radius: var(--st-r-tag);
  background: var(--st-panel-2);
  padding: 4px 6px;
  font-size: 11px;
}

.sin-seat-code {
  font-weight: 600;
  color: var(--st-text);
  flex-shrink: 0;
}

.sin-seat-desc {
  flex: 1;
  min-width: 0;
  color: var(--st-text-2);
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.sin-target-dot {
  width: 10px;
  height: 10px;
  border-radius: 2px;
  border: 1px solid var(--st-line-strong);
  flex-shrink: 0;
}

.sin-issue-counts {
  display: flex;
  gap: 6px;
  font-size: 11px;
}

.sin-cnt {
  border-radius: var(--st-r-tag);
  padding: 2px 6px;
}

.sin-cnt--err {
  background: color-mix(in srgb, var(--st-danger) 16%, transparent);
  color: var(--st-danger);
}

.sin-cnt--warn {
  background: color-mix(in srgb, var(--st-warn) 16%, transparent);
  color: var(--st-warn);
}

.sin-truncated-badge {
  border: 1px solid color-mix(in srgb, var(--st-warn) 45%, transparent);
  border-radius: var(--st-r-tag);
  background: color-mix(in srgb, var(--st-warn) 12%, transparent);
  color: var(--st-warn);
  padding: 4px 8px;
  font-size: 11px;
  font-weight: 600;
}

.sin-issue-group {
  display: flex;
  flex-direction: column;
  gap: 4px;
}

.sin-group-label {
  font-size: 11px;
  font-weight: 600;
}

.sin-group-label--err {
  color: var(--st-danger);
}

.sin-group-label--warn {
  color: var(--st-warn);
}

.sin-issue-item {
  display: flex;
  flex-direction: column;
  gap: 2px;
  width: 100%;
  border: 1px solid var(--st-line);
  border-radius: var(--st-r-ctl);
  background: var(--st-panel-2);
  padding: 6px 8px;
  text-align: left;
  transition: background var(--st-fast) var(--st-ease),
    border-color var(--st-fast) var(--st-ease);
}

.sin-issue-item:hover {
  background: var(--st-hover);
  border-color: var(--st-line-strong);
}

.sin-issue-item--err {
  border-left: 3px solid var(--st-danger);
}

.sin-issue-item--warn {
  border-left: 3px solid var(--st-warn);
}

.sin-issue-meta {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
  font-size: 10px;
  color: var(--st-text-3);
}

.sin-issue-msg {
  font-size: 12px;
  color: var(--st-text);
  line-height: 1.4;
}

.sin-ok-note {
  font-size: 12px;
  color: var(--st-ok);
}

.sin-empty {
  padding: 16px 6px;
  text-align: center;
}

.sin-empty-title {
  font-size: 13px;
  font-weight: 600;
}

.sin-hint {
  font-size: 12px;
  color: var(--st-text-3);
  line-height: 1.45;
}

.sin-track-bar {
  display: flex;
  flex-direction: column;
  gap: 6px;
  border: 1px solid var(--st-line);
  border-radius: var(--st-r-ctl);
  background: var(--st-panel-2);
  padding: 8px;
}

.sin-cont-banner {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 6px;
  border: 1px solid var(--st-info);
  border-radius: var(--st-r-ctl);
  background: color-mix(in srgb, var(--st-info) 12%, transparent);
  padding: 6px 8px;
  font-size: 11px;
  color: var(--st-text);
}

.sin-stepper {
  display: grid;
  grid-template-columns: auto 1fr auto;
  gap: 4px;
  align-items: center;
}

.sin-stepper .st-field {
  text-align: center;
  min-width: 0;
}

.sin-empty-seats {
  padding: 10px;
  border: 1px solid var(--st-line);
  border-radius: var(--st-r-ctl);
  background: var(--st-panel-2);
  color: var(--st-text-2);
  font-size: 12px;
  line-height: 1.45;
  margin: 0;
}

.sin-more-btn {
  width: 100%;
  justify-content: space-between;
}

.sin-more-box {
  padding: 10px;
  border: 1px solid var(--st-line);
  border-radius: var(--st-r-ctl);
  background: var(--st-panel-2);
}
</style>
