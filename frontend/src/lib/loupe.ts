/**
 * 🔍 Loupe layout — pure functions (ไม่แตะ DOM)
 *
 * วางแว่นขยายเหนือนิ้วเป็นค่าเริ่มต้น ถ้าชนขอบบนให้ย้ายไปใต้นิ้ว
 * แล้ว clamp ให้อยู่ใน stage เสมอ
 */

export const LOUPE_SIZE = 132
export const LOUPE_GAP_ABOVE = 76
export const LOUPE_GAP_BELOW = 48
export const LOUPE_MARGIN = 8

export interface LoupeLayout {
  /** ซ้ายบนของกล่อง loupe ในพิกัด stage (CSS px) */
  x: number
  y: number
  placement: 'above' | 'below'
}

export function loupeLayout(
  fingerX: number,
  fingerY: number,
  viewportWidth: number,
  viewportHeight: number,
  boxSize = LOUPE_SIZE,
  gapAbove = LOUPE_GAP_ABOVE,
  gapBelow = LOUPE_GAP_BELOW,
  margin = LOUPE_MARGIN,
): LoupeLayout {
  let placement: LoupeLayout['placement'] = 'above'
  let y = fingerY - gapAbove - boxSize
  if (y < margin) {
    placement = 'below'
    y = fingerY + gapBelow
  }

  let x = fingerX - boxSize / 2
  const maxX = Math.max(margin, viewportWidth - boxSize - margin)
  x = Math.min(maxX, Math.max(margin, x))

  const maxY = Math.max(margin, viewportHeight - boxSize - margin)
  y = Math.min(maxY, Math.max(margin, y))

  return { x, y, placement }
}
