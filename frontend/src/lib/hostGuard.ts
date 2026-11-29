// 🚫 Top-Level Bounce — Pixel ต้องเปิดผ่าน iframe ของ PIRIvoice เท่านั้น
// แยกเป็น pure function เพื่อให้ทดสอบได้ (vitest jsdom)

import { ALLOW_TOP_LEVEL } from '@/constants/pirivoice'

/** เปิดโดเมน Pixel ตรง ๆ (ไม่อยู่ใน iframe) และไม่ใช่โหมด E2E → ต้อง bounce */
export function shouldBounceTopLevel(): boolean {
  if (typeof window === 'undefined') return false
  return window.self === window.top && !ALLOW_TOP_LEVEL
}

/** สร้าง URL redirect ไป SSO ของ PIRIvoice พร้อม `next` (path ปลายทาง) */
export function bounceUrl(next: string, origin: string): string {
  return `${origin}/app/sso/pixel?next=${encodeURIComponent(next)}`
}
