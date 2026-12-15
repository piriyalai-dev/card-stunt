<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { seatLabels } from '@/lib/geometry'
import type { ColDirection, LabelStyle, RowDirection } from '@/types/domain'

/**
 * 🪑 แผนผังแสตนแบบคลิก/ลากมาร์กช่องบันได
 *
 * วาดด้วย `<canvas>` ไม่ใช่ `v-for` ปุ่มทีละที่นั่ง — แสตน 50×80 = 4,000 ที่นั่ง
 * ถ้าทำเป็น DOM node จะเลื่อนวนและกินแรมบนแท็บเล็ตที่ใช้หน้างาน
 *
 * 🧭 **แสดงใน Audience View:** แถว/คอลัมน์ถูกพลิกตาม `row_direction`/`col_direction`
 *   ⇒ เปลี่ยนทิศทางแล้วเห็นป้ายสลับที่ทันที (design §8.4 "กันภาพกลับด้านตั้งแต่ตั้งค่า")
 *   แต่ `blocked` ที่ emit ออกไปเป็นพิกัด **logical** (ตรงกับ backend) เสมอ
 */
const props = withDefaults(
  defineProps<{
    rows: number
    cols: number
    rowDirection: RowDirection
    colDirection: ColDirection
    rowLabelStyle: LabelStyle
    colLabelStyle: LabelStyle
    rowPrefix: string
    colPrefix: string
    blocked: Array<{ row: number; col: number }>
    disabled?: boolean
    /** เลื่อนผัง (ไม่มาร์ก) — สำหรับมือถือที่อยากเลื่อนดูผังโดยไม่เผลอมาร์กช่อง */
    panMode?: boolean
    /** สถานะต่อช่อง key `"row,col"` (logical seat coords) — readiness overlay */
    statuses?: Record<string, string>
    /** สีของสถานะ (และ blocked) — canvas ใช้ค่า hex จาก constants ของหน้า */
    statusColors?: Record<string, string>
    /** cue delivery ต่อช่อง key `"row,col"` — วาดจุดมุมขวาบน */
    cueStates?: Record<string, string>
    cueColors?: Record<string, string>
    selected?: { row: number; col: number } | null
    /** แสดงผลอย่างเดียว (ไม่ dim ทั้งผังเหมือน disabled) */
    readonly?: boolean
    /** แตะช่องเพื่อ emit seat-click โดยไม่มาร์ก blocked */
    inspect?: boolean
    inspectLabel?: string
    hint?: string
    seatSize?: number
    expandViewport?: boolean
    fitViewport?: boolean
    seatMarks?: Record<string, string>
  }>(),
  { disabled: false, panMode: false, readonly: false, inspect: false, seatSize: 16, expandViewport: false },
)

const emit = defineEmits<{
  'update:blocked': [value: Array<{ row: number; col: number }>]
  'seat-click': [seat: { row: number; col: number }]
}>()

const GUTTER_L = 46
const GUTTER_T = 26
const PAD = 6
const FONT = '10px "Noto Sans Thai", Tahoma, sans-serif'

const canvas = ref<HTMLCanvasElement | null>(null)
const viewport = ref<HTMLElement | null>(null)
const viewportSize = ref<{ width: number; height: number } | null>(null)
const cellSize = computed(() => {
  const size = viewportSize.value
  if (!props.fitViewport || !size) return props.seatSize
  const fit = Math.min(
    (size.width - GUTTER_L - PAD * 2) / props.cols,
    (size.height - GUTTER_T - PAD * 2) / props.rows,
  )
  return Math.max(2, Math.min(72, Math.floor(fit)))
})
defineExpose({ cellSize })

watch([viewport, () => props.fitViewport], ([element, fit], _, onCleanup) => {
  viewportSize.value = null
  if (!element || !fit) return
  const observer = new ResizeObserver(([entry]) => {
    if (entry) viewportSize.value = entry.contentRect
  })
  observer.observe(element)
  onCleanup(() => observer.disconnect())
}, { flush: 'post' })
const hover = ref<{ seatRow: number; seatCol: number } | null>(null)
let painting: 'add' | 'remove' | null = null
let blockedSet = new Set<string>()

const cssWidth = computed(() => GUTTER_L + props.cols * cellSize.value + PAD * 2)
const cssHeight = computed(() => GUTTER_T + props.rows * cellSize.value + PAD * 2)

const labelSpec = computed(() => ({
  rowStyle: props.rowLabelStyle,
  colStyle: props.colLabelStyle,
  rowPrefix: props.rowPrefix,
  colPrefix: props.colPrefix,
}))

function visualToSeat(vRow: number, vCol: number): { seatRow: number; seatCol: number } {
  const seatRow = props.rowDirection === 'bottom_to_top' ? props.rows - 1 - vRow : vRow
  const seatCol = props.colDirection === 'left_to_right' ? vCol : props.cols - 1 - vCol
  return { seatRow, seatCol }
}

watch(
  () => props.blocked,
  (value) => {
    blockedSet = new Set(value.map((s) => `${s.row},${s.col}`))
    draw()
  },
  { deep: true, immediate: true },
)

watch(
  () => [
    cellSize.value,
    props.rows,
    props.cols,
    props.rowDirection,
    props.colDirection,
    props.rowLabelStyle,
    props.colLabelStyle,
    props.rowPrefix,
    props.colPrefix,
    hover.value,
  ],
  draw,
)

watch(
  () => [props.statuses, props.cueStates, props.statusColors, props.cueColors, props.selected, props.seatMarks],
  draw,
  { deep: true },
)

function draw() {
  const el = canvas.value
  if (!el) return
  const cell = cellSize.value
  const compact = cell < 8
  const inset = compact ? 0 : 1
  const width = cssWidth.value
  const height = cssHeight.value
  // Limit the backing store for mobile browsers while preserving CSS seat size.
  const dpr = Math.min(window.devicePixelRatio || 1, 4096 / width, 4096 / height)
  const pixelWidth = Math.max(1, Math.floor(width * dpr))
  const pixelHeight = Math.max(1, Math.floor(height * dpr))
  if (el.width !== pixelWidth) el.width = pixelWidth
  if (el.height !== pixelHeight) el.height = pixelHeight
  el.style.width = `${cssWidth.value}px`
  el.style.height = `${cssHeight.value}px`

  const ctx = el.getContext('2d')
  if (!ctx) return
  ctx.setTransform(pixelWidth / width, 0, 0, pixelHeight / height, 0, 0)
  ctx.clearRect(0, 0, cssWidth.value, cssHeight.value)

  // หัวคอลัมน์
  ctx.font = cell > 16 ? `12px "Noto Sans Thai", Tahoma, sans-serif` : FONT
  ctx.textAlign = 'center'
  ctx.textBaseline = 'middle'
  ctx.fillStyle = '#5F6368'
  for (let v = 0; v < props.cols; v += Math.max(1, Math.ceil(14 / cell))) {
    const { seatCol } = visualToSeat(0, v)
    const label = seatLabels(0, seatCol, labelSpec.value).col
    ctx.fillText(label, GUTTER_L + v * cell + cell / 2, GUTTER_T - 12)
  }
  // หัวแถว
  ctx.textAlign = 'right'
  for (let v = 0; v < props.rows; v += Math.max(1, Math.ceil(10 / cell))) {
    const { seatRow } = visualToSeat(v, 0)
    const label = seatLabels(seatRow, 0, labelSpec.value).row
    ctx.fillText(label, GUTTER_L - 6, GUTTER_T + v * cell + cell / 2)
  }

  for (let vRow = 0; vRow < props.rows; vRow += 1) {
    for (let vCol = 0; vCol < props.cols; vCol += 1) {
      const { seatRow, seatCol } = visualToSeat(vRow, vCol)
      const x = GUTTER_L + vCol * cell
      const y = GUTTER_T + vRow * cell
      const key = `${seatRow},${seatCol}`
      const isBlocked = blockedSet.has(key)
      const isHover =
        hover.value?.seatRow === seatRow && hover.value?.seatCol === seatCol
      const status = props.statuses?.[key]
      const isSelected =
        props.selected?.row === seatRow && props.selected?.col === seatCol

      if (isBlocked) {
        ctx.fillStyle = props.statusColors?.blocked ?? '#6B6F76'
        ctx.fillRect(x + inset, y + inset, cell - inset * 2, cell - inset * 2)
        if (compact) continue
        ctx.strokeStyle = 'rgba(255,255,255,.7)'
        ctx.lineWidth = 1
        ctx.beginPath()
        ctx.moveTo(x + 2, y + cell - 2)
        ctx.lineTo(x + cell - 2, y + 2)
        ctx.stroke()
      } else {
        ctx.fillStyle = (status && props.statusColors?.[status]) || '#FFFFFF'
        ctx.fillRect(x + inset, y + inset, cell - inset * 2, cell - inset * 2)
        const mark = props.seatMarks?.[key]
        if (mark && !compact) {
          ctx.save()
          ctx.font = `bold ${Math.min(21, Math.round(cell * 0.48))}px "Noto Sans Thai", Tahoma, sans-serif`
          ctx.textAlign = 'center'
          ctx.fillStyle = status === 'unknown' ? '#172334' : '#FFFFFF'
          ctx.fillText(mark, x + cell / 2, y + cell / 2, cell - 5)
          ctx.restore()
        }
        const cue = props.cueStates?.[key]
        if (!compact && cue && cue !== 'none') {
          ctx.fillStyle = props.cueColors?.[cue] ?? '#FFFFFF'
          ctx.beginPath()
          ctx.arc(x + cell - 4, y + 4, 2.5, 0, Math.PI * 2)
          ctx.fill()
        }
      }

      if (compact && !isSelected && !isHover) continue
      ctx.strokeStyle = isSelected ? '#2563EB' : isHover ? '#B91C1C' : '#E7E7EA'
      ctx.lineWidth = isSelected ? 3 : isHover ? 2 : 1
      const borderInset = compact ? 0 : 1.5
      ctx.strokeRect(x + borderInset, y + borderInset, cell - borderInset * 2, cell - borderInset * 2)
    }
  }
}

function cellAt(event: PointerEvent): { seatRow: number; seatCol: number } | null {
  const el = canvas.value
  if (!el) return null
  const rect = el.getBoundingClientRect()
  const x = event.clientX - rect.left
  const y = event.clientY - rect.top
  const vCol = Math.floor((x - GUTTER_L) / cellSize.value)
  const vRow = Math.floor((y - GUTTER_T) / cellSize.value)
  if (vRow < 0 || vCol < 0 || vRow >= props.rows || vCol >= props.cols) return null
  return visualToSeat(vRow, vCol)
}

function applyAt(seat: { seatRow: number; seatCol: number }) {
  if (!painting) return
  const key = `${seat.seatRow},${seat.seatCol}`
  const isBlocked = blockedSet.has(key)
  if (painting === 'add' && !isBlocked) {
    blockedSet.add(key)
    emitBlocked()
  } else if (painting === 'remove' && isBlocked) {
    blockedSet.delete(key)
    emitBlocked()
  }
}

function emitBlocked() {
  const list = Array.from(blockedSet).map((key) => {
    const [row, col] = key.split(',').map(Number)
    return { row: row!, col: col! }
  })
  emit('update:blocked', list)
  draw()
}

let tapSeat: { seatRow: number; seatCol: number } | null = null
let press: { x: number; y: number; seat: { seatRow: number; seatCol: number } } | null = null

function onPointerDown(event: PointerEvent) {
  if (props.inspect) {
    tapSeat = null
    const seat = cellAt(event)
    press = seat ? { x: event.clientX, y: event.clientY, seat } : null
    return
  }
  if (props.disabled || props.panMode || props.readonly) return
  const seat = cellAt(event)
  if (!seat) return
  const isBlocked = blockedSet.has(`${seat.seatRow},${seat.seatCol}`)
  painting = isBlocked ? 'remove' : 'add'
  canvas.value?.setPointerCapture(event.pointerId)
  hover.value = seat
  applyAt(seat)
  event.preventDefault()
}

function onPointerMove(event: PointerEvent) {
  const seat = cellAt(event)
  if (!seat) {
    hover.value = null
    return
  }
  if (hover.value?.seatRow !== seat.seatRow || hover.value.seatCol !== seat.seatCol) hover.value = seat
  if (painting) applyAt(seat)
}

function onPointerUp(event?: PointerEvent) {
  if (props.inspect) {
    const pending = press
    press = null
    tapSeat = pending && event && Math.hypot(event.clientX - pending.x, event.clientY - pending.y) <= 8
      ? pending.seat
      : null
    return
  }
  painting = null
}

function inspectTap() {
  // Open the dialog on click so the touch-generated click cannot hit its backdrop.
  const seat = tapSeat
  tapSeat = null
  if (seat) emit('seat-click', { row: seat.seatRow, col: seat.seatCol })
}

function onPointerCancel() {
  tapSeat = null
  press = null
  painting = null
  hover.value = null
}

function onPointerLeave() {
  press = null
  if (!painting) hover.value = null
}

onMounted(() => {
  window.addEventListener('pointerup', onPointerUp)
  window.addEventListener('pointercancel', onPointerCancel)
  draw()
})
onBeforeUnmount(() => {
  window.removeEventListener('pointerup', onPointerUp)
  window.removeEventListener('pointercancel', onPointerCancel)
})

const hoverLabel = computed(() =>
  hover.value ? seatLabels(hover.value.seatRow, hover.value.seatCol, labelSpec.value) : null,
)
const hoverBlocked = computed(() =>
  hover.value
    ? blockedSet.has(`${hover.value.seatRow},${hover.value.seatCol}`)
    : false,
)
</script>

<template>
  <div :class="{ 'flex min-h-0 flex-1 flex-col': expandViewport }">
    <div class="mb-2 shrink-0 flex flex-wrap items-center gap-3 text-caption text-ink-2">
      <span v-if="hoverLabel">
        ชี้ที่: <b class="text-ink-1">{{ hoverLabel.row }} · {{ hoverLabel.col }}</b>
        <span v-if="hoverBlocked || !seatMarks" :class="hoverBlocked ? 'text-danger' : 'text-ok-strong'">
          · {{ hoverBlocked ? 'ช่องถูกบล็อก' : 'ว่าง' }}
        </span>
      </span>
      <span v-else>{{ hint ?? (readonly ? 'แตะที่นั่งเพื่อดูรายละเอียด' : 'คลิก/ลากบนผังเพื่อมาร์กช่องบันไดหรือทางเดิน') }}</span>
      <span class="ml-auto text-ink-3">ช่องที่บล็อก {{ blocked.length }}</span>
    </div>

    <div
      ref="viewport"
      class="max-w-full overflow-auto rounded-control border border-line bg-surface p-1"
      :class="expandViewport ? 'min-h-0 flex-1 overscroll-contain' : seatMarks ? 'max-h-[60dvh]' : undefined"
      :tabindex="expandViewport ? 0 : undefined"
      :aria-label="expandViewport ? 'พื้นที่เลื่อนผังที่นั่ง' : undefined"
      :role="expandViewport ? 'region' : undefined"
    >
      <canvas
        ref="canvas"
        class="block select-none"
        :style="panMode || inspect ? { touchAction: 'pan-x pan-y' } : { touchAction: 'none' }"
        :class="disabled
          ? 'cursor-not-allowed opacity-60'
          : inspect
            ? 'cursor-pointer'
            : panMode
              ? 'cursor-grab'
              : readonly
                ? 'cursor-default'
                : 'cursor-crosshair'"
        :aria-label="inspect ? (inspectLabel ?? 'ผังตรวจความพร้อมนักเรียน') : undefined"
        :data-testid="inspect ? 'readiness-map' : undefined"
        @pointerdown="onPointerDown"
        @pointermove="onPointerMove"
        @pointerleave="onPointerLeave"
        @click="inspectTap"
      />
    </div>
  </div>
</template>
