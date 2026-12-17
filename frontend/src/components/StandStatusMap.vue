<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import {
  buildBlockedSet,
  buildColGroups,
  buildOverviewTicks,
  buildVisualCols,
  describeStandOrientation,
  formatSeatCode,
  visualToLogical,
  type StandCellVisualState,
  type StandColGroup,
  type StandLegendItem,
  type StandMapCellData,
  type StandMapGeometry,
} from '@/lib/standMap'

/**
 * 🗺️ ผังแสตนอ่านอย่างเดียว 2 ระดับ (Pixel)
 *
 * ระดับ 1: กริดภาพรวมพอดีความกว้างกรอบ + คำอธิบายทิศ + legend ข้อความคู่สี (ไม่ใช้ปุ่มย่อ/ขยาย/ซูม)
 * ระดับ 2: ปุ่มเลือกกลุ่มหลัก + ตัวเลือกหลัก + รายการที่นั่งของหลักนั้นสูง ≥ 48px
 */
const props = withDefaults(
  defineProps<{
    stand: StandMapGeometry
    cells: Record<string, StandMapCellData>
    legend: StandLegendItem[]
    selected?: { row: number; col: number } | null
    summaryLabel?: string
    groupSummary?: (group: StandColGroup) => string
    showDetailTrigger?: boolean
    detailButtonLabel?: string
    overviewTestId?: string
    emptyText?: string
    blockedText?: string
    /** แสดงข้อความเสริมของทิศ เช่น 'ข้อมูล ณ เปิดรอบ' หรือ timestamp */
    orientationNote?: string
  }>(),
  {
    selected: null,
    showDetailTrigger: false,
    detailButtonLabel: 'เปิดผังรอบนี้',
    emptyText: 'ว่าง',
    blockedText: 'ช่องปิด / บันได',
  },
)

const emit = defineEmits<{
  'seat-click': [seat: { row: number; col: number }]
  'open-detail': []
}>()

const CELL_STYLE: Record<StandCellVisualState, string> = {
  healthy: 'bg-ok-bright',
  degraded: 'bg-warn',
  unreachable: 'bg-danger',
  unknown: 'bg-line',
  empty: 'bg-surface ring-1 ring-inset ring-line',
  blocked: 'bg-ink-3/50',
}

const DOT_STYLE: Record<StandCellVisualState, string> = {
  healthy: 'bg-ok-bright',
  degraded: 'bg-warn',
  unreachable: 'bg-danger',
  unknown: 'bg-line',
  empty: 'bg-surface ring-1 ring-inset ring-line',
  blocked: 'bg-ink-3/50',
}

const ROW_BADGE_STYLE: Record<StandCellVisualState, string> = {
  healthy: 'bg-ok-soft text-ok-strong border-ok-line',
  degraded: 'bg-warn-soft text-warn border-warn/30',
  unreachable: 'bg-danger-soft text-danger border-danger/30',
  unknown: 'bg-canvas text-ink-2 border-line',
  empty: 'bg-surface text-ink-3 border-line',
  blocked: 'bg-canvas text-ink-3 border-line',
}

const visualCols = computed(() => buildVisualCols(props.stand))
const colGroups = computed(() => buildColGroups(props.stand))
const overviewTicks = computed(() => buildOverviewTicks(props.stand))
const blockedSet = computed(() => buildBlockedSet(props.stand.blocked_seats))
const orientationText = computed(() => {
  const base = describeStandOrientation(props.stand)
  return props.orientationNote ? `${base} · ${props.orientationNote}` : base
})

const initialCol = (): number => {
  if (props.selected && props.selected.col >= 0 && props.selected.col < props.stand.cols) {
    return props.selected.col
  }
  return visualCols.value[0]?.colIndex ?? 0
}

const activeCol = ref<number>(initialCol())

watch(
  () => props.selected,
  (sel) => {
    if (sel && sel.col >= 0 && sel.col < props.stand.cols) {
      activeCol.value = sel.col
    }
  },
)

watch(
  () => [props.stand.id, props.stand.cols] as const,
  ([, cols]) => {
    if (cols <= 0) {
      activeCol.value = 0
      return
    }
    if (activeCol.value < 0 || activeCol.value >= cols) {
      activeCol.value = visualCols.value[0]?.colIndex ?? 0
    }
  },
)

const activeVisualPos = computed(() => {
  const idx = visualCols.value.findIndex((c) => c.colIndex === activeCol.value)
  return idx >= 0 ? idx : 0
})

const activeColLabel = computed(
  () => visualCols.value[activeVisualPos.value]?.label ?? String(activeCol.value + 1),
)

const activeGroup = computed(
  () =>
    colGroups.value.find((g) => g.colIndices.includes(activeCol.value))
    ?? colGroups.value[0]
    ?? null,
)

const activeGroupSummaryText = computed(() => {
  if (!activeGroup.value || !props.groupSummary) return ''
  return props.groupSummary(activeGroup.value)
})

const canPrevCol = computed(() => activeVisualPos.value > 0)
const canNextCol = computed(() => activeVisualPos.value < visualCols.value.length - 1)

function stepCol(delta: -1 | 1): void {
  const next = visualCols.value[activeVisualPos.value + delta]
  if (next) activeCol.value = next.colIndex
}

function selectGroup(group: StandColGroup): void {
  activeCol.value = group.firstColIndex
}

function onColSelect(event: Event): void {
  const val = Number((event.target as HTMLSelectElement).value)
  if (Number.isInteger(val) && val >= 0 && val < props.stand.cols) {
    activeCol.value = val
  }
}

function cellVisualOf(row: number, col: number): { state: StandCellVisualState; data: StandMapCellData | null; blocked: boolean } {
  const key = `${row},${col}`
  const blocked = blockedSet.value.has(key)
  const data = props.cells[key] ?? null
  if (blocked) {
    return { state: 'blocked', data, blocked: true }
  }
  if (!data) {
    return { state: 'empty', data: null, blocked: false }
  }
  return { state: data.state, data, blocked: false }
}

const overviewRows = computed(() => {
  const rows: Array<{
    vRow: number
    rowIndex: number
    rowLabel: string
    cells: Array<{
      key: string
      state: StandCellVisualState
      isSelected: boolean
      hasAlert: boolean
    }>
  }> = []

  for (let vRow = 0; vRow < props.stand.rows; vRow += 1) {
    const { row: rowIndex } = visualToLogical(vRow, 0, props.stand)
    const { rowLabel } = formatSeatCode(rowIndex, 0, props.stand)
    const rowCells: Array<{
      key: string
      state: StandCellVisualState
      isSelected: boolean
      hasAlert: boolean
    }> = []

    for (let vCol = 0; vCol < props.stand.cols; vCol += 1) {
      const { col } = visualToLogical(vRow, vCol, props.stand)
      const visual = cellVisualOf(rowIndex, col)
      const isSelected = props.selected?.row === rowIndex && props.selected?.col === col
      rowCells.push({
        key: `${rowIndex},${col}`,
        state: visual.state,
        isSelected,
        hasAlert: Boolean(visual.data?.alert),
      })
    }
    rows.push({ vRow, rowIndex, rowLabel, cells: rowCells })
  }
  return rows
})

const overviewAriaLabel = computed(() => {
  const base = `ผัง ${props.stand.name} ${props.stand.rows} แถว ${props.stand.cols} หลัก ${orientationText.value}`
  return props.summaryLabel ? `${base} · ${props.summaryLabel}` : base
})

const overviewGridStyle = computed(() => ({
  maxWidth: `min(100%, ${Math.max(220, props.stand.cols * 13 + 36)}px)`,
}))

const overviewMatrixStyle = computed(() => ({
  gridTemplateColumns: `minmax(16px, auto) repeat(${props.stand.cols}, minmax(0, 1fr))`,
  gap: props.stand.cols > 24 ? '2px' : '3px',
}))

const colRows = computed(() => {
  const col = activeCol.value
  const list: Array<{
    key: string
    row: number
    col: number
    seatCode: string
    blocked: boolean
    state: StandCellVisualState
    title: string
    statusText: string
    badge?: string
    alert: boolean
    isSelected: boolean
  }> = []

  for (let r = 0; r < props.stand.rows; r += 1) {
    const { code } = formatSeatCode(r, col, props.stand)
    const visual = cellVisualOf(r, col)
    const isSelected = props.selected?.row === r && props.selected?.col === col
    const title = visual.blocked
      ? props.blockedText
      : visual.data?.studentName || props.emptyText
    const statusText = visual.blocked
      ? props.blockedText
      : visual.data?.statusText || props.emptyText

    list.push({
      key: `${props.stand.id ?? 'stand'}-${r}-${col}`,
      row: r,
      col,
      seatCode: code,
      blocked: visual.blocked,
      state: visual.state,
      title,
      statusText,
      badge: visual.data?.badge,
      alert: Boolean(visual.data?.alert),
      isSelected,
    })
  }
  return list
})

const selectedRowSummary = computed(() => {
  if (!props.selected || props.selected.col !== activeCol.value) return ''
  const { code } = formatSeatCode(props.selected.row, props.selected.col, props.stand)
  return code
})
</script>

<template>
  <div class="min-w-0 space-y-4">
    <!-- ระดับที่ 1: ภาพรวมสถานะพอดีกรอบ (อ่านอย่างเดียว) -->
    <div v-if="stand.rows > 0 && stand.cols > 0" class="min-w-0 space-y-2">
      <div
        v-if="showDetailTrigger"
        class="flex flex-wrap items-center justify-between gap-2"
      >
        <p class="text-caption text-ink-2">{{ orientationText }}</p>
        <button
          type="button"
          data-open-stand-detail
          class="inline-flex min-h-[48px] items-center gap-1.5 rounded-control border border-line bg-surface px-3 text-sm font-semibold text-ink-1 transition-colors hover:bg-canvas"
          @click="emit('open-detail')"
        >
          <i class="bi bi-map" aria-hidden="true" />
          <span>{{ detailButtonLabel }}</span>
        </button>
      </div>
      <p v-else class="text-caption text-ink-2">{{ orientationText }}</p>

      <div
        class="mx-auto w-full pt-1"
        :style="overviewGridStyle"
        role="img"
        :aria-label="overviewAriaLabel"
        :data-testid="overviewTestId"
      >
        <div class="grid items-center" :style="overviewMatrixStyle">
          <template v-for="rowItem in overviewRows" :key="rowItem.vRow">
            <span class="pr-0.5 text-center font-mono text-[10px] leading-none text-ink-3">
              {{ rowItem.rowLabel }}
            </span>
            <i
              v-for="cell in rowItem.cells"
              :key="cell.key"
              aria-hidden="true"
              class="block aspect-square w-full rounded-[2px]"
              :class="[
                CELL_STYLE[cell.state],
                cell.hasAlert && cell.state !== 'unreachable' ? 'ring-1 ring-warn' : '',
                cell.isSelected ? 'z-10 ring-2 ring-brand ring-offset-1' : '',
              ]"
            />
          </template>

          <span aria-hidden="true" />
          <span
            v-for="tick in overviewTicks"
            :key="tick.vCol"
            aria-hidden="true"
            class="flex justify-center overflow-visible pt-1 font-mono text-[10px] leading-none whitespace-nowrap text-ink-3"
          >
            {{ tick.show ? tick.label : '' }}
          </span>
        </div>
      </div>

      <ul
        class="flex flex-wrap items-center justify-center gap-x-4 gap-y-1.5 pt-1 text-caption text-ink-2"
        aria-label="คำอธิบายสีบนผัง"
      >
        <li
          v-for="item in legend"
          :key="`${item.state}-${item.label}`"
          class="inline-flex items-center gap-1.5"
        >
          <span
            class="inline-block h-2.5 w-2.5 shrink-0 rounded-[2px]"
            :class="DOT_STYLE[item.state]"
            aria-hidden="true"
          />
          <span v-if="item.symbol" class="font-bold text-ink-1" aria-hidden="true">{{ item.symbol }}</span>
          <span>{{ item.label }}</span>
        </li>
      </ul>
    </div>

    <!-- ระดับที่ 2: เลือกช่วงหลัก + รายการที่นั่งรายหลัก (≥ 48px) -->
    <div v-if="stand.cols > 0" class="min-w-0 space-y-3 border-t border-line pt-3">
      <div v-if="colGroups.length > 1" class="flex flex-wrap gap-2" role="group" aria-label="เลือกช่วงหลัก">
        <button
          v-for="group in colGroups"
          :key="group.index"
          type="button"
          class="min-h-[48px] flex-1 basis-24 rounded-control border px-3 py-2 text-center text-sm font-semibold transition-colors"
          :class="
            activeGroup?.index === group.index
              ? 'border-brand bg-brand-tint text-brand'
              : 'border-line bg-surface text-ink-2 hover:bg-canvas hover:text-ink-1'
          "
          :aria-pressed="activeGroup?.index === group.index"
          @click="selectGroup(group)"
        >
          {{ group.label }}
        </button>
      </div>

      <div class="flex flex-wrap items-center justify-between gap-2 text-caption text-ink-2">
        <span class="font-semibold text-ink-1">
          {{ selectedRowSummary ? `เลือก ${selectedRowSummary} · หลัก ${activeColLabel}` : `หลัก ${activeColLabel}` }}
        </span>
        <span v-if="activeGroup && (activeGroupSummaryText || colGroups.length > 1)">
          หลัก {{ activeGroup.label }}{{ activeGroupSummaryText ? ` · ${activeGroupSummaryText}` : '' }}
        </span>
      </div>

      <div class="flex flex-wrap items-center gap-2">
        <button
          type="button"
          aria-label="หลักก่อนหน้า"
          :disabled="!canPrevCol"
          class="flex h-12 min-w-[48px] shrink-0 items-center justify-center rounded-control border border-line bg-surface px-3 text-ink-1 transition-colors hover:bg-canvas disabled:cursor-not-allowed disabled:opacity-40"
          @click="stepCol(-1)"
        >
          <i class="bi bi-chevron-left text-lg" aria-hidden="true" />
        </button>

        <select
          :value="activeCol"
          aria-label="เลือกหลัก"
          class="field min-h-[48px] min-w-[120px] flex-1 text-sm font-semibold"
          @change="onColSelect"
        >
          <option v-for="colItem in visualCols" :key="colItem.colIndex" :value="colItem.colIndex">
            หลัก {{ colItem.label }}
          </option>
        </select>

        <button
          type="button"
          aria-label="หลักถัดไป"
          :disabled="!canNextCol"
          class="flex h-12 min-w-[48px] shrink-0 items-center justify-center rounded-control border border-line bg-surface px-3 text-ink-1 transition-colors hover:bg-canvas disabled:cursor-not-allowed disabled:opacity-40"
          @click="stepCol(1)"
        >
          <i class="bi bi-chevron-right text-lg" aria-hidden="true" />
        </button>
      </div>

      <div class="divide-y divide-line overflow-hidden rounded-control border border-line bg-surface">
        <button
          v-for="rowItem in colRows"
          :key="rowItem.key"
          type="button"
          class="flex min-h-[48px] w-full items-center gap-3 px-3 py-2 text-left transition-colors"
          :class="rowItem.isSelected ? 'bg-brand-tint/60 text-brand' : 'hover:bg-canvas'"
          :aria-current="rowItem.isSelected ? 'true' : undefined"
          @click="emit('seat-click', { row: rowItem.row, col: rowItem.col })"
        >
          <span
            class="min-w-[48px] shrink-0 rounded-control px-2 py-1.5 text-center font-mono text-sm font-bold tabular-nums"
            :class="rowItem.isSelected ? 'bg-brand text-white' : 'bg-canvas text-ink-1'"
          >
            {{ rowItem.seatCode }}
          </span>

          <span class="min-w-0 flex-1">
            <span class="block truncate text-sm font-semibold text-ink-1">
              {{ rowItem.title }}
            </span>
            <span class="mt-0.5 flex flex-wrap items-center gap-1.5 text-caption text-ink-2">
              <span
                class="inline-flex items-center gap-1 rounded-full border px-2 py-0.5 text-[11px] font-semibold"
                :class="ROW_BADGE_STYLE[rowItem.state]"
              >
                <span v-if="rowItem.badge" aria-hidden="true">{{ rowItem.badge }}</span>
                <span>{{ rowItem.statusText }}</span>
              </span>
              <span v-if="rowItem.alert" class="font-semibold text-warn">! มีปัญหา</span>
            </span>
          </span>

          <i class="bi bi-chevron-right shrink-0 text-sm text-ink-3" aria-hidden="true" />
        </button>
      </div>
    </div>
  </div>
</template>
