/**
 * Phase 1 Rollout Prerequisite (Finding #2, ADR-017, ADR-018):
 * User-scoped Warm-Cache helper สำหรับ SeatReview พร้อม Hard TTL 12h และการล้างแคชข้ามบัญชี.
 */

export const REVIEW_CACHE_TTL_MS = 12 * 60 * 60 * 1000 // 12 ชั่วโมง
export const ACTIVE_USER_KEY = 'stand:active-user-id'
export const LEGACY_REVIEW_PREFIX = 'stand:review:v1:'
export const REVIEW_PREFIX = 'stand:review:'
export const STUDIO_DRAFT_PREFIX = 'stand:studio:draft:'

export interface ReviewCacheEntry<T> {
  savedAt: number
  expiresAt: number
  value: T
}

function getStorage(storage?: Storage | null): Storage | null {
  if (storage !== undefined) return storage
  return typeof localStorage !== 'undefined' ? localStorage : null
}

function removeKeysByPrefix(store: Storage, prefixes: readonly string[]): void {
  const keysToRemove: string[] = []
  for (let i = 0; i < store.length; i++) {
    const key = store.key(i)
    if (key && prefixes.some((p) => key.startsWith(p))) {
      keysToRemove.push(key)
    }
  }
  for (const key of keysToRemove) {
    store.removeItem(key)
  }
}

/** ล้างคีย์รูปแบบ 030 เก่า (stand:review:v1:*) ทั้งหมดทันที. */
export function purgeLegacyReviewV1Keys(storage?: Storage | null): void {
  const store = getStorage(storage)
  if (!store) return
  removeKeysByPrefix(store, [LEGACY_REVIEW_PREFIX])
}

/** ล้างแคช Stand ทั้งหมด (review + studio draft + active user marker) ตอน logout หรือสลับบัญชี. */
export function purgeAllStandClientCaches(storage?: Storage | null): void {
  const store = getStorage(storage)
  if (!store) return
  removeKeysByPrefix(store, [REVIEW_PREFIX, STUDIO_DRAFT_PREFIX])
  store.removeItem(ACTIVE_USER_KEY)
}

/** ตรวจว่า userId ปัจจุบันตรงกับ stand:active-user-id หรือไม่ — ถ้าเปลี่ยนให้ล้างแคชเก่าทั้งหมดทันที. */
export function syncActiveStandUser(userId: number | null, storage?: Storage | null): void {
  const store = getStorage(storage)
  if (!store) return
  purgeLegacyReviewV1Keys(store)
  if (userId === null || userId === undefined) {
    purgeAllStandClientCaches(store)
    return
  }
  const nextId = String(userId)
  const prevId = store.getItem(ACTIVE_USER_KEY)
  if (prevId !== nextId) {
    purgeAllStandClientCaches(store)
    try {
      store.setItem(ACTIVE_USER_KEY, nextId)
    } catch {
      // ignore storage quota errors
    }
  }
}

export function reviewCacheKey(userId: number, slug: string, suffix: string): string {
  return `stand:review:v2:u${userId}:${slug}:${suffix}`
}

export function writeReviewCache<T>(
  userId: number,
  slug: string,
  suffix: string,
  value: T,
  now: number = Date.now(),
  storage?: Storage | null,
): number {
  const expiresAt = now + REVIEW_CACHE_TTL_MS
  const store = getStorage(storage)
  if (!store) return expiresAt
  try {
    const entry: ReviewCacheEntry<T> = { savedAt: now, expiresAt, value }
    store.setItem(reviewCacheKey(userId, slug, suffix), JSON.stringify(entry))
  } catch {
    // ignore storage quota errors
  }
  return expiresAt
}

export function readReviewCache<T>(
  userId: number,
  slug: string,
  suffix: string,
  now: number = Date.now(),
  storage?: Storage | null,
): ReviewCacheEntry<T> | null {
  const store = getStorage(storage)
  if (!store) return null
  const key = reviewCacheKey(userId, slug, suffix)
  try {
    const raw = store.getItem(key)
    if (!raw) return null
    const parsed = JSON.parse(raw) as Partial<ReviewCacheEntry<T>>
    if (
      typeof parsed.savedAt !== 'number' ||
      typeof parsed.expiresAt !== 'number' ||
      !('value' in parsed) ||
      now >= parsed.expiresAt
    ) {
      store.removeItem(key)
      return null
    }
    return parsed as ReviewCacheEntry<T>
  } catch {
    store.removeItem(key)
    return null
  }
}

export function purgeProjectReviewCache(
  userId: number,
  slug: string,
  storage?: Storage | null,
): void {
  const store = getStorage(storage)
  if (!store) return
  removeKeysByPrefix(store, [`stand:review:v2:u${userId}:${slug}:`])
}

export function getErrorStatus(err: unknown): number | undefined {
  if (err && typeof err === 'object' && 'status' in err) {
    const st = (err as { status?: unknown }).status
    if (typeof st === 'number') return st
  }
  return undefined
}

/** 401/403/404 = ถูกเพิกถอนสิทธิ์/lockdown/ลบงาน → ต้องล้างแคชและ state ทันที. */
export function isTerminalAuthError(err: unknown): boolean {
  const status = getErrorStatus(err)
  return status === 401 || status === 403 || status === 404
}

/** อนุญาตให้ใช้ Warm-Cache เฉพาะกรณี Network Error (status === undefined) หรือ 5xx เท่านั้น. */
export function isCacheFallbackAllowed(err: unknown): boolean {
  const status = getErrorStatus(err)
  return status === undefined || status >= 500
}
