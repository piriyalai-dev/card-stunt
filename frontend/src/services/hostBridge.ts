// 🔗 สื่อสารกับ PIRIvoice (parent) เมื่อ Pixel ถูกฝังใน iframe
// ⚠️ ป้องกัน "iframe inception": ถ้าอยู่ใน iframe ต้องไม่ `window.location.replace`
//    (จะ redirect ตัว iframe เอง = PIRIvoice ซ้อนใน PIRIvoice) — ส่ง postMessage ให้ parent จัดการแทน

import { PIRIVOICE_WEB_ORIGIN } from '@/constants/pirivoice'

export type HostMessage =
  | { type: 'PIXEL_READY' }
  | { type: 'PIXEL_EXIT' }
  | { type: 'PIXEL_LOGOUT' }
  | { type: 'PIXEL_REAUTH'; next?: string }
  | { type: 'PIXEL_ROUTE'; path: string }

export function isEmbedded(): boolean {
  return typeof window !== 'undefined' && window.self !== window.top
}

export function sendToParent(msg: HostMessage): boolean {
  if (!isEmbedded() || !window.parent) return false
  window.parent.postMessage(msg, PIRIVOICE_WEB_ORIGIN)
  return true
}

/** บอก PIRIvoice ว่า Pixel โหลดเสร็จแล้ว (หลัง mount + SSO callback) */
export function notifyReady(): boolean {
  return sendToParent({ type: 'PIXEL_READY' })
}

/** แจ้ง PIRIvoice เมื่อเปลี่ยนหน้าภายในแอป (สำหรับ sync URL/next ฝั่ง host) */
export function notifyRoute(path: string): boolean {
  return sendToParent({ type: 'PIXEL_ROUTE', path })
}

/** ออกจากแอปกลับไป PIRIvoice — ใช้ PIXEL_EXIT ถ้าอยู่ใน iframe เพื่อกัน iframe inception */
export function exitToHost(): void {
  if (sendToParent({ type: 'PIXEL_EXIT' })) return
  window.location.href = `${PIRIVOICE_WEB_ORIGIN}/app/home`
}
