import { describe, expect, it } from 'vitest'
import { EMPTY, createGrid } from '@/lib/grid'
import { FreehandStroke } from '@/lib/freehand'

function paintPath(
  width: number,
  height: number,
  points: Array<[number, number]>,
  value = 5,
  grid = createGrid(width, height),
) {
  const stroke = new FreehandStroke(grid, width, height, value)
  stroke.begin(points[0]![0], points[0]![1])
  for (let i = 1; i < points.length; i += 1) {
    const point = points[i]!
    stroke.extendTo(point[0], point[1])
  }
  return { grid, stroke }
}

describe('FreehandStroke pixel-perfect', () => {
  it('ถอดมุม L: (0,0)→(1,0)→(1,1) เหลือ (0,0) กับ (1,1)', () => {
    const { grid } = paintPath(4, 4, [
      [0, 0],
      [1, 0],
      [1, 1],
    ])
    expect(grid[0]).toBe(5)
    expect(grid[1]).toBe(EMPTY)
    expect(grid[1 * 4 + 1]).toBe(5)
  })

  it('ถอดมุม L แนวตั้ง: (0,0)→(0,1)→(1,1)', () => {
    const { grid } = paintPath(4, 4, [
      [0, 0],
      [0, 1],
      [1, 1],
    ])
    expect(grid[0]).toBe(5)
    expect(grid[4]).toBe(EMPTY)
    expect(grid[5]).toBe(5)
  })

  it('เส้นตรงไม่ถูกแตะ', () => {
    const { grid } = paintPath(5, 1, [
      [0, 0],
      [4, 0],
    ])
    expect(Array.from(grid)).toEqual([5, 5, 5, 5, 5])
  })

  it('ขั้นบันไดหลายขั้นถอดมุมทุกจุด', () => {
    const { grid } = paintPath(4, 4, [
      [0, 0],
      [1, 0],
      [1, 1],
      [2, 1],
      [2, 2],
    ])
    expect(grid[0]).toBe(5)
    expect(grid[1]).toBe(EMPTY)
    expect(grid[5]).toBe(5)
    expect(grid[6]).toBe(EMPTY)
    expect(grid[10]).toBe(5)
  })

  it('ช่องที่มีสีเดิมอยู่ก่อน stroke ไม่ถูกลบ', () => {
    const grid = createGrid(4, 4)
    grid[1] = 5 // (1,0) มีสีเดียวกับที่วาดอยู่แล้ว
    const { grid: result } = paintPath(
      4,
      4,
      [
        [0, 0],
        [1, 0],
        [1, 1],
      ],
      5,
      grid,
    )
    expect(result[1]).toBe(5)
  })

  it('ช่องที่ถูกวาดซ้ำภายหลังยังอยู่', () => {
    const { grid, stroke } = paintPath(4, 4, [
      [0, 0],
      [1, 0],
      [1, 1],
    ])
    stroke.extendTo(1, 0)
    expect(grid[1]).toBe(5)
  })

  it('break แยก segment — ไม่ถอดมุมข้าม segment', () => {
    const grid = createGrid(4, 4)
    const stroke = new FreehandStroke(grid, 4, 4, 5)
    stroke.begin(0, 0)
    stroke.extendTo(2, 0)
    stroke.break()
    stroke.begin(0, 2)
    stroke.extendTo(1, 2)
    expect(grid[0]).toBe(5)
    expect(grid[1]).toBe(5)
    expect(grid[2]).toBe(5)
    expect(grid[2 * 4]).toBe(5)
    expect(grid[2 * 4 + 1]).toBe(5)
    expect(grid[1 * 4]).toBe(EMPTY)
  })

  it('commit เป็น change เดียว และ rollback คืนทุกช่อง', () => {
    const grid = createGrid(4, 4)
    const stroke = new FreehandStroke(grid, 4, 4, 5)
    stroke.begin(0, 0)
    stroke.extendTo(3, 0)
    expect(stroke.commit()!.indices.length).toBe(4)

    const grid2 = createGrid(4, 4)
    const stroke2 = new FreehandStroke(grid2, 4, 4, 5)
    stroke2.begin(0, 0)
    stroke2.extendTo(2, 0)
    expect(stroke2.rollback()).toBe(true)
    expect(Array.from(grid2)).toEqual(Array(16).fill(EMPTY))
    expect(stroke2.commit()).toBeNull()
  })

  it('พิกัดนอกกรอบถูกเพิกเฉย', () => {
    const { grid } = paintPath(3, 3, [
      [-1, 0],
      [1, 0],
      [5, 5],
    ])
    expect(grid[0]).toBe(5)
    expect(grid[1]).toBe(5)
  })
})
