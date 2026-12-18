<script setup lang="ts">
/**
 * Live Control desk — ported from the approved Pixel reference `desk()`.
 * All data/guards/API calls remain the production contract:
 * - queue/effective server projection decides what can be dispatched
 * - field guard + release payload guard every advance
 * - readiness/help are read-only here (server redacts conductor detail)
 */
import { computed, onMounted, onUnmounted, ref, watch } from 'vue'
import { RouterLink, useRoute, useRouter } from 'vue-router'
import PixelArt from '@/components/pixel/PixelArt.vue'
import PixelIcon from '@/components/pixel/PixelIcon.vue'
import PixelSheet from '@/components/pixel/PixelSheet.vue'
import PixelTitle from '@/components/pixel/PixelTitle.vue'
import FieldMiniMap from '@/components/field/FieldMiniMap.vue'
import FieldMapSheet from '@/components/field/FieldMapSheet.vue'
import { useEventContext } from '@/composables/eventContext'
import { useFieldGuard } from '@/composables/useFieldGuard'
import { errorMessage, naturalSortBy } from '@/lib/format'
import { alphaLabel } from '@/lib/geometry'
import { formatSeatCode } from '@/lib/standMap'
import * as fieldService from '@/services/field'
import type { StaffIssue } from '@/services/field'
import * as liveService from '@/services/live'
import * as queueService from '@/services/queue'
import * as readinessService from '@/services/readiness'
import * as standsService from '@/services/stands'
import * as stuntsService from '@/services/stunts'
import { EVENT_NAV_ITEMS, hasEventNavAccess } from '@/constants/nav'
import { useAuthStore } from '@/stores/auth'
import type {
  DispatchSkipReason, EffectiveQueue, EffectiveQueueItem, FieldRunState, FieldSeatMap as FieldSeatMapData,
  FieldSnapshot, LiveAdminState, LiveQueueItem, StandOut, StuntOut,
} from '@/types/domain'
import type { EventReadiness } from '@/types/presence'

const ctx = useEventContext()
const route = useRoute()
const router = useRouter()
const event = ctx?.event
const authStore = useAuthStore()
const fieldGuard = useFieldGuard(() => event?.value?.id)
const fieldEditable = fieldGuard.editable
const legacyOnly = fieldGuard.legacyOnly
const fieldLockedMessage = fieldGuard.lockedMessage
const fieldState = fieldGuard.state

const liveControlMessage = computed(() =>
  !legacyOnly.value && fieldState.value === 'closed'
    ? 'รอบสนามปิดอยู่ — เปิดรอบที่หน้าตั้งค่างานก่อนส่งคิว'
    : '',
)

// Field dashboard cards are shown for field-enabled events. Legacy events keep
// the same layout with explicit "โหมดเดิม" states rather than fake numbers.
const showFieldDashboard = computed(() =>
  !legacyOnly.value && (fieldState.value === 'open' || fieldState.value === 'closed'),
)

const canCheckPaper = computed(() => {
  const item = EVENT_NAV_ITEMS.find((nav) => nav.name === 'event-seat-viewer')
  return !!item && hasEventNavAccess(item, (perm) => authStore.hasPermission(perm))
})
const canOpenSettings = computed(() => {
  const item = EVENT_NAV_ITEMS.find((nav) => nav.name === 'event-settings')
  return !!item && hasEventNavAccess(item, (perm) => authStore.hasPermission(perm))
})
const canOpenReadiness = computed(() => {
  const item = EVENT_NAV_ITEMS.find((nav) => nav.name === 'event-readiness')
  return !!item && hasEventNavAccess(item, (perm) => authStore.hasPermission(perm))
})

// ── state ───────────────────────────────────────────────────────────
const live = ref<LiveAdminState | null>(null)
const stunts = ref<StuntOut[]>([])
const queue = ref<LiveQueueItem[]>([])
const effective = ref<EffectiveQueue | null>(null)
const loading = ref(true)
const busy = ref(false)
const error = ref('')
const toast = ref('')
let toastTimer: number | null = null
let pollTimer: number | null = null
let clockTimer: number | null = null
const nowTick = ref(Date.now())

// field projection
const fieldSnapshot = ref<FieldSnapshot | null>(null)
const fieldIssues = ref<StaffIssue[]>([])
const stands = ref<StandOut[]>([])
const fieldSeatMap = ref<FieldSeatMapData | null>(null)
const readiness = ref<EventReadiness | null>(null)
const snapshotState = ref<'idle' | 'loading' | 'ready' | 'error'>('idle')
const issuesState = ref<'idle' | 'loading' | 'ready' | 'error'>('idle')
const mapState = ref<'idle' | 'loading' | 'ready' | 'error'>('idle')
const readinessState = ref<'idle' | 'loading' | 'ready' | 'error'>('idle')
let unsubscribeField: (() => void) | undefined

// sheets
const toolsOpen = ref(false)
const queueOpen = ref(false)
const queueDetailId = ref<number | null>(null)
const helpOpen = ref(false)
const helpFilter = ref<'waiting' | 'claimed' | 'all'>('all')
const helpDetailId = ref<string | null>(null)
const unreadyOpen = ref(false)
const mapOpen = ref(false)
const mapSelected = ref<{ standId: number; row: number; col: number } | null>(null)

const CATEGORY_LABEL: Record<string, string> = {
  lost: 'สมุดหาย',
  torn: 'สมุดฉีก',
  no_page: 'หาหน้าไม่เจอ',
  mismatch: 'โพยไม่ขึ้นหรือไม่ตรง',
  other: 'อื่น ๆ',
  no_access: 'เข้าเว็บไม่ได้',
}

const SKIP_LABELS: Record<DispatchSkipReason, string> = {
  draft: 'ร่าง',
  unpublished: 'ยังไม่เผยแพร่',
  deleted: 'ถูกลบ',
  stand_missing: 'แสตนไม่พร้อม',
  unavailable: 'ไม่พบฉาก',
}

// ── queue view-model ────────────────────────────────────────────────
const effectiveItems = computed(() => effective.value?.items ?? [])
const dispatchItems = computed(() => effectiveItems.value.filter((item) => item.dispatchable))
const effectiveTotal = computed(() => effective.value?.total ?? 0)
const currentPos = computed(() => effective.value?.current_queue_number ?? null)
const currentIndex = computed(() => (currentPos.value !== null ? currentPos.value - 1 : null))
const current = computed(() => {
  const id = effective.value?.current_stunt_id
  if (id === null || id === undefined) return null
  return dispatchItems.value.find((item) => item.stunt_id === id) ?? null
})
const nextItem = computed(() => {
  const items = dispatchItems.value
  if (items.length === 0) return null
  if (currentPos.value === null) return items[0] ?? null
  return items[currentPos.value] ?? null
})
const currentOutsideQueue = computed(() =>
  currentPos.value === null
  && effective.value?.current_stunt_id !== null
  && effective.value?.current_stunt_id !== undefined,
)
const skippedCount = computed(() => effectiveItems.value.filter((item) => !item.dispatchable).length)
const canAdvancePilot = computed(() =>
  fieldState.value === 'open' && !!fieldGuard.status.value?.field_release_id,
)
const canRunLive = computed(() => legacyOnly.value || canAdvancePilot.value)
const canPrev = computed(() => canRunLive.value && currentPos.value !== null && currentPos.value > 1)
const canNext = computed(() => {
  if (!canRunLive.value || dispatchItems.value.length === 0) return false
  if (currentPos.value === null) return true
  return currentPos.value < dispatchItems.value.length
})

const cardIndexLabel = computed(() => {
  if (current.value && currentPos.value) return `คิว ${currentPos.value} / ${effectiveTotal.value}`
  if (currentOutsideQueue.value) return 'นอกชุดคิว'
  if (nextItem.value) return `คิว ${nextItem.value.queue_number ?? 1} / ${effectiveTotal.value}`
  return 'ยังไม่มีคิว'
})
const cardSideLabel = computed(() => {
  const item = current.value ?? nextItem.value
  return item?.side ? `ด้าน ${item.side}` : ''
})
const nextIndexLabel = computed(() =>
  nextItem.value ? `ถัดไป ${nextItem.value.queue_number ?? (currentPos.value ?? 0) + 2} · ด้าน ${nextItem.value.side}` : '',
)

const sendBlockedReason = computed(() => {
  if (loading.value) return ''
  if (!canRunLive.value) {
    return liveControlMessage.value || fieldLockedMessage.value || 'ยังส่งคิวไม่ได้ในขณะนี้'
  }
  if (dispatchItems.value.length === 0) return 'ยังไม่มีฉากในคิวที่ส่งได้'
  if (busy.value) return 'กำลังบันทึกคำสั่งก่อนหน้า'
  return ''
})

const controlNotice = computed(() => {
  if (!canRunLive.value) return liveControlMessage.value || fieldLockedMessage.value || ''
  if (fieldState.value === 'unknown' || fieldState.value === 'unavailable') return fieldLockedMessage.value
  return ''
})

const roundBadge = computed<{ label: string; tone: 'live' | 'pill' | 'warn' }>(() => {
  if (fieldState.value === 'open') return { label: 'กำลังซ้อม', tone: 'live' }
  if (fieldState.value === 'closed') return { label: 'พักรอบ', tone: 'pill' }
  if (fieldState.value === 'unknown') return { label: 'ไม่ทราบสถานะ', tone: 'warn' }
  if (fieldState.value === 'legacy') return { label: 'โหมดเดิม', tone: 'pill' }
  return { label: 'กำลังตรวจรอบ', tone: 'pill' }
})

// ── previews ────────────────────────────────────────────────────────
const stuntById = computed(() => new Map(stunts.value.map((s) => [s.id, s])))
const currentStunt = computed(() => (current.value ? stuntById.value.get(current.value.stunt_id) ?? null : null))
const nextStuntObj = computed(() => (nextItem.value ? stuntById.value.get(nextItem.value.stunt_id) ?? null : null))

const currentFallbackThumb = ref<string | null>(null)
const nextFallbackThumb = ref<string | null>(null)
let currentThumbSeq = 0
let nextThumbSeq = 0

function syncFallbackThumb(
  item: { stunt_id: number } | null,
  target: typeof currentFallbackThumb,
  getSeq: () => number,
  nextSeq: () => number,
): void {
  const seq = nextSeq()
  target.value = null
  if (!item) return
  const stunt = stuntById.value.get(item.stunt_id)
  if (!stunt || stunt.preview_url || !stunt.thumbnail_path) return
  stuntsService
    .getMediaUrls(item.stunt_id)
    .then((urls) => {
      if (seq !== getSeq()) return
      target.value = urls.thumbnail_url
    })
    .catch(() => {
      /* thumbnail เป็นของเสริม */
    })
}

watch(current, (item) => {
  syncFallbackThumb(item, currentFallbackThumb, () => currentThumbSeq, () => {
    currentThumbSeq += 1
    return currentThumbSeq
  })
})
watch(nextItem, (item) => {
  syncFallbackThumb(item, nextFallbackThumb, () => nextThumbSeq, () => {
    nextThumbSeq += 1
    return nextThumbSeq
  })
})

// ── helpers ─────────────────────────────────────────────────────────
function showToast(text: string): void {
  toast.value = text
  if (toastTimer) window.clearTimeout(toastTimer)
  toastTimer = window.setTimeout(() => {
    toast.value = ''
  }, 3000)
}

function skipLabel(item: EffectiveQueueItem): string {
  return item.skip_reason ? SKIP_LABELS[item.skip_reason] : ''
}

function seatCode(seat: { stand_id: number; row: number; col: number }): string {
  const stand = stands.value.find((s) => s.id === seat.stand_id)
  if (stand) return formatSeatCode(seat.row, seat.col, stand).code
  return `${alphaLabel(seat.row)}${seat.col + 1}`
}

function issueSeatLabel(issue: StaffIssue): string {
  return issue.seat ? seatCode(issue.seat) : 'ไม่ระบุที่นั่ง'
}

function issueWaitText(issue: StaffIssue): string {
  if (issue.status === 'claimed') {
    return issue.assignee_name ? `${issue.assignee_name} รับแล้ว` : 'กำลังช่วย'
  }
  if (!issue.opened_at) return ''
  const ms = nowTick.value - new Date(issue.opened_at).getTime()
  if (!Number.isFinite(ms) || ms < 0) return ''
  return `รอ ${Math.max(0, Math.floor(ms / 60000))} นาที`
}

function issueStatusLabel(issue: StaffIssue): string {
  return issue.status === 'waiting' ? 'รอรับเรื่อง' : issue.status === 'claimed' ? 'กำลังช่วย' : issue.status === 'resolved' ? 'ปิดแล้ว' : 'ยกเลิกแล้ว'
}

// ── loading ─────────────────────────────────────────────────────────
async function refreshEffective(): Promise<void> {
  if (!event?.value) return
  const data = await queueService.getEffectiveQueue(event.value.id)
  if (data.event_id === event.value.id) effective.value = data
}

async function load(): Promise<void> {
  if (!event?.value) return
  loading.value = true
  error.value = ''
  try {
    const [state, list, q, eff] = await Promise.all([
      liveService.getLive(event.value.id),
      stuntsService.listStunts(event.value.id),
      queueService.getQueue(event.value.id),
      queueService.getEffectiveQueue(event.value.id),
    ])
    live.value = state
    stunts.value = list
    queue.value = q
    effective.value = eff
  } catch (e) {
    error.value = errorMessage(e)
  } finally {
    loading.value = false
  }
}

async function refreshState(): Promise<void> {
  if (!event?.value || busy.value) return
  try {
    const [state, eff] = await Promise.all([
      liveService.getLive(event.value.id),
      queueService.getEffectiveQueue(event.value.id),
    ])
    if (!busy.value && (state.live_seq ?? 0) >= (live.value?.live_seq ?? 0)) {
      live.value = state
      effective.value = eff
    }
  } catch {
    /* poll เงียบ ๆ */
  }
}

async function handleConflict(e: unknown): Promise<void> {
  error.value = errorMessage(e)
  if ((e as { status?: number }).status === 409) {
    await fieldGuard.reload()
    await refreshState()
    await refreshEffective()
  }
}

async function advance(action: 'next' | 'prev' | 'goto', stuntId?: number): Promise<boolean> {
  if (!event?.value) return false
  if (!canRunLive.value) {
    error.value = liveControlMessage.value || fieldLockedMessage.value || 'ยังคุมคิวสดไม่ได้ในขณะนี้'
    return false
  }
  busy.value = true
  error.value = ''
  try {
    const status = fieldGuard.status.value
    const guard = !legacyOnly.value && status?.field_release_id
      ? {
          request_id: fieldService.newRequestId(),
          expected_dispatch: live.value?.dispatch ?? null,
          expected_seq: live.value?.live_seq ?? 0,
          queue_rev: status.field_queue_revision,
          release: status.field_release_id,
          ...(stuntId !== undefined ? { target: stuntId } : {}),
        }
      : undefined
    const state = await liveService.advanceLive(event.value.id, action, stuntId, guard)
    live.value = state
    await refreshEffective()
    showToast(
      live.value.current_stunt_id
        ? 'เลื่อนคิวแล้ว — ผู้ชมที่เปิดอยู่จะตามภายในไม่กี่วินาที'
        : 'อัปเดตคิวแล้ว',
    )
    return true
  } catch (e) {
    await handleConflict(e)
    return false
  } finally {
    busy.value = false
  }
}

async function toggleViewerLock(): Promise<void> {
  if (!event?.value || !live.value || busy.value) return
  if (!legacyOnly.value) {
    error.value = liveControlMessage.value || fieldLockedMessage.value || 'ล็อกหน้าจอได้เฉพาะโหมดเดิม'
    return
  }
  busy.value = true
  error.value = ''
  try {
    live.value = await liveService.setViewerLock(event.value.id, !live.value.viewer_locked)
    showToast(live.value.viewer_locked ? 'ล็อกหน้าจอผู้ชมแล้ว' : 'ปลดล็อกหน้าจอผู้ชมแล้ว')
  } catch (e) {
    await handleConflict(e)
  } finally {
    busy.value = false
  }
}

const lockDisabledReason = computed(() => {
  if (!live.value) return 'ยังโหลดสถานะคิวไม่เสร็จ'
  if (!legacyOnly.value) return 'โหมดรอบสนามใช้การตามคิวอัตโนมัติ — ล็อกหน้าจอได้เฉพาะโหมดเดิม'
  if (!live.value.viewer_locked && (!live.value.is_active || currentIndex.value === null)) {
    return 'ต้องเริ่มแสดงฉากก่อนจึงล็อกหน้าจอได้'
  }
  return ''
})
const lockDisabled = computed(() =>
  busy.value || !legacyOnly.value || (!live.value?.viewer_locked && (!live.value?.is_active || currentIndex.value === null)),
)

// ── field run controls in tools sheet (Reference settings() rows) ───
const fieldRun = ref<FieldRunState | null>(null)
const fieldRunLoading = ref(false)
const fieldRunError = ref('')
const runBusy = ref(false)
const runMessage = ref('')
const runCollect = ref(true)
const runHelp = ref(true)

async function loadFieldRun(): Promise<void> {
  const ev = event?.value
  if (!ev || fieldRunLoading.value) return
  fieldRunLoading.value = true
  fieldRunError.value = ''
  try {
    const state = await fieldService.fetchFieldRunState(ev.id)
    if (state.event_id !== ev.id) throw new Error('event mismatch')
    fieldRun.value = state
    // Closed/legacy responses carry collect=false/help=false because no run exists;
    // keep the intended defaults so the next start opens intake instead of silently disabling it.
    if (state.state === 'open') {
      runCollect.value = state.collect
      runHelp.value = state.help_enabled
    }
  } catch {
    fieldRun.value = null
    fieldRunError.value = 'ตรวจสอบสถานะรอบไม่ได้ — ยังสั่งงานรอบจากแผงนี้ไม่ได้'
  } finally {
    fieldRunLoading.value = false
  }
}

const canConfigureFieldRun = computed(
  () =>
    !!fieldRun.value
    && fieldRun.value.state === 'open'
    && !!fieldRun.value.run_id
    && !!fieldRun.value.release_id
    && !fieldRunLoading.value
    && !runBusy.value
    && !busy.value,
)

const runConfigureBlockedReason = computed(() => {
  if (fieldRunLoading.value) return 'กำลังตรวจสถานะรอบ…'
  if (!fieldRun.value) return fieldRunError.value || 'ตรวจสอบสถานะรอบไม่ได้'
  if (runBusy.value || busy.value) return 'กำลังบันทึกคำสั่งรอบ…'
  if (fieldRun.value.state !== 'open') return 'พักรอบ — เปิดรอบที่หน้าตั้งค่าก่อนจึงแก้ไขการรับยืนยัน'
  if (!fieldRun.value.run_id || !fieldRun.value.release_id) return 'ไม่พบรหัสรอบสำหรับแก้ไข'
  return ''
})

const runActionBlockedReason = computed(() => {
  if (fieldRunLoading.value) return 'กำลังตรวจสถานะรอบ…'
  if (!fieldRun.value) return fieldRunError.value || 'ตรวจสอบสถานะรอบไม่ได้'
  if (runBusy.value || busy.value) return 'กำลังบันทึกคำสั่งรอบ…'
  if (fieldRun.value.state === 'unknown') return 'ไม่ทราบสถานะรอบ — ตรวจสอบอีกครั้งก่อนสั่งงาน'
  if (
    fieldRun.value.state === 'open'
    && (!fieldRun.value.run_id || !fieldRun.value.release_id)
  ) {
    return 'ไม่พบรหัสรอบสำหรับจบรอบ'
  }
  return ''
})

const runBlockedReason = computed(
  () => runActionBlockedReason.value || runConfigureBlockedReason.value,
)

const runCollectSubtitle = computed(() => {
  if (fieldRunLoading.value) return 'กำลังตรวจสถานะรอบ…'
  if (!fieldRun.value) return fieldRunError.value || 'ตรวจสอบสถานะรอบไม่ได้'
  if (runBusy.value) return 'กำลังบันทึก…'
  if (fieldRun.value.state !== 'open') return 'พักรอบ — เปิดรอบก่อนจึงรับยืนยัน'
  if (!runCollect.value) return 'ปิดรับการยืนยัน — เปิดรับตั้งแต่คิวถัดไป'
  if (isCountable.value) return `กำลังรับยืนยัน · พร้อมแล้ว ${readyCount.value ?? 0}/${requiredCount.value ?? 0}`
  return 'กำลังรับยืนยันความพร้อมจากนักเรียน'
})

const runHelpSubtitle = computed(() => {
  if (fieldRunLoading.value) return 'กำลังตรวจสถานะรอบ…'
  if (!fieldRun.value) return fieldRunError.value || 'ตรวจสอบสถานะรอบไม่ได้'
  if (runBusy.value) return 'กำลังบันทึก…'
  if (fieldRun.value.state !== 'open') return 'พักรอบ — เปิดรอบก่อนจึงรับเรื่องช่วยเหลือ'
  return runHelp.value ? 'นักเรียนส่งเรื่องขอความช่วยเหลือได้' : 'ปิดรับเรื่องช่วยเหลือชั่วคราว'
})

const runActionSubtitle = computed(() => {
  if (fieldRun.value?.state === 'open') return 'คงเรื่องค้างและหยุดส่งคิว'
  if (fieldRunLoading.value) return 'กำลังตรวจสถานะรอบ…'
  return 'เริ่มนับใหม่จากคิวปัจจุบัน'
})

async function configureFieldRun(nextCollect: boolean, nextHelp: boolean): Promise<void> {
  const ev = event?.value
  const rs = fieldRun.value
  if (!ev || !rs?.run_id || !rs.release_id || runBusy.value) return
  runBusy.value = true
  fieldRunError.value = ''
  runMessage.value = ''
  try {
    const updated = await fieldService.configureFieldRun(ev.id, rs.run_id, {
      request_id: fieldService.newRequestId(),
      expected_revision: rs.revision,
      release_id: rs.release_id,
      queue_revision: rs.queue_revision,
      action: 'configure',
      collect: nextCollect,
      help: nextHelp,
    })
    if (updated.event_id === ev.id) {
      fieldRun.value = updated
      runCollect.value = updated.collect
      runHelp.value = updated.help_enabled
    }
    runMessage.value = 'บันทึกการตั้งค่ารอบแล้ว'
    await fieldGuard.reload()
    await loadFieldSnapshot()
    showToast(runMessage.value)
  } catch (e) {
    const reason = errorMessage(e)
    await fieldGuard.reload()
    await loadFieldRun()
    fieldRunError.value = reason
  } finally {
    runBusy.value = false
  }
}

function toggleRunCollect(): void {
  if (!canConfigureFieldRun.value) return
  void configureFieldRun(!runCollect.value, runHelp.value)
}

function toggleRunHelp(): void {
  if (!canConfigureFieldRun.value) return
  void configureFieldRun(runCollect.value, !runHelp.value)
}

async function toggleFieldRun(): Promise<void> {
  const ev = event?.value
  const rs = fieldRun.value
  if (!ev || !rs || runBusy.value || busy.value) return
  runBusy.value = true
  fieldRunError.value = ''
  runMessage.value = ''
  try {
    if (rs.state === 'open') {
      if (!rs.run_id || !rs.release_id) return
      await fieldService.endFieldRun(ev.id, rs.run_id, {
        request_id: fieldService.newRequestId(),
        expected_revision: rs.revision,
        release_id: rs.release_id,
        queue_revision: rs.queue_revision,
        action: 'end',
      })
      runMessage.value = 'จบรอบสนามแล้ว'
    } else {
      await fieldService.startFieldRun(ev.id, {
        request_id: fieldService.newRequestId(),
        expected_revision: rs.revision,
        release_id: rs.release_id,
        queue_revision: rs.queue_revision,
        collect: runCollect.value,
        help: runHelp.value,
      })
      runMessage.value = 'เปิดรอบสนามแล้ว'
    }
    await fieldGuard.reload()
    await refreshEffective()
    await loadFieldRun()
    showToast(runMessage.value)
  } catch (e) {
    const reason = errorMessage(e)
    await fieldGuard.reload()
    await loadFieldRun()
    fieldRunError.value = reason
  } finally {
    runBusy.value = false
  }
}

watch(
  toolsOpen,
  (open) => {
    if (!open) return
    runMessage.value = ''
    fieldRunError.value = ''
    void loadFieldRun()
  },
)

// Deep link from More sheet: “ตั้งค่ารอบ” → /live?tools=round opens the tools sheet once.
watch(
  [() => route.query.tools, () => event?.value?.id],
  ([value, eventId]) => {
    if (value !== 'round' || !eventId) return
    toolsOpen.value = true
    const rest = { ...route.query }
    delete rest.tools
    void router.replace({ path: route.path, query: rest, hash: route.hash })
  },
  { immediate: true },
)

// ── queue reorder (tools sheet) ─────────────────────────────────────
const insertId = ref<number | null>(null)
const insertCandidates = computed(() => {
  const inQueue = new Set(queue.value.map((q) => q.stunt_id))
  return naturalSortBy(
    stunts.value.filter((s) => !inQueue.has(s.id)),
    (s) => s.code,
  )
})

async function reorderQueue(newOrder: number[]): Promise<void> {
  if (!event?.value) return
  if (!fieldEditable.value) {
    error.value = fieldLockedMessage.value
    return
  }
  busy.value = true
  error.value = ''
  try {
    queue.value = await queueService.setQueue(event.value.id, newOrder)
    await refreshEffective()
    showToast('บันทึกคิวแล้ว')
  } catch (e) {
    await handleConflict(e)
  } finally {
    busy.value = false
  }
}

function moveQueue(item: LiveQueueItem, delta: -1 | 1): void {
  if (!fieldEditable.value) return
  const ids = queue.value.map((q) => q.stunt_id)
  const index = ids.indexOf(item.stunt_id)
  const target = index + delta
  if (index < 0 || target < 0 || target >= ids.length) return
  const [moved] = ids.splice(index, 1)
  ids.splice(target, 0, moved!)
  void reorderQueue(ids)
}

function removeQueueItem(item: LiveQueueItem): void {
  if (!event?.value) return
  if (!fieldEditable.value) {
    error.value = fieldLockedMessage.value
    return
  }
  busy.value = true
  error.value = ''
  queueService
    .removeQueue(event.value.id, item.stunt_id)
    .then(async (q) => {
      queue.value = q
      await refreshEffective()
      showToast('นำออกจากคิวแล้ว')
    })
    .catch(handleConflict)
    .finally(() => {
      busy.value = false
    })
}

function insert(): void {
  if (!event?.value || insertId.value === null) return
  if (!fieldEditable.value) {
    error.value = fieldLockedMessage.value
    return
  }
  busy.value = true
  error.value = ''
  queueService
    .insertQueue(event.value.id, insertId.value, queue.value.length)
    .then(async (q) => {
      queue.value = q
      await refreshEffective()
      insertId.value = null
      showToast('เพิ่มเข้าท้ายคิวแล้ว')
    })
    .catch(handleConflict)
    .finally(() => {
      busy.value = false
    })
}

// ── field snapshot / issues / map ───────────────────────────────────
async function loadFieldSnapshot(): Promise<void> {
  if (!event?.value || !showFieldDashboard.value) return
  snapshotState.value = 'loading'
  try {
    const snap = await fieldService.fetchFieldSnapshot(event.value.id)
    if (snap.event_id === event.value.id) {
      fieldSnapshot.value = snap
      snapshotState.value = 'ready'
    }
  } catch {
    snapshotState.value = 'error'
  }
}

async function loadFieldIssues(): Promise<void> {
  if (!event?.value || !showFieldDashboard.value) return
  if (issuesState.value !== 'ready') issuesState.value = 'loading'
  try {
    const result = await fieldService.listFieldIssues(event.value.id, {})
    fieldIssues.value = result.items
    issuesState.value = 'ready'
  } catch {
    issuesState.value = 'error'
  }
}

async function loadFieldMap(): Promise<void> {
  if (!event?.value || !showFieldDashboard.value) return
  mapState.value = 'loading'
  const id = event.value.id
  try {
    const [s, m] = await Promise.all([
      standsService.listStands(id),
      fieldService.fetchFieldMap(id),
    ])
    stands.value = s
    if (m.event_id === id) fieldSeatMap.value = m
    mapState.value = 'ready'
  } catch {
    mapState.value = 'error'
  }
}

async function loadReadiness(): Promise<void> {
  if (!event?.value) return
  if (readinessState.value === 'loading' || readinessState.value === 'ready') return
  readinessState.value = 'loading'
  try {
    const r = await readinessService.fetchReadiness(event.value.id, null)
    readiness.value = r.data
    readinessState.value = 'ready'
  } catch {
    readinessState.value = 'error'
  }
}

watch(showFieldDashboard, (active) => {
  if (active && event?.value) {
    void loadFieldSnapshot()
    void loadFieldIssues()
    void loadFieldMap()
    if (!unsubscribeField) {
      const id = event.value.id
      unsubscribeField = fieldService.subscribeFieldStream(id, {
        onSnapshot: (p) => {
          if (p.event_id === id) {
            fieldSnapshot.value = p
            snapshotState.value = 'ready'
          }
        },
        onReadySummary: (p) => {
          if (p.event_id === id) {
            fieldSnapshot.value = p
            snapshotState.value = 'ready'
          }
        },
        onIssueChanged: () => void loadFieldIssues(),
      })
    }
  } else if (!active) {
    if (unsubscribeField) {
      unsubscribeField()
      unsubscribeField = undefined
    }
    fieldSnapshot.value = null
    fieldIssues.value = []
    fieldSeatMap.value = null
    readiness.value = null
    snapshotState.value = 'idle'
    issuesState.value = 'idle'
    mapState.value = 'idle'
    readinessState.value = 'idle'
  }
}, { immediate: true })

// ── readiness / help computed ───────────────────────────────────────
const requiredCount = computed(() => fieldSnapshot.value?.required ?? null)
const readyCount = computed(() => fieldSnapshot.value?.ready ?? null)
const unreadyCount = computed(() => {
  if (fieldSnapshot.value?.unready !== null && fieldSnapshot.value?.unready !== undefined) {
    return fieldSnapshot.value.unready
  }
  if (readyCount.value !== null && requiredCount.value !== null) return requiredCount.value - readyCount.value
  return null
})
const isCountable = computed(() =>
  showFieldDashboard.value
  && fieldState.value === 'open'
  && fieldSnapshot.value?.collect === true
  && requiredCount.value !== null
  && readyCount.value !== null
  && requiredCount.value > 0,
)
const readyPct = computed<number | null>(() => {
  if (!isCountable.value || requiredCount.value === null || readyCount.value === null) return null
  return (100 * readyCount.value) / requiredCount.value
})
const readyPctText = computed(() => (readyPct.value === null ? '' : `${readyPct.value.toFixed(1)}%`))

const countStateText = computed(() => {
  if (!showFieldDashboard.value) {
    if (fieldState.value === 'legacy') return 'โหมดเดิม — ไม่มีการนับยืนยันในรอบนี้'
    return fieldLockedMessage.value || 'ยังไม่มีข้อมูลรอบสนาม'
  }
  if (snapshotState.value === 'loading' || fieldState.value === 'loading') return 'กำลังโหลดยอดยืนยัน…'
  if (snapshotState.value === 'error') return 'โหลดยอดยืนยันไม่สำเร็จ'
  if (fieldState.value === 'closed') return 'พักรอบ'
  if (fieldState.value === 'unknown' || fieldState.value === 'unavailable') return 'ไม่ทราบสถานะรอบ'
  if (fieldSnapshot.value?.collect === false) return 'ปิดรับการยืนยัน'
  if (requiredCount.value === 0) return 'ยังไม่มีผู้มีสิทธิ์ยืนยัน'
  return 'ยังไม่มีข้อมูลการยืนยัน'
})

const ordinalLabel = computed(() => {
  if (fieldSnapshot.value?.ordinal !== null && fieldSnapshot.value?.ordinal !== undefined) return fieldSnapshot.value.ordinal
  return currentPos.value ?? '—'
})

const activeIssues = computed(() =>
  fieldIssues.value.filter((i) => i.status === 'waiting' || i.status === 'claimed'),
)
const sortedIssues = computed(() => {
  return [...activeIssues.value].sort((a, b) => {
    const aOwned = a.status === 'claimed' ? 1 : 0
    const bOwned = b.status === 'claimed' ? 1 : 0
    if (aOwned !== bOwned) return aOwned - bOwned
    const at = a.opened_at ? new Date(a.opened_at).getTime() : Number.MAX_SAFE_INTEGER
    const bt = b.opened_at ? new Date(b.opened_at).getTime() : Number.MAX_SAFE_INTEGER
    return at - bt
  })
})
const waitingCount = computed(() => activeIssues.value.filter((i) => i.status === 'waiting').length)
const claimedCount = computed(() => activeIssues.value.filter((i) => i.status === 'claimed').length)
const topIssues = computed(() => sortedIssues.value.slice(0, 3))

const helpList = computed(() => {
  if (helpFilter.value === 'waiting') return sortedIssues.value.filter((i) => i.status === 'waiting')
  if (helpFilter.value === 'claimed') return sortedIssues.value.filter((i) => i.status === 'claimed')
  return sortedIssues.value
})
const helpDetail = computed(() =>
  helpDetailId.value ? activeIssues.value.find((i) => i.case === helpDetailId.value) ?? null : null,
)

const unreadySeats = computed(() => {
  return (fieldSeatMap.value?.seats ?? [])
    .filter((seat) => seat.required && !seat.ready && !seat.exception)
    .map((seat) => ({ ...seat, code: seatCode(seat) }))
})

function openHelp(filter: 'waiting' | 'claimed' | 'all'): void {
  helpFilter.value = filter
  helpDetailId.value = null
  helpOpen.value = true
}
function openHelpDetail(issue: StaffIssue): void {
  helpFilter.value = 'all'
  helpDetailId.value = issue.case
  helpOpen.value = true
}
function onHelpSheetToggle(open: boolean): void {
  helpOpen.value = open
  if (!open) helpDetailId.value = null
}

function openQueue(selectedId: number | null = null): void {
  queueDetailId.value = selectedId
  queueOpen.value = true
}
function onQueueSheetToggle(open: boolean): void {
  queueOpen.value = open
  if (!open) queueDetailId.value = null
}
const queueDetail = computed(() => {
  if (queueDetailId.value === null) return null
  return effectiveItems.value.find((item) => item.stunt_id === queueDetailId.value) ?? null
})
const queueDetailStunt = computed(() =>
  queueDetail.value ? stuntById.value.get(queueDetail.value.stunt_id) ?? null : null,
)
const queueDetailIsCurrent = computed(() =>
  !!queueDetail.value && queueDetail.value.stunt_id === live.value?.current_stunt_id,
)
const queueDetailBlockedReason = computed(() => {
  const item = queueDetail.value
  if (!item) return ''
  if (!item.dispatchable) return `ส่งไม่ได้: ${skipLabel(item) || 'ไม่พร้อมส่ง'}`
  if (queueDetailIsCurrent.value) return 'ฉากนี้กำลังแสดงอยู่'
  if (!canRunLive.value) return liveControlMessage.value || fieldLockedMessage.value || 'ยังส่งคิวไม่ได้ในขณะนี้'
  if (busy.value) return 'กำลังบันทึกคำสั่งก่อนหน้า'
  return ''
})

async function sendQueueDetail(): Promise<void> {
  const item = queueDetail.value
  if (!item || !item.dispatchable || queueDetailIsCurrent.value || busy.value) return
  const ok = await advance('goto', item.stunt_id)
  if (ok) {
    queueOpen.value = false
    queueDetailId.value = null
  }
}

function openUnready(): void {
  if (!isCountable.value) return
  unreadyOpen.value = true
  if (!fieldSeatMap.value && mapState.value !== 'loading') void loadFieldMap()
}
function openMap(selected: { standId: number; row: number; col: number } | null = null): void {
  mapSelected.value = selected
  mapOpen.value = true
  void loadReadiness()
  if (!fieldSeatMap.value && mapState.value !== 'loading') void loadFieldMap()
}
function openSeatFromUnready(seat: { stand_id: number; row: number; col: number }): void {
  unreadyOpen.value = false
  openMap({ standId: seat.stand_id, row: seat.row, col: seat.col })
}

onMounted(async () => {
  await load()
  pollTimer = window.setInterval(() => void refreshState(), 8000)
  clockTimer = window.setInterval(() => {
    nowTick.value = Date.now()
  }, 30000)
})

onUnmounted(() => {
  if (pollTimer) window.clearInterval(pollTimer)
  if (clockTimer) window.clearInterval(clockTimer)
  if (toastTimer) window.clearTimeout(toastTimer)
  if (unsubscribeField) unsubscribeField()
})
</script>

<template>
  <div v-if="event" class="pixel-ref desk-page">
    <PixelTitle title="คุมคิวสด">
      <template #badge>
        <span v-if="roundBadge.tone === 'live'" class="liveTag">
          <i class="dot" aria-hidden="true" />{{ roundBadge.label }}
        </span>
        <span
          v-else
          class="pill"
          :class="{ warn: roundBadge.tone === 'warn' }"
        >
          {{ roundBadge.label }}
        </span>
        <span v-if="live?.viewer_locked" class="pill">ล็อกหน้าจอ</span>
      </template>
      <template #actions>
        <RouterLink
          v-if="canCheckPaper"
          :to="{ name: 'event-seat-viewer', params: { eventId: event.id } }"
          class="text"
          style="text-decoration: none; min-height: 48px; display: inline-flex; align-items: center"
        >
          <PixelIcon name="book" />ตรวจโพย
        </RouterLink>
        <button
          type="button"
          class="icon"
          aria-label="ตั้งค่ารอบ"
          aria-haspopup="dialog"
          @click="toolsOpen = true"
        >
          <PixelIcon name="more" />
        </button>
      </template>
    </PixelTitle>

    <p v-if="error" class="notice" role="alert" style="background: #fdecee; color: #a51d36">
      {{ error }}
    </p>
    <p v-if="controlNotice" class="notice" role="status">{{ controlNotice }}</p>
    <p v-if="skippedCount" class="notice" role="status">
      มีรายการในคิวที่ยังส่งไม่ได้ {{ skippedCount }} รายการ — ดูเหตุผลได้ใน “เลือกคิว”
    </p>
    <p v-if="currentOutsideQueue" class="notice" role="status">
      ฉากที่กำลังแสดงอยู่ไม่อยู่ในชุดคิวที่ส่งได้
    </p>

    <div v-if="loading" class="card" aria-busy="true">
      <p class="note">กำลังโหลดคิวสด…</p>
    </div>

    <div v-else class="cols desk">
      <!-- left: cue desk + desktop mini map -->
      <div class="stack">
        <section class="card cue">
          <template v-if="effectiveItems.length === 0">
            <p class="empty">คิวยังว่าง — เพิ่มฉากในเครื่องมือ “ตั้งค่ารอบ” แล้วเผยแพร่งานก่อนคุมคิวสด</p>
          </template>
          <template v-else>
            <div class="between cueTop">
              <div class="meta">
                <span class="index">{{ cardIndexLabel }}</span>
                <i v-if="cardSideLabel" class="sep" aria-hidden="true" />
                <b v-if="cardSideLabel">{{ cardSideLabel }}</b>
              </div>
              <button
                type="button"
                class="text"
                @click="openQueue(null)"
              >
                <PixelIcon name="list" />เลือกคิว
              </button>
            </div>

            <template v-if="current">
              <button
                type="button"
                class="bare heroTitle full"
                @click="openQueue(current.stunt_id)"
              >
                <span class="cut" data-testid="now-playing-title">{{ current.title ?? 'ไม่พบฉาก' }}</span>
                <span class="small">{{ current.code ?? '—' }}</span>
              </button>
              <PixelArt
                :preview-url="currentStunt?.preview_url"
                :fallback-url="currentFallbackThumb"
                :code="current.code"
                :alt="`ภาพฉาก ${current.code ?? ''} ${current.title ?? ''}`"
                class="now"
              />
            </template>
            <template v-else>
              <div class="heroTitle full">
                <span class="cut">{{ nextItem ? nextItem.title ?? 'ไม่พบฉาก' : 'ยังไม่เริ่มแสดง' }}</span>
                <span v-if="nextItem" class="small">{{ nextItem.code ?? '—' }}</span>
              </div>
              <PixelArt
                v-if="nextItem"
                :preview-url="nextStuntObj?.preview_url"
                :fallback-url="nextFallbackThumb"
                :code="nextItem.code"
                :alt="`ภาพฉาก ${nextItem.code ?? ''} ${nextItem.title ?? ''}`"
                class="now"
              />
              <p v-if="nextItem" class="note">ยังไม่เริ่มแสดง — ฉากแรกพร้อมส่ง</p>
            </template>

            <button
              v-if="current && nextItem"
              type="button"
              class="bare upnext"
              @click="openQueue(nextItem.stunt_id)"
            >
              <PixelArt
                :preview-url="nextStuntObj?.preview_url"
                :fallback-url="nextFallbackThumb"
                :code="nextItem.code"
                :alt="`ภาพฉากถัดไป ${nextItem.code ?? ''}`"
                class="thumb"
              />
              <span class="grow">
                <span class="meta">{{ nextIndexLabel }}</span>
                <span class="cut">{{ nextItem.title ?? 'ไม่พบฉาก' }}</span>
              </span>
              <span class="chev"><PixelIcon name="right" /></span>
            </button>
            <div v-else-if="current" class="upnext end">
              <span class="endText">จบชุดคิว</span>
            </div>

            <div class="send">
              <button
                type="button"
                :disabled="busy || !canRunLive || !canPrev"
                :aria-describedby="sendBlockedReason ? 'send-reason' : undefined"
                @click="advance('prev')"
              >
                <PixelIcon name="prev" />ส่งคิวก่อน
              </button>
              <button
                type="button"
                class="primary"
                :disabled="busy || !canRunLive || !canNext"
                :aria-describedby="sendBlockedReason ? 'send-reason' : undefined"
                @click="advance('next')"
              >
                ส่งคิวถัดไป<PixelIcon name="next" />
              </button>
            </div>
            <p v-if="sendBlockedReason" id="send-reason" class="note send-reason">{{ sendBlockedReason }}</p>
          </template>
        </section>

        <section class="card mapMini desktop">
          <div class="cardhead">
            <h2>ผังแสตน</h2>
            <button type="button" class="text" @click="openMap()">
              ดูตำแหน่ง<PixelIcon name="right" />
            </button>
          </div>
          <div class="maparea">
            <FieldMiniMap
              v-if="stands.length > 0 && fieldSeatMap"
              :stands="stands"
              :seat-map="fieldSeatMap"
              layer="ready"
              :countable="isCountable"
            />
            <p v-else-if="!showFieldDashboard" class="note">
              {{ fieldState === 'legacy' ? 'โหมดเดิม — ไม่มีผังรอบสนาม' : 'ยังไม่มีข้อมูลผังแสตนสำหรับรอบนี้' }}
            </p>
            <p v-else-if="mapState === 'loading' || mapState === 'idle'" class="note">กำลังโหลดผังแสตน…</p>
            <p v-else class="note">ยังไม่มีข้อมูลผังแสตนสำหรับรอบนี้</p>
          </div>
          <div class="legend">
            <span v-if="isCountable"><i style="background: #9ecdbd"></i>พร้อม</span>
            <span><i style="background: #dce1e8"></i>{{ isCountable ? 'ยังไม่ยืนยัน' : 'ปิดรับ' }}</span>
            <span><i style="background: #eb922b"></i>ขอช่วย</span>
          </div>
        </section>
      </div>

      <!-- right: readiness, help, mobile mini map -->
      <div class="stack deskStats">
        <section class="card stats">
          <div class="cardhead">
            <h2>ความพร้อม</h2>
            <span class="small">คิว {{ ordinalLabel }}</span>
          </div>

          <template v-if="isCountable">
            <div class="between pair">
              <button type="button" class="bare" @click="openUnready">
                <span class="big">{{ readyCount }}</span>
                <span class="base">/ {{ requiredCount }} คน</span>
              </button>
              <span class="pct">{{ readyPctText }}</span>
            </div>
            <div class="bar" role="progressbar" :aria-valuenow="Math.round(readyPct ?? 0)" aria-valuemin="0" aria-valuemax="100" aria-label="ความคืบหน้าการยืนยัน">
              <div :style="{ width: `${Math.max(0, Math.min(100, readyPct ?? 0))}%` }" />
            </div>
            <button type="button" class="bare read full" @click="openUnready">
              <i class="dot" aria-hidden="true" />
              <span>ยังไม่ยืนยัน</span>
              <b>{{ unreadyCount ?? 0 }} คน</b>
              <span class="chev"><PixelIcon name="right" /></span>
            </button>
          </template>
          <template v-else>
            <p class="note mt">{{ countStateText }}</p>
            <button
              v-if="snapshotState === 'error'"
              type="button"
              class="text mt"
              @click="loadFieldSnapshot"
            >
              ลองโหลดใหม่
            </button>
          </template>
        </section>

        <section class="card tickets">
          <div class="cardhead">
            <h2>ขอความช่วยเหลือ</h2>
            <button type="button" class="text" @click="openHelp('all')">
              ดูทั้งหมด<PixelIcon name="right" />
            </button>
          </div>

          <template v-if="!showFieldDashboard">
            <p class="note">
              {{ fieldState === 'legacy' ? 'โหมดเดิม — ไม่มีรายการช่วยเหลือในรอบนี้' : 'ยังไม่มีข้อมูลรายการช่วยเหลือ' }}
            </p>
          </template>
          <template v-else-if="issuesState === 'ready'">
            <div class="counts">
              <button type="button" class="bare amber" @click="openHelp('waiting')">
                <i class="dot" aria-hidden="true" />รอรับ <b>{{ waitingCount }}</b>
              </button>
              <button type="button" class="bare muted" @click="openHelp('claimed')">
                <i class="dot" aria-hidden="true" />กำลังช่วย <b>{{ claimedCount }}</b>
              </button>
            </div>
            <div v-if="topIssues.length === 0" class="empty">ไม่มีเรื่องในกลุ่มนี้</div>
            <div v-else>
              <div v-for="issue in topIssues" :key="issue.case" class="caseRow">
                <button type="button" class="bare grow" @click="openHelpDetail(issue)">
                  <span class="seat">{{ issueSeatLabel(issue) }}</span>
                  <span class="grow">
                    <b>{{ issueStatusLabel(issue) }}</b>
                    <small>{{ issueWaitText(issue) }}</small>
                  </span>
                  <span class="chev"><PixelIcon name="right" /></span>
                </button>
              </div>
            </div>
          </template>
          <template v-else-if="issuesState === 'loading' || issuesState === 'idle'">
            <p class="note">กำลังโหลดรายการช่วยเหลือ…</p>
          </template>
          <template v-else>
            <p class="note">โหลดรายการช่วยเหลือไม่ได้</p>
            <button type="button" class="text" @click="loadFieldIssues">ลองโหลดใหม่</button>
          </template>
        </section>

        <section class="card mapMini onlyMobile">
          <div class="cardhead">
            <h2>ผังแสตน</h2>
            <button type="button" class="text" @click="openMap()">
              ดูตำแหน่ง<PixelIcon name="right" />
            </button>
          </div>
          <div class="maparea">
            <FieldMiniMap
              v-if="stands.length > 0 && fieldSeatMap"
              :stands="stands"
              :seat-map="fieldSeatMap"
              layer="ready"
              :countable="isCountable"
            />
            <p v-else-if="!showFieldDashboard" class="note">
              {{ fieldState === 'legacy' ? 'โหมดเดิม — ไม่มีผังรอบสนาม' : 'ยังไม่มีข้อมูลผังแสตนสำหรับรอบนี้' }}
            </p>
            <p v-else-if="mapState === 'loading' || mapState === 'idle'" class="note">กำลังโหลดผังแสตน…</p>
            <p v-else class="note">ยังไม่มีข้อมูลผังแสตนสำหรับรอบนี้</p>
          </div>
          <div class="legend">
            <span v-if="isCountable"><i style="background: #9ecdbd"></i>พร้อม</span>
            <span><i style="background: #dce1e8"></i>{{ isCountable ? 'ยังไม่ยืนยัน' : 'ปิดรับ' }}</span>
            <span><i style="background: #eb922b"></i>ขอช่วย</span>
          </div>
        </section>
      </div>
    </div>

    <!-- queue picker / preview -->
    <PixelSheet
      :model-value="queueOpen"
      :title="queueDetail ? `${queueDetail.code ?? '—'} ${queueDetail.title ?? ''}` : 'ชุดคิวแสดง'"
      :show-back="!!queueDetail"
      :description="queueDetail ? undefined : `เลือกดูภาพก่อนส่ง · ${effectiveItems.length} รายการ`"
      @update:model-value="onQueueSheetToggle"
      @back="queueDetailId = null"
    >
      <div class="pixel-ref sheet-body">
        <template v-if="queueDetail">
          <PixelArt
            :preview-url="queueDetailStunt?.preview_url"
            :fallback-url="queueDetailIsCurrent ? currentFallbackThumb : nextFallbackThumb"
            :code="queueDetail.code"
            :alt="`ภาพฉาก ${queueDetail.code ?? ''}`"
            class="mb"
          />
          <p class="note">
            <template v-if="queueDetail.queue_number">คิว {{ queueDetail.queue_number }} / {{ effectiveTotal }}</template>
            <template v-else>ไม่อยู่ในลำดับส่ง</template>
            · ด้าน {{ queueDetail.side ?? '—' }}
            <template v-if="!queueDetail.dispatchable"> · {{ skipLabel(queueDetail) }}</template>
          </p>
          <p v-if="queueDetailBlockedReason" class="note">{{ queueDetailBlockedReason }}</p>
          <button
            v-if="queueDetail.dispatchable && !queueDetailIsCurrent"
            type="button"
            class="primary full mt"
            :disabled="!!queueDetailBlockedReason"
            @click="sendQueueDetail"
          >
            ส่งคิว {{ queueDetail.queue_number ?? '' }} ตอนนี้
          </button>
          <button type="button" class="full mt" @click="queueDetailId = null">กลับรายการคิว</button>
        </template>
        <template v-else>
          <p v-if="effectiveItems.length === 0" class="empty">ยังไม่มีฉากในชุดคิว</p>
          <div v-else>
            <button
              v-for="item in effectiveItems"
              :key="`${item.position}-${item.stunt_id}`"
              type="button"
              class="item queue-pick"
              @click="queueDetailId = item.stunt_id"
            >
              <span class="num">{{ String(item.queue_number ?? '–').padStart(2, '0') }}</span>
              <PixelArt
                :preview-url="stuntById.get(item.stunt_id)?.preview_url"
                :code="item.code"
                :alt="`ภาพฉาก ${item.code ?? ''}`"
                class="thumb"
              />
              <span class="grow">
                <b class="cut">{{ item.title ?? 'ไม่พบฉาก' }}</b>
                <small>
                  {{ item.code ?? '—' }} · {{ item.side ? `ด้าน ${item.side}` : 'ไม่ระบุด้าน' }}
                  <template v-if="!item.dispatchable"> · ส่งไม่ได้: {{ skipLabel(item) }}</template>
                  <template v-else-if="item.stunt_id === live?.current_stunt_id"> · กำลังแสดง</template>
                </small>
              </span>
              <span class="chev"><PixelIcon name="right" /></span>
            </button>
          </div>
        </template>
      </div>
    </PixelSheet>

    <!-- round tools: lock + queue reorder -->
    <PixelSheet v-model="toolsOpen" title="ตั้งค่ารอบ">
      <div class="pixel-ref sheet-body">
        <p v-if="fieldLockedMessage" class="notice">{{ fieldLockedMessage }}</p>
        <p class="note">คำสั่งในแผงนี้มีผลกับทั้งแสตนในงานนี้ · ระหว่างรอบเปิดแก้เนื้อหาไม่ได้</p>
        <p v-if="fieldRunError" class="notice" role="alert" style="background: #fdecee; color: #a51d36">
          {{ fieldRunError }}
        </p>
        <p v-if="runMessage" class="notice good" role="status">{{ runMessage }}</p>

        <button
          type="button"
          class="item round-row"
          :disabled="!canConfigureFieldRun"
          @click="toggleRunCollect"
        >
          <PixelIcon name="check" />
          <span class="grow">
            <b>{{ runCollect ? 'ปิดรับการยืนยัน' : 'เปิดรับตั้งแต่คิวถัดไป' }}</b>
            <small>{{ runCollectSubtitle }}</small>
          </span>
          <span class="chev"><PixelIcon name="right" /></span>
        </button>

        <button
          type="button"
          class="item round-row"
          :disabled="!canConfigureFieldRun"
          @click="toggleRunHelp"
        >
          <PixelIcon name="bell" />
          <span class="grow">
            <b>{{ runHelp ? 'ปิดรับเรื่องช่วยเหลือ' : 'เปิดรับเรื่องช่วยเหลือ' }}</b>
            <small>{{ runHelpSubtitle }}</small>
          </span>
          <span class="chev"><PixelIcon name="right" /></span>
        </button>

        <button
          type="button"
          class="item round-row"
          :disabled="lockDisabled"
          :aria-label="live?.viewer_locked ? 'ปลดล็อกหน้าจอผู้ชม' : 'ล็อกหน้าจอผู้ชม'"
          @click="toggleViewerLock"
        >
          <PixelIcon name="live" />
          <span class="grow">
            <b>{{ live?.viewer_locked ? 'ให้เด็กเลือกดูเองได้' : 'บังคับตามคิวสด' }}</b>
            <small>
              {{ live?.viewer_locked ? 'ล็อกอยู่ — ผู้ชมจะตามคิวสดของงานนี้' : 'ปลดล็อกหน้าจอผู้ชม / เมื่อเปิดล็อก ผู้ชมจะถูกพากลับมาที่คิวปัจจุบัน' }}
            </small>
          </span>
          <span class="chev"><PixelIcon name="right" /></span>
        </button>
        <p v-if="lockDisabledReason" class="note">{{ lockDisabledReason }}</p>

        <RouterLink
          v-if="canOpenReadiness"
          :to="{ name: 'event-readiness', params: { eventId: event.id } }"
          class="item round-row"
          @click="toolsOpen = false"
        >
          <PixelIcon name="wifi" />
          <span class="grow">
            <b>ตรวจการเชื่อมต่อ</b>
            <small>ดูเฉพาะสถานะอุปกรณ์</small>
          </span>
          <span class="chev"><PixelIcon name="right" /></span>
        </RouterLink>

        <button
          type="button"
          class="item round-row"
          :disabled="!!runActionBlockedReason"
          @click="toggleFieldRun"
        >
          <PixelIcon name="flag" />
          <span class="grow">
            <b>{{ fieldRun?.state === 'open' ? 'จบรอบสนาม' : 'เริ่มรอบสนาม' }}</b>
            <small>{{ runActionSubtitle }}</small>
          </span>
          <span class="chev"><PixelIcon name="right" /></span>
        </button>
        <p v-if="runBlockedReason && runBlockedReason !== fieldRunError" class="note">{{ runBlockedReason }}</p>

        <section class="tool-section">
          <h2>จัดลำดับคิวแสดง</h2>
          <p class="note">ปรับลำดับได้โดยไม่เปลี่ยนฉากสด</p>
          <ol v-if="queue.length > 0" class="reorder-list">
            <li v-for="(item, index) in queue" :key="item.stunt_id">
              <span class="num">{{ String(index + 1).padStart(2, '0') }}</span>
              <PixelArt
                :preview-url="stuntById.get(item.stunt_id)?.preview_url"
                :code="item.code"
                :alt="`ภาพฉาก ${item.code}`"
                class="thumb"
              />
              <span class="grow"><b>{{ item.code }}</b> {{ item.title }}</span>
              <button
                type="button"
                class="icon compact"
                :aria-label="`เลื่อนฉาก ${item.code} ขึ้นหนึ่งลำดับ`"
                :disabled="!fieldEditable || busy || index === 0"
                @click="moveQueue(item, -1)"
              >
                <PixelIcon name="left" />
              </button>
              <button
                type="button"
                class="icon compact"
                :aria-label="`เลื่อนฉาก ${item.code} ลงหนึ่งลำดับ`"
                :disabled="!fieldEditable || busy || index === queue.length - 1"
                @click="moveQueue(item, 1)"
              >
                <PixelIcon name="right" />
              </button>
              <button
                type="button"
                class="icon compact"
                :aria-label="`นำฉาก ${item.code} ออกจากคิว`"
                :disabled="!fieldEditable || busy"
                @click="removeQueueItem(item)"
              >
                <PixelIcon name="x" />
              </button>
            </li>
          </ol>
          <p v-else class="empty">ยังไม่มีฉากในคิว</p>

          <div class="insert-row">
            <PixelArt
              v-if="insertId !== null"
              :preview-url="stuntById.get(insertId)?.preview_url"
              :code="stuntById.get(insertId)?.code"
              class="thumb"
            />
            <div class="grow">
              <label class="small" for="live-insert-scene">เพิ่มฉากเข้าคิว</label>
              <select id="live-insert-scene" v-model.number="insertId" :disabled="!fieldEditable">
                <option :value="null" disabled>เลือกฉาก…</option>
                <option v-for="s in insertCandidates" :key="s.id" :value="s.id">{{ s.code }} {{ s.title }}</option>
              </select>
            </div>
            <button
              type="button"
              :disabled="!fieldEditable || busy || insertId === null"
              @click="insert"
            >
              <PixelIcon name="plus" />เพิ่มเข้าท้ายคิว
            </button>
          </div>
        </section>

        <RouterLink
          v-if="canOpenSettings"
          :to="{ name: 'event-settings', params: { eventId: event.id } }"
          class="item"
          @click="toolsOpen = false"
        >
          <PixelIcon name="sliders" />
          <span class="grow"><b>ไปตั้งค่ารอบและงาน</b><small>เริ่ม/จบรอบ · การยืนยัน · ความปลอดภัยผู้ชม</small></span>
          <span class="chev"><PixelIcon name="right" /></span>
        </RouterLink>
      </div>
    </PixelSheet>

    <!-- help list / detail -->
    <PixelSheet
      :model-value="helpOpen"
      :title="helpDetail ? `ที่นั่ง ${issueSeatLabel(helpDetail)}` : helpFilter === 'waiting' ? 'รอรับเรื่อง' : helpFilter === 'claimed' ? 'กำลังช่วย' : 'เรื่องที่เปิดอยู่'"
      :show-back="!!helpDetail"
      @update:model-value="onHelpSheetToggle"
      @back="helpDetailId = null"
    >
      <div class="pixel-ref sheet-body">
        <template v-if="helpDetail">
          <h2>{{ issueStatusLabel(helpDetail) }}</h2>
          <p class="note">
            <template v-if="helpDetail.opened_at">
              เปิดเมื่อ {{ new Date(helpDetail.opened_at).toLocaleTimeString('th-TH', { hour: '2-digit', minute: '2-digit' }) }}
              · {{ issueWaitText(helpDetail) }}
            </template>
            <template v-else>{{ issueWaitText(helpDetail) }}</template>
          </p>
          <p v-if="helpDetail.category" class="note">เหตุผล: {{ CATEGORY_LABEL[helpDetail.category] ?? helpDetail.category }}</p>
          <p v-if="helpDetail.assignee_name" class="note">ผู้รับ: {{ helpDetail.assignee_name }}</p>
          <p v-if="!helpDetail.category && !helpDetail.assignee_name" class="note">
            ข้อมูลรายละเอียดถูกจำกัดตามสิทธิ์ผู้ควบคุมคิว — แสดงเฉพาะตำแหน่งและสถานะ
          </p>
        </template>
        <template v-else>
          <div class="tabs" role="tablist" aria-label="กรองเรื่องช่วยเหลือ">
            <button type="button" role="tab" :aria-selected="helpFilter === 'waiting'" :class="{ selected: helpFilter === 'waiting' }" @click="helpFilter = 'waiting'">
              รอรับ <span>{{ waitingCount }}</span>
            </button>
            <button type="button" role="tab" :aria-selected="helpFilter === 'claimed'" :class="{ selected: helpFilter === 'claimed' }" @click="helpFilter = 'claimed'">
              กำลังช่วย <span>{{ claimedCount }}</span>
            </button>
            <button type="button" role="tab" :aria-selected="helpFilter === 'all'" :class="{ selected: helpFilter === 'all' }" @click="helpFilter = 'all'">
              ทั้งหมด <span>{{ activeIssues.length }}</span>
            </button>
          </div>
          <p v-if="helpList.length === 0" class="empty">ไม่มีเรื่องในกลุ่มนี้</p>
          <div v-for="issue in helpList" :key="issue.case" class="caseRow">
            <button type="button" class="bare grow" @click="helpDetailId = issue.case">
              <span class="seat">{{ issueSeatLabel(issue) }}</span>
              <span class="grow">
                <b>{{ issueStatusLabel(issue) }}</b>
                <small>{{ issueWaitText(issue) }}</small>
              </span>
              <span class="chev"><PixelIcon name="right" /></span>
            </button>
          </div>
        </template>
      </div>
    </PixelSheet>

    <!-- unready seat list -->
    <PixelSheet v-model="unreadyOpen" title="ยังไม่ยืนยัน">
      <div class="pixel-ref sheet-body">
        <p class="note">แตะที่นั่งเพื่อดูตำแหน่งบนผัง</p>
        <p v-if="mapState === 'loading' || mapState === 'idle'" class="note">กำลังโหลดรายชื่อที่นั่ง…</p>
        <p v-else-if="mapState === 'error'" class="note">โหลดรายชื่อที่นั่งไม่สำเร็จ</p>
        <div v-else-if="unreadySeats.length === 0" class="empty">ไม่มีที่นั่งที่ยังไม่ยืนยัน</div>
        <div v-else class="fieldgrid">
          <button
            v-for="seat in unreadySeats"
            :key="`${seat.stand_id}-${seat.row}-${seat.col}`"
            type="button"
            @click="openSeatFromUnready(seat)"
          >
            {{ seat.code }}
          </button>
        </div>
      </div>
    </PixelSheet>

    <!-- full/stand map sheet -->
    <FieldMapSheet
      v-model="mapOpen"
      :stands="stands"
      :seat-map="fieldSeatMap"
      :readiness="readiness"
      :issues="fieldIssues"
      :selected="mapSelected"
      :countable="isCountable"
      @seat-click="(seat) => (mapSelected = { standId: seat.standId, row: seat.row, col: seat.col })"
    />

    <Transition name="toast">
      <div v-if="toast" class="pixel-toast" role="status">{{ toast }}</div>
    </Transition>
  </div>
</template>

<style scoped>
.desk-page :deep(.px-art-btn) {
  display: block;
  width: 100%;
  padding: 0;
  border: 0;
  background: none;
}
.sheet-body {
  padding: 6px 0 18px;
}
.sheet-body a.item {
  color: inherit;
  text-decoration: none;
}
.sheet-body .round-row {
  min-height: 60px;
}
.sheet-body .round-row small {
  line-height: 1.4;
}
.sheet-body .queue-pick {
  gap: 10px;
}
.sheet-body .queue-pick .thumb {
  width: 78px;
}
.sheet-body .queue-pick small {
  display: block;
}
.tool-section {
  border-top: 1px solid var(--line);
  padding: 14px 0;
}
.tool-section h2 {
  margin-bottom: 4px;
}
.reorder-list {
  list-style: none;
  padding: 0;
  margin: 10px 0;
}
.reorder-list li {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 8px;
  padding: 8px 0;
  border-top: 1px solid var(--line);
  min-height: 56px;
}
.reorder-list .grow {
  min-width: 100px;
}
.reorder-list li:first-child {
  border-top: 0;
}
.reorder-list .thumb {
  width: 54px;
}
.reorder-list .icon.compact {
  width: 48px;
  min-width: 48px;
  min-height: 48px;
  padding: 0;
  border: 1px solid var(--line);
  background: white;
}
.reorder-list .icon.compact svg {
  width: 16px;
  height: 16px;
}
.insert-row {
  display: flex;
  align-items: flex-end;
  gap: 8px;
  border-top: 1px solid var(--line);
  padding-top: 14px;
  flex-wrap: wrap;
}
.insert-row .grow {
  min-width: 140px;
}
.insert-row .thumb {
  width: 64px;
}
.insert-row label {
  display: block;
  margin-bottom: 4px;
}
.send-reason {
  margin-bottom: 0;
}
.upnext.end {
  justify-content: center;
  min-height: 40px;
  margin: 9px 0 12px;
  border: 0;
}
.upnext .endText {
  color: var(--muted);
  font-size: 14px;
}
.toast-enter-active,
.toast-leave-active {
  transition: opacity 0.2s;
}
.toast-enter-from,
.toast-leave-to {
  opacity: 0;
}
</style>
