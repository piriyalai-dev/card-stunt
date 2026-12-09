<script setup lang="ts">
import { computed } from 'vue'
import SeatMapEditor from '@/components/stand/SeatMapEditor.vue'
import { CUE_COLORS, READINESS_COLORS } from '@/constants/readiness'
import { standCueMap, standStatusMap } from '@/lib/readiness'
import type { ReadinessStand } from '@/types/presence'

const props = defineProps<{
  stand: ReadinessStand
  selected: { row: number; col: number } | null
}>()

const emit = defineEmits<{
  'seat-click': [seat: { row: number; col: number }]
}>()

const statuses = computed(() => standStatusMap(props.stand))
const cues = computed(() => standCueMap(props.stand))

const counts = computed(() => {
  const out = { healthy: 0, degraded: 0, unreachable: 0, unknown: 0 }
  for (const seat of props.stand.seats) out[seat.state] += 1
  return out
})
</script>

<template>
  <section class="rounded-card border border-line bg-surface p-4">
    <header class="mb-3 flex flex-wrap items-baseline gap-x-3 gap-y-1">
      <h3 class="text-title-m font-bold text-ink-1">{{ stand.name }}</h3>
      <span class="text-caption text-ink-2">
        {{ stand.rows }} แถว × {{ stand.cols }} หลัก · มีชื่อ {{ stand.seats.length }} คน
      </span>
      <span class="ml-auto flex flex-wrap items-center gap-2 text-[11px] font-semibold">
        <span class="text-ok-strong">เขียว {{ counts.healthy }}</span>
        <span class="text-warn">เหลือง {{ counts.degraded }}</span>
        <span class="text-danger">แดง {{ counts.unreachable }}</span>
        <span class="text-ink-3">เทา {{ counts.unknown }}</span>
      </span>
    </header>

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
      :status-colors="READINESS_COLORS"
      :cue-states="cues"
      :cue-colors="CUE_COLORS"
      :selected="selected"
      readonly
      inspect
      pan-mode
      hint="แตะที่นั่งเพื่อดูรายละเอียด"
      @seat-click="emit('seat-click', $event)"
    />
  </section>
</template>
