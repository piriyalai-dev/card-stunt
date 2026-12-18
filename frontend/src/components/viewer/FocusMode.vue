<script setup lang="ts">
/**
 * 🔦 Focus / Show mode — กล่องสีใหญ่ + รหัสยักษ์ สำหรับถือใช้งานกลางแสตน
 *
 * - ตามคิวสดเมื่อผู้ใช้เปิดติดตามและได้รับสถานะจากผู้คุม
 * - Screen Wake Lock เปิดอัตโนมัติ; ถ้าเบราว์เซอร์ไม่รองรับจะซ่อนสวิตช์
 * - ปัดซ้าย/ขวา หรือลูกศรคีย์บอร์ด = เปลี่ยนฉาก (โดนคิวสดดึงกลับเมื่อผู้คุม advance)
 */
import { computed, onMounted, onUnmounted, ref, watch } from 'vue'
import PlateGrid from './PlateGrid.vue'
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
const next = computed(() => {
  const total = props.seat.stunts.length
  if (!total || index.value < 0) return null
  return props.seat.stunts[(index.value + 1) % total]
})
const nextCue = computed(() =>
  next.value ? cueView(next.value, colors.value, (index.value + 1) % props.seat.stunts.length) : null,
)
const mixCount = computed(() => cue.value?.colors.length ?? 0)

const wake = useWakeLock()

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

function jump(value: number): void {
  index.value = clampIndex(value)
}

function onSelectChange(event: Event): void {
  jump(Number((event.target as HTMLSelectElement).value))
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
    if (!active) return
    if (props.liveStuntId !== null) {
      const found = props.seat.stunts.findIndex((s) => s.id === props.liveStuntId)
      if (found >= 0) index.value = found
    }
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
  if (props.viewerLocked) return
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
  if (props.viewerLocked) return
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
  <div class="fixed inset-0 z-50 flex flex-col bg-canvas text-ink-1">
    <!-- top bar -->
    <header
      class="flex shrink-0 items-center gap-2 border-b border-line bg-surface px-3 py-2"
      :class="{ 'flex-wrap': $slots.navigation && !viewerLocked }"
    >
      <button
        v-if="!viewerLocked"
        type="button"
        class="grid h-11 w-11 place-items-center rounded-control text-ink-2 hover:bg-canvas"
        aria-label="ปิดโหมดโฟกัส"
        @click="emit('close')"
      >
        <i class="bi bi-x-lg" aria-hidden="true" />
      </button>
      <div class="min-w-0 flex-1">
        <div class="truncate text-caption font-semibold text-ink-2">
          {{ meta.name }} · แถว {{ seat.row_label }} ที่นั่ง {{ seat.seat_label }}
        </div>
        <div class="text-[11px] text-ink-3">v.{{ meta.published_version }}</div>
      </div>

      <slot v-if="!viewerLocked" name="navigation" />

      <span
        v-if="viewerLocked"
        role="status"
        class="inline-flex shrink-0 items-center gap-1 rounded-full bg-warn-soft px-2 py-1 text-[11px] font-semibold text-warn"
      >
        <i class="bi bi-lock-fill" aria-hidden="true" />
        ล็อกหน้าจออยู่
      </span>

      <div
        v-else-if="liveActive || followLive !== undefined || wake.supported"
        :class="$slots.navigation ? 'flex w-full flex-wrap items-center justify-end gap-2 sm:w-auto' : 'contents'"
      >
        <span
          v-if="liveActive"
          class="inline-flex items-center gap-1 rounded-full px-2 py-1 text-[11px] font-semibold bg-brand-tint text-brand"
          title="มีคิวสด"
        >
          <i class="bi bi-broadcast" aria-hidden="true" />
          คิวสด
        </span>

        <button
          v-if="followLive !== undefined"
          type="button"
          class="min-h-11 rounded-control border border-line px-2 text-caption font-semibold"
          :aria-pressed="followLive"
          @click="emit('toggle-follow')"
        >สลับฉากอัตโนมัติ</button>

        <button
          v-if="wakeNeedsGesture"
          type="button"
          class="inline-flex h-11 items-center gap-1.5 rounded-control bg-warn-soft px-2 text-[12px] font-semibold text-warn"
          @click="enableWake"
        >
          <i class="bi bi-lightbulb" aria-hidden="true" />
          แตะเพื่อเปิดจอติด
        </button>
        <button
          v-else-if="wake.supported"
          type="button"
          class="inline-flex h-11 items-center gap-1.5 rounded-control px-2 text-[12px] font-semibold"
          :class="wake.wanted.value ? 'bg-ok-soft text-ok-strong' : 'text-ink-3 hover:bg-canvas'"
          :aria-pressed="wake.wanted.value"
          @click="wake.toggle()"
        >
          <i :class="['bi', wake.wanted.value ? 'bi-lightbulb-fill' : 'bi-lightbulb']" aria-hidden="true" />
          จอติด
        </button>
      </div>
    </header>

    <div
      v-if="connectionNotice"
      class="shrink-0 bg-warn-soft px-3 py-2 text-center text-caption font-semibold text-warn"
    >
      {{ connectionNotice }}
    </div>

    <!-- current cue · book ตาม preview student() -->
    <main
      class="flex min-h-0 flex-1 flex-col items-center justify-center px-4 py-4"
      @touchstart="onTouchStart"
      @touchend="onTouchEnd"
    >
      <div class="w-full max-w-[28rem] text-center">
        <p v-if="viewerLocked && !current" class="mb-3 text-center text-caption text-ink-2">
          กำลังรอข้อมูลคิวปัจจุบัน
        </p>
        <p v-if="current" class="text-caption font-semibold text-ink-2">
          {{ viewerLocked ? 'คิวปัจจุบัน' : 'กำลังดู' }} · ฉาก {{ index + 1 }}/{{ seat.stunts.length }}
        </p>

        <div data-testid="focus-code" class="mt-1 font-display text-number font-bold leading-tight text-ink-1">
          ด้าน {{ current?.side ?? '—' }}
        </div>
        <p class="mt-0.5 truncate font-display text-body font-bold text-ink-1">
          {{ current ? `${current.code} ${current.title}` : '' }}
        </p>

        <div class="mx-auto mt-3 w-full max-w-[min(88vw,24rem)]">
          <PlateGrid v-if="cue" :plate="cue.plate" :colors="colors" :show-codes="true" :gap="4" code-class="text-xl sm:text-2xl" />
        </div>

        <p class="mt-2 truncate font-display text-title-m font-bold text-ink-1">
          {{ current ? `${current.code} ${current.title}` : '' }}
        </p>

        <p v-if="mixCount > 1" class="mt-1 text-caption text-ink-2">
          ใช้ {{ mixCount }} สี —
          <span v-for="(color, i) in cue?.colors ?? []" :key="color.id">
            {{ color.code }} {{ color.name_th }}<span v-if="i < mixCount - 1"> · </span>
          </span>
        </p>
        <p v-if="current?.notes" class="mt-1 text-caption text-ink-2">{{ current.notes }}</p>

        <!-- pair: ปุ่มพร้อม + ขอความช่วยเหลือ -->
        <div v-if="$slots.field" class="mt-3">
          <slot name="field" />
        </div>
      </div>
    </main>

    <!-- next cue preview + controls -->
    <footer class="shrink-0 border-t border-line bg-surface px-3 pb-[max(0.75rem,env(safe-area-inset-bottom))] pt-2">
      <p data-testid="next-cue" class="mb-2 text-center text-caption text-ink-2">
        <template v-if="nextCue">
          โค้ดถัดไปเตรียมเปิด:
          <span class="font-bold text-ink-1">{{ nextCue.stunt.code }} ({{ nextCue.dominant.color?.name_th ?? 'ว่าง' }})</span>
        </template>
        <template v-else>ยังไม่มีฉากถัดไป</template>
      </p>

      <div v-if="!viewerLocked" class="mx-auto flex max-w-xl items-center gap-2">
        <button
          type="button"
          class="grid h-14 w-14 shrink-0 place-items-center rounded-control border border-line bg-surface text-2xl text-ink-1 active:bg-canvas"
          aria-label="ฉากก่อนหน้า"
          @click="prev"
        >
          <i class="bi bi-chevron-left" aria-hidden="true" />
        </button>

        <label class="min-w-0 flex-1">
          <span class="sr-only">เลือกฉาก</span>
          <select
            :value="index"
            class="h-12 w-full rounded-control border border-line bg-surface px-3 text-body font-semibold"
            @change="onSelectChange"
          >
            <option v-for="(stunt, i) in seat.stunts" :key="stunt.id" :value="i">
              {{ String(i + 1).padStart(2, '0') }} · {{ stunt.code }} {{ stunt.title }}
            </option>
          </select>
        </label>

        <button
          type="button"
          class="grid h-14 w-14 shrink-0 place-items-center rounded-control bg-brand text-2xl text-white active:bg-brand-strong"
          aria-label="ฉากถัดไป"
          @click="nextCueStep"
        >
          <i class="bi bi-chevron-right" aria-hidden="true" />
        </button>
      </div>
    </footer>
  </div>
</template>
