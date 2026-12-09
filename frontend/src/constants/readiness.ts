import type { ReadinessCueState, ReadinessSeatState } from '@/types/presence'

/**
 * สีสถานะ readiness — ค่า hex สำหรับ canvas (SeatMapEditor) และ class ของ chip
 * ⚠️ ค่าเหล่านี้ต้องตรงกับ token ใน `tailwind.config.js` (ok / warn / danger / line / ink-3)
 *    ถ้าเปลี่ยน token ต้องอัปเดตที่นี่ด้วย
 */
export const READINESS_COLORS: Record<string, string> = {
  healthy: '#15803D', // ok.DEFAULT
  degraded: '#A66313', // warn.DEFAULT
  unreachable: '#B42332', // danger.DEFAULT
  unknown: '#9CA3AF', // neutral (สว่างกว่า blocked)
  empty: '#FFFFFF', // surface
  blocked: '#6B6F76', // ค่าเดิมของ SeatMapEditor
}

export const CUE_COLORS: Record<string, string> = {
  synced: '#15803D',
  received_not_applied: '#A66313',
  stale: '#B42332',
  none: '#DCE0E6',
}

export const STATUS_LABELS: Record<ReadinessSeatState, string> = {
  healthy: 'เชื่อมต่อดี',
  degraded: 'ไม่เสถียร',
  unreachable: 'ติดต่อไม่ได้',
  unknown: 'ยังไม่เชื่อมต่อ',
}

export const CUE_LABELS: Record<ReadinessCueState, string> = {
  synced: 'แสดงฉากสดแล้ว',
  received_not_applied: 'ได้รับแล้วแต่ยังไม่แสดง',
  stale: 'ค้างเวอร์ชันเก่า',
  none: 'ยังไม่มี ACK',
}

export const CUE_MANUAL_LABEL = 'แสดงฉากอื่นอยู่ (manual)'

export function reasonLabel(reason: string | null | undefined): string {
  if (!reason) return ''
  const map: Record<string, string> = {
    hidden: 'หน้าจอไม่แสดง (อาจล็อกหน้าจอหรือสลับแอป)',
    http_only: 'ติดต่อ API ได้ แต่ยังไม่ยืนยัน SSE',
    unverified: 'รอการยืนยันจาก probe แรก',
    no_verified_sse: 'ไม่ได้รับ probe ล่าสุด',
    disconnected: 'ปิดหน้านี้แล้ว',
    high_rtt: 'ping สูง',
    jitter: 'สัญญาณไม่เสถียร',
    timeouts: 'probe หลุดบ่อย',
    unstable: 'ไม่เสถียร',
    presence_disabled: 'ระบบติดตามสถานะยังไม่เปิดใช้งาน',
    presence_unavailable: 'อ่านสถานะเรียลไทม์ไม่ได้ (Redis)',
    no_identity: 'ไม่มีรหัส PIRIvoice หรือรหัสนักเรียน',
  }
  return map[reason] ?? reason
}
