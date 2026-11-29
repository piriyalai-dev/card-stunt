// 🔗 สื่อสารกับ PIRIvoice (parent) เมื่อ Pixel ถูกฝังใน iframe
// ⚠️ ป้องกัน "iframe inception": ถ้าอยู่ใน iframe ต้องไม่ `window.location.replace`
//    (จะ redirect ตัว iframe เอง = PIRIvoice ซ้อนใน PIRIvoice) — ส่ง postMessage ให้ parent จัดการแทน

export type ParentMessage =
  | { type: 'PIXEL_EXIT' }
  | { type: 'PIXEL_LOGOUT' }
  | { type: 'PIXEL_REAUTH'; next?: string }

export function isEmbedded(): boolean {
  return typeof window !== 'undefined' && window.self !== window.top
}

export function sendToParent(msg: ParentMessage): boolean {
  if (!isEmbedded() || !window.parent) return false
  window.parent.postMessage(msg, '*')
  return true
}
