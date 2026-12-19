<script setup lang="ts">
/**
 * 🎓 Student Viewer — /e/:slug?
 *
 * 2 สถานะ: list (โพยทุกฉากของที่นั่งตัวเอง) → focus (โฟกัสกลางแสตน)
 *
 * - ล็อกอินผ่าน SSO (PIRIvoice) · ที่นั่งผูกกับ identity ของบัญชี ⇒ เห็นเฉพาะที่นั่งตัวเอง
 * - ข้อมูล my-seat ถูก cache ลง localStorage ⇒ เปิดออฟไลน์กลางสนามได้หลังเคยเปิดออนไลน์
 * - เมื่อคิวสดล็อก ให้แสดงฉากล่าสุดต่อระหว่างรอเชื่อมต่อใหม่
 */
import { computed, inject, onMounted, onUnmounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import AppCredits from '@/components/AppCredits.vue'
import CueList from '@/components/viewer/CueList.vue'
import FocusMode from '@/components/viewer/FocusMode.vue'
import FieldReadyBar from '@/components/viewer/FieldReadyBar.vue'
import FieldHelpPanel from '@/components/viewer/FieldHelpPanel.vue'
import WatermarkOverlay from '@/components/viewer/WatermarkOverlay.vue'
import FieldCaseList from '@/components/viewer/FieldCaseList.vue'
import PixelIcon from '@/components/pixel/PixelIcon.vue'
import StagingBanner from '@/components/StagingBanner.vue'
import { viewerCueLockKey } from '@/composables/viewerCueLock'
import { roleLabel } from '@/constants/roles'
import { errorMessage } from '@/lib/format'
import { exitToHost } from '@/services/hostBridge'
import { setLastSlug, getLastSlug, cacheKeys } from '@/services/publicCache'
import {
  checkVersion,
  loadMySeat,
  subscribeLive,
  fetchMyEvents,
  fetchFieldSelf,
  putFieldReady,
  PublicApiError,
  sendCueAck,
  sendPresencePong,
} from '@/services/publicApi'
import type { LiveStateKind, PresenceHello, PresenceProbe, PresenceSync } from '@/services/publicApi'
import type { CueAckPayload } from '@/services/publicApi'
import {
  FINAL_ACK_DELAY_MS,
  computeCueAck,
  cueAckKey,
  nextReceivedSeq,
  shouldApplyLiveState,
  shouldSendFinalAck,
} from '@/lib/liveSync'
import { useAuthStore } from '@/stores/auth'
import type { FieldSelf, LiveState, MyEvent, PublicSeat, ViewerMeta } from '@/types/public'

const route = useRoute()
const router = useRouter()
const authStore = useAuthStore()
const cueLock = inject(viewerCueLockKey, undefined)

/** scroll container ภายใน (document ไม่เลื่อน — แบบ PIRIvoice MainLayout) */
const scrollEl = ref<HTMLElement | null>(null)

// `/e` = หน้าเลือกงาน (แสดงทุกงานที่เรามีชื่อ) · `/e/:slug` = เปิดโพยเลย (ลิงก์/QR ตรง)
const slug = ref(String(route.params.slug ?? '').trim())
const seat = ref<PublicSeat | null>(null)
const loading = ref(true)
const error = ref('')
const seatError = ref('')
/** สำรองที่ยังไม่ได้รับมอบหมายที่นั่ง — แสดงหน้ารอสตาฟและตรวจซ้ำเป็นระยะ */
const reserveWaiting = ref(false)
let reserveTimer: number | null = null
const offline = ref(false)
const savedAt = ref<number | null>(null)
const view = ref<'list' | 'focus'>('list')
const focusIndex = ref(0)
const liveStuntId = ref<number | null>(null)
const liveActive = ref(false)
/** ข้อมูล queue จาก SSE ไว้แสดง meta/บรรทัด "เตรียมคิว" ตาม Reference (ไม่กระทบ ACK/seq) */
const liveTotal = ref(0)
const liveCurrentIndex = ref<number | null>(null)
const lockState = computed(() => cueLock?.stateFor(slug.value))
const viewerLocked = computed(() => lockState.value?.viewer_locked === true)
const lockedCueIndex = computed(() => {
  const id = liveStuntId.value ?? lockState.value?.current_stunt_id
  return seat.value?.stunts.findIndex((scene) => scene.id === id) ?? -1
})
const liveConnected = ref(false)
const liveSeq = ref(0)
const liveDispatch = ref<string | null>(null)
const fieldSelf = ref<FieldSelf | null>(null)
const fieldBusy = ref(false)
const fieldMessage = ref('')
let fieldLoadGeneration = 0
const receivedSeq = ref(0)
const appliedSeq = ref(0)
const lastAppliedLiveSeq = ref(0)
const lastRunRevision = ref(0)
const presence = ref<{
  sid: string
  ptoken: string
  ackEnabled: boolean
  ackMinIntervalMs: number
} | null>(null)
const notice = ref('')
const followLive = ref(true)
/** ปิดโฟกัสเองแล้ว = อยู่โหมด manual จนกว่าจะกด "กลับโหมดแข่งขัน" */
const autoFocusDismissed = ref(false)
/** SSE ขาดแต่ยังไม่รู้สถานะ live ล่าสุด — คงฉากเดิมและบอกผู้ใช้ */
const streamDropped = ref(false)
/** ข้อมูลที่นั่ง/ฉากครบพอใช้ยืนยันความพร้อมหรือไม่ (ออนไลน์ = true) */
const cacheComplete = ref(false)
const pageVisibility = ref<'visible' | 'hidden'>(
  typeof document !== 'undefined' && document.visibilityState === 'visible' ? 'visible' : 'hidden',
)
const landingFailed = ref(false)
const lastSlug = ref<string | null>(null)
const offlineIncomplete = computed(() => offline.value && !cacheComplete.value)
const canResumeCompetition = computed(
  () =>
    view.value === 'list'
    && autoFocusDismissed.value
    && !!seat.value
    && seat.value.stunts.length > 0,
)
const connectionState = computed<'live' | 'dropped' | 'offline'>(() =>
  offline.value ? 'offline' : streamDropped.value ? 'dropped' : 'live',
)
const displayedStuntId = computed(() =>
  view.value === 'focus' ? (seat.value?.stunts[focusIndex.value]?.id ?? null) : null,
)

// 🏠 Smart Landing — เมื่อไม่มี slug (next=/ จาก PIRIvoice) ให้เลือกงานจาก my-events
const myEvents = ref<MyEvent[] | null>(null)

let closeLive: (() => void) | null = null
let versionTimer: number | null = null
let noticeTimer: number | null = null
let onlineHandler: (() => void) | null = null
let visibilityHandler: (() => void) | null = null
let liveGeneration = 0
let contextGeneration = 0
let seatLoad: AbortController | null = null
let ackTimer: number | null = null
let pendingAck: CueAckPayload | null = null
let lastAckKey = ''
let settleAckTimer: number | null = null
let settleAckKey = ''
let settleAckPayload: CueAckPayload | null = null

const hasEvent = computed(() => !!slug.value)
const accountName = computed(() => authStore.user?.username || '—')
const accountRole = computed(() => (authStore.role ? roleLabel(authStore.role) : ''))
const showOfflineBanner = computed(() => offline.value && !!seat.value)
const viewerMeta = computed<ViewerMeta | null>(() =>
  seat.value ? { name: seat.value.name, published_version: seat.value.published_version } : null,
)

// 🔒 ลายน้ำไดนามิก — จาก my-seat
const watermarkText = computed<string | null>(() => {
  const wm = seat.value?.watermark
  if (!wm || !wm.enabled) return null
  return [wm.seat_label, wm.student_code, wm.student_name].filter(Boolean).join(' · ')
})

// แปลง error ของ my-seat เป็นข้อความที่นักเรียนเข้าใจ (raw จาก API เป็นรหัส/อังกฤษ)
const seatErrorText = computed(() => {
  const raw = seatError.value
  if (!raw) return ''
  if (raw.includes('RESERVE_WAITING')) {
    return 'คุณอยู่ในรายชื่อสำรองของงานนี้ — ยังไม่ได้รับมอบหมายที่นั่ง กรุณารอสตาฟจัดที่นั่ง'
  }
  if (raw.includes('SUBSTITUTION_ENDED')) {
    return 'สิทธิ์ผู้แทนชั่วคราวสิ้นสุดแล้ว (คืนที่ ยกเลิก หรือจบรอบเช็กชื่อ) — กลับสู่สถานะสำรอง'
  }
  if (raw.includes('SEAT_SUBSTITUTED')) {
    return 'ที่นั่งนี้มีผู้แทนปฏิบัติหน้าที่อยู่ชั่วคราว — สิทธิ์ดูโพยของเจ้าของถูกพักไว้จนกว่าจะคืนที่'
  }
  if (raw.includes('NOT_IN_ROSTER')) {
    return 'บัญชีนี้ยังไม่มีชื่อในรายชื่อที่นั่งของงานนี้ — หรือผู้ดูแลยังไม่เพิ่มชื่อ / ยังไม่เผยแพร่งาน'
  }
  if (raw.includes('VIEWER_LOCKED')) {
    return 'ผู้ดูแลปิดการเข้าดูงานนี้ชั่วคราว — ลองใหม่ภายหลัง'
  }
  if (raw.includes('VIEWER_NOT_OPEN')) {
    return 'ยังไม่ถึงเวลาที่เปิดให้เข้าดูงานนี้'
  }
  if (raw.includes('VIEWER_CLOSED')) {
    return 'ปิดการเข้าดูงานนี้แล้ว (หมดช่วงเวลาที่กำหนด)'
  }
  if (raw.includes('ยังไม่เผยแพร่') || raw.toLowerCase().includes('not published')) {
    return 'งานนี้ยังไม่เปิดให้ผู้ชม — ผู้ดูแลต้องกด “เผยแพร่” และเปิดให้ผู้ชมเข้าดูก่อน'
  }
  if (raw.includes('ไม่พบ event') || raw.toLowerCase().includes('not found')) {
    return 'ไม่พบงานนี้ — ตรวจรหัสงานอีกครั้ง'
  }
  return raw
})

function showNotice(text: string): void {
  notice.value = text
  if (noticeTimer) window.clearTimeout(noticeTimer)
  noticeTimer = window.setTimeout(() => (notice.value = ''), 6000)
}

function savedAtText(ts: number | null): string {
  if (!ts) return ''
  const date = new Date(ts)
  return date.toLocaleString('th-TH', {
    day: 'numeric',
    month: 'short',
    hour: '2-digit',
    minute: '2-digit',
  })
}

/** โหลดโพยแบบ card-stunt (Pixel) เท่านั้น */
async function loadContent(): Promise<void> {
  await loadSeat()
}

function stopReservePolling(): void {
  if (reserveTimer !== null) {
    window.clearInterval(reserveTimer)
    reserveTimer = null
  }
}

function startReservePolling(): void {
  if (reserveTimer !== null) return
  // ตรวจการมอบหมายซ้ำเป็นระยะ — หลังได้รับงาน my-seat จะคืนโพยให้เอง
  reserveTimer = window.setInterval(() => {
    if (!reserveWaiting.value || document.hidden || !slug.value) return
    void loadSeat()
  }, 4000)
}

async function loadSeat(): Promise<void> {
  seatLoad?.abort()
  const controller = new AbortController()
  seatLoad = controller
  const currentSlug = slug.value
  seatError.value = ''
  try {
    const result = await loadMySeat(currentSlug, controller.signal)
    if (controller.signal.aborted || currentSlug !== slug.value) return
    reserveWaiting.value = false
    stopReservePolling()
    const selected = seat.value?.stunts[focusIndex.value]?.id
    seat.value = result.data
    offline.value = result.offline
    savedAt.value = result.saved_at
    cacheComplete.value = result.cache_complete
    void loadFieldSelf()
    // เปิด live stream หลังได้รับโพย (รวมกรณีสำรองที่เพิ่งได้งานผ่าน polling)
    if (!closeLive) startLive()
    if (view.value === 'focus') {
      const nextIndex = result.data.stunts.findIndex((scene) => scene.id === selected)
      if (nextIndex < 0) closeFocus()
      else focusIndex.value = nextIndex
    } else {
      // เปิดหน้าครั้งแรก = เข้าโหมดแข่งขันทันที (เว้นแต่ผู้ใช้เพิ่งปิดโฟกัสเอง)
      maybeAutoEnterFocus()
    }
  } catch (e) {
    if (controller.signal.aborted || currentSlug !== slug.value) return
    if (e instanceof PublicApiError && (e.status === 403 || e.status === 404)) {
      seat.value = null
      cacheComplete.value = false
      fieldSelf.value = null
      stopLive()
      cueLock?.remove(currentSlug)
      closeFocus()
    }
    seatError.value = errorMessage(e)
    if (seatError.value.includes('RESERVE_WAITING')) {
      reserveWaiting.value = true
      startReservePolling()
    } else if (
      seatError.value.includes('SUBSTITUTION_ENDED')
      || seatError.value.includes('NOT_IN_ROSTER')
      || seatError.value.includes('SEAT_SUBSTITUTED')
      || seatError.value.includes('VIEWER_')
    ) {
      reserveWaiting.value = false
      stopReservePolling()
    }
  } finally {
    if (seatLoad === controller) seatLoad = null
  }
}

function openFocus(index: number): void {
  focusIndex.value = index
  view.value = 'focus'
}

function closeFocus(): void {
  if (viewerLocked.value) return
  view.value = 'list'
  // ห้ามกระชากกลับเข้าโฟกัสเองหลังผู้ใช้ปิด — ต้องกด "กลับโหมดแข่งขัน"
  autoFocusDismissed.value = true
}

function liveFocusIndex(): number {
  if (liveStuntId.value !== null && seat.value) {
    const found = seat.value.stunts.findIndex((scene) => scene.id === liveStuntId.value)
    if (found >= 0) return found
  }
  const max = (seat.value?.stunts.length ?? 1) - 1
  return Math.min(Math.max(0, focusIndex.value), Math.max(0, max))
}

/** เปิดหน้าครั้งแรก → โหมดแข่งขันทันที; ไม่แตะถ้าผู้ใช้อยู่ในโฟกัสหรือปิดไปแล้ว */
function maybeAutoEnterFocus(): void {
  if (view.value !== 'list' || autoFocusDismissed.value || !seat.value) return
  if (seat.value.stunts.length === 0) return
  openFocus(liveFocusIndex())
}

/** ปุ่มใน list หลังปิดโฟกัสเอง — กลับเข้าโหมดแข่งขันที่ฉากสด (ถ้ามี) */
function resumeCompetition(): void {
  autoFocusDismissed.value = false
  if (!seat.value) return
  openFocus(liveFocusIndex())
}

/** ตัด connection เท่านั้น — เก็บ seq/live state ไว้ให้ reconnect ต่อได้ */
function stopStream(): void {
  liveGeneration += 1
  closeLive?.()
  closeLive = null
  liveConnected.value = false
}

/** teardown เต็ม (เปลี่ยน slug/ออกจากหน้า/สิทธิ์หาย) — reset ทุกอย่างรวม seq */
function stopLive(): void {
  stopStream()
  liveActive.value = false
  liveStuntId.value = null
  liveTotal.value = 0
  liveCurrentIndex.value = null
  streamDropped.value = false
  presence.value = null
  pendingAck = null
  lastAckKey = ''
  // session ใหม่ = ACK/seq เริ่มนับใหม่ (กัน event ใหม่ที่มี seq ต่ำกว่าถูก ignore)
  liveSeq.value = 0
  liveDispatch.value = null
  receivedSeq.value = 0
  appliedSeq.value = 0
  lastAppliedLiveSeq.value = 0
  if (ackTimer) {
    window.clearTimeout(ackTimer)
    ackTimer = null
  }
  clearSettleAck()
}

/** ใช้ state จาก snapshot/live/sync/probe โดยรักษาลำดับ live_seq */
function applyLiveState(state: LiveState, kind: LiveStateKind = 'live'): void {
  const seq = Number(state.live_seq ?? 0)
  receivedSeq.value = nextReceivedSeq(receivedSeq.value, seq)
  const runRevision = Number(state.run_revision ?? 0)
  const contextChanged = state.dispatch !== undefined
    && (state.dispatch ?? null) !== liveDispatch.value
  if (seq < (lockState.value?.live_seq ?? 0)
    || !shouldApplyLiveState(
      kind, seq, lastAppliedLiveSeq.value, runRevision, lastRunRevision.value, contextChanged,
    )) {
    scheduleAck()
    return
  }
  if (seq > 0) lastAppliedLiveSeq.value = seq
  if (runRevision > lastRunRevision.value) lastRunRevision.value = runRevision
  liveSeq.value = seq
  liveStuntId.value = state.current_stunt_id
  liveActive.value = state.is_active
  const total = Number(state.total)
  liveTotal.value = Number.isFinite(total) && total > 0 ? Math.floor(total) : 0
  const currentIndex = state.current_index
  liveCurrentIndex.value = typeof currentIndex === 'number' && Number.isFinite(currentIndex)
    ? currentIndex
    : null
  if (state.dispatch !== undefined) liveDispatch.value = state.dispatch ?? null
  cueLock?.update(slug.value, state)
  if (viewerLocked.value && !seatLoad && seat.value && state.published_version > seat.value.published_version) {
    void refreshData()
  }
  scheduleAck()
}

function ackPayloadKey(payload: CueAckPayload): string {
  return `${payload.received_seq}:${payload.applied_seq}:${payload.applied ? 1 : 0}:${payload.stunt_id ?? 0}`
}

function clearSettleAck(): void {
  if (settleAckTimer) {
    window.clearTimeout(settleAckTimer)
    settleAckTimer = null
  }
  settleAckKey = ''
  settleAckPayload = null
}

function scheduleFlush(delayMs: number): void {
  if (ackTimer) return
  ackTimer = window.setTimeout(() => {
    ackTimer = null
    flushAck()
  }, Math.max(250, delayMs))
}

/** ส่ง ACK ที่ค้างอยู่ (coalesced) — server ยืนยันแล้วเท่านั้นจึง mark `lastAckKey` */
function flushAck(): void {
  const payload = pendingAck
  pendingAck = null
  if (!payload) return
  const sentKey = ackPayloadKey(payload)
  if (sentKey === lastAckKey) return
  const sentSlug = slug.value
  if (!sentSlug) return
  void sendCueAck(sentSlug, payload).then((result) => {
    if (result.ok) {
      lastAckKey = sentKey
      return
    }
    // event ACK budget หมด (429) — เก็บไว้ retry ตาม Retry-After (cap 2 วิ)
    if (result.retryAfterMs > 0) {
      if (!pendingAck) pendingAck = payload
      scheduleFlush(Math.min(result.retryAfterMs, 2000))
    }
  })
}

/** ส่ง ACK แบบ coalesce (≤1 ครั้ง/interval) + final ACK หลังฉากนิ่ง 500ms */
function scheduleAck(): void {
  const currentPresence = presence.value
  if (!currentPresence?.ackEnabled || !slug.value) return
  const ack = computeCueAck({
    receivedSeq: receivedSeq.value,
    liveSeq: liveSeq.value,
    liveStuntId: liveStuntId.value,
    liveActive: liveActive.value,
    displayedStuntId: displayedStuntId.value,
    view: view.value,
    lastAppliedSeq: appliedSeq.value,
  })
  if (!ack) {
    clearSettleAck()
    return
  }
  if (ack.applied) appliedSeq.value = ack.applied_seq
  const key = cueAckKey(ack)
  if (key === lastAckKey && !pendingAck) {
    clearSettleAck()
    return
  }
  const payload: CueAckPayload = {
    sid: currentPresence.sid,
    ptoken: currentPresence.ptoken,
    received_seq: ack.received_seq,
    applied_seq: ack.applied_seq,
    stunt_id: ack.stunt_id,
    applied: ack.applied,
    mode: view.value === 'focus' ? 'focus' : 'list',
    cache_ok: cacheComplete.value,
  }
  pendingAck = payload

  if (ack.applied) {
    // final ACK: ฉากนิ่งครบ 500ms ค่อยยืนยัน "กำลังแสดงจริง"
    settleAckKey = key
    settleAckPayload = payload
    if (settleAckTimer) window.clearTimeout(settleAckTimer)
    settleAckTimer = window.setTimeout(() => {
      settleAckTimer = null
      const finalPayload = settleAckPayload
      const finalKey = settleAckKey
      settleAckPayload = null
      settleAckKey = ''
      if (!finalPayload || !shouldSendFinalAck(finalKey, lastAckKey)) return
      const sentSlug = slug.value
      if (!sentSlug) return
      void sendCueAck(sentSlug, finalPayload).then((result) => {
        if (result.ok) {
          lastAckKey = finalKey
          if (pendingAck && ackPayloadKey(pendingAck) === finalKey) pendingAck = null
          return
        }
        if (result.retryAfterMs > 0 && !pendingAck) {
          pendingAck = finalPayload
          scheduleFlush(Math.min(result.retryAfterMs, 2000))
        }
      })
    }, FINAL_ACK_DELAY_MS)
  } else {
    clearSettleAck()
  }
  scheduleFlush(currentPresence.ackMinIntervalMs)
}

function handleHello(hello: PresenceHello): void {
  presence.value = {
    sid: hello.sid,
    ptoken: hello.ptoken,
    ackEnabled: Boolean(hello.ack_enabled),
    ackMinIntervalMs: Math.max(250, Number(hello.ack_min_interval_ms) || 1000),
  }
  scheduleAck()
}

function handleProbe(probe: PresenceProbe): void {
  if (probe.sid && probe.ptoken) {
    presence.value = {
      sid: probe.sid,
      ptoken: probe.ptoken,
      ackEnabled: presence.value?.ackEnabled ?? false,
      ackMinIntervalMs: presence.value?.ackMinIntervalMs ?? 1000,
    }
  }
  liveConnected.value = true
  streamDropped.value = false
  applyLiveState(probe.live, 'sync')
  const p = presence.value
  if (!p) return
  void sendPresencePong(slug.value, {
    sid: p.sid,
    ptoken: p.ptoken,
    n: probe.n,
    visibility: pageVisibility.value,
    mode: view.value === 'focus' ? 'focus' : 'list',
    cache_ok: cacheComplete.value,
  })
}

function handleSync(payload: PresenceSync): void {
  liveConnected.value = true
  streamDropped.value = false
  applyLiveState(payload.live, 'sync')
}

function startLive(): void {
  stopStream()
  if (!slug.value || !seat.value) return
  const generation = liveGeneration
  closeLive = subscribeLive(slug.value, {
    onState(state, kind) {
      if (generation !== liveGeneration) return
      liveConnected.value = true
      streamDropped.value = false
      applyLiveState(state, kind ?? 'live')
    },
    onHello(hello) {
      if (generation === liveGeneration) handleHello(hello)
    },
    onProbe(probe) {
      if (generation !== liveGeneration) return
      handleProbe(probe)
    },
    onSync(payload) {
      if (generation === liveGeneration) handleSync(payload)
    },
    onOpen() {
      if (generation !== liveGeneration) return
      liveConnected.value = true
      streamDropped.value = false
      void loadFieldSelf()
    },
    onOwnChanged() {
      if (generation !== liveGeneration) return
      void loadFieldSelf()
    },
    onForbidden() {
      if (generation !== liveGeneration) return
      // สิทธิ์ถูกถอดระหว่างเปิดสตรีม (เจ้าของถูกแทน / ผู้แทนหมดสิทธิ์ / ปิดรอบ)
      // → โหลด my-seat ใหม่เพื่อปิดโพยและแสดงสถานะล่าสุด
      void loadSeat()
    },
    onError() {
      if (generation !== liveGeneration) return
      // คง liveStuntId/liveActive/seq ไว้ — reconnect snapshot (>=) จะกู้ state เอง
      liveConnected.value = false
      streamDropped.value = true
    },
  })
}

function toggleFollowLive(): void {
  if (viewerLocked.value) return
  followLive.value = !followLive.value
  if (followLive.value) {
    // เปิด follow = กลับสู่โหมดแข่งขันอย่างชัดเจน
    autoFocusDismissed.value = false
    if (!closeLive && seat.value && !seatError.value) startLive()
  }
  try {
    localStorage.setItem(cacheKeys.followLive(), followLive.value ? '1' : '0')
  } catch {
    /* ignore */
  }
}

watch(
  [viewerLocked, lockedCueIndex, followLive, liveActive, liveStuntId, seat, autoFocusDismissed],
  () => {
    if (viewerLocked.value && seat.value) {
      openFocus(lockedCueIndex.value)
      return
    }
    if (view.value !== 'list' || autoFocusDismissed.value) return
    if (!followLive.value || !liveActive.value || liveStuntId.value === null || !seat.value) return
    const found = seat.value.stunts.findIndex((s) => s.id === liveStuntId.value)
    if (found >= 0) openFocus(found)
  },
  { immediate: true },
)

// ACK เมื่อง "ฉากที่กำลังแสดง"เปลี่ยน (manual/auto/live-seq) — ไม่ ACK ต่อ animation frame
watch([displayedStuntId, liveStuntId, liveActive, liveSeq, view, followLive], () => scheduleAck())

function newRequestId(): string {
  if (typeof crypto !== 'undefined' && typeof crypto.randomUUID === 'function') {
    return crypto.randomUUID()
  }
  return 'xxxxxxxx-xxxx-4xxx-yxxx-xxxxxxxxxxxx'.replace(/[xy]/g, (c) => {
    const r = (Math.random() * 16) | 0
    return (c === 'x' ? r : (r & 0x3) | 0x8).toString(16)
  })
}

async function loadFieldSelf(): Promise<void> {
  if (!slug.value || !seat.value || offline.value) return
  const currentSlug = slug.value
  const generation = ++fieldLoadGeneration
  try {
    const state = await fetchFieldSelf(currentSlug)
    if (generation !== fieldLoadGeneration || currentSlug !== slug.value) return
    fieldSelf.value = state && state.enabled ? state : null
  } catch {
    if (generation !== fieldLoadGeneration) return
    // 403/404/network: ซ่อนแผงยืนยัน ไม่ล้างโพยหลัก
    fieldSelf.value = null
  }
}

const showFieldReady = computed(() => {
  const fs = fieldSelf.value
  return !!fs && fs.enabled && !fs.closed && !!fs.dispatch && !!fs.assignment && !!fs.release
    && !offline.value
})

const showFieldHelp = computed(() => {
  const fs = fieldSelf.value
  if (!fs || !fs.enabled || offline.value) return false
  // แสดงเมื่อเปิดรับเรื่อง (กดขอความช่วยเหลือได้) หรือยังมีเรื่องค้างให้ติดตาม/ยกเลิก
  return fs.help_enabled || fs.cases.length > 0
})

/** Reference student() display helpers — derived from real seat/live/field data only. */
const seatCode = computed(() => (seat.value ? `${seat.value.row_label}${seat.value.seat_label}` : ''))
const liveScene = computed(() =>
  seat.value && liveStuntId.value !== null
    ? seat.value.stunts.find((stunt) => stunt.id === liveStuntId.value) ?? null
    : null,
)
const focusedCueCode = computed(() => seat.value?.stunts[focusIndex.value]?.code ?? '')
const liveCueCode = computed(() => liveScene.value?.code ?? '')
const liveQueueNumber = computed<number | null>(() => {
  if (liveCurrentIndex.value !== null) return liveCurrentIndex.value + 1
  return fieldSelf.value?.ordinal ?? null
})

const fieldOrdinal = computed(() => fieldSelf.value?.ordinal ?? null)
const fieldClosed = computed(() => fieldSelf.value?.closed === true)
const fieldCollecting = computed(() => fieldSelf.value?.collect !== false)
/** ปิดรอบแล้วยังแสดง "พักรอบ" ให้เหมือน Reference โดยไม่ทำให้ยอด/ปุ่มยืนยันหลอก */
const showClosedReady = computed(() => {
  const fs = fieldSelf.value
  return !!fs && fs.enabled && fs.closed && !offline.value
})
const showReadyControl = computed(() => showFieldReady.value || showClosedReady.value)
const showFoot = computed(() => showReadyControl.value || showFieldHelp.value)
const showUndoReady = computed(() => showFieldReady.value && !!fieldSelf.value?.ready)
const showCaseList = computed(() => {
  const fs = fieldSelf.value
  return !!fs && fs.enabled && !offline.value && fs.cases.length > 0
})
/** ล็อกหน้าจอ = บังคับตามคิวสด (Reference) — ใช้กับปุ่มยืนยันหลัก */
const effectiveFollowForControls = computed(() => (viewerLocked.value ? true : followLive.value))
const fieldReadyBindings = computed(() => ({
  ordinal: fieldOrdinal.value,
  ready: !!fieldSelf.value?.ready,
  busy: fieldBusy.value,
  message: fieldMessage.value,
  closed: fieldClosed.value,
  collecting: fieldCollecting.value,
  followLive: effectiveFollowForControls.value,
}))

function onFieldNotify(message: string): void {
  fieldMessage.value = message
}

async function sendFieldReady(target: boolean): Promise<void> {
  const fs = fieldSelf.value
  if (!fs || fieldBusy.value || !fs.dispatch || !fs.assignment || !fs.release) return
  if (target === fs.ready) return
  const dispatch = fs.dispatch
  const assignment = fs.assignment
  const release = fs.release
  const expectedRevision = fs.revision
  fieldBusy.value = true
  fieldMessage.value = ''
  try {
    const result = await putFieldReady(slug.value, {
      dispatch, assignment, release, ready: target,
      expected_revision: expectedRevision, request_id: newRequestId(),
    })
    if (result.ok) {
      const latest = fieldSelf.value
      if (latest && latest.dispatch === dispatch && latest.assignment === assignment) {
        fieldSelf.value = { ...latest, ready: result.data.ready, revision: result.data.revision }
      }
      fieldMessage.value = result.data.ready
        ? `ยืนยันแล้ว · คิว ${fs.ordinal ?? ''}`.trim()
        : 'ถอนความพร้อมแล้ว'
      return
    }
    if (result.status === 409) {
      fieldMessage.value = 'ข้อมูลเปลี่ยนไปแล้ว กำลังตรวจใหม่'
      await loadFieldSelf()
    } else {
      fieldMessage.value = result.message
    }
  } finally {
    fieldBusy.value = false
  }
}

watch(liveDispatch, (dispatch, previous) => {
  if (dispatch !== previous && fieldSelf.value) void loadFieldSelf()
})

async function refreshData(reason?: string): Promise<void> {
  if (!slug.value) return
  const generation = contextGeneration
  try {
    const previousVersion = seat.value?.published_version ?? 0
    await loadContent()
    if (generation !== contextGeneration) return
    if (!closeLive && seat.value && !seatError.value) startLive()
    const newVersion = seat.value?.published_version ?? 0
    if (reason) showNotice(reason)
    else if (newVersion > previousVersion && previousVersion > 0) {
      showNotice(`มีอัปเดตใหม่ v.${newVersion}`)
    }
  } catch (e) {
    if (!seat.value) error.value = errorMessage(e)
  }
}

async function init(): Promise<void> {
  const generation = contextGeneration
  // 🏠 ไม่มี slug → แสดง "ทุกงานที่มีชื่อของเรา" ให้กดเข้าไปดูเอง (ไม่ถามรหัสงาน)
  if (!slug.value) {
    await loadLanding()
    return
  }
  setLastSlug(slug.value)
  loading.value = true
  error.value = ''
  try {
    await loadContent()
    if (generation === contextGeneration && !closeLive) startLive()
  } catch (e) {
    if (generation === contextGeneration) error.value = errorMessage(e)
  } finally {
    if (generation === contextGeneration) loading.value = false
  }
}

async function loadLanding(): Promise<void> {
  const generation = contextGeneration
  loading.value = true
  landingFailed.value = false
  lastSlug.value = getLastSlug()
  try {
    const events = await fetchMyEvents()
    if (generation === contextGeneration) {
      myEvents.value = events
      // มีงานเดียวทั้งหมดและเปิดให้ดู = ไม่ต้องให้เด็กเลือกซ้ำ → เข้าโฟกัสทันที
      const [only] = events
      if (events.length === 1 && only?.is_open) {
        void router.replace(`/e/${only.slug}`)
      }
    }
  } catch {
    if (generation === contextGeneration) {
      myEvents.value = []
      landingFailed.value = true
    }
  } finally {
    if (generation === contextGeneration) loading.value = false
  }
}

function openMyEvent(ev: MyEvent): void {
  if (!ev.is_open) return
  void router.replace(`/e/${ev.slug}`)
}

/** ออฟไลน์/open หน้าไม่ได้ — เปิดงานล่าสุดจาก localStorage (ถ้ามี) */
function openLastSlug(): void {
  if (lastSlug.value) void router.replace(`/e/${lastSlug.value}`)
}

async function tickVersion(): Promise<void> {
  if (!slug.value || !seat.value) return
  const current = seat.value.published_version
  const generation = contextGeneration
  const version = await checkVersion(slug.value)
  if (generation === contextGeneration && version !== null && version > current) {
    await refreshData()
  }
}

// URL เปลี่ยน (เช่นกดงานจากหน้าเลือก หรือ back ของเบราว์เซอร์) → sync slug
watch(
  () => route.params.slug,
  (value) => {
    const next = String(value ?? '').trim()
    if (next !== slug.value) slug.value = next
  },
)

watch(slug, () => {
  contextGeneration += 1
  stopLive()
  seatLoad?.abort()
  seat.value = null
  offline.value = false
  savedAt.value = null
  cacheComplete.value = false
  focusIndex.value = 0
  seatError.value = ''
  reserveWaiting.value = false
  stopReservePolling()
  myEvents.value = null
  view.value = 'list'
  autoFocusDismissed.value = false
  streamDropped.value = false
  landingFailed.value = false
  void init()
})

onMounted(() => {
  try {
    followLive.value = localStorage.getItem(cacheKeys.followLive()) !== '0'
  } catch {
    /* ignore */
  }
  lastSlug.value = getLastSlug()
  void init()
  versionTimer = window.setInterval(() => void tickVersion(), 60_000)
  onlineHandler = () => void refreshData('กลับมาออนไลน์แล้ว — อัปเดตข้อมูลล่าสุด')
  window.addEventListener('online', onlineHandler)
  visibilityHandler = () => {
    const hidden = document.visibilityState !== 'visible'
    pageVisibility.value = hidden ? 'hidden' : 'visible'
    // เบราว์เซอร์อาจระงับ stream ตอนซ่อน — กลับมาเห็นแล้วกู้ทันที (seq ไม่ถูกรีเซ็ต)
    if (!hidden && !closeLive && seat.value && !seatError.value) startLive()
  }
  document.addEventListener('visibilitychange', visibilityHandler)
})

onUnmounted(() => {
  contextGeneration += 1
  seatLoad?.abort()
  stopReservePolling()
  stopLive()
  if (versionTimer) window.clearInterval(versionTimer)
  if (noticeTimer) window.clearTimeout(noticeTimer)
  if (onlineHandler) window.removeEventListener('online', onlineHandler)
  if (visibilityHandler) document.removeEventListener('visibilitychange', visibilityHandler)
  document.body.style.overflow = ''
})
</script>

<template>
  <!--
    🔒 ล็อกแบบ PIRIvoice MainLayout: `h-[100dvh] overflow-hidden` ที่ shell + scroll
       container ข้างใน (`overflow-y-auto overscroll-contain`) ⇒ **body/document ไม่มีอะไรให้เลื่อน**
       → เลื่อนสุดเนื้อหาแล้วดึงต่อ/overscroll จนเลยขอบไม่ได้
    ⚠️ อย่าเปลี่ยนกลับไป `min-h-[100dvh]` ที่ root — นั่นคือสาเหตุเดิมที่ document เลื่อนได้
    Focus shell / student screen restyled from the Approved Reference (focusShell/student/plate).
  -->
  <div class="student-root pixel-ref flex h-[100dvh] flex-col overflow-hidden overscroll-none">
    <!-- 🔒 ลายน้ำไดนามิก — ครอบทุกสถานะที่มีข้อมูลที่นั่ง (Phase 5.1) -->
    <WatermarkOverlay :text="watermarkText ?? ''" :enabled="!!watermarkText" />
    <!-- ⚠️ แถบเตือน Staging — เฉพาะหน้าแรก (ไม่มี slug) ไม่ทับโหมดดูโพย -->
    <StagingBanner v-if="!hasEvent" class="shrink-0" />

    <div class="app-shell">
      <header v-if="hasEvent && view === 'list'" class="listTop">
        <!-- สวิตช์สลับฉากอัตโนมัติ — ไม่ปิด SSE; ปิดแล้วยังรับคิวสดและส่ง ACK -->
        <div class="listTopInner">
          <button type="button" class="text listBack" @click="exitToHost">
            <PixelIcon name="left" />
            กลับ PIRIvoice
          </button>
          <div v-if="seat" class="line listTopActions">
            <b class="en seatCode">{{ seatCode }}</b>
            <button
              v-if="seat && !loading"
              type="button"
              class="pillTap"
              aria-label="สลับฉากอัตโนมัติ"
              :aria-pressed="followLive"
              :title="liveActive ? 'มีคิวสด' : 'สลับฉากอัตโนมัติ'"
              @click="toggleFollowLive"
            >
              <span class="pill" :class="{ yes: followLive }">{{ followLive ? 'ตามคิวสด' : 'ดูเอง' }}</span>
            </button>
          </div>
        </div>
      </header>

      <div ref="scrollEl" class="appScroll relative min-h-0 flex-1 overflow-y-auto overscroll-contain">
        <!-- ไม่มี slug: แสดงทุกงานที่มีชื่อของเรา — กดงานเดียวเข้าไปดูโพยของตัวเอง -->
        <div v-if="!hasEvent" class="mx-auto flex min-h-full w-full max-w-md flex-col px-5 py-8">
          <div class="flex items-center gap-3">
            <div class="grid h-10 w-10 shrink-0 place-items-center rounded-2xl bg-brand font-display text-lg font-extrabold text-white">P</div>
            <div class="min-w-0 flex-1">
              <h1 class="whitespace-nowrap font-bold text-ink-1">Pixel Stand</h1>
              <p class="truncate text-caption text-ink-2">แปรอักษร · โพยของฉัน</p>
            </div>
            <button
              type="button"
              class="ml-auto flex h-11 shrink-0 items-center gap-1.5 rounded-control border border-line bg-surface px-3 text-xs font-semibold text-ink-2 transition-colors hover:border-brand hover:text-brand"
              @click="exitToHost"
            >
              <i class="bi bi-box-arrow-right" aria-hidden="true" />
              ออกจาก Pixel
            </button>
          </div>

          <p v-if="loading" class="mt-6 text-body text-ink-2">กำลังโหลดงานของคุณ…</p>

          <div v-else-if="myEvents && myEvents.length > 0" class="mt-5 w-full space-y-3">
            <p class="text-caption font-semibold text-ink-2">งานที่คุณมีชื่ออยู่ ({{ myEvents.length }})</p>
            <button
              v-for="ev in myEvents"
              :key="ev.slug"
              type="button"
              class="flex w-full items-center gap-3 rounded-card border border-line p-4 text-left transition-colors"
              :class="ev.is_open ? 'bg-surface hover:border-brand active:bg-brand-tint/40' : 'cursor-not-allowed bg-canvas text-ink-3'"
              :disabled="!ev.is_open"
              @click="openMyEvent(ev)"
            >
              <span class="min-w-0 flex-1">
                <span class="block truncate font-semibold text-ink-1">{{ ev.name }}</span>
                <span class="mt-0.5 block text-caption text-ink-2">
                  <template v-if="ev.role === 'reserve'">
                    <span v-if="ev.reserve_status === 'assigned' && ev.seat_label">
                      สำรอง · ปฏิบัติหน้าที่แทนที่นั่ง {{ ev.seat_label }}
                    </span>
                    <span v-else>สำรอง · รอสตาฟจัดที่นั่ง</span>
                  </template>
                  <template v-else>
                    <span v-if="ev.row_label">แถว {{ ev.row_label }} · ที่นั่ง {{ ev.seat_label }}</span>
                    <span v-if="ev.substituted"> · มีผู้แทนปฏิบัติหน้าที่ชั่วคราว</span>
                  </template>
                  <span v-if="ev.event_date"> · {{ ev.event_date }}</span>
                </span>
                <span
                  v-if="!ev.is_open"
                  class="mt-1.5 inline-flex rounded-full border border-warn/30 bg-warn-soft px-2 py-0.5 text-[11px] font-semibold text-warn"
                >
                  รอผู้ดูแลเผยแพร่
                </span>
                <span
                  v-else-if="ev.role === 'reserve' && ev.reserve_status !== 'assigned'"
                  class="mt-1.5 inline-flex rounded-full border border-line bg-canvas px-2 py-0.5 text-[11px] font-semibold text-ink-2"
                >
                  รอสตาฟจัดที่นั่ง
                </span>
              </span>
              <i
                :class="ev.is_open ? 'bi bi-chevron-right text-ink-3' : 'bi bi-lock text-ink-3'"
                class="shrink-0 text-lg"
                aria-hidden="true"
              />
            </button>
          </div>

          <div v-else class="mt-6 w-full rounded-card border border-line bg-surface p-4">
            <p class="font-semibold text-ink-1">ยังไม่พบงานที่มีชื่อของคุณ</p>
            <p class="mt-1 text-caption leading-relaxed text-ink-2">
              ระบบจับคู่บัญชีด้วย <b>รหัส PIRIvoice</b> หรือ <b>รหัสนักเรียน</b> ที่ผู้ดูแลนำเข้าในรายชื่อของงาน
              — ตรวจว่ารหัสในไฟล์รายชื่อตรงกับบัญชีนี้ และงานถูกเผยแพร่แล้ว
            </p>
            <p class="mt-2 text-caption text-ink-3">
              บัญชีที่ลงชื่ออยู่: <b>@{{ accountName }}</b><span v-if="accountRole"> · {{ accountRole }}</span>
            </p>
            <button
              v-if="landingFailed && lastSlug"
              type="button"
              class="mt-3 h-11 w-full rounded-control bg-brand text-sm font-bold text-white"
              @click="openLastSlug"
            >
              เปิดงานล่าสุดจากเครื่องนี้
            </button>
            <button
              type="button"
              class="mt-3 h-11 w-full rounded-control border border-line text-sm font-semibold text-ink-2 hover:border-brand"
              @click="loadLanding"
            >
              ตรวจอีกครั้ง
            </button>
          </div>

          <!-- เครดิตท้ายหน้าแรก — ดันลงล่างสุดด้วย mt-auto เมื่อเนื้อหาสั้น -->
          <AppCredits inline-contact class="mt-auto pt-8 pb-5" />
        </div>

        <!-- กำลังโหลด -->
        <div v-else-if="loading" class="mx-auto max-w-2xl px-4 py-10">
          <div class="h-8 w-48 rounded-control bg-surface skeleton-shimmer" />
          <div class="mt-4 h-64 rounded-card border border-line bg-surface skeleton-shimmer" />
          <p class="mt-3 text-center text-caption text-ink-3">กำลังโหลดโพย…</p>
        </div>

        <!-- สำรองที่ยังไม่ได้รับมอบหมายที่นั่ง — เห็นสถานะรอโดยไม่เปิด roster/โพย -->
        <div v-else-if="reserveWaiting" class="mx-auto flex min-h-full max-w-md flex-col items-center justify-center px-5 text-center">
          <i class="bi bi-hourglass-split text-4xl text-ink-3" aria-hidden="true" />
          <h1 class="mt-3 font-bold text-ink-1">รอสตาฟจัดที่นั่ง</h1>
          <p class="mt-1 text-body text-ink-2">
            คุณอยู่ในรายชื่อสำรองของงานนี้ — เมื่อสตาฟมอบหมายที่นั่งให้ ระบบจะเปิดโพยให้อัตโนมัติ
          </p>
          <p class="mt-2 text-caption text-ink-3">กำลังตรวจสอบทุก 4 วินาที</p>
          <button class="mt-4 h-11 rounded-control bg-brand px-5 text-sm font-bold text-white" @click="loadSeat">
            ตรวจอีกครั้ง
          </button>
          <button class="mt-2 h-11 text-sm text-ink-2 hover:text-brand" @click="router.replace('/e')">กลับหน้าแรก</button>
        </div>

        <!-- ⚠️ ไม่มี seat (403 NOT_IN_ROSTER / 404 ยังไม่เผยแพร่ / network) — ต้องมี branch นี้ ไม่งั้นจอขาว -->
        <div v-else-if="!seat" class="mx-auto flex min-h-full max-w-md flex-col items-center justify-center px-5 text-center">
          <i :class="seatError ? 'bi bi-person-x' : 'bi bi-wifi-off'" class="text-4xl text-ink-3" aria-hidden="true" />
          <h1 class="mt-3 font-bold text-ink-1">
            {{ seatError ? 'ยังเห็นโพยไม่ได้' : 'เปิดงานไม่ได้' }}
          </h1>
          <p class="mt-1 text-body text-ink-2">{{ seatErrorText || error || 'ไม่พบข้อมูลที่นั่ง' }}</p>
          <button class="mt-4 h-11 rounded-control bg-brand px-5 text-sm font-bold text-white" @click="loadSeat">
            ลองใหม่
          </button>
          <button class="mt-2 h-11 text-sm text-ink-2 hover:text-brand" @click="router.replace('/e')">กลับหน้าแรก</button>
        </div>

        <template v-else-if="viewerMeta">
          <!-- แบนเนอร์สถานะ -->
          <div v-if="showOfflineBanner" class="notice offlineNotice" role="status">
            กำลังใช้ข้อมูลออฟไลน์{{ savedAt ? ` (บันทึก ${savedAtText(savedAt)})` : '' }} —
            ข้อมูลอาจไม่ใช่เวอร์ชันล่าสุด<span v-if="offlineIncomplete"> · ข้อมูลออฟไลน์ไม่ครบ (อาจขาดบางฉาก)</span>
          </div>
          <div v-if="notice" class="notice good noticeBar" role="status">
            {{ notice }}
          </div>
          <div v-if="seat.substitution?.active" class="notice good noticeBar" role="status">
            ปฏิบัติหน้าที่แทนที่นั่ง {{ seat.substitution.label }} ชั่วคราว
            · สถานะ{{ seat.substitution.status === 'confirmed' ? 'ยืนยันแล้ว' : 'รอพี่หลักยืนยันการเข้าที่' }}
            — สิทธิ์สิ้นสุดเมื่อคืนที่ ยกเลิก หรือจบรอบเช็กชื่อ
          </div>

          <template v-if="view === 'list'">
            <div v-if="showFoot" class="foot listFoot">
              <div class="group">
                <FieldReadyBar
                  v-if="showReadyControl"
                  v-bind="fieldReadyBindings"
                  @confirm="sendFieldReady(true)"
                  @withdraw="sendFieldReady(false)"
                  @resume="toggleFollowLive"
                />
                <FieldHelpPanel
                  v-if="showFieldHelp"
                  :slug="slug"
                  :help-enabled="!!fieldSelf?.help_enabled"
                  :disabled="fieldBusy"
                  :seat-label="seatCode"
                  :view-code="focusedCueCode"
                  :live-code="liveCueCode"
                  @changed="loadFieldSelf"
                  @notify="onFieldNotify"
                />
              </div>
              <button
                v-if="showUndoReady"
                type="button"
                class="text undoReady"
                :disabled="fieldBusy"
                @click="sendFieldReady(false)"
              >
                {{ fieldBusy ? 'กำลังส่ง…' : `ถอนการยืนยันคิว ${fieldOrdinal ?? '—'}` }}
              </button>
              <p v-if="fieldMessage" class="small fieldMessage" role="status">{{ fieldMessage }}</p>
            </div>

            <div v-if="showCaseList" class="listCases">
              <FieldCaseList
                :slug="slug"
                :cases="fieldSelf?.cases ?? []"
                @changed="loadFieldSelf"
                @notify="onFieldNotify"
              />
            </div>

            <div class="listBanners">
              <div v-if="streamDropped" class="notice">ขาดการเชื่อมต่อ — แสดงฉากล่าสุด</div>
              <button
                v-if="canResumeCompetition"
                type="button"
                class="primary full resumeButton"
                @click="resumeCompetition"
              >
                กลับโหมดแข่งขัน
              </button>
            </div>

            <CueList
              :meta="viewerMeta"
              :seat="seat"
              :offline="offline"
              :saved-at="savedAt"
              :live-connected="liveConnected"
              @focus="openFocus"
            />
          </template>

          <FocusMode
            v-if="view === 'focus'"
            :meta="viewerMeta"
            :seat="seat"
            :start-index="focusIndex"
            :live-stunt-id="liveStuntId"
            :live-active="liveActive"
            :follow-live="followLive"
            :viewer-locked="viewerLocked"
            :connection="connectionState"
            :live-queue-number="liveQueueNumber"
            :live-total="liveTotal"
            :field-closed="fieldClosed"
            @update:index="focusIndex = $event"
            @toggle-follow="toggleFollowLive"
            @close="closeFocus"
          >
            <template #field>
              <div v-if="showFoot" class="foot focusFoot">
                <div class="group">
                  <FieldReadyBar
                    v-if="showReadyControl"
                    v-bind="fieldReadyBindings"
                    @confirm="sendFieldReady(true)"
                    @withdraw="sendFieldReady(false)"
                    @resume="toggleFollowLive"
                  />
                  <FieldHelpPanel
                    v-if="showFieldHelp"
                    :slug="slug"
                    :help-enabled="!!fieldSelf?.help_enabled"
                    :disabled="fieldBusy"
                    :seat-label="seatCode"
                    :view-code="focusedCueCode"
                    :live-code="liveCueCode"
                    @changed="loadFieldSelf"
                    @notify="onFieldNotify"
                  />
                </div>
                <button
                  v-if="showUndoReady"
                  type="button"
                  class="text undoReady"
                  :disabled="fieldBusy"
                  @click="sendFieldReady(false)"
                >
                  {{ fieldBusy ? 'กำลังส่ง…' : `ถอนการยืนยันคิว ${fieldOrdinal ?? '—'}` }}
                </button>
                <p v-if="fieldMessage" class="small fieldMessage" role="status">{{ fieldMessage }}</p>
              </div>
            </template>
            <template #cases>
              <FieldCaseList
                v-if="showCaseList"
                :slug="slug"
                :cases="fieldSelf?.cases ?? []"
                @changed="loadFieldSelf"
                @notify="onFieldNotify"
              />
            </template>
            <template #navigation>
              <button type="button" class="text navBack" @click="exitToHost">
                <PixelIcon name="left" />
                กลับ PIRIvoice
              </button>
            </template>
          </FocusMode>
        </template>
      </div>
    </div>
  </div>
</template>

<style scoped>
.student-root {
  background: var(--paper);
}

.app-shell {
  flex: 1 1 auto;
  min-height: 0;
  width: 100%;
  max-width: 570px;
  margin: 0 auto;
  background: #fff;
  display: flex;
  flex-direction: column;
}

.listTop {
  flex: none;
  background: #fff;
  border-bottom: 1px solid var(--line);
}

.listTopInner {
  height: 54px;
  padding: 0 16px;
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
}

.listTopActions {
  flex: none;
  gap: 8px;
  flex-wrap: nowrap;
}

.listBack {
  min-height: 48px;
  gap: 4px;
  padding: 0 2px;
  background: none;
  border: 0;
  color: var(--ink);
  font-weight: 600;
}

.seatCode {
  font-size: 22px;
  line-height: 1;
  flex: none;
}

.pillTap {
  flex: none;
  min-height: 48px;
  padding: 0;
  border: 0;
  background: none;
  display: inline-flex;
  align-items: center;
  justify-content: center;
}

.pillTap:active {
  transform: none;
}

.pillTap .pill {
  display: inline-flex;
  align-items: center;
  padding: 4px 9px;
  border-radius: 6px;
  font-size: 13px;
  font-weight: 600;
  color: #526071;
  background: #f1f3f6;
  white-space: nowrap;
}

.pillTap .pill.yes {
  color: var(--green);
  background: #e8f5ee;
}

.offlineNotice,
.noticeBar {
  margin: 10px 16px 0;
}

.listFoot {
  background: #fff;
  padding: 10px 16px 0;
}

.listFoot :deep(.group > *) {
  flex: 1;
  min-width: 0;
}

.listFoot :deep(.group > button) {
  padding: 7px;
  min-height: 52px;
  font-size: 14px;
  white-space: nowrap;
}

.listFoot :deep(.kDone) {
  min-height: 48px;
  display: grid;
  place-items: center;
}

.undoReady {
  width: 100%;
  justify-content: center;
  padding: 4px 8px;
  min-height: 48px;
}

.fieldMessage {
  margin: 2px 0 0;
  text-align: center;
  font-size: 13px;
  color: var(--muted);
  font-weight: 600;
}

.focusFoot .fieldMessage {
  margin-bottom: 4px;
}

.listCases {
  padding: 0 16px;
}

.listBanners {
  padding: 0 16px;
}

.listBanners .notice {
  margin: 10px 0;
  text-align: center;
}

.resumeButton {
  margin: 8px 0 4px;
  min-height: 48px;
}

.navBack {
  min-height: 48px;
  background: none;
  border: 0;
  padding: 0 8px;
  color: var(--muted);
}

@media (min-width: 961px) {
  .listTopInner {
    height: 66px;
    padding: 0 18px;
  }
}

@media (max-width: 359px) {
  .listTopInner {
    height: 49px;
    padding: 0 12px;
    gap: 4px;
  }
  .listTopActions {
    gap: 4px;
  }
  .seatCode {
    font-size: 20px;
  }
  .offlineNotice,
  .noticeBar {
    margin-left: 12px;
    margin-right: 12px;
  }
  .listFoot,
  .listCases,
  .listBanners {
    padding-left: 12px;
    padding-right: 12px;
  }
}
</style>
