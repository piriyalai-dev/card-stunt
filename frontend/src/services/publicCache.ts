/**
 * 💾 Offline cache ของฝั่งผู้ชม (localStorage)
 *
 * ⛔ **ห้ามย้ายไป service worker** — SW cache เป็น per-origin ไม่ใช่ per-user และกฎของ
 *    โปรเจกต์ห้าม cache `/api` ใน `sw.js` เด็ดขาด (ดู `public/sw.js`)
 * ✅ เก็บเฉพาะโพยที่นั่งของ *ผู้ใช้ที่ล็อกอินแล้ว* (my-seat) ลง localStorage ของเครื่องนั้น
 *    ⇒ เปิดออฟไลน์กลางสนามได้ (login ผ่าน refresh cookie สำเร็จแล้ว)
 *
 * 🔑 v2: เปลี่ยนจาก "access:{code}" (รหัสล็อกอิน) → "my-seat:{slug}" (ผูกกับผู้ใช้ที่ล็อกอิน)
 */

const PREFIX = 'pixelstand:v2'

export interface Cached<T> {
  data: T
  saved_at: number
}

function safeGet(key: string): string | null {
  try {
    return localStorage.getItem(key)
  } catch {
    return null
  }
}

function safeSet(key: string, value: string): boolean {
  try {
    localStorage.setItem(key, value)
    return true
  } catch {
    // โหมดส่วนตัว/พื้นที่เต็ม — ใช้งานออนไลน์ต่อไปได้ ไม่ใช่ error ที่ต้องรบกวนผู้ใช้
    return false
  }
}

function safeRemove(key: string): void {
  try {
    localStorage.removeItem(key)
  } catch {
    /* ignore */
  }
}

export const cacheKeys = {
  meta: (slug: string) => `${PREFIX}:event:${slug}:meta`,
  mySeat: (slug: string) => `${PREFIX}:my-seat:${slug}`,
  myCues: (slug: string) => `${PREFIX}:my-cues:${slug}`,
  lastSlug: () => `${PREFIX}:last-slug`,
  followLive: () => `${PREFIX}:follow-live`,
}

export function readCache<T>(key: string): Cached<T> | null {
  const raw = safeGet(key)
  if (!raw) return null
  try {
    const parsed = JSON.parse(raw) as Cached<T>
    if (!parsed || typeof parsed.saved_at !== 'number' || !parsed.data) return null
    return parsed
  } catch {
    return null
  }
}

export function writeCache<T>(key: string, data: T): Cached<T> {
  const entry: Cached<T> = { data, saved_at: Date.now() }
  safeSet(key, JSON.stringify(entry))
  return entry
}

export function removeCache(key: string): void {
  safeRemove(key)
}

export function setLastSlug(slug: string): void {
  safeSet(cacheKeys.lastSlug(), slug)
}

export function getLastSlug(): string | null {
  return safeGet(cacheKeys.lastSlug())
}

/** ล้าง cache ทั้งหมด — เรียกตอน logout กันข้อมูลข้ามบัญชีบนเครื่องที่ยืมกันใช้ */
export function clearAllCache(): void {
  try {
    const keys = Object.keys(localStorage)
    for (const k of keys) {
      if (k.startsWith(PREFIX)) localStorage.removeItem(k)
    }
  } catch {
    /* ignore */
  }
}
