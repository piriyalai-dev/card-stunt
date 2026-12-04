/**
 * 🏟️ สัญญาณ (protocol) ระหว่างหน้า Admin กับ stadium-viewer.html
 * ค่าฝั่ง viewer ต้องตรงกับ comment block หัวไฟล์ public/stadium-viewer.html
 */
import type { ColDirection, LabelStyle, RowDirection, Side } from './domain'

export const STADIUM_PROTOCOL = 1

export const STADIUM_MSG = {
  // viewer → parent
  VIEWER_READY: 'STADIUM_VIEWER_READY',
  SCENE_READY: 'STAND_READY',
  BOARD_CLICK: 'STAND_BOARD_CLICK',
  ERROR: 'STADIUM_ERROR',
  // parent → viewer
  INIT: 'STADIUM_INIT',
  UPDATE_CONFIG: 'STAND_UPDATE_CONFIG',
  UPDATE_PIXELS: 'STAND_UPDATE_PIXELS',
  CAMERA: 'STADIUM_CAMERA',
} as const

export type StadiumPresetKey =
  | 'overview'
  | 'piriyalai'
  | 'step5'
  | 'leftTunnel'
  | 'torch'
  | 'back'

export interface StadiumPreset {
  key: StadiumPresetKey
  label: string
  icon: string
}

export const STADIUM_PRESETS: readonly StadiumPreset[] = [
  { key: 'overview', label: 'ภาพรวม', icon: 'bi-bounding-box' },
  { key: 'piriyalai', label: 'พิริยาลัย', icon: 'bi-easel2' },
  { key: 'step5', label: 'ขั้น 5', icon: 'bi-stairs' },
  { key: 'leftTunnel', label: 'อุโมงค์ซ้าย', icon: 'bi-door-open' },
  { key: 'torch', label: 'คบเพลิง', icon: 'bi-fire' },
  { key: 'back', label: 'ด้านหลัง', icon: 'bi-arrow-counterclockwise' },
] as const

export type StadiumRow5Position = 'back' | 'front' | 'center'

export interface StadiumArchitecture {
  cols: number
  rows: number
  subCols: number
  subRows: number
  sidePadCols: number
  row5SeatPosition: StadiumRow5Position
  rowDirection: RowDirection
  colDirection: ColDirection
  seatAspect: number
  rowLabelStyle: LabelStyle
  colLabelStyle: LabelStyle
  rowLabelPrefix: string
  colLabelPrefix: string
}

export interface StadiumVisualState {
  viewerName?: string
  mode: 'angle' | 'wave'
  angleDeg: number
  waveSpeed: number
  showPixelGrid: boolean
  showBoardGrid: boolean
  showStudents: boolean
  showChairs: boolean
  showBackdrops: boolean
  showTorch: boolean
  showTunnelGuide: boolean
  showStep5Highlight: boolean
  highlightBoard: { col: number; row: number } | null
}

/** RGBA atlas — row-major, row 0 = top of the audience grid (ไม่ต้อง flip) */
export interface StadiumAtlas {
  width: number
  height: number
  rgba: Uint8ClampedArray
}

/** JSON grid ตรงตามโมเดล backend (ค่า = palette color id, null = ว่าง) */
export interface StadiumGridPayload {
  grid_width: number
  grid_height: number
  grid_data: Array<number | null>
  palette: Array<{ id: number; hex: string }>
}

export type StadiumPixels = StadiumAtlas | StadiumGridPayload

export function isStadiumAtlas(pixels: StadiumPixels): pixels is StadiumAtlas {
  return 'rgba' in pixels
}

export type StadiumSide = Side

export interface StadiumInitPayload {
  architecture: StadiumArchitecture
  visual: StadiumVisualState
  cameraPreset: StadiumPresetKey
  atlases?: { A?: StadiumPixels; B?: StadiumPixels }
}

export type StadiumViewerToParent =
  | { type: typeof STADIUM_MSG.VIEWER_READY; payload: { protocol: number } }
  | {
      type: typeof STADIUM_MSG.SCENE_READY
      payload: {
        boards: number
        drawCalls: number
        cols?: number
        rows?: number
        subCols?: number
        subRows?: number
      }
    }
  | {
      type: typeof STADIUM_MSG.BOARD_CLICK
      payload: {
        row: number
        col: number
        side?: StadiumSide
        rowLabel?: string
        colLabel?: string
      }
    }
  | { type: typeof STADIUM_MSG.ERROR; payload: { code: string; message: string } }

export type StadiumParentToViewer =
  | { type: typeof STADIUM_MSG.INIT; payload: StadiumInitPayload }
  | { type: typeof STADIUM_MSG.UPDATE_CONFIG; payload: Partial<StadiumVisualState> }
  | {
      type: typeof STADIUM_MSG.UPDATE_PIXELS
      payload: { side: StadiumSide; pixels: StadiumPixels | null }
    }
  | { type: typeof STADIUM_MSG.CAMERA; payload: { preset: StadiumPresetKey } }

const VIEWER_TO_PARENT_TYPES: ReadonlySet<string> = new Set([
  STADIUM_MSG.VIEWER_READY,
  STADIUM_MSG.SCENE_READY,
  STADIUM_MSG.BOARD_CLICK,
  STADIUM_MSG.ERROR,
])

export function isStadiumViewerMessage(data: unknown): data is StadiumViewerToParent {
  if (!data || typeof data !== 'object') return false
  const type = (data as { type?: unknown }).type
  return typeof type === 'string' && VIEWER_TO_PARENT_TYPES.has(type)
}
