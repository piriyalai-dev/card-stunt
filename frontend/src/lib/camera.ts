/**
 * 🎥 Camera math สำหรับ Studio — pure functions ล้วน (ไม่แตะ DOM)
 *
 * Camera เก็บเป็น `{ cellSize, panX, panY }` โดย origin ของกริดคำนวณจาก
 * การจัดกลาง viewport + pan ⇒ เปลี่ยน cellSize/pan แล้ว origin ขยับตามเสมอ
 *
 * ⚠️ พิกัดทุกตัวในไฟล์นี้เป็น CSS px (viewport) หรือ "ช่อง" (grid) ตามที่ระบุ
 */

export interface Viewport {
  width: number
  height: number
}

export interface Camera {
  /** ขนาด 1 ช่อง (CSS px) */
  cellSize: number
  /** ระยะเลื่อนจากตำแหน่งจัดกลาง (CSS px) */
  panX: number
  panY: number
}

export interface ViewTransform {
  /** จุดซ้ายบนของกริดบน canvas (CSS px) */
  originX: number
  originY: number
  /** ขนาด 1 ช่อง (CSS px) */
  cellSize: number
}

export interface Point {
  x: number
  y: number
}

export const MIN_CELL_SIZE = 0.5
export const MAX_CELL_SIZE = 48
export const FIT_MARGIN = 0.88

/** ขอบเขตที่ยอมให้กริดหลุดจอ (อย่างน้อยต้องเห็นฝั่งละ `keep` px) */
export const KEEP_VISIBLE_MIN = 48
export const KEEP_VISIBLE_MAX = 96
export const KEEP_VISIBLE_RATIO = 0.15

function clamp(value: number, min: number, max: number): number {
  return Math.min(max, Math.max(min, value))
}

export function clamp01(value: number): number {
  return clamp(value, 0, 1)
}

/** จุดซ้ายบนของกริดบน viewport */
export function originOf(
  camera: Camera,
  viewport: Viewport,
  gridWidth: number,
  gridHeight: number,
): Point {
  return {
    x: (viewport.width - gridWidth * camera.cellSize) / 2 + camera.panX,
    y: (viewport.height - gridHeight * camera.cellSize) / 2 + camera.panY,
  }
}

/** สร้าง camera จาก origin ที่ต้องการ (inverse ของ `originOf`) */
export function cameraFromOrigin(
  originX: number,
  originY: number,
  cellSize: number,
  viewport: Viewport,
  gridWidth: number,
  gridHeight: number,
): Camera {
  return {
    cellSize,
    panX: originX - (viewport.width - gridWidth * cellSize) / 2,
    panY: originY - (viewport.height - gridHeight * cellSize) / 2,
  }
}

export function transformOf(
  camera: Camera,
  viewport: Viewport,
  gridWidth: number,
  gridHeight: number,
): ViewTransform {
  const origin = originOf(camera, viewport, gridWidth, gridHeight)
  return { originX: origin.x, originY: origin.y, cellSize: camera.cellSize }
}

export function clampCellSize(cellSize: number, min = MIN_CELL_SIZE, max = MAX_CELL_SIZE): number {
  return clamp(cellSize, min, max)
}

/** ขนาดช่องที่ทำให้กริดพอดี viewport (ไม่ clamp) */
export function rawFitCellSize(
  viewport: Viewport,
  gridWidth: number,
  gridHeight: number,
  margin = FIT_MARGIN,
): number {
  if (gridWidth <= 0 || gridHeight <= 0 || viewport.width <= 0 || viewport.height <= 0) {
    return MIN_CELL_SIZE
  }
  return Math.min(
    (viewport.width * margin) / gridWidth,
    (viewport.height * margin) / gridHeight,
  )
}

export function fitCellSize(
  viewport: Viewport,
  gridWidth: number,
  gridHeight: number,
  margin = FIT_MARGIN,
): number {
  return clampCellSize(rawFitCellSize(viewport, gridWidth, gridHeight, margin))
}

/** camera ที่จัดกริดกลางจอพอดี */
export function fitCamera(
  viewport: Viewport,
  gridWidth: number,
  gridHeight: number,
  margin = FIT_MARGIN,
): Camera {
  return { cellSize: fitCellSize(viewport, gridWidth, gridHeight, margin), panX: 0, panY: 0 }
}

/**
 * ล็อกไม่ให้กริดหลุดจอจนหาไม่เจอ — ต้องเห็นอย่างน้อย `keep` px ต่อแกน
 */
export function clampCamera(
  camera: Camera,
  viewport: Viewport,
  gridWidth: number,
  gridHeight: number,
): Camera {
  const cellSize = clampCellSize(camera.cellSize)
  const gw = gridWidth * cellSize
  const gh = gridHeight * cellSize
  const minSide = Math.min(viewport.width, viewport.height)
  const keepBase = Math.min(
    KEEP_VISIBLE_MAX,
    Math.max(KEEP_VISIBLE_MIN, KEEP_VISIBLE_RATIO * minSide),
  )
  const keepX = Math.min(keepBase, Math.max(0, gw / 2))
  const keepY = Math.min(keepBase, Math.max(0, gh / 2))
  const origin = originOf({ ...camera, cellSize }, viewport, gridWidth, gridHeight)
  const clampedX = clamp(origin.x, keepX - gw, viewport.width - keepX)
  const clampedY = clamp(origin.y, keepY - gh, viewport.height - keepY)
  return cameraFromOrigin(clampedX, clampedY, cellSize, viewport, gridWidth, gridHeight)
}

/**
 * ซูมรอบจุด `anchor` (CSS px) — จุดบนกริดใต้ anchor ต้องอยู่ที่เดิมหลังซูม
 */
export function zoomAt(
  camera: Camera,
  factor: number,
  anchorX: number,
  anchorY: number,
  viewport: Viewport,
  gridWidth: number,
  gridHeight: number,
  limits: { min?: number; max?: number } = {},
): Camera {
  const origin = originOf(camera, viewport, gridWidth, gridHeight)
  const gx = (anchorX - origin.x) / camera.cellSize
  const gy = (anchorY - origin.y) / camera.cellSize
  const nextCell = clampCellSize(camera.cellSize * factor, limits.min ?? MIN_CELL_SIZE, limits.max ?? MAX_CELL_SIZE)
  if (nextCell === camera.cellSize) return camera
  const next = cameraFromOrigin(
    anchorX - gx * nextCell,
    anchorY - gy * nextCell,
    nextCell,
    viewport,
    gridWidth,
    gridHeight,
  )
  return clampCamera(next, viewport, gridWidth, gridHeight)
}

/** เลื่อน camera ตาม delta (CSS px) แล้ว clamp ขอบ */
export function panBy(
  camera: Camera,
  dx: number,
  dy: number,
  viewport: Viewport,
  gridWidth: number,
  gridHeight: number,
): Camera {
  return clampCamera(
    { ...camera, panX: camera.panX + dx, panY: camera.panY + dy },
    viewport,
    gridWidth,
    gridHeight,
  )
}

export interface PinchBaseline {
  /** midpoint ระหว่างนิ้ว (CSS px) */
  anchorX: number
  anchorY: number
  /** ครึ่งระยะห่างระหว่างนิ้ว (px) — ต้อง > 0 */
  spread: number
}

/**
 * Pinch + pan พร้อมกัน: scale จาก spread, anchor ที่ midpoint
 *
 * จุดบนกริดใต้ midpoint เดิมจะเกาะ midpoint ใหม่ ⇒ ซูมเข้าจุดกึ่งกลางนิ้วจริง
 */
export function pinchCamera(
  prevCamera: Camera,
  prev: PinchBaseline,
  next: PinchBaseline,
  viewport: Viewport,
  gridWidth: number,
  gridHeight: number,
  limits: { min?: number; max?: number } = {},
): Camera {
  const prevSpread = Math.max(prev.spread, 1e-6)
  const scale = next.spread / prevSpread
  const nextCell = clampCellSize(
    prevCamera.cellSize * scale,
    limits.min ?? MIN_CELL_SIZE,
    limits.max ?? MAX_CELL_SIZE,
  )
  const origin = originOf(prevCamera, viewport, gridWidth, gridHeight)
  const gx = (prev.anchorX - origin.x) / prevCamera.cellSize
  const gy = (prev.anchorY - origin.y) / prevCamera.cellSize
  const nextCamera = cameraFromOrigin(
    next.anchorX - gx * nextCell,
    next.anchorY - gy * nextCell,
    nextCell,
    viewport,
    gridWidth,
    gridHeight,
  )
  return clampCamera(nextCamera, viewport, gridWidth, gridHeight)
}

/** centroid + ครึ่งระยะห่างของ pointer ที่ลงอยู่ (สำหรับ pinch) */
export function pinchBaseline(points: ReadonlyArray<Point>): PinchBaseline {
  if (points.length === 0) return { anchorX: 0, anchorY: 0, spread: 1 }
  let sx = 0
  let sy = 0
  for (const p of points) {
    sx += p.x
    sy += p.y
  }
  const anchorX = sx / points.length
  const anchorY = sy / points.length
  let sum = 0
  for (const p of points) {
    sum += (p.x - anchorX) ** 2 + (p.y - anchorY) ** 2
  }
  return {
    anchorX,
    anchorY,
    spread: Math.max(1, Math.sqrt(sum / points.length)),
  }
}

export interface InertiaVelocity {
  vx: number
  vy: number
}

export interface InertiaStep {
  camera: Camera
  velocity: InertiaVelocity
  stopped: boolean
}

export const INERTIA_FRICTION = 0.94
export const INERTIA_STOP = 0.02

/**
 * ก้าว inertia 1 เฟรม — ลดความเร็วแบบ exponential ต่อ ms และหยุดแกนที่ชนขอบ
 */
export function stepInertia(
  camera: Camera,
  velocity: InertiaVelocity,
  dtMs: number,
  viewport: Viewport,
  gridWidth: number,
  gridHeight: number,
): InertiaStep {
  const dt = Math.max(0, dtMs)
  const k = Math.pow(INERTIA_FRICTION, dt / 16.667)
  let vx = velocity.vx * k
  let vy = velocity.vy * k
  const requestedX = vx * dt
  const requestedY = vy * dt
  const next = panBy(camera, requestedX, requestedY, viewport, gridWidth, gridHeight)
  const appliedX = next.panX - camera.panX
  const appliedY = next.panY - camera.panY
  // ชนขอบแล้ว clamp ไม่ให้ delta ตรงที่ขอ → หยุดแกนนั้น
  if (Math.abs(appliedX - requestedX) > 0.01) vx = 0
  if (Math.abs(appliedY - requestedY) > 0.01) vy = 0
  const speed = Math.hypot(vx, vy)
  return { camera: next, velocity: { vx, vy }, stopped: speed < INERTIA_STOP }
}

export function easeOutCubic(t: number): number {
  const u = clamp01(t)
  return 1 - (1 - u) ** 3
}

export function lerp(from: number, to: number, t: number): number {
  return from + (to - from) * t
}

/**
 * interpolate camera สำหรับ fit animation — interpolate origin + cellSize (log) เพื่อการเคลื่อนที่ธรรมชาติ
 */
export function interpolateCamera(
  from: Camera,
  to: Camera,
  progress: number,
  viewport: Viewport,
  gridWidth: number,
  gridHeight: number,
): Camera {
  const e = easeOutCubic(progress)
  const fromOrigin = originOf(from, viewport, gridWidth, gridHeight)
  const toOrigin = originOf(to, viewport, gridWidth, gridHeight)
  const cellSize = Math.exp(lerp(Math.log(from.cellSize), Math.log(to.cellSize), e))
  return cameraFromOrigin(
    lerp(fromOrigin.x, toOrigin.x, e),
    lerp(fromOrigin.y, toOrigin.y, e),
    cellSize,
    viewport,
    gridWidth,
    gridHeight,
  )
}

/** แปลงพิกัด CSS px ใน viewport → ช่อง grid (อาจอยู่นอกกริด) */
export function pointToCell(
  x: number,
  y: number,
  transform: ViewTransform,
  width: number,
  height: number,
): { col: number; row: number; inside: boolean } {
  const col = Math.floor((x - transform.originX) / transform.cellSize)
  const row = Math.floor((y - transform.originY) / transform.cellSize)
  return { col, row, inside: col >= 0 && row >= 0 && col < width && row < height }
}
