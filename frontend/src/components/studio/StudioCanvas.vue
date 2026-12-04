<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { BRAND } from '@/constants/brand'
import type { CanvasCellEvent } from '@/components/studio/types'
import type { Grid, Region } from '@/lib/grid'
import { seatLabels, type Geometry, type LabelStyleSpec } from '@/lib/geometry'
import { drawBlockedSeats, drawGeometryOverlay, renderGridToCanvas } from '@/lib/renderer'
import {
  fitCamera,
  interpolateCamera,
  originOf,
  pointToCell,
  zoomAt,
  type Camera,
  type Viewport,
} from '@/lib/camera'

/**
 * 🖼 Canvas หลายชั้นของ Pixel Studio
 *
 * ชั้นล่าง → บน:
 *  1. backdrop — พื้นตารางหมากรุก + ภาพอ้างอิง (viewport canvas, DPR)
 *  2. pixel    — พิกเซล 1 px/ช่อง (bitmap สร้างใหม่เฉพาะ revision) แล้ว CSS transform ขยาย
 *  3. overlay  — กริด/ที่นั่ง/preview/selection/hover (viewport canvas, DPR) รับ pointer
 *
 * ⚡ pan/zoom ระหว่างทางขยับแค่ CSS transform ของ pixel layer — **ไม่ rebuild ImageData**
 *    ทุก pointer event ถูก coalesce ด้วย requestAnimationFrame
 */
const props = defineProps<{
  grid: Grid
  revision: number
  width: number
  height: number
  lookup: ReadonlyMap<number, string>
  geometry: Geometry
  labels: LabelStyleSpec
  blocked: ReadonlySet<string>
  showGrid: boolean
  distanceMode: boolean
  /** โหมดเลื่อนผัง (ไม่วาด) — สำหรับมือถือที่อยากเลื่อนดูผังโดยไม่เผลอวาด */
  panMode?: boolean
  reference: CanvasImageSource | null
  showReference: boolean
  referenceOpacity: number
  preview: number[] | null
  previewHex: string | null
  selection: Region | null
}>()

const emit = defineEmits<{
  'cell-down': [event: CanvasCellEvent]
  'cell-move': [event: CanvasCellEvent]
  'cell-up': [event: CanvasCellEvent]
  hover: [{ x: number; y: number; inside: boolean } | null]
}>()

const FIT_DURATION_MS = 240

const wrap = ref<HTMLDivElement | null>(null)
/** overlay canvas — ตัวรับ pointer/wheel */
const canvas = ref<HTMLCanvasElement | null>(null)
const backdropCanvas = ref<HTMLCanvasElement | null>(null)
const pixelCanvas = ref<HTMLCanvasElement | null>(null)

const cssW = ref(1)
const cssH = ref(1)
const cellSize = ref(8)
const panX = ref(0)
const panY = ref(0)
const viewInitialized = ref(false)
const userAdjusted = ref(false)
const spacePressed = ref(false)
const panning = ref(false)
/** กำลังลากเครื่องมือวาดอยู่ — parent จะ redraw เองผ่าน revision ⇒ ไม่ต้องวาดซ้ำที่ hover */
const painting = ref(false)

let lastPointer = { x: 0, y: 0 }
let resizeObserver: ResizeObserver | null = null

// ── dirty flags + rAF (แยก raster ออกจาก camera) ───────────────
let rafId: number | null = null
let rasterDirty = true
let backdropDirty = true
let overlayDirty = true
let cameraDirty = true
let fitAnim: { from: Camera; to: Camera; startedAt: number } | null = null

const viewport = computed<Viewport>(() => ({ width: cssW.value, height: cssH.value }))
const camera = computed<Camera>(() => ({
  cellSize: cellSize.value,
  panX: panX.value,
  panY: panY.value,
}))

const transform = computed(() => {
  const origin = originOf(camera.value, viewport.value, props.width, props.height)
  return { originX: origin.x, originY: origin.y, cellSize: cellSize.value }
})

function requestRender(): void {
  if (rafId !== null) return
  rafId = requestAnimationFrame(frame)
}

function markAllDirty(): void {
  rasterDirty = true
  backdropDirty = true
  overlayDirty = true
  cameraDirty = true
}

function cancelFit(): void {
  fitAnim = null
}

function applyCameraState(next: Camera): void {
  cellSize.value = next.cellSize
  panX.value = next.panX
  panY.value = next.panY
  cameraDirty = true
}

function frame(now: number): void {
  rafId = null

  if (fitAnim) {
    const progress = (now - fitAnim.startedAt) / FIT_DURATION_MS
    if (progress >= 1) {
      applyCameraState(fitAnim.to)
      fitAnim = null
    } else {
      applyCameraState(
        interpolateCamera(
          fitAnim.from,
          fitAnim.to,
          progress,
          viewport.value,
          props.width,
          props.height,
        ),
      )
    }
  }

  if (cameraDirty) {
    applyPixelTransform()
    backdropDirty = true
    overlayDirty = true
    cameraDirty = false
  }

  if (rasterDirty) {
    rebuildPixelLayer()
    rasterDirty = false
  }

  if (backdropDirty) {
    drawBackdrop()
    backdropDirty = false
  }

  if (overlayDirty) {
    drawOverlay()
    overlayDirty = false
  }

  if (fitAnim) requestRender()
}

// ── pixel layer (1 px/ช่อง + CSS transform) ─────────────────────
function applyPixelTransform(): void {
  const el = pixelCanvas.value
  if (!el) return
  const t = transform.value
  el.style.width = `${Math.max(0, props.width)}px`
  el.style.height = `${Math.max(0, props.height)}px`
  el.style.transform = `translate3d(${t.originX}px, ${t.originY}px, 0) scale(${t.cellSize})`
  // filter ถูก scale ตาม transform ⇒ แปลง blur ให้ได้ผลลัพธ์ระดับ viewport เท่าเดิม
  el.style.filter = props.distanceMode
    ? `blur(${Math.max(0.18, 0.6 / Math.max(t.cellSize, 0.01))}px)`
    : ''
}

function rebuildPixelLayer(): void {
  const el = pixelCanvas.value
  if (!el) return
  renderGridToCanvas(el, props.grid, props.width, props.height, props.lookup)
  applyPixelTransform()
}

// ── backdrop: checker + reference ───────────────────────────────
let checkerPattern: CanvasPattern | null = null
let checkerForCtx: CanvasRenderingContext2D | null = null

function getChecker(ctx: CanvasRenderingContext2D): CanvasPattern | null {
  if (checkerForCtx === ctx && checkerPattern) return checkerPattern
  const tile = document.createElement('canvas')
  tile.width = 16
  tile.height = 16
  const tctx = tile.getContext('2d')
  if (!tctx) return null
  tctx.fillStyle = '#FFFFFF'
  tctx.fillRect(0, 0, 16, 16)
  tctx.fillStyle = '#F1F2F4'
  tctx.fillRect(0, 0, 8, 8)
  tctx.fillRect(8, 8, 8, 8)
  checkerPattern = ctx.createPattern(tile, 'repeat')
  checkerForCtx = ctx
  return checkerPattern
}

function drawBackdrop(): void {
  const c = backdropCanvas.value
  if (!c) return
  const ctx = c.getContext('2d')
  if (!ctx) return
  const dpr = window.devicePixelRatio || 1
  ctx.setTransform(dpr, 0, 0, dpr, 0, 0)
  ctx.clearRect(0, 0, cssW.value, cssH.value)
  if (props.width <= 0 || props.height <= 0) return

  const t = transform.value
  const gw = props.width * t.cellSize
  const gh = props.height * t.cellSize

  const checker = getChecker(ctx)
  if (checker) {
    ctx.fillStyle = checker
    ctx.fillRect(t.originX, t.originY, gw, gh)
  } else {
    ctx.fillStyle = '#FFFFFF'
    ctx.fillRect(t.originX, t.originY, gw, gh)
  }

  if (props.showReference && props.reference) {
    ctx.save()
    ctx.globalAlpha = props.referenceOpacity
    ctx.imageSmoothingEnabled = true
    ctx.imageSmoothingQuality = 'high'
    ctx.drawImage(props.reference, t.originX, t.originY, gw, gh)
    ctx.restore()
  }
}

// ── overlay: grid / labels / blocked / preview / selection / hover ──
function drawOverlay(): void {
  const c = canvas.value
  if (!c) return
  const ctx = c.getContext('2d')
  if (!ctx) return
  const dpr = window.devicePixelRatio || 1
  ctx.setTransform(dpr, 0, 0, dpr, 0, 0)
  ctx.clearRect(0, 0, cssW.value, cssH.value)
  if (props.distanceMode || props.width <= 0 || props.height <= 0) return

  const t = transform.value
  const gx = t.originX
  const gy = t.originY
  const gw = props.width * t.cellSize
  const gh = props.height * t.cellSize

  // กริด/ขอบที่นั่ง
  if (props.showGrid) {
    drawGeometryOverlay(ctx, t, props.geometry, {
      showSubGrid: t.cellSize >= 6,
      showSeatGrid: t.cellSize * props.geometry.subCols >= 8,
    })
    drawLabels(ctx, t)
  }

  // ช่องที่บล็อก
  drawBlockedSeats(ctx, t, props.geometry, props.blocked)

  // preview (เส้น/สี่เหลี่ยม/วงรี ระหว่างลาก)
  if (props.preview && props.preview.length > 0 && props.previewHex) {
    ctx.save()
    ctx.globalAlpha = 0.55
    ctx.fillStyle = props.previewHex
    for (const index of props.preview) {
      const x = index % props.width
      const y = (index - x) / props.width
      ctx.fillRect(
        gx + x * t.cellSize,
        gy + y * t.cellSize,
        Math.ceil(t.cellSize),
        Math.ceil(t.cellSize),
      )
    }
    ctx.restore()
  }

  // selection (marquee)
  if (props.selection) {
    const s = props.selection
    const sx = gx + s.x * t.cellSize
    const sy = gy + s.y * t.cellSize
    const sw = Math.max(1, s.w * t.cellSize)
    const sh = Math.max(1, s.h * t.cellSize)
    ctx.save()
    ctx.fillStyle = 'rgba(185,28,28,.08)'
    ctx.fillRect(sx, sy, sw, sh)
    ctx.strokeStyle = BRAND
    ctx.lineWidth = 1.5
    ctx.setLineDash([4, 3])
    ctx.strokeRect(Math.round(sx) + 0.5, Math.round(sy) + 0.5, sw, sh)
    ctx.restore()
  }

  // hover
  if (hoverCell.value.inside) {
    ctx.strokeStyle = BRAND
    ctx.lineWidth = 1.5
    ctx.strokeRect(
      Math.round(gx + hoverCell.value.x * t.cellSize) + 0.5,
      Math.round(gy + hoverCell.value.y * t.cellSize) + 0.5,
      Math.ceil(t.cellSize),
      Math.ceil(t.cellSize),
    )
  }

  // ขอบกริด
  ctx.strokeStyle = 'rgba(31,35,40,.55)'
  ctx.lineWidth = 1
  ctx.strokeRect(Math.round(gx) + 0.5, Math.round(gy) + 0.5, Math.round(gw), Math.round(gh))
}

function drawLabels(
  ctx: CanvasRenderingContext2D,
  t: { originX: number; originY: number; cellSize: number },
) {
  const g = props.geometry
  const seatW = g.subCols * t.cellSize
  const seatH = g.subRows * t.cellSize
  const gx = t.originX
  const gy = t.originY
  ctx.save()
  ctx.font = '11px "Noto Sans Thai", Tahoma, sans-serif'
  ctx.fillStyle = '#5F6368'
  ctx.textBaseline = 'middle'
  if (seatH >= 18) {
    ctx.textAlign = 'right'
    for (let v = 0; v < g.rows; v += 1) {
      const seatRow = g.rowDirection === 'bottom_to_top' ? g.rows - 1 - v : v
      const label = seatLabels(seatRow, 0, props.labels).row
      ctx.fillText(label, gx - 6, gy + v * seatH + seatH / 2)
    }
  }
  if (seatW >= 18) {
    ctx.textAlign = 'center'
    ctx.textBaseline = 'bottom'
    for (let v = 0; v < g.cols; v += 1) {
      const seatCol = g.colDirection === 'left_to_right' ? v : g.cols - 1 - v
      const label = seatLabels(0, seatCol, props.labels).col
      ctx.fillText(label, gx + v * seatW + seatW / 2, gy - 4)
    }
  }
  ctx.restore()
}

// ── camera controls ─────────────────────────────────────────────
function prefersReducedMotion(): boolean {
  if (typeof window === 'undefined' || typeof window.matchMedia !== 'function') return false
  return window.matchMedia('(prefers-reduced-motion: reduce)').matches
}

function fit(animate = true): void {
  if (props.width <= 0 || props.height <= 0 || cssW.value < 2 || cssH.value < 2) return
  const target = fitCamera(viewport.value, props.width, props.height)
  userAdjusted.value = false
  viewInitialized.value = true
  fitAnim = null
  if (animate && !prefersReducedMotion()) {
    fitAnim = { from: camera.value, to: target, startedAt: performance.now() }
    requestRender()
    return
  }
  applyCameraState(target)
  requestRender()
}

function zoomBy(factor: number): void {
  if (props.width <= 0 || props.height <= 0) return
  cancelFit()
  applyCameraState(
    zoomAt(
      camera.value,
      factor,
      cssW.value / 2,
      cssH.value / 2,
      viewport.value,
      props.width,
      props.height,
    ),
  )
  userAdjusted.value = true
  requestRender()
}

// ── resize ──────────────────────────────────────────────────────
function resize(): void {
  const el = wrap.value
  if (!el) return
  const rect = el.getBoundingClientRect()
  if (rect.width < 2 || rect.height < 2) return
  cssW.value = rect.width
  cssH.value = rect.height
  const dpr = window.devicePixelRatio || 1
  for (const c of [backdropCanvas.value, canvas.value]) {
    if (!c) continue
    c.width = Math.round(rect.width * dpr)
    c.height = Math.round(rect.height * dpr)
    c.style.width = `${rect.width}px`
    c.style.height = `${rect.height}px`
  }
  // context ถูก reset หลังเปลี่ยนขนาด — pattern cache ต้องล้าง
  checkerPattern = null
  checkerForCtx = null
  if (!viewInitialized.value) fit(false)
  else markAllDirty()
  requestRender()
}

// ── pointer ─────────────────────────────────────────────────────
const hoverCell = ref({ x: -1, y: -1, inside: false })

function toCell(event: PointerEvent): CanvasCellEvent {
  const c = canvas.value
  if (!c) return { x: -1, y: -1, gx: -1, gy: -1, inside: false, altKey: event.altKey, shiftKey: event.shiftKey }
  const rect = c.getBoundingClientRect()
  const x = event.clientX - rect.left
  const y = event.clientY - rect.top
  const t = transform.value
  const cell = pointToCell(x, y, t, props.width, props.height)
  // พิกัดต่อเนื่อง (float) — ให้ parent clip เส้นที่ขอบกรอบได้แบบไม่ต่อเส้นข้ามผัง
  const gx = (x - t.originX) / t.cellSize
  const gy = (y - t.originY) / t.cellSize
  return {
    x: cell.col,
    y: cell.row,
    gx,
    gy,
    inside: cell.inside,
    altKey: event.altKey,
    shiftKey: event.shiftKey,
  }
}

function updateHover(event: PointerEvent) {
  const cell = toCell(event)
  hoverCell.value = { x: cell.x, y: cell.y, inside: cell.inside }
  emit('hover', cell.inside ? { x: cell.x, y: cell.y, inside: true } : null)
  if (!panning.value && !painting.value) {
    overlayDirty = true
    requestRender()
  }
}

function onPointerDown(event: PointerEvent) {
  cancelFit()
  if (props.panMode || event.button === 1 || spacePressed.value) {
    panning.value = true
    lastPointer = { x: event.clientX, y: event.clientY }
    canvas.value?.setPointerCapture(event.pointerId)
    event.preventDefault()
    return
  }
  if (event.button !== 0) return
  painting.value = true
  canvas.value?.setPointerCapture(event.pointerId)
  emit('cell-down', toCell(event))
  event.preventDefault()
}

function onPointerMove(event: PointerEvent) {
  if (panning.value) {
    panX.value += event.clientX - lastPointer.x
    panY.value += event.clientY - lastPointer.y
    lastPointer = { x: event.clientX, y: event.clientY }
    userAdjusted.value = true
    cameraDirty = true
    requestRender()
    return
  }
  updateHover(event)
  if (event.buttons & 1) emit('cell-move', toCell(event))
}

function onPointerUp(event: PointerEvent) {
  if (panning.value) {
    panning.value = false
    return
  }
  painting.value = false
  emit('cell-up', toCell(event))
  requestRender()
}

function onPointerLeave(event: PointerEvent) {
  if (panning.value) return
  // touch/pen ถูกจับด้วย pointer capture — ปล่อยให้ pointerup/cancel จบ stroke
  // (ถ้าจบตอน leave จะทำให้ลากออกนอกกรอบแล้วกลับเข้ามาไม่ได้)
  if (event.pointerType !== 'mouse') return
  painting.value = false
  hoverCell.value = { x: -1, y: -1, inside: false }
  emit('hover', null)
  if (event.buttons & 1) emit('cell-up', toCell(event))
  overlayDirty = true
  requestRender()
}

function onWheel(event: WheelEvent) {
  if (!(event.ctrlKey || event.metaKey)) return
  event.preventDefault()
  if (props.width <= 0 || props.height <= 0) return
  const c = canvas.value
  if (!c) return
  const rect = c.getBoundingClientRect()
  const mx = event.clientX - rect.left
  const my = event.clientY - rect.top
  const factor = event.deltaY < 0 ? 1.15 : 1 / 1.15
  cancelFit()
  applyCameraState(
    zoomAt(camera.value, factor, mx, my, viewport.value, props.width, props.height),
  )
  userAdjusted.value = true
  requestRender()
}

defineExpose({ fit, zoomBy })

// ── space-to-pan ────────────────────────────────────────────────
function isTypingTarget(target: EventTarget | null): boolean {
  const el = target as HTMLElement | null
  if (!el) return false
  const tag = el.tagName
  return tag === 'INPUT' || tag === 'TEXTAREA' || tag === 'SELECT' || el.isContentEditable
}

function onKeyDown(event: KeyboardEvent) {
  if (event.code === 'Space' && !isTypingTarget(event.target)) {
    spacePressed.value = true
    event.preventDefault()
  }
}

function onKeyUp(event: KeyboardEvent) {
  if (event.code === 'Space') spacePressed.value = false
}

watch(
  () => [props.revision, props.grid, props.lookup, props.width, props.height],
  () => {
    rasterDirty = true
    overlayDirty = true
    requestRender()
  },
)

watch(
  () => [
    props.showGrid,
    props.distanceMode,
    props.showReference,
    props.referenceOpacity,
    props.reference,
    props.preview,
    props.previewHex,
    props.blocked,
    props.selection,
  ],
  () => {
    cameraDirty = true
    backdropDirty = true
    overlayDirty = true
    requestRender()
  },
)

watch(
  () => [props.width, props.height],
  () => {
    if (!userAdjusted.value) fit(false)
    else {
      markAllDirty()
      requestRender()
    }
  },
)

onMounted(() => {
  window.addEventListener('keydown', onKeyDown)
  window.addEventListener('keyup', onKeyUp)
  resizeObserver = new ResizeObserver(resize)
  if (wrap.value) resizeObserver.observe(wrap.value)
  resize()
})

onBeforeUnmount(() => {
  window.removeEventListener('keydown', onKeyDown)
  window.removeEventListener('keyup', onKeyUp)
  resizeObserver?.disconnect()
  if (rafId !== null) cancelAnimationFrame(rafId)
  rafId = null
})
</script>

<template>
  <div
    ref="wrap"
    class="relative h-full min-h-[320px] w-full overflow-hidden bg-canvas"
    :class="spacePressed || panMode ? 'cursor-grab' : 'cursor-crosshair'"
  >
    <!-- 1) backdrop: checker + reference -->
    <canvas
      ref="backdropCanvas"
      class="pointer-events-none absolute left-0 top-0"
      aria-hidden="true"
    />
    <!-- 2) pixel layer: bitmap 1px/ช่อง + CSS transform (ไม่ rebuild ตอน pan/zoom) -->
    <canvas
      ref="pixelCanvas"
      class="pointer-events-none absolute left-0 top-0 origin-top-left"
      style="image-rendering: pixelated; will-change: transform"
      aria-hidden="true"
    />
    <!-- 3) overlay: กริด/preview/selection/hover + รับ pointer -->
    <canvas
      ref="canvas"
      class="absolute left-0 top-0 touch-none"
      @pointerdown="onPointerDown"
      @pointermove="onPointerMove"
      @pointerup="onPointerUp"
      @pointerleave="onPointerLeave"
      @wheel="onWheel"
    />
    <div class="pointer-events-none absolute bottom-2 left-2 rounded bg-surface/90 px-2 py-1 text-[11px] text-ink-2">
      {{ Math.round(cellSize * 10) / 10 }} px/ช่อง
      <span v-if="spacePressed || panMode"> · ลากเพื่อเลื่อน</span>
    </div>
  </div>
</template>
