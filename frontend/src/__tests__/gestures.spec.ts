import { describe, expect, it } from 'vitest'
import {
  GESTURE_DEFAULTS,
  GestureRecognizer,
  type GesturePointerInput,
} from '@/lib/gestures'

function touch(
  id: number,
  x: number,
  y: number,
  extra: Partial<GesturePointerInput> = {},
): GesturePointerInput {
  return { id, pointerType: 'touch', clientX: x, clientY: y, button: 0, width: 10, height: 10, ...extra }
}

function pen(id: number, x: number, y: number): GesturePointerInput {
  return { id, pointerType: 'pen', clientX: x, clientY: y, button: 0 }
}

function mouse(id: number, x: number, y: number, button = 0): GesturePointerInput {
  return { id, pointerType: 'mouse', clientX: x, clientY: y, button }
}

describe('touch stroke delay + stray cancellation', () => {
  it('หน่วง 45ms ก่อนเริ่มวาด', () => {
    const r = new GestureRecognizer()
    expect(r.pointerDown(touch(1, 10, 10), { now: 0 })).toEqual([])
    expect(r.currentState).toBe('pending-stroke')
    expect(r.tick(44)).toEqual([])
    expect(r.tick(45)).toEqual([{ type: 'stroke-start', pointerId: 1, x: 10, y: 10 }])
    expect(r.currentState).toBe('drawing')
  })

  it('ขยับเกิน slop ก่อนครบ delay → เริ่มวาดทันที', () => {
    const r = new GestureRecognizer()
    r.pointerDown(touch(1, 0, 0), { now: 0 })
    const actions = r.pointerMove(touch(1, 7, 0), 10)
    expect(actions).toContainEqual({ type: 'stroke-start', pointerId: 1, x: 0, y: 0 })
    expect(actions).toContainEqual({ type: 'stroke-move', pointerId: 1, x: 7, y: 0 })
    expect(r.currentState).toBe('drawing')
  })

  it('นิ้วที่ 2 ลงระหว่าง delay → ไม่มีจุดสีหลุด, เข้า camera', () => {
    const r = new GestureRecognizer()
    r.pointerDown(touch(1, 10, 10), { now: 0 })
    const actions = r.pointerDown(touch(2, 50, 10), { now: 10 })
    expect(actions).toEqual([])
    expect(r.currentState).toBe('camera')
  })

  it('เริ่มวาดแล้วนิ้วที่ 2 ลงเร็ว/นิ่ง → stroke-cancel', () => {
    const r = new GestureRecognizer()
    r.pointerDown(touch(1, 10, 10), { now: 0 })
    r.tick(GESTURE_DEFAULTS.strokeStartDelayTouchMs)
    r.pointerMove(touch(1, 11, 10), 50)
    const actions = r.pointerDown(touch(2, 60, 10), { now: 60 })
    expect(actions).toContainEqual({ type: 'stroke-cancel' })
    expect(r.currentState).toBe('camera')
  })

  it('วาดไปไกลแล้วนิ้วที่ 2 ลง → stroke-end (เก็บงาน)', () => {
    const r = new GestureRecognizer()
    r.pointerDown(touch(1, 10, 10), { now: 0 })
    r.tick(45)
    r.pointerMove(touch(1, 12, 10), 50)
    r.pointerMove(touch(1, 14, 10), 60)
    r.pointerMove(touch(1, 20, 10), 70)
    const actions = r.pointerDown(touch(2, 60, 10), { now: 80 })
    expect(actions.some((a) => a.type === 'stroke-end')).toBe(true)
    expect(actions.some((a) => a.type === 'stroke-cancel')).toBe(false)
  })

  it('แตะเร็ว → start + end ที่จุดเดิม', () => {
    const r = new GestureRecognizer()
    r.pointerDown(touch(1, 10, 10), { now: 0 })
    const actions = r.pointerUp(touch(1, 10, 10), 20)
    expect(actions).toEqual([
      { type: 'stroke-start', pointerId: 1, x: 10, y: 10 },
      { type: 'stroke-end', pointerId: 1, x: 10, y: 10 },
    ])
    expect(r.currentState).toBe('idle')
  })
})

describe('pinch + two-finger pan', () => {
  it('pinch ที่ midpoint: spread เพิ่มและ centroid เลื่อน', () => {
    const r = new GestureRecognizer()
    r.pointerDown(touch(1, 100, 100), { now: 0 })
    r.pointerDown(touch(2, 140, 100), { now: 5 })
    const actions = r.pointerMove(touch(1, 80, 100), 10)
    expect(actions).toHaveLength(1)
    const pinch = actions[0]!
    expect(pinch.type).toBe('pinch')
    if (pinch.type !== 'pinch') return
    expect(pinch.prev.anchorX).toBeCloseTo(120)
    expect(pinch.prev.spread).toBeCloseTo(20)
    expect(pinch.next.anchorX).toBeCloseTo(110)
    expect(pinch.next.spread).toBeCloseTo(30)
  })

  it('ขยับต่ำกว่า slop → ไม่มี action', () => {
    const r = new GestureRecognizer()
    r.pointerDown(touch(1, 100, 100), { now: 0 })
    r.pointerDown(touch(2, 140, 100), { now: 5 })
    expect(r.pointerMove(touch(1, 101, 100), 10)).toEqual([])
  })

  it('เหลือนิ้วเดียวหลัง pinch → ลากเลื่อน (pan) ไม่เริ่มวาด', () => {
    const r = new GestureRecognizer()
    r.pointerDown(touch(1, 100, 100), { now: 0 })
    r.pointerDown(touch(2, 140, 100), { now: 5 })
    r.pointerMove(touch(1, 80, 100), 10)
    r.pointerUp(touch(1, 80, 100), 20)
    const actions = r.pointerMove(touch(2, 150, 100), 30)
    expect(actions).toContainEqual({ type: 'pan', dx: 10, dy: 0 })
    expect(r.currentState).toBe('camera')
  })

  it('เพิ่มนิ้วที่ 3 ระหว่าง pinch → rebase ไม่กระโดด', () => {
    const r = new GestureRecognizer()
    r.pointerDown(touch(1, 100, 100), { now: 0 })
    r.pointerDown(touch(2, 140, 100), { now: 5 })
    r.pointerMove(touch(1, 80, 100), 10)
    const actions = r.pointerDown(touch(3, 200, 100), { now: 20 })
    expect(actions).toEqual([])
    expect(r.currentState).toBe('camera')
  })
})

describe('single-finger pan + inertia', () => {
  it('forcePan: ลากนิ้วเดียว → pan', () => {
    const r = new GestureRecognizer()
    r.pointerDown(touch(1, 0, 0), { now: 0, forcePan: true })
    expect(r.currentState).toBe('pending-pan')
    const actions = r.pointerMove(touch(1, 10, 5), 10)
    expect(actions).toEqual([{ type: 'pan', dx: 10, dy: 5 }])
    expect(r.currentState).toBe('panning')
  })

  it('ปัดเร็วแล้วปล่อย → inertia-start', () => {
    const r = new GestureRecognizer()
    r.pointerDown(touch(1, 0, 0), { now: 0, forcePan: true })
    r.pointerMove(touch(1, 40, 0), 10)
    const actions = r.pointerUp(touch(1, 40, 0), 15)
    expect(actions.some((a) => a.type === 'inertia-start')).toBe(true)
  })

  it('ปล่อยช้า → ไม่มี inertia', () => {
    const r = new GestureRecognizer()
    r.pointerDown(touch(1, 0, 0), { now: 0, forcePan: true })
    r.pointerMove(touch(1, 10, 0), 10)
    const actions = r.pointerUp(touch(1, 10, 0), 500)
    expect(actions.some((a) => a.type === 'inertia-start')).toBe(false)
  })
})

describe('stylus-only + palm rejection', () => {
  it('stylus-only: นิ้วเดียว pan, สองนิ้ว pinch', () => {
    const r = new GestureRecognizer()
    r.pointerDown(touch(1, 0, 0), { now: 0, stylusOnly: true })
    expect(r.currentState).toBe('pending-pan')
    const actions = r.pointerMove(touch(1, 20, 0), 10)
    expect(actions).toEqual([{ type: 'pan', dx: 20, dy: 0 }])
  })

  it('stylus-only: ปากกาวาดทันที', () => {
    const r = new GestureRecognizer()
    const actions = r.pointerDown(pen(1, 10, 10), { now: 0, stylusOnly: true })
    expect(actions).toContainEqual({ type: 'stroke-start', pointerId: 1, x: 10, y: 10 })
    expect(r.currentState).toBe('drawing')
  })

  it('ฝ่ามือ (สัมผัสใหญ่) ถูกเพิกเฉย', () => {
    const r = new GestureRecognizer()
    expect(r.pointerDown(touch(1, 0, 0, { width: 60 }), { now: 0 })).toEqual([])
    expect(r.currentState).toBe('idle')
  })

  it('ปากกากำลังวาด → นิ้วใหม่ถูกเพิกเฉย (palm rejection)', () => {
    const r = new GestureRecognizer()
    r.pointerDown(pen(1, 10, 10), { now: 0 })
    expect(r.pointerDown(touch(2, 50, 50), { now: 5 })).toEqual([])
    expect(r.hasPointer(2)).toBe(false)
    expect(r.currentState).toBe('drawing')
  })

  it('ตรวจพบปากกาครั้งแรกครั้งเดียว', () => {
    const r = new GestureRecognizer()
    expect(r.pointerDown(pen(1, 0, 0), { now: 0 })).toContainEqual({ type: 'pen-detected' })
    r.pointerUp(pen(1, 0, 0), 10)
    expect(r.pointerDown(pen(2, 0, 0), { now: 20 })).not.toContainEqual({
      type: 'pen-detected',
    })
  })
})

describe('cancel / reset / mouse', () => {
  it('pointercancel ตอน stroke สั้น → stroke-cancel', () => {
    const r = new GestureRecognizer()
    r.pointerDown(touch(1, 10, 10), { now: 0 })
    r.tick(45)
    r.pointerMove(touch(1, 11, 10), 50)
    const actions = r.pointerCancel(touch(1, 11, 10), 60)
    expect(actions).toEqual([{ type: 'stroke-cancel' }])
    expect(r.currentState).toBe('idle')
  })

  it('pointercancel ตอน stroke ยาว → stroke-end', () => {
    const r = new GestureRecognizer()
    r.pointerDown(touch(1, 10, 10), { now: 0 })
    r.tick(45)
    r.pointerMove(touch(1, 12, 10), 50)
    r.pointerMove(touch(1, 30, 10), 500)
    const actions = r.pointerCancel(touch(1, 30, 10), 510)
    expect(actions.some((a) => a.type === 'stroke-end')).toBe(true)
    expect(actions.some((a) => a.type === 'stroke-cancel')).toBe(false)
  })

  it('up/cancel ซ้ำเป็น idempotent', () => {
    const r = new GestureRecognizer()
    r.pointerDown(touch(1, 0, 0), { now: 0 })
    r.tick(45)
    expect(r.pointerUp(touch(1, 0, 0), 50).length).toBe(1)
    expect(r.pointerUp(touch(1, 0, 0), 60)).toEqual([])
    expect(r.pointerCancel(touch(1, 0, 0), 70)).toEqual([])
  })

  it('reset กลาง stroke → cancel และเคลียร์ pointer', () => {
    const r = new GestureRecognizer()
    r.pointerDown(touch(1, 10, 10), { now: 0 })
    r.tick(45)
    r.pointerMove(touch(1, 11, 10), 50)
    expect(r.reset(60)).toEqual([{ type: 'stroke-cancel' }])
    expect(r.currentState).toBe('idle')
    expect(r.isGestureActive).toBe(false)
  })

  it('mouse ซ้ายวาดทันที, กลางลากกล้อง', () => {
    const draw = new GestureRecognizer()
    expect(draw.pointerDown(mouse(1, 0, 0, 0), { now: 0 })).toContainEqual({
      type: 'stroke-start',
      pointerId: 1,
      x: 0,
      y: 0,
    })

    const pan = new GestureRecognizer()
    expect(pan.pointerDown(mouse(1, 0, 0, 1), { now: 0 })).toEqual([])
    expect(pan.currentState).toBe('panning')
    expect(pan.pointerMove(mouse(1, 10, 5, 1), 10)).toEqual([{ type: 'pan', dx: 10, dy: 5 }])
  })
})

describe('tap gestures + hold repeat + quick pinch', () => {
  function twoFingerDown(r: GestureRecognizer, now = 0): void {
    r.pointerDown(touch(1, 100, 100), { now })
    r.pointerDown(touch(2, 140, 100), { now: now + 10 })
  }

  it('2 นิ้วแตะ → undo ตอนปล่อยนิ้วสุดท้าย', () => {
    const r = new GestureRecognizer()
    twoFingerDown(r)
    expect(r.pointerUp(touch(1, 100, 100), 60)).toEqual([])
    expect(r.pointerUp(touch(2, 140, 100), 80)).toContainEqual({ type: 'undo' })
    expect(r.currentState).toBe('idle')
  })

  it('3 นิ้วแตะ → redo', () => {
    const r = new GestureRecognizer()
    r.pointerDown(touch(1, 100, 100), { now: 0 })
    r.pointerDown(touch(2, 130, 100), { now: 10 })
    r.pointerDown(touch(3, 160, 100), { now: 20 })
    r.pointerUp(touch(1, 100, 100), 60)
    r.pointerUp(touch(2, 130, 100), 70)
    expect(r.pointerUp(touch(3, 160, 100), 80)).toContainEqual({ type: 'redo' })
  })

  it('แตะแล้วขยับ → ไม่ undo', () => {
    const r = new GestureRecognizer()
    twoFingerDown(r)
    r.pointerMove(touch(1, 125, 100), 30)
    r.pointerUp(touch(1, 125, 100), 60)
    expect(r.pointerUp(touch(2, 140, 100), 80)).not.toContainEqual({ type: 'undo' })
  })

  it('ถือ 2 นิ้วค้าง → undo ซ้ำทุก 140ms และไม่ undo เพิ่มตอนปล่อย', () => {
    const r = new GestureRecognizer()
    twoFingerDown(r)
    expect(r.tick(459)).toEqual([])
    expect(r.tick(460)).toEqual([{ type: 'undo' }])
    expect(r.tick(600)).toEqual([{ type: 'undo' }])
    expect(r.tick(700)).toEqual([])
    expect(r.tick(750)).toEqual([{ type: 'undo' }])
    r.pointerUp(touch(1, 100, 100), 760)
    expect(r.pointerUp(touch(2, 140, 100), 770)).not.toContainEqual({ type: 'undo' })
  })

  it('ถือ 3 นิ้วค้าง → redo', () => {
    const r = new GestureRecognizer()
    r.pointerDown(touch(1, 100, 100), { now: 0 })
    r.pointerDown(touch(2, 130, 100), { now: 10 })
    r.pointerDown(touch(3, 160, 100), { now: 20 })
    expect(r.tick(470)).toContainEqual({ type: 'redo' })
  })

  it('จีบนิ้วเร็ว (spread หด) → fit', () => {
    const r = new GestureRecognizer()
    twoFingerDown(r)
    r.pointerMove(touch(1, 125, 100), 100)
    r.pointerUp(touch(1, 125, 100), 110)
    expect(r.pointerUp(touch(2, 140, 100), 120)).toContainEqual({ type: 'fit' })
  })

  it('จีบช้า (>300ms) → ไม่ fit', () => {
    const r = new GestureRecognizer()
    twoFingerDown(r)
    r.pointerMove(touch(1, 125, 100), 200)
    r.pointerUp(touch(1, 125, 100), 400)
    const actions = r.pointerUp(touch(2, 140, 100), 420)
    expect(actions.some((a) => a.type === 'fit')).toBe(false)
  })
})

describe('long-press eyedropper + loupe', () => {
  it('กดค้าง 350ms → rollback stroke + loupe-show, ปล่อย = pick', () => {
    const r = new GestureRecognizer()
    r.pointerDown(touch(1, 100, 100), { now: 0 })
    r.tick(45)
    expect(r.currentState).toBe('drawing')
    expect(r.tick(349)).toEqual([])
    const show = r.tick(350)
    expect(show).toContainEqual({ type: 'stroke-cancel' })
    expect(show).toContainEqual({ type: 'loupe-show', x: 100, y: 100 })
    expect(r.currentState).toBe('eyedropper')

    expect(r.pointerMove(touch(1, 102, 101), 400)).toContainEqual({
      type: 'loupe-move',
      x: 102,
      y: 101,
    })
    const up = r.pointerUp(touch(1, 102, 101), 450)
    expect(up).toContainEqual({ type: 'pick-color', x: 102, y: 101 })
    expect(up).toContainEqual({ type: 'loupe-hide' })
    expect(r.currentState).toBe('idle')
  })

  it('ขยับเกิน 8px ก่อน 350ms → ไม่เป็น eyedropper', () => {
    const r = new GestureRecognizer()
    r.pointerDown(touch(1, 100, 100), { now: 0 })
    r.tick(45)
    r.pointerMove(touch(1, 120, 100), 200)
    expect(r.tick(400).some((a) => a.type === 'loupe-show')).toBe(false)
    expect(r.currentState).toBe('drawing')
  })

  it('stylus-only: นิ้วถือค้าง → eyedropper (ไม่มี stroke ให้ rollback)', () => {
    const r = new GestureRecognizer()
    r.pointerDown(touch(1, 100, 100), { now: 0, stylusOnly: true })
    const actions = r.tick(350)
    expect(actions).toEqual([{ type: 'loupe-show', x: 100, y: 100 }])
    expect(r.currentState).toBe('eyedropper')
  })

  it('ปากกาถือค้าง → eyedropper และปล่อยเก็บสี', () => {
    const r = new GestureRecognizer()
    r.pointerDown(pen(1, 50, 60), { now: 0 })
    const show = r.tick(350)
    expect(show).toContainEqual({ type: 'stroke-cancel' })
    expect(show).toContainEqual({ type: 'loupe-show', x: 50, y: 60 })
    expect(r.pointerUp(pen(1, 50, 60), 400)).toContainEqual({ type: 'pick-color', x: 50, y: 60 })
  })

  it('mouse ไม่ long-press', () => {
    const r = new GestureRecognizer()
    r.pointerDown(mouse(1, 0, 0), { now: 0 })
    expect(r.tick(400).some((a) => a.type === 'loupe-show')).toBe(false)
  })

  it('นิ้วที่ 2 ระหว่าง loupe → ยกเลิกไม่ pick', () => {
    const r = new GestureRecognizer()
    r.pointerDown(touch(1, 100, 100), { now: 0, stylusOnly: true })
    r.tick(350)
    const actions = r.pointerDown(touch(2, 150, 100), { now: 400 })
    expect(actions).toContainEqual({ type: 'loupe-hide' })
    expect(actions.some((a) => a.type === 'pick-color')).toBe(false)
    expect(r.currentState).toBe('camera')
  })

  it('pointercancel ระหว่าง loupe → hide ไม่ pick', () => {
    const r = new GestureRecognizer()
    r.pointerDown(touch(1, 100, 100), { now: 0, stylusOnly: true })
    r.tick(350)
    const actions = r.pointerCancel(touch(1, 100, 100), 400)
    expect(actions).toEqual([{ type: 'loupe-hide' }])
    expect(r.currentState).toBe('idle')
  })

  it('cancelEyedropper (palette เปลี่ยน/หมุนจอ) → hide ไม่ pick', () => {
    const r = new GestureRecognizer()
    r.pointerDown(touch(1, 100, 100), { now: 0, stylusOnly: true })
    r.tick(350)
    expect(r.cancelEyedropper()).toEqual([{ type: 'loupe-hide' }])
    expect(r.currentState).toBe('idle')
    expect(r.pointerUp(touch(1, 100, 100), 400)).toEqual([])
  })
})

describe('resize hardening', () => {
  it('rebaseAfterResize ระหว่าง camera ไม่ทำให้ state เปลี่ยน', () => {
    const r = new GestureRecognizer()
    r.pointerDown(touch(1, 100, 100), { now: 0 })
    r.pointerDown(touch(2, 140, 100), { now: 10 })
    r.pointerMove(touch(1, 80, 100), 20)
    r.rebaseAfterResize(30)
    expect(r.currentState).toBe('camera')
    expect(r.pointerMove(touch(1, 81, 100), 40)).toEqual([])
  })
})
