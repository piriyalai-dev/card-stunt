import { afterEach, describe, expect, it, vi } from 'vitest'

import {
  LookaheadMetronome,
  TapTempoTracker,
  beatAccent,
  describeMeter,
  type AudioContextLike,
  type MetronomeAudioState,
  type MetronomeTick,
} from '@/lib/stand/metronome'

function createFakeAudioContext(initialState: AudioContextState = 'running') {
  let state: AudioContextState = initialState
  let currentTime = 0
  const startedTimes: number[] = []
  const closedSpy = vi.fn<() => Promise<void>>(async () => {
    state = 'closed'
  })
  const resumeSpy = vi.fn<() => Promise<void>>(async () => {
    state = 'running'
  })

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
        type: 'sine',
        frequency: {
          setValueAtTime: vi.fn<() => void>(),
          exponentialRampToValueAtTime: vi.fn<() => void>(),
        },
        connect: vi.fn<() => void>(),
        start: vi.fn<(when?: number) => void>((when?: number) => {
          startedTimes.push(when ?? 0)
        }),
        stop: vi.fn<() => void>(),
      }
    },
    createGain() {
      return {
        gain: {
          setValueAtTime: vi.fn<() => void>(),
          exponentialRampToValueAtTime: vi.fn<() => void>(),
        },
        connect: vi.fn<() => void>(),
      }
    },
    resume: resumeSpy,
    close: closedSpy,
  }

  return {
    ctx,
    startedTimes,
    resumeSpy,
    closedSpy,
    advanceTime(deltaSec: number) {
      currentTime += deltaSec
    },
    setState(next: AudioContextState) {
      state = next
    },
  }
}

describe('standMetronome — beatAccent, describeMeter, TapTempoTracker, LookaheadMetronome', () => {
  afterEach(() => {
    vi.useRealTimers()
  })

  it('computes beatAccent across 4/4, 3/4, 2/4, and 6/8', () => {
    expect([0, 1, 2, 3].map((i) => beatAccent(i, '4/4'))).toEqual([
      'primary',
      'normal',
      'normal',
      'normal',
    ])
    expect([0, 1, 2].map((i) => beatAccent(i, '3/4'))).toEqual(['primary', 'normal', 'normal'])
    expect([0, 1].map((i) => beatAccent(i, '2/4'))).toEqual(['primary', 'normal'])
    expect([0, 1, 2, 3, 4, 5].map((i) => beatAccent(i, '6/8'))).toEqual([
      'primary',
      'normal',
      'normal',
      'secondary',
      'normal',
      'normal',
    ])
  })

  it('describes 6/8 and standard meters clearly', () => {
    expect(describeMeter('6/8', 180)).toContain('6 พัลส์/ห้อง')
    expect(describeMeter('6/8', 180)).toContain('60 จังหวะใหญ่/นาที')
    expect(describeMeter('4/4', 120)).toBe('4/4 — 4 บีต/ห้อง (120 BPM)')
  })

  it('TapTempoTracker requires 3 taps, computes 120 BPM on 500ms taps, and resets after >2500ms', () => {
    const tracker = new TapTempoTracker()
    expect(tracker.tap(1000)).toEqual({ bpm: null, tapCount: 1, resetOccurred: false })
    expect(tracker.tap(1500)).toEqual({ bpm: null, tapCount: 2, resetOccurred: false })
    expect(tracker.tap(2000)).toEqual({ bpm: 120, tapCount: 3, resetOccurred: false })
    expect(tracker.tap(2500)).toEqual({ bpm: 120, tapCount: 4, resetOccurred: false })

    // Gap > 2500ms resets sequence
    expect(tracker.tap(5100)).toEqual({ bpm: null, tapCount: 1, resetOccurred: true })
    expect(tracker.tap(5600)).toEqual({ bpm: null, tapCount: 2, resetOccurred: false })
    expect(tracker.tap(6100)).toEqual({ bpm: 120, tapCount: 3, resetOccurred: false })
  })

  it('TapTempoTracker filters single outlier outside [0.65x, 1.35x] median and clamps to [40, 240]', () => {
    const tracker = new TapTempoTracker()
    // Intervals: 500, 500, 1200 (outlier > 1.35 * 500), 500 -> median 500, outlier dropped -> 120 BPM
    let t = 10_000
    tracker.tap(t)
    t += 500
    tracker.tap(t)
    t += 500
    tracker.tap(t)
    t += 1200
    tracker.tap(t)
    t += 500
    const res = tracker.tap(t)
    expect(res.bpm).toBe(120)

    // Very slow (< 40 BPM) clamps to 40
    const slow = new TapTempoTracker()
    slow.tap(0)
    slow.tap(2000)
    expect(slow.tap(4000).bpm).toBe(40)

    // Very fast (> 240 BPM) clamps to 240
    const fast = new TapTempoTracker()
    fast.tap(0)
    fast.tap(100)
    expect(fast.tap(200).bpm).toBe(240)
  })

  it('TapTempoTracker keeps at most 8 most recent intervals (sliding window)', () => {
    const tracker = new TapTempoTracker()
    let t = 0
    tracker.tap(t)
    // 4 taps at 1000ms (60 BPM)
    for (let i = 0; i < 4; i += 1) {
      t += 1000
      tracker.tap(t)
    }
    // 8 consecutive intervals at 500ms (120 BPM) completely replace old 1000ms intervals
    let lastBpm: number | null = null
    for (let i = 0; i < 8; i += 1) {
      t += 500
      lastBpm = tracker.tap(t).bpm
    }
    expect(lastBpm).toBe(120)
  })

  it('LookaheadMetronome emits count-in pre-roll ticks then main beats and supports live tempo/meter changes', async () => {
    vi.useFakeTimers()
    const fake = createFakeAudioContext('running')
    const ticks: MetronomeTick[] = []
    const metro = new LookaheadMetronome({
      bpm: 120, // 0.5s per beat
      meter: '4/4',
      countInBeats: 2,
      lookaheadMs: 25,
      scheduleAheadSec: 0.1,
      onTick: (tick) => ticks.push(tick),
      createAudioContext: () => fake.ctx,
    })

    const state = await metro.start()
    expect(state).toBe('running')
    expect(metro.isRunning).toBe(true)

    // Beat -2 scheduled immediately at t=0
    expect(ticks).toHaveLength(1)
    expect(ticks[0]).toMatchObject({ beatIndex: -2, isCountIn: true, accent: 'primary' })

    // Advance 0.5s -> beat -1; advance another 0.5s -> beat 0 (first main beat)
    fake.advanceTime(0.5)
    vi.advanceTimersByTime(25)
    fake.advanceTime(0.5)
    vi.advanceTimersByTime(25)
    expect(ticks.map((tk) => tk.beatIndex)).toEqual([-2, -1, 0])
    expect(ticks[2]).toMatchObject({ beatIndex: 0, barBeatIndex: 0, isCountIn: false, accent: 'primary' })

    // Switch to 6/8 @ 240 BPM (0.25s per beat) mid-playback
    metro.setTempo(240, '6/8')
    fake.advanceTime(1.0)
    vi.advanceTimersByTime(25)
    const beat3 = ticks.find((tk) => tk.beatIndex === 3)
    expect(beat3).toMatchObject({ barBeatIndex: 3, accent: 'secondary', isCountIn: false })

    metro.stop()
    expect(metro.isRunning).toBe(false)
    const countAfterStop = ticks.length
    fake.advanceTime(2.0)
    vi.advanceTimersByTime(200)
    expect(ticks.length).toBe(countAfterStop)

    metro.dispose()
    expect(fake.closedSpy).toHaveBeenCalledTimes(1)
  })

  it('LookaheadMetronome detects Autoplay suspended state and unlocks via unlockAudio()', async () => {
    vi.useFakeTimers()
    const fake = createFakeAudioContext('suspended')
    // Simulate first resume() blocked by browser Autoplay policy
    fake.resumeSpy.mockImplementationOnce(async () => {
      // stays suspended
    })
    const stateEvents: MetronomeAudioState[] = []
    const metro = new LookaheadMetronome({
      bpm: 120,
      meter: '4/4',
      onAudioStateChange: (s) => stateEvents.push(s),
      createAudioContext: () => fake.ctx,
    })

    const startState = await metro.start()
    expect(startState).toBe('suspended')
    expect(metro.currentAudioState).toBe('suspended')
    expect(fake.startedTimes).toHaveLength(0)

    // User clicks "🔇 แตะเพื่อเปิดเสียงเคาะจังหวะ" -> unlockAudio() succeeds
    const unlocked = await metro.unlockAudio()
    expect(unlocked).toBe(true)
    expect(metro.currentAudioState).toBe('running')
    expect(stateEvents).toContain('suspended')
    expect(stateEvents[stateEvents.length - 1]).toBe('running')

    metro.dispose()
  })

  it.each(['stop', 'dispose'] as const)('cancels a pending start on %s', async (action) => {
    vi.useFakeTimers()
    const fake = createFakeAudioContext('suspended')
    let finishResume!: () => void
    const resume = new Promise<void>((resolve) => { finishResume = resolve })
    fake.resumeSpy.mockReturnValueOnce(resume)
    const ticks = vi.fn<(tick: MetronomeTick) => void>()
    const metro = new LookaheadMetronome({
      bpm: 120,
      onTick: ticks,
      createAudioContext: () => fake.ctx,
    })

    const started = metro.start()
    metro[action]()
    finishResume()
    await started

    expect(metro.isRunning).toBe(false)
    expect(ticks).not.toHaveBeenCalled()
    expect(vi.getTimerCount()).toBe(0)
  })

  it('keeps the requested tempo when AudioContext is unavailable', async () => {
    vi.useFakeTimers()
    const ticks: MetronomeTick[] = []
    const metro = new LookaheadMetronome({
      bpm: 120,
      meter: '4/4',
      countInBeats: 1,
      onTick: (tick) => ticks.push(tick),
      createAudioContext: () => null,
    })

    const state = await metro.start()
    expect(state).toBe('unsupported')
    expect(ticks.map((tick) => tick.beatIndex)).toEqual([-1])
    vi.advanceTimersByTime(499)
    expect(ticks.map((tick) => tick.beatIndex)).toEqual([-1])
    vi.advanceTimersByTime(1)
    expect(ticks.map((tick) => tick.beatIndex)).toEqual([-1, 0])
    expect(await metro.unlockAudio()).toBe(false)
    metro.dispose()
  })

  it('supports playbackRate (0.5x at 60 BPM and 1.15x at 240 BPM) without clamping effective BPM to 40..240', async () => {
    vi.useFakeTimers()
    const fakeSlow = createFakeAudioContext('running')
    const slowTicks: MetronomeTick[] = []
    const slowMetro = new LookaheadMetronome({
      bpm: 60,
      meter: '4/4',
      playbackRate: 0.5, // effective 30 BPM -> 2.0s per beat
      lookaheadMs: 25,
      scheduleAheadSec: 0.05,
      onTick: (tick) => slowTicks.push(tick),
      createAudioContext: () => fakeSlow.ctx,
    })

    await slowMetro.start()
    expect(slowMetro.currentPlaybackRate).toBe(0.5)
    expect(slowTicks).toHaveLength(1)

    // At 1.5s (which would already trigger a 40 BPM clamp) beat 1 must NOT fire yet
    fakeSlow.advanceTime(1.5)
    vi.advanceTimersByTime(25)
    expect(slowTicks).toHaveLength(1)

    // At 2.0s beat 1 fires at exact 2.0s spacing
    fakeSlow.advanceTime(0.5)
    vi.advanceTimersByTime(25)
    expect(slowTicks).toHaveLength(2)
    expect(slowTicks[1]!.scheduledTimeSec).toBeCloseTo(2.0, 5)

    // Dynamically switch to 240 BPM @ 1.15x (effective 276 BPM -> ~0.21739s per beat)
    slowMetro.setTempo(240)
    slowMetro.setPlaybackRate(1.15)
    expect(slowMetro.currentPlaybackRate).toBe(1.15)
    // Next beat was already scheduled at 4.0s; advancing to 4.0s fires beat 2 and schedules beat 3 at 4.0 + 60/276
    fakeSlow.advanceTime(2.25)
    vi.advanceTimersByTime(25)
    expect(slowTicks.length).toBeGreaterThanOrEqual(4)
    expect(slowTicks[3]!.scheduledTimeSec - slowTicks[2]!.scheduledTimeSec).toBeCloseTo(
      60 / (240 * 1.15),
      5,
    )

    // Invalid playbackRate falls back safely to 1.0
    slowMetro.setPlaybackRate(Number.NaN)
    expect(slowMetro.currentPlaybackRate).toBe(1)

    slowMetro.dispose()
  })

  it('aligns bar beats and phase to timeline startBeat (integer, fractional, count-in, and 6/8)', async () => {
    vi.useFakeTimers()
    const fake = createFakeAudioContext('running')
    const ticks: MetronomeTick[] = []
    const metro = new LookaheadMetronome({
      bpm: 120, // 0.5s per beat
      meter: '4/4',
      countInBeats: 4,
      lookaheadMs: 25,
      scheduleAheadSec: 0.05,
      onTick: (tick) => ticks.push(tick),
      createAudioContext: () => fake.ctx,
    })

    // 1. Starting on beat 3 (beatIndex = 2) of a 4/4 bar -> barBeatIndex [2, 3, 0, 1], accent primary ONLY at beatIndex 4
    await metro.start({ countInBeats: 4, startBeat: 2 })
    expect(ticks).toHaveLength(1)
    expect(ticks[0]).toMatchObject({ beatIndex: 2, barBeatIndex: 2, isCountIn: false, accent: 'normal' })

    for (let i = 0; i < 3; i += 1) {
      fake.advanceTime(0.5)
      vi.advanceTimersByTime(25)
    }
    expect(ticks.map((tk) => [tk.beatIndex, tk.barBeatIndex, tk.accent])).toEqual([
      [2, 2, 'normal'],
      [3, 3, 'normal'],
      [4, 0, 'primary'],
      [5, 1, 'normal'],
    ])

    // 2. Starting mid-beat (startBeat = 2.25) -> waits 0.75 * 0.5s = 0.375s for beatIndex = 3
    ticks.length = 0
    await metro.start({ countInBeats: 4, startBeat: 2.25 })
    expect(ticks).toHaveLength(0)
    fake.advanceTime(0.35)
    vi.advanceTimersByTime(25)
    expect(ticks).toHaveLength(1) // scheduled at now + 0.375s, within 0.05s lookahead from now + 0.35s
    expect(ticks[0]).toMatchObject({ beatIndex: 3, barBeatIndex: 3, accent: 'normal' })
    expect(ticks[0]!.scheduledTimeSec).toBeCloseTo(1.5 + 0.375, 5)

    // 3. Starting mid-count-in preserves countInBeats bar alignment (-2 -> barBeatIndex 2, -1 -> 3, 0 -> 0)
    ticks.length = 0
    await metro.start({ countInBeats: 4, startBeat: -2 })
    fake.advanceTime(0.5)
    vi.advanceTimersByTime(25)
    fake.advanceTime(0.5)
    vi.advanceTimersByTime(25)
    expect(ticks.map((tk) => [tk.beatIndex, tk.barBeatIndex, tk.isCountIn, tk.accent])).toEqual([
      [-2, 2, true, 'normal'],
      [-1, 3, true, 'normal'],
      [0, 0, false, 'primary'],
    ])

    // 4. 6/8 starting on beatIndex 3 schedules secondary accent immediately, then primary at beatIndex 6
    ticks.length = 0
    metro.setTempo(120, '6/8')
    await metro.start({ countInBeats: 0, startBeat: 3 })
    for (let i = 0; i < 3; i += 1) {
      fake.advanceTime(0.5)
      vi.advanceTimersByTime(25)
    }
    expect(ticks.map((tk) => [tk.beatIndex, tk.barBeatIndex, tk.accent])).toEqual([
      [3, 3, 'secondary'],
      [4, 4, 'normal'],
      [5, 5, 'normal'],
      [6, 0, 'primary'],
    ])

    metro.dispose()
  })
})
