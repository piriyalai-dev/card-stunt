import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import {
  buildCacheKey,
  clearQueryCache,
  getCacheEntry,
  invalidateForForbidden,
  writeCache as writeQueryCache,
} from '@/services/queryCache'
import { cacheKeys, readCache, writeCache as writePublicCache } from '@/services/publicCache'
import { subscribeLive } from '@/services/publicApi'
import { accessToken } from '@/services/token'
import type { PublicSeat } from '@/types/public'

describe('field cache invalidation on 403 revocation', () => {
  beforeEach(() => {
    clearQueryCache()
    localStorage.clear()
    accessToken.value = 'tok-test'
  })

  afterEach(() => {
    clearQueryCache()
    localStorage.clear()
    accessToken.value = null
    vi.restoreAllMocks()
  })

  it('purges event-scoped SWR queryCache entries without touching other events on 403', () => {
    const k42Rosters = buildCacheKey('/api/v1/events/42/rosters', undefined, 'tok-test')
    const k42Event = buildCacheKey('/api/v1/events/42', undefined, 'tok-test')
    const k99Rosters = buildCacheKey('/api/v1/events/99/rosters', undefined, 'tok-test')

    writeQueryCache(k42Rosters, '/api/v1/events/42/rosters', [{ id: 1 }])
    writeQueryCache(k42Event, '/api/v1/events/42', { id: 42 })
    writeQueryCache(k99Rosters, '/api/v1/events/99/rosters', [{ id: 2 }])

    invalidateForForbidden('/api/v1/events/42/stands/7/seats/0/0/viewer')

    expect(getCacheEntry(k42Rosters)).toBeUndefined()
    expect(getCacheEntry(k42Event)).toBeUndefined()
    expect(getCacheEntry(k99Rosters)).toBeDefined()
  })

  it('clears viewer offline cache and stops SSE reconnect loops on 403', async () => {
    vi.useFakeTimers()
    const slug = 'pilot-sport-day'
    const dummySeat = {
      slug,
      stand_id: 1,
      row_index: 0,
      col_index: 0,
      row_label: 'A',
      seat_label: '1',
      published_version: 1,
      student: null,
      palettes: [],
      stunts: [],
    } as unknown as PublicSeat

    writePublicCache(cacheKeys.mySeat(slug), dummySeat)
    writePublicCache(cacheKeys.meta(slug), { published_version: 1, stunt_count: 0 })

    const fetchSpy = vi.spyOn(globalThis, 'fetch').mockResolvedValue(
      new Response(JSON.stringify({ detail: 'NOT_IN_ROSTER' }), { status: 403 }),
    )
    const onForbidden = vi.fn<(status: number) => void>()
    const onError = vi.fn<() => void>()

    const stop = subscribeLive(slug, {
      onState: vi.fn<() => void>(),
      onForbidden,
      onError,
    })

    await vi.runAllTimersAsync()

    expect(fetchSpy).toHaveBeenCalledTimes(1)
    expect(onForbidden).toHaveBeenCalledWith(403)
    expect(onError).toHaveBeenCalledTimes(1)
    expect(readCache(cacheKeys.mySeat(slug))).toBeNull()
    expect(readCache(cacheKeys.meta(slug))).toBeNull()

    stop()
    vi.useRealTimers()
  })
})
