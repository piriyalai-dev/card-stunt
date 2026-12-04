import { describe, expect, it } from 'vitest'
import { BORDER_ALPHA, SEAT_ALPHA_MAX, SEAT_ALPHA_MIN, SUB_GRID_ALPHA, gridOverlayLevels, smoothstep } from '@/lib/gridStyle'

describe('smoothstep', () => {
  it('0 ก่อนขอบ, 1 หลังขอบ, กลาง monotonic', () => {
    expect(smoothstep(4, 10, 0)).toBe(0)
    expect(smoothstep(4, 10, 4)).toBe(0)
    expect(smoothstep(4, 10, 10)).toBe(1)
    expect(smoothstep(4, 10, 100)).toBe(1)
    expect(smoothstep(4, 10, 7)).toBeCloseTo(0.5)
    expect(smoothstep(4, 10, 6)).toBeLessThan(smoothstep(4, 10, 8))
  })

  it('edge เท่ากันไม่หารศูนย์', () => {
    expect(smoothstep(5, 5, 4)).toBe(0)
    expect(smoothstep(5, 5, 5)).toBe(1)
  })
})

describe('gridOverlayLevels', () => {
  it('ซูมออกไกล: ซ่อนเส้นย่อย เหลือแต่เส้นแบ่งที่นั่ง', () => {
    const levels = gridOverlayLevels(2, 2)
    expect(levels.showSubGrid).toBe(false)
    expect(levels.subGridAlpha).toBe(0)
    expect(levels.showSeatGrid).toBe(false)
    expect(levels.seatAlpha).toBe(SEAT_ALPHA_MIN)
    expect(gridOverlayLevels(2, 3).showSeatGrid).toBe(true)
  })

  it('ขอบ sub-grid ที่ 4px ยัง alpha 0 แต่เริ่มแสดง', () => {
    const levels = gridOverlayLevels(4, 40)
    expect(levels.showSubGrid).toBe(true)
    expect(levels.subGridAlpha).toBe(0)
  })

  it('ซูมเข้าถึง 10px: เส้นย่อยเต็มความเข้ม', () => {
    const levels = gridOverlayLevels(10, 100)
    expect(levels.subGridAlpha).toBeCloseTo(SUB_GRID_ALPHA)
  })

  it('alpha เพิ่ม monotonically ตาม cellSize', () => {
    const samples = [4, 5, 6, 7, 8, 9, 10].map((size) => gridOverlayLevels(size, size * 5).subGridAlpha)
    for (let i = 1; i < samples.length; i += 1) {
      expect(samples[i]!).toBeGreaterThanOrEqual(samples[i - 1]!)
    }
  })

  it('เส้นแบ่งที่นั่งไม่หายแม้ซูมไกลสุด และเข้มขึ้นเมื่อใกล้', () => {
    expect(gridOverlayLevels(0.5, 0.5).seatAlpha).toBeCloseTo(SEAT_ALPHA_MIN)
    expect(gridOverlayLevels(2, 100).seatAlpha).toBeCloseTo(SEAT_ALPHA_MAX)
  })

  it('ซ่อน seat grid เมื่อ bloc เล็กกว่า 3px', () => {
    expect(gridOverlayLevels(1, 2.9).showSeatGrid).toBe(false)
    expect(gridOverlayLevels(1, 3).showSeatGrid).toBe(true)
  })

  it('border alpha คงที่', () => {
    expect(gridOverlayLevels(1, 1).borderAlpha).toBe(BORDER_ALPHA)
    expect(gridOverlayLevels(20, 200).borderAlpha).toBe(BORDER_ALPHA)
  })
})
