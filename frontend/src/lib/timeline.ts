/**
 * 🎞️ Timeline helpers (pure) — เครื่องมือตัดต่อระดับไทม์ไลน์
 *
 * - rippleShift: ดันรายการ (คลิป/คำร้อง) ที่เริ่มตั้งแต่จุดหนึ่งไปข้างหน้าตาม delta
 *   (ใช้ตอนขยาย/หดความยาวเฟรมด้วยโหมด Ripple Edit)
 */

export interface Timed {
  start_ms: number
  duration_ms: number
}

/**
 * shift start_ms ของรายการที่ `start_ms >= fromMs` ไปข้างหน้าตาม `deltaMs`
 * (clamp ไม่ให้ติดลบ) · รายการก่อนจุดนั้นคงเดิม
 */
export function rippleShift<T extends Timed>(items: T[], fromMs: number, deltaMs: number): T[] {
  if (deltaMs === 0) return items.map((it) => ({ ...it }))
  return items.map((it) =>
    it.start_ms >= fromMs ? { ...it, start_ms: Math.max(0, Math.round(it.start_ms + deltaMs)) } : { ...it },
  )
}

/** จำนวนรายการที่จะถูกเลื่อน (ไว้แจ้งผู้ใช้ก่อนยืนยัน) */
export function countAffected(items: Timed[], fromMs: number): number {
  return items.filter((it) => it.start_ms >= fromMs).length
}
