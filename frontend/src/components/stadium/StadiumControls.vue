<script setup lang="ts">
/**
 * 🎛️ แผงควบคุมหน้าพรีวิว 3D — presentational เท่านั้น
 * ใช้ทั้ง sidebar (desktop) และ AppSheet (มือถือ) โดย emit patch กลับหน้าแม่
 */
import { computed } from 'vue'
import type { StandOut, StuntOut } from '@/types/domain'
import type {
  StadiumArchitecture,
  StadiumPresetKey,
  StadiumSide,
  StadiumVisualState,
} from '@/types/stadium'
import { STADIUM_PRESETS } from '@/types/stadium'
import {
  sideLabel,
  stuntDisplayName,
} from '@/lib/stadium'

type SideStatus = 'idle' | 'loading' | 'ready' | 'empty' | 'error'

const props = defineProps<{
  stands: StandOut[]
  standId: number | null
  stunts: StuntOut[]
  selectedStuntId: number | null
  viewSide: StadiumSide
  visual: StadiumVisualState
  preset: StadiumPresetKey
  architecture: StadiumArchitecture | null
  sideStatus: Record<StadiumSide, SideStatus>
  sideErrors: Record<StadiumSide, string>
  warnings: string[]
  followingLive: boolean
  canFollowLive: boolean
  liveStuntName: string | null
  loading: boolean
}>()

const emit = defineEmits<{
  (event: 'update:standId', value: number): void
  (event: 'update:stuntId', value: number | null): void
  (event: 'update:viewSide', value: StadiumSide): void
  (event: 'patch', value: Partial<StadiumVisualState>): void
  (event: 'camera', value: StadiumPresetKey): void
  (event: 'toggle-live'): void
  (event: 'reload'): void
}>()

const sideStunts = computed(() => ({
  A: props.stunts.filter((s) => s.side === 'A'),
  B: props.stunts.filter((s) => s.side === 'B'),
}))

const hasStunts = computed(() => props.stunts.length > 0)

const STATUS_TEXT: Record<SideStatus, string> = {
  idle: '—',
  loading: 'กำลังโหลด…',
  ready: 'พร้อม',
  empty: 'ยังไม่มีภาพ',
  error: 'โหลดไม่สำเร็จ',
}

const STATUS_CLASS: Record<SideStatus, string> = {
  idle: 'text-ink-3',
  loading: 'text-ink-2',
  ready: 'text-ok-strong',
  empty: 'text-warn',
  error: 'text-danger',
}

const toggleItems = [
  { key: 'showStudents', label: 'นักเรียน', icon: 'bi-person' },
  { key: 'showChairs', label: 'เก้าอี้', icon: 'bi-chair' },
  { key: 'showBackdrops', label: 'ฉากหลัง', icon: 'bi-image' },
  { key: 'showTorch', label: 'คบเพลิง', icon: 'bi-fire' },
  { key: 'showTunnelGuide', label: 'ไกด์อุโมงค์', icon: 'bi-door-open' },
  { key: 'showPixelGrid', label: 'เส้นกริดพิกเซล', icon: 'bi-grid-3x3' },
  { key: 'showBoardGrid', label: 'เส้นขอบป้าย', icon: 'bi-grid' },
] as const satisfies ReadonlyArray<{
  key: keyof Pick<
    StadiumVisualState,
    | 'showStudents'
    | 'showChairs'
    | 'showBackdrops'
    | 'showTorch'
    | 'showTunnelGuide'
    | 'showPixelGrid'
    | 'showBoardGrid'
  >
  label: string
  icon: string
}>

const architectureText = computed(() => {
  const arch = props.architecture
  if (!arch) return '—'
  return `${arch.cols}×${arch.rows} ป้าย · ${arch.subCols}×${arch.subRows} พิกเซล/ป้าย`
})

function onStandChange(event: Event) {
  const value = Number((event.target as HTMLSelectElement).value)
  if (Number.isInteger(value) && value > 0) emit('update:standId', value)
}

function onStuntChange(event: Event) {
  const raw = (event.target as HTMLSelectElement).value
  emit('update:stuntId', raw ? Number(raw) : null)
}

function onAngle(event: Event) {
  const value = (event.target as HTMLInputElement).valueAsNumber
  if (Number.isFinite(value)) emit('patch', { angleDeg: Math.max(0, Math.min(180, value)) })
}

function onWaveSpeed(event: Event) {
  const value = (event.target as HTMLInputElement).valueAsNumber
  if (Number.isFinite(value)) emit('patch', { waveSpeed: Math.max(0.25, Math.min(3, value)) })
}

function toggle(key: (typeof toggleItems)[number]['key']) {
  emit('patch', { [key]: !props.visual[key] } as Partial<StadiumVisualState>)
}
</script>

<template>
  <div class="divide-y divide-line">
    <!-- ฉาก -->
    <section class="space-y-3 px-4 py-4">
      <h2 class="text-caption font-bold text-ink-2">ฉากที่แสดง</h2>

      <label v-if="stands.length > 1" class="block">
        <span class="mb-1 block text-caption text-ink-2">แสตน</span>
        <select
          class="field w-full"
          :value="standId ?? ''"
          :disabled="loading"
          @change="onStandChange"
        >
          <option v-for="stand in stands" :key="stand.id" :value="stand.id">
            {{ stand.name }}
          </option>
        </select>
      </label>

      <label class="block">
        <span class="mb-1 block text-caption text-ink-2">ฉาก</span>
        <select
          class="field w-full"
          :value="selectedStuntId ?? ''"
          :disabled="loading || !hasStunts"
          @change="onStuntChange"
        >
          <option value="">{{ hasStunts ? '— ไม่ระบุ —' : 'ยังไม่มีฉากในงานนี้' }}</option>
          <optgroup v-if="sideStunts.A.length" :label="sideLabel('A')">
            <option v-for="stunt in sideStunts.A" :key="stunt.id" :value="stunt.id">
              {{ stuntDisplayName(stunt) }}
            </option>
          </optgroup>
          <optgroup v-if="sideStunts.B.length" :label="sideLabel('B')">
            <option v-for="stunt in sideStunts.B" :key="stunt.id" :value="stunt.id">
              {{ stuntDisplayName(stunt) }}
            </option>
          </optgroup>
        </select>
      </label>

      <div class="flex items-center justify-between gap-2 rounded-control bg-canvas px-3 py-2">
        <div class="min-w-0">
          <div class="text-caption font-semibold text-ink-1">ตามคิวสด</div>
          <div class="truncate text-[11px] text-ink-2">
            <template v-if="liveStuntName">สด: {{ liveStuntName }}</template>
            <template v-else-if="canFollowLive">ยังไม่มีฉากที่แสดงสด</template>
            <template v-else>ต้องมีสิทธิ์ CONTROL_LIVE เพื่อติดตามอัตโนมัติ</template>
          </div>
        </div>
        <button
          type="button"
          role="switch"
          :aria-checked="followingLive"
          :aria-label="followingLive ? 'ปิดตามคิวสด' : 'เปิดตามคิวสด'"
          :disabled="!canFollowLive"
          class="relative h-6 w-11 shrink-0 rounded-full transition-colors disabled:opacity-40"
          :class="followingLive ? 'bg-brand' : 'bg-line'"
          @click="emit('toggle-live')"
        >
          <span
            class="absolute left-0.5 top-0.5 h-5 w-5 rounded-full bg-white shadow transition-transform"
            :class="followingLive ? 'translate-x-5' : ''"
          />
        </button>
      </div>

      <div class="grid grid-cols-2 gap-2 text-[11px]">
        <div
          v-for="side in (['A', 'B'] as const)"
          :key="side"
          class="rounded-control border border-line px-2 py-1.5"
        >
          <div class="flex items-center justify-between gap-1">
            <span class="font-semibold text-ink-2">{{ sideLabel(side) }}</span>
            <span :class="STATUS_CLASS[sideStatus[side]]">
              {{ STATUS_TEXT[sideStatus[side]] }}
            </span>
          </div>
          <p v-if="sideErrors[side]" class="mt-0.5 text-danger">{{ sideErrors[side] }}</p>
        </div>
      </div>

      <p class="text-[11px] text-ink-3">{{ architectureText }}</p>

      <ul v-if="warnings.length" class="space-y-1">
        <li
          v-for="warning in warnings"
          :key="warning"
          class="rounded-control border border-warn/30 bg-warn-soft px-2 py-1.5 text-[11px] text-warn"
        >
          {{ warning }}
        </li>
      </ul>
    </section>

    <!-- มุมกล้อง -->
    <section class="space-y-2 px-4 py-4">
      <h2 class="text-caption font-bold text-ink-2">มุมกล้อง</h2>
      <div class="grid grid-cols-2 gap-2">
        <button
          v-for="item in STADIUM_PRESETS"
          :key="item.key"
          type="button"
          :aria-pressed="preset === item.key"
          class="flex items-center gap-2 rounded-control border px-2.5 py-2 text-left text-caption font-semibold transition-colors"
          :class="
            preset === item.key
              ? 'border-brand bg-brand-tint text-brand'
              : 'border-line bg-surface text-ink-2 hover:bg-canvas'
          "
          @click="emit('camera', item.key)"
        >
          <i :class="`bi ${item.icon}`" aria-hidden="true" />
          {{ item.label }}
        </button>
      </div>
    </section>

    <!-- ด้านที่มอง -->
    <section class="space-y-3 px-4 py-4">
      <h2 class="text-caption font-bold text-ink-2">ด้านที่มอง</h2>
      <div class="grid grid-cols-2 gap-2">
        <button
          v-for="side in (['A', 'B'] as const)"
          :key="side"
          type="button"
          :aria-pressed="viewSide === side"
          class="rounded-control border px-3 py-2 text-caption font-semibold transition-colors"
          :class="
            viewSide === side
              ? 'border-brand bg-brand-tint text-brand'
              : 'border-line bg-surface text-ink-2 hover:bg-canvas'
          "
          @click="emit('update:viewSide', side)"
        >
          {{ sideLabel(side) }}
        </button>
      </div>

      <label class="block">
        <span class="mb-1 flex items-center justify-between text-caption text-ink-2">
          <span>มุมป้าย</span>
          <span class="font-semibold text-ink-1">{{ Math.round(visual.angleDeg) }}°</span>
        </span>
        <input
          class="w-full accent-brand"
          type="range"
          min="0"
          max="180"
          step="1"
          :value="visual.angleDeg"
          aria-label="มุมหมุนป้าย 0 ถึง 180 องศา"
          @input="onAngle"
        />
      </label>
    </section>

    <!-- รูปแบบกระดาน -->
    <section class="space-y-3 px-4 py-4">
      <h2 class="text-caption font-bold text-ink-2">รูปแบบกระดาน</h2>
      <div class="grid grid-cols-2 gap-2">
        <button
          type="button"
          :aria-pressed="visual.mode === 'angle'"
          class="rounded-control border px-3 py-2 text-caption font-semibold transition-colors"
          :class="
            visual.mode === 'angle'
              ? 'border-brand bg-brand-tint text-brand'
              : 'border-line bg-surface text-ink-2 hover:bg-canvas'
          "
          @click="emit('patch', { mode: 'angle' })"
        >
          นิ่ง
        </button>
        <button
          type="button"
          :aria-pressed="visual.mode === 'wave'"
          class="rounded-control border px-3 py-2 text-caption font-semibold transition-colors"
          :class="
            visual.mode === 'wave'
              ? 'border-brand bg-brand-tint text-brand'
              : 'border-line bg-surface text-ink-2 hover:bg-canvas'
          "
          @click="emit('patch', { mode: 'wave' })"
        >
          คลื่น
        </button>
      </div>

      <label v-if="visual.mode === 'wave'" class="block">
        <span class="mb-1 flex items-center justify-between text-caption text-ink-2">
          <span>ความเร็วคลื่น</span>
          <span class="font-semibold text-ink-1">{{ visual.waveSpeed.toFixed(2) }}</span>
        </span>
        <input
          class="w-full accent-brand"
          type="range"
          min="0.25"
          max="3"
          step="0.05"
          :value="visual.waveSpeed"
          aria-label="ความเร็วคลื่น"
          @input="onWaveSpeed"
        />
      </label>
    </section>

    <!-- แสดงผล -->
    <section class="space-y-1 px-4 py-4">
      <h2 class="mb-2 text-caption font-bold text-ink-2">แสดงผล</h2>
      <button
        v-for="item in toggleItems"
        :key="item.key"
        type="button"
        role="switch"
        :aria-checked="visual[item.key]"
        class="flex w-full items-center gap-2 rounded-control px-1 py-2 text-left text-caption text-ink-1 hover:bg-canvas"
        @click="toggle(item.key)"
      >
        <i :class="`bi ${item.icon} text-ink-3`" aria-hidden="true" />
        <span class="flex-1">{{ item.label }}</span>
        <span
          class="relative h-6 w-11 shrink-0 rounded-full transition-colors"
          :class="visual[item.key] ? 'bg-brand' : 'bg-line'"
        >
          <span
            class="absolute left-0.5 top-0.5 h-5 w-5 rounded-full bg-white shadow transition-transform"
            :class="visual[item.key] ? 'translate-x-5' : ''"
          />
        </span>
      </button>
    </section>

    <section v-if="!followingLive" class="px-4 py-4">
      <button
        type="button"
        class="w-full rounded-control border border-line bg-surface px-3 py-2 text-caption font-semibold text-ink-2 hover:bg-canvas"
        @click="emit('toggle-live')"
      >
        กลับไปตามคิวสด
      </button>
    </section>

    <section class="px-4 py-4">
      <button
        type="button"
        class="w-full rounded-control border border-line bg-surface px-3 py-2 text-caption font-semibold text-ink-2 hover:bg-canvas"
        @click="emit('reload')"
      >
        โหลด viewer ใหม่
      </button>
    </section>
  </div>
</template>
