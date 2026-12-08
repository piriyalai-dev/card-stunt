/**
 * Live Conductor state machine composable (Phase 5 Subphase 5B)
 * - Snapshot-first & atomic release pinning via GET /layouts/{layout}/songs/{song}/release (API-SPEC §4.9)
 * - 2 modes: Manual Step / Hold (+ local 1-2-3-4 Count-in) & Local Auto-BPM (discrete cue-only >= 500ms throttle)
 * - 30s heartbeat (preserving seq), 2s observer polling, full 409 conflict & 429 backoff handling
 */

import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { computeStandPermissions } from '@/composables/stand/useRehearsalWorkspace'
import {
  buildSnapshotLayout,
  computeCueDurationMs,
  extractStandErrorCode,
  isLiveController,
} from '@/lib/stand/liveHelpers'
import {
  LookaheadMetronome,
  type AudioContextLike,
  type MetronomeAudioState,
} from '@/lib/stand/metronome'
import { beatsPerBar } from '@/lib/stand/timelineCompiler'
import { useWakeLock } from '@/lib/wakeLock'
import { listLayouts } from '@/services/stand/layouts'
import { getProject } from '@/services/stand/projects'
import {
  fetchDashboard,
  fetchLiveState,
  fetchPublishedRelease,
  sendLiveHeartbeat,
  updateLiveState,
  type Dashboard,
  type DashboardSong,
  type LiveMode,
  type LiveState,
  type PublishedReleaseSnapshot,
} from '@/services/stand/rehearsal'
import { getErrorStatus } from '@/services/stand/reviewCache'
import { useAuthStore } from '@/stores/auth'
import type { StandLayout, StandProject } from '@/types/stand'

export const LIVE_WRITE_THROTTLE_MS = 500
export const LIVE_HEARTBEAT_INTERVAL_MS = 30_000
export const LIVE_OBSERVER_POLL_MS = 2_000
export const LIVE_RATE_LIMIT_BACKOFF_MS = 4_000
export const LIVE_PROJECT_REFRESH_MS = 30_000

export interface StudentAccessWarning {
  kind: 'blocked' | 'unknown'
  title: string
  detail: string
}

export interface PendingLiveWrite {
  song_id: number | null
  expected_release_id: string | null
  frame_index: number
  is_active: boolean
  mode: LiveMode
  takeover: boolean
}

export interface TakeoverPromptState {
  controllerName: string
  pendingAction: PendingLiveWrite
}

export interface UseLiveConductorOptions {
  projectId: number
  initialLayoutId?: number
  createAudioContext?: () => AudioContextLike | null
}

function clampIndex(index: number, length: number): number {
  if (length <= 0) return 0
  return Math.max(0, Math.min(length - 1, Math.trunc(index)))
}

export function useLiveConductor(options: UseLiveConductorOptions) {
  const auth = useAuthStore()
  const wakeLock = useWakeLock()

  const project = ref<StandProject | null>(null)
  const layouts = ref<StandLayout[]>([])
  const layoutId = ref<number>(0)
  const dashboard = ref<Dashboard | null>(null)
  const liveState = ref<LiveState | null>(null)
  const selectedSongId = ref<number>(0)
  const snapshot = ref<PublishedReleaseSnapshot | null>(null)
  const activeCueIndex = ref<number>(0)

  const controlMode = ref<'manual' | 'auto'>('manual')
  const autoRunning = ref<boolean>(false)
  const loading = ref<boolean>(false)
  const snapshotLoading = ref<boolean>(false)
  const writeBusy = ref<boolean>(false)

  const errorMsg = ref<string>('')
  const statusMsg = ref<string>('')
  const observerNotice = ref<string>('')
  const releaseMismatchNotice = ref<string>('')
  const writesDisabledNotice = ref<string>('')
  const takeoverPrompt = ref<TakeoverPromptState | null>(null)

  const countInActive = ref<boolean>(false)
  const countInBeat = ref<number>(0)
  const countInTotal = ref<number>(0)
  const metronomeAudioState = ref<MetronomeAudioState>('running')
  const projectRefreshFailed = ref<boolean>(false)
  const accessNowMs = ref<number>(Date.now())

  // ── Computed ───────────────────────────────────────────────────
  const layout = computed<StandLayout | null>(
    () => layouts.value.find((l) => l.id === layoutId.value) ?? null,
  )
  const snapshotLayout = computed<StandLayout | null>(() =>
    snapshot.value ? buildSnapshotLayout(snapshot.value, layout.value) : layout.value,
  )
  const permissions = computed(() =>
    computeStandPermissions({
      isAdmin: auth.isAdmin,
      role: project.value?.my_role,
      lifecycle: project.value?.lifecycle,
    }),
  )
  const canRunLive = computed(() => permissions.value.canRunLive)
  const publishedSongs = computed<DashboardSong[]>(() =>
    (dashboard.value?.songs ?? []).filter((s) => s.published && Boolean(s.release_id)),
  )
  const unpublishedSongCount = computed(
    () => (dashboard.value?.songs.length ?? 0) - publishedSongs.value.length,
  )
  const isController = computed(() => isLiveController(liveState.value, auth.user?.id ?? null))
  const isObserver = computed(() =>
    Boolean(liveState.value?.is_active && !liveState.value.is_stale && !isController.value),
  )
  const cues = computed(() => snapshot.value?.sheet.cues ?? [])
  const currentCue = computed(() => cues.value[activeCueIndex.value] ?? null)
  const nextCue = computed(() => cues.value[activeCueIndex.value + 1] ?? null)
  const currentFrameColors = computed<Record<string, string>>(
    () => snapshot.value?.frames[activeCueIndex.value] ?? {},
  )
  const nextFrameColors = computed<Record<string, string>>(
    () => snapshot.value?.frames[activeCueIndex.value + 1] ?? {},
  )
  const totalDurationMs = computed(() => {
    const snap = snapshot.value
    if (!snap || !snap.sheet.cues.length) return 0
    let sum = 0
    for (let i = 0; i < snap.sheet.cues.length; i += 1) {
      sum += computeCueDurationMs(snap.sheet.cues, i, snap.sheet.bpm, snap.timing_mode, 1)
    }
    return sum
  })

  const studentAccessWarning = computed<StudentAccessWarning | null>(() => {
    if (projectRefreshFailed.value) {
      return {
        kind: 'unknown',
        title: 'ไม่สามารถตรวจสอบสถานะสิทธิ์เข้าถึงของนักเรียนล่าสุดได้',
        detail:
          'กรุณาตรวจสอบสถานะงานและช่วงเวลาเปิดให้นักเรียนดูในหน้าตั้งค่างาน (ข้อมูลล่าสุดอาจเปลี่ยนแปลงแล้ว)',
      }
    }
    const proj = project.value
    if (!proj) return null
    if (proj.lifecycle === 'preparation') {
      return {
        kind: 'blocked',
        title: 'นักเรียนยังไม่สามารถเปิดดูคิวบนมือถือได้ (งานอยู่ในช่วงเตรียมงาน)',
        detail:
          'ผู้กำกับยังซ้อมคิวได้ตามปกติ แต่นักเรียนจะได้สถานะปิดกั้นจนกว่าหัวหน้างานจะเปิดช่วงซ้อมในตั้งค่างาน',
      }
    }
    if (proj.lifecycle === 'lockdown') {
      return {
        kind: 'blocked',
        title: 'นักเรียนถูกปิดกั้นการดูคิวบนมือถือชั่วคราว (โหมดล็อกก่อนแสดง)',
        detail:
          'หน้าจอมือถือนักเรียน (/stand/e/…) ถูกล็อกไว้ตามสถานะงานปัจจุบัน หากต้องการให้นักเรียนติดตามคิวสดให้หัวหน้างานสลับสถานะในตั้งค่างาน',
      }
    }
    const now = accessNowMs.value
    const startMs = proj.viewer_access_start ? Date.parse(proj.viewer_access_start) : Number.NaN
    const endMs = proj.viewer_access_end ? Date.parse(proj.viewer_access_end) : Number.NaN
    if (Number.isFinite(startMs) && now < startMs) {
      return {
        kind: 'blocked',
        title: 'ยังไม่ถึงเวลาเปิดให้นักเรียนดูคิวบนมือถือ',
        detail: 'งานตั้งช่วงเวลาเปิดให้เข้าถึงไว้ในอนาคต นักเรียนจะเริ่มเปิดดูได้เมื่อถึงเวลาที่กำหนด',
      }
    }
    if (Number.isFinite(endMs) && now > endMs) {
      return {
        kind: 'blocked',
        title: 'หมดเวลาช่วงเปิดให้นักเรียนดูคิวบนมือถือแล้ว',
        detail: 'เกินกำหนดเวลาเข้าถึงของนักเรียน นักเรียนจะถูกปฏิเสธการเข้าถึงจนกว่าจะปรับช่วงเวลาในตั้งค่างาน',
      }
    }
    return null
  })

  // ── Internal timers & request generations ──────────────────────
  let layoutGen = 0
  let snapshotGen = 0
  let disposed = false
  let writeInFlight = false
  let lastWriteStartedAt = 0
  let rateLimitUntil = 0
  let pendingWrite: PendingLiveWrite | null = null

  let throttleTimer: ReturnType<typeof setTimeout> | null = null
  let autoTimer: ReturnType<typeof setTimeout> | null = null
  let heartbeatTimer: ReturnType<typeof setInterval> | null = null
  let observerTimer: ReturnType<typeof setTimeout> | null = null
  let observerInFlight = false
  let projectRefreshTimer: ReturnType<typeof setInterval> | null = null
  let accessBoundaryTimer: ReturnType<typeof setTimeout> | null = null
  let projectRefreshInFlight: Promise<void> | null = null
  let lastProjectRefreshAt = 0
  let projectRefreshGen = 0

  let metronome: LookaheadMetronome | null = null
  let countInMetronome: LookaheadMetronome | null = null

  function currentUid(): number | null {
    return auth.user?.id ?? null
  }

  function isStaleGen(gen: number, uid: number | null): boolean {
    return disposed || gen !== layoutGen || currentUid() !== uid
  }

  function clearThrottleTimer(): void {
    if (throttleTimer !== null) {
      clearTimeout(throttleTimer)
      throttleTimer = null
    }
  }

  function clearAutoTimer(): void {
    if (autoTimer !== null) {
      clearTimeout(autoTimer)
      autoTimer = null
    }
  }

  function stopHeartbeat(): void {
    if (heartbeatTimer !== null) {
      clearInterval(heartbeatTimer)
      heartbeatTimer = null
    }
  }

  function stopObserverPolling(): void {
    if (observerTimer !== null) {
      clearTimeout(observerTimer)
      observerTimer = null
    }
  }

  function clearAccessBoundaryTimer(): void {
    if (accessBoundaryTimer !== null) {
      clearTimeout(accessBoundaryTimer)
      accessBoundaryTimer = null
    }
  }

  function stopProjectRefreshLoop(): void {
    if (projectRefreshTimer !== null) {
      clearInterval(projectRefreshTimer)
      projectRefreshTimer = null
    }
    clearAccessBoundaryTimer()
  }

  function scheduleAccessBoundaryCheck(proj: StandProject | null): void {
    clearAccessBoundaryTimer()
    if (disposed || !proj) return
    const now = Date.now()
    accessNowMs.value = now
    const candidates: number[] = []
    for (const raw of [proj.viewer_access_start, proj.viewer_access_end]) {
      if (!raw) continue
      const ms = Date.parse(raw)
      if (Number.isFinite(ms) && ms > now) {
        candidates.push(ms - now + 1)
      }
    }
    if (!candidates.length) return
    const nextDelay = Math.min(...candidates)
    const MAX_TIMEOUT_MS = 2_147_483_647
    if (nextDelay > MAX_TIMEOUT_MS) return
    accessBoundaryTimer = setTimeout(() => {
      accessBoundaryTimer = null
      accessNowMs.value = Date.now()
      scheduleAccessBoundaryCheck(project.value)
    }, nextDelay)
  }

  function refreshProjectStatus(opts?: { force?: boolean }): Promise<void> {
    if (disposed) return Promise.resolve()
    const now = Date.now()
    if (!opts?.force && lastProjectRefreshAt > 0 && now - lastProjectRefreshAt < LIVE_PROJECT_REFRESH_MS) {
      return projectRefreshInFlight ?? Promise.resolve()
    }
    if (projectRefreshInFlight) return projectRefreshInFlight

    const gen = layoutGen
    const pGen = ++projectRefreshGen
    const uid = currentUid()
    lastProjectRefreshAt = now

    let req: Promise<void> | null = null
    req = (async () => {
      try {
        const latest = await getProject(options.projectId)
        if (disposed || isStaleGen(gen, uid) || pGen !== projectRefreshGen) return
        project.value = latest
        projectRefreshFailed.value = false
        scheduleAccessBoundaryCheck(latest)
      } catch {
        if (disposed || isStaleGen(gen, uid) || pGen !== projectRefreshGen) return
        projectRefreshFailed.value = true
      } finally {
        if (projectRefreshInFlight === req) {
          projectRefreshInFlight = null
        }
      }
    })()

    projectRefreshInFlight = req
    return req
  }

  function startProjectRefreshLoop(): void {
    if (projectRefreshTimer !== null || disposed) return
    projectRefreshTimer = setInterval(() => {
      if (typeof document !== 'undefined' && document.visibilityState === 'hidden') return
      if (typeof navigator !== 'undefined' && navigator.onLine === false) return
      void refreshProjectStatus()
    }, LIVE_PROJECT_REFRESH_MS)
  }

  function stopCountIn(): void {
    countInActive.value = false
    countInBeat.value = 0
    countInTotal.value = 0
    if (countInMetronome) {
      countInMetronome.stop()
    }
  }

  function stopAutoBpm(): void {
    autoRunning.value = false
    clearAutoTimer()
    if (metronome) {
      metronome.stop()
    }
  }

  function clearAllPendingWrites(): void {
    pendingWrite = null
    clearThrottleTimer()
  }

  function clearFeedback(): void {
    errorMsg.value = ''
    statusMsg.value = ''
  }

  function syncBackgroundLoops(): void {
    if (disposed || !layoutId.value) {
      stopHeartbeat()
      stopObserverPolling()
      return
    }
    if (isController.value) {
      stopObserverPolling()
      startHeartbeat()
    } else {
      stopHeartbeat()
      scheduleObserverPoll()
    }
  }

  // ── Snapshot-first loader (NEVER uses draft GET /songs/{song}) ─
  async function loadSnapshot(
    songId: number,
    opts?: {
      preserveIndex?: number | null
      expectedLiveReleaseId?: string | null
      preserveNotice?: boolean
    },
  ): Promise<PublishedReleaseSnapshot | null> {
    const lid = layoutId.value
    const lGen = layoutGen
    const uid = currentUid()
    const sGen = ++snapshotGen
    selectedSongId.value = songId
    if (!opts?.preserveNotice) {
      releaseMismatchNotice.value = ''
    }

    if (!lid || !songId) {
      snapshot.value = null
      activeCueIndex.value = 0
      return null
    }

    snapshotLoading.value = true
    try {
      const snap = await fetchPublishedRelease(lid, songId)
      if (isStaleGen(lGen, uid) || sGen !== snapshotGen) return null
      snapshot.value = snap
      const targetIdx =
        opts?.preserveIndex !== undefined && opts.preserveIndex !== null
          ? opts.preserveIndex
          : 0
      activeCueIndex.value = clampIndex(targetIdx, snap.sheet.cues.length)
      if (
        opts?.expectedLiveReleaseId &&
        snap.release_id !== opts.expectedLiveReleaseId
      ) {
        releaseMismatchNotice.value =
          'ฉบับเผยแพร่ล่าสุดของเพลงไม่ตรงกับคิวที่กำลังรันสด — กรุณาตรวจสอบก่อนสั่งคิวใหม่'
      }
      return snap
    } catch (err) {
      if (isStaleGen(lGen, uid) || sGen !== snapshotGen) return null
      snapshot.value = null
      activeCueIndex.value = 0
      errorMsg.value = (err as Error).message || 'ไม่สามารถโหลด Snapshot เผยแพร่ของเพลงนี้ได้'
      return null
    } finally {
      if (!isStaleGen(lGen, uid) && sGen === snapshotGen) {
        snapshotLoading.value = false
      }
    }
  }

  async function refreshLiveAndSync(gen: number, uid: number | null): Promise<LiveState | null> {
    const lid = layoutId.value
    if (!lid) return null
    try {
      const next = await fetchLiveState(lid)
      if (isStaleGen(gen, uid)) return null
      liveState.value = next
      if (next.is_active && next.song_id != null) {
        if (
          selectedSongId.value !== next.song_id ||
          !snapshot.value ||
          snapshot.value.song_id !== next.song_id ||
          snapshot.value.release_id !== next.release_id
        ) {
          await loadSnapshot(next.song_id, {
            preserveIndex: next.frame_index,
            expectedLiveReleaseId: next.release_id,
          })
        } else {
          activeCueIndex.value = clampIndex(next.frame_index, snapshot.value.sheet.cues.length)
        }
      }
      syncBackgroundLoops()
      return next
    } catch (err) {
      if (isStaleGen(gen, uid)) return null
      errorMsg.value = (err as Error).message || 'ไม่สามารถอ่านสถานะคุมซ้อมสดได้'
      return null
    }
  }

  // ── Conflict & error handling ──────────────────────────────────
  async function handleLiveError(
    err: unknown,
    failedAction: PendingLiveWrite | null,
    gen: number,
    uid: number | null,
  ): Promise<void> {
    if (isStaleGen(gen, uid)) return
    clearAllPendingWrites()
    stopAutoBpm()
    stopCountIn()

    const code = extractStandErrorCode(err)
    const status = getErrorStatus(err)

    if (code === 'ERR-STAND-LIVE-CONTROLLED-BY-OTHER') {
      stopHeartbeat()
      const latest = await refreshLiveAndSync(gen, uid)
      if (isStaleGen(gen, uid)) return
      const controllerName = latest?.controller_name || 'ผู้กำกับท่านอื่น'
      observerNotice.value = `ขณะนี้ ${controllerName} กำลังคุมซ้อมสดอยู่`
      if (failedAction) {
        takeoverPrompt.value = {
          controllerName,
          pendingAction: failedAction,
        }
      }
      return
    }

    if (code === 'ERR-STAND-LIVE-RELEASE-MISMATCH') {
      stopHeartbeat()
      takeoverPrompt.value = null
      const mismatchMsg =
        'เพลงนี้ถูกเผยแพร่ฉบับใหม่แล้ว กำลังโหลด Snapshot ล่าสุด — กรุณาตรวจสอบก่อนเริ่มคุมสดอีกครั้ง'
      releaseMismatchNotice.value = mismatchMsg
      const latest = await refreshLiveAndSync(gen, uid)
      if (isStaleGen(gen, uid)) return
      const reloadSongId =
        failedAction?.song_id ?? latest?.song_id ?? selectedSongId.value
      if (reloadSongId) {
        await loadSnapshot(reloadSongId, {
          preserveIndex: latest?.is_active && latest.song_id === reloadSongId ? latest.frame_index : 0,
          preserveNotice: true,
        })
      }
      if (!isStaleGen(gen, uid)) {
        releaseMismatchNotice.value = mismatchMsg
      }
      return
    }

    if (code === 'ERR-STAND-LIVE-SEQ-CONFLICT') {
      stopHeartbeat()
      takeoverPrompt.value = null
      controlMode.value = 'manual'
      observerNotice.value =
        'มีคำสั่งคุมซ้อมสดใหม่จากหน้าจออื่น (seq เปลี่ยน) — สลับเป็นโหมดดูสถานะล่าสุดแล้ว'
      await refreshLiveAndSync(gen, uid)
      return
    }

    if (code === 'ERR-STAND-V1-WRITES-DISABLED') {
      stopHeartbeat()
      writesDisabledNotice.value = 'ระบบกำลังอัปเกรด — การคุมซ้อมสดถูกปิดชั่วคราว'
      return
    }

    if (code === 'ERR-STAND-RATE-LIMITED' || status === 429) {
      rateLimitUntil = Date.now() + LIVE_RATE_LIMIT_BACKOFF_MS
      errorMsg.value = 'ส่งคำสั่งถี่เกินกำหนด ระบบพักการส่งคำสั่งชั่วคราว'
      return
    }

    if (status === 401 || status === 403 || status === 404) {
      stopHeartbeat()
      stopObserverPolling()
    }

    errorMsg.value = (err as Error).message || 'ไม่สามารถส่งคำสั่งคุมซ้อมสดได้'
  }

  // ── Coalescing throttled write queue (>= 500ms, at-most-one in-flight) ──
  function schedulePendingFlush(immediate: boolean): void {
    clearThrottleTimer()
    if (disposed || !pendingWrite || writeInFlight) return

    const now = Date.now()
    const backoffWait = Math.max(0, rateLimitUntil - now)
    const throttleWait = immediate
      ? 0
      : Math.max(0, lastWriteStartedAt + LIVE_WRITE_THROTTLE_MS - now)
    const delay = Math.max(backoffWait, throttleWait)

    if (delay <= 0) {
      void flushPendingWrite()
      return
    }

    throttleTimer = setTimeout(() => {
      throttleTimer = null
      void flushPendingWrite()
    }, delay)
  }

  async function flushPendingWrite(): Promise<void> {
    if (disposed || writeInFlight || !pendingWrite) return
    const lid = layoutId.value
    if (!lid || !canRunLive.value) {
      pendingWrite = null
      return
    }

    const gen = layoutGen
    const uid = currentUid()
    const target = pendingWrite
    pendingWrite = null

    writeInFlight = true
    writeBusy.value = true
    lastWriteStartedAt = Date.now()

    try {
      const currentLive = liveState.value
      const expectedReleaseId = target.is_active
        ? target.expected_release_id
        : (currentLive?.is_active ? currentLive.release_id : target.expected_release_id)

      const updated = await updateLiveState(lid, {
        song_id: target.is_active ? target.song_id : null,
        expected_release_id: expectedReleaseId,
        frame_index: target.is_active ? target.frame_index : 0,
        is_active: target.is_active,
        mode: target.mode,
        expected_seq: currentLive?.seq ?? 0,
        takeover: target.takeover,
      })
      if (isStaleGen(gen, uid)) return

      liveState.value = updated
      takeoverPrompt.value = null
      observerNotice.value = ''
      releaseMismatchNotice.value = ''
      writesDisabledNotice.value = ''
      errorMsg.value = ''

      if (updated.is_active && !pendingWrite && snapshot.value) {
        activeCueIndex.value = clampIndex(updated.frame_index, snapshot.value.sheet.cues.length)
      }
      if (!updated.is_active) {
        statusMsg.value = 'หยุดการคุมซ้อมสดแล้ว'
      }
      syncBackgroundLoops()
    } catch (err) {
      await handleLiveError(err, target, gen, uid)
    } finally {
      writeInFlight = false
      writeBusy.value = false
      // Scope changes clear old queued writes. A new layout may queue while this PUT is in flight.
      const nextQueued = pendingWrite as PendingLiveWrite | null
      if (nextQueued) {
        schedulePendingFlush(!nextQueued.is_active)
      }
    }
  }

  function enqueueLiveWrite(write: PendingLiveWrite, opts?: { immediate?: boolean }): void {
    if (!canRunLive.value || disposed) return
    pendingWrite = write
    schedulePendingFlush(Boolean(opts?.immediate))
  }

  // ── 30s Heartbeat (does NOT increment seq) ─────────────────────
  function startHeartbeat(): void {
    if (heartbeatTimer !== null || disposed) return
    heartbeatTimer = setInterval(() => {
      void sendHeartbeatTick()
    }, LIVE_HEARTBEAT_INTERVAL_MS)
  }

  async function sendHeartbeatTick(): Promise<void> {
    if (disposed || writeInFlight || pendingWrite !== null) return
    const lid = layoutId.value
    const live = liveState.value
    if (!lid || !live || !live.is_active || !live.release_id || !isController.value) {
      stopHeartbeat()
      return
    }
    const gen = layoutGen
    const uid = currentUid()
    try {
      const res = await sendLiveHeartbeat(lid, {
        expected_seq: live.seq,
        expected_release_id: live.release_id,
      })
      if (isStaleGen(gen, uid)) return
      if (liveState.value && liveState.value.seq === res.seq) {
        liveState.value = {
          ...liveState.value,
          heartbeat_at: res.heartbeat_at,
          is_stale: false,
        }
      }
    } catch (err) {
      await handleLiveError(err, null, gen, uid)
    }
  }

  // ── 2s Observer Polling ────────────────────────────────────────
  function scheduleObserverPoll(): void {
    stopObserverPolling()
    if (disposed || !layoutId.value || isController.value) return
    observerTimer = setTimeout(() => {
      observerTimer = null
      void runObserverPollTick()
    }, LIVE_OBSERVER_POLL_MS)
  }

  async function runObserverPollTick(): Promise<void> {
    if (disposed || isController.value || !layoutId.value) return
    if (typeof document !== 'undefined' && document.visibilityState === 'hidden') {
      scheduleObserverPoll()
      return
    }
    if (typeof navigator !== 'undefined' && navigator.onLine === false) {
      scheduleObserverPoll()
      return
    }
    if (observerInFlight) {
      scheduleObserverPoll()
      return
    }
    const gen = layoutGen
    const uid = currentUid()
    observerInFlight = true
    try {
      await refreshLiveAndSync(gen, uid)
    } finally {
      observerInFlight = false
      if (!isStaleGen(gen, uid) && !isController.value) {
        scheduleObserverPoll()
      }
    }
  }

  // ── Conductor Controls ─────────────────────────────────────────
  async function load(): Promise<void> {
    const gen = ++layoutGen
    const uid = currentUid()
    stopAutoBpm()
    stopCountIn()
    stopHeartbeat()
    stopObserverPolling()
    clearAllPendingWrites()
    clearFeedback()
    observerNotice.value = ''
    releaseMismatchNotice.value = ''
    writesDisabledNotice.value = ''
    takeoverPrompt.value = null
    loading.value = true

    try {
      const [proj, layoutList] = await Promise.all([
        getProject(options.projectId),
        listLayouts(options.projectId),
      ])
      if (isStaleGen(gen, uid)) return
      project.value = proj
      projectRefreshFailed.value = false
      lastProjectRefreshAt = Date.now()
      scheduleAccessBoundaryCheck(proj)
      startProjectRefreshLoop()
      layouts.value = layoutList
      const preferred =
        options.initialLayoutId && layoutList.some((l) => l.id === options.initialLayoutId)
          ? options.initialLayoutId
          : (layoutList[0]?.id ?? 0)
      if (preferred) {
        await loadLayoutWorkspace(preferred, gen, uid)
      } else {
        layoutId.value = 0
        dashboard.value = null
        liveState.value = null
        snapshot.value = null
      }
    } catch (err) {
      if (isStaleGen(gen, uid)) return
      errorMsg.value = (err as Error).message || 'ไม่สามารถโหลดข้อมูลห้องคุมซ้อมสดได้'
    } finally {
      if (!isStaleGen(gen, uid)) {
        loading.value = false
      }
    }
  }

  async function loadLayoutWorkspace(lid: number, gen: number, uid: number | null): Promise<void> {
    layoutId.value = lid
    dashboard.value = null
    liveState.value = null
    snapshot.value = null
    activeCueIndex.value = 0
    selectedSongId.value = 0

    const [dash, live] = await Promise.all([fetchDashboard(lid), fetchLiveState(lid)])
    if (isStaleGen(gen, uid)) return
    dashboard.value = dash
    liveState.value = live

    if (live.is_active && live.song_id != null) {
      await loadSnapshot(live.song_id, {
        preserveIndex: live.frame_index,
        expectedLiveReleaseId: live.release_id,
      })
      if (isStaleGen(gen, uid)) return
      if (!isController.value && !live.is_stale) {
        observerNotice.value = `ขณะนี้ ${live.controller_name || 'ผู้กำกับท่านอื่น'} กำลังคุมซ้อมสดอยู่`
      }
    } else {
      const firstPublished = dash.songs.find((s) => s.published && Boolean(s.release_id))
      if (firstPublished) {
        await loadSnapshot(firstPublished.id, { preserveIndex: 0 })
      }
    }
    if (!isStaleGen(gen, uid)) {
      syncBackgroundLoops()
    }
  }

  async function selectLayout(nextLayoutId: number): Promise<void> {
    if (nextLayoutId === layoutId.value) return
    const gen = ++layoutGen
    const uid = currentUid()
    stopAutoBpm()
    stopCountIn()
    stopHeartbeat()
    stopObserverPolling()
    clearAllPendingWrites()
    clearFeedback()
    observerNotice.value = ''
    releaseMismatchNotice.value = ''
    writesDisabledNotice.value = ''
    takeoverPrompt.value = null
    loading.value = true
    try {
      await loadLayoutWorkspace(nextLayoutId, gen, uid)
    } catch (err) {
      if (isStaleGen(gen, uid)) return
      errorMsg.value = (err as Error).message || 'ไม่สามารถสลับผังคุมซ้อมสดได้'
    } finally {
      if (!isStaleGen(gen, uid)) {
        loading.value = false
      }
    }
  }

  async function selectSong(songId: number): Promise<void> {
    stopAutoBpm()
    stopCountIn()
    controlMode.value = 'manual'
    clearFeedback()
    const snap = await loadSnapshot(songId, { preserveIndex: 0 })
    if (!snap) return
    if (isController.value && canRunLive.value && snap.sheet.cues.length > 0) {
      enqueueLiveWrite(
        {
          song_id: snap.song_id,
          expected_release_id: snap.release_id,
          frame_index: 0,
          is_active: true,
          mode: 'manual',
          takeover: false,
        },
        { immediate: true },
      )
    }
  }

  function startLive(opts?: { takeover?: boolean; mode?: LiveMode }): void {
    const snap = snapshot.value
    if (!canRunLive.value || !snap || !snap.sheet.cues.length) return
    clearFeedback()
    const idx = clampIndex(activeCueIndex.value, snap.sheet.cues.length)
    activeCueIndex.value = idx
    const mode: LiveMode = opts?.mode ?? (controlMode.value === 'auto' ? 'auto' : 'manual')
    enqueueLiveWrite(
      {
        song_id: snap.song_id,
        expected_release_id: snap.release_id,
        frame_index: idx,
        is_active: true,
        mode,
        takeover: Boolean(opts?.takeover || liveState.value?.is_stale),
      },
      { immediate: true },
    )
  }

  function stopLive(): void {
    if (!canRunLive.value) return
    stopAutoBpm()
    stopCountIn()
    controlMode.value = 'manual'
    clearAllPendingWrites()
    clearFeedback()
    enqueueLiveWrite(
      {
        song_id: null,
        expected_release_id: liveState.value?.release_id ?? null,
        frame_index: 0,
        is_active: false,
        mode: 'manual',
        takeover: false,
      },
      { immediate: true },
    )
  }

  function jumpToCue(index: number): void {
    const snap = snapshot.value
    if (!snap || !snap.sheet.cues.length) return
    const nextIdx = clampIndex(index, snap.sheet.cues.length)
    if (autoRunning.value) {
      stopAutoBpm()
      controlMode.value = 'manual'
    }
    activeCueIndex.value = nextIdx
    if (isController.value && canRunLive.value) {
      enqueueLiveWrite({
        song_id: snap.song_id,
        expected_release_id: snap.release_id,
        frame_index: nextIdx,
        is_active: true,
        mode: 'manual',
        takeover: false,
      })
    }
  }

  function stepCue(delta: number): void {
    const total = cues.value.length
    if (!total) return
    const nextIdx = clampIndex(activeCueIndex.value + delta, total)
    if (nextIdx === activeCueIndex.value && !isController.value) return
    jumpToCue(nextIdx)
  }

  function holdCue(): void {
    stopAutoBpm()
    stopCountIn()
    controlMode.value = 'manual'
    const snap = snapshot.value
    if (isController.value && canRunLive.value && snap && snap.sheet.cues.length > 0) {
      enqueueLiveWrite(
        {
          song_id: snap.song_id,
          expected_release_id: snap.release_id,
          frame_index: clampIndex(activeCueIndex.value, snap.sheet.cues.length),
          is_active: true,
          mode: 'hold',
          takeover: false,
        },
        { immediate: true },
      )
    }
  }

  function scheduleNextAutoCue(): void {
    clearAutoTimer()
    const snap = snapshot.value
    if (!autoRunning.value || !snap || !snap.sheet.cues.length) {
      stopAutoBpm()
      return
    }
    const idx = activeCueIndex.value
    const durationMs = computeCueDurationMs(
      snap.sheet.cues,
      idx,
      snap.sheet.bpm,
      snap.timing_mode,
      1,
    )
    autoTimer = setTimeout(() => {
      autoTimer = null
      if (!autoRunning.value || !snapshot.value) return
      const nextIdx = activeCueIndex.value + 1
      if (nextIdx >= snapshot.value.sheet.cues.length) {
        holdCue()
        return
      }
      activeCueIndex.value = nextIdx
      if (canRunLive.value) {
        enqueueLiveWrite({
          song_id: snapshot.value.song_id,
          expected_release_id: snapshot.value.release_id,
          frame_index: nextIdx,
          is_active: true,
          mode: 'auto',
          takeover: false,
        })
      }
      scheduleNextAutoCue()
    }, durationMs)
  }

  async function startAutoBpm(): Promise<void> {
    const snap = snapshot.value
    if (!canRunLive.value || !snap || !snap.sheet.cues.length) return
    stopCountIn()
    clearFeedback()
    controlMode.value = 'auto'
    autoRunning.value = true

    if (!metronome) {
      metronome = new LookaheadMetronome({
        bpm: snap.sheet.bpm,
        meter: snap.sheet.meter,
        countInBeats: 0,
        onAudioStateChange: (s) => {
          metronomeAudioState.value = s
        },
        createAudioContext: options.createAudioContext,
      })
    } else {
      metronome.setTempo(snap.sheet.bpm, snap.sheet.meter)
      metronome.setPlaybackRate(1)
    }
    metronomeAudioState.value = await metronome.start(0)
    if (!autoRunning.value) return

    const idx = clampIndex(activeCueIndex.value, snap.sheet.cues.length)
    activeCueIndex.value = idx
    enqueueLiveWrite(
      {
        song_id: snap.song_id,
        expected_release_id: snap.release_id,
        frame_index: idx,
        is_active: true,
        mode: 'auto',
        takeover: Boolean(liveState.value?.is_stale),
      },
      { immediate: true },
    )
    scheduleNextAutoCue()
  }

  /** เคาะนับเข้า 1-2-3-4 (หรือ count_in_beats / beatsPerBar) ในเครื่องเท่านั้น — ไม่ยิง network write. */
  async function startCountIn(): Promise<void> {
    stopAutoBpm()
    stopCountIn()
    const snap = snapshot.value
    const bpm = snap?.sheet.bpm || 120
    const meter = snap?.sheet.meter || '4/4'
    const total =
      snap && snap.count_in_beats > 0 ? snap.count_in_beats : beatsPerBar(meter)

    countInTotal.value = total
    countInBeat.value = 0
    countInActive.value = true

    if (countInMetronome) {
      countInMetronome.dispose()
      countInMetronome = null
    }
    countInMetronome = new LookaheadMetronome({
      bpm,
      meter,
      countInBeats: total,
      onAudioStateChange: (s) => {
        metronomeAudioState.value = s
      },
      onTick: (tick) => {
        if (!countInActive.value) return
        if (tick.isCountIn) {
          countInBeat.value = total + tick.beatIndex + 1
        } else {
          stopCountIn()
        }
      },
      createAudioContext: options.createAudioContext,
    })
    metronomeAudioState.value = await countInMetronome.start(total)
  }

  async function unlockMetronomeAudio(): Promise<boolean> {
    const activeMetro = countInActive.value ? countInMetronome : metronome
    if (!activeMetro) return false
    const ok = await activeMetro.unlockAudio()
    if (ok) metronomeAudioState.value = 'running'
    return ok
  }

  function confirmTakeover(): void {
    const prompt = takeoverPrompt.value
    if (!prompt || !canRunLive.value) return
    takeoverPrompt.value = null
    observerNotice.value = ''
    enqueueLiveWrite(
      {
        ...prompt.pendingAction,
        takeover: true,
      },
      { immediate: true },
    )
  }

  function dismissTakeover(): void {
    takeoverPrompt.value = null
  }

  function claimControl(): void {
    const snap = snapshot.value
    if (!canRunLive.value || !snap || !snap.sheet.cues.length) return
    takeoverPrompt.value = null
    observerNotice.value = ''
    enqueueLiveWrite(
      {
        song_id: snap.song_id,
        expected_release_id: snap.release_id,
        frame_index: clampIndex(activeCueIndex.value, snap.sheet.cues.length),
        is_active: true,
        mode: 'manual',
        takeover: true,
      },
      { immediate: true },
    )
  }

  async function reloadLatestSnapshot(): Promise<void> {
    const gen = layoutGen
    const uid = currentUid()
    releaseMismatchNotice.value = ''
    await refreshLiveAndSync(gen, uid)
    if (isStaleGen(gen, uid)) return
    const targetSongId = selectedSongId.value || liveState.value?.song_id || 0
    if (targetSongId) {
      await loadSnapshot(targetSongId, {
        preserveIndex:
          liveState.value?.is_active && liveState.value.song_id === targetSongId
            ? liveState.value.frame_index
            : 0,
      })
    }
  }

  function onVisibilityChange(): void {
    if (typeof document !== 'undefined' && document.visibilityState === 'visible') {
      void refreshProjectStatus({ force: true })
      if (!isController.value && layoutId.value) {
        void runObserverPollTick()
      }
    }
  }

  function onOnline(): void {
    void refreshProjectStatus({ force: true })
    if (!isController.value && layoutId.value) {
      void runObserverPollTick()
    }
  }

  function dispose(): void {
    disposed = true
    layoutGen += 1
    snapshotGen += 1
    projectRefreshGen += 1
    stopAutoBpm()
    stopCountIn()
    stopHeartbeat()
    stopObserverPolling()
    stopProjectRefreshLoop()
    clearAllPendingWrites()
    if (metronome) {
      metronome.dispose()
      metronome = null
    }
    if (countInMetronome) {
      countInMetronome.dispose()
      countInMetronome = null
    }
    if (typeof document !== 'undefined') {
      document.removeEventListener('visibilitychange', onVisibilityChange)
    }
    if (typeof window !== 'undefined') {
      window.removeEventListener('online', onOnline)
    }
    void wakeLock.disable()
  }

  watch(
    () => auth.user?.id,
    (nextUid, prevUid) => {
      if (prevUid !== undefined && nextUid !== prevUid) {
        layoutGen += 1
        stopAutoBpm()
        stopCountIn()
        stopHeartbeat()
        stopObserverPolling()
        clearAllPendingWrites()
      }
    },
  )

  onMounted(() => {
    if (typeof document !== 'undefined') {
      document.addEventListener('visibilitychange', onVisibilityChange)
    }
    if (typeof window !== 'undefined') {
      window.addEventListener('online', onOnline)
    }
  })

  onBeforeUnmount(() => {
    dispose()
  })

  return {
    project,
    layouts,
    layoutId,
    layout,
    snapshotLayout,
    dashboard,
    liveState,
    selectedSongId,
    snapshot,
    activeCueIndex,
    controlMode,
    autoRunning,
    loading,
    snapshotLoading,
    writeBusy,
    errorMsg,
    statusMsg,
    observerNotice,
    releaseMismatchNotice,
    writesDisabledNotice,
    takeoverPrompt,
    countInActive,
    countInBeat,
    countInTotal,
    metronomeAudioState,
    wakeLock,
    canRunLive,
    studentAccessWarning,
    projectRefreshFailed,
    publishedSongs,
    unpublishedSongCount,
    isController,
    isObserver,
    cues,
    currentCue,
    nextCue,
    currentFrameColors,
    nextFrameColors,
    totalDurationMs,
    load,
    selectLayout,
    selectSong,
    startLive,
    stopLive,
    jumpToCue,
    stepCue,
    holdCue,
    startAutoBpm,
    startCountIn,
    stopCountIn,
    unlockMetronomeAudio,
    confirmTakeover,
    dismissTakeover,
    claimControl,
    reloadLatestSnapshot,
    refreshProjectStatus,
    dispose,
  }
}
