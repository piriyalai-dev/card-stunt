/** เหตุการณ์ pointer จาก `StudioCanvas` — พิกัดเป็นช่อง grid (0-based, อาจอยู่นอกกริด) */
export interface CanvasCellEvent {
  /** คอลัมน์ (floor) — ใช้กับ grid โดยตรง */
  x: number
  /** แถว (floor) — ใช้กับ grid โดยตรง */
  y: number
  /** พิกัดคอลัมน์แบบต่อเนื่อง (float) — ใช้ clip เส้นที่ขอบกรอบ */
  gx: number
  /** พิกัดแถวแบบต่อเนื่อง (float) — ใช้ clip เส้นที่ขอบกรอบ */
  gy: number
  inside: boolean
  altKey: boolean
  shiftKey: boolean
}
