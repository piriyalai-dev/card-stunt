/**
 * 〰️ Waveform peaks — ย่อ sample เป็นแท่งความสูงต่อ bucket (สำหรับวาดบน canvas)
 * ใช้ค่า peak (max |sample|) ต่อช่วง เพื่อให้เห็นรูปคลื่นชัดเจน
 */
export function computePeaks(samples: ArrayLike<number>, buckets: number): number[] {
  const n = samples.length
  if (n === 0 || buckets <= 0) return []
  const size = Math.ceil(n / buckets)
  const peaks: number[] = []
  for (let b = 0; b < buckets; b += 1) {
    const start = b * size
    if (start >= n) {
      peaks.push(0)
      continue
    }
    const end = Math.min(n, start + size)
    let max = 0
    for (let i = start; i < end; i += 1) {
      const v = Math.abs(samples[i] ?? 0)
      if (v > max) max = v
    }
    peaks.push(max)
  }
  return peaks
}
