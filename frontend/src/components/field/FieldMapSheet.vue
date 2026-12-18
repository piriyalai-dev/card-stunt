<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import PixelSheet from '@/components/pixel/PixelSheet.vue'
import PixelIcon from '@/components/pixel/PixelIcon.vue'
import FieldMiniMap from '@/components/field/FieldMiniMap.vue'
import type { FieldMapLayer } from '@/components/field/FieldMiniMap.vue'
import {
  buildVisualCols,
  describeStandOrientation,
  formatSeatCode,
} from '@/lib/standMap'
import type { FieldSeatMap, StandOut } from '@/types/domain'
import type { EventReadiness } from '@/types/presence'
import type { StaffIssue } from '@/services/field'

const props = withDefaults(
  defineProps<{
    modelValue: boolean
    stands: StandOut[]
    seatMap: FieldSeatMap | null
    readiness?: EventReadiness | null
    issues?: StaffIssue[]
    initialLayer?: FieldMapLayer
    selected?: { standId: number; row: number; col: number } | null
    title?: string
    countable?: boolean
  }>(),
  { readiness: null, issues: () => [], initialLayer: 'ready', selected: null, title: 'ผังแสตน', countable: true },
)

const emit = defineEmits<{
  'update:modelValue': [value: boolean]
  'seat-click': [seat: { standId: number; row: number; col: number; code: string }]
}>()

const layer = ref<FieldMapLayer>(props.initialLayer)
const standId = ref<number | null>(props.selected?.standId ?? props.stands[0]?.id ?? null)
const activeVCol = ref(0)
const selectedSeat = ref(props.selected)

watch(
  () => props.modelValue,
  (open) => {
    if (!open) return
    layer.value = props.initialLayer
    selectedSeat.value = props.selected
    standId.value = props.selected?.standId ?? props.stands[0]?.id ?? null
    const stand = props.stands.find((s) => s.id === standId.value) ?? props.stands[0]
    if (stand && props.selected) {
      const vc = stand.col_direction === 'left_to_right'
        ? props.selected.col
        : stand.cols - 1 - props.selected.col
      activeVCol.value = Math.max(0, Math.min(stand.cols - 1, vc))
    } else {
      activeVCol.value = 0
    }
  },
)

const stand = computed(() => props.stands.find((s) => s.id === standId.value) ?? props.stands[0] ?? null)
const visualCols = computed(() => (stand.value ? buildVisualCols(stand.value) : []))
const activeColItem = computed(() => visualCols.value[activeVCol.value] ?? visualCols.value[0] ?? null)

const seatByKey = computed(() => {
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
const readinessByKey = computed(() => {
  const map = new Map<string, string>()
  for (const s of props.readiness?.stands ?? []) {
    for (const seat of s.seats ?? []) map.set(`${s.id}:${seat.row_index}:${seat.col_index}`, seat.state)
  }
  return map
})
const issueCountByKey = computed(() => {
  const map = new Map<string, number>()
  for (const issue of props.issues ?? []) {
    if (!issue.seat || (issue.status !== 'waiting' && issue.status !== 'claimed')) continue
    const key = `${issue.seat.stand_id}:${issue.seat.row}:${issue.seat.col}`
    map.set(key, (map.get(key) ?? 0) + 1)
  }
  return map
})

const CONNECTION_LABEL: Record<string, string> = {
  healthy: 'เชื่อมต่อ',
  degraded: 'เชื่อมต่อไม่เสถียร',
  unreachable: 'ติดต่อไม่ได้',
  unknown: 'ไม่ทราบ',
  empty: 'ว่าง',
  blocked: 'ช่องปิด',
}

function statusFor(row: number, col: number): string {
  if (!stand.value) return ''
  const key = `${stand.value.id}:${row}:${col}`
  const blocked = stand.value.blocked_seats?.some((b) => b.row === row && b.col === col)
  if (blocked) return 'ช่องปิด'
  const data = seatByKey.value.get(key)
  if (layer.value === 'connection') {
    const state = readinessByKey.value.get(key)
    return state ? (CONNECTION_LABEL[state] ?? 'ไม่ทราบ') : 'ไม่มีข้อมูล'
  }
  if (layer.value === 'issues') return data?.hasIssue ? 'ขอช่วย' : 'ไม่มีเรื่อง'
  if (!data) return 'ไม่มีข้อมูล'
  if (!data.required) return 'ว่าง'
  if (data.exception) return 'ยกเว้น'
  return data.ready ? 'ยืนยันแล้ว' : 'ยังไม่ยืนยัน'
}

const rows = computed(() => {
  if (!stand.value || !activeColItem.value) return []
  const out: Array<{
    key: string
    row: number
    col: number
    code: string
    status: string
    issueCount: number
    blocked: boolean
    highlight: boolean
  }> = []
  for (let row = 0; row < stand.value.rows; row += 1) {
    const col = activeColItem.value.colIndex
    const { code } = formatSeatCode(row, col, stand.value)
    const key = `${stand.value.id}:${row}:${col}`
    out.push({
      key,
      row,
      col,
      code,
      status: statusFor(row, col),
      issueCount: issueCountByKey.value.get(key) ?? 0,
      blocked: !!stand.value.blocked_seats?.some((b) => b.row === row && b.col === col),
      highlight: selectedSeat.value?.standId === stand.value.id && selectedSeat.value.row === row && selectedSeat.value.col === col,
    })
  }
  return out
})

function stepCol(delta: -1 | 1): void {
  const next = activeVCol.value + delta
  if (next < 0 || next >= visualCols.value.length) return
  activeVCol.value = next
}

function onColChange(event: Event): void {
  activeVCol.value = Number((event.target as HTMLSelectElement).value)
}

function pickSeat(entry: { row: number; col: number; code: string }): void {
  if (!stand.value) return
  selectedSeat.value = { standId: stand.value.id, row: entry.row, col: entry.col }
  emit('seat-click', { standId: stand.value.id, row: entry.row, col: entry.col, code: entry.code })
}

const LAYERS: Array<{ key: FieldMapLayer; label: string }> = [
  { key: 'ready', label: 'ความพร้อม' },
  { key: 'connection', label: 'เชื่อมต่อ' },
  { key: 'issues', label: 'ขอช่วย' },
]
</script>

<template>
  <PixelSheet
    :model-value="props.modelValue"
    :title="props.title"
    @update:model-value="emit('update:modelValue', $event)"
  >
    <div class="pixel-ref map-sheet">
      <div v-if="props.stands.length > 1" class="row mb">
        <select v-model.number="standId" aria-label="เลือกแสตน">
          <option v-for="s in props.stands" :key="s.id" :value="s.id">{{ s.name }}</option>
        </select>
      </div>

      <div class="tabs" role="tablist" aria-label="ชั้นข้อมูลผัง">
        <button
          v-for="opt in LAYERS"
          :key="opt.key"
          type="button"
          role="tab"
          :aria-selected="layer === opt.key"
          :class="{ selected: layer === opt.key }"
          @click="layer = opt.key"
        >
          {{ opt.label }}
        </button>
      </div>

      <FieldMiniMap
        :stands="stand ? [stand] : []"
        :seat-map="props.seatMap"
        :readiness="props.readiness"
        :layer="layer"
        :selected="selectedSeat"
        :countable="props.countable"
      />
      <div v-if="layer === 'connection' && !props.readiness" class="note">
        ยังไม่มีข้อมูลการเชื่อมต่อสำหรับรอบนี้
      </div>

      <div class="legend" v-if="layer === 'ready'">
        <span><i style="background: #9ecdbd"></i>พร้อม</span>
        <span><i style="background: #dce1e8"></i>ยังไม่ยืนยัน</span>
        <span><i style="background: #eb922b"></i>ขอช่วย</span>
      </div>
      <div class="legend" v-else-if="layer === 'connection'">
        <span><i style="background: #9ecdbd"></i>เชื่อมต่อ</span>
        <span><i style="background: #dce1e8"></i>ติดต่อไม่ได้ / ไม่ทราบ</span>
        <span><i style="background: #eb922b"></i>ไม่เสถียร</span>
      </div>
      <div class="legend" v-else>
        <span><i style="background: #eb922b"></i>ขอช่วย</span>
        <span><i style="background: #dce1e8"></i>ไม่มีเรื่อง</span>
      </div>

      <small class="mt" style="display: block">{{ stand ? describeStandOrientation(stand) : '' }}</small>

      <div v-if="stand" class="between mt">
        <button
          type="button"
          class="icon"
          aria-label="หลักก่อนหน้า"
          :disabled="activeVCol <= 0"
          @click="stepCol(-1)"
        >
          <PixelIcon name="left" />
        </button>
        <select :value="activeVCol" aria-label="เลือกหลัก" @change="onColChange">
          <option v-for="(col, idx) in visualCols" :key="col.vCol" :value="idx">
            หลัก {{ col.label }}
          </option>
        </select>
        <button
          type="button"
          class="icon"
          aria-label="หลักถัดไป"
          :disabled="activeVCol >= visualCols.length - 1"
          @click="stepCol(1)"
        >
          <PixelIcon name="right" />
        </button>
      </div>

      <div class="fieldList">
        <button
          v-for="entry in rows"
          :key="entry.key"
          type="button"
          class="item"
          :class="{ highlight: entry.highlight }"
          :disabled="entry.blocked"
          @click="pickSeat(entry)"
        >
          <b>{{ entry.code }}</b>
          <span class="grow small">{{ entry.status }}</span>
          <span v-if="entry.issueCount > 0" class="pill warn">! {{ entry.issueCount }}</span>
          <span class="chev"><PixelIcon name="right" /></span>
        </button>
      </div>
    </div>
  </PixelSheet>
</template>

<style scoped>
.map-sheet {
  padding: 6px 0 16px;
}
.map-sheet .miniMap {
  margin-inline: auto;
  max-width: 456px;
}
.map-sheet .legend {
  justify-content: center;
}
</style>
