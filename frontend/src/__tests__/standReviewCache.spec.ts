import { beforeEach, describe, expect, it, vi } from 'vitest'
import { createPinia, setActivePinia } from 'pinia'
import { StandApiError } from '@/services/stand/api'
import {
  ACTIVE_USER_KEY,
  REVIEW_CACHE_TTL_MS,
  isCacheFallbackAllowed,
  isTerminalAuthError,
  purgeAllStandClientCaches,
  purgeLegacyReviewV1Keys,
  purgeProjectReviewCache,
  readReviewCache,
  reviewCacheKey,
  syncActiveStandUser,
  writeReviewCache,
} from '@/services/stand/reviewCache'
import { useAuthStore } from '@/stores/auth'
import type { AuthUser } from '@/types/auth'

function makeUser(id: number): AuthUser {
  return {
    id,
    username: `stu${id}`,
    display_name: `Student ${id}`,
    role: 'student',
    is_admin: false,
    permissions: [],
    must_change_password: false,
  }
}

describe('stand reviewCache security (Phase 1 Rollout Prerequisite)', () => {
  beforeEach(() => {
    localStorage.clear()
    setActivePinia(createPinia())
    useAuthStore().setToken(null)
  })

  it('discards a refresh response after a new session has been installed', async () => {
    const auth = useAuthStore()
    auth.setUser(makeUser(1))
    auth.setToken('first-token')
    let respond!: (response: Response) => void
    vi.stubGlobal('fetch', vi.fn(() => new Promise<Response>((resolve) => { respond = resolve })))
    try {
      const refresh = auth.refreshAccessToken('first-token')
      auth.setUser(makeUser(2))
      auth.setToken('second-token')
      writeReviewCache(2, 'green', 'home', { project: 'second' })
      respond(new Response(JSON.stringify({ access_token: 'expired-tab-token', user: makeUser(1) })))

      await expect(refresh).resolves.toBeNull()
      expect(auth.accessToken).toBe('second-token')
      expect(auth.user?.id).toBe(2)
      expect(readReviewCache(2, 'green', 'home')?.value).toEqual({ project: 'second' })
    } finally {
      vi.unstubAllGlobals()
    }
  })

  it('purges legacy stand:review:v1:* keys on init and user sync', () => {
    localStorage.setItem('stand:review:v1:green:home', '{"value":{}}')
    localStorage.setItem('stand:review:v1:green:song:1', '{"value":{}}')
    localStorage.setItem('unrelated:key', 'keep')

    purgeLegacyReviewV1Keys()
    expect(localStorage.getItem('stand:review:v1:green:home')).toBeNull()
    expect(localStorage.getItem('stand:review:v1:green:song:1')).toBeNull()
    expect(localStorage.getItem('unrelated:key')).toBe('keep')
  })

  it('isolates v2 cache keys by userId and purges all stand caches on shared-device user switch', () => {
    syncActiveStandUser(10)
    writeReviewCache(10, 'green', 'home', { name: 'User10' }, 1_000)
    localStorage.setItem('stand:studio:draft:v1:u10:s1', '{"draft":true}')
    expect(localStorage.getItem(ACTIVE_USER_KEY)).toBe('10')
    expect(readReviewCache<{ name: string }>(10, 'green', 'home', 2_000)?.value.name).toBe('User10')

    // Switch to User 20 -> purges User 10 review cache AND studio draft
    syncActiveStandUser(20)
    expect(localStorage.getItem(ACTIVE_USER_KEY)).toBe('20')
    expect(localStorage.getItem(reviewCacheKey(10, 'green', 'home'))).toBeNull()
    expect(localStorage.getItem('stand:studio:draft:v1:u10:s1')).toBeNull()
  })

  it('enforces 12h Hard TTL on read and deletes expired entries immediately', () => {
    const t0 = 1_700_000_000_000
    writeReviewCache(5, 'green', 'home', { name: 'Fresh' }, t0)
    expect(readReviewCache(5, 'green', 'home', t0 + REVIEW_CACHE_TTL_MS - 1)?.value).toEqual({
      name: 'Fresh',
    })
    // 1 ms past Hard TTL -> returns null AND removes key from storage
    expect(readReviewCache(5, 'green', 'home', t0 + REVIEW_CACHE_TTL_MS + 1)).toBeNull()
    expect(localStorage.getItem(reviewCacheKey(5, 'green', 'home'))).toBeNull()
  })

  it('purges only target project cache on purgeProjectReviewCache', () => {
    writeReviewCache(5, 'green', 'home', { name: 'G' }, 100)
    writeReviewCache(5, 'green', 'song:1', { title: 'S1' }, 100)
    writeReviewCache(5, 'red', 'home', { name: 'R' }, 100)

    purgeProjectReviewCache(5, 'green')
    expect(localStorage.getItem(reviewCacheKey(5, 'green', 'home'))).toBeNull()
    expect(localStorage.getItem(reviewCacheKey(5, 'green', 'song:1'))).toBeNull()
    expect(localStorage.getItem(reviewCacheKey(5, 'red', 'home'))).not.toBeNull()

    purgeAllStandClientCaches()
    expect(localStorage.getItem(reviewCacheKey(5, 'red', 'home'))).toBeNull()
  })

  it('classifies terminal auth errors (401/403/404) vs fallback-allowed (network/5xx)', () => {
    const netErr = new StandApiError('offline')
    const err503 = new StandApiError('down', 503)
    const err401 = new StandApiError('unauth', 401)
    const err403 = new StandApiError('locked', 403)
    const err404 = new StandApiError('deleted', 404)
    const err429 = new StandApiError('rate', 429)

    expect(isCacheFallbackAllowed(netErr)).toBe(true)
    expect(isCacheFallbackAllowed(err503)).toBe(true)
    expect(isCacheFallbackAllowed(err403)).toBe(false)
    expect(isCacheFallbackAllowed(err429)).toBe(false)

    expect(isTerminalAuthError(err401)).toBe(true)
    expect(isTerminalAuthError(err403)).toBe(true)
    expect(isTerminalAuthError(err404)).toBe(true)
    expect(isTerminalAuthError(netErr)).toBe(false)
    expect(isTerminalAuthError(err503)).toBe(false)
    expect(isTerminalAuthError(err429)).toBe(false)
  })

  it('authStore.setUser purges stand caches on account switch and null user', () => {
    const auth = useAuthStore()
    localStorage.setItem('stand:review:v1:legacy:home', '{}')
    auth.setUser(makeUser(1))
    expect(localStorage.getItem('stand:review:v1:legacy:home')).toBeNull()
    writeReviewCache(1, 'green', 'home', { name: 'U1' }, 100)
    localStorage.setItem('stand:studio:draft:v1:u1:s9', '{}')

    // Switch to User 2 -> clears User 1's keys
    auth.setUser(makeUser(2))
    expect(localStorage.getItem(reviewCacheKey(1, 'green', 'home'))).toBeNull()
    expect(localStorage.getItem('stand:studio:draft:v1:u1:s9')).toBeNull()
    expect(localStorage.getItem(ACTIVE_USER_KEY)).toBe('2')

    // Clear user (logout) -> clears active user & caches
    writeReviewCache(2, 'green', 'home', { name: 'U2' }, 100)
    auth.setUser(null)
    expect(localStorage.getItem(reviewCacheKey(2, 'green', 'home'))).toBeNull()
    expect(localStorage.getItem(ACTIVE_USER_KEY)).toBeNull()
  })
})
