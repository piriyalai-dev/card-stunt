<script setup lang="ts">
import { computed, onBeforeUnmount, ref, watch } from 'vue'
import StageButton from '@/components/stand/StageButton.vue'
import type { StudioMovePreset } from '@/components/stand/studio/StudioAssetBin.vue'
import type { CreateWaveClipPayload } from '@/composables/stand/useStudioEditor'
import {
  MAX_OVERLAY_TRACKS,
  expandWaveGroups,
  resolveOverlayTargetSeats,
  type CompilerLayout,
  type Hand,
  type OverlayTrack,
  type TargetSelector,
  type WaveDirection,
  type WaveHoldMode,
  type WaveSpec,
  type ZoneCellInput,
} from '@/lib/stand/timelineCompiler'
import type { Dashboard, DashboardZone } from '@/services/stand/rehearsal'
import type { StandLayout } from '@/types/stand'

const HANDS: readonly Hand[] = ['ซ้าย', 'ขวา', 'สองมือ']
const QUICK_ACTIONS: readonly string[] = ['ยก', 'พลิก', 'โบก', 'ชู', 'เก็บ']

const WAVE_DIRECTIONS: readonly { value: WaveDirection; label: string }[] = [
  { value: 'left_to_right', label: 'ซ้าย → ขวา (left_to_right)' },
  { value: 'right_to_left', label: 'ขวา → ซ้าย (right_to_left)' },
  { value: 'bottom_to_top', label: 'ล่าง → บน (bottom_to_top)' },
  { value: 'top_to_bottom', label: 'บน → ล่าง (top_to_bottom)' },
  { value: 'center_out', label: 'กลางออกข้าง (center_out)' },
  { value: 'edges_in', label: 'ข้างเข้ากลาง (edges_in)' },
]

const NEW_TRACK_SENTINEL = '__new__'

const props = withDefaults(
  defineProps<{
    open: boolean
    layout: StandLayout | null
    dashboard: Dashboard | null
    overlayTracks: readonly OverlayTrack[]
    selectedSeats: readonly string[] | Set<string>
    playheadBeat: number
    totalBeats: number
    activePreset?: Partial<StudioMovePreset> | null
    readOnly?: boolean
  }>(),
  {
    activePreset: null,
    readOnly: false,
  },
)

const emit = defineEmits<{
  (e: 'close'): void
  (e: 'create-wave', payload: CreateWaveClipPayload): void
}>()

// ── Form State ───────────────────────────────────────────────────────────────
const trackSelection = ref<string>(NEW_TRACK_SENTINEL)
const newTrackName = ref('แทร็กเวฟ')
const label = ref('เวฟ')
const targetType = ref<'global' | 'zone' | 'seats'>('global')
const selectedZoneId = ref<number | null>(null)
const direction = ref<WaveDirection>('left_to_right')
const startBeat = ref(0)
const durationBeats = ref(8)
const stepBeats = ref(1)
const holdMode = ref<WaveHoldMode>('until_clip_end')
const holdBeats = ref(2)

const hand = ref<Hand>('ขวา')
const action = ref('ยก')
const item = ref('')
const state = ref('')
const appearance = ref('')
const visible = ref(true)
const retrigger = ref(false)
const formError = ref('')

const seatList = computed<string[]>(() =>
  props.selectedSeats instanceof Set ? [...props.selectedSeats] : [...props.selectedSeats],
)

const zones = computed<DashboardZone[]>(() => props.dashboard?.zones ?? [])

const canCreateNewTrack = computed(() => props.overlayTracks.length < MAX_OVERLAY_TRACKS)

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

function initializeFromContext(): void {
  formError.value = ''
  startBeat.value = Math.max(0, Math.floor(props.playheadBeat))
  durationBeats.value = 8
  stepBeats.value = 1
  holdMode.value = 'until_clip_end'
  holdBeats.value = 2
  direction.value = 'left_to_right'
  label.value = 'เวฟ'
  newTrackName.value = `แทร็กเวฟ ${props.overlayTracks.length + 1}`

  if (canCreateNewTrack.value) {
    trackSelection.value = props.overlayTracks.length === 0 ? NEW_TRACK_SENTINEL : props.overlayTracks[0]!.id
  } else {
    trackSelection.value = props.overlayTracks[0]?.id ?? NEW_TRACK_SENTINEL
  }

  if (seatList.value.length > 0) {
    targetType.value = 'seats'
  } else if (zones.value.length > 0) {
    targetType.value = 'zone'
    selectedZoneId.value = zones.value[0]!.id
  } else {
    targetType.value = 'global'
    selectedZoneId.value = null
  }
  if (selectedZoneId.value === null && zones.value.length > 0) {
    selectedZoneId.value = zones.value[0]!.id
  }

  const preset = props.activePreset
  if (preset) {
    if (preset.hand) hand.value = preset.hand
    if (preset.action) action.value = preset.action
    if (preset.item !== undefined) item.value = preset.item
    if (preset.state !== undefined) state.value = preset.state
    if (preset.visible !== undefined) visible.value = preset.visible
    if (preset.retrigger !== undefined) retrigger.value = preset.retrigger
  }
}

watch(
  () => props.open,
  (isOpen) => {
    if (isOpen) {
      initializeFromContext()
    }
  },
  { immediate: true },
)

// ── Live Compiler-Exact Wave Preview ─────────────────────────────────────────
const compilerLayout = computed<CompilerLayout | null>(() => {
  const l = props.layout
  if (!l) return null
  return {
    rows: l.rows,
    cols: l.cols,
    row_direction: l.row_direction,
    col_direction: l.col_direction,
    blocked_seats: l.blocked_seats ?? [],
  }
})

const zonesById = computed<Record<number, ZoneCellInput[]>>(() => {
  const map: Record<number, ZoneCellInput[]> = {}
  for (const z of zones.value) {
    map[z.id] = z.cells.map((c) => ({ row: c.row, col: c.col }))
  }
  return map
})

const currentTarget = computed<TargetSelector | null>(() => {
  if (targetType.value === 'global') {
    return { type: 'global', zone_id: null, seats: [] }
  }
  if (targetType.value === 'zone') {
    if (selectedZoneId.value === null) return null
    return { type: 'zone', zone_id: selectedZoneId.value, seats: [] }
  }
  if (seatList.value.length === 0) return null
  return { type: 'seats', zone_id: null, seats: [...new Set(seatList.value)] }
})

const currentWaveSpec = computed<WaveSpec>(() => {
  const clampedStep = Math.max(1, Math.min(16, Math.trunc(stepBeats.value || 1)))
  if (holdMode.value === 'fixed_beats') {
    return {
      direction: direction.value,
      step_beats: clampedStep,
      hold_mode: 'fixed_beats',
      hold_beats: Math.max(1, Math.min(64, Math.trunc(holdBeats.value || 1))),
    }
  }
  return {
    direction: direction.value,
    step_beats: clampedStep,
    hold_mode: 'until_clip_end',
    hold_beats: null,
  }
})

const resolvedSeats = computed<string[]>(() => {
  if (!compilerLayout.value || !currentTarget.value) return []
  return resolveOverlayTargetSeats(currentTarget.value, compilerLayout.value, zonesById.value)
})

const waveGroups = computed<Array<[number, number, string[]]>>(() => {
  if (!compilerLayout.value || resolvedSeats.value.length === 0) return []
  return expandWaveGroups(
    {
      start_beat: Math.max(0, Math.trunc(startBeat.value || 0)),
      duration_beats: Math.max(1, Math.min(512, Math.trunc(durationBeats.value || 1))),
      wave: currentWaveSpec.value,
    },
    resolvedSeats.value,
    compilerLayout.value,
  )
})

const groupCount = computed(() => waveGroups.value.length)

const recommendedMinBeats = computed(() => {
  if (groupCount.value <= 0) return 1
  const spec = currentWaveSpec.value
  const tail = spec.hold_mode === 'fixed_beats' ? (spec.hold_beats ?? 1) : 1
  return Math.min(512, (groupCount.value - 1) * spec.step_beats + tail)
})

const isWaveTooShort = computed(() => {
  if (groupCount.value <= 1) return false
  const dur = Math.max(1, Math.min(512, Math.trunc(durationBeats.value || 1)))
  return dur <= (groupCount.value - 1) * currentWaveSpec.value.step_beats
})

const isEmptyTarget = computed(() => resolvedSeats.value.length === 0)

const hasTrackOverlap = computed(() => {
  if (trackSelection.value === NEW_TRACK_SENTINEL) return false
  const track = props.overlayTracks.find((t) => t.id === trackSelection.value)
  if (!track) return false
  const s = Math.max(0, Math.trunc(startBeat.value || 0))
  const e = s + Math.max(1, Math.min(512, Math.trunc(durationBeats.value || 1)))
  return track.clips.some((c) => s < c.start_beat + c.duration_beats && c.start_beat < e)
})

const isTrackLimitBlocked = computed(
  () => trackSelection.value === NEW_TRACK_SENTINEL && !canCreateNewTrack.value,
)

function fitDurationToWave(): void {
  durationBeats.value = recommendedMinBeats.value
}

function handleSubmit(): void {
  if (props.readOnly) return
  if (isTrackLimitBlocked.value) {
    formError.value = `ไม่สามารถสร้างแทร็กใหม่ได้ เนื่องจากครบเพดาน ${MAX_OVERLAY_TRACKS} แทร็กแล้ว กรุณาเลือกแทร็กที่มีอยู่`
    return
  }
  if (!currentTarget.value) {
    formError.value =
      targetType.value === 'zone'
        ? 'กรุณาเลือกโซนเป้าหมาย'
        : 'กรุณาเลือกที่นั่งบนผังก่อนสร้างเวฟแบบระบุที่นั่ง'
    return
  }
  if (!action.value.trim()) {
    formError.value = 'กรุณาระบุคำสั่งท่า'
    return
  }
  if (item.value && !state.value) {
    formError.value = 'กรุณาเลือกหน้า / สีของอุปกรณ์'
    return
  }

  formError.value = ''
  const isNewTrack = trackSelection.value === NEW_TRACK_SENTINEL
  const waveSpec = currentWaveSpec.value
  emit('create-wave', {
    trackId: isNewTrack ? null : trackSelection.value,
    newTrackName: isNewTrack ? newTrackName.value.trim() || undefined : undefined,
    clip: {
      start_beat: Math.max(0, Math.trunc(startBeat.value || 0)),
      duration_beats: Math.max(1, Math.min(512, Math.trunc(durationBeats.value || 1))),
      label: label.value.trim() || 'เวฟ',
      target: currentTarget.value,
      move: {
        action: action.value.trim(),
        hand: hand.value,
        item: item.value,
        state: item.value ? state.value : '',
        appearance: item.value ? '' : appearance.value.trim(),
        visible: visible.value,
        retrigger: retrigger.value,
      },
      wave: waveSpec,
    },
  })
}

function onKeyDown(ev: KeyboardEvent): void {
  if (!props.open || ev.key !== 'Escape') return
  ev.preventDefault()
  ev.stopPropagation()
  emit('close')
}

watch(
  () => props.open,
  (isOpen) => {
    if (typeof window === 'undefined') return
    if (isOpen) {
      window.addEventListener('keydown', onKeyDown, true)
    } else {
      window.removeEventListener('keydown', onKeyDown, true)
    }
  },
  { immediate: true },
)

onBeforeUnmount(() => {
  if (typeof window !== 'undefined') {
    window.removeEventListener('keydown', onKeyDown, true)
  }
})
</script>

<template>
  <div
    v-if="open"
    class="swm-backdrop"
    data-testid="wave-modal-backdrop"
    @click.self="emit('close')"
  >
    <div
      class="swm-dialog"
      role="dialog"
      aria-modal="true"
      aria-labelledby="swm-title"
      data-testid="wave-generator-modal"
    >
      <header class="swm-head">
        <div class="swm-head-title">
          <h2 id="swm-title" class="swm-title">⚡ สร้างท่าเวฟ (Wave Generator)</h2>
          <span class="swm-sub">วางคลิปเวฟบนแทร็กท่าเสริม พร้อมพรีวิวจำนวนกลุ่มจากผังจริง</span>
        </div>
        <button
          type="button"
          class="st-btn st-btn--ghost st-btn--sm"
          aria-label="ปิดหน้าต่างสร้างท่าเวฟ"
          data-testid="wave-modal-close"
          @click="emit('close')"
        >
          ×
        </button>
      </header>

      <div class="swm-body">
        <!-- แทร็กปลายทางและป้ายชื่อ -->
        <div class="swm-grid-2">
          <div>
            <label class="st-label" for="swm-track">แทร็กปลายทาง</label>
            <select
              id="swm-track"
              v-model="trackSelection"
              class="st-field"
              :disabled="readOnly"
              data-testid="wave-track-select"
            >
              <option :value="NEW_TRACK_SENTINEL" :disabled="!canCreateNewTrack">
                + สร้างแทร็กใหม่ ({{ overlayTracks.length }}/{{ MAX_OVERLAY_TRACKS }})
              </option>
              <option v-for="tr in overlayTracks" :key="tr.id" :value="tr.id">
                {{ tr.name }} ({{ tr.clips.length }} คลิป)
              </option>
            </select>
          </div>
          <div>
            <label class="st-label" for="swm-label">ชื่อคลิปเวฟ</label>
            <input
              id="swm-label"
              v-model="label"
              type="text"
              maxlength="80"
              class="st-field"
              :disabled="readOnly"
              placeholder="เช่น เวฟเปิดเพลง"
              data-testid="wave-label-input"
            />
          </div>
        </div>

        <div v-if="trackSelection === NEW_TRACK_SENTINEL">
          <label class="st-label" for="swm-new-track-name">ชื่อแทร็กใหม่</label>
          <input
            id="swm-new-track-name"
            v-model="newTrackName"
            type="text"
            maxlength="120"
            class="st-field"
            :disabled="readOnly"
            data-testid="wave-new-track-name"
          />
        </div>

        <!-- เป้าหมาย (TargetSelector) -->
        <div class="swm-block">
          <span class="st-label">เป้าหมายของเวฟ</span>
          <div class="swm-radio-row" role="radiogroup" aria-label="ประเภทเป้าหมาย">
            <button
              type="button"
              class="swm-chip"
              :class="{ 'swm-chip--active': targetType === 'global' }"
              data-testid="wave-target-global"
              @click="targetType = 'global'"
            >
              ทั้งผัง
            </button>
            <button
              type="button"
              class="swm-chip"
              :class="{ 'swm-chip--active': targetType === 'zone' }"
              :disabled="zones.length === 0"
              data-testid="wave-target-zone"
              @click="targetType = 'zone'"
            >
              โซน ({{ zones.length }})
            </button>
            <button
              type="button"
              class="swm-chip"
              :class="{ 'swm-chip--active': targetType === 'seats' }"
              :disabled="seatList.length === 0"
              data-testid="wave-target-seats"
              @click="targetType = 'seats'"
            >
              ที่นั่งที่เลือก ({{ seatList.length }})
            </button>
          </div>

          <div v-if="targetType === 'zone'" class="swm-sub-field">
            <label class="st-label" for="swm-zone">เลือกโซน</label>
            <select
              id="swm-zone"
              v-model="selectedZoneId"
              class="st-field"
              :disabled="readOnly"
              data-testid="wave-zone-select"
            >
              <option v-for="z in zones" :key="z.id" :value="z.id">
                {{ z.name }} ({{ z.cells.length }} ที่นั่ง)
              </option>
            </select>
          </div>
        </div>

        <!-- ทิศทางและจังหวะเวลาเวฟ -->
        <div class="swm-grid-2">
          <div>
            <label class="st-label" for="swm-dir">ทิศทางเวฟ</label>
            <select
              id="swm-dir"
              v-model="direction"
              class="st-field"
              :disabled="readOnly"
              data-testid="wave-direction-select"
            >
              <option v-for="d in WAVE_DIRECTIONS" :key="d.value" :value="d.value">
                {{ d.label }}
              </option>
            </select>
          </div>
          <div>
            <label class="st-label" for="swm-step">ระยะห่างแต่ละกลุ่ม (จังหวะต่อกลุ่ม · 1–16)</label>
            <input
              id="swm-step"
              v-model.number="stepBeats"
              type="number"
              min="1"
              max="16"
              class="st-field st-mono"
              :disabled="readOnly"
              data-testid="wave-step-input"
            />
          </div>
        </div>

        <div class="swm-grid-2">
          <div>
            <label class="st-label" for="swm-start">เริ่มที่บีต</label>
            <input
              id="swm-start"
              v-model.number="startBeat"
              type="number"
              min="0"
              class="st-field st-mono"
              :disabled="readOnly"
              data-testid="wave-start-input"
            />
          </div>
          <div>
            <label class="st-label" for="swm-dur">ความยาวคลิปรวม (1–512 บีต)</label>
            <input
              id="swm-dur"
              v-model.number="durationBeats"
              type="number"
              min="1"
              max="512"
              class="st-field st-mono"
              :disabled="readOnly"
              data-testid="wave-duration-input"
            />
          </div>
        </div>

        <div class="swm-grid-2">
          <div>
            <label class="st-label" for="swm-hold-mode">โหมดการค้างท่า</label>
            <select
              id="swm-hold-mode"
              v-model="holdMode"
              class="st-field"
              :disabled="readOnly"
              data-testid="wave-hold-mode-select"
            >
              <option value="until_clip_end">ค้างจนจบคลิป (Domino)</option>
              <option value="fixed_beats">ค้างตามจำนวนบีต (Pulse)</option>
            </select>
          </div>
          <div v-if="holdMode === 'fixed_beats'">
            <label class="st-label" for="swm-hold-beats">ค้างท่ากี่บีต (1–64)</label>
            <input
              id="swm-hold-beats"
              v-model.number="holdBeats"
              type="number"
              min="1"
              max="64"
              class="st-field st-mono"
              :disabled="readOnly"
              data-testid="wave-hold-beats-input"
            />
          </div>
        </div>

        <hr class="st-divider" />

        <!-- ท่าทางและอุปกรณ์ของเวฟ -->
        <div class="swm-grid-2">
          <div>
            <label class="st-label" for="swm-hand">มือที่ใช้</label>
            <select
              id="swm-hand"
              v-model="hand"
              class="st-field"
              :disabled="readOnly"
              data-testid="wave-hand-select"
            >
              <option v-for="h in HANDS" :key="h" :value="h">{{ h }}</option>
            </select>
          </div>
          <div>
            <label class="st-label" for="swm-action">คำสั่งท่า</label>
            <input
              id="swm-action"
              v-model="action"
              type="text"
              class="st-field"
              :disabled="readOnly"
              placeholder="ยก / พลิก / โบก"
              data-testid="wave-action-input"
            />
          </div>
        </div>

        <div class="swm-chip-row">
          <button
            v-for="qa in QUICK_ACTIONS"
            :key="qa"
            type="button"
            class="swm-mini-chip"
            :disabled="readOnly"
            @click="action = qa; visible = qa !== 'เก็บ'"
          >
            {{ qa }}
          </button>
        </div>

        <div class="swm-grid-2">
          <div>
            <label class="st-label" for="swm-item">อุปกรณ์</label>
            <select
              id="swm-item"
              v-model="item"
              class="st-field"
              :disabled="readOnly"
              data-testid="wave-item-select"
            >
              <option value="">ไม่ใช้อุปกรณ์ (ท่าเปล่า)</option>
              <option v-for="name in itemNames" :key="name" :value="name">{{ name }}</option>
            </select>
          </div>
          <div v-if="item">
            <label class="st-label" for="swm-state">หน้า / สีของอุปกรณ์</label>
            <select
              id="swm-state"
              v-model="state"
              class="st-field"
              :disabled="readOnly"
              data-testid="wave-state-select"
            >
              <option v-for="st in itemStates" :key="st.face" :value="st.face">
                {{ st.face }} ({{ st.color }})
              </option>
            </select>
          </div>
          <div v-else>
            <label class="st-label" for="swm-appearance">สีที่เห็น (ถ้ามี)</label>
            <input
              id="swm-appearance"
              v-model="appearance"
              type="text"
              class="st-field"
              :disabled="readOnly"
              placeholder="#rrggbb หรือเว้นว่าง"
            />
          </div>
        </div>

        <div class="swm-check-row">
          <label class="swm-check">
            <input v-model="visible" type="checkbox" :disabled="readOnly" />
            <span>แสดงสี / ถือค้าง</span>
          </label>
          <label class="swm-check">
            <input v-model="retrigger" type="checkbox" :disabled="readOnly" />
            <span>สั่งทำท่าซ้ำแม้ถือสีเดิม</span>
          </label>
        </div>

        <!-- Live Wave Preview Box -->
        <div class="swm-preview" data-testid="wave-preview-summary">
          <div class="swm-preview-stats st-mono">
            <span>ที่นั่งเป้าหมาย: <strong>{{ resolvedSeats.length }}</strong></span>
            <span>จำนวนกลุ่มเวฟ: <strong data-testid="wave-group-count">{{ groupCount }}</strong></span>
            <span>แนะนำขั้นต่ำ: <strong>{{ recommendedMinBeats }} บีต</strong></span>
          </div>
          <div class="swm-preview-actions">
            <button
              v-if="groupCount > 0 && durationBeats !== recommendedMinBeats"
              type="button"
              class="st-btn st-btn--ghost st-btn--sm"
              data-testid="wave-fit-duration-btn"
              @click="fitDurationToWave"
            >
              ปรับความยาวให้พอดีเวฟ ({{ recommendedMinBeats }} บีต)
            </button>
          </div>

          <p v-if="isEmptyTarget" class="swm-warn" data-testid="wave-warn-empty-target">
            คำเตือน (EMPTY_TARGET): ไม่มีที่นั่งเป้าหมายที่ใช้งานได้ในผังนี้
          </p>
          <p v-if="isWaveTooShort" class="swm-warn" data-testid="wave-warn-too-short">
            คำเตือน (WAVE_TOO_SHORT): ความยาวคลิปสั้นเกินไปสำหรับ {{ groupCount }} กลุ่ม (กลุ่มท้ายจะไม่ถูกแสดง)
          </p>
          <p v-if="hasTrackOverlap" class="swm-warn" data-testid="wave-warn-overlap">
            คำเตือน (TRACK_OVERLAP): ช่วงบีตนี้ซ้อนทับกับคลิปเดิมบนแทร็กที่เลือก (แนะนำสร้างแทร็กใหม่หรือขยับบีตเริ่ม)
          </p>
          <p v-if="isTrackLimitBlocked" class="swm-err" data-testid="wave-err-track-limit">
            ครบเพดาน {{ MAX_OVERLAY_TRACKS }} แทร็กแล้ว กรุณาเลือกแทร็กที่มีอยู่แทนการสร้างใหม่
          </p>
          <p v-if="startBeat >= totalBeats && totalBeats > 0" class="swm-warn">
            คำเตือน (CLIP_OUT_OF_RANGE): บีตเริ่ม ({{ startBeat }}) เกินความยาวเพลงปัจจุบัน ({{ totalBeats }} บีต)
          </p>
        </div>

        <p v-if="formError" class="swm-err" role="alert" data-testid="wave-form-error">
          {{ formError }}
        </p>
      </div>

      <footer class="swm-foot">
        <StageButton variant="ghost" size="sm" @click="emit('close')">
          ยกเลิก
        </StageButton>
        <StageButton
          size="sm"
          :disabled="readOnly || isTrackLimitBlocked"
          data-testid="wave-submit-btn"
          @click="handleSubmit"
        >
          ⚡ วางคลิปเวฟลงไทม์ไลน์
        </StageButton>
      </footer>
    </div>
  </div>
</template>

<style scoped>
.swm-backdrop {
  position: fixed;
  inset: 0;
  z-index: 60;
  display: flex;
  align-items: center;
  justify-content: center;
  padding: 16px;
  background: rgba(9, 9, 11, 0.72);
}

.swm-dialog {
  width: min(600px, 100%);
  max-height: min(88vh, 760px);
  display: flex;
  flex-direction: column;
  border: 1px solid var(--st-line-strong);
  border-radius: var(--st-r-panel);
  background: var(--st-panel);
  color: var(--st-text);
  overflow: hidden;
}

.swm-head {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 12px;
  padding: 12px 14px;
  border-bottom: 1px solid var(--st-line);
  background: var(--st-panel-2);
}

.swm-head-title {
  display: flex;
  flex-direction: column;
  gap: 2px;
}

.swm-title {
  font-size: 15px;
  font-weight: 600;
  color: var(--st-white);
}

.swm-sub {
  font-size: 12px;
  color: var(--st-text-2);
}

.swm-body {
  flex: 1;
  min-height: 0;
  overflow-y: auto;
  padding: 14px;
  display: flex;
  flex-direction: column;
  gap: 10px;
}

.swm-grid-2 {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 10px;
}

.swm-block {
  display: flex;
  flex-direction: column;
  gap: 6px;
}

.swm-sub-field {
  margin-top: 4px;
}

.swm-radio-row,
.swm-chip-row,
.swm-check-row {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
}

.swm-chip {
  border: 1px solid var(--st-line-strong);
  border-radius: var(--st-r-ctl);
  padding: 5px 10px;
  font-size: 12px;
  color: var(--st-text-2);
  background: var(--st-panel-2);
}

.swm-chip:hover:not(:disabled) {
  background: var(--st-hover);
  color: var(--st-text);
}

.swm-chip:disabled {
  opacity: 0.45;
  cursor: not-allowed;
}

.swm-chip--active {
  border-color: var(--st-accent);
  background: color-mix(in srgb, var(--st-accent) 22%, transparent);
  color: var(--st-white);
  font-weight: 600;
}

.swm-mini-chip {
  border: 1px solid var(--st-line);
  border-radius: var(--st-r-tag);
  padding: 3px 8px;
  font-size: 11px;
  color: var(--st-text-2);
  background: var(--st-panel-2);
}

.swm-mini-chip:hover:not(:disabled) {
  border-color: var(--st-line-strong);
  color: var(--st-text);
}

.swm-check {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  font-size: 12px;
  color: var(--st-text-2);
  cursor: pointer;
}

.swm-preview {
  border: 1px solid var(--st-line);
  border-radius: var(--st-r-ctl);
  background: var(--st-panel-2);
  padding: 10px;
  display: flex;
  flex-direction: column;
  gap: 6px;
}

.swm-preview-stats {
  display: flex;
  flex-wrap: wrap;
  gap: 12px;
  font-size: 12px;
  color: var(--st-text-2);
}

.swm-preview-stats strong {
  color: var(--st-white);
}

.swm-preview-actions {
  display: flex;
  justify-content: flex-start;
}

.swm-warn {
  font-size: 12px;
  color: var(--st-warn);
  line-height: 1.45;
}

.swm-err {
  font-size: 12px;
  color: var(--st-danger);
  line-height: 1.45;
}

.swm-foot {
  display: flex;
  align-items: center;
  justify-content: flex-end;
  gap: 8px;
  padding: 10px 14px;
  border-top: 1px solid var(--st-line);
  background: var(--st-panel-2);
}
</style>
