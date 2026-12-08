import { onBeforeUnmount } from 'vue'
import type { Grid } from '@/lib/grid'
import type { QuantizeRequest, QuantizeResult } from '@/workers/quantize.worker'

export function usePixelConversion() {
  let worker: Worker | null = null
  let requestId = 0
  let generation = 0
  let imageGeneration = 0
  let timer: number | undefined
  const pending = new Map<number, { resolve: (grid: Grid) => void; reject: (error: Error) => void }>()

  function cancelWorker(error: Error) {
    worker?.terminate()
    worker = null
    for (const request of pending.values()) request.reject(error)
    pending.clear()
  }

  function invalidate() {
    generation += 1
    window.clearTimeout(timer)
    if (pending.size) cancelWorker(new Error('เปลี่ยนการตั้งค่าแปลงภาพแล้ว'))
    return generation
  }

  function schedule(convert: (token: number) => void) {
    const token = invalidate()
    timer = window.setTimeout(() => convert(token), 120)
  }

  function getWorker(): Worker {
    if (worker) return worker
    const current = new Worker(new URL('../workers/quantize.worker.ts', import.meta.url), { type: 'module' })
    current.addEventListener('message', (event: MessageEvent<QuantizeResult>) => {
      if (current !== worker || !event.data) return
      const { id, grid, error } = event.data
      const request = pending.get(id)
      if (!request) return
      pending.delete(id)
      if (grid && !error) request.resolve(grid)
      else request.reject(new Error(error || 'ไม่ได้รับผลแปลงรูปภาพ'))
    })
    const failed = () => {
      if (current === worker) cancelWorker(new Error('แปลงรูปภาพไม่สำเร็จ กรุณาลองใหม่'))
    }
    current.addEventListener('error', failed)
    current.addEventListener('messageerror', failed)
    worker = current
    return current
  }

  function quantize(request: Omit<QuantizeRequest, 'id'>): Promise<Grid> {
    return new Promise((resolve, reject) => {
      const target = getWorker()
      const id = ++requestId
      pending.set(id, { resolve, reject })
      try {
        target.postMessage({ ...request, id }, { transfer: [request.data.buffer] })
      } catch (error) {
        pending.delete(id)
        reject(error)
      }
    })
  }

  async function decode(file: File): Promise<HTMLCanvasElement | null> {
    const token = ++imageGeneration
    if (!file.type.startsWith('image/')) throw new Error('ไฟล์ต้องเป็นรูปภาพ (PNG/JPG/WEBP)')
    if (file.size > 10 * 1024 * 1024) throw new Error('ไฟล์ใหญ่เกิน 10 MB')
    const url = URL.createObjectURL(file)
    try {
      const image = new Image()
      image.src = url
      await image.decode()
      if (token !== imageGeneration) return null
      const canvas = document.createElement('canvas')
      canvas.width = image.naturalWidth
      canvas.height = image.naturalHeight
      const context = canvas.getContext('2d')
      if (!context) throw new Error('ไม่สามารถเตรียมรูปภาพสำหรับแปลงได้')
      context.drawImage(image, 0, 0)
      return canvas
    } catch {
      if (token !== imageGeneration) return null
      throw new Error('เปิดรูปไม่ได้ — ลองไฟล์อื่น')
    } finally {
      URL.revokeObjectURL(url)
    }
  }

  onBeforeUnmount(() => {
    imageGeneration += 1
    invalidate()
    cancelWorker(new Error('ปิดตัวแปลงรูปภาพแล้ว'))
  })

  return { quantize, decode, schedule, invalidate, isCurrent: (token: number) => token === generation }
}
