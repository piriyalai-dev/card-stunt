/**
 * ✋ Gesture recognizer — pure Pointer Events state machine
 *
 * ไม่แตะ DOM/Vue: รับ pointer event + เวลา แล้วคืน `GestureAction[]`
 * ให้ `StudioCanvas` แปลงเป็นการวาด/เลื่อนกล้อง/แรงเฉื่อย
 *
 * States: idle · pending-stroke · drawing · pending-pan · panning · camera · inertia
 * (eyedropper/tap gestures จะต่อใน Phase 3–4)
 */
import { pinchBaseline, type PinchBaseline } from './camera'

export type PointerKind = 'touch' | 'pen' | 'mouse'

export type GestureState =
  | 'idle'
  | 'pending-stroke'
  | 'drawing'
  | 'pending-pan'
  | 'panning'
  | 'camera'
  | 'eyedropper'

export interface GesturePointerInput {
  id: number
  pointerType: string
  clientX: number
  clientY: number
  /** 0 = ปุ่มซ้าย, 1 = กลาง */
  button?: number
  /** ขนาดสัมผัส (touch) — ใช้คัดกรองฝ่ามือ */
  width?: number
  height?: number
}

export interface GesturePointer {
  id: number
  kind: PointerKind
  x: number
  y: number
  startX: number
  startY: number
  startedAt: number
  maxDisp: number
  samples: number
}

export type GestureAction =
  | { type: 'stroke-start'; pointerId: number; x: number; y: number }
  | { type: 'stroke-move'; pointerId: number; x: number; y: number }
  | { type: 'stroke-end'; pointerId: number; x: number; y: number }
  | { type: 'stroke-cancel' }
  | { type: 'pan'; dx: number; dy: number }
  | { type: 'pinch'; prev: PinchBaseline; next: PinchBaseline }
  | { type: 'inertia-start'; vx: number; vy: number }
  | { type: 'pen-detected' }
  | { type: 'undo' }
  | { type: 'redo' }
  | { type: 'fit' }
  | { type: 'loupe-show'; x: number; y: number }
  | { type: 'loupe-move'; x: number; y: number }
  | { type: 'loupe-hide' }
  | { type: 'pick-color'; x: number; y: number }

export interface GestureConfig {
  strokeStartDelayTouchMs: number
  startSlopTouchPx: number
  moveSlopPx: number
  cameraMoveSlopPx: number
  pinchSpreadSlopPx: number
  strayWindowMs: number
  strayMaxMovePx: number
  strayMaxSamples: number
  palmContactPx: number
  inertiaStartPxPerMs: number
  inertiaMaxPxPerMs: number
  inertiaRecentMs: number
  tapMaxMs: number
  tapMaxMovePx: number
  holdRepeatMs: number
  holdRepeatIntervalMs: number
  longPressMs: number
  longPressMovePx: number
  quickFitMaxMs: number
  quickFitSpreadRatio: number
  quickFitCentroidPx: number
}

export const GESTURE_DEFAULTS: GestureConfig = {
  strokeStartDelayTouchMs: 45,
  startSlopTouchPx: 6,
  moveSlopPx: 6,
  cameraMoveSlopPx: 6,
  pinchSpreadSlopPx: 8,
  strayWindowMs: 300,
  strayMaxMovePx: 6,
  strayMaxSamples: 2,
  palmContactPx: 40,
  inertiaStartPxPerMs: 0.12,
  inertiaMaxPxPerMs: 4,
  inertiaRecentMs: 80,
  tapMaxMs: 250,
  tapMaxMovePx: 12,
  holdRepeatMs: 450,
  holdRepeatIntervalMs: 140,
  longPressMs: 350,
  longPressMovePx: 8,
  quickFitMaxMs: 300,
  quickFitSpreadRatio: 0.65,
  quickFitCentroidPx: 24,
}

export interface PointerDownOptions {
  now: number
  /** panMode หรือ Space — บังคับลากกล้อง */
  forcePan?: boolean
  /** ปากกาวาดอย่างเดียว นิ้วเลื่อน */
  stylusOnly?: boolean
}

function kindOf(pointerType: string): PointerKind {
  if (pointerType === 'pen') return 'pen'
  if (pointerType === 'touch') return 'touch'
  return 'mouse'
}

function distance(x0: number, y0: number, x1: number, y1: number): number {
  return Math.hypot(x1 - x0, y1 - y0)
}

export class GestureRecognizer {
  readonly config: GestureConfig

  private state: GestureState = 'idle'
  private pointers = new Map<number, GesturePointer>()

  private pendingPointerId: number | null = null
  private drawPointerId: number | null = null
  private strokeStartedAt = 0
  private strokeSamples = 0
  private strokeMaxDisp = 0
  private strokeStartX = 0
  private strokeStartY = 0

  private panPointerId: number | null = null
  private panKind: PointerKind = 'touch'
  private lastPanX = 0
  private lastPanY = 0

  private pinchPrev: PinchBaseline | null = null
  private pinchStart: PinchBaseline | null = null
  private pinchMoved = false

  // camera tap / hold / quick-pinch fit
  private cameraStartedAt = 0
  private cameraMaxTouches = 0
  private cameraMoved = false
  private cameraMaxMove = 0
  private cameraStartBase: PinchBaseline | null = null
  private cameraLastBase: PinchBaseline | null = null
  private holdBaseAt = 0
  private holdRepeated = false
  private lastHoldAt = 0

  private eyedropperPointerId: number | null = null

  private vx = 0
  private vy = 0
  private lastSampleAt = 0
  private lastSampleX = 0
  private lastSampleY = 0

  private penSeen = false

  constructor(config: Partial<GestureConfig> = {}) {
    this.config = { ...GESTURE_DEFAULTS, ...config }
  }

  get currentState(): GestureState {
    return this.state
  }

  /** กำลังมี gesture ที่กิน pointer อยู่ (hover ไม่ควรทับ) */
  get isGestureActive(): boolean {
    return this.state !== 'idle'
  }

  hasPointer(id: number): boolean {
    return this.pointers.has(id)
  }

  // ── pointer events ────────────────────────────────────────────

  pointerDown(input: GesturePointerInput, options: PointerDownOptions): GestureAction[] {
    const actions: GestureAction[] = []
    const now = options.now
    if (this.pointers.has(input.id)) return actions

    const kind = kindOf(input.pointerType)
    const p: GesturePointer = {
      id: input.id,
      kind,
      x: input.clientX,
      y: input.clientY,
      startX: input.clientX,
      startY: input.clientY,
      startedAt: now,
      maxDisp: 0,
      samples: 0,
    }

    // palm / simultaneous pen / simultaneous mouse
    if (kind === 'touch') {
      if ((input.width ?? 0) > this.config.palmContactPx) return actions
      if ((input.height ?? 0) > this.config.palmContactPx) return actions
      if (this.hasKind('pen') || this.hasKind('mouse')) return actions
    }
    // นิ้ว/เมาส์/ปากกาที่สองระหว่าง stroke — ไม่รับ (ยกเว้นนิ้วที่ทำให้เข้า camera)
    if (kind !== 'touch' && this.state !== 'idle') return actions
    if (kind !== 'touch' && this.touchCount() > 0) return actions

    this.pointers.set(input.id, p)
    if (kind === 'pen' && !this.penSeen) {
      this.penSeen = true
      actions.push({ type: 'pen-detected' })
    }

    if (kind === 'touch') {
      const touches = this.touchCount()
      if (this.state === 'camera') {
        // นิ้วที่ 3+ ระหว่าง camera — rebase โดยไม่รีเซ็ต tap classification
        this.cameraMaxTouches = Math.max(this.cameraMaxTouches, touches)
        this.resetHold(now)
        this.rebaseCamera(now)
        return actions
      }
      if (touches >= 2 || this.state === 'eyedropper') {
        this.enterCamera(now, actions)
        return actions
      }
      if (this.state !== 'idle') {
        // นิ้วใหม่ระหว่าง gesture อื่น (เช่น pending-pan) — เข้า camera
        this.enterCamera(now, actions)
        return actions
      }
      if (options.stylusOnly || options.forcePan) {
        this.startPendingPan(p, now)
      } else {
        this.state = 'pending-stroke'
        this.pendingPointerId = p.id
      }
      return actions
    }

    // pen / mouse
    if (kind === 'pen' && !options.forcePan) {
      this.startDrawing(p, now, actions)
      return actions
    }
    if (kind === 'mouse' && input.button === 0 && !options.forcePan) {
      this.startDrawing(p, now, actions)
      return actions
    }
    if (kind === 'mouse' || kind === 'pen') {
      this.startPan(p, now, kind)
    }
    return actions
  }

  pointerMove(input: GesturePointerInput, now: number): GestureAction[] {
    const p = this.pointers.get(input.id)
    if (!p) return []
    p.x = input.clientX
    p.y = input.clientY
    p.samples += 1
    p.maxDisp = Math.max(p.maxDisp, distance(p.startX, p.startY, p.x, p.y))
    if (this.state === 'camera' && p.kind === 'touch') {
      this.cameraMaxMove = Math.max(this.cameraMaxMove, p.maxDisp)
    }
    const actions: GestureAction[] = []

    switch (this.state) {
      case 'pending-stroke':
        if (p.id !== this.pendingPointerId) break
        if (p.maxDisp > this.config.startSlopTouchPx) {
          // ขยับก่อนครบ delay — เริ่มวาดทันที (กันรู้สึกหน่วง)
          this.beginStroke(p, now, actions, p.startX, p.startY)
          actions.push({ type: 'stroke-move', pointerId: p.id, x: p.x, y: p.y })
          this.trackStroke(p)
        }
        break

      case 'drawing':
        if (p.id !== this.drawPointerId) break
        actions.push({ type: 'stroke-move', pointerId: p.id, x: p.x, y: p.y })
        this.trackStroke(p)
        this.trackVelocity(p.x, p.y, now)
        break

      case 'pending-pan':
        if (p.id !== this.pendingPointerId) break
        // เก็บความเร็วจากทุก move แม้ยังไม่ถึง slop เพื่อให้ inertia ตรงกับการปัดจริง
        this.trackVelocity(p.x, p.y, now)
        if (p.maxDisp > this.config.moveSlopPx) {
          this.state = 'panning'
          this.panPointerId = p.id
          this.panKind = p.kind
          this.lastPanX = p.startX
          this.lastPanY = p.startY
          actions.push({ type: 'pan', dx: p.x - p.startX, dy: p.y - p.startY })
          this.lastPanX = p.x
          this.lastPanY = p.y
        }
        break

      case 'panning':
        if (p.id !== this.panPointerId) break
        actions.push({ type: 'pan', dx: p.x - this.lastPanX, dy: p.y - this.lastPanY })
        this.lastPanX = p.x
        this.lastPanY = p.y
        this.trackVelocity(p.x, p.y, now)
        break

      case 'camera':
        this.handleCameraMove(now, actions)
        break

      case 'eyedropper':
        if (p.id === this.eyedropperPointerId) {
          actions.push({ type: 'loupe-move', x: p.x, y: p.y })
        }
        break

      default:
        break
    }

    return actions
  }

  pointerUp(input: GesturePointerInput, now: number): GestureAction[] {
    const p = this.pointers.get(input.id)
    if (!p) return []
    this.pointers.delete(input.id)
    const actions: GestureAction[] = []

    switch (this.state) {
      case 'pending-stroke':
        if (p.id === this.pendingPointerId) {
          // แตะเร็ว (หรือกดค้าง) ก่อนเริ่มวาด → จุดเดียว
          actions.push({ type: 'stroke-start', pointerId: p.id, x: p.x, y: p.y })
          actions.push({ type: 'stroke-end', pointerId: p.id, x: p.x, y: p.y })
          this.resetToIdle()
        }
        break

      case 'drawing':
        if (p.id === this.drawPointerId) {
          actions.push({ type: 'stroke-end', pointerId: p.id, x: p.x, y: p.y })
          this.resetToIdle()
        }
        break

      case 'pending-pan':
        if (p.id === this.pendingPointerId) this.resetToIdle()
        break

      case 'panning':
        if (p.id === this.panPointerId) {
          if (this.panKind !== 'mouse') this.maybeInertia(now, actions)
          this.resetToIdle()
        }
        break

      case 'camera':
        if (this.touchCount() === 0) {
          this.finishCamera(now, actions)
          this.resetToIdle()
        } else {
          this.resetHold(now)
          this.rebaseCamera(now)
        }
        break

      case 'eyedropper':
        if (p.id === this.eyedropperPointerId) {
          actions.push({ type: 'pick-color', x: p.x, y: p.y })
          actions.push({ type: 'loupe-hide' })
          this.resetToIdle()
        }
        break

      default:
        break
    }

    return actions
  }

  pointerCancel(input: GesturePointerInput, now: number): GestureAction[] {
    if (!this.pointers.has(input.id)) return []
    const actions: GestureAction[] = []
    this.cancelPointer(input.id, now, actions)
    return actions
  }

  tick(now: number): GestureAction[] {
    const actions: GestureAction[] = []

    // กดค้าง 350ms นิ่งๆ → ดูดสี + loupe (ยกเลิกจุดที่เผลอวาดถ้ามี)
    if (!this.tryEnterEyedropper(now, actions)) {
      if (this.state === 'pending-stroke' && this.pendingPointerId !== null) {
        const p = this.pointers.get(this.pendingPointerId)
        if (p && now - p.startedAt >= this.config.strokeStartDelayTouchMs) {
          this.beginStroke(p, now, actions, p.x, p.y)
        }
      }
    }

    // 2 นิ้วถือค้าง = undo รัว, 3 นิ้ว = redo รัว
    this.tickHold(now, actions)

    return actions
  }

  /** ทำให้ทุก pointer หลุด (blur/visibility/unmount) */
  reset(now: number): GestureAction[] {
    const actions: GestureAction[] = []
    for (const id of this.pointers.keys()) {
      this.cancelPointer(id, now, actions)
    }
    this.pointers.clear()
    this.resetToIdle()
    return actions
  }

  /** viewport เปลี่ยนขนาด (หมุนจอ/เปิด sheet) — rebase pinch ไม่ให้ภาพกระโดด */
  rebaseAfterResize(now: number): void {
    if (this.state !== 'camera') return
    this.resetHold(now)
    this.rebaseCamera(now)
  }

  /** ยกเลิก eyedropper โดยไม่ pick (palette เปลี่ยน/หมุนจอ) */
  cancelEyedropper(): GestureAction[] {
    if (this.state !== 'eyedropper') return []
    this.pointers.clear()
    this.resetToIdle()
    return [{ type: 'loupe-hide' }]
  }

  // ── internals ─────────────────────────────────────────────────

  private beginStroke(
    p: GesturePointer,
    now: number,
    actions: GestureAction[],
    x: number,
    y: number,
  ): void {
    this.state = 'drawing'
    this.drawPointerId = p.id
    this.pendingPointerId = null
    this.strokeStartedAt = now
    this.strokeSamples = 0
    this.strokeMaxDisp = 0
    this.strokeStartX = x
    this.strokeStartY = y
    this.resetVelocity(x, y, now)
    actions.push({ type: 'stroke-start', pointerId: p.id, x, y })
  }

  private startDrawing(p: GesturePointer, now: number, actions: GestureAction[]): void {
    this.beginStroke(p, now, actions, p.x, p.y)
  }

  private startPendingPan(p: GesturePointer, now: number): void {
    this.state = 'pending-pan'
    this.pendingPointerId = p.id
    this.resetVelocity(p.x, p.y, now)
  }

  private startPan(p: GesturePointer, now: number, kind: PointerKind): void {
    this.state = 'panning'
    this.panPointerId = p.id
    this.panKind = kind
    this.lastPanX = p.x
    this.lastPanY = p.y
    this.resetVelocity(p.x, p.y, now)
  }

  private trackStroke(p: GesturePointer): void {
    this.strokeSamples += 1
    this.strokeMaxDisp = Math.max(
      this.strokeMaxDisp,
      distance(this.strokeStartX, this.strokeStartY, p.x, p.y),
    )
  }

  private enterCamera(now: number, actions: GestureAction[]): void {
    if (this.state === 'eyedropper') {
      actions.push({ type: 'loupe-hide' })
      this.eyedropperPointerId = null
    }
    if (this.state === 'drawing' && this.drawPointerId !== null) {
      const p = this.pointers.get(this.drawPointerId)
      if (p) {
        const stray =
          now - this.strokeStartedAt <= this.config.strayWindowMs &&
          this.strokeMaxDisp <= this.config.strayMaxMovePx &&
          this.strokeSamples <= this.config.strayMaxSamples
        if (stray) {
          actions.push({ type: 'stroke-cancel' })
        } else {
          actions.push({ type: 'stroke-end', pointerId: p.id, x: p.x, y: p.y })
        }
      } else {
        actions.push({ type: 'stroke-cancel' })
      }
    }
    this.state = 'camera'
    this.drawPointerId = null
    this.pendingPointerId = null
    this.panPointerId = null
    this.eyedropperPointerId = null
    this.lastPanX = 0
    this.lastPanY = 0
    this.cameraStartedAt = now
    this.cameraMaxTouches = this.touchCount()
    this.cameraMoved = false
    this.cameraMaxMove = 0
    this.resetHold(now)
    this.rebaseCamera(now)
    this.cameraStartBase = this.pinchStart
    this.cameraLastBase = this.pinchStart
  }

  private rebaseCamera(now: number): void {
    const touches = this.touchPointers()
    if (touches.length === 0) {
      this.pinchPrev = null
      this.pinchStart = null
      this.pinchMoved = false
      return
    }
    const base = pinchBaseline(touches.map((p) => ({ x: p.x, y: p.y })))
    this.pinchPrev = base
    this.pinchStart = base
    this.pinchMoved = false
    if (touches.length >= 2) this.cameraLastBase = base
    if (touches.length === 1) {
      this.lastPanX = touches[0]!.x
      this.lastPanY = touches[0]!.y
      this.resetVelocity(base.anchorX, base.anchorY, now)
    } else {
      this.resetVelocity(base.anchorX, base.anchorY, now)
    }
  }

  private handleCameraMove(now: number, actions: GestureAction[]): void {
    const touches = this.touchPointers()
    if (touches.length === 0) return

    if (touches.length === 1) {
      const p = touches[0]!
      this.cameraMoved = true
      actions.push({ type: 'pan', dx: p.x - this.lastPanX, dy: p.y - this.lastPanY })
      this.lastPanX = p.x
      this.lastPanY = p.y
      this.trackVelocity(p.x, p.y, now)
      return
    }

    const next = pinchBaseline(touches.map((p) => ({ x: p.x, y: p.y })))
    this.cameraLastBase = next
    if (!this.pinchMoved && this.pinchStart) {
      const moved =
        distance(this.pinchStart.anchorX, this.pinchStart.anchorY, next.anchorX, next.anchorY) >
          this.config.cameraMoveSlopPx ||
        Math.abs(next.spread - this.pinchStart.spread) > this.config.pinchSpreadSlopPx
      if (moved) this.pinchMoved = true
    }
    if (!this.pinchMoved) return

    this.cameraMoved = true
    const prev = this.pinchPrev ?? next
    actions.push({ type: 'pinch', prev, next })
    this.pinchPrev = next
    this.trackVelocity(next.anchorX, next.anchorY, now)
  }

  private maybeInertia(now: number, actions: GestureAction[]): void {
    if (now - this.lastSampleAt > this.config.inertiaRecentMs) return
    const speed = Math.hypot(this.vx, this.vy)
    if (speed < this.config.inertiaStartPxPerMs) return
    const scale = Math.min(1, this.config.inertiaMaxPxPerMs / speed)
    actions.push({ type: 'inertia-start', vx: this.vx * scale, vy: this.vy * scale })
  }

  /** จบ camera: แยก 2 นิ้วแตะ = undo, 3 นิ้ว = redo, จีบเร็ว = fit, ไม่งั้น inertia */
  private finishCamera(now: number, actions: GestureAction[]): void {
    const duration = now - this.cameraStartedAt
    const start = this.cameraStartBase
    const last = this.cameraLastBase
    // ใช้การขยับของนิ้วแต่ละนิ้ว (ไม่ขึ้นกับ centroid ที่เปลี่ยนตอนนิ้วหลุด)
    const tapLike =
      !this.holdRepeated &&
      duration <= this.config.tapMaxMs &&
      this.cameraMaxMove <= this.config.tapMaxMovePx

    if (tapLike && this.cameraMaxTouches === 2) {
      actions.push({ type: 'undo' })
      return
    }
    if (tapLike && this.cameraMaxTouches === 3) {
      actions.push({ type: 'redo' })
      return
    }

    if (
      this.cameraMaxTouches === 2 &&
      this.cameraMoved &&
      duration <= this.config.quickFitMaxMs &&
      start &&
      last &&
      last.spread / Math.max(start.spread, 1e-6) <= this.config.quickFitSpreadRatio &&
      distance(start.anchorX, start.anchorY, last.anchorX, last.anchorY) <=
        this.config.quickFitCentroidPx
    ) {
      actions.push({ type: 'fit' })
      return
    }

    this.maybeInertia(now, actions)
  }

  private tryEnterEyedropper(now: number, actions: GestureAction[]): boolean {
    if (
      this.state !== 'pending-stroke' &&
      this.state !== 'pending-pan' &&
      this.state !== 'drawing'
    ) {
      return false
    }
    const id = this.state === 'drawing' ? this.drawPointerId : this.pendingPointerId
    if (id === null) return false
    const p = this.pointers.get(id)
    if (!p || p.kind === 'mouse') return false
    if (now - p.startedAt < this.config.longPressMs) return false
    if (p.maxDisp > this.config.longPressMovePx) return false

    if (this.state === 'drawing') actions.push({ type: 'stroke-cancel' })
    this.state = 'eyedropper'
    this.eyedropperPointerId = p.id
    this.drawPointerId = null
    this.pendingPointerId = null
    this.panPointerId = null
    actions.push({ type: 'loupe-show', x: p.x, y: p.y })
    this.resetVelocity(p.x, p.y, now)
    return true
  }

  private tickHold(now: number, actions: GestureAction[]): void {
    if (this.state !== 'camera' || this.cameraMoved) return
    // ใช้จำนวนนิ้วที่ยังลงอยู่ — ถ้านิ้วหลุด เหลือนิ้วเดียว = หยุด repeat
    const count = this.touchCount()
    if (count !== 2 && count !== 3) return
    if (now - this.holdBaseAt < this.config.holdRepeatMs) return

    if (!this.holdRepeated) {
      actions.push({ type: count === 2 ? 'undo' : 'redo' })
      this.holdRepeated = true
      this.lastHoldAt = now
      return
    }
    if (now - this.lastHoldAt >= this.config.holdRepeatIntervalMs) {
      actions.push({ type: count === 2 ? 'undo' : 'redo' })
      this.lastHoldAt = now
    }
  }

  private resetHold(now: number): void {
    this.holdBaseAt = now
    this.holdRepeated = false
    this.lastHoldAt = 0
  }

  private trackVelocity(x: number, y: number, now: number): void {
    const dt = now - this.lastSampleAt
    if (dt > 0 && dt <= 120) {
      const instX = (x - this.lastSampleX) / dt
      const instY = (y - this.lastSampleY) / dt
      this.vx = this.vx * 0.4 + instX * 0.6
      this.vy = this.vy * 0.4 + instY * 0.6
    }
    this.lastSampleX = x
    this.lastSampleY = y
    this.lastSampleAt = now
  }

  private resetVelocity(x: number, y: number, now: number): void {
    this.vx = 0
    this.vy = 0
    this.lastSampleX = x
    this.lastSampleY = y
    this.lastSampleAt = now
  }

  private cancelPointer(id: number, now: number, actions: GestureAction[]): void {
    const p = this.pointers.get(id)
    if (!p) return
    this.pointers.delete(id)

    if (this.state === 'drawing' && id === this.drawPointerId) {
      const stray =
        now - this.strokeStartedAt <= this.config.strayWindowMs &&
        this.strokeMaxDisp <= this.config.strayMaxMovePx &&
        this.strokeSamples <= this.config.strayMaxSamples
      if (stray) {
        actions.push({ type: 'stroke-cancel' })
      } else {
        actions.push({ type: 'stroke-end', pointerId: p.id, x: p.x, y: p.y })
      }
      this.resetToIdle()
      return
    }
    if (this.state === 'pending-stroke' && id === this.pendingPointerId) {
      this.resetToIdle()
      return
    }
    if (this.state === 'pending-pan' && id === this.pendingPointerId) {
      this.resetToIdle()
      return
    }
    if (this.state === 'panning' && id === this.panPointerId) {
      this.resetToIdle()
      return
    }
    if (this.state === 'eyedropper' && id === this.eyedropperPointerId) {
      actions.push({ type: 'loupe-hide' })
      this.resetToIdle()
      return
    }
    if (this.state === 'camera') {
      if (this.touchCount() === 0) this.resetToIdle()
      else this.rebaseCamera(now)
    }
  }

  private resetToIdle(): void {
    this.state = 'idle'
    this.pendingPointerId = null
    this.drawPointerId = null
    this.panPointerId = null
    this.eyedropperPointerId = null
    this.pinchPrev = null
    this.pinchStart = null
    this.pinchMoved = false
    this.cameraStartBase = null
    this.cameraLastBase = null
    this.cameraMoved = false
    this.cameraMaxMove = 0
    this.cameraMaxTouches = 0
    this.holdRepeated = false
  }

  private touchPointers(): GesturePointer[] {
    return [...this.pointers.values()].filter((p) => p.kind === 'touch')
  }

  private touchCount(): number {
    return this.touchPointers().length
  }

  private hasKind(kind: PointerKind): boolean {
    for (const p of this.pointers.values()) {
      if (p.kind === kind) return true
    }
    return false
  }
}
