<script setup lang="ts">
import { computed, nextTick, onBeforeUnmount, onMounted, ref } from 'vue'
import SeatMapEditor from '@/components/stand/SeatMapEditor.vue'
import AppButton from '@/components/ui/AppButton.vue'
import AppCard from '@/components/ui/AppCard.vue'
import { READINESS_COLORS } from '@/constants/readiness'
import type { AttendanceDetail } from '@/types/attendance'

defineProps<{
  stand: AttendanceDetail['stands'][number]
  statuses?: Record<string, string>
  marks?: Record<string, string>
  selected?: { row: number; col: number } | null
}>()
const emit = defineEmits<{ inspect: [seat: { row: number; col: number }] }>()

const SEAT_SIZES = [8, 12, 16, 22, 28, 36, 44, 56, 72]
const seatSize = ref(36)
const fit = ref(false)
const map = ref<InstanceType<typeof SeatMapEditor> | null>(null)
const currentSize = computed(() => map.value?.cellSize ?? seatSize.value)
const smallerSize = computed(() => SEAT_SIZES.filter(size => size < currentSize.value).at(-1))
const largerSize = computed(() => SEAT_SIZES.find(size => size > currentSize.value))
const fullscreen = ref(false)
const panel = ref<HTMLElement | null>(null)
let ownsFullscreen = false
let mobileLandscape: MediaQueryList | undefined

async function openFullscreen(): Promise<void> {
  fullscreen.value = true
  fit.value = mobileLandscape?.matches ?? false
  if (!fit.value && seatSize.value === 36) seatSize.value = 44
  if (!document.fullscreenElement && document.documentElement.requestFullscreen) {
    try {
      const entering = document.documentElement.requestFullscreen()
      await entering
      ownsFullscreen = true
      if (!fullscreen.value) exitBrowserFullscreen()
    } catch {
      // iOS and embedded browsers can use the viewport overlay.
    }
  }
  await nextTick()
  if (fullscreen.value) panel.value?.focus()
}

function exitBrowserFullscreen(): void {
  if (ownsFullscreen && document.fullscreenElement === document.documentElement) {
    void document.exitFullscreen().catch(() => undefined)
  }
  ownsFullscreen = false
}

function closeFullscreen(): void {
  fullscreen.value = false
  fit.value = false
  exitBrowserFullscreen()
  void nextTick(() => panel.value?.querySelector<HTMLElement>('[data-open-fullscreen]')?.focus())
}

function syncFullscreen(): void {
  if (ownsFullscreen && !document.fullscreenElement) closeFullscreen()
}

function onKeydown(event: KeyboardEvent): void {
  if (!fullscreen.value) return
  if (event.key === 'Escape') {
    event.preventDefault()
    closeFullscreen()
  }
  if (event.key !== 'Tab') return
  const controls = panel.value?.querySelectorAll<HTMLElement>('button:not([disabled]), [tabindex="0"]')
  if (!controls?.length) return
  const first = controls[0]
  const last = controls[controls.length - 1]
  if (event.shiftKey && (document.activeElement === first || document.activeElement === panel.value)) {
    event.preventDefault()
    last?.focus()
  } else if (!event.shiftKey && document.activeElement === last) {
    event.preventDefault()
    first?.focus()
  }
}

function adjustZoom(size: number | undefined): void {
  if (size === undefined) return
  seatSize.value = size
  fit.value = false
}

function fitOnRotation(event: MediaQueryListEvent): void {
  if (fullscreen.value && event.matches) fit.value = true
}

onMounted(() => {
  mobileLandscape = window.matchMedia('(orientation: landscape) and (pointer: coarse)')
  mobileLandscape.addEventListener('change', fitOnRotation)
  document.addEventListener('fullscreenchange', syncFullscreen)
})
onBeforeUnmount(() => {
  fullscreen.value = false
  exitBrowserFullscreen()
  document.removeEventListener('fullscreenchange', syncFullscreen)
  mobileLandscape?.removeEventListener('change', fitOnRotation)
})
</script>

<template>
  <AppCard class="min-w-0">
    <Teleport to="body" :disabled="!fullscreen">
      <section
        ref="panel"
        :role="fullscreen ? 'dialog' : undefined"
        :aria-modal="fullscreen ? 'true' : undefined"
        :aria-label="fullscreen ? `ผังเต็มจอ ${stand.name}` : undefined"
        :tabindex="fullscreen ? -1 : undefined"
        :class="fullscreen
          ? 'fixed inset-0 z-50 flex h-dvh flex-col overflow-hidden bg-surface pt-safe pb-safe pl-[max(0.75rem,env(safe-area-inset-left))] pr-[max(0.75rem,env(safe-area-inset-right))] outline-none'
          : undefined"
        @keydown="onKeydown"
      >
        <div class="mb-2 flex shrink-0 flex-wrap items-center gap-x-3 gap-y-1">
          <h3 class="min-w-0 flex-1 break-words font-semibold">{{ stand.name }}</h3>
          <div class="flex items-center gap-1">
            <AppButton variant="secondary" size="sm" aria-label="ย่อช่อง" :disabled="smallerSize === undefined"
              @click="adjustZoom(smallerSize)">
              <i class="bi bi-dash-lg" aria-hidden="true" />
            </AppButton>
            <AppButton variant="secondary" size="sm" aria-label="ขยายช่อง" :disabled="largerSize === undefined"
              @click="adjustZoom(largerSize)">
              <i class="bi bi-plus-lg" aria-hidden="true" />
            </AppButton>
            <AppButton v-if="fullscreen" variant="secondary" size="sm" :aria-pressed="fit"
              @click="fit = true">
              <i class="bi bi-aspect-ratio" aria-hidden="true" />
              พอดีจอ
            </AppButton>
            <AppButton v-if="fullscreen" variant="secondary" size="sm" aria-label="ออกจากเต็มจอ"
              @click="closeFullscreen">
              <i class="bi bi-fullscreen-exit" aria-hidden="true" />
            </AppButton>
            <AppButton v-else variant="secondary" size="sm" data-open-fullscreen :aria-label="`เปิดเต็มจอ ${stand.name}`"
              @click="openFullscreen">
              <i class="bi bi-arrows-fullscreen" aria-hidden="true" />
              เต็มจอ
            </AppButton>
          </div>
        </div>

        <slot name="legend" />

        <SeatMapEditor
          ref="map"
          :rows="stand.rows"
          :cols="stand.cols"
          :row-direction="stand.row_direction"
          :col-direction="stand.col_direction"
          :row-label-style="stand.row_label_style"
          :col-label-style="stand.col_label_style"
          :row-prefix="stand.row_label_prefix"
          :col-prefix="stand.col_label_prefix"
          :blocked="stand.blocked_seats"
          :statuses="statuses"
          :seat-marks="marks"
          :status-colors="READINESS_COLORS"
          :selected="selected"
          :seat-size="seatSize"
          :fit-viewport="fit"
          :expand-viewport="fullscreen"
          :inspect-label="`ผังเช็กชื่อ ${stand.name}`"
          readonly inspect pan-mode
          hint="ปัดเพื่อเลื่อนผัง · แตะที่นั่งเพื่อดูรายละเอียด"
          @seat-click="emit('inspect', $event)"
        />
      </section>
    </Teleport>
  </AppCard>
</template>
