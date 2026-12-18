<script setup lang="ts">
import { computed, onMounted, onUnmounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import PixelIcon from '@/components/pixel/PixelIcon.vue'
import PixelSheet from '@/components/pixel/PixelSheet.vue'
import PixelTitle from '@/components/pixel/PixelTitle.vue'
import FieldMiniMap from '@/components/field/FieldMiniMap.vue'
import FieldMapSheet from '@/components/field/FieldMapSheet.vue'
import { useEventContext } from '@/composables/eventContext'
import { useAuthStore } from '@/stores/auth'
import { EVENT_NAV_ITEMS, hasEventNavAccess } from '@/constants/nav'
import { alphaLabel } from '@/lib/geometry'
import { errorMessage } from '@/lib/format'
import { formatSeatCode } from '@/lib/standMap'
import * as fieldService from '@/services/field'
import type { IssueAction, IssueCategory, StaffIssue } from '@/services/field'
import * as queueService from '@/services/queue'
import * as readinessService from '@/services/readiness'
import * as standsService from '@/services/stands'
import { listUsers } from '@/services/users'
import type {
  EffectiveQueue, FieldSeatMap as FieldSeatMapData, FieldSnapshot, StandOut, UserOut,
} from '@/types/domain'
import type { EventReadiness } from '@/types/presence'

const props = withDefaults(defineProps<{ variant?: 'field' | 'helpdesk' }>(), { variant: 'field' })

const ctx = useEventContext()
const router = useRouter()
const authStore = useAuthStore()
const eventId = computed(() => ctx?.event.value?.id ?? null)

const CATEGORY_LABEL: Record<IssueCategory, string> = {
  lost: 'สมุดหาย',
  torn: 'สมุดฉีก',
  no_page: 'หาหน้าไม่เจอ',
  mismatch: 'โพยไม่ขึ้น / ไม่ตรง',
  other: 'อื่น ๆ',
  no_access: 'เข้าเว็บไม่ได้',
}
const CATEGORIES: Array<{ key: IssueCategory; label: string }> = [
  { key: 'no_page', label: 'หาหน้าไม่เจอ' },
  { key: 'torn', label: 'สมุดฉีก' },
  { key: 'lost', label: 'สมุดหาย' },
  { key: 'mismatch', label: 'โพยไม่ขึ้น / ไม่ตรง' },
  { key: 'other', label: 'อื่น ๆ' },
  { key: 'no_access', label: 'เข้าเว็บไม่ได้' },
]

const issues = ref<StaffIssue[]>([])
const canManage = ref(false)
const loading = ref(true)
const busy = ref<string | null>(null)
const error = ref('')
const toast = ref('')
let toastTimer: number | null = null
let clockTimer: number | null = null
const nowTick = ref(Date.now())

const stands = ref<StandOut[]>([])
const seatMap = ref<FieldSeatMapData | null>(null)
const readiness = ref<EventReadiness | null>(null)
const readinessState = ref<'idle' | 'loading' | 'ready' | 'error'>('idle')
const effective = ref<EffectiveQueue | null>(null)
const snapshot = ref<FieldSnapshot | null>(null)
const users = ref<UserOut[]>([])
let unsubscribe: (() => void) | undefined

const filter = ref<'waiting' | 'mine' | 'all'>('waiting')
const zone = ref<number | null>(null)

// map / seat / issue sheets
const mapOpen = ref(false)
const mapSelected = ref<{ standId: number; row: number; col: number } | null>(null)
const searchQuery = ref('')
const seatDetailKey = ref<string | null>(null)
const detailId = ref<string | null>(null)
const actionMode = ref<'detail' | 'resolve' | 'transfer' | 'note'>('detail')
const formText = ref('')
const formUser = ref<number | null>(null)
const formError = ref('')

// proxy
const proxyOpen = ref(false)
const proxySeat = ref('')
const proxyCategory = ref<IssueCategory>('no_page')
const proxyError = ref('')

const canViewStunts = computed(() => {
  const item = EVENT_NAV_ITEMS.find((nav) => nav.name === 'event-seat-viewer')
  return !!item && hasEventNavAccess(item, (perm) => authStore.hasPermission(perm))
})

const ACTIVE = (i: StaffIssue): boolean => i.status === 'waiting' || i.status === 'claimed'
const activeIssues = computed(() => issues.value.filter(ACTIVE))

const zoneOptions = computed(() => {
  const cols = stands.value[0]?.cols ?? 33
  const groups = cols <= 6 ? 1 : cols <= 16 ? 2 : 3
  const chunk = Math.ceil(cols / groups)
  return Array.from({ length: groups }, (_, i) => ({
    index: i,
    label: `หลัก ${i * chunk + 1}–${Math.min(cols, (i + 1) * chunk)}`,
  }))
})
function zoneOf(issue: StaffIssue): number | null {
  if (!issue.seat) return null
  const cols = stands.value[0]?.cols ?? 33
  const groups = cols <= 6 ? 1 : cols <= 16 ? 2 : 3
  const chunk = Math.ceil(cols / groups)
  return Math.floor(issue.seat.col / chunk)
}

const tabCounts = computed(() => ({
  waiting: activeIssues.value.filter((i) => i.status === 'waiting').length,
  mine: activeIssues.value.filter((i) => i.mine).length,
  all: activeIssues.value.length,
}))

const sortedIssues = computed(() =>
  [...activeIssues.value].sort((a, b) => {
    const ao = a.status === 'claimed' ? 1 : 0
    const bo = b.status === 'claimed' ? 1 : 0
    if (ao !== bo) return ao - bo
    const at = a.opened_at ? new Date(a.opened_at).getTime() : Number.MAX_SAFE_INTEGER
    const bt = b.opened_at ? new Date(b.opened_at).getTime() : Number.MAX_SAFE_INTEGER
    return at - bt
  }),
)

const visibleIssues = computed(() => {
  return sortedIssues.value.filter((issue) => {
    if (filter.value === 'waiting' && issue.status !== 'waiting') return false
    if (filter.value === 'mine' && !issue.mine) return false
    if (zone.value !== null && zoneOf(issue) !== zone.value) return false
    return true
  })
})
function clearFilters(): void {
  filter.value = 'waiting'
  zone.value = null
}

function seatCode(seat: { stand_id: number; row: number; col: number }): string {
  const stand = stands.value.find((s) => s.id === seat.stand_id)
  if (stand) return formatSeatCode(seat.row, seat.col, stand).code
  return `${alphaLabel(seat.row)}${seat.col + 1}`
}
function issueSeatLabel(issue: StaffIssue): string {
  return issue.seat ? seatCode(issue.seat) : 'ไม่ระบุที่นั่ง'
}
function statusLabel(status: StaffIssue['status']): string {
  return status === 'waiting' ? 'รอรับ' : status === 'claimed' ? 'กำลังช่วย' : status === 'resolved' ? 'ปิดแล้ว' : 'ยกเลิกแล้ว'
}
function issueWaitText(issue: StaffIssue): string {
  if (issue.status === 'claimed') {
    return issue.assignee_name ? `${issue.assignee_name} รับแล้ว` : 'กำลังช่วย'
  }
  if (!issue.opened_at) return ''
  const ms = nowTick.value - new Date(issue.opened_at).getTime()
  return Number.isFinite(ms) && ms >= 0 ? `รอ ${Math.floor(ms / 60000)} นาที` : ''
}
function openedTime(issue: StaffIssue): string {
  if (!issue.opened_at) return ''
  return new Date(issue.opened_at).toLocaleTimeString('th-TH', { hour: '2-digit', minute: '2-digit' })
}

const countable = computed(() =>
  snapshot.value?.state === 'open' && snapshot.value?.collect === true,
)

const currentCode = computed(() => {
  const eq = effective.value
  if (!eq || eq.current_stunt_id === null) return null
  const item = eq.items.find((i) => i.stunt_id === eq.current_stunt_id)
  return { position: eq.current_queue_number, code: item?.code ?? null }
})

const detailIssue = computed(() =>
  detailId.value ? issues.value.find((i) => i.case === detailId.value) ?? null : null,
)

// seat projections
interface SeatEntry {
  key: string
  standId: number
  row: number
  col: number
  code: string
  rowLabel: string
  colLabel: string
  required: boolean
  ready: boolean
  exception: string | null
  hasIssue: boolean
  blocked: boolean
}
const seatEntries = computed<SeatEntry[]>(() => {
  const out: SeatEntry[] = []
  for (const seat of seatMap.value?.seats ?? []) {
    const stand = stands.value.find((s) => s.id === seat.stand_id)
    const labels = stand
      ? formatSeatCode(seat.row, seat.col, stand)
      : { rowLabel: alphaLabel(seat.row), colLabel: String(seat.col + 1), code: `${alphaLabel(seat.row)}${seat.col + 1}` }
    const blocked = !!stand?.blocked_seats?.some((b) => b.row === seat.row && b.col === seat.col)
    out.push({
      key: `${seat.stand_id}:${seat.row}:${seat.col}`,
      standId: seat.stand_id,
      row: seat.row,
      col: seat.col,
      code: labels.code,
      rowLabel: labels.rowLabel,
      colLabel: labels.colLabel,
      required: seat.required,
      ready: seat.ready,
      exception: seat.exception,
      hasIssue: seat.has_issue,
      blocked,
    })
  }
  return out
})

function normalizeQuery(raw: string): string {
  return raw.trim().toUpperCase().replace(/^([A-Z])0+/, '$1')
}
const searchHits = computed(() => {
  const q = normalizeQuery(searchQuery.value)
  if (!q) return []
  const exact: SeatEntry[] = []
  const partial: SeatEntry[] = []
  for (const entry of seatEntries.value) {
    const code = entry.code.toUpperCase()
    if (code === q) exact.push(entry)
    else if (code.slice(1) === q || entry.rowLabel.toUpperCase() === q || entry.colLabel === q) partial.push(entry)
  }
  return [...exact, ...partial].slice(0, 24)
})
const searchEmpty = computed(() => normalizeQuery(searchQuery.value).length > 0 && searchHits.value.length === 0)

const seatDetail = computed(() => {
  if (!seatDetailKey.value) return null
  return seatEntries.value.find((entry) => entry.key === seatDetailKey.value) ?? null
})
const seatIssues = computed(() => {
  const entry = seatDetail.value
  if (!entry) return []
  return activeIssues.value.filter((issue) =>
    issue.seat && issue.seat.stand_id === entry.standId && issue.seat.row === entry.row && issue.seat.col === entry.col,
  )
})
const seatConnection = computed(() => {
  const entry = seatDetail.value
  if (!entry || !readiness.value) return null
  const stand = readiness.value.stands.find((s) => s.id === entry.standId)
  return stand?.seats?.find((s) => s.row_index === entry.row && s.col_index === entry.col)?.state ?? null
})
const CONNECTION_LABEL: Record<string, string> = {
  healthy: 'เชื่อมต่อ',
  degraded: 'เชื่อมต่อไม่เสถียร',
  unreachable: 'ติดต่อไม่ได้',
  unknown: 'ไม่ทราบ',
  empty: 'ว่าง',
  blocked: 'ช่องปิด',
}
function seatStatusText(entry: SeatEntry): string {
  if (entry.blocked) return 'ช่องปิด'
  if (entry.hasIssue) return 'ขอช่วย'
  if (entry.exception) return 'ยกเว้น'
  return entry.ready ? 'ยืนยันแล้ว' : 'ยังไม่ยืนยัน'
}

// ── load + SSE ──────────────────────────────────────────────────────
function flash(text: string): void {
  toast.value = text
  if (toastTimer) window.clearTimeout(toastTimer)
  toastTimer = window.setTimeout(() => {
    toast.value = ''
  }, 3500)
}

async function load(silent = false): Promise<void> {
  const id = eventId.value
  if (!id) return
  if (!silent) loading.value = true
  error.value = ''
  try {
    const [result, s, m, eff, snap] = await Promise.all([
      fieldService.listFieldIssues(id, {}),
      standsService.listStands(id),
      fieldService.fetchFieldMap(id),
      queueService.getEffectiveQueue(id).catch(() => null),
      fieldService.fetchFieldSnapshot(id).catch(() => null),
    ])
    issues.value = result.items
    canManage.value = result.can_manage
    stands.value = s
    if (m.event_id === id) seatMap.value = m
    if (eff && eff.event_id === id) effective.value = eff
    if (snap && snap.event_id === id) snapshot.value = snap
  } catch (e) {
    error.value = errorMessage(e)
  } finally {
    if (!silent) loading.value = false
  }
}

async function loadUsers(): Promise<void> {
  try {
    users.value = (await listUsers()).filter((u) => u.role === 'staff' || u.role === 'admin')
  } catch {
    /* convenience */
  }
}

async function loadReadiness(): Promise<void> {
  const id = eventId.value
  if (!id || readinessState.value === 'loading' || readinessState.value === 'ready') return
  readinessState.value = 'loading'
  try {
    const res = await readinessService.fetchReadiness(id, null)
    readiness.value = res.data
    readinessState.value = 'ready'
  } catch {
    readinessState.value = 'error'
  }
}

async function act(issue: StaffIssue, action: IssueAction, extra: Record<string, unknown> = {}): Promise<boolean> {
  const id = eventId.value
  if (!id || busy.value) return false
  busy.value = issue.case
  error.value = ''
  try {
    await fieldService.transitionFieldIssue(id, issue.case, {
      action,
      expected_revision: issue.revision,
      request_id: fieldService.newRequestId(),
      ...extra,
    })
    flash({
      claim: 'รับเรื่องแล้ว',
      transfer: 'อัปเดตผู้รับแล้ว',
      resolve: 'ปิดเรื่องแล้ว',
      cancel: 'ยกเลิกเรื่องแล้ว',
      note: 'บันทึกหมายเหตุแล้ว',
    }[action])
    await load(true)
    return true
  } catch (e) {
    const reason = errorMessage(e)
    await load(true)
    // load(true) เคลียร์ error เดิม — คงเหตุผลของ action ที่ล้มเหลวไว้ให้ผู้ใช้เห็นหลังโหลดใหม่
    error.value = reason
    return false
  } finally {
    busy.value = null
  }
}

// ── detail sheet actions ────────────────────────────────────────────
function openDetail(issue: StaffIssue): void {
  detailId.value = issue.case
  actionMode.value = 'detail'
  formText.value = ''
  formUser.value = null
  formError.value = ''
}
function closeDetail(): void {
  detailId.value = null
  actionMode.value = 'detail'
  formError.value = ''
}
function onDetailToggle(open: boolean): void {
  if (!open) closeDetail()
}
function startResolve(): void {
  actionMode.value = 'resolve'
  formText.value = ''
  formError.value = ''
}
function startTransfer(): void {
  actionMode.value = 'transfer'
  formUser.value = null
  formError.value = ''
}
function startNote(): void {
  actionMode.value = 'note'
  formText.value = ''
  formError.value = ''
}
async function submitForm(): Promise<void> {
  const issue = detailIssue.value
  if (!issue) return
  formError.value = ''
  if (actionMode.value === 'resolve') {
    if (!formText.value.trim()) {
      formError.value = 'ระบุเหตุผลที่ปิดเรื่อง'
      return
    }
    if (await act(issue, 'resolve', { reason: formText.value.trim() })) closeDetail()
  } else if (actionMode.value === 'note') {
    if (!formText.value.trim()) {
      formError.value = 'ระบุข้อความหมายเหตุ'
      return
    }
    if (await act(issue, 'note', { note: formText.value.trim() })) closeDetail()
  } else if (actionMode.value === 'transfer') {
    if (formUser.value === null) {
      formError.value = 'เลือกผู้รับโอน'
      return
    }
    if (await act(issue, 'transfer', { assignee_id: formUser.value })) closeDetail()
  }
}
async function detailClaim(): Promise<void> {
  const issue = detailIssue.value
  if (!issue) return
  if (await act(issue, 'claim')) closeDetail()
}
async function detailRelease(): Promise<void> {
  const issue = detailIssue.value
  if (!issue) return
  if (await act(issue, 'transfer', { assignee_id: null })) closeDetail()
}
async function detailCancel(): Promise<void> {
  const issue = detailIssue.value
  if (!issue) return
  if (await act(issue, 'cancel')) closeDetail()
}

// ── proxy ───────────────────────────────────────────────────────────
function openProxy(prefill = ''): void {
  proxySeat.value = prefill
  proxyCategory.value = 'no_page'
  proxyError.value = ''
  proxyOpen.value = true
}
async function submitProxy(): Promise<void> {
  const id = eventId.value
  if (!id || busy.value) return
  proxyError.value = ''
  const q = normalizeQuery(proxySeat.value)
  const entry = seatEntries.value.find((s) => s.code.toUpperCase() === q)
  if (!entry) {
    proxyError.value = 'ตรวจรหัสที่นั่งอีกครั้ง'
    return
  }
  busy.value = 'proxy'
  try {
    await fieldService.createFieldIssueProxy(id, {
      category: proxyCategory.value,
      stand_id: entry.standId,
      row: entry.row,
      col: entry.col,
      assignment_id: null,
      viewed_stunt: effective.value?.current_stunt_id ?? null,
      request_id: fieldService.newRequestId(),
    })
    proxyOpen.value = false
    flash('แจ้งเรื่องแทนนักเรียนแล้ว')
    await load(true)
  } catch (e) {
    proxyError.value = errorMessage(e)
    await load(true)
  } finally {
    busy.value = null
  }
}

// ── map / seat navigation ───────────────────────────────────────────
function openMap(selected: { standId: number; row: number; col: number } | null = null): void {
  mapSelected.value = selected
  mapOpen.value = true
  void loadReadiness()
}
function openSeat(entry: SeatEntry): void {
  seatDetailKey.value = entry.key
}
function onMapSeatClick(seat: { standId: number; row: number; col: number; code: string }): void {
  mapOpen.value = false
  const entry = seatEntries.value.find((e) => e.standId === seat.standId && e.row === seat.row && e.col === seat.col)
  if (entry) seatDetailKey.value = entry.key
}
function showOnMap(): void {
  const entry = seatDetail.value
  if (!entry) return
  seatDetailKey.value = null
  openMap({ standId: entry.standId, row: entry.row, col: entry.col })
}
function openPaper(entry?: SeatEntry): void {
  const id = eventId.value
  if (!id) return
  seatDetailKey.value = null
  void router.push({
    name: 'event-seat-viewer',
    params: { eventId: id },
    query: entry ? { standId: String(entry.standId), row: String(entry.row), col: String(entry.col) } : {},
  })
}
function openCurrentPaper(): void {
  const id = eventId.value
  if (!id) return
  void router.push({ name: 'event-seat-viewer', params: { eventId: id } })
}
function openPaperForIssue(issue: StaffIssue): void {
  if (!issue.seat) return
  const entry = seatEntries.value.find(
    (e) => e.standId === issue.seat?.stand_id && e.row === issue.seat?.row && e.col === issue.seat?.col,
  )
  openPaper(entry)
}

onMounted(async () => {
  await load()
  void loadUsers()
  const id = eventId.value
  if (id) {
    unsubscribe = fieldService.subscribeFieldStream(id, {
      onSnapshot: (payload) => {
        if (payload.event_id === id) snapshot.value = payload
      },
      onReadySummary: (payload) => {
        if (payload.event_id === id) snapshot.value = payload
      },
      onIssueChanged: () => void load(true),
    })
  }
  clockTimer = window.setInterval(() => {
    nowTick.value = Date.now()
  }, 30000)
})
onUnmounted(() => {
  if (unsubscribe) unsubscribe()
  if (toastTimer) window.clearTimeout(toastTimer)
  if (clockTimer) window.clearInterval(clockTimer)
})
</script>

<template>
  <div v-if="ctx?.event.value" class="pixel-ref field-page">
    <PixelTitle :title="props.variant === 'helpdesk' ? 'เรื่องช่วยเหลือ' : 'งานช่วยเหลือ'">
      <template #actions>
        <button
          v-if="canManage"
          type="button"
          class="text"
          aria-label="แจ้งแทนนักเรียน"
          @click="openProxy()"
        >
          <PixelIcon name="plus" />แจ้งแทน
        </button>
      </template>
    </PixelTitle>

    <p v-if="toast" class="notice good" role="status">{{ toast }}</p>
    <p v-if="error" class="notice" role="alert" style="background: #fdecee; color: #a51d36">
      {{ error }}
      <button v-if="!loading" type="button" class="text" @click="load()">ลองโหลดใหม่</button>
    </p>

    <div class="cols field-cols">
      <section class="card cases-card">
        <div class="between mb">
          <span class="meta">
            <template v-if="currentCode">
              <span class="index">คิวสด {{ currentCode.position ?? '—' }}</span>
              <i class="sep" aria-hidden="true" />
              <b>{{ currentCode.code ?? '—' }}</b>
            </template>
            <template v-else>ยังไม่มีคิวสด</template>
          </span>
          <button
            v-if="canViewStunts"
            type="button"
            class="text"
            @click="openCurrentPaper()"
          >
            <PixelIcon name="book" />ตรวจโพย
          </button>
        </div>

        <div class="tabs" role="tablist" aria-label="กรองเรื่องช่วยเหลือ">
          <button type="button" role="tab" :aria-selected="filter === 'waiting'" :class="{ selected: filter === 'waiting' }" @click="filter = 'waiting'">
            รอรับ <span>{{ tabCounts.waiting }}</span>
          </button>
          <button type="button" role="tab" :aria-selected="filter === 'mine'" :class="{ selected: filter === 'mine' }" @click="filter = 'mine'">
            ของฉัน <span>{{ tabCounts.mine }}</span>
          </button>
          <button type="button" role="tab" :aria-selected="filter === 'all'" :class="{ selected: filter === 'all' }" @click="filter = 'all'">
            ทั้งหมด <span>{{ tabCounts.all }}</span>
          </button>
        </div>

        <div class="field-filter">
          <select v-model="zone" aria-label="เลือกโซน">
            <option :value="null">ทุกโซน</option>
            <option v-for="z in zoneOptions" :key="z.index" :value="z.index">{{ z.label }}</option>
          </select>
        </div>

        <div v-if="loading" class="note">กำลังโหลดเรื่อง…</div>
        <div v-else-if="activeIssues.length === 0" class="empty">
          {{ props.variant === 'helpdesk' ? 'ยังไม่มีเรื่องช่วยเหลือที่เปิดอยู่' : 'ไม่มีเรื่องในกลุ่มนี้' }}
        </div>
        <div v-else-if="visibleIssues.length === 0" class="empty">
          ไม่พบเรื่องตามตัวกรองนี้
          <div class="mt">
            <button type="button" class="text" @click="clearFilters">ล้างตัวกรอง</button>
          </div>
        </div>
        <div v-else class="mt">
          <div v-for="issue in visibleIssues" :key="issue.case" class="caseRow">
            <button type="button" class="bare grow" @click="openDetail(issue)">
              <span class="seat">{{ issueSeatLabel(issue) }}</span>
              <span class="grow">
                <b>{{ issue.category ? CATEGORY_LABEL[issue.category] : 'เรื่องขอช่วย' }}</b>
                <small>
                  {{ issueWaitText(issue) }}
                  <template v-if="!issue.category"> · {{ statusLabel(issue.status) }}</template>
                </small>
              </span>
            </button>
            <button
              v-if="canManage && issue.status === 'waiting'"
              type="button"
              class="claim"
              :disabled="busy === issue.case"
              @click="act(issue, 'claim')"
            >
              รับเรื่อง
            </button>
            <button v-else type="button" class="text" @click="openDetail(issue)">
              ดูเรื่อง<span class="chev"><PixelIcon name="right" /></span>
            </button>
          </div>
        </div>
      </section>

      <div class="stack">
        <section class="card mapMini">
          <div class="cardhead">
            <h2>ผังแสตน</h2>
            <button type="button" class="text" @click="openMap()">
              ดูตำแหน่ง<PixelIcon name="right" />
            </button>
          </div>
          <div v-if="stands.length > 0 && seatMap" class="maparea">
            <FieldMiniMap
              :stands="stands"
              :seat-map="seatMap"
              layer="ready"
              :selected="mapSelected"
              :countable="countable"
            />
          </div>
          <p v-else class="note">ยังไม่มีข้อมูลผังแสตน</p>
          <div class="legend">
            <span v-if="countable"><i style="background: #9ecdbd"></i>พร้อม</span>
            <span><i style="background: #dce1e8"></i>{{ countable ? 'ยังไม่ยืนยัน' : 'ปิดรับ' }}</span>
            <span><i style="background: #eb922b"></i>ขอช่วย</span>
          </div>
        </section>

        <section class="card search-card">
          <h2>ค้นหาที่นั่ง</h2>
          <label class="search mt">
            <PixelIcon name="search" />
            <input
              v-model="searchQuery"
              type="search"
              placeholder="เช่น B9 หรือ E17"
              aria-label="ค้นหาที่นั่ง"
            />
          </label>
          <div v-if="searchHits.length > 0" class="search-hits">
            <button
              v-for="hit in searchHits"
              :key="hit.key"
              type="button"
              class="item"
              @click="openSeat(hit)"
            >
              <span class="seat">{{ hit.code }}</span>
              <span class="grow">
                <b class="small" style="font-size: 14px">{{ seatStatusText(hit) }}</b>
                <small v-if="hit.hasIssue">มีเรื่องขอช่วย</small>
              </span>
              <span class="chev"><PixelIcon name="right" /></span>
            </button>
          </div>
          <p v-else-if="searchEmpty" class="empty">ไม่พบที่นั่ง</p>
          <p v-else class="note">ใส่รหัสที่นั่ง หรือเลขหลัก 1–33</p>
        </section>
      </div>
    </div>

    <!-- issue detail / actions -->
    <PixelSheet
      :model-value="!!detailIssue"
      :title="actionMode === 'resolve' ? 'ปิดเรื่อง' : actionMode === 'transfer' ? 'โอนเรื่อง' : actionMode === 'note' ? 'เพิ่มหมายเหตุ' : detailIssue ? `ที่นั่ง ${issueSeatLabel(detailIssue)}` : ''"
      :show-back="actionMode !== 'detail'"
      @update:model-value="onDetailToggle"
      @back="actionMode = 'detail'"
    >
      <div v-if="detailIssue" class="pixel-ref sheet-body">
        <template v-if="actionMode === 'detail'">
          <h2>{{ detailIssue.category ? CATEGORY_LABEL[detailIssue.category] : 'เรื่องขอช่วย' }}</h2>
          <p class="note">
            {{ detailIssue.opened_at ? `แจ้งเมื่อ ${openedTime(detailIssue)} · ` : '' }}{{ issueWaitText(detailIssue) }}
          </p>
          <p v-if="detailIssue.assignee_name" class="note">รับโดย {{ detailIssue.assignee_name }}</p>

          <div class="row mt">
            <span class="pill" :class="detailIssue.status === 'waiting' ? 'warn' : 'yes'">
              {{ statusLabel(detailIssue.status) }}
            </span>
            <span v-if="detailIssue.seat" class="pill">แถว {{ alphaLabel(detailIssue.seat.row) }} · หลัก {{ detailIssue.seat.col + 1 }}</span>
          </div>

          <div class="row mt">
            <button v-if="canViewStunts && detailIssue.seat" type="button" @click="openPaperForIssue(detailIssue)">
              <PixelIcon name="book" />ตรวจโพย
            </button>
            <button v-if="detailIssue.seat" type="button" @click="seatDetailKey = `${detailIssue.seat.stand_id}:${detailIssue.seat.row}:${detailIssue.seat.col}`; closeDetail()">
              <PixelIcon name="pin" />ดูที่นั่ง
            </button>
            <button v-if="detailIssue.seat" type="button" @click="closeDetail(); openMap({ standId: detailIssue.seat.stand_id, row: detailIssue.seat.row, col: detailIssue.seat.col })">
              <PixelIcon name="image" />ชี้บนผัง
            </button>
          </div>

          <template v-if="canManage">
            <button
              v-if="detailIssue.status === 'waiting'"
              type="button"
              class="primary full mt"
              :disabled="busy === detailIssue.case"
              @click="detailClaim"
            >
              รับเรื่องนี้
            </button>
            <template v-else-if="detailIssue.status === 'claimed'">
              <button type="button" class="primary full mt" :disabled="busy === detailIssue.case" @click="startResolve">
                ช่วยเสร็จแล้ว
              </button>
              <button type="button" class="full mt" :disabled="busy === detailIssue.case" @click="startTransfer">
                ส่งต่อ / โอนเรื่อง
              </button>
              <button
                v-if="detailIssue.mine || detailIssue.assignee === null"
                type="button"
                class="full mt"
                :disabled="busy === detailIssue.case"
                @click="detailRelease"
              >
                คืนงาน
              </button>
              <button type="button" class="text mt" :disabled="busy === detailIssue.case" @click="startNote">
                เพิ่มหมายเหตุ
              </button>
              <button type="button" class="text mt" :disabled="busy === detailIssue.case" @click="detailCancel">
                ยกเลิกเรื่อง
              </button>
            </template>
          </template>
          <p v-else class="note mt">ดูได้อย่างเดียว — บัญชีนี้ไม่มีสิทธิ์จัดการเรื่อง</p>
        </template>

        <form v-else class="action-form" @submit.prevent="submitForm">
          <template v-if="actionMode === 'resolve'">
            <label for="resolve-reason" class="small">เหตุผลที่ปิดเรื่อง</label>
            <textarea id="resolve-reason" v-model="formText" rows="3" placeholder="เช่น แก้ไขโพยให้แล้ว" required />
          </template>
          <template v-else-if="actionMode === 'note'">
            <label for="issue-note" class="small">หมายเหตุ</label>
            <textarea id="issue-note" v-model="formText" rows="3" placeholder="บันทึกความคืบหน้า" required />
          </template>
          <template v-else>
            <label for="transfer-user" class="small">โอนให้</label>
            <select id="transfer-user" v-model.number="formUser" required>
              <option :value="null" disabled>เลือกผู้รับโอน…</option>
              <option v-for="u in users" :key="u.id" :value="u.id">{{ u.display_name || u.username }}</option>
            </select>
          </template>
          <p v-if="formError" class="note red">{{ formError }}</p>
          <div class="row mt">
            <button type="button" @click="actionMode = 'detail'">ย้อนกลับ</button>
            <button type="submit" class="primary grow" :disabled="busy === detailIssue.case">ยืนยัน</button>
          </div>
        </form>
      </div>
    </PixelSheet>

    <!-- seat detail -->
    <PixelSheet
      :model-value="!!seatDetail"
      :title="seatDetail ? `ตำแหน่ง ${seatDetail.code}` : ''"
      @update:model-value="(open) => { if (!open) seatDetailKey = null }"
    >
      <div v-if="seatDetail" class="pixel-ref sheet-body">
        <p class="note">แถว {{ seatDetail.rowLabel }} · หลัก {{ seatDetail.colLabel }}</p>
        <div class="row">
          <span class="pill" :class="{ yes: seatDetail.ready && seatDetail.required }">{{ seatStatusText(seatDetail) }}</span>
          <span v-if="seatConnection" class="pill">{{ CONNECTION_LABEL[seatConnection] ?? 'ไม่ทราบ' }}</span>
        </div>

        <template v-if="seatIssues.length > 0">
          <h2 class="mt">เรื่องของที่นั่งนี้</h2>
          <button
            v-for="issue in seatIssues"
            :key="issue.case"
            type="button"
            class="item"
            @click="seatDetailKey = null; openDetail(issue)"
          >
            <PixelIcon name="flag" />
            <span class="grow">
              <b>{{ issue.category ? CATEGORY_LABEL[issue.category] : 'เรื่องขอช่วย' }}</b>
              <small>{{ issueWaitText(issue) }}</small>
            </span>
            <span class="chev"><PixelIcon name="right" /></span>
          </button>
        </template>
        <p v-else class="note mt">ไม่มีเรื่องช่วยเหลือที่เปิดอยู่ที่ที่นั่งนี้</p>

        <div class="row mt">
          <button v-if="canViewStunts" type="button" @click="openPaper(seatDetail)">
            <PixelIcon name="book" />ตรวจโพย
          </button>
          <button type="button" @click="showOnMap">
            <PixelIcon name="pin" />ชี้บนผัง
          </button>
          <button v-if="canManage" type="button" @click="seatDetailKey = null; openProxy(seatDetail.code)">
            <PixelIcon name="plus" />แจ้งแทน
          </button>
        </div>
      </div>
    </PixelSheet>

    <!-- proxy report -->
    <PixelSheet v-model="proxyOpen" title="แจ้งแทนนักเรียน">
      <form class="pixel-ref sheet-body action-form" @submit.prevent="submitProxy">
        <label for="proxy-seat" class="small">ตำแหน่งที่นั่ง</label>
        <input id="proxy-seat" v-model="proxySeat" placeholder="เช่น E17" required />
        <label for="proxy-reason" class="small mt">เหตุผล</label>
        <select id="proxy-reason" v-model="proxyCategory">
          <option v-for="cat in CATEGORIES" :key="cat.key" :value="cat.key">{{ cat.label }}</option>
        </select>
        <p v-if="proxyError" class="note red">{{ proxyError }}</p>
        <button type="submit" class="primary full mt" :disabled="busy === 'proxy'">บันทึกในชื่อทีมสนาม</button>
      </form>
    </PixelSheet>

    <FieldMapSheet
      v-model="mapOpen"
      :stands="stands"
      :seat-map="seatMap"
      :readiness="readiness"
      :issues="issues"
      :selected="mapSelected"
      :countable="countable"
      initial-layer="ready"
      title="ผังแสตน"
      @seat-click="onMapSeatClick"
    />
  </div>
</template>

<style scoped>
.field-cols {
  grid-template-columns: minmax(0, 1.1fr) minmax(0, 1fr);
}
.field-filter {
  margin-bottom: 8px;
}
.field-filter select {
  width: 100%;
  max-width: none;
}
.cases-card .caseRow {
  border-top: 1px solid var(--line);
}
.cases-card .caseRow:first-child {
  border-top: 0;
}
.cases-card .caseRow .claim {
  min-width: 82px;
  font-size: 14px;
}
.search-card .search {
  min-height: 48px;
}
.search-card .search input {
  min-height: 44px;
}
.search-hits {
  margin-top: 8px;
}
.search-hits .item {
  min-height: 60px;
}
.search-hits .item .seat {
  width: 48px;
  height: 38px;
  font-size: 15px;
}
.sheet-body {
  padding: 8px 0 18px;
}
.action-form {
  display: flex;
  flex-direction: column;
  gap: 8px;
}
.action-form label {
  margin-top: 4px;
}
.action-form textarea {
  width: 100%;
  border-radius: 10px;
  border: 1px solid #d8dde4;
  padding: 10px 12px;
  min-height: 96px;
  font: inherit;
}
@media (max-width: 960px) {
  .field-cols {
    grid-template-columns: 1fr;
  }
}
</style>
