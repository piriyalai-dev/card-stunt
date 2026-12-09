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

import type { PublicSeat } from '@/types/public'

const PREFIX = 'pixelstand:v2'

export interface Cached<T> {
  data: T
  saved_at: number
}

/**
 * manifest คู่กับ my-seat — ใช้ตัดสินว่าข้อมูลออฟไลน์ "ครบพอจะใช้ยืนยันความพร้อม" หรือไม่
 * (เก็บแยกจาก my-seat เพื่อให้ cache เก่าก่อนมี manifest ถูกอ่านว่า incomplete ไม่ใช่ complete)
 */
export interface SeatCacheManifest {
  published_version: number
  stunt_count: number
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

/**
 * ข้อมูลออฟไลน์ "ครบ" หรือไม่ — ต้องมีทุกฉาก, published_version ตรงกับ manifest,
 * และเพลทอ้างสีที่มีอยู่ในชุดสีของที่นั่งเท่านั้น (ค่า null = ฉากว่างโดยเจตนา)
 *
 * ⚠️ ไม่ครบ ≠ ห้ามแสดง: หน้า viewer ยังแสดงเท่าที่มีได้ แต่ต้องไม่ส่ง `cache_ok=true`
 *    ให้ server และต้องขึ้นแบนเนอร์ "ข้อมูลออฟไลน์ไม่ครบ"
 */
export function seatCacheComplete(
  seat: PublicSeat | null,
  manifest: SeatCacheManifest | null,
): boolean {
  if (!seat || !manifest) return false
  if (seat.published_version <= 0 || seat.published_version !== manifest.published_version) return false
  if (seat.stunts.length === 0 || seat.stunts.length !== manifest.stunt_count) return false
  const colorIds = new Set(seat.palettes.flatMap((palette) => palette.colors.map((color) => color.id)))
  return seat.stunts.every((stunt) => {
    if (stunt.plate === null) return true
    if (!Array.isArray(stunt.plate) || stunt.plate.length === 0) return false
    return stunt.plate.every(
      (row) => Array.isArray(row) && row.every((id) => id === null || colorIds.has(id)),
    )
  })
}

export function readSeatManifest(slug: string): SeatCacheManifest | null {
  return readCache<SeatCacheManifest>(cacheKeys.meta(slug))?.data ?? null
}

export function writeSeatManifest(slug: string, seat: PublicSeat): void {
  writeCache<SeatCacheManifest>(cacheKeys.meta(slug), {
    published_version: seat.published_version,
    stunt_count: seat.stunts.length,
  })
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
