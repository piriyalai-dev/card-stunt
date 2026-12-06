import { createApp, defineComponent } from 'vue'
import { createPinia, setActivePinia } from 'pinia'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import {
  LIVE_HEARTBEAT_INTERVAL_MS,
  LIVE_OBSERVER_POLL_MS,
  LIVE_RATE_LIMIT_BACKOFF_MS,
  LIVE_WRITE_THROTTLE_MS,
  useLiveConductor,
} from '@/composables/stand/useLiveConductor'
import type { AudioContextLike } from '@/lib/stand/metronome'
import { StandApiError } from '@/services/stand/api'
import type {
  Dashboard,
  LiveHeartbeatPayload,
  LiveHeartbeatResponse,
  LiveState,
  LiveUpdatePayload,
  PublishedReleaseSnapshot,
} from '@/services/stand/rehearsal'
import { useAuthStore } from '@/stores/auth'
import type { StandLayout, StandProject } from '@/types/stand'

const getProjectMock = vi.fn<(id: number) => Promise<StandProject>>()
const listLayoutsMock = vi.fn<(id: number) => Promise<StandLayout[]>>()
const fetchDashboardMock = vi.fn<(lid: number) => Promise<Dashboard>>()
const fetchSongMock = vi.fn<(...args: unknown[]) => Promise<unknown>>()
const fetchLiveStateMock = vi.fn<(lid: number) => Promise<LiveState>>()
const updateLiveStateMock = vi.fn<(lid: number, payload: LiveUpdatePayload) => Promise<LiveState>>()
const sendLiveHeartbeatMock =
  vi.fn<(lid: number, payload: LiveHeartbeatPayload) => Promise<LiveHeartbeatResponse>>()
const fetchPublishedReleaseMock =
  vi.fn<(lid: number, sid: number) => Promise<PublishedReleaseSnapshot>>()

vi.mock('@/services/stand/projects', () => ({
  getProject: (id: number) => getProjectMock(id),
}))
vi.mock('@/services/stand/layouts', () => ({
  listLayouts: (id: number) => listLayoutsMock(id),
}))
vi.mock('@/services/stand/rehearsal', async (importOriginal) => {
  const orig = await importOriginal<typeof import('@/services/stand/rehearsal')>()
  return {
    ...orig,
    fetchDashboard: (lid: number) => fetchDashboardMock(lid),
    fetchSong: (...args: unknown[]) => fetchSongMock(...args),
    fetchLiveState: (lid: number) => fetchLiveStateMock(lid),
    updateLiveState: (lid: number, payload: LiveUpdatePayload) => updateLiveStateMock(lid, payload),
    sendLiveHeartbeat: (lid: number, payload: LiveHeartbeatPayload) =>
      sendLiveHeartbeatMock(lid, payload),
    fetchPublishedRelease: (lid: number, sid: number) => fetchPublishedReleaseMock(lid, sid),
  }
})

const REL_1 = '11111111-1111-4111-8111-111111111111'
const REL_2 = '22222222-2222-4222-8222-222222222222'

function makeProject(overrides: Partial<StandProject> = {}): StandProject {
  return {
    id: 10,
    slug: 'house-69',
    name: 'แสตนเขียว',
    house_name: null,
    color_hex: '#15803d',
    academic_year: '2569',
    lifecycle: 'rehearsal',
    celebration_message: null,
    watermark_enabled: true,
    viewer_access_start: null,
    viewer_access_end: null,
    version: 1,
    created_at: '2026-01-01T00:00:00Z',
    updated_at: '2026-01-01T00:00:00Z',
    song_count: 2,
    frame_count: 3,
    my_role: 'head',
    ...overrides,
  }
}

function makeLayout(id = 101): StandLayout {
  return {
    id,
    project_id: 10,
    name: 'Main',
    rows: 2,
    cols: 2,
    row_direction: 'bottom_to_top',
    col_direction: 'left_to_right',
    row_label_style: 'numeric',
    col_label_style: 'alpha',
    row_label_prefix: '',
    col_label_prefix: '',
    seat_aspect_ratio: 1,
    blocked_seats: [],
    order_index: 0,
    created_at: '2026-01-01T00:00:00Z',
    updated_at: '2026-01-01T00:00:00Z',
  }
}

function makeDashboard(): Dashboard {
  return {
    version: 1,
    equipment_version: 1,
    zones_version: 1,
    patterns_version: 1,
    equipment: { items: {}, seats: {} },
    songs: [
      {
        id: 1,
        title: 'เพลงเปิด',
        version: 2,
        overview_enabled: false,
        published: true,
        has_unpublished_changes: false,
        show_code: '01',
        release_id: REL_1,
      },
      {
        id: 2,
        title: 'เพลงร่าง',
        version: 1,
        overview_enabled: false,
        published: false,
        has_unpublished_changes: true,
        show_code: '02',
        release_id: null,
      },
    ],
    roster: [],
    zones: [],
  }
}

function makeSnapshot(overrides: Partial<PublishedReleaseSnapshot> = {}): PublishedReleaseSnapshot {
  return {
    layout_id: 101,
    song_id: 1,
    release_id: REL_1,
    published_version: 2,
    layout_meta: {
      rows: 2,
      cols: 2,
      row_direction: 'bottom_to_top',
      col_direction: 'left_to_right',
      row_label_style: 'numeric',
      col_label_style: 'alpha',
      row_label_prefix: '',
      col_label_prefix: '',
      blocked_seats: [],
    },
    count_in_beats: 4,
    timing_mode: 'integer_beat_v1',
    sheet: {
      title: 'เพลงเปิด (Published)',
      bpm: 120,
      meter: '4/4',
      lyrics: ['วรรคหนึ่ง'],
      cues: [
        { signal: 'คิว 1', kind: 'นับ', beats: 2, line: 1, highlight: '', moves: {}, targets: {} },
        { signal: 'คิว 2', kind: 'คำร้อง', beats: 2, line: 1, highlight: '', moves: {}, targets: {} },
        { signal: 'คิว 3', kind: 'กลอง', beats: 2, line: null, highlight: '', moves: {}, targets: {} },
      ],
    },
    frames: [{ '0,0': '#00ff00' }, { '0,0': '#ffffff' }, { '0,0': '#ff0000' }],
    ...overrides,
  }
}

function makeLiveState(overrides: Partial<LiveState> = {}): LiveState {
  return {
    layout_id: 101,
    is_active: false,
    is_stale: false,
    song_id: null,
    release_id: null,
    frame_index: 0,
    mode: 'manual',
    seq: 0,
    controller_id: null,
    controller_name: null,
    heartbeat_at: null,
    updated_at: null,
    ...overrides,
  }
}

function createFakeAudioContext(initialState: AudioContextState = 'running') {
  let state: AudioContextState = initialState
  let currentTime = 0
  const ctx: AudioContextLike = {
    get currentTime() {
      return currentTime
    },
    get state() {
      return state
    },
    destination: {},
    createOscillator() {
      return {
        type: 'triangle',
        frequency: { setValueAtTime: vi.fn<() => void>(), exponentialRampToValueAtTime: vi.fn<() => void>() },
        connect: vi.fn<() => void>(),
        start: vi.fn<() => void>(),
        stop: vi.fn<() => void>(),
      }
    },
    createGain() {
      return {
        gain: { setValueAtTime: vi.fn<() => void>(), exponentialRampToValueAtTime: vi.fn<() => void>() },
        connect: vi.fn<() => void>(),
      }
    },
    resume: vi.fn<() => Promise<void>>(async () => {
      state = 'running'
    }),
    close: vi.fn<() => Promise<void>>(async () => {
      state = 'closed'
    }),
  }
  return {
    ctx,
    advance(sec: number) {
      currentTime += sec
    },
    setState(next: AudioContextState) {
      state = next
    },
  }
}

async function flushMicrotasks(): Promise<void> {
  for (let i = 0; i < 8; i += 1) {
    await Promise.resolve()
  }
}

let activeCleanup: (() => void) | null = null

function mountConductor(opts?: {
  userId?: number
  isAdmin?: boolean
  createAudioContext?: () => AudioContextLike | null
}) {
  const pinia = createPinia()
  setActivePinia(pinia)
  const auth = useAuthStore()
  auth.setUser({
    id: opts?.userId ?? 77,
    username: 'conductor',
    display_name: 'พี่หัวหน้า',
    role: opts?.isAdmin === false ? 'staff' : 'admin',
    is_admin: opts?.isAdmin ?? true,
    permissions: [],
    must_change_password: false,
  })

  let exposed!: ReturnType<typeof useLiveConductor>
  const Host = defineComponent({
    setup() {
      exposed = useLiveConductor({
        projectId: 10,
        createAudioContext: opts?.createAudioContext ?? (() => null),
      })
      return () => null
    },
  })

  const el = document.createElement('div')
  document.body.appendChild(el)
  const app = createApp(Host)
  app.use(pinia)
  app.mount(el)

  const unmount = () => {
    app.unmount()
    el.remove()
  }
  activeCleanup = unmount
  return { conductor: exposed, unmount }
}

describe('useLiveConductor (Subphase 5B)', () => {
  beforeEach(() => {
    vi.useFakeTimers()
    vi.setSystemTime(new Date('2026-12-06T09:00:00Z'))
    vi.clearAllMocks()

    getProjectMock.mockResolvedValue(makeProject())
    listLayoutsMock.mockResolvedValue([makeLayout(101)])
    fetchDashboardMock.mockResolvedValue(makeDashboard())
    fetchLiveStateMock.mockResolvedValue(makeLiveState())
    fetchPublishedReleaseMock.mockResolvedValue(makeSnapshot())
    sendLiveHeartbeatMock.mockResolvedValue({
      ok: true,
      seq: 1,
      heartbeat_at: '2026-12-06T09:00:30Z',
    })
  })

  afterEach(() => {
    activeCleanup?.()
    activeCleanup = null
    vi.useRealTimers()
  })

  it('flushes a start on the new layout after the old layout write returns', async () => {
    listLayoutsMock.mockResolvedValue([makeLayout(101), makeLayout(102)])
    const newLayoutId = 102
    const newSongId = 3
    const newLayoutSeq = 4
    fetchDashboardMock.mockImplementation(async (id) => {
      const dashboard = makeDashboard()
      if (id === newLayoutId) {
        dashboard.songs = [{ ...dashboard.songs[0]!, id: newSongId, release_id: REL_2 }]
      }
      return dashboard
    })
    fetchLiveStateMock.mockResolvedValueOnce(makeLiveState())
    fetchLiveStateMock.mockResolvedValue(makeLiveState({ layout_id: newLayoutId, seq: newLayoutSeq }))
    fetchPublishedReleaseMock.mockResolvedValueOnce(makeSnapshot())
    fetchPublishedReleaseMock.mockResolvedValue(makeSnapshot({
      layout_id: newLayoutId, song_id: newSongId, release_id: REL_2,
    }))
    let finishOldWrite!: (value: LiveState) => void
    updateLiveStateMock.mockReturnValueOnce(new Promise((resolve) => { finishOldWrite = resolve }))
    updateLiveStateMock.mockResolvedValue(makeLiveState({
      layout_id: newLayoutId, song_id: newSongId, release_id: REL_2, is_active: true,
      seq: newLayoutSeq + 1, controller_id: 77,
    }))

    const { conductor } = mountConductor()
    await conductor.load()
    conductor.startLive()
    await conductor.selectLayout(newLayoutId)
    conductor.startLive()
    expect(updateLiveStateMock).toHaveBeenCalledTimes(1)

    finishOldWrite(makeLiveState({ layout_id: 101, is_active: true, seq: 1 }))
    await flushMicrotasks()
    await vi.advanceTimersByTimeAsync(LIVE_WRITE_THROTTLE_MS)

    expect(updateLiveStateMock).toHaveBeenCalledTimes(2)
    expect(updateLiveStateMock).toHaveBeenLastCalledWith(newLayoutId, expect.objectContaining({
      is_active: true, song_id: newSongId, expected_seq: newLayoutSeq, expected_release_id: REL_2,
    }))
    expect(conductor.writeBusy.value).toBe(false)
  })

  it('loads published snapshot via GET .../release (never draft fetchSong) and pins release_id on start/step/hold/stop', async () => {
    let seq = 0
    updateLiveStateMock.mockImplementation(async (_lid, payload) => {
      seq += 1
      return makeLiveState({
        is_active: payload.is_active,
        song_id: payload.song_id,
        release_id: payload.is_active ? payload.expected_release_id : null,
        frame_index: payload.frame_index,
        mode: payload.mode,
        seq,
        controller_id: 77,
        controller_name: 'พี่หัวหน้า',
      })
    })

    const { conductor, unmount } = mountConductor()
    await conductor.load()

    expect(fetchPublishedReleaseMock).toHaveBeenCalledWith(101, 1)
    expect(fetchSongMock).not.toHaveBeenCalled()
    expect(conductor.publishedSongs.value).toHaveLength(1)
    expect(conductor.unpublishedSongCount.value).toBe(1)

    // Start live -> sends expected_release_id = REL_1, expected_seq = 0
    conductor.startLive()
    await flushMicrotasks()
    expect(updateLiveStateMock).toHaveBeenLastCalledWith(101, {
      song_id: 1,
      expected_release_id: REL_1,
      frame_index: 0,
      is_active: true,
      mode: 'manual',
      expected_seq: 0,
      takeover: false,
    })
    expect(conductor.isController.value).toBe(true)

    // Advance >= 500ms and step cue -> seq=1, frame_index=1
    vi.advanceTimersByTime(LIVE_WRITE_THROTTLE_MS)
    conductor.stepCue(1)
    await flushMicrotasks()
    expect(updateLiveStateMock).toHaveBeenLastCalledWith(101, {
      song_id: 1,
      expected_release_id: REL_1,
      frame_index: 1,
      is_active: true,
      mode: 'manual',
      expected_seq: 1,
      takeover: false,
    })

    // Hold cue -> mode='hold', expected_seq=2
    conductor.holdCue()
    await flushMicrotasks()
    expect(updateLiveStateMock).toHaveBeenLastCalledWith(101, {
      song_id: 1,
      expected_release_id: REL_1,
      frame_index: 1,
      is_active: true,
      mode: 'hold',
      expected_seq: 2,
      takeover: false,
    })

    // Stop live -> MUST send current liveState.release_id (REL_1, NOT null!)
    conductor.stopLive()
    await flushMicrotasks()
    expect(updateLiveStateMock).toHaveBeenLastCalledWith(101, {
      song_id: null,
      expected_release_id: REL_1,
      frame_index: 0,
      is_active: false,
      mode: 'manual',
      expected_seq: 3,
      takeover: false,
    })
    expect(conductor.isController.value).toBe(false)

    unmount()
    expect(vi.getTimerCount()).toBe(0)
  })

  it('coalesces rapid cue stepping within 500ms into one latest-wins PUT without overlapping writes', async () => {
    let seq = 0
    updateLiveStateMock.mockImplementation(async (_lid, payload) => {
      seq += 1
      return makeLiveState({
        is_active: payload.is_active,
        song_id: payload.song_id,
        release_id: payload.expected_release_id,
        frame_index: payload.frame_index,
        mode: payload.mode,
        seq,
        controller_id: 77,
      })
    })

    const { conductor } = mountConductor()
    await conductor.load()
    conductor.startLive()
    await flushMicrotasks()
    expect(updateLiveStateMock).toHaveBeenCalledTimes(1)

    // Rapid clicks at t+50ms (cue 1) and t+120ms (cue 2) -> coalesced to cue 2 at t+500ms!
    vi.advanceTimersByTime(50)
    conductor.jumpToCue(1)
    vi.advanceTimersByTime(70)
    conductor.jumpToCue(2)
    await flushMicrotasks()
    expect(updateLiveStateMock).toHaveBeenCalledTimes(1)
    expect(conductor.activeCueIndex.value).toBe(2)

    vi.advanceTimersByTime(LIVE_WRITE_THROTTLE_MS - 120)
    await flushMicrotasks()
    expect(updateLiveStateMock).toHaveBeenCalledTimes(2)
    expect(updateLiveStateMock).toHaveBeenLastCalledWith(
      101,
      expect.objectContaining({ frame_index: 2, expected_seq: 1 }),
    )
  })

  it('runs Local Auto-BPM using integer_beat_v1 timing, emits PUT on cue change only, and stops on holdCue', async () => {
    let seq = 0
    updateLiveStateMock.mockImplementation(async (_lid, payload) => {
      seq += 1
      return makeLiveState({
        is_active: payload.is_active,
        song_id: payload.song_id,
        release_id: payload.expected_release_id,
        frame_index: payload.frame_index,
        mode: payload.mode,
        seq,
        controller_id: 77,
      })
    })

    const { conductor } = mountConductor()
    await conductor.load()

    // 2 beats @ 120 BPM = 1000ms per cue
    await conductor.startAutoBpm()
    await flushMicrotasks()
    expect(conductor.autoRunning.value).toBe(true)
    expect(updateLiveStateMock).toHaveBeenCalledTimes(1)
    expect(updateLiveStateMock).toHaveBeenLastCalledWith(
      101,
      expect.objectContaining({ frame_index: 0, mode: 'auto' }),
    )

    // Advance 1000ms -> advances to cue 1 and sends discrete PUT
    vi.advanceTimersByTime(1000)
    await flushMicrotasks()
    expect(conductor.activeCueIndex.value).toBe(1)
    expect(updateLiveStateMock).toHaveBeenCalledTimes(2)
    expect(updateLiveStateMock).toHaveBeenLastCalledWith(
      101,
      expect.objectContaining({ frame_index: 1, mode: 'auto', expected_seq: 1 }),
    )

    // Hold stops Auto-BPM and sends mode='hold'
    conductor.holdCue()
    await flushMicrotasks()
    expect(conductor.autoRunning.value).toBe(false)
    expect(updateLiveStateMock).toHaveBeenLastCalledWith(
      101,
      expect.objectContaining({ frame_index: 1, mode: 'hold', expected_seq: 2 }),
    )

    // Further time does not advance cue
    vi.advanceTimersByTime(5000)
    await flushMicrotasks()
    expect(conductor.activeCueIndex.value).toBe(1)
  })

  it('runs local 1-2-3-4 Count-in with zero network writes and supports Autoplay unlock', async () => {
    const fakeAudio = createFakeAudioContext('suspended')
    ;(fakeAudio.ctx.resume as ReturnType<typeof vi.fn>).mockImplementationOnce(async () => {
      // simulate autoplay block on first start
    })

    const { conductor } = mountConductor({ createAudioContext: () => fakeAudio.ctx })
    await conductor.load()

    await conductor.startCountIn()
    expect(conductor.countInActive.value).toBe(true)
    expect(conductor.countInTotal.value).toBe(4)
    expect(conductor.metronomeAudioState.value).toBe('suspended')
    expect(conductor.countInBeat.value).toBe(1)
    expect(updateLiveStateMock).not.toHaveBeenCalled()

    // Unlock audio via user click fallback
    const unlocked = await conductor.unlockMetronomeAudio()
    expect(unlocked).toBe(true)
    expect(conductor.metronomeAudioState.value).toBe('running')

    // Advance 4 beats @ 120 BPM (0.5s per beat) -> count-in auto-finishes on beat 0
    for (let i = 0; i < 4; i += 1) {
      fakeAudio.advance(0.5)
      vi.advanceTimersByTime(25)
    }
    expect(conductor.countInActive.value).toBe(false)
    expect(updateLiveStateMock).not.toHaveBeenCalled()
  })

  it('sends 30s heartbeat with expected_seq and expected_release_id without incrementing seq', async () => {
    updateLiveStateMock.mockResolvedValue(
      makeLiveState({
        is_active: true,
        song_id: 1,
        release_id: REL_1,
        frame_index: 0,
        mode: 'manual',
        seq: 1,
        controller_id: 77,
        heartbeat_at: '2026-12-06T09:00:00Z',
      }),
    )

    const { conductor } = mountConductor()
    await conductor.load()
    conductor.startLive()
    await flushMicrotasks()

    vi.advanceTimersByTime(LIVE_HEARTBEAT_INTERVAL_MS)
    await flushMicrotasks()
    expect(sendLiveHeartbeatMock).toHaveBeenCalledTimes(1)
    expect(sendLiveHeartbeatMock).toHaveBeenCalledWith(101, {
      expected_seq: 1,
      expected_release_id: REL_1,
    })
    expect(conductor.liveState.value?.seq).toBe(1)
    expect(conductor.liveState.value?.heartbeat_at).toBe('2026-12-06T09:00:30Z')
  })

  it('handles 409 ERR-STAND-LIVE-CONTROLLED-BY-OTHER and confirms takeover with refreshed seq', async () => {
    const otherState = makeLiveState({
      is_active: true,
      song_id: 1,
      release_id: REL_1,
      frame_index: 1,
      seq: 5,
      controller_id: 88,
      controller_name: 'พี่บี',
    })
    updateLiveStateMock
      .mockRejectedValueOnce(
        new StandApiError('controlled by other', 409, 'ERR-STAND-LIVE-CONTROLLED-BY-OTHER'),
      )
      .mockResolvedValueOnce(
        makeLiveState({
          is_active: true,
          song_id: 1,
          release_id: REL_1,
          frame_index: 0,
          seq: 6,
          controller_id: 77,
          controller_name: 'พี่หัวหน้า',
        }),
      )

    const { conductor } = mountConductor()
    await conductor.load()

    fetchLiveStateMock.mockResolvedValueOnce(otherState)
    conductor.startLive()
    await flushMicrotasks()

    expect(conductor.takeoverPrompt.value?.controllerName).toBe('พี่บี')
    expect(conductor.liveState.value?.seq).toBe(5)

    // Confirm takeover -> retries with takeover: true and expected_seq: 5
    conductor.confirmTakeover()
    await flushMicrotasks()
    expect(updateLiveStateMock).toHaveBeenLastCalledWith(101, {
      song_id: 1,
      expected_release_id: REL_1,
      frame_index: 0,
      is_active: true,
      mode: 'manual',
      expected_seq: 5,
      takeover: true,
    })
    expect(conductor.takeoverPrompt.value).toBeNull()
    expect(conductor.isController.value).toBe(true)
  })

  it('handles 409 ERR-STAND-LIVE-RELEASE-MISMATCH by stopping auto-BPM, preserving notice, and reloading snapshot', async () => {
    updateLiveStateMock.mockRejectedValueOnce(
      new StandApiError('release mismatch', 409, 'ERR-STAND-LIVE-RELEASE-MISMATCH'),
    )
    const { conductor } = mountConductor()
    await conductor.load()

    fetchPublishedReleaseMock.mockResolvedValueOnce(
      makeSnapshot({ release_id: REL_2, published_version: 3 }),
    )
    await conductor.startAutoBpm()
    await flushMicrotasks()

    expect(conductor.autoRunning.value).toBe(false)
    expect(conductor.releaseMismatchNotice.value).toContain('เผยแพร่ฉบับใหม่')
    expect(conductor.snapshot.value?.release_id).toBe(REL_2)
    // Does NOT auto-write after reload without user confirmation
    expect(updateLiveStateMock).toHaveBeenCalledTimes(1)
  })

  it('handles 409 ERR-STAND-LIVE-SEQ-CONFLICT by switching to observer mode and resuming 2s observer polling', async () => {
    updateLiveStateMock
      .mockResolvedValueOnce(
        makeLiveState({
          is_active: true,
          song_id: 1,
          release_id: REL_1,
          frame_index: 0,
          seq: 1,
          controller_id: 77,
        }),
      )
      .mockRejectedValueOnce(new StandApiError('seq conflict', 409, 'ERR-STAND-LIVE-SEQ-CONFLICT'))

    const { conductor } = mountConductor()
    await conductor.load()
    conductor.startLive()
    await flushMicrotasks()

    fetchLiveStateMock.mockResolvedValue(
      makeLiveState({
        is_active: true,
        song_id: 1,
        release_id: REL_1,
        frame_index: 2,
        seq: 4,
        controller_id: 99,
        controller_name: 'พี่ซี',
      }),
    )

    vi.advanceTimersByTime(LIVE_WRITE_THROTTLE_MS)
    conductor.stepCue(1)
    await flushMicrotasks()

    expect(conductor.isObserver.value).toBe(true)
    expect(conductor.observerNotice.value).toContain('seq เปลี่ยน')
    expect(conductor.activeCueIndex.value).toBe(2)

    // Observer poll runs every 2s
    const beforeCalls = fetchLiveStateMock.mock.calls.length
    vi.advanceTimersByTime(LIVE_OBSERVER_POLL_MS)
    await flushMicrotasks()
    expect(fetchLiveStateMock.mock.calls.length).toBeGreaterThan(beforeCalls)
  })

  it('handles stale takeover, V1 writes disabled, 429 rate-limit backoff, and showcase read-only gating', async () => {
    // 1. Stale live state -> startLive sends takeover: true automatically
    fetchLiveStateMock.mockResolvedValueOnce(
      makeLiveState({
        is_active: true,
        is_stale: true,
        song_id: 1,
        release_id: REL_1,
        frame_index: 1,
        seq: 3,
        controller_id: 88,
      }),
    )
    updateLiveStateMock
      .mockRejectedValueOnce(new StandApiError('writes off', 409, 'ERR-STAND-V1-WRITES-DISABLED'))
      .mockRejectedValueOnce(new StandApiError('rate limited', 429, 'ERR-STAND-RATE-LIMITED'))
      .mockResolvedValueOnce(
        makeLiveState({
          is_active: true,
          song_id: 1,
          release_id: REL_1,
          frame_index: 1,
          seq: 4,
          controller_id: 77,
        }),
      )

    const { conductor, unmount } = mountConductor()
    await conductor.load()

    conductor.startLive()
    await flushMicrotasks()
    expect(updateLiveStateMock).toHaveBeenCalledWith(
      101,
      expect.objectContaining({ takeover: true, expected_seq: 3 }),
    )
    expect(conductor.writesDisabledNotice.value).toContain('ปิดชั่วคราว')

    // 429 triggers backoff window
    conductor.startLive()
    await flushMicrotasks()
    expect(conductor.errorMsg.value).toContain('ถี่เกินกำหนด')

    conductor.startLive()
    await flushMicrotasks()
    // Still inside 4s backoff -> not fired yet
    expect(updateLiveStateMock).toHaveBeenCalledTimes(2)
    vi.advanceTimersByTime(LIVE_RATE_LIMIT_BACKOFF_MS)
    await flushMicrotasks()
    expect(updateLiveStateMock).toHaveBeenCalledTimes(3)

    unmount()
    expect(vi.getTimerCount()).toBe(0)

    // 2. Showcase + staff role -> read-only (canRunLive = false), startLive ignored
    getProjectMock.mockResolvedValueOnce(makeProject({ lifecycle: 'showcase', my_role: 'staff' }))
    fetchLiveStateMock.mockResolvedValueOnce(makeLiveState())
    const { conductor: staffConductor, unmount: unmountStaff } = mountConductor({
      userId: 55,
      isAdmin: false,
    })
    await staffConductor.load()
    expect(staffConductor.canRunLive.value).toBe(false)
    const callsBefore = updateLiveStateMock.mock.calls.length
    staffConductor.startLive()
    await flushMicrotasks()
    expect(updateLiveStateMock.mock.calls.length).toBe(callsBefore)

    unmountStaff()
    const liveReadsAfterUnmount = fetchLiveStateMock.mock.calls.length
    const hbAfterUnmount = sendLiveHeartbeatMock.mock.calls.length
    vi.advanceTimersByTime(60_000)
    await flushMicrotasks()
    expect(fetchLiveStateMock.mock.calls.length).toBe(liveReadsAfterUnmount)
    expect(sendLiveHeartbeatMock.mock.calls.length).toBe(hbAfterUnmount)
    expect(vi.getTimerCount()).toBe(0)
  })
})
