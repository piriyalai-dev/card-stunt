/**
 * 🏟️ Pure helpers สำหรับหน้าพรีวิว 3D — แปลง stand/grid/palette เป็น atlas
 * และกฎการเลือกฉากเริ่มต้น (ตามคิวสดก่อน)
 *
 * ไม่แตะ DOM ทั้งไฟล์นี้ → เทสต์ได้ด้วย vitest
 */
import type {
  EventOut,
  PaletteOut,
  StandOut,
  StuntGrid,
  StuntOut,
  Side,
} from '@/types/domain'
import type {
  StadiumArchitecture,
  StadiumAtlas,
  StadiumSide,
  StadiumVisualState,
} from '@/types/stadium'
import { hexToRgb, isValidHex } from './color'
import { labelStyleOf, seatLabels } from './geometry'

export const MAX_PREVIEW_BOARDS = 2500
export const MAX_ATLAS_DIM = 8192
export const MAX_TOTAL_CELLS = 200_000
export const SIDE_PAD_COLS = 4

/** RGBA ของช่องว่าง (กระดานขาว) และสีสำรองเมื่อ palette หาย */
export const BLANK_RGB = [248, 250, 252] as const
export const FALLBACK_RGB = [156, 163, 175] as const
export const BLANK_HEX = '#F8FAFC'
export const FALLBACK_HEX = '#9CA3AF'

export interface PlateCell {
  id: number | null
  hex: string
}

export const DEFAULT_STADIUM_VISUAL: StadiumVisualState = {
  mode: 'angle',
  angleDeg: 0,
  waveSpeed: 2.2,
  showPixelGrid: true,
  showBoardGrid: true,
  showStudents: true,
  showChairs: true,
  showBackdrops: true,
  showTorch: true,
  showTunnelGuide: false,
  showStep5Highlight: false,
  highlightBoard: null,
}

export interface BuildAtlasResult {
  atlas: StadiumAtlas
  warnings: string[]
}

export function architectureOf(stand: StandOut): StadiumArchitecture {
  return {
    cols: stand.cols,
    rows: stand.rows,
    subCols: stand.sub_cols,
    subRows: stand.sub_rows,
    sidePadCols: SIDE_PAD_COLS,
    row5SeatPosition: 'back',
    rowDirection: stand.row_direction,
    colDirection: stand.col_direction,
    seatAspect: stand.seat_aspect_ratio > 0 ? stand.seat_aspect_ratio : 1,
    rowLabelStyle: stand.row_label_style,
    colLabelStyle: stand.col_label_style,
    rowLabelPrefix: stand.row_label_prefix,
    colLabelPrefix: stand.col_label_prefix,
  }
}

export function gridSizeOf(arch: Pick<StadiumArchitecture, 'cols' | 'rows' | 'subCols' | 'subRows'>): {
  width: number
  height: number
  boards: number
} {
  return {
    width: arch.cols * arch.subCols,
    height: arch.rows * arch.subRows,
    boards: arch.cols * arch.rows,
  }
}

/** คืนรายการข้อความ error — ว่าง = ใช้ได้ */
export function validateArchitecture(arch: StadiumArchitecture): string[] {
  const errors: string[] = []
  if (!Number.isInteger(arch.cols) || arch.cols < 1 || arch.cols > 200) {
    errors.push('จำนวนหลัก (cols) ต้องอยู่ระหว่าง 1–200')
  }
  if (!Number.isInteger(arch.rows) || arch.rows < 1 || arch.rows > 10) {
    errors.push('จำนวนแถว (rows) ต้องอยู่ระหว่าง 1–10 (แบบ 3D มี 10 ขั้น)')
  }
  if (!Number.isInteger(arch.subCols) || arch.subCols < 1 || arch.subCols > 16) {
    errors.push('จำนวนพิกเซลต่อป้ายแนวนอน (sub_cols) ต้องอยู่ระหว่าง 1–16')
  }
  if (!Number.isInteger(arch.subRows) || arch.subRows < 1 || arch.subRows > 16) {
    errors.push('จำนวนพิกเซลต่อป้ายแนวตั้ง (sub_rows) ต้องอยู่ระหว่าง 1–16')
  }

  const { width, height, boards } = gridSizeOf(arch)
  if (boards > MAX_PREVIEW_BOARDS) {
    errors.push(`จำนวนป้าย ${boards} เกินเพดาน ${MAX_PREVIEW_BOARDS} ป้าย`)
  }
  if (width * height > MAX_TOTAL_CELLS) {
    errors.push(`กริด ${width}×${height} เกินเพดาน ${MAX_TOTAL_CELLS} ช่อง`)
  }
  if (width > MAX_ATLAS_DIM || height > MAX_ATLAS_DIM) {
    errors.push(`ขนาดกริด ${width}×${height} เกิน ${MAX_ATLAS_DIM}px ที่การ์ดจอรองรับ`)
  }
  return errors
}

export function paletteForSide(
  event: Pick<EventOut, 'palette_a_id' | 'palette_b_id'>,
  palettes: ReadonlyArray<PaletteOut>,
  side: Side,
): PaletteOut | null {
  const id = side === 'A' ? event.palette_a_id : event.palette_b_id
  if (id !== null && id !== undefined) {
    const found = palettes.find((p) => p.id === id)
    if (found) return found
  }
  return palettes.find((p) => p.is_default) ?? palettes[0] ?? null
}

/**
 * แปลง `grid_data` (flat row-major, null = ว่าง, ค่า = palette color id)
 * เป็น RGBA atlas ที่ viewer ใช้ได้ตรง ๆ
 */
export function buildAtlas(
  gridData: ReadonlyArray<number | null | undefined>,
  width: number,
  height: number,
  palette: PaletteOut | null,
): BuildAtlasResult {
  const rgba = new Uint8ClampedArray(width * height * 4)
  const colors = new Map<number, [number, number, number]>()

  if (palette) {
    for (const color of palette.colors) {
      if (!isValidHex(color.hex)) continue
      const { r, g, b } = hexToRgb(color.hex)
      colors.set(color.id, [r, g, b])
    }
  }

  let unknown = 0
  const unknownIds = new Set<number>()

  for (let i = 0; i < width * height; i++) {
    const value = gridData[i]
    let rgb: readonly [number, number, number] = BLANK_RGB
    if (value !== null && value !== undefined) {
      const color = colors.get(value)
      if (color) {
        rgb = color
      } else {
        rgb = FALLBACK_RGB
        unknown++
        unknownIds.add(value)
      }
    }
    const p = i * 4
    rgba[p] = rgb[0]
    rgba[p + 1] = rgb[1]
    rgba[p + 2] = rgb[2]
    rgba[p + 3] = 255
  }

  const warnings: string[] = []
  if (!palette) {
    warnings.push('ไม่พบชุดสีของด้านนี้ — ช่องที่มีสีจะแสดงเป็นสีเทา')
  } else if (unknown > 0) {
    warnings.push(
      `มี ${unknown} ช่องที่ใช้สีซึ่งไม่อยู่ในชุดสี (${unknownIds.size} สี) — แสดงเป็นสีเทา`,
    )
  }

  return { atlas: { width, height, rgba }, warnings }
}

export function emptyAtlas(width: number, height: number): StadiumAtlas {
  const rgba = new Uint8ClampedArray(width * height * 4)
  for (let i = 0; i < width * height; i++) {
    const p = i * 4
    rgba[p] = BLANK_RGB[0]
    rgba[p + 1] = BLANK_RGB[1]
    rgba[p + 2] = BLANK_RGB[2]
    rgba[p + 3] = 255
  }
  return { width, height, rgba }
}

/**
 * ดึงป้าย 5×5 ของที่นั่งที่คลิก (physical seat row/col) จาก grid เต็ม
 * โดยคำนึงถึงทิศทางแถว/หลักของ stand — ใช้โชว์ inspector ในหน้า Admin
 */
export function extractSeatPlate(
  gridData: ReadonlyArray<number | null | undefined>,
  width: number,
  height: number,
  arch: StadiumArchitecture,
  seatRow: number,
  seatCol: number,
  palette: PaletteOut | null,
): PlateCell[][] {
  const blockRow =
    arch.rowDirection === 'bottom_to_top' ? arch.rows - 1 - seatRow : seatRow
  const blockCol =
    arch.colDirection === 'left_to_right' ? seatCol : arch.cols - 1 - seatCol
  const startY = blockRow * arch.subRows
  const startX = blockCol * arch.subCols

  const colors = new Map<number, string>()
  if (palette) {
    for (const color of palette.colors) {
      if (!isValidHex(color.hex)) continue
      const hex = color.hex.trim()
      colors.set(color.id, hex.startsWith('#') ? hex.toUpperCase() : `#${hex.toUpperCase()}`)
    }
  }

  const plate: PlateCell[][] = []
  for (let sy = 0; sy < arch.subRows; sy++) {
    const row: PlateCell[] = []
    for (let sx = 0; sx < arch.subCols; sx++) {
      const index = (startY + sy) * width + startX + sx
      const raw =
        index >= 0 && index < width * height ? gridData[index] : undefined
      const id = raw === undefined ? null : raw
      const hex = id === null ? BLANK_HEX : colors.get(id) ?? FALLBACK_HEX
      row.push({ id, hex })
    }
    plate.push(row)
  }
  return plate
}

/** คืนข้อความ error ถ้า grid ไม่เข้ากับ stand; null = ใช้ได้ */
export function validateGridForArch(
  grid: Pick<StuntGrid, 'grid_width' | 'grid_height'>,
  arch: StadiumArchitecture,
): string | null {
  const { width, height } = gridSizeOf(arch)
  if (grid.grid_width !== width || grid.grid_height !== height) {
    return `ขนาดกริดของฉาก (${grid.grid_width}×${grid.grid_height}) ไม่ตรงกับแสตน (${width}×${height})`
  }
  return null
}

/**
 * ฉากเริ่มต้น: ตามคิวสดก่อน → ฉากหลัก (is_main) → ลำดับ order_index/id แรก
 */
export function resolveInitialStunt(
  event: Pick<EventOut, 'live_stunt_id'>,
  stunts: ReadonlyArray<StuntOut>,
): StuntOut | null {
  if (stunts.length === 0) return null
  if (event.live_stunt_id !== null && event.live_stunt_id !== undefined) {
    const live = stunts.find((s) => s.id === event.live_stunt_id)
    if (live) return live
  }
  const ordered = [...stunts].sort(
    (a, b) => a.order_index - b.order_index || a.id - b.id,
  )
  return ordered.find((s) => s.is_main) ?? ordered[0] ?? null
}

export function angleForSide(side: StadiumSide): 0 | 180 {
  return side === 'A' ? 0 : 180
}

export function sideOfAngle(angleDeg: number): StadiumSide {
  return Number(angleDeg) >= 90 ? 'B' : 'A'
}

export function stuntDisplayName(stunt: Pick<StuntOut, 'code' | 'title'>): string {
  const title = stunt.title.trim()
  return title ? `${stunt.code} · ${title}` : stunt.code
}

export function sideLabel(side: StadiumSide): string {
  return side === 'A' ? 'ด้าน A (หน้า)' : 'ด้าน B (หลัง)'
}

/** คลิกป้าย (row = ขั้นล่างสุด = 0) → label หลัก/แถวของผู้ชม */
export function boardToSeatLabel(
  row: number,
  col: number,
  stand: StandOut,
): { row: string; col: string } {
  return seatLabels(row, col, labelStyleOf(stand))
}

export function viewerUrl(buildId: string): string {
  const base = import.meta.env.BASE_URL || '/'
  const root = base.endsWith('/') ? base : `${base}/`
  const version = encodeURIComponent(buildId || 'dev')
  return `${root}stadium-viewer.html?v=${version}`
}

export function stadiumVisual(overrides: Partial<StadiumVisualState> = {}): StadiumVisualState {
  return { ...DEFAULT_STADIUM_VISUAL, ...overrides }
}
