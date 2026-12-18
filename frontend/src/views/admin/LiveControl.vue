<script setup lang="ts">
/**
 * 📡 คุมคิวสด (staff) — แยกโหมดชัดเจนเพื่อความปลอดภัยหน้างานจริง
 *
 * - โหมด "ควบคุมสด": กด ก่อนหน้า / ถัดไป / ปุ่ม "แสดง" ที่ฉากต้องการ (คลิกแถวไม่เผลอข้ามฉาก!)
 *   + แสดงภาพตัวอย่าง (Thumbnail) ทั้งฉากปัจจุบันและฉากถัดไป
 * - โหมด "จัดลำดับคิว": เรียงลำดับ ▲▼ / นำออกจากคิว / เพิ่มฉากเข้าท้ายคิว
 */
import { computed, onMounted, onUnmounted, ref, watch } from 'vue'
import StuntThumb from '@/components/StuntThumb.vue'
import AppButton from '@/components/ui/AppButton.vue'
import AppCard from '@/components/ui/AppCard.vue'
import AppTabs from '@/components/ui/AppTabs.vue'
import IconButton from '@/components/ui/IconButton.vue'
import type { AppTabOption } from '@/components/ui/types'
import FieldSeatMap from '@/components/field/FieldSeatMap.vue'
import type { FieldMapLayer } from '@/components/field/FieldSeatMap.vue'
import { useEventContext } from '@/composables/eventContext'
import { useFieldGuard } from '@/composables/useFieldGuard'
import { alphaLabel } from '@/lib/geometry'
import { errorMessage, naturalSortBy } from '@/lib/format'
import * as fieldService from '@/services/field'
import type { StaffIssue } from '@/services/field'
import * as liveService from '@/services/live'
import * as queueService from '@/services/queue'
import * as readinessService from '@/services/readiness'
import * as standsService from '@/services/stands'
import * as stuntsService from '@/services/stunts'
import type {
  DispatchSkipReason, EffectiveQueue, EffectiveQueueItem, FieldSeatMap as FieldSeatMapData,
  FieldSnapshot, LiveAdminState, LiveQueueItem, StandOut, StuntOut,
} from '@/types/domain'
import type { EventReadiness } from '@/types/presence'

const ctx = useEventContext()
const event = ctx?.event
const fieldGuard = useFieldGuard(() => event?.value?.id)
const fieldEditable = fieldGuard.editable
const legacyOnly = fieldGuard.legacyOnly
const fieldLockedMessage = fieldGuard.lockedMessage
const fieldState = fieldGuard.state
const liveControlMessage = computed(() =>
  !legacyOnly.value && fieldState.value === 'closed'
    ? 'งานนำร่อง: รอบสนามปิดแล้ว — ยังใช้คุมคิวสดแบบเดิมไม่ได้จนกว่าจะเปิดขั้นถัดไป'
    : '',
)

// แถบยอด + รายการร่วมจะแสดงเฉพาะเมื่องานนี้เปิดโหมดสนามจริง (ไม่ใช่ legacy)
const showFieldDashboard = computed(() =>
  !legacyOnly.value && (fieldState.value === 'open' || fieldState.value === 'closed'),
)
const roundBadge = computed(() => {
  if (fieldState.value === 'open') return { label: 'รอบเปิด', cls: 'bg-ok-tint text-ok-strong' }
  if (fieldState.value === 'closed') return { label: 'ปิดรอบ', cls: 'bg-canvas text-ink-2' }
  if (fieldState.value === 'unknown') return { label: 'ไม่ทราบสถานะ', cls: 'bg-warn-soft text-warn' }
  return null
})
const requiredCount = computed(() => fieldSnapshot.value?.required ?? null)
const readyCount = computed(() => fieldSnapshot.value?.ready ?? null)
const unreadyCount = computed(() => fieldSnapshot.value?.unready ?? null)
const readyPct = computed(() => {
  const r = readyCount.value
  const d = requiredCount.value
  if (r === null || d === null || d === 0) return null
  return Math.round((100 * r) / d)
})
const waitingCount = computed(() => fieldIssues.value.filter((i) => i.status === 'waiting').length)
const claimedCount = computed(() => fieldIssues.value.filter((i) => i.status === 'claimed').length)
const topIssues = computed(() =>
  fieldIssues.value
    .filter((i) => i.status === 'waiting' || i.status === 'claimed')
    .slice(0, 3),
)

function issueSeatLabel(seat: StaffIssue['seat']): string {
  if (!seat) return 'ไม่ระบุที่นั่ง'
  return `${alphaLabel(seat.row)}${seat.col + 1}`
}

function issueWaitText(issue: StaffIssue): string {
  if (issue.status !== 'waiting' || !issue.opened_at) return ''
  const ms = Date.now() - new Date(issue.opened_at).getTime()
  if (ms < 0) return ''
  return `รอ ${Math.floor(ms / 60000)} นาที`
}

const mode = ref<'live' | 'queue'>('live')
const tabs: AppTabOption[] = [
  { key: 'live', label: 'ควบคุมสด' },
  { key: 'queue', label: 'จัดลำดับคิว' },
]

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

// ── แถบยอด + รายการร่วม + ผัง (field) — conductor อ่านอย่างเดียว (B4-1/2) ──
const fieldSnapshot = ref<FieldSnapshot | null>(null)
const fieldIssues = ref<StaffIssue[]>([])
const stands = ref<StandOut[]>([])
const fieldSeatMap = ref<FieldSeatMapData | null>(null)
const readiness = ref<EventReadiness | null>(null)
const mapLayer = ref<FieldMapLayer>('ready')
const MAP_LAYER_OPTIONS: Array<{ key: FieldMapLayer; label: string }> = [
  { key: 'ready', label: 'ความพร้อม' },
  { key: 'connection', label: 'เชื่อมต่อ' },
  { key: 'issues', label: 'ขอช่วย' },
]
let unsubscribeField: (() => void) | undefined

const SKIP_LABELS: Record<DispatchSkipReason, string> = {
  draft: 'ร่าง',
  unpublished: 'ยังไม่เผยแพร่',
  deleted: 'ถูกลบ',
  stand_missing: 'แสตนไม่พร้อม',
  unavailable: 'ไม่พบฉาก',
}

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
const currentOutsideQueue = computed(() =>
  currentPos.value === null
  && effective.value?.current_stunt_id !== null
  && effective.value?.current_stunt_id !== undefined,
)
const skippedCount = computed(() => effectiveItems.value.filter((item) => !item.dispatchable).length)
const effectiveByPosition = computed(() =>
  new Map(effectiveItems.value.map((item) => [item.position, item])),
)
function rawSkip(item: LiveQueueItem): EffectiveQueueItem | null {
  return effectiveByPosition.value.get(item.position) ?? null
}
function skipLabel(item: EffectiveQueueItem): string {
  return item.skip_reason ? SKIP_LABELS[item.skip_reason] : ''
}
function liveBlockMessage(): string {
  return liveControlMessage.value || fieldLockedMessage.value || 'ยังคุมคิวสดไม่ได้ในขณะนี้'
}

function showToast(text: string): void {
  toast.value = text
  if (toastTimer) window.clearTimeout(toastTimer)
  toastTimer = window.setTimeout(() => {
    toast.value = ''
  }, 3000)
}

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
    // poll เงียบ ๆ — หลุดแล้วรอบหน้าลองใหม่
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

async function advance(action: 'next' | 'prev' | 'goto', stuntId?: number): Promise<void> {
  if (!event?.value) return
  if (!canRunLive.value) {
    error.value = liveBlockMessage()
    return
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
  } catch (e) {
    await handleConflict(e)
  } finally {
    busy.value = false
  }
}

async function toggleViewerLock(): Promise<void> {
  if (!event?.value || !live.value || busy.value) return
  if (!legacyOnly.value) {
    error.value = liveBlockMessage()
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

function showScene(item: { stunt_id: number }): void {
  if (item.stunt_id === live.value?.current_stunt_id) return
  void advance('goto', item.stunt_id)
}

// ── จัดคิว (เรียง/แทรก/ลบ) ────────────────────────────────────────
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

// ── พรีวิวฉาก (ให้ความสำคัญกับ preview_url ภาพพิกเซลจริงก่อน แล้วค่อย fallback รูปอ้างอิง) ──
const stuntById = computed(() => new Map(stunts.value.map((s) => [s.id, s])))
const insertStunt = computed(() => (insertId.value !== null ? stuntById.value.get(insertId.value) ?? null : null))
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
      // thumbnail เป็นของเสริม — โหลดไม่ได้ไม่ควรทำหน้าเด้ง
    })
}

watch(current, (item) => {
  syncFallbackThumb(
    item,
    currentFallbackThumb,
    () => currentThumbSeq,
    () => {
      currentThumbSeq += 1
      return currentThumbSeq
    },
  )
})

watch(nextItem, (item) => {
  syncFallbackThumb(
    item,
    nextFallbackThumb,
    () => nextThumbSeq,
    () => {
      nextThumbSeq += 1
      return nextThumbSeq
    },
  )
})

async function loadFieldSnapshot(): Promise<void> {
  if (!event?.value) return
  try {
    const snap = await fieldService.fetchFieldSnapshot(event.value.id)
    if (snap.event_id === event.value.id) fieldSnapshot.value = snap
  } catch {
    /* conductor ที่ไม่มี grant field.read → dashboard ซ่อนเอง */
  }
}

async function loadFieldIssues(): Promise<void> {
  if (!event?.value) return
  try {
    const result = await fieldService.listFieldIssues(event.value.id, {})
    fieldIssues.value = result.items
  } catch {
    /* ignore — รายการเป็นส่วนเสริมของยอด */
  }
}

async function loadFieldMap(): Promise<void> {
  if (!event?.value) return
  const id = event.value.id
  try {
    const [s, m] = await Promise.all([
      standsService.listStands(id),
      fieldService.fetchFieldMap(id),
    ])
    stands.value = s
    if (m.event_id === id) fieldSeatMap.value = m
  } catch {
    /* ignore — ผังเป็นส่วนเสริมของยอด */
  }
}

async function loadReadiness(): Promise<void> {
  if (!event?.value) return
  try {
    const r = await readinessService.fetchReadiness(event.value.id, null)
    readiness.value = r.data
  } catch {
    /* ignore — ชั้น "เชื่อมต่อ" โหลดไม่ขึ้นก็ยังดูชั้นอื่นได้ */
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
          if (p.event_id === id) fieldSnapshot.value = p
        },
        onReadySummary: (p) => {
          if (p.event_id === id) fieldSnapshot.value = p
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
  }
}, { immediate: true })

// ชั้น "เชื่อมต่อ" โหลด e/readiness เฉพาะเมื่อเปิดดู (ไม่โหลดตั้งแต่ต้น)
watch(mapLayer, (layer) => {
  if (layer === 'connection' && !readiness.value) void loadReadiness()
})

onMounted(async () => {
  await load()
  pollTimer = window.setInterval(() => void refreshState(), 8000)
})

onUnmounted(() => {
  if (pollTimer) window.clearInterval(pollTimer)
  if (toastTimer) window.clearTimeout(toastTimer)
  if (unsubscribeField) {
    unsubscribeField()
    unsubscribeField = undefined
  }
})
</script>

<template>
  <div v-if="event" class="space-y-4">
    <p v-if="error" class="rounded-control border border-danger/30 bg-danger-soft px-3 py-2 text-caption text-danger">
      {{ error }}
    </p>
    <p
      v-if="fieldLockedMessage"
      role="status"
      class="rounded-control border px-3 py-2 text-caption"
      :class="fieldEditable ? 'border-warn/30 bg-warn-soft text-warn' : 'border-danger/30 bg-danger-soft text-danger'"
    >
      {{ fieldLockedMessage }}
    </p>
    <p v-if="liveControlMessage" role="status" class="rounded-control border border-warn/30 bg-warn-soft px-3 py-2 text-caption text-warn">
      {{ liveControlMessage }}
    </p>

    <!-- Toast ลอย (auto-dismiss) -->
    <Transition name="toast">
      <div
        v-if="toast"
        role="status"
        class="pointer-events-none fixed inset-x-0 bottom-24 z-50 flex justify-center px-4 lg:bottom-8"
      >
        <div
          class="pointer-events-auto flex max-w-sm items-center gap-2 rounded-control border border-ok-line bg-surface px-4 py-2.5 text-sm font-semibold text-ink-1 shadow-sheet"
        >
          <i class="bi bi-check-circle-fill text-ok-strong" aria-hidden="true" />
          <span class="min-w-0">{{ toast }}</span>
        </div>
      </div>
    </Transition>

    <div class="flex flex-wrap items-center gap-3">
      <h2 class="font-display text-title-l font-bold text-ink-1">คุมคิวสด</h2>
      <span
        v-if="roundBadge"
        class="inline-flex shrink-0 items-center gap-1.5 rounded-full px-2.5 py-1 text-[13px] font-semibold"
        :class="roundBadge.cls"
      >
        <span class="h-1.5 w-1.5 rounded-full bg-current" aria-hidden="true" />
        {{ roundBadge.label }}
      </span>
    </div>
    <p class="text-caption text-ink-2">
      {{ mode === 'live' ? 'โหมดควบคุมสด — กดปุ่ม “แสดง” หรือ “ถัดไป” เพื่อเปลี่ยนฉากให้ผู้ชม' : 'โหมดจัดลำดับคิว — ปรับลำดับได้ปลอดภัยโดยไม่เปลี่ยนฉากสด' }}
    </p>

    <AppTabs :tabs="tabs" :model-value="mode" @update:model-value="(k) => (mode = k === 'queue' ? 'queue' : 'live')" />

    <div v-if="loading" class="h-44 rounded-card border border-line bg-surface skeleton-shimmer" />

    <!-- โหมด 1: ควบคุมสด -->
    <template v-else-if="mode === 'live'">
      <div class="grid gap-4" :class="showFieldDashboard ? 'xl:grid-cols-[minmax(0,55fr)_minmax(0,45fr)]' : 'xl:grid-cols-1'">
        <div class="space-y-4">
      <AppCard :padded="true">
        <div v-if="live" class="mb-3 flex flex-wrap items-center gap-2">
          <AppButton
            variant="secondary"
            :disabled="busy || !legacyOnly || (!live.viewer_locked && (!live.is_active || currentIndex === null))"
            @click="toggleViewerLock"
          >
            <i :class="live.viewer_locked ? 'bi bi-unlock' : 'bi bi-lock'" aria-hidden="true" />
            {{ live.viewer_locked ? 'ปลดล็อกหน้าจอผู้ชม' : 'ล็อกหน้าจอผู้ชม' }}
          </AppButton>
          <span class="text-caption text-ink-2">
            {{ live.viewer_locked ? 'ล็อกอยู่ ผู้ชมจะตามคิวสดของงานนี้' : 'เมื่อเปิดล็อก ผู้ชมจะถูกพากลับมาที่คิวปัจจุบัน' }}
          </span>
        </div>
        <p v-if="effectiveItems.length === 0" class="rounded-control bg-warn-soft p-3 text-caption text-warn">
          คิวยังว่าง — สลับไปแท็บ “จัดลำดับคิว” เพื่อเพิ่มฉาก แล้วเผยแพร่งานก่อนคุมคิวสด
        </p>
        <template v-else>
          <p v-if="effectiveTotal === 0" class="mb-3 rounded-control bg-warn-soft p-3 text-caption text-warn">
            ยังไม่มีฉากในคิวที่ส่งได้ — ตรวจรายการข้าม {{ skippedCount }} รายการด้านล่าง
          </p>
          <p v-if="currentOutsideQueue" class="mb-3 rounded-control border border-warn/30 bg-warn-soft p-3 text-caption text-warn">
            ฉากที่กำลังแสดงอยู่ไม่อยู่ในชุดคิวที่ส่งได้
          </p>
          <p v-if="skippedCount" class="mb-3 rounded-control border border-warn/30 bg-warn-soft p-3 text-caption text-warn">
            มีรายการในคิวที่ยังส่งไม่ได้ {{ skippedCount }} รายการ
          </p>
          <!-- ฉากปัจจุบัน + ฉากถัดไป (มีภาพ Preview ทั้งคู่) -->
          <div class="grid gap-3 md:grid-cols-2">
            <!-- กำลังแสดง -->
            <div class="flex gap-3 rounded-control bg-canvas p-3">
              <StuntThumb
                :code="current ? (current.code ?? '—') : '—'"
                :preview-url="currentStunt?.preview_url"
                :fallback-url="currentFallbackThumb"
                class="h-20 w-28 shrink-0 text-lg"
              />
              <div class="min-w-0 flex-1">
                <div class="flex flex-wrap items-center gap-1.5">
                  <span
                    class="inline-flex shrink-0 items-center gap-1.5 rounded-full px-2 py-0.5 text-[11px] font-semibold"
                    :class="live?.is_active ? 'bg-ok-tint text-ok-strong' : 'bg-surface text-ink-3'"
                  >
                    <span v-if="live?.is_active" class="h-1.5 w-1.5 rounded-full bg-ok-bright animate-pulse" aria-hidden="true" />
                    {{ live?.is_active ? 'กำลังแสดงสด' : 'ยังไม่เริ่ม' }}
                  </span>
                  <span
                    v-if="current"
                    class="shrink-0 rounded-full px-2 py-0.5 text-[10px] font-bold"
                    :class="current.side === 'A' ? 'bg-brand-tint text-brand' : 'bg-surface text-ink-2'"
                  >
                    ด้าน {{ current.side }}
                  </span>
                </div>
                <div data-testid="now-playing-title" class="mt-1 truncate font-display text-title-m font-bold text-ink-1">
                  {{ current ? `${current.code ?? '—'} ${current.title ?? ''}` : '— ยังไม่เลือกฉาก —' }}
                </div>
                <div v-if="current && currentPos" class="mt-0.5 text-caption text-ink-2">
                  ฉากที่ {{ currentPos }} จาก {{ effectiveTotal }}
                </div>
              </div>
            </div>

            <!-- ฉากถัดไป -->
            <div class="flex gap-3 rounded-control bg-canvas p-3">
              <StuntThumb
                :code="nextItem ? (nextItem.code ?? '—') : 'จบ'"
                :preview-url="nextStuntObj?.preview_url"
                :fallback-url="nextFallbackThumb"
                :muted="!nextItem"
                class="h-20 w-28 shrink-0 text-lg"
              />
              <div class="min-w-0 flex-1">
                <div class="flex flex-wrap items-center gap-1.5">
                  <span class="rounded-full bg-surface px-2 py-0.5 text-[11px] font-semibold text-ink-2">
                    ถัดไปในคิว
                  </span>
                  <span
                    v-if="nextItem"
                    class="shrink-0 rounded-full px-2 py-0.5 text-[10px] font-bold"
                    :class="nextItem.side === 'A' ? 'bg-brand-tint text-brand' : 'bg-surface text-ink-2'"
                  >
                    ด้าน {{ nextItem.side }}
                  </span>
                </div>
                <div class="mt-1 truncate font-display text-base font-bold text-ink-1">
                  {{ nextItem ? `${nextItem.code ?? '—'} ${nextItem.title ?? ''}` : '— สิ้นสุดคิว —' }}
                </div>
                <div class="mt-0.5 text-caption text-ink-3">
                  {{ nextItem ? 'กด “ถัดไป” เพื่อส่งฉากนี้ขึ้นจอผู้ชม' : 'ไม่มีฉากถัดไปต่อจากนี้' }}
                </div>
              </div>
            </div>
          </div>

          <!-- ส่งคิวก่อน / ส่งคิวถัดไป (38/62, สูง 54px) -->
          <div class="mt-3 grid grid-cols-[38fr_62fr] gap-2">
            <AppButton size="lg" variant="secondary" class="!h-[54px]" :disabled="busy || !canRunLive || !canPrev" @click="advance('prev')">
              <i class="bi bi-caret-left-fill" aria-hidden="true" /> ส่งคิวก่อน
            </AppButton>
            <AppButton size="lg" class="!h-[54px]" :disabled="busy || !canRunLive || !canNext" @click="advance('next')">
              ส่งคิวถัดไป <i class="bi bi-caret-right-fill" aria-hidden="true" />
            </AppButton>
          </div>

          <p v-if="!live?.viewer_locked" class="mt-2 text-[11px] text-ink-3">
            ผู้ชมที่เปิดหน้าโฟกัสจะเลื่อนตามอัตโนมัติ (SSE) · ถ้าผู้ชมปิด “ตามคิวสด” ไว้ เขาจะยังเลื่อนเองได้
          </p>
        </template>
      </AppCard>

      <!-- รายการคิวแบบปลอดภัย: คลิกทั้งแถวไม่สลับฉาก ต้องกดปุ่ม "แสดง" เท่านั้น -->
      <AppCard v-if="effectiveItems.length > 0" :padded="true">
        <div class="mb-2 flex items-center justify-between gap-2">
          <h3 class="font-display text-title-m font-bold">รายการคิวที่ส่งได้ ({{ effectiveTotal }} ฉาก)</h3>
          <span class="text-caption text-ink-3">กด “แสดง” เพื่อข้ามไปฉากนั้น</span>
        </div>
        <ol class="divide-y divide-line">
          <li
            v-for="item in effectiveItems"
            :key="`${item.position}-${item.stunt_id}`"
            class="flex items-center gap-2.5 py-2.5 first:pt-0 last:pb-0"
            :class="item.stunt_id === effective?.current_stunt_id ? 'bg-brand-tint/50 -mx-2 px-2 rounded-control' : ''"
          >
            <span class="w-6 shrink-0 text-center font-mono text-xs text-ink-3">
              {{ item.queue_number ? String(item.queue_number).padStart(2, '0') : '—' }}
            </span>
            <StuntThumb
              :code="item.code ?? '—'"
              :preview-url="stuntById.get(item.stunt_id)?.preview_url"
              :muted="!item.dispatchable"
              class="h-10 w-16 shrink-0 text-xs"
            />
            <span
              v-if="item.side"
              class="shrink-0 rounded-full px-2 py-0.5 text-[10px] font-bold"
              :class="item.side === 'A' ? 'bg-brand-tint text-brand' : 'bg-canvas text-ink-2'"
            >
              {{ item.side }}
            </span>
            <span class="min-w-0 flex-1 truncate text-sm text-ink-1">
              <span class="font-semibold">{{ item.code ?? 'ไม่พบฉาก' }}</span>
              {{ item.title ?? skipLabel(item) }}
            </span>
            <span
              v-if="!item.dispatchable"
              class="shrink-0 rounded-full border border-warn/30 bg-warn-soft px-2 py-0.5 text-[10px] font-bold text-warn"
            >
              ข้าม · {{ skipLabel(item) }}
            </span>
            <span
              v-else-if="item.stunt_id === effective?.current_stunt_id"
              class="shrink-0 rounded-full bg-brand px-2.5 py-1 text-[11px] font-bold text-white"
            >
              กำลังแสดง
            </span>
            <AppButton
              v-else
              size="sm"
              variant="secondary"
              :disabled="busy || !canRunLive"
              @click="showScene(item)"
            >
              แสดง
            </AppButton>
          </li>
        </ol>
      </AppCard>

      <!-- ผังแสตน 3 ชั้น (conductor · ตรง preview "plan") -->
      <AppCard v-if="showFieldDashboard" :padded="true">
        <div class="flex flex-wrap items-center justify-between gap-2">
          <h3 class="font-display text-title-m font-bold text-ink-1">ผังแสตน</h3>
          <div class="flex flex-wrap gap-1" role="group" aria-label="เลือกชั้นข้อมูลผัง">
            <button
              v-for="opt in MAP_LAYER_OPTIONS"
              :key="opt.key"
              type="button"
              class="rounded-full px-3 py-1.5 text-sm font-semibold transition-colors"
              :class="mapLayer === opt.key ? 'bg-brand-tint text-brand' : 'bg-canvas text-ink-2 hover:text-ink-1'"
              :aria-pressed="mapLayer === opt.key"
              @click="mapLayer = opt.key"
            >
              {{ opt.label }}
            </button>
          </div>
        </div>
        <div v-if="stands.length > 0" class="mt-3 space-y-4">
          <FieldSeatMap
            v-for="stand in stands"
            :key="stand.id"
            :stand="stand"
            :seat-map="fieldSeatMap"
            :readiness="readiness"
            :layer="mapLayer"
          />
        </div>
        <p v-else class="mt-3 text-caption text-ink-3">ยังไม่มีแสตน</p>
      </AppCard>
        </div>

        <!-- แถบยอด + รายการร่วม (conductor อ่านอย่างเดียว · ตรง preview desk) -->
        <div v-if="showFieldDashboard" class="space-y-4">
          <AppCard :padded="true">
            <div class="flex items-center justify-between gap-2">
              <h3 class="font-display text-title-m font-bold text-ink-1">ความพร้อม</h3>
              <span class="text-caption text-ink-3">
                คิว {{ fieldSnapshot?.ordinal != null ? fieldSnapshot.ordinal : '—' }}
              </span>
            </div>
            <div
              v-if="requiredCount === null"
              class="mt-3 rounded-control bg-canvas px-3 py-2 text-center text-caption text-ink-3"
            >
              {{ fieldSnapshot?.collect === false ? 'ปิดรับยืนยัน' : 'ยังไม่มีข้อมูลการยืนยัน' }}
            </div>
            <template v-else>
              <div class="mt-2 flex items-baseline gap-2">
                <span class="text-number font-bold tabular-nums text-ink-1">{{ readyCount }}</span>
                <span class="text-caption text-ink-2">/ {{ requiredCount }} คน</span>
                <span v-if="readyPct !== null" class="ml-auto font-semibold tabular-nums text-ok-strong">{{ readyPct }}%</span>
              </div>
              <div class="mt-2 h-2 w-full rounded-full bg-canvas">
                <div class="h-full rounded-full bg-ok-bright" :style="{ width: `${readyPct ?? 0}%` }" />
              </div>
              <div class="mt-2 flex items-center justify-between">
                <span class="text-caption text-ink-2">ยังไม่ยืนยัน</span>
                <span class="font-bold tabular-nums text-ink-1">{{ unreadyCount }} คน</span>
              </div>
            </template>
          </AppCard>

          <AppCard :padded="true">
            <div class="flex items-center justify-between gap-2">
              <h3 class="font-display text-title-m font-bold text-ink-1">ขอความช่วยเหลือ</h3>
            </div>
            <div class="mt-2 flex items-center gap-4 text-sm">
              <span class="inline-flex items-center gap-1.5 font-semibold text-ink-1">
                <span class="h-1.5 w-1.5 rounded-full bg-warn" aria-hidden="true" />
                รอรับ <span class="tabular-nums">{{ waitingCount }}</span>
              </span>
              <span class="inline-flex items-center gap-1.5 text-ink-2">
                <span class="h-1.5 w-1.5 rounded-full bg-ink-3" aria-hidden="true" />
                กำลังช่วย <span class="tabular-nums">{{ claimedCount }}</span>
              </span>
            </div>
            <div v-if="topIssues.length === 0" class="mt-3 text-caption text-ink-3">
              ไม่มีเรื่องช่วยเหลือ
            </div>
            <div v-else class="mt-2 divide-y divide-line">
              <div
                v-for="issue in topIssues"
                :key="issue.case"
                class="flex items-center gap-3 py-2 first:pt-0 last:pb-0"
              >
                <span
                  class="grid h-11 min-w-[3rem] shrink-0 place-items-center rounded-control bg-canvas px-2 text-sm font-bold tabular-nums text-ink-1"
                >
                  {{ issueSeatLabel(issue.seat) }}
                </span>
                <span class="min-w-0 flex-1">
                  <span class="block text-sm font-semibold text-ink-1">
                    {{ issue.status === 'waiting' ? 'รอรับ' : 'กำลังช่วย' }}
                  </span>
                  <span v-if="issue.status === 'waiting'" class="block text-caption text-ink-3">
                    {{ issueWaitText(issue) }}
                  </span>
                </span>
              </div>
            </div>
          </AppCard>
        </div>
      </div>
    </template>

    <!-- โหมด 2: จัดลำดับคิว (แก้ไขลำดับโดยไม่เสี่ยงสลับฉากสด) -->
    <AppCard v-else :padded="true">
      <h3 class="font-display text-title-m font-bold mb-1">จัดลำดับคิวแสดง</h3>
      <p class="text-caption text-ink-2 mb-3">
        ปรับลำดับขึ้น/ลงหรือเพิ่ม-ลดฉากในคิวได้อย่างปลอดภัยโดยไม่เปลี่ยนฉากที่กำลังแสดงสด
      </p>

      <ol v-if="queue.length > 0" class="divide-y divide-line">
        <li
          v-for="(item, i) in queue"
          :key="item.stunt_id"
          class="flex items-center gap-1.5 py-2 first:pt-0 last:pb-0"
        >
          <span class="w-6 shrink-0 text-center font-mono text-xs text-ink-3">
            {{ String(i + 1).padStart(2, '0') }}
          </span>
          <StuntThumb
            :code="item.code"
            :preview-url="stuntById.get(item.stunt_id)?.preview_url"
            class="h-9 w-14 shrink-0 text-xs"
          />
          <span
            class="shrink-0 rounded-full px-1.5 py-0.5 text-[10px] font-bold"
            :class="item.side === 'A' ? 'bg-brand-tint text-brand' : 'bg-canvas text-ink-2'"
          >
            {{ item.side }}
          </span>
          <span class="min-w-0 flex-1 truncate text-sm text-ink-1">
            <span class="font-semibold">{{ item.code }}</span> {{ item.title }}
          </span>
          <span
            v-if="rawSkip(item) && !rawSkip(item)?.dispatchable"
            class="shrink-0 rounded-full border border-warn/30 bg-warn-soft px-2 py-0.5 text-[10px] font-bold text-warn"
          >
            {{ rawSkip(item) ? skipLabel(rawSkip(item)!) : '' }}
          </span>
          <IconButton
            icon="bi-arrow-up"
            :label="`เลื่อนฉาก ${item.code} ขึ้นหนึ่งลำดับ`"
            :disabled="busy || !fieldEditable || i === 0"
            @click="moveQueue(item, -1)"
          />
          <IconButton
            icon="bi-arrow-down"
            :label="`เลื่อนฉาก ${item.code} ลงหนึ่งลำดับ`"
            :disabled="busy || !fieldEditable || i === queue.length - 1"
            @click="moveQueue(item, 1)"
          />
          <IconButton
            icon="bi-trash3"
            danger
            :label="`นำฉาก ${item.code} ออกจากคิว`"
            :disabled="busy || !fieldEditable"
            @click="removeQueueItem(item)"
          />
        </li>
      </ol>
      <p v-else class="rounded-control bg-canvas p-4 text-center text-caption text-ink-3">
        คิวยังว่าง — เพิ่มฉากจากรายการด้านล่าง
      </p>

      <div class="mt-4 flex flex-wrap items-end gap-2 border-t border-line pt-4">
        <StuntThumb
          v-if="insertStunt"
          :code="insertStunt.code"
          :preview-url="insertStunt.preview_url"
          class="h-11 w-16 shrink-0 text-xs"
        />
        <div class="min-w-0 flex-1">
          <label class="block text-caption font-semibold text-ink-2 mb-1">เพิ่มฉากเข้าคิว</label>
          <select v-model.number="insertId" class="field" :disabled="!fieldEditable">
            <option :value="null">— เลือกฉาก —</option>
            <option v-for="s in insertCandidates" :key="s.id" :value="s.id">
              {{ s.code }} {{ s.title }} · ด้าน {{ s.side }}
            </option>
          </select>
        </div>
        <AppButton :disabled="busy || !fieldEditable || insertId === null" @click="insert">เพิ่มเข้าท้ายคิว</AppButton>
      </div>
    </AppCard>
  </div>
</template>

<style scoped>
.toast-enter-active,
.toast-leave-active {
  transition:
    opacity 0.2s ease,
    transform 0.2s ease;
}
.toast-enter-from,
.toast-leave-to {
  opacity: 0;
  transform: translateY(8px);
}
</style>
