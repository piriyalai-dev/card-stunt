/**
 * Student Live Sync & Open-Overview Authorization Recheck composable (Phase 5 Subphase 5D)
 * - Layout-scoped sequential adaptive polling GET /review/{slug}/live?layout_id={id} (2s active, 4s on 429)
 * - Reconnect sync even when seq is unchanged (Finding #10)
 * - Release pinning reload on release_id change (Finding #10) & seat swap discard on my_seat_key change (Finding #11)
 * - Finding #2 Gate: independent 60s / visibilitychange / online recheck of open ?overview=true
 *   (live poll 200 NEVER extends overview authorization!)
 */

import { onBeforeUnmount, onMounted, ref, watch, type ComputedRef, type Ref } from 'vue'
import {
  fetchStudentLiveState,
  fetchStudentReviewOverview,
  type StudentLivePollState,
  type StudentOverviewPayload,
  type StudentReviewHome,
  type StudentReviewSheet,
} from '@/services/stand/rehearsal'
import {
  getErrorStatus,
  isTerminalAuthError,
  purgeProjectReviewCache,
} from '@/services/stand/reviewCache'

export const STUDENT_LIVE_POLL_MS = 2_000
export const STUDENT_LIVE_RATE_LIMIT_BACKOFF_MS = 4_000
export const OVERVIEW_RECHECK_INTERVAL_MS = 60_000

export interface UseStudentLiveSyncOptions {
  slug: ComputedRef<string>
  currentUserId: () => number | null
  selectedLayoutId: Ref<number>
  song: Ref<number>
  index: Ref<number>
  home: Ref<StudentReviewHome | undefined>
  sheet: Ref<StudentReviewSheet | undefined>
  overview: Ref<StudentOverviewPayload | undefined>
  checkCacheExpiry: () => boolean
  onStopLocalPractice: () => void
  onApplyLiveCue: (poll: StudentLivePollState) => void
  onReloadForRelease: (poll: StudentLivePollState, isStalePoll: () => boolean) => Promise<void>
  onSeatChanged: (poll: StudentLivePollState, isStalePoll: () => boolean) => Promise<void>
  onTerminalAuthError: (err: unknown, userId: number, slug: string) => void
  onOverviewRevoked: (userId: number, slug: string) => Promise<void>
}

export function useStudentLiveSync(opts: UseStudentLiveSyncOptions) {
  const liveFollowEnabled = ref(false)
  const liveState = ref<StudentLivePollState | null>(null)
  const liveStale = ref(false)
  const liveConnectionLost = ref(false)
  const liveNotice = ref('')
  const overviewNotice = ref('')

  let pollGen = 0
  let overviewGen = 0
  let disposed = false
  let pollInFlight = false
  let overviewInFlight = false
  let lastAppliedSeq: number | null = null
  let needsForceSync = true
  let pollTimer: ReturnType<typeof setTimeout> | null = null
  let overviewTimer: ReturnType<typeof setInterval> | null = null

  function clearPollTimer(): void {
    if (pollTimer !== null) {
      clearTimeout(pollTimer)
      pollTimer = null
    }
  }

  function clearOverviewTimer(): void {
    if (overviewTimer !== null) {
      clearInterval(overviewTimer)
      overviewTimer = null
    }
  }

  function invalidateOverview(reasonNotice?: string): void {
    overviewGen += 1
    opts.overview.value = undefined
    if (reasonNotice !== undefined) {
      overviewNotice.value = reasonNotice
    }
  }

  function disableLiveFollow(): void {
    pollGen += 1
    liveFollowEnabled.value = false
    liveState.value = null
    liveStale.value = false
    liveConnectionLost.value = false
    liveNotice.value = ''
    lastAppliedSeq = null
    needsForceSync = true
    clearPollTimer()
  }

  function enableLiveFollow(): void {
    if (opts.checkCacheExpiry()) return
    const uid = opts.currentUserId()
    if (uid === null || !opts.slug.value || !opts.selectedLayoutId.value) return
    opts.onStopLocalPractice()
    pollGen += 1
    liveFollowEnabled.value = true
    liveStale.value = false
    liveConnectionLost.value = false
    liveNotice.value = ''
    lastAppliedSeq = null
    needsForceSync = true
    clearPollTimer()
    void runLivePollTick()
  }

  function toggleLiveFollow(): void {
    if (liveFollowEnabled.value) {
      disableLiveFollow()
    } else {
      enableLiveFollow()
    }
  }

  function scheduleNextPoll(delayMs = STUDENT_LIVE_POLL_MS): void {
    clearPollTimer()
    if (disposed || !liveFollowEnabled.value) return
    pollTimer = setTimeout(() => {
      pollTimer = null
      void runLivePollTick()
    }, delayMs)
  }

  async function runLivePollTick(): Promise<void> {
    if (disposed || !liveFollowEnabled.value) return
    if (opts.checkCacheExpiry()) {
      disableLiveFollow()
      return
    }
    if (typeof document !== 'undefined' && document.visibilityState === 'hidden') {
      scheduleNextPoll()
      return
    }
    if (typeof navigator !== 'undefined' && navigator.onLine === false) {
      liveConnectionLost.value = true
      needsForceSync = true
      scheduleNextPoll()
      return
    }
    if (pollInFlight) return

    const reqUserId = opts.currentUserId()
    const reqSlug = opts.slug.value
    const reqLayoutId = opts.selectedLayoutId.value
    if (reqUserId === null || !reqSlug || !reqLayoutId) {
      disableLiveFollow()
      return
    }

    const gen = pollGen
    const isStaleReq = () =>
      disposed ||
      !liveFollowEnabled.value ||
      gen !== pollGen ||
      opts.currentUserId() !== reqUserId ||
      opts.slug.value !== reqSlug ||
      opts.selectedLayoutId.value !== reqLayoutId

    pollInFlight = true
    let nextDelay = STUDENT_LIVE_POLL_MS

    try {
      const poll = await fetchStudentLiveState(reqSlug, reqLayoutId)
      if (isStaleReq()) return
      if (opts.checkCacheExpiry()) {
        disableLiveFollow()
        return
      }

      const wasDisconnected = liveConnectionLost.value
      const wasStale = liveStale.value
      liveConnectionLost.value = false
      liveState.value = poll
      liveStale.value = poll.is_stale

      if (wasDisconnected || (wasStale && !poll.is_stale)) {
        needsForceSync = true
      }

      // 1. Seat swap / unassignment guard (Finding #11)
      const knownHomeSeatKey = opts.home.value?.seat_keys?.[poll.layout_id]
      const knownSheetSeatKey =
        opts.sheet.value?.layout_id === poll.layout_id ? opts.sheet.value?.my_seat_key : undefined
      const seatChanged =
        (knownHomeSeatKey !== undefined && poll.my_seat_key !== knownHomeSeatKey) ||
        (knownSheetSeatKey !== undefined && poll.my_seat_key !== knownSheetSeatKey)

      if (seatChanged) {
        invalidateOverview()
        liveNotice.value = 'ที่นั่งของคุณถูกอัปเดต กำลังโหลดคิวของที่นั่งใหม่…'
        await opts.onSeatChanged(poll, isStaleReq)
        if (isStaleReq()) return
        lastAppliedSeq = poll.seq
        needsForceSync = false
        liveNotice.value = ''
        return
      }

      // 2. Inactive live state
      if (!poll.is_active || poll.song_id === null) {
        liveNotice.value = 'รอผู้กำกับเริ่มคิวซ้อมสด…'
        lastAppliedSeq = poll.seq
        needsForceSync = false
        return
      }

      if (poll.is_stale) {
        needsForceSync = true
        liveNotice.value =
          'สัญญาณจากผู้กำกับขาดหายเกิน 2 นาที — คุณสามารถสลับไปซ้อมเองต่อได้'
      } else {
        liveNotice.value = ''
      }

      // 3. Release pinning / song switch guard (Finding #10)
      const loadedSheet = opts.sheet.value
      const matchesLoaded =
        loadedSheet !== undefined &&
        opts.song.value === poll.song_id &&
        (loadedSheet.layout_id === undefined || loadedSheet.layout_id === poll.layout_id) &&
        loadedSheet.release_id === poll.release_id &&
        (loadedSheet.my_seat_key === undefined || loadedSheet.my_seat_key === poll.my_seat_key)

      if (!matchesLoaded) {
        invalidateOverview()
        await opts.onReloadForRelease(poll, isStaleReq)
        if (isStaleReq()) return
        lastAppliedSeq = poll.seq
        needsForceSync = false
        return
      }

      // 4. Apply cue (latest-wins; reconnect sync applies even when seq is unchanged!)
      if (
        needsForceSync ||
        poll.seq !== lastAppliedSeq ||
        opts.index.value !== poll.frame_index
      ) {
        opts.onApplyLiveCue(poll)
      }
      lastAppliedSeq = poll.seq
      needsForceSync = false
    } catch (err) {
      if (isStaleReq()) return
      const status = getErrorStatus(err)
      if (isTerminalAuthError(err)) {
        disableLiveFollow()
        opts.onTerminalAuthError(err, reqUserId, reqSlug)
        return
      }
      if (status === 429) {
        nextDelay = STUDENT_LIVE_RATE_LIMIT_BACKOFF_MS
        liveNotice.value = 'เชื่อมต่อถี่เกินกำหนด กำลังปรับรอบซิงก์อัตโนมัติ…'
      } else {
        liveConnectionLost.value = true
        needsForceSync = true
      }
    } finally {
      pollInFlight = false
      if (!isStaleReq()) {
        scheduleNextPoll(nextDelay)
      } else if (gen !== pollGen) {
        // A layout switch or re-enable can start its poll once the previous one settles.
        void runLivePollTick()
      }
    }
  }

  // ── Finding #2 Gate: Independent Open-Overview Recheck ─────────
  async function recheckOpenOverview(): Promise<void> {
    if (disposed || !opts.overview.value || overviewInFlight) return
    if (opts.checkCacheExpiry()) {
      disableLiveFollow()
      return
    }
    if (typeof navigator !== 'undefined' && navigator.onLine === false) return

    const reqUserId = opts.currentUserId()
    const reqSlug = opts.slug.value
    const reqSong = opts.song.value
    const reqReleaseId = opts.sheet.value?.release_id ?? null
    const reqSeatKey = opts.sheet.value?.my_seat_key ?? null
    if (reqUserId === null || !reqSlug || !reqSong) return

    const oGen = ++overviewGen
    const isStaleOverview = () =>
      disposed ||
      oGen !== overviewGen ||
      opts.currentUserId() !== reqUserId ||
      opts.slug.value !== reqSlug ||
      opts.song.value !== reqSong ||
      (opts.sheet.value?.release_id ?? null) !== reqReleaseId ||
      (opts.sheet.value?.my_seat_key ?? null) !== reqSeatKey

    overviewInFlight = true
    try {
      const fresh = await fetchStudentReviewOverview(reqSlug, reqSong)
      if (isStaleOverview()) return

      // Reject response if release_id or my_seat drifted
      if (
        (fresh.release_id !== undefined && reqReleaseId !== null && fresh.release_id !== reqReleaseId) ||
        (fresh.my_seat !== undefined && reqSeatKey !== null && fresh.my_seat !== reqSeatKey)
      ) {
        opts.overview.value = undefined
        return
      }
      opts.overview.value = fresh
    } catch (err) {
      if (isStaleOverview()) return
      const status = getErrorStatus(err)
      if (status === 401 || status === 404) {
        disableLiveFollow()
        opts.onTerminalAuthError(err, reqUserId, reqSlug)
        return
      }
      if (status === 403) {
        // Immediately drop open overview & purge cached entries, then recheck home authorization
        opts.overview.value = undefined
        purgeProjectReviewCache(reqUserId, reqSlug)
        overviewNotice.value = 'ภาพรวมทั้งแสตนถูกปิดสิทธิ์การเข้าถึงแล้ว'
        await opts.onOverviewRevoked(reqUserId, reqSlug)
      }
    } finally {
      overviewInFlight = false
    }
  }

  function syncOverviewTimer(): void {
    clearOverviewTimer()
    if (disposed || !opts.overview.value) return
    overviewTimer = setInterval(() => {
      void recheckOpenOverview()
    }, OVERVIEW_RECHECK_INTERVAL_MS)
  }

  function onVisibilityChange(): void {
    if (typeof document === 'undefined' || document.visibilityState !== 'visible') return
    if (liveFollowEnabled.value) {
      needsForceSync = true
      void runLivePollTick()
    }
    if (opts.overview.value) {
      void recheckOpenOverview()
    }
  }

  function onOnline(): void {
    if (liveFollowEnabled.value) {
      needsForceSync = true
      void runLivePollTick()
    }
    if (opts.overview.value) {
      void recheckOpenOverview()
    }
  }

  watch(
    () => Boolean(opts.overview.value),
    (isOpen) => {
      if (isOpen) {
        overviewNotice.value = ''
        syncOverviewTimer()
      } else {
        clearOverviewTimer()
      }
    },
  )

  // Switch layout while live follow is on -> discard stale poll/overview & poll new layout immediately
  watch(opts.selectedLayoutId, (nextLid, prevLid) => {
    if (prevLid !== undefined && nextLid !== prevLid) {
      invalidateOverview()
      if (liveFollowEnabled.value) {
        pollGen += 1
        liveState.value = null
        liveStale.value = false
        liveConnectionLost.value = false
        lastAppliedSeq = null
        needsForceSync = true
        clearPollTimer()
        if (nextLid > 0) {
          void runLivePollTick()
        } else {
          disableLiveFollow()
        }
      }
    }
  })

  onMounted(() => {
    if (typeof document !== 'undefined') {
      document.addEventListener('visibilitychange', onVisibilityChange)
    }
    if (typeof window !== 'undefined') {
      window.addEventListener('online', onOnline)
    }
  })

  onBeforeUnmount(() => {
    disposed = true
    pollGen += 1
    overviewGen += 1
    clearPollTimer()
    clearOverviewTimer()
    if (typeof document !== 'undefined') {
      document.removeEventListener('visibilitychange', onVisibilityChange)
    }
    if (typeof window !== 'undefined') {
      window.removeEventListener('online', onOnline)
    }
  })

  return {
    liveFollowEnabled,
    liveState,
    liveStale,
    liveConnectionLost,
    liveNotice,
    overviewNotice,
    enableLiveFollow,
    disableLiveFollow,
    toggleLiveFollow,
    invalidateOverview,
    recheckOpenOverview,
  }
}
