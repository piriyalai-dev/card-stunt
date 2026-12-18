<script setup lang="ts">
import { computed } from 'vue'
import { formatSeatCode, visualToLogical } from '@/lib/standMap'
import type { FieldSeatMap, StandOut } from '@/types/domain'
import type { EventReadiness } from '@/types/presence'

export type FieldMapLayer = 'ready' | 'connection' | 'issues'

const props = withDefaults(
  defineProps<{
    stands: StandOut[]
    seatMap: FieldSeatMap | null
    readiness?: EventReadiness | null
    layer?: FieldMapLayer
    selected?: { standId: number; row: number; col: number } | null
    countable?: boolean
  }>(),
  { layer: 'ready', readiness: null, selected: null, countable: true },
)

const readyByKey = computed(() => {
  const map = new Map<string, { required: boolean; ready: boolean; exception: string | null; hasIssue: boolean }>()
  for (const seat of props.seatMap?.seats ?? []) {
    map.set(`${seat.stand_id}:${seat.row}:${seat.col}`, {
      required: seat.required,
      ready: seat.ready,
      exception: seat.exception,
      hasIssue: seat.has_issue,
    })
  }
  return map
})

const connectionByKey = computed(() => {
  const map = new Map<string, string>()
  for (const stand of props.readiness?.stands ?? []) {
    for (const seat of stand.seats ?? []) {
      map.set(`${stand.id}:${seat.row_index}:${seat.col_index}`, seat.state)
    }
  }
  return map
})

const TICKS = new Set([1, 6, 11, 17, 23, 28])

interface VisualRow {
  key: string
  label: string
  cells: Array<{ key: string; cls: '' | 'no' | 'issue'; label: string }>
}

const maps = computed(() =>
  props.stands.map((stand) => {
    const rows: VisualRow[] = []
    for (let vRow = 0; vRow < stand.rows; vRow += 1) {
      const cells: VisualRow['cells'] = []
      let rowLabel = ''
      for (let vCol = 0; vCol < stand.cols; vCol += 1) {
        const { row, col } = visualToLogical(vRow, vCol, stand)
        const code = formatSeatCode(row, col, stand)
        if (vCol === 0) rowLabel = code.rowLabel
        const key = `${stand.id}:${row}:${col}`
        let cls: '' | 'no' | 'issue' = 'no'
        if (props.layer === 'ready') {
          const data = readyByKey.value.get(key)
          if (data?.hasIssue) cls = 'issue'
          else if (props.countable && data?.required && data.ready) cls = ''
          else cls = 'no'
        } else if (props.layer === 'issues') {
          cls = readyByKey.value.get(key)?.hasIssue ? 'issue' : 'no'
        } else {
          const state = connectionByKey.value.get(key)
          if (state === 'healthy') cls = ''
          else if (state === 'degraded') cls = 'issue'
          else cls = 'no'
        }
        cells.push({ key, cls, label: `${code.code} ${props.layer === 'connection' ? (connectionByKey.value.get(key) ?? 'ไม่ทราบ') : cls === 'issue' ? 'ขอช่วย' : cls === 'no' ? 'ยังไม่ยืนยัน' : 'พร้อม'}` })
      }
      rows.push({ key: `${stand.id}-${vRow}`, label: rowLabel, cells })
    }

    const ticks: Array<{ key: string; text: string }> = []
    for (let vCol = 0; vCol < stand.cols; vCol += 1) {
      const colIndex = stand.col_direction === 'left_to_right' ? vCol : stand.cols - 1 - vCol
      const { colLabel } = formatSeatCode(0, colIndex, stand)
      const show = TICKS.has(vCol + 1) || vCol === stand.cols - 1
      ticks.push({ key: `${stand.id}-t-${vCol}`, text: show ? colLabel : '' })
    }

    return { stand, rows, ticks }
  }),
)
</script>

<template>
  <div class="px-minimaps">
    <div
      v-for="entry in maps"
      :key="entry.stand.id"
      class="miniMap"
      role="img"
      :aria-label="`ผังแสตน ${entry.stand.name} ${entry.stand.rows} แถว ${entry.stand.cols} หลัก`"
      :style="{ gridTemplateColumns: `16px repeat(${entry.stand.cols}, minmax(0, 1fr))` }"
    >
      <template v-for="row in entry.rows" :key="row.key">
        <em>{{ row.label }}</em>
        <i
          v-for="cell in row.cells"
          :key="cell.key"
          :class="[cell.cls, selected && cell.key === `${selected.standId}:${selected.row}:${selected.col}` ? 'focus' : '']"
          :title="cell.label"
        />
      </template>
      <em aria-hidden="true" />
      <em v-for="tick in entry.ticks" :key="tick.key" class="tick">{{ tick.text }}</em>
    </div>
  </div>
</template>

<style scoped>
.px-minimaps {
  display: grid;
  gap: 12px;
}
</style>
