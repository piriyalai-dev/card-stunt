import { describe, expect, it } from 'vitest'
import { LOUPE_SIZE, loupeLayout } from '@/lib/loupe'

describe('loupeLayout', () => {
  it('วางเหนือนิ้วโดย default', () => {
    const layout = loupeLayout(200, 400, 600, 800)
    expect(layout.placement).toBe('above')
    expect(layout.x).toBeCloseTo(200 - LOUPE_SIZE / 2)
    expect(layout.y).toBeCloseTo(400 - 76 - LOUPE_SIZE)
  })

  it('ชนขอบบน → ย้ายไปใต้นิ้ว', () => {
    const layout = loupeLayout(200, 60, 600, 800)
    expect(layout.placement).toBe('below')
    expect(layout.y).toBeCloseTo(60 + 48)
  })

  it('clamp ซ้าย/ขวาไม่ให้หลุด stage', () => {
    expect(loupeLayout(0, 400, 600, 800).x).toBe(8)
    expect(loupeLayout(600, 400, 600, 800).x).toBeCloseTo(600 - LOUPE_SIZE - 8)
  })

  it('clamp ล่างไม่ให้หลุด stage', () => {
    const layout = loupeLayout(200, 200, 600, 300)
    expect(layout.placement).toBe('below')
    expect(layout.y).toBe(300 - LOUPE_SIZE - 8)
  })

  it('stage เล็กกว่ากล่อง → clamp ที่ margin', () => {
    const layout = loupeLayout(10, 10, 100, 100)
    expect(layout.x).toBe(8)
    expect(layout.y).toBe(8)
  })
})
