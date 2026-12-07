/**
 * Web Audio Lookahead Metronome & Tap Tempo Tracker สำหรับระบบซ้อมแสตนเชียร์
 * (TIMELINE-SPEC §1.2, UI-SPEC §6, §11 — รองรับ 4/4, 3/4, 2/4, 6/8 และ count-in pre-roll)
 */

import { beatsPerBar } from './timelineCompiler'

export type BeatAccent = 'primary' | 'secondary' | 'normal'
export type MetronomeAudioState = 'running' | 'suspended' | 'unsupported'

export interface TapTempoResult {
  bpm: number | null
  tapCount: number
  resetOccurred: boolean
}

export interface MetronomeTick {
  beatIndex: number
  barBeatIndex: number
  isCountIn: boolean
  accent: BeatAccent
  scheduledTimeSec: number
}

export interface MetronomeStartOptions {
  countInBeats?: number
  startBeat?: number
}

export interface MetronomeOptions {
  bpm: number
  meter?: string
  countInBeats?: number
  playbackRate?: number
  lookaheadMs?: number
  scheduleAheadSec?: number
  onTick?: (tick: MetronomeTick) => void
  onAudioStateChange?: (state: MetronomeAudioState) => void
  createAudioContext?: () => AudioContextLike | null
}

export interface AudioParamLike {
  setValueAtTime(value: number, startTime: number): unknown
  exponentialRampToValueAtTime(value: number, endTime: number): unknown
}

export interface OscillatorNodeLike {
  type: OscillatorType
  frequency: AudioParamLike
  connect(destination: unknown): unknown
  start(when?: number): void
  stop(when?: number): void
}

export interface GainNodeLike {
  gain: AudioParamLike
  connect(destination: unknown): unknown
}

export interface AudioContextLike {
  readonly currentTime: number
  readonly state: AudioContextState
  readonly destination: unknown
  createOscillator(): OscillatorNodeLike
  createGain(): GainNodeLike
  resume(): Promise<void>
  close(): Promise<void>
}

export const TAP_TEMPO_MIN_BPM = 40
export const TAP_TEMPO_MAX_BPM = 240
export const TAP_TEMPO_RESET_GAP_MS = 2_500
export const TAP_TEMPO_MAX_INTERVALS = 8
export const TAP_TEMPO_MIN_TAPS = 3
export const METRONOME_MIN_PLAYBACK_RATE = 0.25
export const METRONOME_MAX_PLAYBACK_RATE = 2.0

function clampPlaybackRate(rate: number | undefined): number {
  if (typeof rate !== 'number' || !Number.isFinite(rate) || rate <= 0) return 1
  return Math.max(METRONOME_MIN_PLAYBACK_RATE, Math.min(METRONOME_MAX_PLAYBACK_RATE, rate))
}

/** เน้นจังหวะของห้องเพลง: 6/8 เน้นบีต 1 (index 0) และบีต 4 (index 3); อื่นๆ เน้นบีต 1 (index 0). */
export function beatAccent(barBeatIndex: number, meter: string): BeatAccent {
  const bpb = beatsPerBar(meter)
  const normalized = ((barBeatIndex % bpb) + bpb) % bpb
  if (normalized === 0) return 'primary'
  if (meter === '6/8' && normalized === 3) return 'secondary'
  return 'normal'
}

/** คำอธิบายสัดส่วนจังหวะสำหรับ UI (รวมคำอธิบาย 6/8 พัลส์ต่อห้อง / จังหวะใหญ่ต่อนาที). */
export function describeMeter(meter: string, bpm: number): string {
  const bpb = beatsPerBar(meter)
  if (meter === '6/8') {
    const dottedQuarterBpm = Math.round(bpm / 3)
    return `6/8 — ${bpb} พัลส์/ห้อง (เน้นจังหวะ 1 และ 4 · ≈ ${dottedQuarterBpm} จังหวะใหญ่/นาที)`
  }
  return `${meter} — ${bpb} บีต/ห้อง (${bpm} BPM)`
}

function computeMedian(values: readonly number[]): number {
  const sorted = [...values].sort((a, b) => a - b)
  const mid = Math.floor(sorted.length / 2)
  if (sorted.length % 2 === 1) {
    return sorted[mid]!
  }
  return (sorted[mid - 1]! + sorted[mid]!) / 2
}

/**
 * Tap Tempo Tracker พร้อม outlier filter:
 * - รีเซ็ตชุดเดิมเมื่อเว้นช่วง > 2,500 ms
 * - เก็บสูงสุด 8 ช่วงล่าสุด (9 taps)
 * - ต้องเคาะอย่างน้อย 3 ครั้ง (2 ช่วง) ก่อนคำนวณ BPM
 * - ตัด outlier นอก [0.65 × median, 1.35 × median] แล้ว clamp ใน [40, 240]
 */
export class TapTempoTracker {
  private lastTapMs: number | null = null
  private intervals: number[] = []
  private tapCount = 0

  tap(nowMs: number = Date.now()): TapTempoResult {
    let resetOccurred = false
    if (this.lastTapMs !== null && nowMs - this.lastTapMs > TAP_TEMPO_RESET_GAP_MS) {
      this.reset()
      resetOccurred = true
    }

    if (this.lastTapMs !== null) {
      const delta = nowMs - this.lastTapMs
      if (delta > 0) {
        this.intervals.push(delta)
        if (this.intervals.length > TAP_TEMPO_MAX_INTERVALS) {
          this.intervals.shift()
        }
      }
    }

    this.lastTapMs = nowMs
    this.tapCount += 1

    if (this.tapCount < TAP_TEMPO_MIN_TAPS || this.intervals.length < TAP_TEMPO_MIN_TAPS - 1) {
      return { bpm: null, tapCount: this.tapCount, resetOccurred }
    }

    const median = computeMedian(this.intervals)
    const lower = 0.65 * median
    const upper = 1.35 * median
    const filtered = this.intervals.filter((d) => d >= lower && d <= upper)
    const usable = filtered.length > 0 ? filtered : this.intervals
    const mean = usable.reduce((acc, v) => acc + v, 0) / usable.length
    const rawBpm = Math.round(60_000 / mean)
    const clampedBpm = Math.max(TAP_TEMPO_MIN_BPM, Math.min(TAP_TEMPO_MAX_BPM, rawBpm))

    return {
      bpm: clampedBpm,
      tapCount: this.tapCount,
      resetOccurred,
    }
  }

  reset(): void {
    this.lastTapMs = null
    this.intervals = []
    this.tapCount = 0
  }
}

function defaultCreateAudioContext(): AudioContextLike | null {
  const AudioCtx =
    typeof globalThis.AudioContext !== 'undefined' ? globalThis.AudioContext : undefined
  if (!AudioCtx) return null
  return new AudioCtx()
}

function accentFrequencyHz(accent: BeatAccent, isCountIn: boolean): number {
  if (isCountIn) return accent === 'primary' ? 1200 : 880
  if (accent === 'primary') return 1000
  if (accent === 'secondary') return 750
  return 550
}

/**
 * Web Audio Lookahead Metronome (25ms scheduler / 100ms lookahead window)
 * รองรับ count-in pre-roll (-countInBeats .. -1 -> 0, 1, ...) และ Autoplay policy fallback
 */
export class LookaheadMetronome {
  private bpm: number
  private meter: string
  private countInBeats: number
  private playbackRate: number
  private readonly lookaheadMs: number
  private readonly scheduleAheadSec: number
  private readonly onTick?: (tick: MetronomeTick) => void
  private readonly onAudioStateChange?: (state: MetronomeAudioState) => void
  private readonly createAudioContext: () => AudioContextLike | null

  private ctx: AudioContextLike | null = null
  private timerId: ReturnType<typeof setInterval> | null = null
  private running = false
  private runId = 0
  private nextBeatIndex = 0
  private nextNoteTimeSec = 0
  private audioState: MetronomeAudioState = 'unsupported'

  constructor(options: MetronomeOptions) {
    this.bpm = Math.max(TAP_TEMPO_MIN_BPM, Math.min(TAP_TEMPO_MAX_BPM, Math.round(options.bpm)))
    this.meter = options.meter ?? '4/4'
    this.countInBeats = Math.max(0, Math.trunc(options.countInBeats ?? 0))
    this.playbackRate = clampPlaybackRate(options.playbackRate)
    this.lookaheadMs = options.lookaheadMs ?? 25
    this.scheduleAheadSec = options.scheduleAheadSec ?? 0.1
    this.onTick = options.onTick
    this.onAudioStateChange = options.onAudioStateChange
    this.createAudioContext = options.createAudioContext ?? defaultCreateAudioContext
  }

  get isRunning(): boolean {
    return this.running
  }

  get currentAudioState(): MetronomeAudioState {
    return this.audioState
  }

  get currentPlaybackRate(): number {
    return this.playbackRate
  }

  private setAudioState(next: MetronomeAudioState): void {
    if (this.audioState !== next) {
      this.audioState = next
      this.onAudioStateChange?.(next)
    }
  }

  private ensureContext(): AudioContextLike | null {
    if (this.ctx) return this.ctx
    try {
      const created = this.createAudioContext()
      if (!created) {
        this.setAudioState('unsupported')
        return null
      }
      this.ctx = created
      this.setAudioState(created.state === 'running' ? 'running' : 'suspended')
      return created
    } catch {
      this.setAudioState('unsupported')
      return null
    }
  }

  private readContextState(ctx: AudioContextLike): AudioContextState {
    return ctx.state
  }

  async unlockAudio(): Promise<boolean> {
    const ctx = this.ensureContext()
    if (!ctx) return false
    if (this.readContextState(ctx) === 'running') {
      this.setAudioState('running')
      return true
    }
    const runId = this.runId
    try {
      await ctx.resume()
    } catch {
      // Autoplay blocked or suspended context
    }
    if (runId !== this.runId) return false
    const unlocked = this.readContextState(ctx) === 'running'
    this.setAudioState(unlocked ? 'running' : 'suspended')
    return unlocked
  }

  async start(countInBeatsOrOptions?: number | MetronomeStartOptions): Promise<MetronomeAudioState> {
    const opts =
      typeof countInBeatsOrOptions === 'number' || countInBeatsOrOptions === undefined
        ? { countInBeats: countInBeatsOrOptions }
        : countInBeatsOrOptions
    if (opts.countInBeats !== undefined) {
      this.countInBeats = Math.max(0, Math.trunc(opts.countInBeats))
    }
    this.stop()
    const runId = this.runId

    const ctx = this.ensureContext()
    if (ctx && ctx.state === 'suspended') {
      await this.unlockAudio()
    }
    if (runId !== this.runId) return this.audioState

    const nowSec = ctx?.currentTime ?? performance.now() / 1000
    const startBeat = opts.startBeat
    this.running = true
    if (startBeat !== undefined && Number.isFinite(startBeat)) {
      const secPerBeat = 60 / (this.bpm * this.playbackRate)
      const firstBeatIndex = Math.ceil(startBeat - 1e-6) || 0
      const delayBeats = Math.max(0, firstBeatIndex - startBeat)
      this.nextBeatIndex = firstBeatIndex
      this.nextNoteTimeSec = nowSec + delayBeats * secPerBeat
    } else {
      this.nextBeatIndex = -this.countInBeats
      this.nextNoteTimeSec = nowSec
    }

    this.timerId = setInterval(() => {
      this.schedulerTick()
    }, this.lookaheadMs)
    this.schedulerTick()

    return this.audioState
  }

  stop(): void {
    this.runId += 1
    this.running = false
    if (this.timerId !== null) {
      clearInterval(this.timerId)
      this.timerId = null
    }
  }

  setTempo(bpm: number, meter?: string): void {
    this.bpm = Math.max(TAP_TEMPO_MIN_BPM, Math.min(TAP_TEMPO_MAX_BPM, Math.round(bpm)))
    if (meter !== undefined) {
      this.meter = meter
    }
  }

  setPlaybackRate(rate: number): void {
    this.playbackRate = clampPlaybackRate(rate)
  }

  dispose(): void {
    this.stop()
    if (this.ctx) {
      void this.ctx.close().catch(() => {})
      this.ctx = null
    }
  }

  private scheduleAudioClick(timeSec: number, accent: BeatAccent, isCountIn: boolean): void {
    const ctx = this.ctx
    if (!ctx || ctx.state !== 'running') return
    const osc = ctx.createOscillator()
    const gain = ctx.createGain()
    osc.type = 'triangle'
    osc.frequency.setValueAtTime(accentFrequencyHz(accent, isCountIn), timeSec)
    gain.gain.setValueAtTime(accent === 'primary' ? 0.3 : 0.18, timeSec)
    gain.gain.exponentialRampToValueAtTime(0.001, timeSec + 0.03)
    osc.connect(gain)
    gain.connect(ctx.destination)
    osc.start(timeSec)
    osc.stop(timeSec + 0.035)
  }

  private schedulerTick(): void {
    if (!this.running) return
    const nowSec = this.ctx?.currentTime ?? performance.now() / 1000
    const horizonSec = this.ctx ? nowSec + this.scheduleAheadSec : nowSec
    const secPerBeat = 60 / (this.bpm * this.playbackRate)
    const bpb = beatsPerBar(this.meter)

    while (this.nextNoteTimeSec <= horizonSec) {
      const beatIndex = this.nextBeatIndex
      const isCountIn = beatIndex < 0
      const barBeatIndex = isCountIn
        ? ((this.countInBeats + beatIndex) % bpb + bpb) % bpb
        : ((beatIndex % bpb) + bpb) % bpb
      const accent = beatAccent(barBeatIndex, this.meter)

      this.scheduleAudioClick(this.nextNoteTimeSec, accent, isCountIn)
      this.onTick?.({
        beatIndex,
        barBeatIndex,
        isCountIn,
        accent,
        scheduledTimeSec: this.nextNoteTimeSec,
      })

      this.nextBeatIndex += 1
      this.nextNoteTimeSec += secPerBeat
    }
  }
}
