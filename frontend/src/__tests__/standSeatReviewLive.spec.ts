import fs from 'node:fs'
import path from 'node:path'
import { createApp, nextTick } from 'vue'
import { createPinia, setActivePinia } from 'pinia'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { createMemoryHistory, createRouter } from 'vue-router'

import {
  OVERVIEW_RECHECK_INTERVAL_MS,
  STUDENT_LIVE_POLL_MS,
} from '@/composables/stand/useStudentLiveSync'
import { StandApiError } from '@/services/stand/api'
import type {
  StudentLivePollState,
  StudentOverviewPayload,
  StudentReviewHome,
  StudentReviewSheet,
} from '@/services/stand/rehearsal'
import { ACTIVE_USER_KEY, reviewCacheKey } from '@/services/stand/reviewCache'
import { useAuthStore } from '@/stores/auth'
import SeatReview from '@/views/stand/SeatReview.vue'

const fetchHomeMock = vi.fn<(slug: string) => Promise<StudentReviewHome>>()
const fetchSongMock = vi.fn<(slug: string, songId: number) => Promise<StudentReviewSheet>>()
const fetchOverviewMock = vi.fn<(slug: string, songId: number) => Promise<StudentOverviewPayload>>()
const fetchLiveStateMock = vi.fn<(slug: string, layoutId: number) => Promise<StudentLivePollState>>()

vi.mock('@/services/stand/rehearsal', async (importOriginal) => {
  const orig = await importOriginal<typeof import('@/services/stand/rehearsal')>()
  return {
    ...orig,
    fetchStudentReviewHome: (slug: string) => fetchHomeMock(slug),
    fetchStudentReviewSong: (slug: string, songId: number) => fetchSongMock(slug, songId),
    fetchStudentReviewOverview: (slug: string, songId: number) => fetchOverviewMock(slug, songId),
    fetchStudentLiveState: (slug: string, layoutId: number) => fetchLiveStateMock(slug, layoutId),
  }
})

const REL_1 = '11111111-1111-4111-8111-111111111111'
const REL_2 = '22222222-2222-4222-8222-222222222222'
const sampleMove = { hand: 'ขวา', item: 'เพลท', action: 'พลิก', state: 'หน้า' }

function makeHome(overrides: Partial<StudentReviewHome> = {}): StudentReviewHome {
  return {
    name: 'แสตนสีเขียว',
    seats: { 10: 'A1', 20: 'B2' },
    seat_keys: { 10: '0,0', 20: '1,1' },
    equipment: {
      10: [{ item: 'เพลท', hand: 'ขวา', kind: 'สองหน้า', states: { หน้า: '#00ff00' } }],
      20: [{ item: 'เพลท', hand: 'ซ้าย', kind: 'สองหน้า', states: { หน้า: '#ffffff' } }],
    },
    songs: [
      { id: 1, title: 'เพลงผังหนึ่ง', layout_id: 10, overview_enabled: true, release_id: REL_1 },
      { id: 2, title: 'เพลงผังสอง', layout_id: 20, overview_enabled: false, release_id: REL_2 },
    ],
    ...overrides,
  }
}

function makeSheet(overrides: Partial<StudentReviewSheet> = {}): StudentReviewSheet {
  return {
    title: 'เพลงผังหนึ่ง',
    bpm: 120,
    meter: '4/4',
    lyrics: ['วรรคหนึ่ง'],
    layout_id: 10,
    my_seat_key: '0,0',
    seat_label: 'A1',
    release_id: REL_1,
    count_in_beats: 4,
    timing_mode: 'integer_beat_v1',
    cues: [
      {
        signal: 'ยกมือ',
        kind: 'คำร้อง',
        line: 1,
        highlight: 'วรรค',
        beats: 4,
        moves: [sampleMove],
        held: [sampleMove],
        until: 2,
      },
      {
        signal: 'ค้างไว้',
        kind: 'นับ',
        line: 1,
        highlight: '',
        beats: 4,
        moves: [],
        held: [sampleMove],
        until: null,
      },
    ],
    ...overrides,
  }
}

function makeOverview(overrides: Partial<StudentOverviewPayload> = {}): StudentOverviewPayload {
  return {
    release_id: REL_1,
    published_version: 1,
    rows: 1,
    cols: 2,
    row_direction: 'bottom_to_top',
    col_direction: 'left_to_right',
    frames: [{ '0,0': '#00ff00' }, { '0,0': '#ffffff' }],
    my_seat: '0,0',
    ...overrides,
  }
}

function makePoll(overrides: Partial<StudentLivePollState> = {}): StudentLivePollState {
  return {
    layout_id: 10,
    my_seat_key: '0,0',
    is_active: true,
    is_stale: false,
    song_id: 1,
    release_id: REL_1,
    frame_index: 0,
    seq: 1,
    ...overrides,
  }
}

async function flushUi(): Promise<void> {
  for (let i = 0; i < 8; i += 1) {
    await Promise.resolve()
    await nextTick()
  }
}

let activeUnmount: (() => void) | null = null

async function mountSeatReview() {
  localStorage.clear()
  const pinia = createPinia()
  setActivePinia(pinia)
  const auth = useAuthStore()
  auth.setToken('stu-token')
  auth.setUser({
    id: 301,
    username: 'stu301',
    display_name: 'น้องหนึ่ง',
    role: 'student',
    is_admin: false,
    permissions: [],
    must_change_password: false,
  })
  expect(localStorage.getItem(ACTIVE_USER_KEY)).toBe('301')

  const router = createRouter({
    history: createMemoryHistory(),
    routes: [{ path: '/stand/e/:slug', name: 'stand-review', component: SeatReview }],
  })
  await router.push('/stand/e/house-a')
  await router.isReady()

  const host = document.createElement('div')
  document.body.appendChild(host)
  const app = createApp(SeatReview)
  app.use(pinia)
  app.use(router)
  app.mount(host)
  activeUnmount = () => {
    app.unmount()
    host.remove()
  }
  await flushUi()
  return host
}

function findButton(host: HTMLElement, textPart: string): HTMLButtonElement {
  const btn = Array.from(host.querySelectorAll('button')).find((b) =>
    (b.textContent ?? '').includes(textPart),
  )
  if (!btn) throw new Error(`Button containing "${textPart}" not found`)
  return btn
}

describe('SeatReview Phase 5 — Live Sync, Finding #2 Overview Recheck & Practice Upgrade', () => {
  beforeEach(() => {
    vi.useFakeTimers()
    vi.setSystemTime(new Date('2026-12-06T09:00:00Z'))
    vi.clearAllMocks()

    fetchHomeMock.mockResolvedValue(makeHome())
    fetchSongMock.mockResolvedValue(makeSheet())
    fetchOverviewMock.mockResolvedValue(makeOverview())
    fetchLiveStateMock.mockResolvedValue(makePoll())
  })

  afterEach(() => {
    activeUnmount?.()
    activeUnmount = null
    vi.useRealTimers()
  })

  it('purges a deleted song after live goes inactive and keeps following the layout', async () => {
    const host = await mountSeatReview()
    host.querySelector<HTMLButtonElement>('[data-testid="live-follow-toggle"]')!.click()
    await flushUi()
    const cacheKey = reviewCacheKey(301, 'house-a', 'song:1')
    expect(host.textContent).toContain('ยกมือ')
    expect(localStorage.getItem(cacheKey)).not.toBeNull()

    fetchLiveStateMock.mockResolvedValue(makePoll({
      is_active: false, song_id: null, release_id: null, frame_index: 0, seq: 2,
    }))
    fetchHomeMock.mockResolvedValue(makeHome({ songs: [] }))
    fetchSongMock.mockRejectedValue(new StandApiError('song deleted', 404))
    await vi.advanceTimersByTimeAsync(STUDENT_LIVE_POLL_MS)
    await flushUi()

    expect(host.textContent).not.toContain('ยกมือ')
    expect(localStorage.getItem(cacheKey)).toBeNull()
    expect(host.textContent).toContain('รอผู้กำกับเริ่มคิวซ้อมสด')
    const pollsAfterDeletion = fetchLiveStateMock.mock.calls.length
    await vi.advanceTimersByTimeAsync(STUDENT_LIVE_POLL_MS)
    expect(fetchLiveStateMock).toHaveBeenCalledTimes(pollsAfterDeletion + 1)
  })

  it('keeps live polling off by default, isolates live follow from Auto-BPM, and switches layouts cleanly', async () => {
    const host = await mountSeatReview()
    expect(fetchLiveStateMock).not.toHaveBeenCalled()

    // Select song 1 and start local practice Auto-BPM
    const songSelect = host.querySelector<HTMLSelectElement>('select[aria-label="ใบเพลง"]')!
    songSelect.value = '1'
    songSelect.dispatchEvent(new Event('change'))
    await flushUi()

    findButton(host, 'เล่นตามจังหวะ').click()
    await flushUi()
    expect(host.textContent ?? '').toContain('หยุด')

    // Enable live follow -> stops Auto-BPM, disables play button, polls ?layout_id=10
    host.querySelector<HTMLButtonElement>('[data-testid="live-follow-toggle"]')!.click()
    await flushUi()
    expect(fetchLiveStateMock).toHaveBeenCalledWith('house-a', 10)
    expect(findButton(host, 'เล่นตามจังหวะ').disabled).toBe(true)

    // Switch to layout 20 -> polls ?layout_id=20
    fetchLiveStateMock.mockResolvedValueOnce(
      makePoll({ layout_id: 20, my_seat_key: '1,1', song_id: 2, release_id: REL_2, frame_index: 0 }),
    )
    fetchSongMock.mockResolvedValueOnce(
      makeSheet({ title: 'เพลงผังสอง', layout_id: 20, my_seat_key: '1,1', release_id: REL_2 }),
    )
    const layoutSelect = host.querySelector<HTMLSelectElement>('select[aria-label="เลือกผังที่นั่ง"]')!
    layoutSelect.value = '20'
    layoutSelect.dispatchEvent(new Event('change'))
    await flushUi()
    expect(fetchLiveStateMock).toHaveBeenLastCalledWith('house-a', 20)
  })

  it.each(['succeeds', 'is denied'] as const)(
    'polls the newly selected layout after the in-flight request for the old layout %s',
    async (outcome) => {
      let finishOldPoll!: () => void
      fetchLiveStateMock.mockReturnValueOnce(new Promise((resolve, reject) => {
        finishOldPoll = () => {
          if (outcome === 'succeeds') resolve(makePoll())
          else reject(new StandApiError('ผังเดิมถูกปิดสิทธิ์', 403, 'ERR-STAND-FORBIDDEN'))
        }
      }))
      fetchLiveStateMock.mockResolvedValue(
        makePoll({ layout_id: 20, my_seat_key: '1,1', song_id: 2, release_id: REL_2, frame_index: 1 }),
      )
      fetchSongMock.mockResolvedValue(
        makeSheet({ title: 'เพลงผังสอง', layout_id: 20, my_seat_key: '1,1', release_id: REL_2 }),
      )

      const host = await mountSeatReview()
      const toggle = host.querySelector<HTMLButtonElement>('[data-testid="live-follow-toggle"]')!
      toggle.click()
      await flushUi()
      const layoutSelect = host.querySelector<HTMLSelectElement>('select[aria-label="เลือกผังที่นั่ง"]')!
      layoutSelect.value = '20'
      layoutSelect.dispatchEvent(new Event('change'))
      await flushUi()

      expect(fetchLiveStateMock).toHaveBeenCalledExactlyOnceWith('house-a', 10)
      finishOldPoll()
      await flushUi()
      expect(fetchLiveStateMock.mock.calls).toEqual([['house-a', 10], ['house-a', 20]])
      expect(fetchSongMock).toHaveBeenCalledExactlyOnceWith('house-a', 2)
      expect(host.textContent ?? '').toContain('เพลงผังสอง')
      expect(host.textContent ?? '').toContain('คิว 2 / 2')
      expect(host.textContent ?? '').not.toContain('ผังเดิมถูกปิดสิทธิ์')

      await vi.advanceTimersByTimeAsync(STUDENT_LIVE_POLL_MS)
      expect(fetchLiveStateMock.mock.calls).toEqual([['house-a', 10], ['house-a', 20], ['house-a', 20]])

      toggle.click()
      await vi.advanceTimersByTimeAsync(STUDENT_LIVE_POLL_MS)
      expect(fetchLiveStateMock).toHaveBeenCalledTimes(3)
    },
  )

  it('restarts following live if it was turned off and back on during a pending poll', async () => {
    let finishOldPoll!: (poll: StudentLivePollState) => void
    fetchLiveStateMock.mockReturnValueOnce(new Promise((resolve) => { finishOldPoll = resolve }))
    const host = await mountSeatReview()
    const toggle = host.querySelector<HTMLButtonElement>('[data-testid="live-follow-toggle"]')!

    toggle.click()
    await flushUi()
    toggle.click()
    await flushUi()
    toggle.click()
    await flushUi()
    expect(fetchLiveStateMock).toHaveBeenCalledExactlyOnceWith('house-a', 10)

    finishOldPoll(makePoll())
    await flushUi()
    expect(fetchLiveStateMock.mock.calls).toEqual([['house-a', 10], ['house-a', 10]])
    expect(fetchSongMock).toHaveBeenCalledExactlyOnceWith('house-a', 1)
  })

  it('keeps the new layout when the old live poll is still loading its song', async () => {
    const host = await mountSeatReview()
    let finishOldHome!: (home: StudentReviewHome) => void
    fetchHomeMock.mockReturnValueOnce(new Promise((resolve) => { finishOldHome = resolve }))
    fetchLiveStateMock.mockResolvedValueOnce(makePoll()).mockResolvedValue(
      makePoll({ layout_id: 20, my_seat_key: '1,1', song_id: 2, release_id: REL_2 }),
    )
    fetchSongMock.mockImplementation(async (_slug, id) => id === 2
      ? makeSheet({ title: 'เพลงผังสอง', layout_id: 20, my_seat_key: '1,1', release_id: REL_2 })
      : makeSheet())

    host.querySelector<HTMLButtonElement>('[data-testid="live-follow-toggle"]')!.click()
    await flushUi()
    expect(fetchHomeMock).toHaveBeenCalledTimes(2)
    expect(fetchSongMock).not.toHaveBeenCalled()
    const layoutSelect = host.querySelector<HTMLSelectElement>('select[aria-label="เลือกผังที่นั่ง"]')!
    layoutSelect.value = '20'
    layoutSelect.dispatchEvent(new Event('change'))
    await flushUi()

    expect(fetchLiveStateMock).toHaveBeenCalledExactlyOnceWith('house-a', 10)
    finishOldHome(makeHome())
    await flushUi()
    expect(layoutSelect.value).toBe('20')
    expect(fetchLiveStateMock.mock.calls).toEqual([['house-a', 10], ['house-a', 20]])
    expect(fetchSongMock).toHaveBeenCalledExactlyOnceWith('house-a', 2)
    expect(host.textContent ?? '').toContain('เพลงผังสอง')
  })

  it('reloads song on release_id mismatch, discards state on seat swap, handles stale & reconnect same-seq', async () => {
    fetchLiveStateMock.mockResolvedValueOnce(makePoll({ frame_index: 0, seq: 1 }))
    const host = await mountSeatReview()

    host.querySelector<HTMLButtonElement>('[data-testid="live-follow-toggle"]')!.click()
    await flushUi()
    expect(host.textContent ?? '').toContain('คิว 1 / 2')

    // 1. Release mismatch (REL_2) -> reloads home + song before applying frame_index 1
    fetchLiveStateMock.mockResolvedValueOnce(
      makePoll({ release_id: REL_2, frame_index: 1, seq: 2 }),
    )
    fetchHomeMock.mockResolvedValueOnce(
      makeHome({
        songs: [
          { id: 1, title: 'เพลงผังหนึ่ง v2', layout_id: 10, overview_enabled: true, release_id: REL_2 },
        ],
      }),
    )
    fetchSongMock.mockResolvedValueOnce(
      makeSheet({ title: 'เพลงผังหนึ่ง v2', release_id: REL_2 }),
    )
    vi.advanceTimersByTime(STUDENT_LIVE_POLL_MS)
    await flushUi()
    expect(host.textContent ?? '').toContain('เพลงผังหนึ่ง v2')
    expect(host.textContent ?? '').toContain('คิว 2 / 2')

    // 2. Stale (> 120s) shows banner & allows switching to self-practice
    fetchLiveStateMock.mockResolvedValueOnce(
      makePoll({ release_id: REL_2, frame_index: 1, seq: 2, is_stale: true }),
    )
    vi.advanceTimersByTime(STUDENT_LIVE_POLL_MS)
    await flushUi()
    expect(host.querySelector('[data-testid="live-stale-banner"]')).not.toBeNull()

    // 3. Recovery from stale with SAME seq=2 still syncs frame_index=0 (Finding #10 reconnect)
    fetchLiveStateMock.mockResolvedValueOnce(
      makePoll({ release_id: REL_2, frame_index: 0, seq: 2, is_stale: false }),
    )
    vi.advanceTimersByTime(STUDENT_LIVE_POLL_MS)
    await flushUi()
    expect(host.textContent ?? '').toContain('คิว 1 / 2')

    // 4. Seat swap (my_seat_key changes 0,0 -> 0,1) -> purges old cache & reloads new seat
    expect(localStorage.getItem(reviewCacheKey(301, 'house-a', 'song:1'))).not.toBeNull()
    fetchLiveStateMock.mockResolvedValueOnce(
      makePoll({ release_id: REL_2, my_seat_key: '0,1', frame_index: 1, seq: 3 }),
    )
    fetchHomeMock.mockResolvedValueOnce(
      makeHome({
        seats: { 10: 'B1' },
        seat_keys: { 10: '0,1' },
        songs: [
          { id: 1, title: 'เพลงผังหนึ่ง v2', layout_id: 10, overview_enabled: true, release_id: REL_2 },
        ],
      }),
    )
    fetchSongMock.mockResolvedValueOnce(
      makeSheet({ title: 'เพลงผังหนึ่ง v2', release_id: REL_2, my_seat_key: '0,1', seat_label: 'B1' }),
    )
    vi.advanceTimersByTime(STUDENT_LIVE_POLL_MS)
    await flushUi()
    expect(host.textContent ?? '').toContain('ที่นั่งของฉัน · B1')
    expect(host.textContent ?? '').toContain('คิว 2 / 2')
  })

  it('Finding #2 Gate: clears open overview on 60s recheck when revoked server-side while live poll stays 200', async () => {
    const host = await mountSeatReview()

    // Turn on live follow (loads song 1) and open overview
    host.querySelector<HTMLButtonElement>('[data-testid="live-follow-toggle"]')!.click()
    await flushUi()
    findButton(host, 'ดูภาพทั้งแสตน').click()
    await flushUi()
    expect(host.querySelector('[data-testid="student-overview-panel"]')).not.toBeNull()

    // Server revokes overview_enabled -> ?overview=true returns 403 while live poll keeps returning 200!
    fetchOverviewMock.mockRejectedValue(new StandApiError('ยังไม่มีสิทธิ์ดู', 403, 'ERR-STAND-FORBIDDEN'))
    fetchHomeMock.mockResolvedValue(
      makeHome({
        songs: [
          { id: 1, title: 'เพลงผังหนึ่ง', layout_id: 10, overview_enabled: false, release_id: REL_1 },
        ],
      }),
    )

    // Multiple 2s live polls succeed (200) -> MUST NOT reset/extend the 60s overview recheck timer!
    await vi.advanceTimersByTimeAsync(OVERVIEW_RECHECK_INTERVAL_MS)
    await flushUi()

    expect(fetchLiveStateMock.mock.calls.length).toBeGreaterThan(5)
    expect(host.querySelector('[data-testid="student-overview-panel"]')).toBeNull()
    expect(host.textContent ?? '').toContain('ภาพรวมทั้งแสตนถูกปิดสิทธิ์การเข้าถึงแล้ว')
    // Live cues remain visible because project is still in rehearsal
    expect(host.textContent ?? '').toContain('เพลงผังหนึ่ง')
  })

  it('clears all state, cache, and live polling when lockdown 403 hits during live follow or overview recheck', async () => {
    const host = await mountSeatReview()
    host.querySelector<HTMLButtonElement>('[data-testid="live-follow-toggle"]')!.click()
    await flushUi()
    expect(host.textContent ?? '').toContain('เพลงผังหนึ่ง')

    // Server locks down -> live poll returns 403 -> clears storage, home, sheet, and stops polling
    fetchLiveStateMock.mockRejectedValue(new StandApiError('งานอยู่ในสถานะล็อก', 403, 'ERR-STAND-FORBIDDEN'))
    await vi.advanceTimersByTimeAsync(STUDENT_LIVE_POLL_MS)
    await flushUi()

    expect(host.textContent ?? '').toContain('งานอยู่ในสถานะล็อก')
    expect(host.textContent ?? '').not.toContain('เพลงผังหนึ่ง')
    expect(localStorage.getItem(reviewCacheKey(301, 'house-a', 'home'))).toBeNull()

    const callsAfterRevoke = fetchLiveStateMock.mock.calls.length
    await vi.advanceTimersByTimeAsync(10_000)
    expect(fetchLiveStateMock.mock.calls.length).toBe(callsAfterRevoke)
  })

  it('supports practice speeds (0.5x..1.15x) with integer_beat_v1 timing and changed-only cue filter', async () => {
    const host = await mountSeatReview()
    const songSelect = host.querySelector<HTMLSelectElement>('select[aria-label="ใบเพลง"]')!
    songSelect.value = '1'
    songSelect.dispatchEvent(new Event('change'))
    await flushUi()

    // Default shows both cues (1: has move, 2: hold)
    expect(host.querySelectorAll('.sr-cue-li')).toHaveLength(2)

    // Enable changed-only filter -> shows only cue 1 (preserves 1-based numbering)
    const filterCheckbox = Array.from(host.querySelectorAll<HTMLInputElement>('input[type="checkbox"]')).find(
      (input) => (input.parentElement?.textContent ?? '').includes('กรองเฉพาะคิวที่เปลี่ยน'),
    )!
    filterCheckbox.checked = true
    filterCheckbox.dispatchEvent(new Event('change'))
    await flushUi()
    expect(host.querySelectorAll('.sr-cue-li')).toHaveLength(1)
    expect(host.querySelector('.sr-cue-li')?.textContent ?? '').toContain('1.')

    // Select 0.5x speed -> 4 beats @ 120 BPM = 2000ms * 2 = 4000ms before advancing to cue 2
    findButton(host, '0.5x').click()
    findButton(host, 'เล่นตามจังหวะ').click()
    await flushUi()

    vi.advanceTimersByTime(2500)
    await flushUi()
    expect(host.textContent ?? '').toContain('คิว 1 / 2')

    vi.advanceTimersByTime(1600)
    await flushUi()
    expect(host.textContent ?? '').toContain('คิว 2 / 2')
  })

  it('defines >= 44px touch targets on SeatReview practice speed buttons', () => {
    const vuePath = path.resolve(import.meta.dirname, '../views/stand/SeatReview.vue')
    const source = fs.readFileSync(vuePath, 'utf8')
    const speedRule = source.match(/\.sr-speed-btn\s*\{[\s\S]*?\}/)?.[0] ?? ''
    expect(speedRule).toContain('min-height: 44px;')
    expect(speedRule).toContain('min-width: 44px;')
  })
})
