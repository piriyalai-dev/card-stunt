import { describe, expect, it } from 'vitest'
import { countAffected, rippleShift } from '@/lib/timeline'

describe('timeline ripple', () => {
  const items = [
    { id: 1, start_ms: 0, duration_ms: 1000 },
    { id: 2, start_ms: 1000, duration_ms: 1000 },
    { id: 3, start_ms: 2000, duration_ms: 1000 },
  ]

  it('shifts items at/after fromMs by delta', () => {
    const out = rippleShift(items, 1000, 500)
    expect(out.map((i) => i.start_ms)).toEqual([0, 1500, 2500])
  })

  it('leaves items before fromMs untouched', () => {
    const out = rippleShift(items, 2000, 300)
    expect(out.map((i) => i.start_ms)).toEqual([0, 1000, 2300])
  })

  it('clamps negative start to 0', () => {
    const out = rippleShift(items, 1000, -5000)
    expect(out.map((i) => i.start_ms)).toEqual([0, 0, 0])
  })

  it('delta 0 returns equal copy', () => {
    const out = rippleShift(items, 1000, 0)
    expect(out.map((i) => i.start_ms)).toEqual([0, 1000, 2000])
    expect(out).not.toBe(items)
  })

  it('countAffected counts items at/after fromMs', () => {
    expect(countAffected(items, 1000)).toBe(2)
    expect(countAffected(items, 0)).toBe(3)
  })
})
