import { describe, expect, it } from 'vitest'
import { computePeaks } from '@/lib/waveform'

describe('waveform peaks', () => {
  it('computes max amplitude per bucket', () => {
    const s = [0, 0.5, -0.9, 0.1, 0.2, -0.3]
    // 2 buckets × 3 samples: [0,0.5,-0.9]→0.9 · [0.1,0.2,-0.3]→0.3
    expect(computePeaks(s, 2)).toEqual([0.9, 0.3])
  })

  it('silence → zeros', () => {
    expect(computePeaks([0, 0, 0, 0], 2)).toEqual([0, 0])
  })

  it('pads buckets beyond sample length with zero', () => {
    // n=2, buckets=4 → size=ceil(0.5)=1 → 2 samples เต็ม 2 bucket แรก ที่เหลือ 0
    expect(computePeaks([1, 1], 4)).toEqual([1, 1, 0, 0])
  })

  it('handles empty / invalid buckets', () => {
    expect(computePeaks([], 10)).toEqual([])
    expect(computePeaks([1, 2, 3], 0)).toEqual([])
  })
})
