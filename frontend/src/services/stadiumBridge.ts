/**
 * 🏟️ Parent-side bridge สำหรับ iframe `stadium-viewer.html`
 *
 * - ตรวจ origin + source ทุกข้อความ (same-origin เท่านั้น)
 * - ส่ง atlas แบบ transferable (copy ก่อนโอน เพื่อให้ฝั่ง parent เก็บสำเนาไว้ใช้ซ้ำได้)
 * - listener ต้องถูกสร้างก่อน iframe mount
 */
import type {
  StadiumAtlas,
  StadiumInitPayload,
  StadiumPixels,
  StadiumPresetKey,
  StadiumSide,
  StadiumViewerToParent,
  StadiumVisualState,
} from '@/types/stadium'
import {
  STADIUM_MSG,
  isStadiumAtlas,
  isStadiumViewerMessage,
} from '@/types/stadium'

export interface StadiumBridgeHandlers {
  onViewerReady?: () => void
  onSceneReady?: (info: { boards: number; drawCalls: number }) => void
  onBoardClick?: (info: {
    row: number
    col: number
    side?: StadiumSide
    rowLabel?: string
    colLabel?: string
  }) => void
  onError?: (error: { code: string; message: string }) => void
}

export interface StadiumBridgeOptions extends StadiumBridgeHandlers {
  getIframe: () => HTMLIFrameElement | null
  origin?: string
}

/** สำเนา atlas + buffer สำหรับ transfer (ต้นฉบับยังใช้ต่อได้) */
function copyAtlas(atlas: StadiumAtlas): { atlas: StadiumAtlas; buffer: ArrayBuffer } {
  const rgba = new Uint8ClampedArray(atlas.rgba)
  return {
    atlas: { width: atlas.width, height: atlas.height, rgba },
    buffer: rgba.buffer,
  }
}

export class StadiumBridge {
  private readonly origin: string
  private readonly getIframe: () => HTMLIFrameElement | null
  private readonly handlers: StadiumBridgeHandlers
  private readonly onMessageEvent: (event: MessageEvent) => void
  private disposed = false
  private viewerReady = false

  constructor(options: StadiumBridgeOptions) {
    this.origin = options.origin ?? window.location.origin
    this.getIframe = options.getIframe
    this.handlers = {
      onViewerReady: options.onViewerReady,
      onSceneReady: options.onSceneReady,
      onBoardClick: options.onBoardClick,
      onError: options.onError,
    }
    this.onMessageEvent = (event) => this.handleMessage(event)
    window.addEventListener('message', this.onMessageEvent)
  }

  get isViewerReady(): boolean {
    return this.viewerReady
  }

  private handleMessage(event: MessageEvent): void {
    if (this.disposed) return
    if (event.origin !== this.origin) return

    const iframe = this.getIframe()
    if (!iframe || event.source !== iframe.contentWindow) return
    if (!isStadiumViewerMessage(event.data)) return

    const message = event.data as StadiumViewerToParent
    switch (message.type) {
      case STADIUM_MSG.VIEWER_READY:
        this.viewerReady = true
        this.handlers.onViewerReady?.()
        break
      case STADIUM_MSG.SCENE_READY:
        this.handlers.onSceneReady?.(message.payload)
        break
      case STADIUM_MSG.BOARD_CLICK:
        this.handlers.onBoardClick?.(message.payload)
        break
      case STADIUM_MSG.ERROR:
        this.handlers.onError?.(message.payload)
        break
      default:
        break
    }
  }

  private post(message: unknown, transfer: Transferable[] = []): boolean {
    const target = this.getIframe()?.contentWindow
    if (!target) return false
    target.postMessage(message, this.origin, transfer)
    return true
  }

  sendInit(payload: StadiumInitPayload): boolean {
    const transfer: Transferable[] = []
    const atlases: NonNullable<StadiumInitPayload['atlases']> = {}

    for (const side of ['A', 'B'] as const) {
      const pixels = payload.atlases?.[side]
      if (!pixels) continue
      if (isStadiumAtlas(pixels)) {
        const copied = copyAtlas(pixels)
        atlases[side] = copied.atlas
        transfer.push(copied.buffer)
      } else {
        atlases[side] = pixels
      }
    }

    return this.post(
      { type: STADIUM_MSG.INIT, payload: { ...payload, atlases } },
      transfer,
    )
  }

  sendPixels(side: StadiumSide, pixels: StadiumPixels | null): boolean {
    if (!pixels) {
      return this.post({
        type: STADIUM_MSG.UPDATE_PIXELS,
        payload: { side, pixels: null },
      })
    }
    if (isStadiumAtlas(pixels)) {
      const copied = copyAtlas(pixels)
      return this.post(
        {
          type: STADIUM_MSG.UPDATE_PIXELS,
          payload: { side, pixels: copied.atlas },
        },
        [copied.buffer],
      )
    }
    return this.post({
      type: STADIUM_MSG.UPDATE_PIXELS,
      payload: { side, pixels },
    })
  }

  sendConfig(patch: Partial<StadiumVisualState>): boolean {
    return this.post({ type: STADIUM_MSG.UPDATE_CONFIG, payload: patch })
  }

  sendCamera(preset: StadiumPresetKey): boolean {
    return this.post({ type: STADIUM_MSG.CAMERA, payload: { preset } })
  }

  /** เรียกหลัง remount iframe — ล้างสถานะ ready เดิม */
  reset(): void {
    this.viewerReady = false
  }

  dispose(): void {
    if (this.disposed) return
    this.disposed = true
    window.removeEventListener('message', this.onMessageEvent)
  }
}
