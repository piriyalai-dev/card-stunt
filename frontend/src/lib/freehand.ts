/**
 * ✏️ Freehand stroke สำหรับ pixel-perfect (brush size 1)
 *
 * สะสมเส้น Bresenham ลง `GridEditor` ตัวเดียว แล้วถอด "มุม L" เกินออก
 * เมื่อ path เดินเป็นขั้นบันได 1px (A → B → C โดย A กับ C ทแยงกัน)
 *
 * ⚠️ มี occurrence count ต่อช่อง เพื่อไม่ให้ถอดช่องที่ stroke เคยวาดไว้ก่อนหน้า
 *    (หรือช่องที่มีสีเดียวกันอยู่แล้วก่อนเริ่ม stroke)
 */
import { bresenham, GridEditor, type Grid, type GridChange } from './grid'

interface Cell {
  x: number
  y: number
}

export class FreehandStroke {
  readonly editor: GridEditor
  private readonly width: number
  private readonly height: number
  private readonly value: number
  /** path ตั้งแต่ break ล่าสุด — ใช้ตรวจมุม L เท่านั้น */
  private path: Cell[] = []
  private counts = new Map<number, number>()
  private last: Cell | null = null

  constructor(grid: Grid, width: number, height: number, value: number) {
    this.editor = new GridEditor(grid)
    this.width = width
    this.height = height
    this.value = value
  }

  /** เริ่ม segment ใหม่ (หลังลากออกนอกกรอบแล้วกลับเข้ามา) */
  break(): void {
    this.last = null
    this.path = []
  }

  begin(x: number, y: number): void {
    this.last = { x, y }
    this.path = []
    this.push(x, y)
  }

  /** ลากจากช่องล่าสุดไป (x,y) — Bresenham เติมทุกช่องให้ติดกัน */
  extendTo(x: number, y: number): void {
    if (!this.last) {
      this.begin(x, y)
      return
    }
    const points = bresenham(this.last.x, this.last.y, x, y)
    for (let i = 1; i < points.length; i += 1) {
      const point = points[i]!
      this.push(point[0], point[1])
    }
    this.last = { x, y }
  }

  commit(): GridChange | null {
    return this.editor.commit()
  }

  rollback(): boolean {
    return this.editor.rollback()
  }

  private push(x: number, y: number): void {
    if (x < 0 || y < 0 || x >= this.width || y >= this.height) return
    const index = y * this.width + x
    this.editor.set(index, this.value)
    this.counts.set(index, (this.counts.get(index) ?? 0) + 1)
    this.path.push({ x, y })
    this.pruneCorner()
  }

  private pruneCorner(): void {
    if (this.path.length < 3) return
    const n = this.path.length
    const a = this.path[n - 3]!
    const b = this.path[n - 2]!
    const c = this.path[n - 1]!
    // A กับ C ต้องทแยงกัน 1 ช่อง และ B ต้องติด orthogonal กับทั้งคู่
    if (Math.abs(a.x - c.x) !== 1 || Math.abs(a.y - c.y) !== 1) return
    if (Math.abs(a.x - b.x) + Math.abs(a.y - b.y) !== 1) return
    if (Math.abs(b.x - c.x) + Math.abs(b.y - c.y) !== 1) return

    const index = b.y * this.width + b.x
    const count = (this.counts.get(index) ?? 1) - 1
    if (count <= 0) {
      this.counts.delete(index)
      this.editor.restore(index)
    } else {
      this.counts.set(index, count)
    }
    this.path.splice(n - 2, 1)
  }
}
