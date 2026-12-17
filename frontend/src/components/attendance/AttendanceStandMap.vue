<script setup lang="ts">
import { nextTick, onBeforeUnmount, ref } from 'vue'
import StandStatusMap from '@/components/StandStatusMap.vue'
import AppButton from '@/components/ui/AppButton.vue'
import AppCard from '@/components/ui/AppCard.vue'
import type { StandColGroup, StandLegendItem, StandMapCellData } from '@/lib/standMap'
import type { AttendanceDetail } from '@/types/attendance'

defineProps<{
  stand: AttendanceDetail['stands'][number]
  cells: Record<string, StandMapCellData>
  legend: StandLegendItem[]
  selected?: { row: number; col: number } | null
  summaryLabel?: string
  groupSummary?: (group: StandColGroup) => string
  orientationNote?: string
}>()

const emit = defineEmits<{ inspect: [seat: { row: number; col: number }] }>()

const detailOpen = ref(false)
const panel = ref<HTMLElement | null>(null)
const openerHost = ref<HTMLElement | null>(null)

function openDetail(): void {
  detailOpen.value = true
  void nextTick(() => {
    panel.value?.focus()
  })
}

function closeDetail(): void {
  detailOpen.value = false
  void nextTick(() => {
    openerHost.value?.querySelector<HTMLElement>('[data-open-stand-detail]')?.focus()
  })
}

function onKeydown(event: KeyboardEvent): void {
  if (!detailOpen.value) return
  if (event.key === 'Escape') {
    event.preventDefault()
    event.stopPropagation()
    closeDetail()
    return
  }
  if (event.key !== 'Tab') return
  const controls = panel.value?.querySelectorAll<HTMLElement>(
    'button:not([disabled]), select:not([disabled]), input:not([disabled]), [tabindex="0"]',
  )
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

onBeforeUnmount(() => {
  detailOpen.value = false
})
</script>

<template>
  <div ref="openerHost" class="min-w-0">
    <AppCard class="min-w-0 space-y-3">
      <div class="flex flex-wrap items-baseline justify-between gap-2">
        <h3 class="font-semibold text-ink-1">{{ stand.name }}</h3>
        <span class="text-caption text-ink-2">{{ stand.rows }} แถว × {{ stand.cols }} หลัก</span>
      </div>

      <slot name="legend" />

      <StandStatusMap
        :stand="stand"
        :cells="cells"
        :legend="legend"
        :selected="selected"
        :summary-label="summaryLabel"
        :group-summary="groupSummary"
        :orientation-note="orientationNote"
        :show-detail-trigger="true"
        detail-button-label="เปิดผังรอบนี้"
        @seat-click="emit('inspect', $event)"
        @open-detail="openDetail"
      />
    </AppCard>

    <Teleport to="body">
      <section
        v-if="detailOpen"
        ref="panel"
        role="dialog"
        aria-modal="true"
        :aria-label="`ผังรอบนี้ ${stand.name}`"
        tabindex="-1"
        class="fixed inset-0 z-50 flex h-dvh flex-col overflow-hidden bg-surface pt-safe pb-safe outline-none"
        @keydown="onKeydown"
      >
        <div class="flex shrink-0 items-center justify-between gap-3 border-b border-line bg-surface px-4 py-3">
          <div class="min-w-0">
            <h3 class="truncate font-display text-title-m font-bold text-ink-1">
              ผังรอบนี้ · {{ stand.name }}
            </h3>
            <p class="text-caption text-ink-2">{{ stand.rows }} แถว × {{ stand.cols }} หลัก</p>
          </div>
          <AppButton variant="secondary" size="lg" aria-label="ปิดแผง" @click="closeDetail">
            ปิดแผง
          </AppButton>
        </div>

        <div class="min-h-0 flex-1 overflow-y-auto overscroll-contain px-4 py-4">
          <div class="mx-auto max-w-3xl space-y-4">
            <slot name="legend" />

            <StandStatusMap
              :stand="stand"
              :cells="cells"
              :legend="legend"
              :selected="selected"
              :summary-label="summaryLabel"
              :group-summary="groupSummary"
              :orientation-note="orientationNote"
              :show-detail-trigger="false"
              @seat-click="emit('inspect', $event)"
            />
          </div>
        </div>
      </section>
    </Teleport>
  </div>
</template>
