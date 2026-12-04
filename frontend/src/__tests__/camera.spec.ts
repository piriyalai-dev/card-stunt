import { describe, expect, it } from 'vitest'
import {
  MAX_CELL_SIZE,
  MIN_CELL_SIZE,
  cameraFromOrigin,
  clampCamera,
  fitCamera,
  interpolateCamera,
  originOf,
  panBy,
  pinchBaseline,
  pinchCamera,
  pointToCell,
  stepInertia,
  zoomAt,
  type Camera,
  type Viewport,
} from '@/lib/camera'

const viewport: Viewport = { width: 200, height: 200 }

function camera(partial: Partial<Camera> = {}): Camera {
  return { cellSize: 4, panX: 0, panY: 0, ...partial }
}

describe('camera origin', () => {
  it('จัดกริดกลาง viewport', () => {
    expect(originOf(camera({ cellSize: 2 }), { width: 100, height: 100 }, 10, 10)).toEqual({
      x: 40,
      y: 40,
    })
  })

  it('cameraFromOrigin เป็น inverse ของ originOf', () => {
    const original = camera({ cellSize: 3.5, panX: 17, panY: -9 })
    const origin = originOf(original, viewport, 20, 30)
    const roundTrip = cameraFromOrigin(origin.x, origin.y, original.cellSize, viewport, 20, 30)
    expect(roundTrip.cellSize).toBeCloseTo(original.cellSize)
    expect(roundTrip.panX).toBeCloseTo(original.panX)
    expect(roundTrip.panY).toBeCloseTo(original.panY)
  })
})

describe('fit', () => {
  it('พอดี 88% ของด้านที่แคบกว่า และ pan กลับ 0', () => {
    const fitted = fitCamera({ width: 100, height: 100 }, 10, 10)
    expect(fitted.cellSize).toBeCloseTo(8.8)
    expect(fitted.panX).toBe(0)
    expect(fitted.panY).toBe(0)
  })

  it('clamp ขนาดช่องขั้นต่ำ/สูงสุด', () => {
    expect(fitCamera({ width: 10, height: 10 }, 10_000, 10_000).cellSize).toBe(MIN_CELL_SIZE)
    expect(fitCamera({ width: 1000, height: 1000 }, 1, 1).cellSize).toBe(MAX_CELL_SIZE)
  })

  it('กริดขนาด 0 ไม่ throw', () => {
    expect(fitCamera(viewport, 0, 0).cellSize).toBe(MIN_CELL_SIZE)
  })
})

describe('zoomAt', () => {
  it('จุดบนกริดใต้ anchor อยู่ที่เดิมหลังซูม', () => {
    const before = camera({ cellSize: 5 })
    const anchorX = 120
    const anchorY = 80
    const after = zoomAt(before, 2, anchorX, anchorY, viewport, 20, 20)
    const beforeOrigin = originOf(before, viewport, 20, 20)
    const afterOrigin = originOf(after, viewport, 20, 20)
    const beforeGx = (anchorX - beforeOrigin.x) / before.cellSize
    const afterGx = (anchorX - afterOrigin.x) / after.cellSize
    const beforeGy = (anchorY - beforeOrigin.y) / before.cellSize
    const afterGy = (anchorY - afterOrigin.y) / after.cellSize
    expect(afterGx).toBeCloseTo(beforeGx)
    expect(afterGy).toBeCloseTo(beforeGy)
    expect(after.cellSize).toBeCloseTo(10)
  })

  it('ซูมเกินขอบแล้วคืน camera เดิมเมื่อถึง limit', () => {
    const atMax = camera({ cellSize: MAX_CELL_SIZE })
    expect(zoomAt(atMax, 2, 100, 100, viewport, 20, 20)).toBe(atMax)
  })
})

describe('pan + bounds clamp', () => {
  it('panBy เลื่อนตาม delta', () => {
    const moved = panBy(camera(), 10, -5, viewport, 20, 20)
    const origin = originOf(moved, viewport, 20, 20)
    expect(origin.x).toBeCloseTo(originOf(camera(), viewport, 20, 20).x + 10)
    expect(origin.y).toBeCloseTo(originOf(camera(), viewport, 20, 20).y - 5)
  })

  it('เหวี่ยงไกลแค่ไหนก็ยังเห็นกริดอย่างน้อย 25px (ครึ่งกริด)', () => {
    const flung = clampCamera(camera({ cellSize: 5, panX: 1e6, panY: -1e6 }), { width: 100, height: 100 }, 10, 10)
    const origin = originOf(flung, { width: 100, height: 100 }, 10, 10)
    expect(origin.x).toBeCloseTo(75)
    expect(origin.y).toBeCloseTo(-25)
  })
})

describe('pinch', () => {
  it('midpoint เดิมเกาะ midpoint ใหม่ และ scale ตาม spread', () => {
    const before = camera({ cellSize: 4 })
    const prev = { anchorX: 100, anchorY: 100, spread: 20 }
    const next = { anchorX: 120, anchorY: 100, spread: 40 }
    const after = pinchCamera(before, prev, next, viewport, 20, 20)
    expect(after.cellSize).toBeCloseTo(8)
    const beforeOrigin = originOf(before, viewport, 20, 20)
    const afterOrigin = originOf(after, viewport, 20, 20)
    expect((next.anchorX - afterOrigin.x) / after.cellSize).toBeCloseTo(
      (prev.anchorX - beforeOrigin.x) / before.cellSize,
    )
  })

  it('pinchBaseline คำนวณ centroid + spread', () => {
    const baseline = pinchBaseline([
      { x: 80, y: 100 },
      { x: 120, y: 100 },
    ])
    expect(baseline.anchorX).toBeCloseTo(100)
    expect(baseline.anchorY).toBeCloseTo(100)
    expect(baseline.spread).toBeCloseTo(20)
  })
})

describe('inertia', () => {
  it('ลดความเร็วและเลื่อน camera ตามเฟรม', () => {
    const started = stepInertia(
      camera({ cellSize: 1 }),
      { vx: 1, vy: 0 },
      16.667,
      { width: 2000, height: 2000 },
      2000,
      2000,
    )
    expect(started.stopped).toBe(false)
    expect(started.velocity.vx).toBeCloseTo(0.94)
    expect(started.camera.panX).toBeCloseTo(0.94 * 16.667)
  })

  it('ชนขอบแล้ว zero velocity แกนนั้น', () => {
    const atEdge = clampCamera(camera({ cellSize: 1, panX: 1e6 }), viewport, 20, 20)
    const step = stepInertia(atEdge, { vx: 1, vy: 0 }, 16.667, viewport, 20, 20)
    expect(step.velocity.vx).toBe(0)
  })

  it('หยุดเมื่อความเร็วต่ำกว่า threshold', () => {
    let current = camera({ cellSize: 1 })
    let velocity = { vx: 0.03, vy: 0 }
    let stopped = false
    for (let i = 0; i < 100 && !stopped; i += 1) {
      const step = stepInertia(current, velocity, 16.667, { width: 5000, height: 5000 }, 5000, 5000)
      current = step.camera
      velocity = step.velocity
      stopped = step.stopped
    }
    expect(stopped).toBe(true)
  })
})

describe('fit animation interpolation', () => {
  it('u=0 คืน from, u=1 คืน to', () => {
    const from = camera({ cellSize: 2, panX: 10 })
    const to = camera({ cellSize: 8, panX: -20 })
    expect(interpolateCamera(from, to, 0, viewport, 20, 20).cellSize).toBeCloseTo(2)
    expect(interpolateCamera(from, to, 1, viewport, 20, 20).cellSize).toBeCloseTo(8)
  })

  it('u กลางอยู่ระหว่างสองค่า', () => {
    const from = camera({ cellSize: 2 })
    const to = camera({ cellSize: 8 })
    const middle = interpolateCamera(from, to, 0.5, viewport, 20, 20)
    expect(middle.cellSize).toBeGreaterThan(2)
    expect(middle.cellSize).toBeLessThan(8)
  })
})

describe('pointToCell', () => {
  const transform = { originX: 10, originY: 20, cellSize: 5 }

  it('แปลงพิกัดเป็นช่อง (floor)', () => {
    expect(pointToCell(10, 20, transform, 10, 10)).toEqual({ col: 0, row: 0, inside: true })
    expect(pointToCell(14.9, 24.9, transform, 10, 10)).toEqual({ col: 0, row: 0, inside: true })
    expect(pointToCell(15, 25, transform, 10, 10)).toEqual({ col: 1, row: 1, inside: true })
  })

  it('ค่าติดลบ/เกินกริด → inside=false แต่ยังคืน col/row', () => {
    expect(pointToCell(9, 20, transform, 10, 10)).toEqual({ col: -1, row: 0, inside: false })
    expect(pointToCell(10, 19, transform, 10, 10)).toEqual({ col: 0, row: -1, inside: false })
    expect(pointToCell(70, 20, transform, 10, 10)).toEqual({ col: 12, row: 0, inside: false })
  })
})
