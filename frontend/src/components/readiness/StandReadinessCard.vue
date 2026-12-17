<script setup lang="ts">
import { computed } from 'vue'
import StandStatusMap from '@/components/StandStatusMap.vue'
import { STATUS_LABELS } from '@/constants/readiness'
import type { StandColGroup, StandLegendItem, StandMapCellData } from '@/lib/standMap'
import type { ReadinessStand } from '@/types/presence'

const props = defineProps<{
  stand: ReadinessStand
  selected: { row: number; col: number } | null
}>()

const emit = defineEmits<{
  'seat-click': [seat: { row: number; col: number }]
}>()

const legend: StandLegendItem[] = [
  { state: 'healthy', label: STATUS_LABELS.healthy },
  { state: 'degraded', label: STATUS_LABELS.degraded },
  { state: 'unreachable', label: STATUS_LABELS.unreachable },
  { state: 'unknown', label: STATUS_LABELS.unknown },
  { state: 'empty', label: 'ว่าง' },
  { state: 'blocked', label: 'บันได/ปิด' },
]

const counts = computed(() => {
  const out = { healthy: 0, degraded: 0, unreachable: 0, unknown: 0 }
  for (const seat of props.stand.seats) out[seat.state] += 1
  return out
})

const cells = computed<Record<string, StandMapCellData>>(() => {
  const out: Record<string, StandMapCellData> = {}
  for (const seat of props.stand.seats) {
    out[`${seat.row_index},${seat.col_index}`] = {
      state: seat.state,
      statusText: STATUS_LABELS[seat.state],
      studentName: seat.student_name,
      studentCode: seat.student_code,
      alert: seat.state === 'degraded' || seat.state === 'unreachable',
    }
  }
  return out
})

const seatByCoord = computed(() => {
  const map = new Map<string, ReadinessStand['seats'][number]>()
  for (const seat of props.stand.seats) {
    map.set(`${seat.row_index},${seat.col_index}`, seat)
  }
  return map
})

function summarizeGroup(group: StandColGroup): string {
  const colSet = new Set(group.colIndices)
  let connected = 0
  let warnOrDown = 0
  let unknown = 0
  for (const seat of props.stand.seats) {
    if (!colSet.has(seat.col_index)) continue
    if (seat.state === 'healthy') connected += 1
    else if (seat.state === 'degraded' || seat.state === 'unreachable') warnOrDown += 1
    else unknown += 1
  }
  const parts = [`เชื่อมต่อดี ${connected}`]
  if (warnOrDown > 0) parts.push(`ควรตรวจ ${warnOrDown}`)
  if (unknown > 0) parts.push(`ยังไม่มีหลักฐาน ${unknown}`)
  return parts.join(' · ')
}

function onSeatClick(cell: { row: number; col: number }): void {
  const _seat = seatByCoord.value.get(`${cell.row},${cell.col}`)
  void _seat
  emit('seat-click', cell)
}
</script>

<template>
  <section class="min-w-0 rounded-card border border-line bg-surface p-4">
    <header class="mb-3 flex flex-wrap items-baseline gap-x-3 gap-y-1">
      <h3 class="text-title-m font-bold text-ink-1">{{ stand.name }}</h3>
      <span class="text-caption text-ink-2">
        {{ stand.rows }} แถว × {{ stand.cols }} หลัก · มีชื่อ {{ stand.seats.length }} คน
      </span>
      <span class="ml-auto flex flex-wrap items-center gap-x-3 gap-y-1 text-caption font-semibold">
        <span class="text-ok-strong">{{ STATUS_LABELS.healthy }} {{ counts.healthy }}</span>
        <span class="text-warn">{{ STATUS_LABELS.degraded }} {{ counts.degraded }}</span>
        <span class="text-danger">{{ STATUS_LABELS.unreachable }} {{ counts.unreachable }}</span>
        <span class="text-ink-2">{{ STATUS_LABELS.unknown }} {{ counts.unknown }}</span>
      </span>
    </header>

    <StandStatusMap
      :stand="stand"
      :cells="cells"
      :legend="legend"
      :selected="selected"
      :summary-label="`เชื่อมต่อดี ${counts.healthy} จาก ${stand.seats.length} คน`"
      :group-summary="summarizeGroup"
      overview-test-id="readiness-map"
      @seat-click="onSeatClick"
    />
  </section>
</template>
