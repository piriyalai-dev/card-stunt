<script setup lang="ts">
/**
 * 🔦 Focus / Show mode — Reference `student()` + `focusShell()` layout
 *
 * - ตามคิวสดเมื่อผู้ใช้เปิดติดตามและได้รับสถานะจากผู้คุม
 * - Screen Wake Lock เปิดอัตโนมัติ; ถ้าเบราว์เซอร์ไม่รองรับจะซ่อนสวิตช์
 * - ปัดซ้าย/ขวา หรือลูกศรคีย์บอร์ด = เปลี่ยนฉาก (โดนคิวสดดึงกลับเมื่อผู้คุม advance)
 */
import { watchPostEffect, computed, onMounted, onUnmounted, ref, watch } from 'vue'
import PixelIcon from '@/components/pixel/PixelIcon.vue'
import PixelSheet from '@/components/pixel/PixelSheet.vue'
import PlateGrid from './PlateGrid.vue'
import { reportDisplayedCodeCard } from '@/services/publicApi'
import { colorIndex, cueView } from '@/lib/seatView'
import { useWakeLock } from '@/lib/wakeLock'
import type { ViewerMeta, PublicSeat } from '@/types/public'

const props = defineProps<{
  meta: ViewerMeta
  seat: PublicSeat
  startIndex: number
  liveStuntId: number | null
  liveActive: boolean
  followLive?: boolean
  viewerLocked?: boolean
  connection?: 'live' | 'dropped' | 'offline'
  liveQueueNumber?: number | null
  liveTotal?: number
  fieldClosed?: boolean
}>()

const emit = defineEmits<{ close: []; 'update:index': [index: number]; 'toggle-follow': [] }>()

const colors = computed(() => colorIndex(props.seat.palettes))

function clampIndex(value: number): number {
  if (value < 0 && props.viewerLocked) return -1
  const max = props.seat.stunts.length - 1
  if (max < 0) return 0
  return Math.min(Math.max(0, value), max)
}

const index = ref(clampIndex(props.startIndex))
watch(() => [props.startIndex, props.viewerLocked] as const, ([value]) => {
  index.value = clampIndex(value)
})
watch(index, (value) => emit('update:index', value))
const current = computed(() => props.seat.stunts[index.value] ?? null)
const cue = computed(() =>
  current.value ? cueView(current.value, colors.value, index.value) : null,
)
watchPostEffect(() => {
  if (cue.value?.plate?.some((row) => row.some((cell) => cell !== null))) reportDisplayedCodeCard()
})
const next = computed(() => {
  const total = props.seat.stunts.length
  if (!total || index.value < 0) return null
  return props.seat.stunts[(index.value + 1) % total]
})
const nextCue = computed(() =>
  next.value ? cueView(next.value, colors.value, (index.value + 1) % props.seat.stunts.length) : null,
)
const nextQueueNumber = computed(() => {
  const total = props.seat.stunts.length
  if (!total) return 0
  return ((index.value + 1) % total) + 1
})
const liveScene = computed(() =>
  props.liveStuntId === null
    ? null
    : props.seat.stunts.find((stunt) => stunt.id === props.liveStuntId) ?? null,
)
/** ล็อกหน้าจอ = บังคับตามคิวสดเสมอ (Reference: locked → pill บังคับตาม) */
const safelyFollowing = computed(() => props.viewerLocked === true || props.followLive !== false)
const metaText = computed(() => {
  if (!current.value) return ''
  if (safelyFollowing.value) {
    const total = props.liveTotal && props.liveTotal > 0 ? props.liveTotal : props.seat.stunts.length
    const position = props.liveQueueNumber ?? index.value + 1
    return `คิว ${position} / ${total}`
  }
  return `ดูเอง · ${current.value.code}`
})

const mixCount = computed(() => cue.value?.colors.length ?? 0)
const legendText = computed(() => {
  const list = cue.value?.colors ?? []
  return list.length ? list.map((color) => `${color.code} ${color.name_th}`).join(' · ') : 'ว่าง'
})

const wake = useWakeLock()
const pickerOpen = ref(false)

function pad(value: number): string {
  return String(value).padStart(2, '0')
}

function prev(): void {
  if (props.viewerLocked) return
  const total = props.seat.stunts.length
  if (!total) return
  index.value = (index.value - 1 + total) % total
}

function nextCueStep(): void {
  if (props.viewerLocked) return
  const total = props.seat.stunts.length
  if (!total) return
  index.value = (index.value + 1) % total
}

function pickScene(value: number): void {
  index.value = clampIndex(value)
  pickerOpen.value = false
}

// ── ตามคิวสดเมื่อได้รับสถานะใหม่ (เฉพาะเมื่อเปิด "สลับฉากอัตโนมัติ") ──
watch(
  () => props.liveStuntId,
  (stuntId) => {
    if (props.viewerLocked || props.followLive === false) return
    if (!props.liveActive || stuntId === null) return
    const found = props.seat.stunts.findIndex((s) => s.id === stuntId)
    if (found >= 0) index.value = found
  },
)

watch(
  () => props.liveActive,
  (active) => {
    if (props.viewerLocked || props.followLive === false) return
    if (!active || props.liveStuntId === null) return
    const found = props.seat.stunts.findIndex((s) => s.id === props.liveStuntId)
    if (found >= 0) index.value = found
  },
)

// เปิด "สลับฉากอัตโนมัติ" กลับมา = snap ไปฉากสดทันที (ไม่ต้องรอ state เปลี่ยน)
watch(
  () => props.followLive,
  (on) => {
    if (props.viewerLocked || !on || !props.liveActive || props.liveStuntId === null) return
    const found = props.seat.stunts.findIndex((s) => s.id === props.liveStuntId)
    if (found >= 0) index.value = found
  },
)

// ── wake lock fallback ────────────────────────────────────────────
const wakeNeedsGesture = computed(
  () => wake.supported && wake.wanted.value && !wake.active.value,
)
const wakeLabel = computed(() => (wake.active.value ? 'จอติดแล้ว' : 'จอติด'))

const connectionNotice = computed(() => {
  if (props.connection === 'offline') return 'ออฟไลน์ — ใช้ข้อมูลที่บันทึกไว้'
  if (props.connection === 'dropped') return 'ขาดการเชื่อมต่อ — แสดงฉากล่าสุด'
  return ''
})

function enableWake(): void {
  void wake.enable()
}

// ── swipe + keyboard ──────────────────────────────────────────────
let startX = 0
let startY = 0
let tracking = false

function onTouchStart(event: TouchEvent): void {
  if (props.viewerLocked || pickerOpen.value) return
  const touch = event.touches[0]
  if (!touch) return
  startX = touch.clientX
  startY = touch.clientY
  tracking = true
}

function onTouchEnd(event: TouchEvent): void {
  if (!tracking) return
  tracking = false
  const touch = event.changedTouches[0]
  if (!touch) return
  const dx = touch.clientX - startX
  const dy = touch.clientY - startY
  if (Math.abs(dx) > 60 && Math.abs(dx) > Math.abs(dy) * 1.5) {
    if (dx < 0) nextCueStep()
    else prev()
  }
}

function onKey(event: KeyboardEvent): void {
  if (props.viewerLocked || pickerOpen.value) return
  if (event.key === 'ArrowRight') nextCueStep()
  else if (event.key === 'ArrowLeft') prev()
  else if (event.key === 'Escape') emit('close')
}

onMounted(() => {
  void wake.enable()
  window.addEventListener('keydown', onKey)
  document.body.style.overflow = 'hidden'
})

onUnmounted(() => {
  window.removeEventListener('keydown', onKey)
  document.body.style.overflow = ''
})
</script>

<template>
  <div class="pixel-ref focus-overlay">
    <div class="focusShell focus-shell">
      <header class="top fs-top">
        <div class="line grow topLeft">
          <button
            v-if="!viewerLocked"
            type="button"
            class="icon closeFocus"
            aria-label="ปิดโหมดโฟกัส"
            @click="emit('close')"
          >
            <PixelIcon name="left" />
          </button>
          <b class="en seatCode">{{ seat.row_label }}{{ seat.seat_label }}</b>
          <span v-if="viewerLocked" class="pill" :class="{ yes: followLive }">บังคับตาม</span>
          <button
            v-else-if="followLive !== undefined"
            type="button"
            class="pillTap"
            aria-label="สลับฉากอัตโนมัติ"
            :aria-pressed="followLive"
            :title="liveActive ? 'มีคิวสด' : 'สลับฉากอัตโนมัติ'"
            @click="emit('toggle-follow')"
          >
            <span class="pill" :class="{ yes: followLive }">{{ followLive ? 'ตามคิวสด' : 'ดูเอง' }}</span>
          </button>
          <span v-else class="pill">ดูเอง</span>
        </div>
        <div class="line topRight">
          <button
            v-if="wakeNeedsGesture || wake.supported"
            type="button"
            class="text wakeBtn"
            :aria-pressed="wake.active.value"
            @click="wakeNeedsGesture ? enableWake() : wake.toggle()"
          >
            <PixelIcon name="sun" />
            {{ wakeLabel }}
          </button>
        </div>
      </header>

      <main class="fs-main" @touchstart="onTouchStart" @touchend="onTouchEnd">
        <div v-if="connectionNotice" class="notice connectionNotice" role="status">
          {{ connectionNotice }}
        </div>

        <div class="student">
          <div class="studentCue">
            <div class="meta">
              <span v-if="viewerLocked" role="status" class="pill warn lockBadge">ล็อกหน้าจออยู่</span>
              <span v-if="metaText">{{ metaText }}</span>
            </div>
            <p v-if="viewerLocked && !current" class="note">กำลังรอข้อมูลคิวปัจจุบัน</p>
            <h1 data-testid="focus-code">ด้าน {{ current?.side ?? '—' }}</h1>
            <div class="cueName cut">{{ current?.title ?? '' }}</div>
            <PlateGrid
              v-if="cue"
              class="plate"
              :plate="cue.plate"
              :colors="colors"
              :show-codes="true"
              :gap="4"
            />
            <p v-if="cue" class="small colorsLegend">{{ legendText }}</p>
            <p v-if="current?.notes" class="note cueNotes">{{ current.notes }}</p>
            <p v-if="mixCount > 1" class="note cueNotes">ใช้ {{ mixCount }} สี</p>
          </div>

          <div class="studentSide">
            <slot name="field" />

            <template v-if="!fieldClosed">
              <p v-if="!safelyFollowing && liveScene" class="note liveNextNote">
                คิวสด {{ liveQueueNumber ?? '—' }} · {{ liveScene.code }} · {{ liveScene.title }}
              </p>
              <p v-else-if="safelyFollowing" data-testid="next-cue" class="small cut nextCue">
                <template v-if="nextCue">
                  เตรียมคิว {{ nextQueueNumber }} · ด้าน {{ nextCue.stunt.side }} · {{ nextCue.stunt.title }} · {{ nextCue.stunt.code }} ({{ nextCue.dominant.color?.name_th ?? 'ว่าง' }})
                </template>
                <template v-else>ยังไม่มีฉากถัดไป</template>
              </p>
            </template>

            <div v-if="!viewerLocked" class="kidControls mt">
              <button
                type="button"
                class="icon"
                aria-label="ฉากก่อนหน้า"
                title="ดูฉากก่อน"
                @click="prev"
              >
                <PixelIcon name="left" />
              </button>
              <button
                type="button"
                class="grow pickBtn"
                aria-haspopup="dialog"
                @click="pickerOpen = true"
              >
                เลือกฉาก
                <PixelIcon name="down" />
              </button>
              <button
                type="button"
                class="icon"
                aria-label="ฉากถัดไป"
                title="ดูฉากถัดไป"
                @click="nextCueStep"
              >
                <PixelIcon name="right" />
              </button>
            </div>

            <slot name="cases" />

            <div v-if="!viewerLocked && $slots.navigation" class="studentNavFoot">
              <slot name="navigation" />
            </div>
          </div>
        </div>
      </main>
    </div>

    <PixelSheet v-model="pickerOpen" title="ดูฉากในเครื่องนี้" class="sceneSheet">
      <button
        v-for="(stunt, i) in seat.stunts"
        :key="stunt.id"
        type="button"
        class="item sceneOption"
        :class="{ selected: i === index }"
        @click="pickScene(i)"
      >
        <span class="num">{{ pad(i + 1) }}</span>
        <span class="grow">
          <b>{{ stunt.code }} · {{ stunt.title }}</b>
          <small>ด้าน {{ stunt.side }}</small>
        </span>
        <span class="chev"><PixelIcon name="right" /></span>
      </button>
      <p v-if="!seat.stunts.length" class="empty">ยังไม่มีฉาก</p>
    </PixelSheet>
  </div>
</template>

<style scoped>
.focus-overlay {
  position: fixed;
  inset: 0;
  z-index: 50;
  overflow-y: auto;
  overscroll-behavior: contain;
  background: var(--paper);
  color: var(--ink);
}

.focus-overlay .focusShell {
  width: 100%;
}

.focus-overlay .focus-shell .fs-top {
  height: 66px;
  padding: 0 18px;
  background: #fff;
  border-bottom: 1px solid var(--line);
  gap: 10px;
}

.focus-overlay .focus-shell .topLeft,
.focus-overlay .focus-shell .topRight {
  gap: 8px;
  flex-wrap: nowrap;
}

.focus-overlay .focus-shell .topRight {
  flex: none;
}

.focus-overlay .focus-shell .fs-main {
  padding: 12px 18px calc(22px + env(safe-area-inset-bottom, 0px));
}

.seatCode {
  font-size: 22px;
  line-height: 1;
  flex: none;
}

.pillTap {
  flex: none;
  min-height: 48px;
  padding: 0;
  border: 0;
  background: none;
  display: inline-flex;
  align-items: center;
  justify-content: center;
}

.pillTap:active {
  transform: none;
}

.pillTap .pill {
  display: inline-flex;
  align-items: center;
  padding: 4px 9px;
  border-radius: 6px;
  font-size: 13px;
  font-weight: 600;
  color: #526071;
  background: #f1f3f6;
  white-space: nowrap;
}

.pillTap .pill.yes {
  color: var(--green);
  background: #e8f5ee;
}

.closeFocus {
  margin-left: -8px;
}

.wakeBtn {
  color: var(--muted);
  gap: 6px;
  white-space: nowrap;
}

.connectionNotice {
  margin: 0 0 10px;
  text-align: left;
}

.focus-overlay .focus-shell .student {
  max-width: 500px;
  margin: 0 auto;
  text-align: center;
}

.focus-overlay .focus-shell .studentCue,
.focus-overlay .focus-shell .studentSide {
  min-width: 0;
}

.focus-overlay .focus-shell .student h1 {
  font-size: 31px;
  line-height: 1.35;
  letter-spacing: -0.5px;
}

.cueName {
  font-size: 16px;
  font-weight: 500;
  margin-bottom: 2px;
}

.focus-overlay .focus-shell .lockBadge {
  flex: none;
}

.colorsLegend {
  margin: 0 auto;
  max-width: 100%;
}

.cueNotes {
  margin: 4px 0 0;
}

.focus-overlay :deep(.plate > div) {
  aspect-ratio: 1;
  display: grid;
  place-items: center;
  border-radius: 6px;
  font-family: Arial, sans-serif;
  font-weight: 700;
  font-size: clamp(16px, 5.2vw, 25px);
  line-height: 1;
  box-shadow: inset 0 0 0 1px #1017200d;
}

.focus-overlay .focus-shell .nextCue,
.focus-overlay .focus-shell .liveNextNote {
  margin: 8px 0 0;
}

.focus-overlay .focus-shell .kidControls {
  margin-top: 14px;
}

.focus-overlay .focus-shell .pickBtn {
  min-height: 48px;
  font-size: 14px;
}

.focus-overlay .focus-shell .pickBtn svg {
  width: 17px;
  height: 17px;
}

.focus-overlay .focus-shell .studentNavFoot {
  margin-top: 12px;
  display: flex;
  justify-content: center;
}

.focus-overlay .focus-shell .studentNavFoot :deep(.navBack) {
  min-height: 48px;
  color: var(--muted);
  background: none;
  border: 0;
  padding: 0 8px;
}

.sceneSheet {
  text-align: left;
}

.sceneOption small {
  display: block;
}

.sceneOption.selected {
  background: #fff1f3;
}

@media (max-width: 960px) {
  .focus-overlay .focus-shell .fs-top {
    height: 54px;
    padding: 0 16px;
    gap: 8px;
  }
}

@media (max-width: 600px) {
  .focus-overlay .focus-shell .fs-main {
    padding: 10px 16px calc(20px + env(safe-area-inset-bottom, 0px));
  }
  .focus-overlay .focus-shell .student .group > button {
    padding: 7px;
    font-size: 14px;
  }
}

@media (max-width: 359px) {
  .focus-overlay .focus-shell .fs-top {
    height: 49px;
    padding: 0 12px;
    gap: 4px;
  }
  .focus-overlay .focus-shell .topLeft,
  .focus-overlay .focus-shell .topRight {
    gap: 4px;
  }
  .focus-overlay .focus-shell .fs-main {
    padding: 6px 12px calc(15px + env(safe-area-inset-bottom, 0px));
  }
  .focus-overlay .focus-shell .student h1 {
    font-size: 25px;
  }
  .focus-overlay .focus-shell .student .plate {
    width: min(100%, 40dvh);
  }
  .seatCode {
    font-size: 20px;
  }
  .wakeBtn {
    font-size: 13px;
    gap: 3px;
  }
}

@media (min-width: 650px) and (max-height: 500px) {
  .focus-overlay .focusShell {
    max-width: 900px;
  }
  .focus-overlay .focus-shell .fs-main {
    padding: 8px 12px 12px;
  }
  .focus-overlay .focus-shell .student {
    max-width: none;
    display: grid;
    grid-template-columns: 1fr 1fr;
    gap: 12px;
    align-items: center;
  }
  .focus-overlay .focus-shell .student h1 {
    font-size: 23px;
  }
  .focus-overlay .focus-shell .student .plate {
    width: min(100%, 51dvh);
    margin: 6px auto;
  }
  .focus-overlay .focus-shell .kidControls {
    margin-top: 8px;
  }
  .focus-overlay :deep(.plate > div) {
    font-size: 16px;
  }
}
</style>
