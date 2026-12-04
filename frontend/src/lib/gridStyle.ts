/**
 * 🎛 ระดับความชัดของเส้นกริดตาม zoom — pure functions
 *
 * ซูมออกไกล: เส้นกริดย่อยจางหาย เหลือเฉพาะเส้นแบ่งบล็อก/ที่นั่ง + ขอบ
 * ซูมเข้า: เส้นย่อยค่อยๆ ชัดขึ้น (ไม่กระพริบเพราะใช้ smoothstep)
 */

export interface GridOverlayLevels {
  showSubGrid: boolean
  showSeatGrid: boolean
  /** alpha ของเส้นกริดย่อย (0–0.12) */
  subGridAlpha: number
  /** alpha ของเส้นแบ่งที่นั่ง/บล็อก (0.30–0.55) */
  seatAlpha: number
  /** alpha ของขอบกริดนอกสุด */
  borderAlpha: number
}

export const SUB_GRID_ALPHA = 0.12
export const SEAT_ALPHA_MIN = 0.3
export const SEAT_ALPHA_MAX = 0.55
export const BORDER_ALPHA = 0.55

export function clamp01(value: number): number {
  return Math.min(1, Math.max(0, value))
}

/** smoothstep ทั่วไป — 0 เมื่อ x ≤ edge0, 1 เมื่อ x ≥ edge1 */
export function smoothstep(edge0: number, edge1: number, x: number): number {
  if (edge0 === edge1) return x >= edge1 ? 1 : 0
  const t = clamp01((x - edge0) / (edge1 - edge0))
  return t * t * (3 - 2 * t)
}

/**
 * @param cellSize ขนาด 1 ช่อง (CSS px)
 * @param seatCellPx ขนาด 1 ที่นั่ง = subCols × cellSize (CSS px)
 */
export function gridOverlayLevels(cellSize: number, seatCellPx: number): GridOverlayLevels {
  return {
    showSubGrid: cellSize >= 4,
    showSeatGrid: seatCellPx >= 3,
    subGridAlpha: SUB_GRID_ALPHA * smoothstep(4, 10, cellSize),
    seatAlpha:
      SEAT_ALPHA_MIN + (SEAT_ALPHA_MAX - SEAT_ALPHA_MIN) * smoothstep(2, 8, seatCellPx),
    borderAlpha: BORDER_ALPHA,
  }
}
