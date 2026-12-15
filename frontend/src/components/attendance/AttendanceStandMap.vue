<script setup lang="ts">
import { nextTick, onBeforeUnmount, onMounted, ref } from 'vue'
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

const SEAT_SIZES = [28, 36, 44, 56, 72] as const
const zoom = ref(1)
const fullscreen = ref(false)
const panel = ref<HTMLElement | null>(null)
let ownsFullscreen = false

async function openFullscreen(): Promise<void> {
  fullscreen.value = true
  zoom.value = Math.max(zoom.value, 2)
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

onMounted(() => document.addEventListener('fullscreenchange', syncFullscreen))
onBeforeUnmount(() => {
  fullscreen.value = false
  exitBrowserFullscreen()
  document.removeEventListener('fullscreenchange', syncFullscreen)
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
          ? 'fixed inset-0 z-50 flex h-dvh flex-col overflow-hidden bg-surface p-3 pt-safe pb-safe outline-none sm:px-5'
          : undefined"
        @keydown="onKeydown"
      >
        <div class="mb-2 flex shrink-0 flex-wrap items-center gap-x-3 gap-y-1">
          <h3 class="min-w-0 flex-1 break-words font-semibold">{{ stand.name }}</h3>
          <div class="flex items-center gap-1">
            <AppButton variant="secondary" size="sm" aria-label="ย่อช่อง" :disabled="zoom === 0"
              @click="zoom -= 1">
              <i class="bi bi-dash-lg" aria-hidden="true" />
            </AppButton>
            <AppButton variant="secondary" size="sm" aria-label="ขยายช่อง" :disabled="zoom === SEAT_SIZES.length - 1"
              @click="zoom += 1">
              <i class="bi bi-plus-lg" aria-hidden="true" />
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
          :seat-size="SEAT_SIZES[zoom]"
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
