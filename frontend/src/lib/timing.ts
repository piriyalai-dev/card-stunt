/**
 * ⏱️ Timing — แกนเวลาบีต (pure) สำหรับ cheering
 *
 * frame_ms = beats × 60000 / bpm  (ตรงกับ backend core/cheering.py)
 * beat grid: เส้นทุกบีต · เน้นเส้นแรกของห้อง (bar) ตาม time_signature
 * tap tempo: ประมาณ BPM จากช่วงเวลาระหว่างการเคาะ
 */

export function frameDurationMs(beats: number, bpm: number): number {
  if (bpm <= 0) return 0
  return Math.round((beats * 60000) / bpm)
}

/** '4/4' → 4 · '8/8' → 8 · parse ไม่ได้ → 4 */
export function beatsPerBar(timeSignature: string): number {
  const m = /^\s*(\d+)\s*\/\s*(\d+)\s*$/.exec(timeSignature || '')
  if (!m) return 4
  return Math.max(1, parseInt(m[1] as string, 10))
}

export interface BeatLine {
  ms: number
  beat: number
  isBar: boolean
}

/** เส้นตารางบีตตั้งแต่ 0 ถึง totalMs (inclusive) · กันลูปเกิน MAX */
export function beatGridLines(totalMs: number, bpm: number, bpb: number, maxLines = 5000): BeatLine[] {
  if (bpm <= 0 || totalMs <= 0) return []
  const beatMs = 60000 / bpm
  const lines: BeatLine[] = []
  let i = 0
  while (i * beatMs <= totalMs + 0.5 && i < maxLines) {
    lines.push({ ms: i * beatMs, beat: i, isBar: i % bpb === 0 })
    i += 1
  }
  return lines
}

/** BPM โดยประมาณจาก timestamps (ms) ของการเคาะ — คืน null ถ้าเคาะ < 2 ครั้ง */
export function tapTempo(timestamps: number[]): number | null {
  if (timestamps.length < 2) return null
  const intervals: number[] = []
  for (let i = 1; i < timestamps.length; i += 1) {
    const d = (timestamps[i] ?? 0) - (timestamps[i - 1] ?? 0)
    if (d > 0) intervals.push(d)
  }
  if (!intervals.length) return null
  const avg = intervals.reduce((a, b) => a + b, 0) / intervals.length
  if (avg <= 0) return null
  return Math.round(60000 / avg)
}

/** clamp BPM ให้อยู่ในช่วงที่รับ (40–240) */
export function clampBpm(bpm: number): number {
  return Math.min(240, Math.max(40, Math.round(bpm)))
}

/** snap เวลา (ms) เข้ากับ marker ที่ใกล้ที่สุดภายใน threshold */
export function snapToNearest(ms: number, markers: number[], thresholdMs: number): number {
  let best = ms
  let bestDist = thresholdMs + 1
  for (const m of markers) {
    const d = Math.abs(m - ms)
    if (d <= thresholdMs && d < bestDist) {
      best = m
      bestDist = d
    }
  }
  return best
}
