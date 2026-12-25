<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { RouterLink, useRoute, useRouter } from 'vue-router'
import PixelIcon from '@/components/pixel/PixelIcon.vue'
import { useAuthStore } from '@/stores/auth'
import * as checkinApi from '@/services/checkin'
import type {
  CheckinConflict,
  CheckinPerson,
  CheckinReserve,
  CheckinRoom,
  CheckinRoundDetail,
  CheckinRow,
  CheckinSeat,
  RoomStatus,
  SeatResultValue,
} from '@/services/checkin'

type Sheet =
  | { type: 'group' }
  | { type: 'edit-person'; person: CheckinPerson }
  | { type: 'edit-seat'; seat: CheckinSeat }
  | { type: 'review-room'; room: CheckinRoom }
  | { type: 'review-row'; row: CheckinRow }
  | { type: 'unlock-room'; room: CheckinRoom }
  | { type: 'unlock-row'; row: CheckinRow }
  | { type: 'seat'; seatKey: string }
  | { type: 'pick'; seatKey: string }
  | { type: 'assign'; seatKey: string; reserve: CheckinReserve }
  | { type: 'confirm-arrival'; seatKey: string }
  | { type: 'end'; seatKey: string; mode: 'cancel' | 'return' }
  | { type: 'history' }
  | { type: 'rooms' }
  | { type: 'conflicts' }
  | { type: 'pool' }
  | { type: 'all-seats' }
  | { type: 'skip' }
  | { type: 'tools' }
  | { type: 'scopes' }
  | { type: 'close' }
  | { type: 'delete' }

const route = useRoute()
const router = useRouter()
const auth = useAuthStore()
const eventId = computed(() => Number(route.params.eventId))

const detail = ref<CheckinRoundDetail | null>(null)
const roundId = computed<number | null>(() => {
  const n = Number(route.params.roundId)
  return Number.isInteger(n) && n > 0 ? n : null
})
const loading = ref(true)
const error = ref('')
const busy = ref(false)
const phase = ref<0 | 1 | 2>(0)
const groupKey = ref('')
const q = ref('')
const only = ref(false)
const sheet = ref<Sheet | null>(null)
const toast = ref('')
const reasonText = ref('')
const activityText = ref('')
const seatPickQ = ref('')
const scopeData = ref<checkinApi.CheckinScopeList | null>(null)
const scopeUserId = ref<number | null>(null)
const scopeKind = ref<'event' | 'room' | 'row'>('event')
const scopeKey = ref('')
const scopeCanRelease = ref(false)
const scopeBusy = ref(false)
const scopeError = ref('')
const saving = ref<Record<string, 'saving' | 'saved' | 'error'>>({})
const saveError = ref<Record<string, string>>({})
type OfflineDraft = {
  key: string
  label: string
} & (
  | { kind: 'room'; body: Parameters<typeof checkinApi.recordRoomResult>[2] }
  | { kind: 'seat'; body: Parameters<typeof checkinApi.recordSeatResult>[2] }
)
const offlineDrafts = ref<Record<string, OfflineDraft>>({})
const retries = new Map<string, () => Promise<void>>()
let toastTimer: number | undefined
let pollTimer: number | undefined
let initialised = false

const round = computed(() => detail.value?.round ?? null)
const reserveOnly = computed(() => round.value?.mode === 'reserve_only')
const access = computed(() => detail.value?.access ?? null)
const people = computed(() => detail.value?.people ?? [])
const seats = computed(() => detail.value?.seats ?? [])
const rooms = computed(() => detail.value?.rooms ?? [])
const rows = computed(() => detail.value?.rows ?? [])
const summary = computed(() => detail.value?.summary ?? null)
const conflicts = computed(() => detail.value?.conflicts ?? [])
const reservePool = computed(() => detail.value?.reserve_pool ?? [])
const history = computed(() => detail.value?.history ?? [])
const roomDone = computed(() => rooms.value.length > 0 && rooms.value.every((r) => r.submitted))
const rowsDone = computed(() => rows.value.length > 0 && rows.value.every((r) => r.submitted))
const closed = computed(() => round.value?.state === 'closed')
const selectedRoom = computed(() => rooms.value.find((r) => r.key === groupKey.value) ?? null)
const selectedRow = computed(() => rows.value.find((r) => r.key === groupKey.value) ?? null)
const groupSelected = computed(() =>
  phase.value === 0 ? !!selectedRoom.value : phase.value === 1 ? !!selectedRow.value : true,
)
const groupSubmitted = computed(() =>
  phase.value === 0 ? !!selectedRoom.value?.submitted : !!selectedRow.value?.submitted,
)
const currentPeople = computed(() =>
  phase.value === 0
    ? people.value.filter((p) => p.room === groupKey.value).sort((a, b) =>
        (a.student_no ?? Number.MAX_SAFE_INTEGER) - (b.student_no ?? Number.MAX_SAFE_INTEGER)
        || a.name.localeCompare(b.name, 'th') || a.key.localeCompare(b.key))
    : [],
)
const currentSeats = computed(() =>
  phase.value === 1 ? seats.value.filter((s) => s.row_key === groupKey.value) : [],
)
const teamTotal = computed(() =>
  phase.value === 0 ? currentPeople.value.length : currentSeats.value.length,
)
const checkedCount = computed(() =>
  phase.value === 0
    ? currentPeople.value.filter((p) => !!p.room_result).length
    : currentSeats.value.filter((s) => !!s.seat_result).length,
)
const remainingCount = computed(() => Math.max(0, teamTotal.value - checkedCount.value))
const progressPct = computed(() =>
  teamTotal.value ? Math.round((checkedCount.value / teamTotal.value) * 100) : 0,
)
const unsyncedCount = computed(
  () => new Set([
    ...Object.entries(saving.value).filter(([, state]) => state === 'error').map(([k]) => k),
    ...Object.keys(offlineDrafts.value),
  ]).size,
)
const offlineDraftList = computed(() => Object.values(offlineDrafts.value))
const standCount = computed(() => new Set(seats.value.map((s) => s.stand_id)).size)
const groupTitle = computed(() => {
  if (phase.value === 0) return groupKey.value || 'เลือกห้อง'
  const row = selectedRow.value
  if (!row) return 'เลือกหลัก'
  const base = `หลัก ${row.row_label}`
  return standCount.value > 1 ? `${base} · ${row.stand_name}` : base
})
const searchPlaceholder = computed(() =>
  phase.value === 1 ? 'ค้นหาชื่อหรือที่นั่ง' : 'ค้นชื่อ เลขที่ หรือรหัส',
)
const visiblePeople = computed(() => {
  const needle = q.value.trim().toLowerCase()
  return currentPeople.value.filter((p) => {
    if (only.value && p.room_result) return false
    if (!needle) return true
    const seatLabel = seatByOwner(p.key)?.label ?? ''
    return [p.name, p.room, p.student_no?.toString() ?? '', seatLabel, p.is_reserve ? 'สำรอง' : p.seat_id ? 'ตัวจริง' : 'เช็กชื่อตามห้อง']
      .some((v) => v.toLowerCase().includes(needle))
  })
})
const visibleSeats = computed(() => {
  const needle = q.value.trim().toLowerCase()
  return currentSeats.value.filter((s) => {
    if (only.value && s.seat_result) return false
    if (!needle) return true
    return [s.label, s.owner_name ?? '', s.owner_room, s.col_label]
      .some((v) => v.toLowerCase().includes(needle))
  })
})
const currentNumbers = computed(() => {
  if (phase.value === 0) {
    const list = currentPeople.value
    return (['present', 'absent', 'leave', 'activity'] as RoomStatus[]).map((status) => ({
      label: roomStatusLabel(status),
      value: list.filter((p) => p.room_result?.status === status).length,
    }))
  }
  const list = currentSeats.value
  return (['found', 'missing', 'recheck'] as SeatResultValue[]).map((result) => ({
    label: seatResultLabel(result),
    value: list.filter((s) => s.seat_result === result).length,
  }))
})
const roomTotals = computed(() =>
  summary.value?.room_totals ?? { present: 0, absent: 0, leave: 0, activity: 0, unchecked: 0 },
)
const absentSeats = computed(() =>
  seats.value.filter((s) => s.seat_result === 'missing' || !!s.coverage),
)
const availableReserves = computed(() => reservePool.value.filter((r) => r.available))
const hasAnyCheckResult = computed(
  () => people.value.some((p) => !!p.room_result) || seats.value.some((s) => !!s.seat_result),
)
const coveredSeats = computed(() => seats.value.filter((s) => !!s.coverage))
const pickerSeats = computed(() => {
  const needle = seatPickQ.value.trim().toLowerCase()
  return seats.value.filter((s) => {
    if (!s.required || !s.owner_key) return false
    if (!needle) return true
    return [s.label, s.owner_name ?? '', s.owner_room].some((v) => v.toLowerCase().includes(needle))
  })
})

// Derived sheet values keep templates simple and always read fresh detail data.
const editPerson = computed(() => (sheet.value?.type === 'edit-person' ? sheet.value.person : null))
const editSeat = computed(() => (sheet.value?.type === 'edit-seat' ? sheet.value.seat : null))
const reviewRoom = computed(() => (sheet.value?.type === 'review-room' ? sheet.value.room : null))
const reviewRow = computed(() => (sheet.value?.type === 'review-row' ? sheet.value.row : null))
const unlockRoom = computed(() => (sheet.value?.type === 'unlock-room' ? sheet.value.room : null))
const unlockRow = computed(() => (sheet.value?.type === 'unlock-row' ? sheet.value.row : null))
const assignSeat = computed(() =>
  sheet.value?.type === 'assign' ? seatByKey(sheet.value.seatKey) : null,
)
const assignReserve = computed(() => (sheet.value?.type === 'assign' ? sheet.value.reserve : null))
const endSeat = computed(() => (sheet.value?.type === 'end' ? seatByKey(sheet.value.seatKey) : null))
const endMode = computed(() => (sheet.value?.type === 'end' ? sheet.value.mode : null))
const pickSeat = computed(() => (sheet.value?.type === 'pick' ? seatByKey(sheet.value.seatKey) : null))
const arrivalSeat = computed(() =>
  sheet.value?.type === 'confirm-arrival' ? seatByKey(sheet.value.seatKey) : null,
)
const sheetSeat = computed(() => {
  const s = sheet.value
  if (!s) return null
  if (s.type === 'seat' || s.type === 'pick' || s.type === 'assign' || s.type === 'confirm-arrival' || s.type === 'end') {
    return seatByKey(s.seatKey)
  }
  return null
})
const sheetTitle = computed(() => {
  const s = sheet.value
  if (!s) return ''
  switch (s.type) {
    case 'group': return phase.value === 1 ? 'เลือกหลัก' : 'เลือกห้อง'
    case 'edit-person': return s.person.name
    case 'edit-seat': return `${s.seat.label} · หลัก ${s.seat.col_label}`
    case 'review-room': return `ทวนยอด ${s.room.key}`
    case 'review-row': return `ทวนยอด หลัก ${s.row.col_label ?? s.row.row_label}`
    case 'unlock-room': return `แก้ยอด ${s.room.key}`
    case 'unlock-row': return `แก้ยอด หลัก ${s.row.col_label ?? s.row.row_label}`
    case 'seat': return sheetSeat.value ? `${sheetSeat.value.label} · หลัก ${sheetSeat.value.col_label}` : 'ที่นั่ง'
    case 'pick': return `เลือกสำรอง · ${pickSeat.value?.label ?? ''}`
    case 'assign': return 'ยืนยันการขึ้นแทน'
    case 'confirm-arrival': return 'ยืนยันว่าเห็นสำรองเข้าที่แล้ว'
    case 'end': return s.mode === 'return' ? `พบตัวจริงที่ ${endSeat.value?.label ?? ''} แล้ว?` : 'ยกเลิกการขึ้นแทน?'
    case 'history': return 'ประวัติการแก้ไข'
    case 'rooms': return 'ผลจากห้อง'
    case 'conflicts': return 'ผลห้องและหลักต่างกัน'
    case 'pool': return 'สำรองที่มาแล้ว'
    case 'all-seats': return 'เลือกที่นั่งที่จะให้สำรองขึ้นแทน'
    case 'skip': return 'ข้ามการเช็กชื่อ?'
    case 'tools': return round.value ? round.value.name : 'ตัวเลือก'
    case 'close': return 'ปิดรอบเช็กชื่อ?'
    case 'delete': return 'ลบรอบเช็กชื่อ?'
    default: return ''
  }
})

const ROOM_TH: Record<RoomStatus, string> = {
  present: 'มา',
  absent: 'ขาด',
  leave: 'ลา',
  activity: 'กิจกรรม',
}
const SEAT_TH: Record<SeatResultValue, string> = {
  found: 'พบ',
  recheck: 'รอตรวจ',
  missing: 'ไม่พบ',
}
const BLOCKER_TH: Record<string, string> = {
  seat_without_owner: 'มีที่นั่งที่ยังไม่มีเจ้าของ',
  seat_unchecked: 'ยังตรวจที่นั่งไม่ครบทุกที่',
  seat_recheck_pending: 'ยังมีที่นั่งที่รอตรวจอีกครั้ง',
  round_not_open: 'รอบเช็กชื่อยังไม่เปิด',
  rooms_not_submitted: 'ยังมีห้องที่ยังไม่ได้ส่งยอด',
  rows_not_submitted: 'ยังมีหลักที่ยังไม่ได้ส่งยอด',
}

function roomStatusLabel(status: RoomStatus | null): string {
  return status ? ROOM_TH[status] : 'ยังไม่เช็ก'
}
function seatResultLabel(result: SeatResultValue | null): string {
  return result ? SEAT_TH[result] : 'รอตรวจ'
}
function seatByOwner(personKey: string): CheckinSeat | undefined {
  return seats.value.find((s) => s.owner_key === personKey)
}
function seatByKey(key: string): CheckinSeat | null {
  return seats.value.find((s) => s.key === key) ?? null
}
function personSubtitle(p: CheckinPerson): string {
  if (p.is_reserve) {
    const active = p.active_seat_key ? seatByKey(p.active_seat_key) : null
    return active
      ? `สำรอง · ขึ้นแทน ${active.label} (${p.active_coverage_status === 'confirmed' ? 'เข้าที่แล้ว' : 'รอเข้าที่'})`
      : 'สำรอง'
  }
  const seat = seatByOwner(p.key)
  return seat ? `${seat.label} · ตัวจริง` : 'เช็กชื่อตามห้อง'
}
function seatSubtitle(s: CheckinSeat): string {
  const room = s.owner_room_status ? ROOM_TH[s.owner_room_status] : 'ยังไม่เช็ก'
  const conflict = conflicts.value.some((c) => c.seat_key === s.key)
  return `${s.owner_room} · ห้อง ${room}${conflict ? ' · ผลต่างกัน' : ''}`
}
function personTone(p: CheckinPerson): string {
  const st = p.room_result?.status
  if (!st) return ''
  if (st === 'present') return 'good'
  if (st === 'absent') return 'bad'
  return 'other'
}
function seatTone(s: CheckinSeat): string {
  if (s.seat_result === 'found') return 'good'
  if (s.seat_result === 'missing') return 'bad'
  if (s.seat_result === 'recheck') return 'other'
  return ''
}
function syncText(key: string): string {
  const st = saving.value[key]
  if (st === 'saving') return 'กำลังส่ง…'
  if (st === 'saved') return 'บันทึกแล้ว'
  if (st === 'error') return `ส่งไม่สำเร็จ: ${saveError.value[key] ?? 'ลองใหม่'}`
  return ''
}
function errorText(e: unknown): string {
  if (e && typeof e === 'object' && 'message' in e && typeof (e as { message?: unknown }).message === 'string') {
    return (e as { message: string }).message
  }
  return 'ทำรายการไม่สำเร็จ'
}
function showToast(text: string) {
  toast.value = text
  if (toastTimer) window.clearTimeout(toastTimer)
  toastTimer = window.setTimeout(() => (toast.value = ''), 3200)
}
function formatDay(value: string | null | undefined): string {
  if (!value) return ''
  const d = new Date(value)
  if (Number.isNaN(d.getTime())) return ''
  return new Intl.DateTimeFormat('th-TH', { day: 'numeric', month: 'short' }).format(d)
}
function formatDate(value: string | null | undefined): string {
  if (!value) return ''
  const d = new Date(value)
  if (Number.isNaN(d.getTime())) return ''
  return new Intl.DateTimeFormat('th-TH', { day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit' }).format(d)
}
function historyText(h: { type: string; seat_label?: string | null; actor_name?: string | null; reason?: string | null; old_value?: unknown; new_value?: unknown }): string {
  const who = h.actor_name ? ` · ${h.actor_name}` : ''
  const reason = h.reason ? ` · ${h.reason}` : ''
  const seat = h.seat_label ? `${h.seat_label} · ` : ''
  const val = (v: unknown): string => {
    if (v == null) return ''
    if (typeof v === 'string') {
      try {
        const parsed = JSON.parse(v) as Record<string, unknown>
        return String(parsed.status ?? parsed.result ?? v)
      } catch {
        return v
      }
    }
    if (typeof v === 'object') {
      const o = v as Record<string, unknown>
      return String(o.status ?? o.result ?? '')
    }
    return String(v)
  }
  const from = val(h.old_value)
  const to = val(h.new_value)
  const change = to ? `${from ? from + ' → ' : ''}${to}` : ''
  switch (h.type) {
    case 'room_roster_synced': return 'เติมรายชื่อทั้งห้องจากทะเบียน PIRIvoice'
    case 'room_result': return `ผลห้อง ${change}${who}${reason}`
    case 'seat_result': return `${seat}ผลหลัก ${change}${who}${reason}`
    case 'room_submitted': return `ส่งยอดห้อง ${change}${who}`
    case 'row_submitted': return `ส่งยอดหลัก ${change}${who}`
    case 'room_unlocked': return `เปิดแก้ยอดห้อง ${change}${who}`
    case 'row_unlocked': return `เปิดแก้ยอดหลัก ${change}${who}`
    case 'coverage_assigned': return `${seat}มอบหมายผู้แทน${who}`
    case 'coverage_confirm': return `${seat}ยืนยันผู้แทนเข้าที่${who}`
    case 'coverage_cancel': return `${seat}ยกเลิกผู้แทน${who}${reason}`
    case 'coverage_release': return `${seat}คืนที่${who}${reason}`
    case 'owner_returned': return `${seat}ตัวจริงกลับมา${who}${reason}`
    case 'round_released': return `ปล่อยขึ้นแสตน${who}`
    case 'round_closed': return `ปิดรอบ${who}`
    case 'checkin_skipped': return `ข้ามการเช็กชื่อ · ถือว่าทุกคนมา${who}`
    default: return `${h.type}${who}`
  }
}

function applyDefaults() {
  // ห้ามเลือกห้อง/หลักบนสุดให้อัตโนมัติ — ผู้เช็กต้องเลือกเองก่อนเริ่มเช็กชื่อ
  // ถ้า groupKey ไม่มีอยู่แล้วให้เคลียร์เป็น '' เพื่อแสดงหน้าเลือกห้อง/เลือกหลัก
  const d = detail.value
  if (!d) return
  if (phase.value === 0) {
    if (groupKey.value && !d.rooms.some((r) => r.key === groupKey.value)) groupKey.value = ''
  } else if (phase.value === 1) {
    if (groupKey.value && !d.rows.some((r) => r.key === groupKey.value)) groupKey.value = ''
  }
}

function setUrl() {
  void router.replace({
    query: {
      ...route.query,
      phase: String(phase.value),
    },
  })
}

function applyRoundDetail(next: CheckinRoundDetail): void {
  if (next.round.id !== roundId.value) return
  const previous = detail.value?.round
  if (previous?.id === next.round.id && previous.version > next.round.version) return
  detail.value = next
  if (next.round.mode === 'reserve_only') phase.value = 2
  applyDefaults()
}

async function loadDetail(showLoading = false): Promise<void> {
  if (!roundId.value) {
    detail.value = null
    error.value = 'ไม่พบรอบเช็กชื่อ'
    loading.value = false
    return
  }
  if (showLoading) loading.value = true
  try {
    applyRoundDetail(await checkinApi.getCheckinRound(eventId.value, roundId.value))
    error.value = ''
  } catch (e) {
    const msg = errorText(e)
    if (showLoading || !detail.value) error.value = msg
    else showToast(msg)
  } finally {
    loading.value = false
  }
}

async function reload(): Promise<void> {
  await loadDetail()
}

async function quietRefresh(): Promise<void> {
  if (!roundId.value || busy.value || document.visibilityState !== 'visible') return
  try {
    applyRoundDetail(await checkinApi.getCheckinRound(eventId.value, roundId.value))
  } catch {
    /* keep the last confirmed read model; every command re-checks on the server */
  }
}

function onVisibility() {
  if (document.visibilityState === 'visible') void quietRefresh()
}

onMounted(async () => {
  loading.value = true
  loadOfflineDrafts()
  const qp = Number(route.query.phase)
  if (qp === 0 || qp === 1 || qp === 2) phase.value = qp
  const qRoom = String(route.query.room ?? '')
  if (qRoom) groupKey.value = qRoom
  await loadDetail(true)
  initialised = true
  pollTimer = window.setInterval(() => void quietRefresh(), 5000)
  document.addEventListener('visibilitychange', onVisibility)
  window.addEventListener('online', onOnline)
})

onBeforeUnmount(() => {
  if (pollTimer) window.clearInterval(pollTimer)
  if (toastTimer) window.clearTimeout(toastTimer)
  document.removeEventListener('visibilitychange', onVisibility)
  window.removeEventListener('online', onOnline)
})

watch(phase, () => {
  q.value = ''
  only.value = false
  applyDefaults()
  if (initialised) setUrl()
})

function goPhase(p: 0 | 1 | 2) {
  if (reserveOnly.value && p !== 2) return
  sheet.value = null
  phase.value = p
  groupKey.value = ''
  applyDefaults()
  window.scrollTo(0, 0)
}


const scopeKeyOptions = computed(() => {
  if (scopeKind.value === 'room') return rooms.value.map((r) => ({ key: r.key, label: r.key }))
  if (scopeKind.value === 'row') return rows.value.map((r) => ({ key: r.key, label: r.label }))
  return []
})

function scopeErrorText(e: unknown): string {
  const msg = (e as { response?: { data?: { detail?: unknown } } })?.response?.data?.detail
  if (typeof msg === 'string') return msg
  return e instanceof Error ? e.message : 'ดำเนินการไม่สำเร็จ'
}

async function loadScopes(): Promise<void> {
  if (!roundId.value) return
  try {
    scopeData.value = await checkinApi.listCheckinScopes(eventId.value, roundId.value)
  } catch (e) {
    scopeError.value = scopeErrorText(e)
  }
}

function openScopes(): void {
  scopeError.value = ''
  scopeUserId.value = null
  scopeKind.value = 'event'
  scopeKey.value = ''
  scopeCanRelease.value = false
  openSheet({ type: 'scopes' })
  void loadScopes()
}

function setScopeKind(kind: 'event' | 'room' | 'row'): void {
  scopeKind.value = kind
  scopeKey.value = ''
}

async function submitScope(): Promise<void> {
  if (!roundId.value || scopeBusy.value) return
  if (!scopeUserId.value) { scopeError.value = 'เลือกผู้ใช้ก่อน'; return }
  const key = scopeKind.value === 'event' ? '' : scopeKey.value
  if (scopeKind.value !== 'event' && !key) { scopeError.value = 'เลือกขอบเขตก่อน'; return }
  scopeBusy.value = true
  scopeError.value = ''
  try {
    await checkinApi.grantCheckinScope(eventId.value, roundId.value, {
      user_id: scopeUserId.value, kind: scopeKind.value, scope_key: key,
      can_release: scopeKind.value === 'event' && scopeCanRelease.value,
    })
    await loadScopes()
    showToast('ให้สิทธิ์แล้ว')
  } catch (e) {
    scopeError.value = scopeErrorText(e)
  } finally {
    scopeBusy.value = false
  }
}

async function removeScope(s: checkinApi.CheckinScopeRow): Promise<void> {
  if (!roundId.value || scopeBusy.value) return
  scopeBusy.value = true
  scopeError.value = ''
  try {
    await checkinApi.revokeCheckinScope(eventId.value, roundId.value, {
      user_id: s.user_id, kind: s.kind, scope_key: s.scope_key,
    })
    await loadScopes()
    showToast('ถอดสิทธิ์แล้ว')
  } catch (e) {
    scopeError.value = scopeErrorText(e)
  } finally {
    scopeBusy.value = false
  }
}

function scopeKindLabel(kind: string): string {
  return kind === 'event' ? 'ทั้งงาน' : kind === 'room' ? 'ห้อง' : 'หลัก'
}

function scopeTargetLabel(s: checkinApi.CheckinScopeRow): string {
  if (s.kind === 'event') return s.can_release ? 'ทั้งงาน · ปล่อยขึ้นแสตนได้' : 'ทั้งงาน'
  if (s.kind === 'room') return `ห้อง ${s.scope_key}`
  const row = rows.value.find((r) => r.key === s.scope_key)
  return row ? row.label : s.scope_key
}

function openSheet(s: Sheet) {
  reasonText.value = ''
  activityText.value = ''
  sheet.value = s
}
function closeSheet() {
  if (busy.value) return
  sheet.value = null
}
function openEditPerson(p: CheckinPerson) {
  if (closed.value) return
  openSheet({ type: 'edit-person', person: p })
  activityText.value = p.room_result?.activity ?? ''
}
function openEditSeat(s: CheckinSeat) {
  if (closed.value) return
  openSheet({ type: 'edit-seat', seat: s })
}
function openSeat(key: string) {
  reasonText.value = ''
  sheet.value = { type: 'seat', seatKey: key }
}
function openPick(seatKey: string) {
  sheet.value = { type: 'pick', seatKey }
}
function openArrival(seatKey: string) {
  sheet.value = { type: 'confirm-arrival', seatKey }
}
function openEnd(seatKey: string, mode: 'cancel' | 'return') {
  reasonText.value = ''
  sheet.value = { type: 'end', seatKey, mode }
}
function focusRoom(key: string) {
  closeSheet()
  phase.value = 0
  groupKey.value = key
  window.scrollTo(0, 0)
}
function focusRow(key: string) {
  closeSheet()
  phase.value = 1
  groupKey.value = key
  window.scrollTo(0, 0)
}
function openFromConflict(c: CheckinConflict) {
  if (c.seat_result === 'missing') openSeat(c.seat_key)
  else focusRow(`${c.stand_id}:${c.col_index}`)
}
function editCurrentGroup() {
  if (phase.value === 0 && selectedRoom.value) {
    sheet.value = { type: 'unlock-room', room: selectedRoom.value }
  } else if (phase.value === 1 && selectedRow.value) {
    sheet.value = { type: 'unlock-row', row: selectedRow.value }
  }
}
function gotoRoomFromResults(key: string) {
  focusRoom(key)
}

function selectGroup(kind: 'room' | 'row', key: string) {
  if (kind === 'room') phase.value = 0
  else phase.value = 1
  groupKey.value = key
  sheet.value = null
  q.value = ''
  only.value = false
  window.scrollTo(0, 0)
}

function nextGroup() {
  if (phase.value === 0) {
    const list = rooms.value
    const currentIndex = list.findIndex((r) => r.key === groupKey.value)
    const next = list.find((r, i) => !r.submitted && i > currentIndex) ??
      list.find((r) => !r.submitted)
    if (next) {
      groupKey.value = next.key
      q.value = ''
      only.value = false
      window.scrollTo(0, 0)
    }
  } else {
    const list = rows.value
    const currentIndex = list.findIndex((r) => r.key === groupKey.value)
    const next = list.find((r, i) => !r.submitted && i > currentIndex) ??
      list.find((r) => !r.submitted)
    if (next) {
      groupKey.value = next.key
      q.value = ''
      only.value = false
      window.scrollTo(0, 0)
    }
  }
}

function toggleOnly() {
  only.value = !only.value
  if (only.value) q.value = ''
}

function requireReasonIfSubmitted(): string | null {
  if (groupSubmitted.value && !reasonText.value.trim()) {
    showToast('การแก้หลังส่งยอดต้องระบุเหตุผล')
    return null
  }
  return reasonText.value.trim() || null
}

function draftStorageKey(): string {
  return `pixel-checkin-drafts:${eventId.value}:${roundId.value ?? 'none'}`
}

function persistOfflineDrafts(): void {
  try {
    const list = Object.values(offlineDrafts.value)
    if (list.length) localStorage.setItem(draftStorageKey(), JSON.stringify(offlineDrafts.value))
    else localStorage.removeItem(draftStorageKey())
  } catch {
    /* localStorage unavailable — keep in-memory drafts only */
  }
}

function loadOfflineDrafts(): void {
  offlineDrafts.value = {}
  if (!roundId.value) return
  try {
    const raw = localStorage.getItem(draftStorageKey())
    if (!raw) return
    const parsed = JSON.parse(raw) as Record<string, OfflineDraft>
    if (parsed && typeof parsed === 'object') offlineDrafts.value = parsed
  } catch {
    offlineDrafts.value = {}
  }
}

function isNetworkFailure(e: unknown): boolean {
  if (typeof navigator !== 'undefined' && navigator.onLine === false) return true
  if (!e || typeof e !== 'object') return false
  return !('status' in e && typeof e.status === 'number') && !('response' in e && e.response)
}

function draftFn(d: OfflineDraft): () => Promise<void> {
  return async () => {
    if (!roundId.value) throw new Error('ไม่มีรอบเช็กชื่อ')
    if (d.kind === 'room') {
      await checkinApi.recordRoomResult(eventId.value, roundId.value, { ...d.body, offline_replay: true })
    } else {
      await checkinApi.recordSeatResult(eventId.value, roundId.value, { ...d.body, offline_replay: true })
    }
    sheet.value = null
    reasonText.value = ''
  }
}

async function guarded(key: string, fn: () => Promise<void>, draft?: OfflineDraft) {
  saving.value = { ...saving.value, [key]: 'saving' }
  saveError.value = { ...saveError.value, [key]: '' }
  try {
    await fn()
    if (offlineDrafts.value[key]) {
      const next = { ...offlineDrafts.value }
      delete next[key]
      offlineDrafts.value = next
      persistOfflineDrafts()
    }
    saving.value = { ...saving.value, [key]: 'saved' }
    retries.delete(key)
    await loadDetail()
    window.setTimeout(() => {
      if (saving.value[key] === 'saved') {
        const next = { ...saving.value }
        delete next[key]
        saving.value = next
      }
    }, 1800)
  } catch (e) {
    const msg = errorText(e)
    if (e && typeof e === 'object' && 'status' in e && e.status === 409) {
      const pending = { ...offlineDrafts.value }
      delete pending[key]
      offlineDrafts.value = pending
      persistOfflineDrafts()
      const saves = { ...saving.value }
      delete saves[key]
      saving.value = saves
      retries.delete(key)
      sheet.value = null
      showToast(msg)
      await loadDetail()
      return
    }
    saving.value = { ...saving.value, [key]: 'error' }
    saveError.value = { ...saveError.value, [key]: msg }
    if (draft && isNetworkFailure(e)) {
      // Keep the unsent change (same request_id => server idempotency) so it
      // survives reload and blocks submitting totals until it is synced.
      offlineDrafts.value = { ...offlineDrafts.value, [key]: draft }
      persistOfflineDrafts()
      retries.set(key, () => guarded(key, draftFn(draft), draft))
    } else {
      if (offlineDrafts.value[key]) {
        const next = { ...offlineDrafts.value }
        delete next[key]
        offlineDrafts.value = next
        persistOfflineDrafts()
      }
      retries.set(key, () => guarded(key, fn, draft))
    }
    showToast(msg)
    if (msg.includes('อีกเครื่อง') || msg.includes('โหลดใหม่')) {
      await loadDetail()
    }
  }
}

async function retryKey(key: string) {
  const fn = retries.get(key)
  if (fn) await fn()
}

async function retryDraft(d: OfflineDraft) {
  const existing = offlineDrafts.value[d.key]
  if (!existing) return
  await guarded(d.key, draftFn(existing), existing)
}

async function retryAllDrafts() {
  for (const d of Object.values({ ...offlineDrafts.value })) {
    if (offlineDrafts.value[d.key]) await retryDraft(d)
  }
}

function onOnline() {
  if (Object.keys(offlineDrafts.value).length) void retryAllDrafts()
}

async function setRoom(person: CheckinPerson, status: RoomStatus | 'unchecked', reason: string | null) {
  if (!roundId.value || closed.value) return
  if (groupSubmitted.value && !reason) {
    showToast('การแก้หลังส่งยอดต้องระบุเหตุผล')
    return
  }
  const key = `person:${person.key}`
  const revision = person.room_revision ?? person.room_result?.revision ?? 0
  const activity = status === 'activity' ? activityText.value.trim() : null
  if (status === 'activity' && !activity) {
    showToast('ระบุปลายทางกิจกรรมก่อนบันทึก')
    return
  }
  const body = {
    person_key: person.key,
    status,
    activity,
    expected_revision: revision,
    request_id: checkinApi.newRequestId(),
    reason,
  }
  const draft: OfflineDraft = { key, kind: 'room', label: person.name, body }
  await guarded(key, async () => {
    await checkinApi.recordRoomResult(eventId.value, roundId.value!, body)
    sheet.value = null
    reasonText.value = ''
  }, draft)
}

async function setSeat(seat: CheckinSeat, result: SeatResultValue | 'unchecked', reason: string | null) {
  if (!roundId.value || closed.value) return
  if (groupSubmitted.value && !reason) {
    showToast('การแก้หลังส่งยอดต้องระบุเหตุผล')
    return
  }
  const key = `seat:${seat.key}`
  const revision = seat.seat_revision
  const body = {
    seat_key: seat.key,
    result,
    expected_revision: revision,
    request_id: checkinApi.newRequestId(),
    reason,
  }
  const draft: OfflineDraft = { key, kind: 'seat', label: seat.label, body }
  await guarded(key, async () => {
    await checkinApi.recordSeatResult(eventId.value, roundId.value!, body)
    sheet.value = null
    reasonText.value = ''
  }, draft)
}

async function quickPerson(person: CheckinPerson) {
  if (closed.value) return
  if (groupSubmitted.value) {
    openEditPerson(person)
    return
  }
  await setRoom(person, 'present', null)
}

async function quickSeat(seat: CheckinSeat) {
  if (closed.value) return
  if (groupSubmitted.value) {
    openEditSeat(seat)
    return
  }
  await setSeat(seat, 'found', null)
}

async function chooseRoomStatus(status: RoomStatus | 'unchecked') {
  const p = editPerson.value
  if (!p) return
  const reason = requireReasonIfSubmitted()
  if (groupSubmitted.value && reason === null) return
  await setRoom(p, status, reason)
}

async function chooseSeatResult(result: SeatResultValue | 'unchecked') {
  const s = editSeat.value
  if (!s) return
  const reason = requireReasonIfSubmitted()
  if (groupSubmitted.value && reason === null) return
  await setSeat(s, result, reason)
}

function openReview() {
  if (closed.value || groupSubmitted.value) return
  if (remainingCount.value > 0) {
    showToast(`ยังเช็กไม่ครบ เหลือ ${remainingCount.value} รายการ`)
    return
  }
  if (unsyncedCount.value > 0) {
    showToast(`ยังมีรายการค้างส่ง ${unsyncedCount.value} รายการ กรุณาลองใหม่ก่อนส่งยอด`)
    return
  }
  if (phase.value === 0 && selectedRoom.value) {
    sheet.value = { type: 'review-room', room: selectedRoom.value }
  } else if (phase.value === 1 && selectedRow.value) {
    sheet.value = { type: 'review-row', row: selectedRow.value }
  }
}

async function submitGroup(kind: 'room' | 'row') {
  if (!roundId.value || busy.value) return
  if (unsyncedCount.value > 0) {
    showToast('ยังมีรายการค้างส่ง กรุณาลองใหม่ก่อนส่งยอด')
    return
  }
  busy.value = true
  try {
    await checkinApi.submitCheckinScope(eventId.value, roundId.value, {
      kind,
      scope_key: groupKey.value,
      action: 'submit',
      request_id: checkinApi.newRequestId(),
    })
    sheet.value = null
    showToast(kind === 'room' ? `ส่งยอดห้อง ${groupKey.value} แล้ว` : `ส่งยอดหลัก ${selectedRow.value?.col_label ?? selectedRow.value?.row_label ?? ''} แล้ว`)
    await loadDetail()
    if (kind === 'room') {
      if (roomDone.value) {
        if (!rowsDone.value) {
          phase.value = 1
          groupKey.value = ''
          applyDefaults()
          window.scrollTo(0, 0)
        } else {
          phase.value = 2
          window.scrollTo(0, 0)
        }
      } else {
        nextGroup()
      }
    } else if (rowsDone.value) {
      phase.value = 2
    } else {
      nextGroup()
    }
  } catch (e) {
    showToast(errorText(e))
    await loadDetail()
  } finally {
    busy.value = false
  }
}

async function unlockGroup(kind: 'room' | 'row') {
  if (!roundId.value || busy.value) return
  busy.value = true
  try {
    await checkinApi.submitCheckinScope(eventId.value, roundId.value, {
      kind,
      scope_key: groupKey.value,
      action: 'unlock',
      request_id: checkinApi.newRequestId(),
    })
    sheet.value = null
    showToast('เปิดแก้ไขแล้ว · ผลที่บันทึกไว้ยังอยู่ครบ')
    await loadDetail()
  } catch (e) {
    showToast(errorText(e))
  } finally {
    busy.value = false
  }
}

async function syncRoomRoster() {
  if (!roundId.value || busy.value) return
  busy.value = true
  try {
    const result = await checkinApi.syncCheckinRoomRoster(eventId.value, roundId.value)
    await loadDetail()
    phase.value = 0
    sheet.value = null
    showToast(result.added
      ? `เติม ${result.added} คน${result.reopened_rooms ? ` · ส่งยอดใหม่ ${result.reopened_rooms} ห้อง` : ''}`
      : 'รายชื่อทั้งห้องครบแล้ว')
  } catch (e) {
    showToast(errorText(e))
  } finally {
    busy.value = false
  }
}

async function openRound() {
  if (!roundId.value || busy.value) return
  busy.value = true
  try {
    await checkinApi.openCheckinRound(eventId.value, roundId.value)
    await loadDetail()
    const reserve = detail.value?.round.mode === 'reserve_only'
    phase.value = reserve ? 2 : 0
    showToast(reserve ? 'เปิดรอบจัดสำรองแล้ว' : 'เปิดรอบเช็กชื่อแล้ว')
  } catch (e) {
    showToast(errorText(e))
  } finally {
    busy.value = false
  }
}

async function confirmAssign() {
  const seat = assignSeat.value
  const reserve = assignReserve.value
  if (!seat || !reserve || !roundId.value || busy.value) return
  busy.value = true
  try {
    let target = seatByKey(seat.key) ?? seat
    if (target.coverage) {
      // Changing a substitute ends the old assignment first so the old
      // operator loses the seat immediately, then assigns the new one.
      await checkinApi.transitionCheckinCoverage(eventId.value, roundId.value, target.coverage.id, {
        action: 'cancel',
        expected_version: target.coverage.version,
        request_id: checkinApi.newRequestId(),
        reason: 'เปลี่ยนผู้แทน',
      })
      await loadDetail()
      target = seatByKey(seat.key) ?? target
    }
    const version = detail.value?.round.version
    if (!version) throw new Error('โหลดข้อมูลรอบใหม่ไม่สำเร็จ')
    await checkinApi.assignCheckinCoverage(eventId.value, roundId.value, {
      seat_key: target.key,
      substitute_key: reserve.key,
      expected_version: version,
      request_id: checkinApi.newRequestId(),
    })
    await reload()
    sheet.value = { type: 'seat', seatKey: seat.key }
    showToast(
      reserveOnly.value
        ? 'ให้สำรองขึ้นแทนแล้ว · เข้าที่ทันที'
        : 'มอบหมายแล้ว · รอพี่หลักยืนยันเห็นคนแทน',
    )
  } catch (e) {
    showToast(errorText(e))
    await loadDetail()
    sheet.value = { type: 'seat', seatKey: seat.key }
  } finally {
    busy.value = false
  }
}

async function confirmArrival() {
  const seat = arrivalSeat.value
  if (!seat?.coverage || !roundId.value || busy.value) return
  busy.value = true
  try {
    await checkinApi.transitionCheckinCoverage(eventId.value, roundId.value, seat.coverage.id, {
      action: 'confirm',
      expected_version: seat.coverage.version,
      request_id: checkinApi.newRequestId(),
    })
    await reload()
    sheet.value = { type: 'seat', seatKey: seat.key }
    showToast(`${seat.label} · ยืนยันเข้าที่แล้ว`)
  } catch (e) {
    showToast(errorText(e))
    await loadDetail()
  } finally {
    busy.value = false
  }
}

function openSeatPicker() {
  seatPickQ.value = ''
  sheet.value = { type: 'all-seats' }
}

async function confirmSkip() {
  if (!roundId.value || busy.value) return
  busy.value = true
  try {
    await checkinApi.skipCheckinRound(eventId.value, roundId.value, checkinApi.newRequestId())
    sheet.value = null
    await loadDetail()
    phase.value = 2
    showToast('ข้ามการเช็กชื่อแล้ว · ถือว่าทุกคนมาและอยู่ครบ')
    window.scrollTo(0, 0)
  } catch (e) {
    showToast(errorText(e))
    await loadDetail()
  } finally {
    busy.value = false
  }
}

async function confirmEnd() {
  const seat = endSeat.value
  const mode = endMode.value
  if (!seat || !mode || !roundId.value || busy.value) return
  busy.value = true
  try {
    if (mode === 'return') {
      await checkinApi.returnCheckinOwner(eventId.value, roundId.value, {
        seat_key: seat.key,
        expected_revision: seat.seat_revision,
        expected_version: round.value!.version,
        request_id: checkinApi.newRequestId(),
        reason: reasonText.value.trim() || null,
      })
      showToast(`${seat.label} · พบตัวจริงภายหลังและคืนที่แล้ว`)
    } else if (seat.coverage) {
      await checkinApi.transitionCheckinCoverage(eventId.value, roundId.value, seat.coverage.id, {
        action: 'cancel',
        expected_version: seat.coverage.version,
        request_id: checkinApi.newRequestId(),
        reason: reasonText.value.trim() || 'ยกเลิกผู้แทน',
      })
      showToast(`${seat.label} · ยกเลิกผู้แทนแล้ว กลับไปรอคนแทน`)
    }
    sheet.value = null
    await reload()
  } catch (e) {
    showToast(errorText(e))
    await loadDetail()
  } finally {
    busy.value = false
  }
}

async function closeRound() {
  if (!roundId.value || busy.value) return
  busy.value = true
  try {
    await checkinApi.closeCheckinRound(eventId.value, roundId.value)
    sheet.value = null
    await reload()
    showToast('ปิดรอบแล้ว · ประวัติยังดูย้อนหลังได้')
  } catch (e) {
    showToast(errorText(e))
  } finally {
    busy.value = false
  }
}

async function deleteRound() {
  if (!roundId.value || busy.value) return
  busy.value = true
  try {
    await checkinApi.deleteCheckinRound(eventId.value, roundId.value)
    sheet.value = null
    showToast('ลบรอบแล้ว')
    await router.replace({ name: 'event-checkin', params: { eventId: eventId.value } })
  } catch (e) {
    showToast(errorText(e))
  } finally {
    busy.value = false
  }
}

function primaryDockLabel(): string {
  if (groupSubmitted.value) {
    if (phase.value === 0) {
      if (!roomDone.value) return 'ไปห้องที่เหลือ'
      return 'ไปตรวจตามหลัก'
    }
    return rowsDone.value ? 'สรุปยอด' : 'ไปหลักที่เหลือ'
  }
  return phase.value === 0 ? `ส่งยอดห้อง ${groupKey.value}` : `ส่งยอดหลัก ${selectedRow.value?.col_label ?? selectedRow.value?.row_label ?? ''}`
}

function primaryDock() {
  if (groupSubmitted.value) {
    if (phase.value === 0) {
      if (!roomDone.value) {
        nextGroup()
      } else if (!rowsDone.value) {
        phase.value = 1
        groupKey.value = ''
        applyDefaults()
        window.scrollTo(0, 0)
      } else {
        phase.value = 2
        window.scrollTo(0, 0)
      }
    } else if (rowsDone.value) {
      phase.value = 2
      window.scrollTo(0, 0)
    } else {
      nextGroup()
    }
    return
  }
  openReview()
}

const primaryDisabled = computed(() => {
  if (closed.value) return true
  if (groupSubmitted.value) return false
  return remainingCount.value > 0 || unsyncedCount.value > 0
})
</script>

<template>
  <div class="final-checkin">
    <div class="row between title">
      <RouterLink :to="{ name: 'event-checkin', params: { eventId } }" class="smallbtn" aria-label="กลับรายการรอบเช็กชื่อ">
        <PixelIcon name="left" />
      </RouterLink>
      <h1>เช็กชื่อ</h1>
      <small class="grow roundname">
        {{ round?.name ?? 'ยังไม่มีรอบ' }}<template v-if="round?.created_at"> · {{ formatDay(round.created_at) }}</template>
      </small>
      <button type="button" class="smallbtn" aria-label="ตัวเลือก" @click="openSheet({ type: 'tools' })">
        <PixelIcon name="more" />
      </button>
    </div>

    <div v-if="loading" class="card pad center muted">กำลังโหลดรอบเช็กชื่อ…</div>
    <div v-else-if="error" class="card pad">
      <h2>โหลดข้อมูลไม่สำเร็จ</h2>
      <p class="muted">{{ error }}</p>
      <button type="button" class="primary full" @click="loadDetail(true)">ลองใหม่</button>
      <RouterLink class="outline full backbtn" :to="{ name: 'event-checkin', params: { eventId } }">กลับรายการรอบ</RouterLink>
    </div>

    <template v-else-if="!detail || !round">
      <div class="card pad">
        <h2>ไม่พบรอบเช็กชื่อนี้</h2>
        <p class="muted">รอบอาจถูกลบหรือบัญชีนี้ไม่มีสิทธิ์เข้าถึง</p>
        <RouterLink class="primary full" :to="{ name: 'event-checkin', params: { eventId } }">กลับรายการรอบ</RouterLink>
      </div>
    </template>

    <template v-else>
      <div v-if="!reserveOnly" class="steps" role="tablist" aria-label="ขั้นตอนเช็กชื่อ">
        <button type="button" :class="{ active: phase === 0, finished: phase !== 0 && roomDone }" @click="goPhase(0)">
          <i><PixelIcon v-if="phase !== 0 && roomDone" name="check" /><template v-else>1</template></i>ตามห้อง
        </button>
        <button type="button" :class="{ active: phase === 1, finished: phase !== 1 && rowsDone }" @click="goPhase(1)">
          <i><PixelIcon v-if="phase !== 1 && rowsDone" name="check" /><template v-else>2</template></i>ตามหลัก
        </button>
        <button type="button" :class="{ active: phase === 2, finished: phase !== 2 && !!summary?.complete }" @click="goPhase(2)">
          <i><PixelIcon v-if="phase !== 2 && summary?.complete" name="check" /><template v-else>3</template></i>สรุปยอด
        </button>
      </div>
      <div v-else class="card pad modenote" role="status">
        <strong>โหมดจัดสำรองอย่างเดียว</strong>
        <p class="muted small">ทุกคนถือว่ามาและอยู่ครบทุกที่นั่ง · เลือกที่นั่งที่ต้องการให้สำรองขึ้นแทนได้เลย</p>
      </div>

      <div v-if="closed" class="card pad closednote">
        <strong>รอบนี้ปิดแล้ว</strong>
        <p class="muted">ข้อมูลย้อนหลังอ่านได้ แต่แก้ผลหรือจัดผู้แทนไม่ได้แล้ว</p>
      </div>

      <div v-if="round.state === 'draft'" class="card pad">
        <div class="row between">
          <h2>รอบร่าง · {{ round.name }}</h2>
          <span class="tag gray">ยังไม่เปิด</span>
        </div>
        <p class="muted">
          ตรึงรายชื่อ {{ round.meta.rosters ?? people.filter((p) => !p.is_reserve).length }} ที่ ·
          สำรอง {{ round.meta.reserves ?? people.filter((p) => p.is_reserve).length }} คน
          <template v-if="round.meta.physical_seats"> · ผังรวม {{ round.meta.physical_seats }} ที่</template>
        </p>
        <div v-if="round.meta.warnings?.length" class="box">
          <strong>ตรวจก่อนเริ่ม {{ round.meta.warnings.length }} รายการ</strong>
          <p v-for="w in round.meta.warnings" :key="w.code + (w.ref ?? '')" class="muted">· {{ w.message }}</p>
        </div>
        <p class="muted small">เมื่อเปิดรอบแล้ว รายชื่อและเจ้าของที่นั่ง ณ ตอนนี้จะถูกตรึงไว้ ไม่เปลี่ยนตามการแก้ผังภายหลัง</p>
        <button
          v-if="access?.can_release_round"
          type="button"
          class="primary full"
          :disabled="busy"
          @click="openRound"
        >
          {{ reserveOnly ? 'เปิดรอบจัดสำรอง' : 'เปิดรอบเช็กชื่อ' }}
        </button>
        <p v-else class="muted">ต้องมีสิทธิ์ผู้ควบคุมรอบจึงจะเปิดรอบได้</p>
      </div>

      <!-- Room / row focus entry -->
      <template v-else-if="phase !== 2 && round.state === 'open'">
        <template v-if="!groupSelected">
          <div class="card pad chooserhead">
            <h2>{{ phase === 1 ? 'เลือกหลักที่จะตรวจ' : 'เลือกห้องที่จะเช็ก' }}</h2>
            <p class="muted">
              {{ phase === 1
                ? 'กดเลือกหลักก่อน ระบบจะยังไม่เริ่มตรวจจนกว่าจะเลือก'
                : 'กดเลือกห้องก่อน ระบบจะยังไม่เริ่มเช็กจนกว่าจะเลือก' }}
            </p>
          </div>
          <div class="card chooserlist">
            <template v-if="phase === 0">
              <button
                v-for="r in rooms"
                :key="r.key"
                type="button"
                class="line"
                @click="selectGroup('room', r.key)"
              >
                <span class="grow">{{ r.key }}<small>{{ r.total }} คน · เช็กแล้ว {{ r.total - r.counts.unchecked }}/{{ r.total }}</small></span>
                <span class="tag" :class="r.submitted ? '' : 'gray'">{{ r.submitted ? 'ส่งแล้ว' : 'กำลังเช็ก' }}</span>
                <span class="chev"><PixelIcon name="right" /></span>
              </button>
              <p v-if="rooms.length === 0" class="muted pad">ไม่มีห้องให้เช็กในรอบนี้</p>
            </template>
            <template v-else>
              <button
                v-for="r in rows"
                :key="r.key"
                type="button"
                class="line"
                @click="selectGroup('row', r.key)"
              >
                <span class="grow">{{ r.label }}<small>{{ standCount > 1 ? r.stand_name + ' · ' : '' }}ตรวจแล้ว {{ r.required - r.counts.none }}/{{ r.required }} ที่</small></span>
                <span class="tag" :class="r.submitted ? '' : 'gray'">{{ r.submitted ? 'ส่งแล้ว' : 'กำลังตรวจ' }}</span>
                <span class="chev"><PixelIcon name="right" /></span>
              </button>
              <p v-if="rows.length === 0" class="muted pad">ไม่มีหลักให้ตรวจในรอบนี้</p>
            </template>
          </div>
        </template>
        <div v-else class="maincols">
          <section>
            <div class="card firstcard">
              <div class="row between toprow">
                <button type="button" class="groupselect" @click="openSheet({ type: 'group' })">
                  {{ groupTitle }} <PixelIcon name="down" />
                </button>
                <span v-if="groupSubmitted" class="tag">ส่งยอดแล้ว</span>
                <span v-else class="muted">เช็กแล้ว <b>{{ checkedCount }} / {{ teamTotal }}</b></span>
              </div>
              <div class="meter"><div :style="{ width: progressPct + '%' }"></div></div>
              <div class="row numbers">
                <span v-for="n in currentNumbers" :key="n.label">{{ n.label }} <b>{{ n.value }}</b></span>
              </div>
              <button
                v-if="phase === 0 && access?.can_release_round"
                type="button"
                class="line"
                :disabled="busy"
                @click="syncRoomRoster"
              >
                <PixelIcon name="people" /> เติมรายชื่อทั้งห้อง
              </button>
            </div>

            <p v-if="phase === 1" class="muted hint">
              <PixelIcon name="people" /> ผลห้องใช้ประกอบการตรวจ กด “พบ” เมื่อเห็นตัวจริงที่ที่นั่ง
            </p>

            <div class="row searchbar">
              <label class="find grow">
                <PixelIcon name="search" />
                <input v-model="q" type="search" :placeholder="searchPlaceholder" aria-label="ค้นหาในรายการ" />
              </label>
              <button type="button" class="outline" :class="{ selected: only }" @click="toggleOnly">
                ยังไม่ครบ {{ remainingCount }}
              </button>
            </div>

            <div class="desktopnote">
              <button type="button" class="line" @click="openSheet({ type: 'group' })">
                <PixelIcon name="list" /><span class="grow">{{ phase === 1 ? 'ดูทุกหลัก' : 'ดูทุกห้อง' }}</span>
                <span v-if="phase === 0" class="muted small">{{ rooms.length }} ห้อง</span>
                <span v-else class="muted small">{{ rows.length }} หลัก</span>
              </button>
              <button type="button" class="line" @click="openSheet({ type: 'history' })">
                <PixelIcon name="clock" /><span class="grow">ประวัติการแก้ไข</span>
              </button>
            </div>
          </section>

          <section>
            <div class="card listcard">
              <template v-if="phase === 0">
                <div v-for="p in visiblePeople" :key="p.key" class="person row">
                  <button type="button" class="grow name" :disabled="closed" @click="openEditPerson(p)">
                    <span class="num">{{ p.student_no ?? '—' }}</span>
                    <span class="grow">
                      {{ p.name }}
                      <small>{{ personSubtitle(p) }}<template v-if="syncText('person:' + p.key)"> · {{ syncText('person:' + p.key) }}</template></small>
                    </span>
                  </button>
                  <span v-if="saving['person:' + p.key] === 'error'" class="retry">
                    <button type="button" class="textbtn" @click="retryKey('person:' + p.key)">ลองใหม่</button>
                  </span>
                  <template v-else>
                    <button
                      v-if="!p.room_result"
                      type="button"
                      class="status plain"
                      :disabled="closed"
                      :aria-label="'ยืนยันมา ' + p.name"
                      @click="quickPerson(p)"
                    >
                      <PixelIcon name="check" />มา
                    </button>
                    <button
                      v-else
                      type="button"
                      class="status"
                      :class="personTone(p)"
                      :disabled="closed"
                      :aria-label="'แก้สถานะ ' + p.name"
                      @click="openEditPerson(p)"
                    >
                      <PixelIcon v-if="p.room_result.status === 'present'" name="check" />
                      {{ p.room_result.status === 'activity' ? 'กิจกรรม · ' + (p.room_result.activity ?? '') : roomStatusLabel(p.room_result.status) }}
                      <PixelIcon name="down" />
                    </button>
                    <button
                      type="button"
                      class="smallbtn muted"
                      :disabled="closed"
                      :aria-label="'สถานะอื่น ' + p.name"
                      @click="openEditPerson(p)"
                    >
                      <PixelIcon name="more" />
                    </button>
                  </template>
                </div>
              </template>
              <template v-else>
                <div v-for="s in visibleSeats" :key="s.key" class="person row">
                  <button type="button" class="grow name" :disabled="closed" @click="openEditSeat(s)">
                    <span class="num numseat">{{ s.owner_name ? s.label : '—' }}</span>
                    <span class="grow">
                      {{ s.coverage ? s.coverage.substitute_name : (s.owner_name ?? 'ไม่มีเจ้าของ') }}
                      <small>
                        <template v-if="s.coverage">แทน {{ s.owner_name }} · {{ seatResultLabel(s.seat_result) }}</template>
                        <template v-else>{{ seatSubtitle(s) }}</template>
                        <template v-if="syncText('seat:' + s.key)"> · {{ syncText('seat:' + s.key) }}</template>
                      </small>
                    </span>
                  </button>
                  <span v-if="saving['seat:' + s.key] === 'error'" class="retry">
                    <button type="button" class="textbtn" @click="retryKey('seat:' + s.key)">ลองใหม่</button>
                  </span>
                  <template v-else>
                    <button
                      v-if="!s.seat_result"
                      type="button"
                      class="status plain"
                      :disabled="closed"
                      :aria-label="'ยืนยันพบ ' + (s.owner_name ?? s.label)"
                      @click="quickSeat(s)"
                    >
                      <PixelIcon name="check" />พบ
                    </button>
                    <button
                      v-else
                      type="button"
                      class="status"
                      :class="seatTone(s)"
                      :disabled="closed"
                      :aria-label="'แก้ผล ' + s.label"
                      @click="openEditSeat(s)"
                    >
                      <PixelIcon v-if="s.seat_result === 'found'" name="check" />
                      {{ seatResultLabel(s.seat_result) }}<PixelIcon name="down" />
                    </button>
                    <button
                      type="button"
                      class="smallbtn muted"
                      :disabled="closed"
                      :aria-label="'ผลอื่น ' + s.label"
                      @click="openEditSeat(s)"
                    >
                      <PixelIcon name="more" />
                    </button>
                  </template>
                </div>
              </template>
              <div v-if="(phase === 0 ? visiblePeople.length : visibleSeats.length) === 0" class="pad center muted">
                {{ only && !q ? 'เช็กครบแล้ว' : 'ไม่พบรายชื่อ' }}
                <button type="button" class="textbtn" @click="only = false; q = ''">แสดงทั้งหมด</button>
              </div>
            </div>

            <div v-if="unsyncedCount > 0" class="card pad syncwarn">
              <strong>ยังมีรายการค้างส่ง {{ unsyncedCount }} รายการ</strong>
              <p class="muted">ต้องบันทึกให้สำเร็จทุกคนก่อนจึงจะส่งยอดได้ แตะ “ลองใหม่” ที่รายการนั้น</p>
              <div v-if="offlineDraftList.length" class="draftlist">
                <p v-for="d in offlineDraftList" :key="d.key" class="row small">
                  <span class="grow">{{ d.label }} · ฉบับร่างออฟไลน์</span>
                  <button type="button" class="outline" :disabled="saving[d.key] === 'saving'" @click="retryDraft(d)">ลองใหม่</button>
                </p>
                <button type="button" class="primary full" :disabled="busy" @click="retryAllDrafts">ส่งรายการค้างอีกครั้ง</button>
              </div>
            </div>

            <div class="dock">
              <div class="row">
                <button
                  v-if="groupSubmitted"
                  type="button"
                  class="outline dockbtn"
                  :disabled="closed || busy"
                  @click="editCurrentGroup"
                >
                  แก้ยอด
                </button>
                <button v-else type="button" class="outline dockbtn" @click="toggleOnly">
                  {{ only ? 'ดูทั้งหมด' : `เหลือ ${remainingCount} คน` }}
                </button>
                <button
                  type="button"
                  class="primary grow"
                  :disabled="primaryDisabled || busy"
                  @click="primaryDock"
                >
                  {{ primaryDockLabel() }}
                </button>
              </div>
            </div>
          </section>
        </div>
      </template>

      <!-- Summary -->
      <template v-else-if="phase === 2">
        <div v-if="!summary" class="card pad">
          <h2>ยังดูยอดรวมไม่ได้</h2>
          <p class="muted">ยอดรวมแสดงเฉพาะผู้มีสิทธิ์ปล่อยขึ้นแสตนหรือจัดการผู้แทนในรอบนี้</p>
          <button v-if="!reserveOnly" type="button" class="primary full" @click="goPhase(0)">กลับไปหน้าเช็กชื่อ</button>
        </div>
        <template v-else>
          <div v-if="reserveOnly" class="card pad reservebanner">
            <strong>โหมดจัดสำรองอย่างเดียว</strong>
            <p class="muted small">
              ทุกคนถือว่ามาและอยู่ครบทุกที่นั่ง · เลือกที่นั่งที่ต้องการให้สำรองขึ้นแทนได้เลย
              ระบบจะยืนยันเข้าที่ให้ทันที
            </p>
          </div>
          <div v-if="!summary.complete" class="card pad summarywarn">
            <strong>ยังตรวจไม่ครบ</strong>
            <p class="muted small">ตัวเลขด้านล่างคำนวณจากผลล่าสุดทันที ยังสรุปได้แม้มีคนขาดหรือรอตรวจ</p>
            <div class="warnlist">
              <p v-for="b in summary.blockers" :key="b" class="muted small">· {{ BLOCKER_TH[b] ?? b }}</p>
            </div>
          </div>
          <div class="maincols">
          <section>
            <div class="card pad firstcard">
              <div class="row between">
                <h2>อยู่บนแสตน</h2>
                <span class="tag" :class="summary.complete ? '' : 'gray'">{{ summary.complete ? `ครบ ${summary.rows_total} หลัก` : 'ยังไม่ครบ' }}</span>
              </div>
              <div class="count">{{ summary.on_stand }} <span>/ {{ summary.required_seats }} ที่</span></div>
              <div class="meter">
                <div :style="{ width: (summary.required_seats ? (summary.on_stand / summary.required_seats) * 100 : 0) + '%' }"></div>
              </div>
              <p class="muted small">ตัวจริง {{ summary.found_real }} คน · สำรองนั่งแล้ว {{ summary.already_replaced }} คน</p>
              <div class="totals">
                <template v-if="!reserveOnly">
                  <div><b>{{ summary.must_assign }}</b>ต้องจัดสำรอง</div>
                  <div><b>{{ summary.waiting_arrival }}</b>รอเข้าที่</div>
                  <div><b>{{ summary.reserves_free }}</b>สำรองว่าง</div>
                </template>
                <template v-else>
                  <div><b>{{ summary.already_replaced }}</b>ใช้สำรองแล้ว</div>
                  <div><b>{{ summary.reserves_free }}</b>สำรองว่าง</div>
                </template>
              </div>
              <p v-if="summary.net_shortage > 0" class="muted small shortfall">ยังขาดสำรองอีก {{ summary.net_shortage }} คน</p>
            </div>
            <div class="card">
              <button type="button" class="line" @click="openSheet({ type: 'rooms' })">
                <PixelIcon name="people" />
                <span class="grow">
                  ผลตามห้อง · {{ summary.people_total }} คน
                  <small>มา {{ roomTotals.present }} · ขาด {{ roomTotals.absent }} · ลา {{ roomTotals.leave }} · กิจกรรม {{ roomTotals.activity }} · ยังไม่เช็ก {{ roomTotals.unchecked }}</small>
                </span>
                <span class="chev"><PixelIcon name="right" /></span>
              </button>
              <button type="button" class="line" @click="openSheet({ type: 'conflicts' })">
                <PixelIcon name="flag" />
                <span class="grow">
                  ผลต่างกัน {{ conflicts.length }} จุด
                  <small>ตรวจรายชื่อก่อนติดตามตัว</small>
                </span>
                <span class="chev"><PixelIcon name="right" /></span>
              </button>
            </div>
          </section>

          <section>
            <template v-if="reserveOnly">
              <div class="card">
                <div class="row between padhead">
                  <h2>ที่นั่งที่ให้สำรองขึ้นแทนแล้ว</h2>
                  <small>{{ coveredSeats.length }} ที่</small>
                </div>
                <div v-for="s in coveredSeats" :key="s.key" class="line missionrow">
                  <button type="button" class="grow missionmain" @click="openSeat(s.key)">
                    <span class="seat">{{ s.label }}</span>
                    <span class="grow">
                      {{ s.coverage?.substitute_name }}
                      <small>แทน {{ s.owner_name }} · {{ s.coverage?.status === 'confirmed' ? 'เข้าที่แล้ว' : 'รอเข้าที่' }}</small>
                    </span>
                    <span class="tag" :class="s.coverage?.status === 'confirmed' ? '' : 'gray'">
                      {{ s.coverage?.status === 'confirmed' ? 'เข้าที่แล้ว' : 'รอเข้าที่' }}
                    </span>
                  </button>
                </div>
                <p v-if="coveredSeats.length === 0" class="muted pad">ยังไม่ได้เลือกสำรองขึ้นแทน</p>
              </div>
              <div class="card">
                <button
                  type="button"
                  class="line"
                  :disabled="closed || !access?.can_manage_coverage"
                  @click="openSeatPicker"
                >
                  <PixelIcon name="people" />
                  <span class="grow">เลือกที่นั่งที่จะให้สำรองขึ้นแทน<small>กดเลือกที่นั่ง แล้วเลือกสำรองที่จะขึ้นแทน</small></span>
                  <span class="chev"><PixelIcon name="right" /></span>
                </button>
              </div>
            </template>
            <template v-else>
            <div class="card">
              <div class="row between padhead">
                <h2>ตัวจริงไม่อยู่ที่นั่ง</h2>
                <small>{{ absentSeats.length }} ที่</small>
              </div>
              <div v-for="s in absentSeats" :key="s.key" class="line missionrow">
                <button type="button" class="grow missionmain" @click="openSeat(s.key)">
                  <span class="seat">{{ s.label }}</span>
                  <span class="grow">
                    {{ s.coverage ? s.coverage.substitute_name : (s.owner_name ?? 'ไม่มีเจ้าของ') }}
                    <small v-if="s.coverage">แทน {{ s.owner_name }} · {{ s.coverage.status === 'confirmed' ? 'ยืนยันเห็นแล้ว' : 'รอพี่หลักยืนยัน' }}</small>
                    <small v-else>ห้อง {{ s.owner_room }} · ผลห้อง {{ roomStatusLabel(s.owner_room_status) }}</small>
                  </span>
                  <span
                    class="tag"
                    :class="s.coverage ? (s.coverage.status === 'confirmed' ? '' : 'gray') : 'warn'"
                  >
                    {{ s.coverage ? (s.coverage.status === 'confirmed' ? 'เข้าที่แล้ว' : 'รอเข้าที่') : 'หาคนแทน' }}
                  </span>
                </button>
                <button
                  v-if="!s.coverage && !closed && access?.can_manage_coverage"
                  type="button"
                  class="outline assignbtn"
                  :disabled="availableReserves.length === 0 || busy"
                  @click="openPick(s.key)"
                >
                  จัดสำรอง
                </button>
              </div>
              <p v-if="absentSeats.length === 0" class="muted pad">ครบทุกที่</p>
            </div>
            </template>
            <div class="card">
              <button type="button" class="line" @click="openSheet({ type: 'pool' })">
                <PixelIcon name="people" />
                <span class="grow">สำรองที่มาแล้ว</span>
                <span class="muted small">{{ summary.reserves_free }} คนยังว่าง</span>
                <span class="chev"><PixelIcon name="right" /></span>
              </button>
              <button type="button" class="line" @click="openSheet({ type: 'history' })">
                <PixelIcon name="clock" />
                <span class="grow">ประวัติรอบนี้</span>
                <span class="chev"><PixelIcon name="right" /></span>
              </button>
            </div>
          </section>
          </div>
        </template>
      </template>
    </template>

    <div v-if="toast" class="toast" role="status">{{ toast }}</div>

    <!-- Bottom sheets -->
    <div v-if="sheet" class="overlay" @click.self="closeSheet">
      <section class="panel" role="dialog" aria-modal="true" :aria-label="sheetTitle">
        <div class="row head">
          <h2 class="grow">{{ sheetTitle }}</h2>
          <button type="button" class="smallbtn headbtn" aria-label="ปิด" @click="closeSheet">
            <PixelIcon name="x" />
          </button>
        </div>

        <template v-if="sheet.type === 'group'">
          <div class="card sheetcard">
            <template v-if="phase === 0">
              <button
                v-for="r in rooms"
                :key="r.key"
                type="button"
                class="line"
                @click="selectGroup('room', r.key)"
              >
                <span class="grow">{{ r.key }}<small>{{ r.total }} คน · เช็กแล้ว {{ r.total - r.counts.unchecked }}/{{ r.total }}</small></span>
                <span class="tag" :class="r.submitted ? '' : 'gray'">{{ r.submitted ? 'ส่งแล้ว' : 'กำลังเช็ก' }}</span>
              </button>
            </template>
            <template v-else>
              <button
                v-for="r in rows"
                :key="r.key"
                type="button"
                class="line"
                @click="selectGroup('row', r.key)"
              >
                <span class="grow">{{ r.label }}<small>ตรวจแล้ว {{ r.required - r.counts.none }}/{{ r.required }} ที่</small></span>
                <span class="tag" :class="r.submitted ? '' : 'gray'">{{ r.submitted ? 'ส่งแล้ว' : 'กำลังตรวจ' }}</span>
              </button>
            </template>
          </div>
        </template>

        <template v-else-if="sheet.type === 'edit-person' && editPerson">
          <div class="box">
            <small>{{ personSubtitle(editPerson) }} · {{ editPerson.room }}</small>
            <p class="muted">สถานะปัจจุบัน {{ roomStatusLabel(editPerson.room_result?.status ?? null) }}</p>
          </div>
          <div class="card sheetcard">
            <button type="button" class="line" :disabled="closed" @click="chooseRoomStatus('present')">
              <PixelIcon v-if="editPerson.room_result?.status === 'present'" name="check" />
              <span class="grow">มา</span>
            </button>
            <button type="button" class="line" :disabled="closed" @click="chooseRoomStatus('absent')">
              <PixelIcon v-if="editPerson.room_result?.status === 'absent'" name="check" />
              <span class="grow">ขาด<small>ตามห้องเท่านั้น ไม่ได้ใช้จัดสำรองโดยตรง</small></span>
            </button>
            <button type="button" class="line" :disabled="closed" @click="chooseRoomStatus('leave')">
              <PixelIcon v-if="editPerson.room_result?.status === 'leave'" name="check" />
              <span class="grow">ลา</span>
            </button>
            <button type="button" class="line" :disabled="closed" @click="chooseRoomStatus('activity')">
              <PixelIcon v-if="editPerson.room_result?.status === 'activity'" name="check" />
              <span class="grow">กิจกรรม<small>ต้องระบุปลายทาง</small></span>
            </button>
          </div>
          <label class="field">
            <span>ปลายทางกิจกรรม (เมื่อเลือกกิจกรรม)</span>
            <input v-model="activityText" type="text" maxlength="160" placeholder="เช่น นักกีฬา ทีมกลอง พาเหรด" />
          </label>
          <label v-if="groupSubmitted" class="field">
            <span>เหตุผลที่แก้หลังส่งยอด (จำเป็น)</span>
            <textarea v-model="reasonText" rows="2" maxlength="500" placeholder="เช่น ทวนรายชื่อแล้วพบว่าบันทึกผิด"></textarea>
          </label>
          <button
            v-if="editPerson.room_result"
            type="button"
            class="textbtn danger"
            :disabled="closed"
            @click="chooseRoomStatus('unchecked')"
          >
            ล้างผลรายการนี้
          </button>
        </template>

        <template v-else-if="sheet.type === 'edit-seat' && editSeat">
          <div class="box">
            <small>ตัวจริง · {{ editSeat.owner_name }}</small>
            <strong>{{ editSeat.label }}</strong>
            <p class="muted">ห้อง {{ editSeat.owner_room }} · ผลห้อง {{ roomStatusLabel(editSeat.owner_room_status) }}</p>
          </div>
          <p v-if="editSeat.coverage" class="muted pad small">
            ที่นั่งนี้มีผู้แทน {{ editSeat.coverage.substitute_name }} อยู่ ต้องใช้ขั้นตอนคืนที่ในหน้าสรุป
          </p>
          <div class="card sheetcard">
            <button type="button" class="line" :disabled="closed || !!editSeat.coverage" @click="chooseSeatResult('found')">
              <PixelIcon v-if="editSeat.seat_result === 'found'" name="check" />
              <span class="grow">พบตัวจริงที่ที่นั่ง</span>
            </button>
            <button type="button" class="line" :disabled="closed || !!editSeat.coverage" @click="chooseSeatResult('recheck')">
              <PixelIcon v-if="editSeat.seat_result === 'recheck'" name="check" />
              <span class="grow">รอตรวจอีกครั้ง<small>ยังส่งยอดหลักไม่ได้</small></span>
            </button>
            <button type="button" class="line" :disabled="closed || !!editSeat.coverage" @click="chooseSeatResult('missing')">
              <PixelIcon v-if="editSeat.seat_result === 'missing'" name="check" />
              <span class="grow">ไม่พบหลังตรวจซ้ำ<small>ต้องยืนยันก่อนจัดคนแทน</small></span>
            </button>
          </div>
          <label v-if="groupSubmitted" class="field">
            <span>เหตุผลที่แก้หลังส่งยอด (จำเป็น)</span>
            <textarea v-model="reasonText" rows="2" maxlength="500" placeholder="เช่น ตรวจซ้ำแล้วพบตัวจริง"></textarea>
          </label>
          <button
            v-if="editSeat.seat_result && !editSeat.coverage"
            type="button"
            class="textbtn danger"
            :disabled="closed"
            @click="chooseSeatResult('unchecked')"
          >
            ล้างผลรายการนี้
          </button>
        </template>

        <template v-else-if="sheet.type === 'review-room' && reviewRoom">
          <div class="box">
            <small>ทวนก่อนส่งยอด · {{ reviewRoom.key }}</small>
            <strong>มา {{ reviewRoom.counts.present }} / {{ reviewRoom.total }}</strong>
            <p class="muted">
              ขาด {{ reviewRoom.counts.absent }} · ลา {{ reviewRoom.counts.leave }} · กิจกรรม {{ reviewRoom.counts.activity }}
            </p>
          </div>
          <p v-if="unsyncedCount > 0" class="muted pad">ยังมีรายการค้างส่ง {{ unsyncedCount }} รายการ ต้องบันทึกให้สำเร็จก่อน</p>
          <button type="button" class="primary full" :disabled="busy || unsyncedCount > 0" @click="submitGroup('room')">
            ยืนยันส่งยอด
          </button>
          <button type="button" class="outline full" :disabled="busy" @click="sheet = { type: 'group' }">กลับไปแก้รายคน</button>
        </template>

        <template v-else-if="sheet.type === 'review-row' && reviewRow">
          <div class="box">
            <small>ทวนก่อนส่งยอด · {{ reviewRow.label }}</small>
            <strong>พบตัวจริง {{ reviewRow.counts.found }} / {{ reviewRow.required }}</strong>
            <p class="muted">ไม่พบ {{ reviewRow.counts.missing }} · รอตรวจ {{ reviewRow.counts.recheck }}</p>
          </div>
          <div v-if="currentSeats.some((s) => s.seat_result !== 'found')" class="card sheetcard">
            <button
              v-for="s in currentSeats.filter((x) => x.seat_result !== 'found')"
              :key="s.key"
              type="button"
              class="line"
              @click="openEditSeat(s)"
            >
              <span class="seat">{{ s.label }}</span>
              <span class="grow">{{ s.owner_name }}<small>{{ seatSubtitle(s) }}</small></span>
              <span class="tag warn">{{ seatResultLabel(s.seat_result) }}</span>
            </button>
          </div>
          <p v-if="unsyncedCount > 0" class="muted pad">ยังมีรายการค้างส่ง {{ unsyncedCount }} รายการ ต้องบันทึกให้สำเร็จก่อน</p>
          <button type="button" class="primary full" :disabled="busy || unsyncedCount > 0" @click="submitGroup('row')">
            ยืนยันส่งยอด
          </button>
          <button type="button" class="outline full" :disabled="busy" @click="sheet = { type: 'group' }">กลับไปแก้รายคน</button>
        </template>

        <template v-else-if="sheet.type === 'unlock-room' && unlockRoom">
          <p class="muted">
            ยอดห้อง {{ unlockRoom.key }} จะกลับเป็นฉบับร่างจนกว่าจะส่งอีกครั้ง
            ผลการเช็กที่บันทึกไว้ยังอยู่ครบ และผลหลักของพี่หลักจะไม่ถูกล้าง
          </p>
          <button type="button" class="primary full" :disabled="busy" @click="unlockGroup('room')">เปิดแก้ไข</button>
        </template>
        <template v-else-if="sheet.type === 'unlock-row' && unlockRow">
          <p class="muted">
            ยอดหลัก {{ unlockRow.col_label ?? unlockRow.row_label }} จะกลับเป็นฉบับร่างจนกว่าจะส่งอีกครั้ง
            การแก้ผลหลังส่งยอดต้องระบุเหตุผลและเก็บประวัติค่าเดิม/ใหม่ไว้
          </p>
          <button type="button" class="primary full" :disabled="busy" @click="unlockGroup('row')">เปิดแก้ไข</button>
        </template>

        <template v-else-if="sheet.type === 'seat' && sheetSeat">
          <div class="box">
            <small>ตัวจริง · {{ sheetSeat.owner_room }}{{ sheetSeat.owner_room_status ? ' · ' + ROOM_TH[sheetSeat.owner_room_status] : '' }}{{ conflicts.some((c) => c.seat_key === sheetSeat?.key) ? ' · ผลต่างกัน' : '' }}</small>
            <strong>{{ sheetSeat.owner_name ?? 'ไม่มีเจ้าของ' }}</strong>
            <p class="muted">ห้อง · {{ roomStatusLabel(sheetSeat.owner_room_status) }} &nbsp;/&nbsp; หลัก {{ sheetSeat.col_label }} · {{ seatResultLabel(sheetSeat.seat_result) }}</p>
          </div>
          <template v-if="!sheetSeat.coverage">
            <p v-if="reserveOnly" class="muted pad small">
              โหมดจัดสำรอง · เลือกสำรองขึ้นแทนได้ทุกที่นั่ง ระบบจะถือว่าเข้าที่ทันที
            </p>
            <p v-else-if="sheetSeat.seat_result === 'found'" class="muted pad small">
              ผลหลักคือ “พบ” — หากตัวจริงไม่ไหว สามารถให้สำรองขึ้นแทนได้ทันที
              โดยยอดบนแสตนยังนับหนึ่งครั้ง
            </p>
            <p v-else-if="sheetSeat.owner_room_status === 'present'" class="muted pad small">
              มาที่ห้องแล้ว{{ sheetSeat.seat_result === 'missing' ? ' แต่หลักไม่พบ' : '' }} ·
              จัดสำรองขึ้นแทนได้เลย
            </p>
            <p v-else-if="sheetSeat.owner_room_status" class="muted pad small">
              ห้องรายงานว่า{{ ROOM_TH[sheetSeat.owner_room_status] }} · ใช้ผลหลักเป็นตัวตัดสินยอดที่นั่ง
            </p>
            <button
              type="button"
              class="primary full"
              :disabled="closed || !access?.can_manage_coverage || availableReserves.length === 0 || busy"
              @click="openPick(sheetSeat.key)"
            >
              เลือกสำรองขึ้นแทน
            </button>
            <p v-if="availableReserves.length === 0" class="muted pad small">
              {{ reserveOnly ? 'ไม่มีสำรองว่างในรอบนี้' : 'ไม่มีสำรองว่างในรอบนี้ (ต้องยืนยันมาที่ห้องแล้ว)' }}
            </p>
            <p v-if="!access?.can_manage_coverage" class="muted pad small">บัญชีนี้ดูได้อย่างเดียว ต้องมีสิทธิ์จัดการผู้แทนในหลักนี้</p>
          </template>
          <template v-else>
            <div class="box">
              <small>ขึ้นแทนรอบนี้</small>
              <strong>{{ sheetSeat.coverage.substitute_name }}
                <span class="tag" :class="sheetSeat.coverage.status === 'confirmed' ? '' : 'gray'">
                  {{ sheetSeat.coverage.status === 'confirmed' ? 'เข้าที่แล้ว' : 'รอเข้าที่' }}
                </span>
              </strong>
              <p class="muted">
                มอบหมายโดย {{ sheetSeat.coverage.assigned_by_name ?? '—' }} · {{ formatDate(sheetSeat.coverage.assigned_at) }}
                <template v-if="sheetSeat.coverage.confirmed_by_name"> · ยืนยันโดย {{ sheetSeat.coverage.confirmed_by_name }}</template>
              </p>
            </div>
            <button
              v-if="sheetSeat.coverage.status === 'waiting'"
              type="button"
              class="primary full"
              :disabled="closed || !access?.can_manage_coverage || busy"
              @click="openArrival(sheetSeat.key)"
            >
              ยืนยันว่าเห็นสำรองเข้าที่แล้ว
            </button>
            <div class="card sheetcard">
              <button
                type="button"
                class="line"
                :disabled="closed || !access?.can_manage_coverage || availableReserves.length === 0 || busy"
                @click="openPick(sheetSeat.key)"
              >
                <PixelIcon name="people" /><span class="grow">เปลี่ยนคนขึ้นแทน</span>
              </button>
              <button
                type="button"
                class="line"
                :disabled="closed || !access?.can_manage_coverage || busy"
                @click="openEnd(sheetSeat.key, 'cancel')"
              >
                <PixelIcon name="x" /><span class="grow">ยกเลิกคนแทน</span>
              </button>
              <button
                type="button"
                class="line"
                :disabled="closed || !access?.can_manage_coverage || busy"
                @click="openEnd(sheetSeat.key, 'return')"
              >
                <PixelIcon name="check" />
                <span class="grow">ตัวจริงมาถึงแล้ว<small>ตรวจพบและคืนที่ให้ตัวจริง</small></span>
              </button>
            </div>
          </template>
          <RouterLink class="line" :to="{ name: 'event-seat-viewer', params: { eventId } }" @click="closeSheet">
            <PixelIcon name="book" /><span class="grow">ตรวจโพยที่นั่งนี้</span>
            <span class="chev"><PixelIcon name="right" /></span>
          </RouterLink>
        </template>

        <template v-else-if="sheet.type === 'pick' && pickSeat">
          <p class="muted">เฉพาะสำรองที่ยืนยันมาที่ห้องแล้วและยังไม่มีงานในช่วงปฏิบัติงานนี้</p>
          <div class="card sheetcard">
            <button
              v-for="r in availableReserves"
              :key="r.key"
              type="button"
              class="line"
              @click="sheet = { type: 'assign', seatKey: pickSeat.key, reserve: r }"
            >
              <span class="grow">{{ r.name }}<small>{{ r.room }}</small></span>
              <span class="tag">ว่าง</span>
              <span class="chev"><PixelIcon name="right" /></span>
            </button>
          </div>
          <p v-if="availableReserves.length === 0" class="muted pad">ไม่มีสำรองว่าง</p>
        </template>

        <template v-else-if="sheet.type === 'assign' && assignSeat && assignReserve">
          <div class="box">
            <small>สำรอง · {{ assignReserve.room }}</small>
            <strong>{{ assignSeat.label }} · {{ assignReserve.name }}</strong>
            <p class="muted">แทน {{ assignSeat.owner_name }}</p>
          </div>
          <p class="muted small">
            {{ assignSeat.coverage ? `${assignSeat.coverage.substitute_name} จะเสียสิทธิ์โพยนี้ทันที · ` : '' }}
            ให้สิทธิ์โพยเฉพาะรอบนี้ แต่ยังไม่นับว่าอยู่บนแสตนจนกว่าพี่หลักจะยืนยันว่าเห็นคนแทนจริง
          </p>
          <button type="button" class="primary full" :disabled="busy" @click="confirmAssign">ยืนยันให้ขึ้นแทน</button>
        </template>

        <template v-else-if="sheet.type === 'confirm-arrival' && arrivalSeat">
          <div class="box">
            <small>{{ arrivalSeat.label }} · แทน {{ arrivalSeat.owner_name }}</small>
            <strong>{{ arrivalSeat.coverage?.substitute_name }}</strong>
            <p class="muted">ยืนยันว่าเห็นสำรองคนนี้นั่งอยู่ที่ {{ arrivalSeat.label }} จริงในรอบนี้</p>
          </div>
          <button type="button" class="primary full" :disabled="busy" @click="confirmArrival">ยืนยันเห็นคนแทนแล้ว</button>
        </template>

        <template v-else-if="sheet.type === 'end' && endSeat">
          <div class="box">
            <small>{{ endSeat.label }} · แทน {{ endSeat.owner_name }}</small>
            <strong>{{ endSeat.coverage?.substitute_name ?? '—' }}</strong>
          </div>
          <p class="muted">
            {{ endSeat.coverage ? 'สิทธิ์โพยของผู้แทนจะสิ้นสุดทันที · ' : '' }}
            {{ endMode === 'return'
              ? 'ปรับผลหลักเป็น “พบตัวจริง” โดยเก็บประวัติการแก้และผลห้องเดิมไว้'
              : 'กลับไปรอคนแทน โดยผลหลัก “ไม่พบ” เดิมยังคงอยู่' }}
          </p>
          <label class="field">
            <span>หมายเหตุ (ไม่บังคับ)</span>
            <input v-model="reasonText" type="text" maxlength="500" :placeholder="endMode === 'return' ? 'เช่น ตัวจริงกลับมาถึงที่นั่งแล้ว' : 'เช่น สำรองติดภารกิจ'" />
          </label>
          <button type="button" class="primary full" :disabled="busy" @click="confirmEnd">ยืนยัน</button>
        </template>

        <template v-else-if="sheet.type === 'history'">
          <div v-if="history.length" class="card sheetcard">
            <p v-for="h in history" :key="h.id" class="line historyrow">
              {{ historyText(h) }}<small>{{ formatDate(h.created_at) }}</small>
            </p>
          </div>
          <p v-else class="muted pad">ยังไม่มีการเปลี่ยนแปลงในรอบนี้</p>
        </template>

        <template v-else-if="sheet.type === 'rooms'">
          <div class="card sheetcard">
            <button
              v-for="r in rooms"
              :key="r.key"
              type="button"
              class="line"
              @click="gotoRoomFromResults(r.key)"
            >
              <span class="grow">
                {{ r.key }}<small>มา {{ r.counts.present }} · ขาด {{ r.counts.absent }} · ลา {{ r.counts.leave }} · กิจกรรม {{ r.counts.activity }} · ยังไม่เช็ก {{ r.counts.unchecked }}</small>
              </span>
              <span class="tag" :class="r.submitted ? '' : 'gray'">{{ r.submitted ? 'ส่งแล้ว' : 'กำลังเช็ก' }}</span>
            </button>
          </div>
        </template>

        <template v-else-if="sheet.type === 'conflicts'">
          <p class="muted">ยึดที่เห็นจริงสำหรับยอดที่นั่ง เก็บผลห้องเดิมไว้ · ไม่มีข้อมูลแยกออกจากผลขัดกัน</p>
          <div v-if="conflicts.length" class="card sheetcard">
            <button
              v-for="c in conflicts"
              :key="c.seat_key"
              type="button"
              class="line"
              @click="openFromConflict(c)"
            >
              <span class="grow">{{ c.label }} · {{ c.owner_name }}<small>ห้อง {{ c.room }} · {{ ROOM_TH[c.room_status] }} · หลัก {{ SEAT_TH[c.seat_result] }}</small></span>
              <span class="tag warn">ผลต่างกัน</span>
              <span class="chev"><PixelIcon name="right" /></span>
            </button>
          </div>
          <p v-else class="muted pad">ไม่พบผลขัดกัน</p>
        </template>

        <template v-else-if="sheet.type === 'pool'">
          <div class="card sheetcard">
            <button
              v-for="r in reservePool"
              :key="r.key"
              type="button"
              class="line"
              :disabled="!r.active_seat_key"
              @click="r.active_seat_key && openSeat(r.active_seat_key)"
            >
              <span class="grow">{{ r.name }}<small>{{ r.room }} · ห้อง {{ roomStatusLabel(r.room_status) }}</small></span>
              <span v-if="r.active_seat_label" class="tag gray">{{ r.active_seat_label }} · {{ r.active_status === 'confirmed' ? 'เข้าที่แล้ว' : 'รอเข้าที่' }}</span>
              <span v-else-if="r.available" class="tag">ว่าง</span>
              <span v-else class="tag gray">ยังไม่มา</span>
            </button>
          </div>
          <p v-if="reservePool.length === 0" class="muted pad">รอบนี้ไม่มีรายชื่อสำรอง</p>
        </template>

        <template v-else-if="sheet.type === 'all-seats'">
          <label class="find picks">
            <PixelIcon name="search" />
            <input v-model="seatPickQ" type="search" placeholder="ค้นหาชื่อ ที่นั่ง หรือห้อง" aria-label="ค้นหาที่นั่ง" />
          </label>
          <div class="card sheetcard">
            <button
              v-for="s in pickerSeats"
              :key="s.key"
              type="button"
              class="line"
              @click="openSeat(s.key)"
            >
              <span class="seat">{{ s.label }}</span>
              <span class="grow">
                {{ s.owner_name }}
                <small>ห้อง {{ s.owner_room }}<template v-if="s.coverage"> · แทนด้วย {{ s.coverage.substitute_name }}</template></small>
              </span>
              <span v-if="s.coverage" class="tag" :class="s.coverage.status === 'confirmed' ? '' : 'gray'">
                {{ s.coverage.status === 'confirmed' ? 'เข้าที่แล้ว' : 'รอเข้าที่' }}
              </span>
              <span v-else class="tag gray">ว่าง</span>
              <span class="chev"><PixelIcon name="right" /></span>
            </button>
          </div>
          <p v-if="pickerSeats.length === 0" class="muted pad">ไม่พบที่นั่งที่ตรงกับคำค้น</p>
        </template>

        <template v-else-if="sheet.type === 'skip'">
          <div class="box">
            <small>ข้ามการเช็กชื่อ · {{ round?.name }}</small>
            <strong>ถือว่าทุกคนมาและอยู่ครบทุกที่นั่ง</strong>
            <p class="muted small">
              ระบบจะเปลี่ยนรอบนี้เป็นโหมดจัดสำรองอย่างเดียวและเติมผลมา/พบให้ทั้งหมด
              ใช้ได้เฉพาะรอบที่ยังไม่มีผลเช็กชื่อเท่านั้น
            </p>
          </div>
          <button type="button" class="primary full" :disabled="busy" @click="confirmSkip">
            ยืนยันข้ามการเช็กชื่อ
          </button>
        </template>

        <template v-else-if="sheet.type === 'tools'">
          <div class="box">
            <small>{{ round?.name }} · {{ round?.state === 'open' ? 'กำลังเปิด' : round?.state === 'draft' ? 'ฉบับร่าง' : 'ปิดแล้ว' }}</small>
            <strong>{{ round?.created_at ? formatDate(round.created_at) : '' }}</strong>
            <p class="muted small">ผลห้อง {{ summary?.rooms_submitted ?? 0 }}/{{ summary?.rooms_total ?? 0 }} · ผลหลัก {{ summary?.rows_submitted ?? 0 }}/{{ summary?.rows_total ?? 0 }}</p>
          </div>
          <div v-if="access?.can_release_round" class="card sheetcard">
            <button
              v-if="round?.state === 'draft'"
              type="button"
              class="line"
              :disabled="busy"
              @click="syncRoomRoster"
            >
              <PixelIcon name="people" /><span class="grow">เติมรายชื่อทั้งห้อง<small>ดึงจากทะเบียน PIRIvoice และเก็บผลเช็กชื่อเดิม</small></span>
            </button>
            <button type="button" class="line" @click="openScopes">
              <PixelIcon name="people" /><span class="grow">สิทธิ์การเช็กชื่อ<small>ผู้เช็กห้อง / พี่หลัก / ทั้งงาน</small></span>
            </button>
            <button
              v-if="round?.state === 'open' && !reserveOnly && !hasAnyCheckResult"
              type="button"
              class="line"
              :disabled="busy"
              @click="openSheet({ type: 'skip' })"
            >
              <PixelIcon name="check" /><span class="grow">ข้ามการเช็กชื่อ<small>ถือว่าทุกคนมาและอยู่ครบทุกที่นั่ง · ใช้เฉพาะรอบที่ยังไม่มีผลเช็ก</small></span>
            </button>
            <button
              v-if="round?.state === 'open'"
              type="button"
              class="line"
              @click="openSheet({ type: 'close' })"
            >
              <PixelIcon name="clock" /><span class="grow">ปิดรอบเช็กชื่อ<small>หลังปิดจะแก้ผลหรือจัดผู้แทนไม่ได้</small></span>
            </button>
            <button
              type="button"
              class="line danger"
              @click="openSheet({ type: 'delete' })"
            >
              <PixelIcon name="x" /><span class="grow">ลบรอบเช็กชื่อ<small>ลบผลและประวัติของรอบนี้ทั้งหมด</small></span>
            </button>
          </div>
          <p v-else class="muted pad small">บัญชีนี้ไม่มีคำสั่งจัดการรอบ</p>
        </template>

        <template v-else-if="sheet.type === 'scopes'">
          <p class="muted small">กำหนดว่าใครเช็กห้อง หลัก หรือดูแลทั้งรอบได้ สิทธิ์ผูกกับรอบนี้เท่านั้น</p>
          <div v-if="scopeData?.scopes.length" class="card sheetcard">
            <div v-for="s in scopeData.scopes" :key="`${s.user_id}:${s.kind}:${s.scope_key}`" class="line">
              <span class="grow">
                {{ s.display_name || s.username || ('ผู้ใช้ #' + s.user_id) }}
                <small>{{ scopeKindLabel(s.kind) }} · {{ scopeTargetLabel(s) }}</small>
              </span>
              <button
                type="button"
                class="smallbtn muted"
                :disabled="scopeBusy || (s.user_id === auth.user?.id && s.kind === 'event')"
                :aria-label="'ถอดสิทธิ์ ' + (s.display_name || s.username || s.user_id)"
                @click="removeScope(s)"
              >
                <PixelIcon name="x" />
              </button>
            </div>
          </div>
          <p v-else class="muted pad">ยังไม่มีผู้ได้รับสิทธิ์เพิ่มเติม</p>
          <label class="field">
            <span>ผู้ใช้</span>
            <select v-model.number="scopeUserId">
              <option :value="null" disabled>เลือกผู้ใช้</option>
              <option v-for="u in scopeData?.staff ?? []" :key="u.id" :value="u.id">
                {{ u.display_name || u.username }} · {{ u.role }}
              </option>
            </select>
          </label>
          <div class="field">
            <span>ขอบเขต</span>
            <div class="row scopeseg">
              <button type="button" class="outline" :class="{ selected: scopeKind === 'event' }" @click="setScopeKind('event')">ทั้งงาน</button>
              <button type="button" class="outline" :class="{ selected: scopeKind === 'room' }" @click="setScopeKind('room')">ห้อง</button>
              <button type="button" class="outline" :class="{ selected: scopeKind === 'row' }" @click="setScopeKind('row')">หลัก</button>
            </div>
          </div>
          <label v-if="scopeKind !== 'event'" class="field">
            <span>{{ scopeKind === 'room' ? 'เลือกห้อง' : 'เลือกหลัก' }}</span>
            <select v-model="scopeKey">
              <option value="" disabled>เลือก</option>
              <option v-for="o in scopeKeyOptions" :key="o.key" :value="o.key">{{ o.label }}</option>
            </select>
          </label>
          <label v-if="scopeKind === 'event'" class="row scopecheck">
            <input v-model="scopeCanRelease" type="checkbox" />
            <span>ปล่อยขึ้นแสตนและจัดผู้แทนได้</span>
          </label>
          <p v-if="scopeError" class="err small" role="alert">{{ scopeError }}</p>
          <button type="button" class="primary full" :disabled="scopeBusy || !scopeUserId" @click="submitScope">ให้สิทธิ์</button>
        </template>

        <template v-else-if="sheet.type === 'close'">
          <p class="muted">
            ปิดรอบ {{ round?.name }}? หลังปิดจะแก้ผลหรือจัดผู้แทนไม่ได้ แต่ประวัติและยอดย้อนหลังยังดูได้
          </p>
          <button type="button" class="primary full" :disabled="busy" @click="closeRound">ยืนยันปิดรอบ</button>
        </template>

        <template v-else-if="sheet.type === 'delete'">
          <p class="muted">
            ลบรอบ {{ round?.name }}? ผลการเช็กชื่อ ประวัติ และรายการผู้แทนของรอบนี้จะถูกลบถาวร
            <template v-if="round?.state === 'open'"> และผู้แทนที่ค้างอยู่จะหมดสิทธิ์ทันที</template>
          </p>
          <button type="button" class="primary full" :disabled="busy" @click="deleteRound">ยืนยันลบรอบ</button>
        </template>
      </section>
    </div>
  </div>
</template>

<style scoped>
.final-checkin{max-width:1012px;margin:auto;padding-bottom:calc(104px + env(safe-area-inset-bottom));color:#192332;font:15px/1.5 Arial,"Noto Sans Thai",Tahoma,sans-serif;--m:#606d7c;--r:#a81c37;--l:#e4e7eb;--g:#08765e}
.final-checkin *{box-sizing:border-box}
:where(.final-checkin) button,.final-checkin input,.final-checkin textarea{font:inherit;color:inherit;min-width:0}
:where(.final-checkin) button{cursor:pointer;background:none;border:none;display:inline-flex;align-items:center;justify-content:center;gap:7px;min-height:48px;min-width:48px;padding:0;font-weight:600}
.final-checkin button:focus-visible,.final-checkin input:focus-visible,.final-checkin textarea:focus-visible{outline:2px solid #306bb3}
.final-checkin svg{width:20px;height:20px;flex:none;vertical-align:middle}
.final-checkin h1,.final-checkin h2,.final-checkin p{margin:0}
.final-checkin h1{font-size:23px;letter-spacing:-.4px}
.final-checkin h2{font-size:17px}
.final-checkin small,.muted,.chev{color:var(--m)}
.final-checkin small{display:block;font-size:13px;font-weight:400}
.row{display:flex;align-items:center;gap:10px}
.between{justify-content:space-between}
.grow{min-width:0;flex:1}
.center{text-align:center}
.title{margin-bottom:9px}
.title .smallbtn{margin-left:-8px}
.title h1{white-space:nowrap}
.roundname{padding-top:3px;overflow-wrap:anywhere}
.smallbtn{min-width:48px;min-height:48px}
.muted{font-size:14px}
.small{font-size:13px}
.tag{font-size:12px;font-weight:600;border-radius:7px;background:#e3f6ee;color:var(--g);padding:4px 9px;white-space:nowrap}
.tag.warn,.warn{background:#fff2da;color:#925308}
.tag.gray,.gray{background:#edf0f4;color:var(--m)}
.steps{display:flex;justify-content:space-between;position:relative;margin-bottom:14px}
.steps button{font-size:14px;font-weight:500;color:var(--m);flex:1;gap:6px;border-bottom:2px solid #e0e4e9;padding-bottom:5px;border-radius:0}
.steps .active{border-color:var(--r);color:var(--r);font-weight:bold}
.steps i{font:600 12px Arial;background:#e6e9ed;border-radius:50%;height:21px;width:21px;display:grid;place-items:center;font-style:normal}
.steps .active i{background:var(--r);color:white}
.steps .finished i{color:var(--g);background:#dbf1ea}
.steps svg,.status svg{width:15px;height:15px;stroke-width:2.2}
.card{border-radius:16px;background:white;border:1px solid var(--l);padding:0 16px;margin-top:13px;min-width:0}
.card.pad{padding:15px}
.firstcard{padding-top:6px}
.pad{padding:15px}
.padhead{padding:13px 0;border-bottom:1px solid #edf0f3}
.box{padding:15px;background:#f4f6f9;border-radius:13px;margin:5px 0 14px}
.box p+p{margin-top:6px}
.box strong{font-size:19px;display:block}
.box .tag{display:inline-block;vertical-align:middle;margin-left:4px}
.line{display:flex;align-items:center;gap:10px;width:100%;padding:11px 0;border:0;border-top:1px solid #edf0f3;min-height:56px;font-size:15px;text-align:left;text-decoration:none;color:inherit;font-weight:600}
.line:first-child{border-top:0}
.line>svg,.chev{color:#697785}
.chev svg{width:16px;height:16px}
.line .grow{overflow-wrap:anywhere}
.line .tag{white-space:normal;max-width:40%}
.line:disabled{opacity:.45;cursor:default}
.group{margin-top:20px}
.group h2{font-size:14px;color:var(--m)}
.group .card{margin-top:7px}
.groupselect{font-size:19px;gap:8px;font-weight:600;padding:0;min-height:48px;justify-content:flex-start;overflow-wrap:anywhere;text-align:left}
.groupselect svg{width:17px}
.toprow{padding-top:10px}
.meter{height:5px;background:#e9edf1;border-radius:6px;overflow:hidden;margin:3px 0 10px}
.meter div{height:100%;background:#128269;border-radius:6px;transition:width .2s}
.numbers{padding-bottom:13px;font-size:13px;color:var(--m);justify-content:space-between}
.numbers b{color:#172537;font-size:15px}
.final-checkin .searchbar{margin:13px 0}
.searchbar button{font-size:13px;font-weight:500}
.outline{background:white;border:1px solid #dce0e6;border-radius:11px;padding:0 12px;min-height:48px;outline:0}
.final-checkin .find{display:flex;align-items:center;gap:10px;background:white;border:1px solid #dce0e6;border-radius:11px;padding:0 12px;min-height:48px;color:var(--m)}
.final-checkin input{border:0;width:100%;height:44px;background:none;color:#192332;font-size:16px}
.final-checkin input::placeholder{font-size:14px}
.selected{color:var(--r);background:#fff3f4;border-color:#c67383}
.person{padding:7px 0;border-top:1px solid #edf0f3;gap:4px}
.person:first-child{border:none}
.num{font:14px Arial;color:#607084;width:23px;flex:none;text-align:center}
.numseat{width:44px;font:bold 14px Arial;background:#eff2f6;border-radius:8px;padding:10px 0;color:#1b3042}
.name{text-align:left;justify-content:flex-start;gap:9px;overflow-wrap:anywhere;font-size:15px;line-height:1.55;padding:4px 0;font-weight:500}
.name .grow{overflow-wrap:anywhere}
.status{font-size:14px;min-width:72px;gap:4px;max-width:44%;border-radius:10px;padding:0 6px}
.status svg:last-child{width:14px;height:14px}
.plain{border:1px solid #d7dfe5;min-height:48px;font-weight:600}
.good{color:#087760}
.bad{color:#9a5308}
.other{color:#465b80}
.textbtn{color:var(--r);font-size:13px;padding:0 6px;min-height:48px}
.textbtn.danger{color:var(--m)}
.retry{display:flex}
.syncwarn{margin-top:12px;border-color:#f0d6a8;background:#fffaf0}
.syncwarn strong{font-size:14px}
.desktopnote{display:none}
.dock{position:fixed;z-index:5;bottom:0;left:0;right:0;padding:11px 16px calc(11px + env(safe-area-inset-bottom));background:white;border-top:1px solid var(--l)}
.dock .row{max-width:560px;margin:auto;gap:17px}
.dock button:first-child{min-width:94px}
.dock .primary{margin:0}
.primary{padding:12px;background:var(--r);color:white;border-radius:11px;min-height:48px;font-weight:600}
.primary.full,.outline.full{width:100%;margin-top:12px}
.primary:disabled,.primary:disabled:hover{background:#e7ebef;color:#66717e;cursor:default}
.primary:hover:not(:disabled){background:#8c142a}
.hint{font-size:13px;padding:10px 3px 0}
.hint svg{width:16px;height:16px;margin-right:3px;vertical-align:-2px}
.count{font:bold 34px Arial;margin:14px 0 8px}
.count span{font:16px Arial;color:var(--m)}
.totals{display:flex;justify-content:space-between;border-top:1px solid var(--l);text-align:center;padding-top:12px;margin-top:14px;font-size:13px;color:var(--m)}
.totals b{display:block;font:bold 21px Arial;color:#162133}
.totals div{flex:1}
.totals div+div{border-left:1px solid var(--l)}
.shortfall{padding-top:10px}
.seat{display:grid;place-items:center;background:#f0f3f7;border-radius:9px;min-width:46px;height:39px;font:bold 15px Arial;flex:none}
.closednote{margin-bottom:4px}
.chooserhead .muted{padding-top:6px}
.chooserlist{padding:0 16px}
.modenote{margin-bottom:13px}
.reservebanner{margin-bottom:13px;border-color:#c9d6ff;background:#f5f8ff}
.picks{margin:12px 0 0}
.summarywarn{border-color:#f0d6a8;background:#fffaf0;margin-bottom:0}
.warnlist{padding-top:6px}
.missionrow{padding:0;gap:8px}
.missionmain{display:flex;align-items:center;gap:10px;width:100%;padding:11px 0;min-height:56px;text-align:left;font-weight:600;font-size:15px}
.assignbtn{flex:none;font-size:13px;padding:0 10px;white-space:nowrap;border-radius:10px}
.backbtn{margin-top:10px;display:flex;align-items:center;justify-content:center;border-radius:11px;min-height:48px;text-decoration:none;color:inherit;border:1px solid #dce0e6;background:#fff}
.maincols section+section{margin-top:13px}
.final-checkin .overlay{position:fixed;inset:0;background:#101c3059;z-index:60;display:flex;align-items:flex-end;justify-content:center}
.panel{background:white;width:100%;max-width:510px;max-height:90dvh;overflow:auto;border-radius:22px 22px 0 0;padding:0 19px calc(21px + env(safe-area-inset-bottom))}
.panel .head{position:sticky;top:0;background:white;padding:9px 0;z-index:1}
.panel .head h2{font-size:17px}
.panel .headbtn{margin-right:-10px}
.sheetcard{margin-top:7px}
.field{display:block;margin-top:12px}
.field span{display:block;font-size:13px;color:var(--m);margin-bottom:5px}
.field input,.field textarea,.field select{display:block;width:100%;border:1px solid #dce0e6;border-radius:11px;padding:10px 12px;min-height:48px;background:white;font-size:16px}
.scopeseg .outline{flex:1;border-radius:11px}
.scopecheck{align-items:center;gap:8px;margin-top:12px;min-height:48px}
.scopecheck input{width:20px;height:20px;flex:none}
.field textarea{height:auto;resize:vertical}
.final-checkin .box small{display:block;margin-bottom:2px}
.historyrow{display:block;font-size:14px;font-weight:500;line-height:1.5;width:100%}
.historyrow small{margin-top:2px}
.danger{color:var(--r)}
.toast{position:fixed;bottom:84px;background:#1b293b;color:white;padding:12px 17px;border-radius:12px;left:50%;transform:translateX(-50%);width:max-content;max-width:90%;z-index:70;font-size:14px}
@media(min-width:800px){
  .maincols{display:grid;grid-template-columns:0.9fr 1.1fr;gap:22px;align-items:start}
  .maincols section+section{margin-top:0}
  .maincols section:first-child{position:sticky;top:74px}
  .desktopnote{display:block}
  .dock{position:sticky;bottom:0;border:1px solid var(--l);border-radius:13px;margin-top:12px;padding:11px 16px}
  .steps{max-width:440px;margin:12px 0 22px}
  .person{padding-block:10px}
  .final-checkin{padding-bottom:24px}
  .panel{border-radius:20px;padding-bottom:21px}
  .overlay{align-items:center}
  .card{padding-inline:18px}
}
@media(max-width:359px){
  .name{font-size:14px;gap:4px}
  .status{min-width:56px;font-size:13px}
  .steps button{font-size:13px}
  .searchbar button{padding-inline:8px}
  .status{padding:0 4px}
  .num{width:18px}
  .numseat{width:36px}
  .card{padding-inline:11px}
  .person{gap:2px}
  .line{font-size:14px}
}
</style>
