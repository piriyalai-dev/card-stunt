/**
 * 🖌 Canvas renderer — แปลง grid (Int32Array) เป็นภาพ 1 พิกเซลต่อ 1 ช่อง
 *
 * 🔴 **หัวใจของ performance:** 100,000 ช่อง (250×400) วาดเป็น `ImageData` ครั้งเดียว
 *    แล้ว `drawImage` ขยายด้วย `imageSmoothingEnabled = false` — ไม่ใช่ `fillRect` 100k ครั้ง
 *    ต่อเฟรม (design §8.8 "ห้าม v-for div พิกเซลหลายพันตัว" ใช้หลักเดียวกันกับ canvas)
 *
 * ⚠️ ไฟล์นี้แตะ DOM (HTMLCanvasElement/ImageData) — ไม่อยู่ในชุดเทสต์ pure
 */
import { EMPTY, type Grid } from './grid'
import { hexToRgb } from './color'
import { gridSize, type Geometry } from './geometry'
import { pointToCell, type ViewTransform } from './camera'

export type ColorLookup = ReadonlyMap<number, string>

export function lookupFromColors(
  colors: ReadonlyArray<{ id: number; hex: string }>,
): Map<number, string> {
  return new Map(colors.map((c) => [c.id, c.hex]))
}

/** RGB ของทุกสีใน palette (cache ต่อ lookup) */
const rgbCache = new WeakMap<ColorLookup, Map<number, [number, number, number]>>()

function rgbFor(lookup: ColorLookup, id: number): [number, number, number] | null {
  let cache = rgbCache.get(lookup)
  if (!cache) {
    cache = new Map()
    rgbCache.set(lookup, cache)
  }
  const hit = cache.get(id)
  if (hit) return hit
  const hex = lookup.get(id)
  if (!hex) return null
  const { r, g, b } = hexToRgb(hex)
  const rgb: [number, number, number] = [r, g, b]
  cache.set(id, rgb)
  return rgb
}

/**
 * เขียน grid (1 px = 1 ช่อง) ลง canvas เป้าหมาย — ช่องว่างโปร่งใส
 *
 * ใช้กับ pixel layer ที่ถูก CSS transform ขยายใน `StudioCanvas`
 * (bitmap ถูกสร้างใหม่เฉพาะเมื่อ revision/lookup/ขนาดเปลี่ยน)
 */
export function renderGridToCanvas(
  target: HTMLCanvasElement,
  grid: Grid,
  width: number,
  height: number,
  lookup: ColorLookup,
): void {
  if (width <= 0 || height <= 0) {
    if (target.width !== 1) target.width = 1
    if (target.height !== 1) target.height = 1
    return
  }
  if (target.width !== width) target.width = width
  if (target.height !== height) target.height = height
  const ctx = target.getContext('2d')
  if (!ctx) return

  const image = ctx.createImageData(width, height)
  const data = image.data
  for (let i = 0; i < grid.length; i += 1) {
    const value = grid[i]!
    if (value === EMPTY) continue
    const rgb = rgbFor(lookup, value)
    if (!rgb) continue
    const p = i * 4
    data[p] = rgb[0]
    data[p + 1] = rgb[1]
    data[p + 2] = rgb[2]
    data[p + 3] = 255
  }
  ctx.putImageData(image, 0, 0)
}

/**
 * สร้าง canvas ขนาด `width × height` (1 px = 1 ช่อง) — ช่องว่างโปร่งใส
 * ผู้เรียกเอา canvas นี้ไป `drawImage` ขยายต่อ (ด้วย smoothing ปิด)
 */
export function createGridCanvas(
  grid: Grid,
  width: number,
  height: number,
  lookup: ColorLookup,
): HTMLCanvasElement {
  const canvas = document.createElement('canvas')
  renderGridToCanvas(canvas, grid, width, height, lookup)
  return canvas
}

/** เรนเดอร์ grid เป็น PNG data URL ที่ `scale` พิกเซลต่อช่อง (ช่องว่าง = พื้นขาว) */
export function exportGridPngDataUrl(
  grid: Grid,
  width: number,
  height: number,
  lookup: ColorLookup,
  scale = 8,
): string {
  const src = createGridCanvas(grid, width, height, lookup)
  const out = document.createElement('canvas')
  out.width = width * scale
  out.height = height * scale
  const ctx = out.getContext('2d')
  if (ctx) {
    ctx.fillStyle = '#FFFFFF'
    ctx.fillRect(0, 0, out.width, out.height)
    ctx.imageSmoothingEnabled = false
    ctx.drawImage(src, 0, 0, out.width, out.height)
  }
  return out.toDataURL('image/png')
}

export function downloadGridPng(
  grid: Grid,
  width: number,
  height: number,
  lookup: ColorLookup,
  filename: string,
): void {
  const link = document.createElement('a')
  link.href = exportGridPngDataUrl(grid, width, height, lookup)
  link.download = filename
  link.click()
}

// Camera/พิกัดอยู่ที่ `lib/camera.ts` — re-export เพื่อให้ import เดิมยังใช้ได้
export { pointToCell }
export type { ViewTransform }


/** วาดเส้นกริดย่อย + เส้นขอบที่นั่ง — เรียกจาก StudioCanvas หลัง drawImage ภาพ */
export function drawGeometryOverlay(
  ctx: CanvasRenderingContext2D,
  transform: ViewTransform,
  geometry: Geometry,
  options: {
    showSubGrid: boolean
    showSeatGrid: boolean
    /** alpha ของเส้นกริดย่อย (0–1) — default 0.10 */
    subGridAlpha?: number
    /** alpha ของเส้นแบ่งที่นั่ง (0–1) — default 0.45 */
    seatAlpha?: number
  },
): void {
  const { originX, originY, cellSize } = transform
  const { width, height } = gridSize(geometry)
  const right = originX + width * cellSize
  const bottom = originY + height * cellSize
  const subGridAlpha = options.subGridAlpha ?? 0.1
  const seatAlpha = options.seatAlpha ?? 0.45

  if (options.showSubGrid && subGridAlpha > 0 && cellSize >= 4) {
    ctx.strokeStyle = `rgba(31,35,40,${subGridAlpha})`
    ctx.lineWidth = 1
    ctx.beginPath()
    for (let c = 1; c < width; c += 1) {
      const x = Math.round(originX + c * cellSize) + 0.5
      ctx.moveTo(x, originY)
      ctx.lineTo(x, bottom)
    }
    for (let r = 1; r < height; r += 1) {
      const y = Math.round(originY + r * cellSize) + 0.5
      ctx.moveTo(originX, y)
      ctx.lineTo(right, y)
    }
    ctx.stroke()
  }

  if (options.showSeatGrid) {
    ctx.strokeStyle = `rgba(31,35,40,${seatAlpha})`
    ctx.lineWidth = 1
    ctx.beginPath()
    for (let c = 0; c <= geometry.cols; c += 1) {
      const x = Math.round(originX + c * geometry.subCols * cellSize) + 0.5
      ctx.moveTo(x, originY)
      ctx.lineTo(x, bottom)
    }
    for (let r = 0; r <= geometry.rows; r += 1) {
      const y = Math.round(originY + r * geometry.subRows * cellSize) + 0.5
      ctx.moveTo(originX, y)
      ctx.lineTo(right, y)
    }
    ctx.stroke()
  }
}

/** ลายทแยงบนที่นั่งที่ถูกบล็อก (บันได/ทางเดิน) */
export function drawBlockedSeats(
  ctx: CanvasRenderingContext2D,
  transform: ViewTransform,
  geometry: Geometry,
  blocked: ReadonlySet<string>,
): void {
  if (blocked.size === 0) return
  const { originX, originY, cellSize } = transform
  const w = geometry.subCols * cellSize
  const h = geometry.subRows * cellSize
  ctx.save()
  ctx.fillStyle = 'rgba(31,35,40,.42)'
  for (const key of blocked) {
    const [rowText, colText] = key.split(',')
    const row = Number(rowText)
    const col = Number(colText)
    if (!Number.isInteger(row) || !Number.isInteger(col)) continue
    if (row < 0 || col < 0 || row >= geometry.rows || col >= geometry.cols) continue
    // ตำแหน่งใน grid — ใช้ seatBase logic แบบ inline (เลี่ยง throw ต่อช่อง)
    const gr =
      geometry.rowDirection === 'bottom_to_top'
        ? (geometry.rows - 1 - row) * geometry.subRows
        : row * geometry.subRows
    const gc =
      geometry.colDirection === 'left_to_right'
        ? col * geometry.subCols
        : (geometry.cols - 1 - col) * geometry.subCols
    const x = originX + gc * cellSize
    const y = originY + gr * cellSize
    ctx.fillRect(x, y, w, h)
  }
  ctx.restore()
}
