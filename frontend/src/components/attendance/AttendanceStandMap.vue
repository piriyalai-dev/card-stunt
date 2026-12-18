<script setup lang="ts">
import { nextTick, onBeforeUnmount, ref } from 'vue'
import StandStatusMap from '@/components/StandStatusMap.vue'
import PixelIcon from '@/components/pixel/PixelIcon.vue'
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
  <div ref="openerHost" class="attendance-stand-map">
    <section class="card attendance-stand-card">
      <div class="between stand-head">
        <h3>{{ stand.name }}</h3>
        <span class="small">{{ stand.rows }} แถว × {{ stand.cols }} หลัก</span>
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
    </section>

    <Teleport to="body">
      <section
        v-if="detailOpen"
        ref="panel"
        role="dialog"
        aria-modal="true"
        :aria-label="`ผังรอบนี้ ${stand.name}`"
        tabindex="-1"
        class="pixel-ref attendance-map-panel"
        @keydown="onKeydown"
      >
        <div class="sheetHead line">
          <div class="grow">
            <h2>ผังรอบนี้ · {{ stand.name }}</h2>
            <small>{{ stand.rows }} แถว × {{ stand.cols }} หลัก</small>
          </div>
          <button type="button" class="icon" aria-label="ปิดแผง" @click="closeDetail">
            <PixelIcon name="x" />
          </button>
        </div>

        <div class="panel-body">
          <div class="panel-inner">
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

<style scoped>
.attendance-stand-map {
  min-width: 0;
}
.attendance-stand-card {
  display: grid;
  gap: 10px;
  min-width: 0;
  background: #fff;
  border: 1px solid var(--line);
  border-radius: 16px;
  padding: var(--pad);
  box-shadow: 0 2px 3px #13244102;
}
.stand-head {
  gap: 8px;
  align-items: baseline;
}
.attendance-stand-card :deep(h3) {
  font-size: 19px;
  line-height: 1.45;
  font-weight: 700;
}
.attendance-stand-card :deep(ul[aria-label="คำอธิบายสีบนผัง"]) {
  gap: 4px 10px;
  font-size: 13px;
  padding-top: 6px;
}
.attendance-stand-card :deep(select),
.attendance-stand-card :deep(.field) {
  border: 1px solid #d8dde4;
  border-radius: 10px;
  background: #fff;
  min-height: 48px;
}
.attendance-map-panel {
  position: fixed;
  inset: 0;
  z-index: 50;
  height: 100dvh;
  max-height: 100dvh;
  overflow: hidden;
  background: #fff;
  padding: 0 16px max(12px, env(safe-area-inset-bottom));
  outline: none;
  display: flex;
  flex-direction: column;
}
.attendance-map-panel .sheetHead {
  flex: none;
}
.attendance-map-panel .sheetHead small {
  margin-top: 2px;
}
.panel-body {
  min-height: 0;
  flex: 1;
  overflow-y: auto;
  overscroll-behavior: contain;
  padding: 6px 0 20px;
}
.panel-inner {
  width: 100%;
  max-width: 620px;
  margin: 0 auto;
  display: grid;
  gap: 16px;
}
.panel-inner :deep(select),
.panel-inner :deep(.field) {
  border: 1px solid #d8dde4;
  border-radius: 10px;
  background: #fff;
  min-height: 48px;
}
@media (max-width: 600px) {
  .attendance-stand-card {
    border-radius: 14px;
  }
  .attendance-map-panel {
    border-radius: 0;
  }
}
</style>
