/**
 * 🥁 Metronome — WebAudio click แบบ lookahead scheduler
 *
 * วางเสียงล่วงหน้า 100ms ด้วย `AudioContext.currentTime` (แม่นกว่า setTimeout ตรง ๆ)
 * เน้นบีตแรกของห้อง (ความถี่สูงกว่า) — 4/4 เน้นทุกบีตที่ 0 mod 4
 */

export interface Metronome {
  start: (bpm: number, beatsPerBar: number) => void
  stop: () => void
  isRunning: () => boolean
}

type AudioCtxCtor = typeof AudioContext

export function createMetronome(): Metronome {
  let ctx: AudioContext | null = null
  let lookaheadTimer: number | null = null
  let running = false
  let bpm = 180
  let bpb = 4
  let nextNoteTime = 0
  let beat = 0

  function ensureCtx(): AudioContext | null {
    if (ctx) return ctx
    if (typeof window === 'undefined') return null
    const Ctor = (window.AudioContext ?? (window as unknown as { webkitAudioContext?: AudioCtxCtor }).webkitAudioContext)
    if (!Ctor) return null
    ctx = new Ctor()
    return ctx
  }

  function scheduleClick(time: number, accent: boolean): void {
    if (!ctx) return
    const osc = ctx.createOscillator()
    const gain = ctx.createGain()
    osc.type = 'sine'
    osc.frequency.value = accent ? 1245 : 1000
    osc.connect(gain)
    gain.connect(ctx.destination)
    gain.gain.setValueAtTime(0.0001, time)
    gain.gain.exponentialRampToValueAtTime(0.25, time + 0.001)
    gain.gain.exponentialRampToValueAtTime(0.0001, time + 0.05)
    osc.start(time)
    osc.stop(time + 0.06)
  }

  function scheduler(): void {
    if (!ctx || !running) return
    while (nextNoteTime < ctx.currentTime + 0.1) {
      scheduleClick(nextNoteTime, beat % bpb === 0)
      nextNoteTime += 60 / bpm
      beat += 1
    }
  }

  return {
    start(_bpm, _bpb) {
      bpm = _bpm > 0 ? _bpm : 180
      bpb = _bpb > 0 ? _bpb : 4
      if (running) return
      const c = ensureCtx()
      if (!c) return
      // รีซูม context ถ้า browser ระงับไว้ (autoplay policy)
      if (c.state === 'suspended') void c.resume()
      running = true
      beat = 0
      nextNoteTime = c.currentTime + 0.05
      lookaheadTimer = window.setInterval(scheduler, 25)
    },
    stop() {
      running = false
      if (lookaheadTimer) window.clearInterval(lookaheadTimer)
      lookaheadTimer = null
    },
    isRunning() {
      return running
    },
  }
}
