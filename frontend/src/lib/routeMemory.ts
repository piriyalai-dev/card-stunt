/**
 * 🧭 จำเส้นทางล่าสุดใน sessionStorage สำหรับกู้คืนหน้าเดิมเมื่อ iframe ถูกรีเฟรช (F5)
 *
 * - เก็บเฉพาะ path ภายใน `/admin/*` หรือ `/stand/*` (กัน open redirect)
 * - ล้างทิ้งทันทีเมื่อ Logout / session หมดอายุ / เส้นทางคืน 403 หรือ 404
 */
import type { AppChoice } from './appChoice'

const STORAGE_KEY = 'pixelstand:last-route:v1'
let restoredThisBoot = false

export function safeRestorableRoute(raw: unknown): string | null {
  if (typeof raw !== 'string') return null
  if (raw.startsWith('//') || raw.includes('\\')) return null
  if (raw === '/stand/e' || raw.startsWith('/stand/e/')) return null
  if (!raw.startsWith('/admin/') && !raw.startsWith('/stand/')) return null
  return raw
}

export function getSavedRoute(): string | null {
  try {
    return safeRestorableRoute(sessionStorage.getItem(STORAGE_KEY))
  } catch {
    return null
  }
}

export function saveRoute(path: string): void {
  const safe = safeRestorableRoute(path)
  if (!safe) return
  try {
    sessionStorage.setItem(STORAGE_KEY, safe)
  } catch {
    /* ignore — private mode */
  }
}

export function clearSavedRoute(): void {
  restoredThisBoot = false
  try {
    sessionStorage.removeItem(STORAGE_KEY)
  } catch {
    /* ignore */
  }
}

export function markRestoredBoot(value: boolean): void {
  restoredThisBoot = value
}

export function wasRestoredBoot(): boolean {
  return restoredThisBoot
}

export interface BootRestoreParams {
  embedded: boolean
  toName: string | symbol | null | undefined
  fromName: string | symbol | null | undefined
  role: string | null | undefined
  choice: AppChoice | null
  savedPath: string | null
}

/**
 * ตัดสินใจว่าจะกู้คืน route ล่าสุดตอนเปิด iframe รอบแรกหรือไม่
 * คืน path ปลายทางเมื่อควร redirect, หรือ null เมื่อควรไปตามเส้นทางปกติ
 */
export function resolveBootRoute(params: BootRestoreParams): string | null {
  if (!params.embedded) return null
  if (params.fromName !== undefined && params.fromName !== null) return null
  if (!params.role || params.role === 'student') return null
  if (!params.choice) return null

  const isLandingTarget =
    params.toName === 'app-entry' ||
    params.toName === 'admin-home' ||
    params.toName === 'stand-home'
  if (!isLandingTarget) return null

  const safe = safeRestorableRoute(params.savedPath)
  if (!safe) return null

  if (params.choice === 'pixel' && (!safe.startsWith('/admin/') || safe === '/admin/home')) {
    return null
  }
  if (params.choice === 'stand' && (!safe.startsWith('/stand/') || safe === '/stand/')) {
    return null
  }

  return safe
}
