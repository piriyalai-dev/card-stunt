<script setup lang="ts">
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { BRAND } from '@/constants/brand'
import { isWhitePlateColor } from '@/lib/color'
import type { CanvasCellEvent } from '@/components/studio/types'
import type { Grid, Region } from '@/lib/grid'
import { seatLabels, type Geometry, type LabelStyleSpec } from '@/lib/geometry'
import { drawBlockedSeats, drawGeometryOverlay, renderGridToCanvas } from '@/lib/renderer'
import { gridOverlayLevels } from '@/lib/gridStyle'
import {
  fitCamera,
  interpolateCamera,
  originOf,
  panBy,
  pinchCamera,
  pointToCell,
  stepInertia,
  zoomAt,
  type Camera,
  type Viewport,
} from '@/lib/camera'
import {
  GestureRecognizer,
  type GestureAction,
  type GesturePointerInput,
} from '@/lib/gestures'
import { LOUPE_SIZE, loupeLayout } from '@/lib/loupe'

/**
 * 🖼 Canvas หลายชั้นของ Pixel Studio
 *
 * ชั้นล่าง → บน:
 *  1. backdrop — พื้นตารางหมากรุก + ภาพอ้างอิง (viewport canvas, DPR)
 *  2. main     — พิกเซล 1 px/ช่อง (bitmap cache) + กริด/ที่นั่ง/preview/selection/hover
 *                วาดใน canvas เดียวกัน ⇒ ขอบภาพกับเส้นกริดตรงกันเป๊ะ
 *
 * ⚡ pan/zoom ไม่ rebuild ImageData — แค่ drawImage bitmap ที่ cache ไว้ + เส้นกริดใหม่
 *    ทุก pointer event ถูก coalesce ด้วย requestAnimationFrame
 */
const props = defineProps<{
  grid: Grid
  revision: number
  width: number
  height: number
  lookup: ReadonlyMap<number, string>
  /** id สี → รหัสสี (เช่น A7) สำหรับ loupe */
  colorCodes?: ReadonlyMap<number, string>
  geometry: Geometry
  labels: LabelStyleSpec
  blocked: ReadonlySet<string>
  showGrid: boolean
  distanceMode: boolean
  /** ใช้ปากกาวาดอย่างเดียว — นิ้ว/สองนิ้วมีหน้าที่เลื่อน/ซูมเท่านั้น */
  stylusOnly?: boolean
  reference: CanvasImageSource | null
  showReference: boolean
  referenceOpacity: number
  preview: number[] | null
  previewHex: string | null
  selection: Region | null
}>()

const whiteColors = computed(() => new Set([...props.lookup.entries()].filter(([, hex]) => isWhitePlateColor(hex)).map(([id]) => id)))
let whiteCellLine = ''

const emit = defineEmits<{
  'cell-down': [event: CanvasCellEvent]
  'cell-move': [event: CanvasCellEvent]
  'cell-up': [event: CanvasCellEvent]
  /** stroke ถูกยกเลิก (นิ้วที่ 2 ลงกลาง stroke / pointercancel) — parent ต้อง rollback */
  'cell-cancel': []
  /** ตรวจพบปากกาครั้งแรก — parent ใช้ชวนเปิด stylus-only */
  'pen-detected': []
  /** 2 นิ้วแตะ / 3 นิ้วแตะ */
  undo: []
  redo: []
  /** quick pinch — parent/เด็กเรียก fit เอง */
  fit: []
  /** long-press eyedropper ปล่อยนิ้ว — parent เก็บสี */
  'pick-color': [event: CanvasCellEvent]
  /** gesture เริ่ม/จบ — parent ใช้ fade HUD */
  'interaction-start': []
  'interaction-end': []
  hover: [{ x: number; y: number; inside: boolean } | null]
}>()

const FIT_DURATION_MS = 240

const wrap = ref<HTMLDivElement | null>(null)
/** overlay canvas — ตัวรับ pointer/wheel */
const canvas = ref<HTMLCanvasElement | null>(null)
const backdropCanvas = ref<HTMLCanvasElement | null>(null)
/** offscreen bitmap 1px/ช่อง — วาดลง overlay ด้วย transform เดียวกับเส้นกริด */
let pixelCanvas: HTMLCanvasElement | null = null

const cssW = ref(1)
const cssH = ref(1)
const cellSize = ref(8)
const panX = ref(0)
const panY = ref(0)
const viewInitialized = ref(false)
const userAdjusted = ref(false)
const spacePressed = ref(false)

// ── touch engine ────────────────────────────────────────────────
const recognizer = new GestureRecognizer()
let inertia: { vx: number; vy: number } | null = null
let inertiaLastTs = 0
let penEmitted = false
let modifiers = { altKey: false, shiftKey: false }

// ── loupe ───────────────────────────────────────────────────────
const loupeVisible = ref(false)
const loupeStyle = ref<{ left: string; top: string }>({ left: '0px', top: '0px' })
const loupeLabel = ref('')
const loupeCanvas = ref<HTMLCanvasElement | null>(null)
let loupeCell = { x: -1, y: -1, inside: false }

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

  // delayed touch stroke start / timers
  processActions(recognizer.tick(now))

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

  if (inertia) {
    const dt = inertiaLastTs > 0 ? Math.min(48, now - inertiaLastTs) : 16.667
    inertiaLastTs = now
    if (dt > 0) {
      const step = stepInertia(
        camera.value,
        inertia,
        dt,
        viewport.value,
        props.width,
        props.height,
      )
      applyCameraState(step.camera)
      if (step.stopped) {
        inertia = null
        inertiaLastTs = 0
      } else {
        inertia = step.velocity
      }
    }
  }

  if (cameraDirty) {
    backdropDirty = true
    overlayDirty = true
    cameraDirty = false
  }

  if (rasterDirty) {
    rebuildPixelLayer()
    rasterDirty = false
    overlayDirty = true
  }

  if (backdropDirty) {
    drawBackdrop()
    backdropDirty = false
  }

  if (overlayDirty) {
    drawOverlay()
    overlayDirty = false
  }

  const gestureState = recognizer.currentState
  const needsTick =
    gestureState === 'pending-stroke' ||
    gestureState === 'pending-pan' ||
    gestureState === 'drawing' ||
    gestureState === 'camera'
  if (fitAnim || inertia || needsTick) requestRender()
}

// ── pixel layer (offscreen bitmap 1px/ช่อง) ─────────────────────
function ensurePixelCanvas(): HTMLCanvasElement {
  if (!pixelCanvas) pixelCanvas = document.createElement('canvas')
  return pixelCanvas
}

function rebuildPixelLayer(): void {
  const el = ensurePixelCanvas()
  renderGridToCanvas(el, props.grid, props.width, props.height, props.lookup)
  if (loupeVisible.value) renderLoupe()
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
  if (props.width <= 0 || props.height <= 0) return

  const t = transform.value
  const gx = t.originX
  const gy = t.originY
  const gw = props.width * t.cellSize
  const gh = props.height * t.cellSize

  // ชั้นพิกเซล — cache bitmap 1px/ช่อง แล้ววาดด้วย transform เดียวกับเส้นกริด
  // (ไม่ rebuild ImageData ตอน pan/zoom แต่การวาดซ้ำทำให้ขอบตรงกันเป๊ะ)
  if (pixelCanvas) {
    ctx.save()
    ctx.imageSmoothingEnabled = false
    if (props.distanceMode) {
      ctx.filter = `blur(${Math.max(0.6, t.cellSize * 0.18)}px)`
    }
    ctx.drawImage(pixelCanvas, gx, gy, gw, gh)
    ctx.filter = 'none'
    ctx.restore()
  }
  if (props.distanceMode) return

  if (whiteColors.value.size && whiteCellLine) {
    const size = t.cellSize
    const line = Math.min(1, size / 4)
    const firstCol = Math.max(0, Math.floor(-gx / size))
    const lastCol = Math.min(props.width, Math.ceil((cssW.value - gx) / size))
    const firstRow = Math.max(0, Math.floor(-gy / size))
    const lastRow = Math.min(props.height, Math.ceil((cssH.value - gy) / size))
    ctx.strokeStyle = whiteCellLine
    ctx.lineWidth = line
    ctx.beginPath()
    for (let y = firstRow; y < lastRow; y += 1) {
      for (let x = firstCol; x < lastCol; x += 1) {
        if (whiteColors.value.has(props.grid[y * props.width + x]!)) {
          ctx.rect(gx + x * size + line / 2, gy + y * size + line / 2, size - line, size - line)
        }
      }
    }
    ctx.stroke()
  }

  const levels = gridOverlayLevels(t.cellSize, props.geometry.subCols * t.cellSize)

  // กริด/ขอบที่นั่ง
  if (props.showGrid) {
    drawGeometryOverlay(ctx, t, props.geometry, {
      showSubGrid: levels.showSubGrid,
      showSeatGrid: levels.showSeatGrid,
      subGridAlpha: levels.subGridAlpha,
      seatAlpha: levels.seatAlpha,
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
      const x0 = Math.round(gx + x * t.cellSize)
      const y0 = Math.round(gy + y * t.cellSize)
      const x1 = Math.round(gx + (x + 1) * t.cellSize)
      const y1 = Math.round(gy + (y + 1) * t.cellSize)
      ctx.fillRect(x0, y0, x1 - x0, y1 - y0)
    }
    ctx.restore()
  }

  // selection (marquee)
  if (props.selection) {
    const s = props.selection
    const left = Math.round(gx + s.x * t.cellSize)
    const top = Math.round(gy + s.y * t.cellSize)
    const right = Math.round(gx + (s.x + s.w) * t.cellSize)
    const bottom = Math.round(gy + (s.y + s.h) * t.cellSize)
    const sw = Math.max(1, right - left)
    const sh = Math.max(1, bottom - top)
    ctx.save()
    ctx.fillStyle = 'rgba(185,28,28,.08)'
    ctx.fillRect(left, top, sw, sh)
    ctx.strokeStyle = BRAND
    ctx.lineWidth = 1.5
    ctx.setLineDash([4, 3])
    ctx.strokeRect(left + 0.5, top + 0.5, sw, sh)
    ctx.restore()
  }

  // hover — ใช้ขอบช่องแบบปัดเศษเดียวกับเส้นกริด
  if (hoverCell.value.inside) {
    const x0 = Math.round(gx + hoverCell.value.x * t.cellSize) + 0.5
    const y0 = Math.round(gy + hoverCell.value.y * t.cellSize) + 0.5
    const x1 = Math.round(gx + (hoverCell.value.x + 1) * t.cellSize) + 0.5
    const y1 = Math.round(gy + (hoverCell.value.y + 1) * t.cellSize) + 0.5
    ctx.strokeStyle = BRAND
    ctx.lineWidth = 1.5
    ctx.strokeRect(x0, y0, x1 - x0, y1 - y0)
  }

  // ขอบกริด — ใช้ขอบขวา/ล่างแบบปัดเศษอิสระ ไม่ใช้ round(width)
  const left = Math.round(gx) + 0.5
  const top = Math.round(gy) + 0.5
  const right = Math.round(gx + gw) + 0.5
  const bottom = Math.round(gy + gh) + 0.5
  ctx.strokeStyle = `rgba(31,35,40,${levels.borderAlpha})`
  ctx.lineWidth = 1
  ctx.strokeRect(left, top, right - left, bottom - top)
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

function startInertia(vx: number, vy: number): void {
  inertia = { vx, vy }
  inertiaLastTs = performance.now()
  requestRender()
}

function stopInertia(): void {
  inertia = null
  inertiaLastTs = 0
}

function fit(animate = true): void {
  if (props.width <= 0 || props.height <= 0 || cssW.value < 2 || cssH.value < 2) return
  stopInertia()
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
  stopInertia()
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
  hideLoupe()
  // หมุนจอ/เปลี่ยน layout ระหว่าง gesture — กันภาพกระโดดและ loupe ค้าง
  processActions(recognizer.cancelEyedropper())
  recognizer.rebaseAfterResize(performance.now())
  if (!viewInitialized.value) fit(false)
  else markAllDirty()
  requestRender()
}

// ── pointer ─────────────────────────────────────────────────────
const hoverCell = ref({ x: -1, y: -1, inside: false })

function pointerInput(event: PointerEvent): GesturePointerInput {
  return {
    id: event.pointerId,
    pointerType: event.pointerType,
    clientX: event.clientX,
    clientY: event.clientY,
    button: event.button,
  }
}

function cellFromClient(clientX: number, clientY: number): CanvasCellEvent {
  const c = canvas.value
  if (!c) {
    return { x: -1, y: -1, gx: -1, gy: -1, inside: false, altKey: modifiers.altKey, shiftKey: modifiers.shiftKey }
  }
  const rect = c.getBoundingClientRect()
  const x = clientX - rect.left
  const y = clientY - rect.top
  const t = transform.value
  const cell = pointToCell(x, y, t, props.width, props.height)
  return {
    x: cell.col,
    y: cell.row,
    gx: (x - t.originX) / t.cellSize,
    gy: (y - t.originY) / t.cellSize,
    inside: cell.inside,
    altKey: modifiers.altKey,
    shiftKey: modifiers.shiftKey,
  }
}

function toCell(event: PointerEvent): CanvasCellEvent {
  return cellFromClient(event.clientX, event.clientY)
}

// ── loupe (long-press eyedropper) ───────────────────────────────
function hideLoupe(): void {
  loupeVisible.value = false
}

function showLoupe(clientX: number, clientY: number): void {
  const c = canvas.value
  if (!c) return
  const rect = c.getBoundingClientRect()
  const localX = clientX - rect.left
  const localY = clientY - rect.top
  const t = transform.value
  const cell = pointToCell(localX, localY, t, props.width, props.height)
  const layout = loupeLayout(localX, localY, cssW.value, cssH.value)
  loupeStyle.value = { left: `${layout.x}px`, top: `${layout.y}px` }
  loupeCell = { x: cell.col, y: cell.row, inside: cell.inside }

  if (!cell.inside) {
    loupeLabel.value = 'นอกกรอบ'
  } else {
    const value = props.grid[cell.row * props.width + cell.col]
    loupeLabel.value =
      value === undefined || value < 0 ? 'ว่าง' : props.colorCodes?.get(value) ?? 'สี'
  }

  const wasVisible = loupeVisible.value
  loupeVisible.value = true
  if (wasVisible) {
    renderLoupe()
  } else {
    // canvas ยังไม่ถูก mount ในรอบแรก — วาดหลัง DOM อัปเดต
    void nextTick(() => {
      if (loupeVisible.value) renderLoupe()
    })
  }
}

function renderLoupe(): void {
  const c = loupeCanvas.value
  if (!c) return
  const size = LOUPE_SIZE
  const dpr = 2
  if (c.width !== size * dpr || c.height !== size * dpr) {
    c.width = size * dpr
    c.height = size * dpr
  }
  const ctx = c.getContext('2d')
  if (!ctx) return
  ctx.setTransform(dpr, 0, 0, dpr, 0, 0)
  ctx.clearRect(0, 0, size, size)

  // checker พื้นหลัง (ช่องว่าง/นอกกรอบ)
  ctx.fillStyle = '#FFFFFF'
  ctx.fillRect(0, 0, size, size)
  ctx.fillStyle = '#F1F2F4'
  const tile = 8
  for (let y = 0; y < size; y += tile) {
    for (let x = 0; x < size; x += tile) {
      if (((x / tile + y / tile) & 1) === 0) ctx.fillRect(x, y, tile, tile)
    }
  }

  const src = pixelCanvas
  if (src && loupeCell.inside) {
    const step = size / 9
    ctx.save()
    ctx.imageSmoothingEnabled = false
    ctx.translate(size / 2, size / 2)
    ctx.scale(step, step)
    ctx.translate(-(loupeCell.x + 0.5), -(loupeCell.y + 0.5))
    ctx.drawImage(src, 0, 0)
    ctx.restore()

    // กรอบช่องกลาง
    ctx.strokeStyle = BRAND
    ctx.lineWidth = 2
    ctx.strokeRect(size / 2 - step / 2, size / 2 - step / 2, step, step)
  }
}

function processActions(actions: GestureAction[]): void {
  if (actions.length === 0) return
  let cameraMoved = false
  for (const action of actions) {
    switch (action.type) {
      case 'stroke-start':
        emit('cell-down', cellFromClient(action.x, action.y))
        break
      case 'stroke-move':
        emit('cell-move', cellFromClient(action.x, action.y))
        break
      case 'stroke-end':
        emit('cell-up', cellFromClient(action.x, action.y))
        break
      case 'stroke-cancel':
        emit('cell-cancel')
        break
      case 'pan':
        applyCameraState(
          panBy(camera.value, action.dx, action.dy, viewport.value, props.width, props.height),
        )
        cameraMoved = true
        break
      case 'pinch': {
        const rect = canvas.value?.getBoundingClientRect()
        if (!rect) break
        const { prev, next } = action
        applyCameraState(
          pinchCamera(
            camera.value,
            { ...prev, anchorX: prev.anchorX - rect.left, anchorY: prev.anchorY - rect.top },
            { ...next, anchorX: next.anchorX - rect.left, anchorY: next.anchorY - rect.top },
            viewport.value,
            props.width,
            props.height,
          ),
        )
        cameraMoved = true
        break
      }
      case 'inertia-start':
        startInertia(action.vx, action.vy)
        break
      case 'pen-detected':
        if (!penEmitted) {
          penEmitted = true
          emit('pen-detected')
        }
        break
      case 'undo':
        emit('undo')
        break
      case 'redo':
        emit('redo')
        break
      case 'fit':
        fit()
        break
      case 'loupe-show':
        showLoupe(action.x, action.y)
        break
      case 'loupe-move':
        showLoupe(action.x, action.y)
        break
      case 'loupe-hide':
        hideLoupe()
        break
      case 'pick-color':
        emit('pick-color', cellFromClient(action.x, action.y))
        hideLoupe()
        break
    }
  }
  if (cameraMoved) userAdjusted.value = true
  requestRender()
}

function updateHover(event: PointerEvent) {
  const cell = toCell(event)
  hoverCell.value = { x: cell.x, y: cell.y, inside: cell.inside }
  emit('hover', cell.inside ? { x: cell.x, y: cell.y, inside: true } : null)
  overlayDirty = true
  requestRender()
}

function onPointerDown(event: PointerEvent) {
  cancelFit()
  stopInertia()
  modifiers = { altKey: event.altKey, shiftKey: event.shiftKey }
  canvas.value?.setPointerCapture(event.pointerId)
  processActions(
    recognizer.pointerDown(pointerInput(event), {
      now: performance.now(),
      forcePan: spacePressed.value || event.button === 1,
      stylusOnly: props.stylusOnly === true,
    }),
  )
  // ต้องมีเฟรมถัดไปเสมอ เพื่อให้ tick() ปลดล็อก stroke ที่รอ 45ms
  requestRender()
  if (recognizer.isGestureActive) emit('interaction-start')
  event.preventDefault()
}

function onPointerMove(event: PointerEvent) {
  modifiers = { altKey: event.altKey, shiftKey: event.shiftKey }
  processActions(recognizer.pointerMove(pointerInput(event), performance.now()))
  if (
    (event.pointerType === 'mouse' || event.pointerType === 'pen') &&
    !recognizer.isGestureActive
  ) {
    updateHover(event)
  }
}

function onPointerUp(event: PointerEvent) {
  processActions(recognizer.pointerUp(pointerInput(event), performance.now()))
  if (canvas.value?.hasPointerCapture(event.pointerId)) {
    canvas.value.releasePointerCapture(event.pointerId)
  }
  if (!recognizer.isGestureActive) emit('interaction-end')
}

function onPointerCancel(event: PointerEvent) {
  processActions(recognizer.pointerCancel(pointerInput(event), performance.now()))
  if (!recognizer.isGestureActive) emit('interaction-end')
}

function onLostPointerCapture(event: PointerEvent) {
  // capture หายโดยไม่มี pointerup (iOS/OS gesture) — ยกเลิกแบบ idempotent
  if (recognizer.hasPointer(event.pointerId)) {
    processActions(recognizer.pointerCancel(pointerInput(event), performance.now()))
  }
  if (!recognizer.isGestureActive) emit('interaction-end')
}

function onPointerLeave(event: PointerEvent) {
  // touch/pen ถูกจับด้วย pointer capture — ปล่อยให้ pointerup/cancel จบ stroke
  if (event.pointerType !== 'mouse') return
  if (recognizer.hasPointer(event.pointerId)) {
    processActions(recognizer.pointerUp(pointerInput(event), performance.now()))
  }
  hoverCell.value = { x: -1, y: -1, inside: false }
  emit('hover', null)
  overlayDirty = true
  requestRender()
}

function onContextMenu(event: Event) {
  event.preventDefault()
}

function cancelAll(): void {
  processActions(recognizer.reset(performance.now()))
  stopInertia()
  cancelFit()
  hideLoupe()
  if (!recognizer.isGestureActive) emit('interaction-end')
  hoverCell.value = { x: -1, y: -1, inside: false }
  emit('hover', null)
  overlayDirty = true
  requestRender()
}

function onWindowBlur(): void {
  cancelAll()
}

function onVisibilityChange(): void {
  if (document.visibilityState === 'hidden') cancelAll()
}

function preventNativeGesture(event: Event): void {
  event.preventDefault()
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
  stopInertia()
  applyCameraState(
    zoomAt(camera.value, factor, mx, my, viewport.value, props.width, props.height),
  )
  userAdjusted.value = true
  requestRender()
}

defineExpose({ fit, zoomBy, cancelInteraction })

function cancelInteraction(): void {
  cancelAll()
}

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
  whiteCellLine = getComputedStyle(document.documentElement).getPropertyValue('--pixel-white-cell-line').trim()
  window.addEventListener('keydown', onKeyDown)
  window.addEventListener('keyup', onKeyUp)
  window.addEventListener('blur', onWindowBlur)
  document.addEventListener('visibilitychange', onVisibilityChange)
  // Safari native pinch/double-tap — บล็อกไม่ให้แย่ง gesture
  for (const name of ['gesturestart', 'gesturechange', 'gestureend'] as const) {
    window.addEventListener(name, preventNativeGesture, { passive: false })
  }
  resizeObserver = new ResizeObserver(resize)
  if (wrap.value) resizeObserver.observe(wrap.value)
  resize()
})

onBeforeUnmount(() => {
  window.removeEventListener('keydown', onKeyDown)
  window.removeEventListener('keyup', onKeyUp)
  window.removeEventListener('blur', onWindowBlur)
  document.removeEventListener('visibilitychange', onVisibilityChange)
  for (const name of ['gesturestart', 'gesturechange', 'gestureend'] as const) {
    window.removeEventListener(name, preventNativeGesture)
  }
  resizeObserver?.disconnect()
  if (rafId !== null) cancelAnimationFrame(rafId)
  rafId = null
})
</script>

<template>
  <div
    ref="wrap"
    class="relative h-full min-h-[320px] w-full touch-none select-none overflow-hidden overscroll-none bg-canvas"
    style="-webkit-touch-callout: none"
    :class="spacePressed ? 'cursor-grab' : 'cursor-crosshair'"
  >
    <!-- 1) backdrop: checker + reference -->
    <canvas
      ref="backdropCanvas"
      class="pointer-events-none absolute left-0 top-0"
      aria-hidden="true"
    />
    <!-- 2) overlay: pixel bitmap (cache) + กริด/preview/selection/hover + รับ pointer -->
    <canvas
      ref="canvas"
      class="absolute left-0 top-0 touch-none"
      @pointerdown="onPointerDown"
      @pointermove="onPointerMove"
      @pointerup="onPointerUp"
      @pointercancel="onPointerCancel"
      @lostpointercapture="onLostPointerCapture"
      @pointerleave="onPointerLeave"
      @contextmenu="onContextMenu"
      @wheel="onWheel"
    />
    <!-- Loupe (long-press eyedropper) -->
    <div v-if="loupeVisible" class="pointer-events-none absolute z-20" :style="loupeStyle">
      <div
        class="relative h-[132px] w-[132px] overflow-hidden rounded-full border-2 border-brand bg-surface shadow-sheet"
      >
        <canvas ref="loupeCanvas" class="block h-[132px] w-[132px]" aria-hidden="true" />
      </div>
      <div
        class="absolute inset-x-0 -bottom-1 mx-auto w-max max-w-[132px] truncate rounded-full bg-ink-1/90 px-2 py-0.5 text-center text-[11px] font-bold text-white"
      >
        {{ loupeLabel }}
      </div>
    </div>
    <div class="pointer-events-none absolute bottom-2 left-2 rounded bg-surface/90 px-2 py-1 text-[11px] text-ink-2">
      {{ Math.round(cellSize * 10) / 10 }} px/ช่อง
      <span v-if="spacePressed"> · ลากเพื่อเลื่อน</span>
    </div>
  </div>
</template>
