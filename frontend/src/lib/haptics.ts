/**
 * 📳 Haptic feedback — ตรวจ feature ก่อนใช้ทุกครั้ง
 *
 * iOS Safari ไม่มี `navigator.vibrate` ⇒ no-op เงียบ (ไม่ throw)
 */

export type HapticPattern = number | number[]

export const HAPTIC = {
  /** ดูดสีติด / long-press eyedropper */
  pick: 12,
  /** undo / redo สำเร็จ */
  undo: 10,
  redo: 10,
  /** ชนขอบเขต pan/zoom */
  limit: [8, 30, 8] as number[],
} satisfies Record<string, HapticPattern>

export function canVibrate(): boolean {
  return typeof navigator !== 'undefined' && typeof navigator.vibrate === 'function'
}

/** @returns true ถ้าเบราว์เซอร์รับคำสั่ง vibrate */
export function vibrate(pattern: HapticPattern): boolean {
  if (!canVibrate()) return false
  try {
    return navigator.vibrate(pattern)
  } catch {
    return false
  }
}
