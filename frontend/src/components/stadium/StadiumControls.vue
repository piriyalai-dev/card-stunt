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
  idle: '',
  loading: '',
  ready: 'yes',
  empty: 'warn',
  error: 'fail',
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
  <div class="pixel-ref stadium-controls">
    <!-- ฉาก -->
    <section class="card">
      <div class="cardhead">
        <h2>ฉากที่แสดง</h2>
      </div>

      <div class="field-stack">
        <label v-if="stands.length > 1" class="field-group">
          <span class="field-label">แสตน</span>
          <select
            :value="standId ?? ''"
            :disabled="loading"
            @change="onStandChange"
          >
            <option v-for="stand in stands" :key="stand.id" :value="stand.id">
              {{ stand.name }}
            </option>
          </select>
        </label>

        <label class="field-group">
          <span class="field-label">ฉาก</span>
          <select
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

        <div class="live-row">
          <div class="grow">
            <div class="live-title">ตามคิวสด</div>
            <div class="live-sub">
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
            class="switch-btn"
            :class="{ on: followingLive }"
            @click="emit('toggle-live')"
          >
            <span class="switch-track">
              <span class="switch-thumb" />
            </span>
          </button>
        </div>

        <div class="side-grid">
          <div
            v-for="side in (['A', 'B'] as const)"
            :key="side"
            class="side-cell"
          >
            <span class="side-name">{{ sideLabel(side) }}</span>
            <span class="pill side-pill" :class="STATUS_CLASS[sideStatus[side]]">
              {{ STATUS_TEXT[sideStatus[side]] }}
            </span>
            <p v-if="sideErrors[side]" class="side-error">{{ sideErrors[side] }}</p>
          </div>
        </div>

        <p class="arch-note">{{ architectureText }}</p>

        <ul v-if="warnings.length" class="warn-list">
          <li
            v-for="warning in warnings"
            :key="warning"
            class="warning"
          >
            {{ warning }}
          </li>
        </ul>
      </div>
    </section>

    <!-- มุมกล้อง -->
    <section class="card">
      <div class="cardhead">
        <h2>มุมกล้อง</h2>
      </div>
      <div class="choice-grid">
        <button
          v-for="item in STADIUM_PRESETS"
          :key="item.key"
          type="button"
          :aria-pressed="preset === item.key"
          class="choice"
          @click="emit('camera', item.key)"
        >
          <i :class="`bi ${item.icon}`" aria-hidden="true" />
          {{ item.label }}
        </button>
      </div>
    </section>

    <!-- ด้านที่มอง -->
    <section class="card">
      <div class="cardhead">
        <h2>ด้านที่มอง</h2>
      </div>
      <div class="field-stack">
        <div class="choice-grid">
          <button
            v-for="side in (['A', 'B'] as const)"
            :key="side"
            type="button"
            :aria-pressed="viewSide === side"
            class="choice"
            @click="emit('update:viewSide', side)"
          >
            {{ sideLabel(side) }}
          </button>
        </div>

        <label class="block">
          <span class="slider-head">
            <span>มุมป้าย</span>
            <span class="slider-value">{{ Math.round(visual.angleDeg) }}°</span>
          </span>
          <input
            class="range"
            type="range"
            min="0"
            max="180"
            step="1"
            :value="visual.angleDeg"
            aria-label="มุมหมุนป้าย 0 ถึง 180 องศา"
            @input="onAngle"
          />
        </label>
      </div>
    </section>

    <!-- รูปแบบกระดาน -->
    <section class="card">
      <div class="cardhead">
        <h2>รูปแบบกระดาน</h2>
      </div>
      <div class="field-stack">
        <div class="choice-grid">
          <button
            type="button"
            :aria-pressed="visual.mode === 'angle'"
            class="choice"
            @click="emit('patch', { mode: 'angle' })"
          >
            นิ่ง
          </button>
          <button
            type="button"
            :aria-pressed="visual.mode === 'wave'"
            class="choice"
            @click="emit('patch', { mode: 'wave' })"
          >
            คลื่น
          </button>
        </div>

        <label v-if="visual.mode === 'wave'" class="block">
          <span class="slider-head">
            <span>ความเร็วคลื่น</span>
            <span class="slider-value">{{ visual.waveSpeed.toFixed(2) }}</span>
          </span>
          <input
            class="range"
            type="range"
            min="0.25"
            max="3"
            step="0.05"
            :value="visual.waveSpeed"
            aria-label="ความเร็วคลื่น"
            @input="onWaveSpeed"
          />
        </label>
      </div>
    </section>

    <!-- แสดงผล -->
    <section class="card">
      <div class="cardhead">
        <h2>แสดงผล</h2>
      </div>
      <button
        v-for="item in toggleItems"
        :key="item.key"
        type="button"
        role="switch"
        :aria-checked="visual[item.key]"
        class="item toggle-row"
        :class="{ on: visual[item.key] }"
        @click="toggle(item.key)"
      >
        <i :class="`bi ${item.icon}`" aria-hidden="true" />
        <span class="grow">{{ item.label }}</span>
        <span class="switch-track">
          <span class="switch-thumb" />
        </span>
      </button>
    </section>

    <section class="card action-card">
      <div class="action-stack">
        <button
          v-if="!followingLive"
          type="button"
          class="action-btn"
          @click="emit('toggle-live')"
        >
          กลับไปตามคิวสด
        </button>
        <button
          type="button"
          class="action-btn"
          @click="emit('reload')"
        >
          โหลด viewer ใหม่
        </button>
      </div>
    </section>
  </div>
</template>

<style scoped>
.stadium-controls {
  display: grid;
  gap: 12px;
  align-content: start;
  padding: 12px;
}
/* In the mobile AppSheet the sheet body already supplies the side padding. */
@media (max-width: 1023px) {
  .stadium-controls {
    padding: 0;
  }
}
.stadium-controls .card {
  padding: 16px;
  border-radius: 16px;
}
.stadium-controls .cardhead {
  min-height: 32px;
  margin-bottom: 8px;
}
.stadium-controls h2 {
  font-size: 16px;
  line-height: 1.4;
  font-weight: 700;
  letter-spacing: 0;
  margin: 0;
}
.field-stack {
  display: grid;
  gap: 12px;
}
.field-group {
  display: block;
}
.field-label {
  display: block;
  margin-bottom: 4px;
  font-size: 13px;
  font-weight: 600;
  color: var(--muted);
}
.stadium-controls select {
  width: 100%;
  padding: 8px 12px;
}
.live-row {
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 10px 12px;
  border: 1px solid var(--line);
  border-radius: 12px;
  background: var(--paper);
}
.live-row .grow {
  min-width: 0;
}
.live-title {
  font-size: 14px;
  font-weight: 600;
  color: var(--ink);
}
.live-sub {
  font-size: 12px;
  line-height: 1.4;
  color: var(--muted);
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.stadium-controls .switch-btn {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  width: 56px;
  min-height: 48px;
  flex: none;
  padding: 0;
  border: 0;
  border-radius: 10px;
  background: transparent;
}
.stadium-controls .switch-btn:not(:disabled):hover {
  background: #f0f2f5;
}
.switch-track {
  display: block;
  position: relative;
  width: 44px;
  height: 26px;
  border-radius: 999px;
  background: #d8dde4;
  transition: background 0.15s;
  flex: none;
}
.switch-thumb {
  position: absolute;
  top: 3px;
  left: 3px;
  width: 20px;
  height: 20px;
  border-radius: 50%;
  background: #fff;
  box-shadow: 0 1px 2px rgba(15, 25, 40, 0.22);
  transition: transform 0.15s;
}
.on .switch-track {
  background: var(--red);
}
.on .switch-thumb {
  transform: translateX(18px);
}
.side-grid {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 8px;
}
.side-cell {
  display: grid;
  gap: 5px;
  justify-items: start;
  padding: 8px 10px;
  border: 1px solid var(--line);
  border-radius: 10px;
  background: var(--paper);
}
.side-name {
  font-size: 13px;
  font-weight: 700;
  color: var(--ink);
  line-height: 1.3;
}
.side-pill {
  font-size: 12px;
  padding: 3px 7px;
}
.stadium-controls .pill.fail {
  color: #8b1e2d;
  background: #fdecef;
}
.side-error {
  margin: 0;
  font-size: 12px;
  line-height: 1.4;
  color: var(--red);
}
.arch-note {
  margin: 0;
  font-size: 12px;
  line-height: 1.45;
  color: var(--muted);
}
.warn-list {
  display: grid;
  gap: 6px;
  margin: 0;
  padding: 0;
  list-style: none;
}
.warning {
  padding: 8px 10px;
  border-radius: 10px;
  background: #fff5e4;
  color: #814902;
  font-size: 12px;
  line-height: 1.45;
}
.choice-grid {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 8px;
}
.stadium-controls .choice {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  gap: 6px;
  width: 100%;
  min-height: 48px;
  padding: 8px 8px;
  border: 1px solid #d8dde4;
  border-radius: 10px;
  background: #fff;
  color: #526071;
  font-size: 13px;
  font-weight: 600;
  line-height: 1.3;
  text-align: center;
}
.stadium-controls .choice:hover {
  background: #f0f2f5;
  color: var(--ink);
}
.stadium-controls .choice[aria-pressed="true"] {
  background: #edf1f5;
  border-color: #96a3b3;
  color: var(--ink);
}
.slider-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  margin-bottom: 2px;
  font-size: 13px;
  color: var(--muted);
}
.slider-value {
  font-weight: 700;
  color: var(--ink);
  font-variant-numeric: tabular-nums;
}
.stadium-controls .range {
  width: 100%;
  min-height: 48px;
  padding: 0;
  border: 0;
  border-radius: 0;
  background: none;
  accent-color: var(--red);
}
.stadium-controls .toggle-row {
  display: flex;
  align-items: center;
  gap: 10px;
  width: 100%;
  min-height: 52px;
  padding: 6px 0;
  border-radius: 0;
  font-size: 14px;
  color: var(--ink);
  text-align: left;
}
.stadium-controls .toggle-row:hover {
  background: #f7f8fa;
}
.stadium-controls .toggle-row > i {
  width: 20px;
  flex: none;
  text-align: center;
  font-size: 18px;
  color: #617287;
}
.toggle-row .switch-track,
.toggle-row .switch-thumb {
  pointer-events: none;
}
.action-card {
  padding: 12px 16px;
}
.action-stack {
  display: grid;
  gap: 8px;
}
.stadium-controls .action-btn {
  width: 100%;
  min-height: 48px;
  padding: 8px 12px;
  font-size: 14px;
  color: #526071;
}
</style>
