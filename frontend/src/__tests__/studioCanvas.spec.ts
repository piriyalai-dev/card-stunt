import { createApp } from 'vue'
import { afterEach, describe, expect, it, vi } from 'vitest'
import StudioCanvas from '@/components/studio/StudioCanvas.vue'
import type { CanvasCellEvent } from '@/components/studio/types'
import { createGrid } from '@/lib/grid'

afterEach(() => {
  vi.restoreAllMocks()
  vi.unstubAllGlobals()
})

describe.each([false, true])('Studio Canvas pinch (stylusOnly=%s)', (stylusOnly) => {
  it.each([
    [[10, 10], [10, 10]],
    [[52, 10], [10, 10]],
    [[10, 10], [10, 52]],
    [[52, 10], [10, 52]],
  ])('zooms around the fingers with contact sizes %j and %j', (firstSize, secondSize) => {
    // The toolbar and rail offset the canvas from the browser viewport.
    const bounds = new DOMRect(56, 52, 320, 400)
    vi.spyOn(HTMLElement.prototype, 'getBoundingClientRect').mockReturnValue(bounds)
    vi.stubGlobal('ResizeObserver', class {
      observe() {}
      disconnect() {}
    })
    vi.stubGlobal('requestAnimationFrame', vi.fn(() => 1))
    vi.stubGlobal('cancelAnimationFrame', vi.fn())

    const onCellDown = vi.fn<(cell: CanvasCellEvent) => void>()
    const onCellMove = vi.fn<(cell: CanvasCellEvent) => void>()
    const onCellUp = vi.fn<() => void>()
    const app = createApp(StudioCanvas, {
      grid: createGrid(40, 40),
      revision: 0,
      width: 40,
      height: 40,
      lookup: new Map(),
      geometry: { rows: 40, cols: 40, subRows: 1, subCols: 1, rowDirection: 'top_to_bottom', colDirection: 'left_to_right' },
      labels: { rowStyle: 'numeric', colStyle: 'numeric', rowPrefix: '', colPrefix: '' },
      blocked: new Set(),
      showGrid: true,
      distanceMode: false,
      stylusOnly,
      reference: null,
      showReference: false,
      referenceOpacity: 1,
      preview: null,
      previewHex: null,
      selection: null,
      onCellDown,
      onCellMove,
      onCellUp,
    })
    const host = document.createElement('div')
    app.mount(host)

    try {
      const canvas = host.querySelector<HTMLCanvasElement>('canvas.touch-none')!
      Object.assign(canvas, { setPointerCapture: vi.fn<(pointerId: number) => void>(), hasPointerCapture: () => false })
      const centerX = bounds.left + 180
      const centerY = bounds.top + 210

      function pointer(
        type: string, pointerId: number, clientX: number, size?: number[],
      ): void {
        canvas.dispatchEvent(new PointerEvent(type, {
          pointerId,
          pointerType: size ? 'touch' : 'mouse',
          clientX,
          clientY: centerY,
          width: size?.[0],
          height: size?.[1],
          bubbles: true,
          cancelable: true,
        }))
      }

      function sampleCell(clientX: number): CanvasCellEvent {
        pointer('pointerdown', 3, clientX)
        pointer('pointerup', 3, clientX)
        return onCellDown.mock.lastCall![0]
      }

      const anchor = sampleCell(centerX)
      const probe = sampleCell(centerX + 20)
      const probeDistance = probe.gx - anchor.gx
      onCellDown.mockClear()
      onCellUp.mockClear()
      pointer('pointerdown', 1, centerX - 20, firstSize)
      pointer('pointerdown', 2, centerX + 20, secondSize)
      pointer('pointermove', 1, centerX - 40, firstSize)
      pointer('pointermove', 2, centerX + 40, secondSize)
      pointer('pointerup', 1, centerX - 40, firstSize)
      pointer('pointerup', 2, centerX + 40, secondSize)
      expect(onCellDown).not.toHaveBeenCalled()
      expect(onCellMove).not.toHaveBeenCalled()
      expect(onCellUp).not.toHaveBeenCalled()
      const expandedAnchor = sampleCell(centerX)
      const expandedProbe = sampleCell(centerX + 20)
      expect(expandedAnchor.gx).toBeCloseTo(anchor.gx)
      expect(expandedAnchor.gy).toBeCloseTo(anchor.gy)
      expect(expandedProbe.gx - expandedAnchor.gx).toBeCloseTo(probeDistance / 2)

      onCellDown.mockClear()
      onCellUp.mockClear()
      pointer('pointerdown', 1, centerX - 40, firstSize)
      pointer('pointerdown', 2, centerX + 40, secondSize)
      pointer('pointermove', 1, centerX - 30, firstSize)
      pointer('pointermove', 2, centerX + 30, secondSize)
      pointer('pointerup', 1, centerX - 30, firstSize)
      pointer('pointerup', 2, centerX + 30, secondSize)
      expect(onCellDown).not.toHaveBeenCalled()
      expect(onCellMove).not.toHaveBeenCalled()
      expect(onCellUp).not.toHaveBeenCalled()
      const contractedAnchor = sampleCell(centerX)
      const contractedProbe = sampleCell(centerX + 20)
      expect(contractedAnchor.gx).toBeCloseTo(anchor.gx)
      expect(contractedAnchor.gy).toBeCloseTo(anchor.gy)
      expect(contractedProbe.gx - contractedAnchor.gx).toBeCloseTo(probeDistance / 1.5)
    } finally {
      app.unmount()
    }
  })
})
