<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { RouterLink, useRoute, useRouter } from 'vue-router'
import PixelIcon from '@/components/pixel/PixelIcon.vue'
import { useAuthStore } from '@/stores/auth'
import { listRosters } from '@/services/rosters'
import { listStands } from '@/services/stands'
import { listEventPositions, listPositionMembers } from '@/services/positions'
import CheckinRoundList from '@/components/checkin/CheckinRoundList.vue'
import {
  assignCheckinCoverage,
  getCheckinRound,
  listCheckinRounds,
  newRequestId,
  returnCheckinOwner,
  transitionCheckinCoverage,
  type CheckinCoverage,
  type CheckinReserve,
  type CheckinRoundDetail,
  type CheckinRoundListItem,
  type RoomStatus,
  type SeatResultValue,
} from '@/services/checkin'
import type { PositionMemberOut, RosterOut, StandOut } from '@/types/domain'

type Tab = 'seats' | 'rooms' | 'checkin'
type SheetType = 'map' | 'rows' | 'tools' | 'history' | 'seat' | 'reserves' | 'roomPerson' | 'pick'

interface SeatRow {
  key: string
  label: string
  stand_id: number
  stand_name: string
  row_index: number
  col_index: number
  row_label: string
  col_label: string
  zone: string
  required: boolean
  owner_key: string
  owner_name: string
  owner_room: string
  owner_room_status: RoomStatus | null
  seat_result: SeatResultValue | null
  seat_revision: number
  coverage: CheckinCoverage | null
  code: string
}

interface RoomPerson {
  key: string
  name: string
  room: string
  seatLabel: string | null
  code: string | null
  isReserve: boolean
  pirivoiceUserId: number | null
  positions: string[]
  seat: SeatRow | null
}

interface RowOption {
  key: string
  stand_id: number
  stand_name: string
  col_index: number
  col_label: string
  label: string
  seatCount: number
}

const route = useRoute()
const router = useRouter()
const auth = useAuthStore()
const eventId = computed(() => Number(route.params.eventId))

const tab = ref<Tab>('seats')
const rosters = ref<RosterOut[]>([])
const stands = ref<StandOut[]>([])
const reserveMembers = ref<PositionMemberOut[]>([])
const positionNamesByPerson = ref<Record<string, string[]>>({})
const rounds = ref<CheckinRoundListItem[]>([])
const roundDetail = ref<CheckinRoundDetail | null>(null)
const loading = ref(true)
const error = ref('')
const query = ref('')
const filter = ref<0 | 1 | 2>(0)
const selectedRowKey = ref('')
const mapStandId = ref<number | null>(null)
const roomKey = ref('')
const sheet = ref<SheetType | null>(null)
const selectedSeat = ref<SeatRow | null>(null)
const selectedRoomPerson = ref<RoomPerson | null>(null)
const coverageBusy = ref(false)
const toast = ref('')
let toastTimer: number | undefined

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

function alphaLabel(n: number): string {
  let s = ''
  let v = n + 1
  while (v > 0) {
    const rem = (v - 1) % 26
    s = String.fromCharCode(65 + rem) + s
    v = Math.floor((v - 1) / 26)
  }
  return s
}
function standRowLabel(stand: StandOut, rowIndex: number): string {
  const prefix = stand.row_label_prefix || ''
  return stand.row_label_style === 'alpha'
    ? `${prefix}${alphaLabel(rowIndex)}`
    : `${prefix}${rowIndex + 1}`
}
function standColLabel(stand: StandOut, colIndex: number): string {
  const prefix = stand.col_label_prefix || ''
  return stand.col_label_style === 'alpha'
    ? `${prefix}${alphaLabel(colIndex)}`
    : `${prefix}${colIndex + 1}`
}
function rosterLabel(r: RosterOut): string {
  if (r.row_label && r.seat_label) return `${r.row_label}${r.seat_label}`
  if (r.seat_label) return r.seat_label
  const stand = stands.value.find((s) => s.id === r.stand_id)
  const rl = r.row_label ?? (stand ? standRowLabel(stand, r.row_index) : String(r.row_index + 1))
  const cl = stand ? standColLabel(stand, r.col_index) : String(r.col_index + 1)
  return `${rl}${cl}`
}

const standsById = computed(() => new Map(stands.value.map((s) => [s.id, s])))
const standName = (id: number) => standsById.value.get(id)?.name ?? `แสตน ${id}`
const rosterByPos = computed(() => {
  const map = new Map<string, RosterOut>()
  for (const r of rosters.value) map.set(`${r.stand_id}:${r.row_index}:${r.col_index}`, r)
  return map
})
const activeRound = computed<CheckinRoundListItem | null>(
  () => rounds.value.find((r) => r.state === 'open') ?? rounds.value[0] ?? null,
)
const round = computed(() => roundDetail.value?.round ?? null)
const summary = computed(() => roundDetail.value?.summary ?? null)
const canSummarize = computed(() => !!summary.value?.can_summarize)
const headerRound = computed(() => activeRound.value)

const seats = computed<SeatRow[]>(() => {
  const d = roundDetail.value
  if (d) {
    return d.seats.map((s) => {
      const roster = rosterByPos.value.get(`${s.stand_id}:${s.row_index}:${s.col_index}`)
      return {
        key: s.key,
        label: s.label,
        stand_id: s.stand_id,
        stand_name: s.stand_name,
        row_index: s.row_index,
        col_index: s.col_index,
        row_label: s.row_label,
        col_label: s.col_label ?? standColLabel(standsById.value.get(s.stand_id) ?? defaultStand(), s.col_index),
        zone: s.zone,
        required: s.required,
        owner_key: s.owner_key ?? '',
        owner_name: s.owner_name ?? 'ไม่มีเจ้าของ',
        owner_room: s.owner_room,
        owner_room_status: s.owner_room_status,
        seat_result: s.seat_result,
        seat_revision: s.seat_revision,
        coverage: s.coverage,
        code: roster?.student_code ?? '',
      }
    })
  }
  return rosters.value.map((r) => ({
    key: `${r.stand_id}:${r.row_index}:${r.col_index}`,
    label: rosterLabel(r),
    stand_id: r.stand_id,
    stand_name: standName(r.stand_id),
    row_index: r.row_index,
    col_index: r.col_index,
    row_label: r.row_label ?? standRowLabel(standsById.value.get(r.stand_id) ?? defaultStand(), r.row_index),
    col_label: r.seat_label ?? standColLabel(standsById.value.get(r.stand_id) ?? defaultStand(), r.col_index),
    zone: 'default',
    required: true,
    owner_key: `roster:${r.id}`,
    owner_name: r.student_name,
    owner_room: r.classroom?.trim() || 'ไม่ระบุห้อง',
    owner_room_status: null,
    seat_result: null,
    seat_revision: 0,
    coverage: null,
    code: r.student_code ?? '',
  }))
})
function defaultStand(): StandOut {
  return {
    id: 0, event_id: eventId.value, name: 'แสตน', rows: 1, cols: 1, sub_rows: 5, sub_cols: 5,
    seat_aspect_ratio: 1, row_direction: 'bottom_to_top', col_direction: 'left_to_right',
    row_label_style: 'alpha', col_label_style: 'numeric', row_label_prefix: '', col_label_prefix: '',
    blocked_seats: [], zones: [], grid_width: 5, grid_height: 5, created_at: '', updated_at: '',
  }
}

const seatsByPos = computed(() => {
  const map = new Map<string, SeatRow>()
  for (const s of seats.value) map.set(`${s.stand_id}:${s.row_index}:${s.col_index}`, s)
  return map
})

const rowOptions = computed<RowOption[]>(() => {
  const out: RowOption[] = []
  for (const stand of stands.value) {
    for (let c = 0; c < stand.cols; c += 1) {
      const cl = standColLabel(stand, c)
      let count = 0
      for (let r = 0; r < stand.rows; r += 1) {
        if (seatsByPos.value.has(`${stand.id}:${r}:${c}`)) count += 1
      }
      out.push({
        key: `${stand.id}:${c}`,
        stand_id: stand.id,
        stand_name: stand.name,
        col_index: c,
        col_label: cl,
        label: stands.value.length > 1 ? `${stand.name} · หลัก ${cl}` : `หลัก ${cl}`,
        seatCount: count,
      })
    }
  }
  return out
})
const activeRowKey = computed(() => {
  if (selectedRowKey.value && rowOptions.value.some((r) => r.key === selectedRowKey.value)) {
    return selectedRowKey.value
  }
  return (rowOptions.value.find((r) => r.seatCount > 0) ?? rowOptions.value[0])?.key ?? ''
})
const activeRow = computed(() => rowOptions.value.find((r) => r.key === activeRowKey.value) ?? null)
const rowSeats = computed(() =>
  activeRow.value
    ? seats.value.filter((s) => s.stand_id === activeRow.value!.stand_id && s.col_index === activeRow.value!.col_index)
    : [],
)

const stats = computed(() => ({
  total: seats.value.length,
  waiting: summary.value?.must_assign ?? 0,
  replaced: (summary.value?.waiting_arrival ?? 0) + (summary.value?.already_replaced ?? 0),
}))

const filteredSeats = computed(() => {
  const needle = query.value.trim().toLowerCase()
  if (needle) {
    return seats.value.filter((s) =>
      [s.label, s.owner_name, s.code, s.stand_name, s.coverage?.substitute_name ?? '', s.coverage?.substitute_key ?? '']
        .some((v) => String(v).toLowerCase().includes(needle)),
    )
  }
  if (canSummarize.value && filter.value === 1) {
    return seats.value.filter((s) => s.seat_result === 'missing' && !s.coverage)
  }
  if (canSummarize.value && filter.value === 2) {
    return seats.value.filter((s) => !!s.coverage)
  }
  return rowSeats.value
})

const rosterHead = computed(() => {
  if (query.value.trim()) return `พบ ${filteredSeats.value.length} รายการ`
  if (canSummarize.value && filter.value === 1) return 'ต้องจัดสำรอง'
  if (canSummarize.value && filter.value === 2) return 'จัดสำรองแล้ว'
  return activeRow.value ? activeRow.value.label : 'รายชื่อตามที่นั่ง'
})

function seatTag(s: SeatRow): { text: string; cls: string } | null {
  if (s.coverage) {
    return s.coverage.status === 'confirmed'
      ? { text: 'เข้าที่แล้ว', cls: '' }
      : { text: 'รอเข้าที่', cls: 'gray' }
  }
  if (s.seat_result === 'missing') {
    return { text: canSummarize.value ? 'หาคนแทน' : 'ไม่พบ', cls: 'warn' }
  }
  if (s.seat_result === 'recheck') return { text: 'รอตรวจ', cls: 'gray' }
  if (s.seat_result === 'found') return null
  return null
}
function seatSubtitle(s: SeatRow): string {
  if (s.coverage) return `แทน ${s.owner_name}`
  return `${s.owner_room} · ${s.code ? 'รหัส ' + s.code : 'ไม่มีรหัส'}`
}
function clearSearch() {
  query.value = ''
}
function resetToRows() {
  filter.value = 0
  query.value = ''
}
function openSeatDetail(s: SeatRow) {
  selectedSeat.value = s
  sheet.value = 'seat'
}
function openSeatFromMap(s: SeatRow) {
  selectedSeat.value = s
  sheet.value = 'seat'
}
function showToast(text: string) {
  toast.value = text
  if (toastTimer) window.clearTimeout(toastTimer)
  toastTimer = window.setTimeout(() => (toast.value = ''), 3200)
}
const canManageCoverage = computed(
  () => roundDetail.value?.access.can_manage_coverage === true && round.value?.state === 'open',
)
const availableReserves = computed<CheckinReserve[]>(
  () => (roundDetail.value?.reserve_pool ?? []).filter((r) => r.available),
)
async function refreshRound() {
  const rid = round.value?.id
  if (!rid) return
  try {
    roundDetail.value = await getCheckinRound(eventId.value, rid)
    const key = selectedSeat.value?.key
    if (key) selectedSeat.value = seats.value.find((x) => x.key === key) ?? null
  } catch {
    showToast('โหลดข้อมูลรอบใหม่ไม่สำเร็จ')
  }
}
function openPick() {
  if (!selectedSeat.value) return
  sheet.value = 'pick'
}
async function pickReserve(reserve: CheckinReserve) {
  const seat = selectedSeat.value
  const r = round.value
  if (!seat || !r || coverageBusy.value) return
  coverageBusy.value = true
  try {
    await assignCheckinCoverage(eventId.value, r.id, {
      seat_key: seat.key,
      substitute_key: reserve.key,
      expected_version: r.version,
      request_id: newRequestId(),
    })
    await refreshRound()
    sheet.value = 'seat'
    showToast(`มอบหมาย ${reserve.name} ขึ้นแทน ${seat.label} แล้ว · รอพี่หลักยืนยันเห็นตัวแทน`)
  } catch (e) {
    const detail = (e as { response?: { data?: { detail?: unknown } } })?.response?.data?.detail
    showToast(typeof detail === 'string' ? detail : 'มอบหมายสำรองไม่สำเร็จ')
    await refreshRound()
  } finally {
    coverageBusy.value = false
  }
}
async function coverageAction(action: 'confirm' | 'cancel') {
  const seat = selectedSeat.value
  const r = round.value
  const cov = seat?.coverage
  if (!seat || !r || !cov || coverageBusy.value) return
  coverageBusy.value = true
  try {
    await transitionCheckinCoverage(eventId.value, r.id, cov.id, {
      action,
      expected_version: cov.version,
      request_id: newRequestId(),
      reason: action === 'cancel' ? 'ยกเลิกผู้แทน' : undefined,
    })
    await refreshRound()
    showToast(action === 'confirm' ? 'ยืนยันเห็นสำรองเข้าที่แล้ว' : 'ยกเลิกผู้แทนแล้ว')
  } catch (e) {
    const detail = (e as { response?: { data?: { detail?: unknown } } })?.response?.data?.detail
    showToast(typeof detail === 'string' ? detail : 'ทำรายการไม่สำเร็จ')
    await refreshRound()
  } finally {
    coverageBusy.value = false
  }
}
async function returnSeatOwner() {
  const seat = selectedSeat.value
  const r = round.value
  if (!seat || !r || !seat.coverage || coverageBusy.value) return
  coverageBusy.value = true
  try {
    await returnCheckinOwner(eventId.value, r.id, {
      seat_key: seat.key,
      expected_revision: seat.seat_revision,
      expected_version: r.version,
      request_id: newRequestId(),
      reason: 'ตัวจริงกลับมาที่นั่ง',
    })
    await refreshRound()
    showToast(`คืนที่ ${seat.label} ให้ตัวจริงแล้ว`)
  } catch (e) {
    const detail = (e as { response?: { data?: { detail?: unknown } } })?.response?.data?.detail
    showToast(typeof detail === 'string' ? detail : 'คืนที่ไม่สำเร็จ')
    await refreshRound()
  } finally {
    coverageBusy.value = false
  }
}
function onBeforeUnmountCleanup() {
  if (toastTimer) window.clearTimeout(toastTimer)
}

const mapStand = computed(() => stands.value.find((s) => s.id === mapStandId.value) ?? stands.value[0] ?? null)
const mapRows = computed(() => {
  const st = mapStand.value
  if (!st) return []
  const out: Array<{ index: number; label: string; cells: number[]; selected: boolean }> = []
  for (let r = st.rows - 1; r >= 0; r -= 1) {
    out.push({
      index: r,
      label: standRowLabel(st, r),
      cells: Array.from({ length: st.cols }, (_, c) => c),
      selected: activeRow.value?.stand_id === st.id,
    })
  }
  return out
})
const mapCols = computed(() => {
  const st = mapStand.value
  return st ? Array.from({ length: st.cols }, (_, i) => i) : []
})
function cellSeat(standId: number, row: number, col: number): SeatRow | undefined {
  return seatsByPos.value.get(`${standId}:${row}:${col}`)
}
function cellClass(stand: StandOut, row: number, col: number): string {
  const seat = cellSeat(stand.id, row, col)
  const classes: string[] = []
  if (!seat) {
    const blocked = stand.blocked_seats.some((b) => b.row === row && b.col === col)
    classes.push(blocked ? 'blocked' : 'empty')
  } else if (seat.coverage) {
    classes.push(seat.coverage.status === 'confirmed' ? 'sub' : 'waiting')
  } else if (seat.seat_result === 'missing') {
    classes.push('miss')
  } else if (seat.seat_result === 'recheck') {
    classes.push('recheck')
  } else {
    classes.push('owned')
  }
  const selected = activeRow.value?.stand_id === stand.id && activeRow.value?.col_index === col
  if (selected) classes.push('selrow')
  return classes.join(' ')
}
function selectCol(standId: number, colIndex: number, close = true) {
  selectedRowKey.value = `${standId}:${colIndex}`
  filter.value = 0
  query.value = ''
  if (close) sheet.value = null
}
function openMap() {
  if (!mapStandId.value) mapStandId.value = stands.value[0]?.id ?? null
  sheet.value = 'map'
}

const roomOptions = computed(() => {
  const set = new Set<string>()
  for (const r of rosters.value) set.add(r.classroom?.trim() || 'ไม่ระบุห้อง')
  for (const m of reserveMembers.value) set.add(m.classroom?.trim() || 'ไม่ระบุห้อง')
  for (const r of roundDetail.value?.rooms ?? []) set.add(r.key)
  return [...set].sort((a, b) => a.localeCompare(b, 'th'))
})
const roomPeople = computed<RoomPerson[]>(() => {
  const out: RoomPerson[] = []
  for (const r of rosters.value) {
    out.push({
      key: `roster:${r.id}`,
      name: r.student_name,
      room: r.classroom?.trim() || 'ไม่ระบุห้อง',
      seatLabel: rosterLabel(r),
      code: r.student_code,
      isReserve: false,
      pirivoiceUserId: r.pirivoice_user_id,
      positions: positionNamesByPerson.value[`${r.classroom?.trim() || 'ไม่ระบุห้อง'}|${r.student_name}`] ?? [],
      seat: seatsByPos.value.get(`${r.stand_id}:${r.row_index}:${r.col_index}`) ?? null,
    })
  }
  const seatedNames = new Set(rosters.value.map((r) => `${r.student_name}|${(r.classroom ?? '').trim()}`))
  for (const m of reserveMembers.value) {
    const room = m.classroom?.trim() || 'ไม่ระบุห้อง'
    if (seatedNames.has(`${m.student_name}|${m.classroom?.trim() ?? ''}`)) continue
    out.push({
      key: `reserve:${m.pirivoice_user_id ?? m.student_name}`,
      name: m.student_name,
      room,
      seatLabel: null,
      code: m.student_code,
      isReserve: true,
      pirivoiceUserId: m.pirivoice_user_id,
      positions: ['สำรอง'],
      seat: null,
    })
  }
  return out
})
const currentRoom = computed(() => {
  if (roomKey.value && roomOptions.value.includes(roomKey.value)) return roomKey.value
  return roomOptions.value[0] ?? ''
})
const roomPeopleAll = computed(() => roomPeople.value.filter((p) => p.room === currentRoom.value))
const roomPeopleVisible = computed(() => {
  const needle = query.value.trim().toLowerCase()
  return roomPeopleAll.value.filter((p) => {
    if (!needle) return true
    return [p.name, p.code ?? '', p.seatLabel ?? '', p.room, p.isReserve ? 'สำรอง' : 'ขึ้นนั่ง']
      .some((v) => String(v).toLowerCase().includes(needle))
  })
})
function openRoomPerson(p: RoomPerson) {
  selectedRoomPerson.value = p
  sheet.value = 'roomPerson'
}

const resumeTarget = computed(() => {
  const r = activeRound.value
  if (!r) return { name: 'event-checkin', params: { eventId: eventId.value } }
  const p = r.state === 'open' ? 2 : 0
  return { name: 'event-checkin-round', params: { eventId: eventId.value, roundId: r.id }, query: { phase: String(p) } }
})

function historyText(h: CheckinRoundDetail['history'][number]): string {
  const who = h.actor_name ? ` · ${h.actor_name}` : ''
  const reason = h.reason ? ` · ${h.reason}` : ''
  const seat = h.seat_label ? `${h.seat_label} · ` : ''
  const labels: Record<string, string> = {
    room_result: 'ผลห้อง', seat_result: 'ผลหลัก', room_submitted: 'ส่งยอดห้อง',
    row_submitted: 'ส่งยอดหลัก', room_unlocked: 'เปิดแก้ยอดห้อง', row_unlocked: 'เปิดแก้ยอดหลัก',
    coverage_assigned: 'มอบหมายผู้แทน', coverage_confirm: 'ยืนยันผู้แทนเข้าที่',
    coverage_cancel: 'ยกเลิกผู้แทน', coverage_release: 'คืนที่', owner_returned: 'ตัวจริงกลับมา',
    round_released: 'ปล่อยขึ้นแสตน', round_closed: 'ปิดรอบ',
  }
  return `${seat}${labels[h.type] ?? h.type}${who}${reason}`
}

function roomResultFor(p: RoomPerson): { status: RoomStatus; activity: string | null } | null {
  const person = roundDetail.value?.people.find((x) => x.room === p.room && x.name === p.name)
  if (!person?.room_result) return null
  return { status: person.room_result.status as RoomStatus, activity: person.room_result.activity }
}
function roomTag(p: RoomPerson): { text: string; cls: string } | null {
  const res = roomResultFor(p)
  if (res) {
    if (res.status === 'present') return { text: 'มา', cls: '' }
    if (res.status === 'absent') return { text: 'ขาด', cls: 'warn' }
    if (res.status === 'leave') return { text: 'ลา', cls: 'gray' }
    return { text: res.activity ? `กิจกรรม · ${res.activity}` : 'กิจกรรม', cls: 'gray' }
  }
  if (p.positions.length) return { text: p.positions[0]!, cls: 'gray' }
  if (p.isReserve) return { text: 'สำรอง', cls: 'gray' }
  return null
}
function formatDate(value: string | null | undefined): string {
  if (!value) return ''
  const d = new Date(value)
  if (Number.isNaN(d.getTime())) return ''
  return new Intl.DateTimeFormat('th-TH', { day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit' }).format(d)
}

function readTabFromQuery() {
  const q = String(route.query.tab ?? '')
  if (q === 'rooms' || q === 'checkin' || q === 'seats') tab.value = q
}

async function load() {
  loading.value = true
  error.value = ''
  try {
    const [r, s, rl, positions] = await Promise.all([
      listRosters(eventId.value, undefined, true),
      listStands(eventId.value, true),
      listCheckinRounds(eventId.value).catch(() => [] as CheckinRoundListItem[]),
      listEventPositions(eventId.value).catch(() => []),
    ])
    rosters.value = r
    stands.value = s
    rounds.value = rl
    const reservePos = positions.find((p) => p.system_key === 'reserve')
    const extraPositions = positions.filter(
      (p) => p.system_key !== 'seated' && p.system_key !== 'reserve' && (p.member_count ?? 0) > 0,
    )
    const extraLists = await Promise.all(
      extraPositions.map(async (p) => ({
        p,
        members: await listPositionMembers(eventId.value, p.id).catch(() => [] as PositionMemberOut[]),
      })),
    )
    const namesByPerson: Record<string, string[]> = {}
    for (const item of extraLists) {
      for (const m of item.members) {
        const key = `${m.classroom?.trim() || 'ไม่ระบุห้อง'}|${m.student_name}`
        namesByPerson[key] = [...(namesByPerson[key] ?? []), item.p.name]
      }
    }
    positionNamesByPerson.value = namesByPerson
    reserveMembers.value = reservePos
      ? await listPositionMembers(eventId.value, reservePos.id).catch(() => [])
      : []
    const fromQuery = Number(route.query.round)
    const chosen =
      rl.find((x) => x.id === fromQuery) ??
      rl.find((x) => x.state === 'open') ??
      rl[0]
    if (chosen) {
      try {
        roundDetail.value = await getCheckinRound(eventId.value, chosen.id)
      } catch {
        roundDetail.value = null
      }
    } else {
      roundDetail.value = null
    }
    if (!mapStandId.value) mapStandId.value = s[0]?.id ?? null
    readTabFromQuery()
  } catch {
    error.value = 'โหลดรายชื่อไม่สำเร็จ'
  } finally {
    loading.value = false
  }
}

function switchTab(next: Tab) {
  tab.value = next
  sheet.value = null
  query.value = ''
  filter.value = 0
  void router.replace({ query: { ...route.query, tab: next } })
}

watch(
  () => route.query.tab,
  () => readTabFromQuery(),
)

watch(roomOptions, (opts) => {
  if (!roomKey.value || !opts.includes(roomKey.value)) {
    const q = String(route.query.room ?? '')
    roomKey.value = opts.includes(q) ? q : (opts[0] ?? '')
  }
})

async function reloadRounds() {
  try {
    const rl = await listCheckinRounds(eventId.value)
    rounds.value = rl
    const chosen = rl.find((x) => x.id === round.value?.id) ?? rl.find((x) => x.state === 'open') ?? rl[0]
    if (chosen) {
      try {
        roundDetail.value = await getCheckinRound(eventId.value, chosen.id)
      } catch {
        roundDetail.value = null
      }
    } else {
      roundDetail.value = null
    }
  } catch {
    /* keep current list */
  }
}

onMounted(load)
onBeforeUnmount(onBeforeUnmountCleanup)
</script>

<template>
  <div class="final-hub">
    <div class="row between title">
      <h1>คนและที่นั่ง</h1>
      <span v-if="headerRound" class="tag" :class="headerRound.state === 'open' ? '' : 'gray'">● {{ headerRound.name }}</span>
      <div class="grow"></div>
      <button type="button" class="smallbtn" aria-label="เครื่องมือรายชื่อ" @click="sheet = 'tools'">
        <PixelIcon name="more" />
      </button>
    </div>

    <div class="tabs" role="tablist" aria-label="หน้าคนและที่นั่ง">
      <button type="button" role="tab" :aria-selected="tab === 'seats'" :class="{ on: tab === 'seats' }" @click="switchTab('seats')">ที่นั่ง</button>
      <button type="button" role="tab" :aria-selected="tab === 'rooms'" :class="{ on: tab === 'rooms' }" @click="switchTab('rooms')">รายห้อง</button>
      <button type="button" role="tab" :aria-selected="tab === 'checkin'" :class="{ on: tab === 'checkin' }" @click="switchTab('checkin')">เช็กชื่อ</button>
    </div>

    <p v-if="loading" class="muted pad">กำลังโหลดข้อมูลคนและที่นั่ง…</p>
    <div v-else-if="error" class="card pad">
      <p class="muted">{{ error }}</p>
      <button type="button" class="primary" @click="load">ลองใหม่</button>
    </div>

    <!-- ── Check-in tab ─────────────────────────────────────────── -->
    <template v-else-if="tab === 'checkin'">
      <div class="block">
        <CheckinRoundList
          :event-id="eventId"
          :rounds="rounds"
          :loading="loading"
          @changed="reloadRounds"
        />
      </div>
    </template>

    <!-- ── Rooms tab ────────────────────────────────────────────── -->
    <template v-else-if="tab === 'rooms'">
      <div class="split">
        <section>
          <label class="find">
            <PixelIcon name="search" />
            <input v-model="query" type="search" placeholder="ค้นหาที่นั่ง ชื่อ หรือรหัสนักเรียน" aria-label="ค้นหารายชื่อในห้อง" />
          </label>
          <div class="card roomctl">
            <div class="row between pad">
              <select v-model="roomKey" class="roomselect outline" aria-label="เลือกห้อง">
                <option v-for="r in roomOptions" :key="r" :value="r">{{ r }}</option>
                <option v-if="roomOptions.length === 0" value="">ไม่ระบุห้อง</option>
              </select>
              <small>{{ roomPeopleAll.length }} คน · มีที่นั่ง {{ roomPeopleAll.filter((p) => !p.isReserve).length }} คน</small>
            </div>
          </div>
        </section>

        <section class="card roster">
          <div class="row between rosterhead">
            <b>{{ query.trim() ? `พบ ${roomPeopleVisible.length} รายการ` : `รายชื่อ · ${roomPeopleVisible.length} คน` }}</b>
            <RouterLink
              v-if="activeRound"
              class="textbtn checkroom"
              :to="{ name: 'event-checkin-round', params: { eventId, roundId: activeRound.id }, query: { phase: '0', room: currentRoom } }"
            >เช็กห้องนี้</RouterLink>
            <button v-else type="button" class="textbtn" @click="query = ''">ล้างคำค้น</button>
          </div>
          <button v-for="(p, idx) in roomPeopleVisible" :key="p.key" type="button" class="line" @click="openRoomPerson(p)">
            <span class="seat">{{ idx + 1 }}</span>
            <span class="grow">
              {{ p.name }}
              <small>{{ p.seatLabel || 'สำรอง' }} · {{ p.code || '—' }}</small>
            </span>
            <span v-if="roomTag(p)" class="tag" :class="roomTag(p)!.cls">{{ roomTag(p)!.text }}</span>
            <span class="chev"><PixelIcon name="right" /></span>
          </button>
          <p v-if="roomPeopleVisible.length === 0" class="muted pad">ไม่มีรายการในห้องนี้</p>
        </section>
      </div>
    </template>

    <!-- ── Seats tab ────────────────────────────────────────────── -->
    <template v-else>
      <div class="split">
        <section>
          <label class="find">
            <PixelIcon name="search" />
            <input v-model="query" type="search" placeholder="ค้นหาที่นั่ง ชื่อ หรือรหัสนักเรียน" aria-label="ค้นหาที่นั่ง ชื่อ หรือรหัสนักเรียน" />
          </label>

          <div class="card hubhead">
            <div class="row between rowhub">
              <b>{{ activeRound?.name ?? 'รอบเช็กชื่อ' }}</b>
              <button type="button" class="textbtn muted" :disabled="stands.length === 0" @click="openMap">
                ดูผัง <PixelIcon name="grid" />
              </button>
            </div>
            <template v-if="canSummarize && summary">
              <div class="stats">
                <button type="button" :class="{ on: filter === 0 }" @click="filter = 0; query = ''">
                  <b>{{ stats.total }}</b>ที่นั่ง
                </button>
                <button type="button" :class="{ on: filter === 1 }" @click="filter = 1; query = ''">
                  <b>{{ stats.waiting }}</b>รอคนแทน
                </button>
                <button type="button" :class="{ on: filter === 2 }" @click="filter = 2; query = ''">
                  <b>{{ stats.replaced }}</b>จัดแทนแล้ว
                </button>
              </div>
              <p class="muted small hubnote">จัดตัวจริงแล้ว {{ summary.found_real }} จาก {{ summary.required_seats }} ที่ · ยอดบนแสตน {{ summary.on_stand }} ที่</p>
            </template>
            <RouterLink v-else class="line resume" :to="resumeTarget">
              <PixelIcon name="clock" />
              <span class="grow">{{ activeRound ? (activeRound.state === 'draft' ? 'รอบยังไม่เปิด' : 'เปิดหน้าเช็กชื่อต่อ') : 'ยังไม่มีรอบเช็กชื่อ' }}<small>{{ activeRound ? (activeRound.state === 'draft' ? 'เปิดหน้าเช็กชื่อเพื่อเริ่มรอบ' : 'เช็กผลหลักและจัดสำรอง') : 'สร้างรอบหรือเปิดหน้าปฏิบัติงาน' }}</small></span>
              <span class="chev"><PixelIcon name="right" /></span>
            </RouterLink>
          </div>

          <div class="card">
            <button type="button" class="line" @click="sheet = 'reserves'">
              <PixelIcon name="people" />
              <span class="grow">{{ canSummarize ? 'รายชื่อสำรอง' : 'รายชื่อสำรองในงาน' }}</span>
              <span v-if="canSummarize && summary" class="tag gray">{{ summary.reserves_free }} คนว่าง</span>
              <span v-else class="tag gray">{{ reserveMembers.length }} คน</span>
              <span class="chev"><PixelIcon name="right" /></span>
            </button>
            <button type="button" class="line" :disabled="!roundDetail" @click="sheet = 'history'">
              <PixelIcon name="clock" />
              <span class="grow">ประวัติรอบนี้</span>
              <span class="chev"><PixelIcon name="right" /></span>
            </button>
          </div>

        </section>

        <section class="card roster">
          <div class="row between rosterhead">
            <b>{{ rosterHead }}</b>
            <button v-if="query.trim()" type="button" class="textbtn" @click="clearSearch">ล้างคำค้น</button>
            <button v-else-if="canSummarize && filter" type="button" class="textbtn" @click="resetToRows">ดูตามหลัก</button>
            <button v-else type="button" class="textbtn muted" @click="sheet = 'rows'">
              {{ activeRow ? `หลัก ${activeRow.col_label}` : 'เลือกหลัก' }} <PixelIcon name="down" />
            </button>
          </div>
          <button v-for="s in filteredSeats" :key="s.key" type="button" class="line" @click="openSeatDetail(s)">
            <span class="seat">{{ s.label }}</span>
            <span class="grow">
              {{ s.coverage ? s.coverage.substitute_name : s.owner_name }}
              <small>{{ seatSubtitle(s) }}</small>
            </span>
            <span v-if="seatTag(s)" class="tag" :class="seatTag(s)!.cls">{{ seatTag(s)!.text }}</span>
            <span class="chev"><PixelIcon name="right" /></span>
          </button>
          <p v-if="filteredSeats.length === 0" class="muted pad">ไม่มีรายการในกลุ่มนี้</p>
        </section>
      </div>
    </template>

    <!-- ── Sheets ───────────────────────────────────────────────── -->
    <div v-if="sheet" class="overlay" @click.self="sheet = null">
      <section class="panel" role="dialog" aria-modal="true">
        <div class="row head">
          <h2 class="grow">
            <template v-if="sheet === 'map'">{{ mapStand?.name ?? 'ผังแสตน' }} · มองจากสนาม</template>
            <template v-else-if="sheet === 'rows'">เลือกหลัก</template>
            <template v-else-if="sheet === 'tools'">เครื่องมือรายชื่อ</template>
            <template v-else-if="sheet === 'history'">ประวัติรอบนี้</template>
            <template v-else-if="sheet === 'reserves'">รายชื่อสำรอง</template>
            <template v-else-if="sheet === 'roomPerson'">{{ selectedRoomPerson?.name }}</template>
            <template v-else-if="sheet === 'seat'">{{ selectedSeat?.label }} · {{ selectedSeat?.stand_name }}</template>
            <template v-else-if="sheet === 'pick'">เลือกสำรอง · {{ selectedSeat?.label }}</template>
          </h2>
          <button type="button" class="smallbtn headbtn" aria-label="ปิด" @click="sheet = null"><PixelIcon name="x" /></button>
        </div>

        <template v-if="sheet === 'map' && mapStand">
          <div v-if="stands.length > 1" class="mapstands">
            <button
              v-for="st in stands"
              :key="st.id"
              type="button"
              class="outline"
              :class="{ selected: st.id === mapStand.id }"
              @click="mapStandId = st.id"
            >{{ st.name }}</button>
          </div>
          <p class="muted small">แตะเลขหลักด้านบนเพื่อดูรายการของหลักนั้น · ช่องเล็กเป็นภาพรวม ไม่ต้องแตะทีละช่อง</p>
          <div class="mapwrap">
            <div class="map" :style="{ gridTemplateColumns: `32px repeat(${mapStand.cols}, 44px)` }">
              <span />
              <button
                v-for="c in mapCols"
                :key="'h-' + c"
                type="button"
                class="mapcolhead"
                :class="{ on: activeRow?.stand_id === mapStand.id && activeRow?.col_index === c }"
                :aria-label="`ดูหลัก ${standColLabel(mapStand, c)}`"
                @click="selectCol(mapStand.id, c)"
              >{{ standColLabel(mapStand, c) }}</button>
              <template v-for="r in mapRows" :key="'m-' + r.index">
                <span class="maprowlabel">{{ r.label }}</span>
                <template v-for="c in r.cells" :key="`${r.index}-${c}`">
                  <button
                    v-if="cellSeat(mapStand.id, r.index, c)"
                    type="button"
                    class="cell cellbtn"
                    :class="cellClass(mapStand, r.index, c)"
                    :aria-label="`เปิดที่นั่ง ${cellSeat(mapStand.id, r.index, c)!.label}`"
                    @click="openSeatFromMap(cellSeat(mapStand.id, r.index, c)!)"
                  />
                  <span v-else class="cell" :class="cellClass(mapStand, r.index, c)" />
                </template>
              </template>
            </div>
          </div>
          <div class="legend">
            <span><i class="lg owned" />มีเจ้าของ</span>
            <span><i class="lg miss" />ไม่พบ</span>
            <span><i class="lg sub" />เข้าที่แล้ว</span>
            <span><i class="lg waiting" />รอเข้าที่</span>
            <span><i class="lg empty" />ว่าง</span>
          </div>
        </template>

        <template v-else-if="sheet === 'rows'">
          <div class="card sheetcard">
            <button
              v-for="r in rowOptions"
              :key="r.key"
              type="button"
              class="line"
              :disabled="r.seatCount === 0"
              @click="selectCol(r.stand_id, r.col_index)"
            >
              <span class="seat">{{ r.col_label }}</span>
              <span class="grow">{{ r.stand_name }}<small>{{ r.seatCount }} ที่ที่มีรายชื่อ</small></span>
              <span v-if="r.key === activeRowKey" class="tag">กำลังดู</span>
              <span class="chev"><PixelIcon name="right" /></span>
            </button>
          </div>
        </template>

        <template v-else-if="sheet === 'tools'">
          <div class="card sheetcard">
            <button type="button" class="line" :disabled="!roundDetail" @click="sheet = 'history'">
              <PixelIcon name="clock" /><span class="grow">ประวัติรอบนี้</span>
            </button>
            <RouterLink class="line" :to="{ name: 'event-exports', params: { eventId } }" @click="sheet = null">
              <PixelIcon name="print" /><span class="grow">พิมพ์และส่งออก</span>
              <span class="chev"><PixelIcon name="right" /></span>
            </RouterLink>
            <RouterLink
              v-if="auth.hasPermission('VIEW_ROSTERS')"
              class="line"
              :to="{ name: 'admin-shirt-sizes' }"
              @click="sheet = null"
            >
              <PixelIcon name="list" /><span class="grow">สรุปไซส์เสื้อ</span>
              <span class="chev"><PixelIcon name="right" /></span>
            </RouterLink>
            <RouterLink
              v-if="auth.hasPermission('VIEW_ROSTERS')"
              class="line"
              :to="{ name: 'event-roster-legacy', params: { eventId }, query: { tab: 'seats' } }"
              @click="sheet = null"
            >
              <PixelIcon name="people" /><span class="grow">จัดการที่นั่งและตำแหน่ง<small>เครื่องมือจัดที่นั่ง/รายห้องแบบเดิม</small></span>
              <span class="chev"><PixelIcon name="right" /></span>
            </RouterLink>
          </div>
        </template>

        <template v-else-if="sheet === 'history'">
          <div v-if="(roundDetail?.history.length ?? 0) > 0" class="card sheetcard">
            <p v-for="h in roundDetail!.history" :key="h.id" class="line historyrow">
              {{ historyText(h) }}<small>{{ formatDate(h.created_at) }}</small>
            </p>
          </div>
          <p v-else class="muted pad">{{ roundDetail ? 'ยังไม่มีการเปลี่ยนแปลงในรอบนี้' : 'ต้องมีสิทธิ์ในรอบเช็กชื่อนี้จึงดูประวัติได้' }}</p>
        </template>

        <template v-else-if="sheet === 'reserves'">
          <div v-if="reserveMembers.length" class="card sheetcard">
            <div v-for="m in reserveMembers" :key="m.pirivoice_user_id ?? m.student_name" class="line staticrow">
              <span class="seat">ส</span>
              <span class="grow">{{ m.student_name }}<small>{{ m.classroom || 'ไม่ระบุห้อง' }} · {{ m.student_code || 'ไม่มีรหัส' }}</small></span>
              <span class="tag gray">สำรอง</span>
            </div>
          </div>
          <p v-else class="muted pad">งานนี้ยังไม่มีรายชื่อตำแหน่งสำรอง</p>
        </template>

        <template v-else-if="sheet === 'seat' && selectedSeat">
          <div class="box">
            <small>{{ selectedSeat.stand_name }} · หลัก {{ selectedSeat.col_label }} · ห้อง {{ selectedSeat.owner_room }}</small>
            <strong>{{ selectedSeat.label }} · {{ selectedSeat.owner_name }}</strong>
            <p class="muted">รหัส {{ selectedSeat.code || '—' }}
              <template v-if="selectedSeat.seat_result"> · ผลหลัก {{ SEAT_TH[selectedSeat.seat_result] }}</template>
              <template v-if="selectedSeat.owner_room_status"> · ผลห้อง {{ ROOM_TH[selectedSeat.owner_room_status] }}</template>
            </p>
          </div>
          <div v-if="selectedSeat.coverage" class="box">
            <small>ขึ้นแทนรอบนี้ · {{ selectedSeat.coverage.status === 'confirmed' ? 'เข้าที่แล้ว' : 'รอเข้าที่' }}</small>
            <strong>{{ selectedSeat.coverage.substitute_name }}</strong>
            <p class="muted">มอบหมายโดย {{ selectedSeat.coverage.assigned_by_name || '—' }} · {{ formatDate(selectedSeat.coverage.assigned_at) }}</p>
          </div>
          <template v-if="!selectedSeat.coverage">
            <p v-if="selectedSeat.seat_result === 'found'" class="muted pad small">
              ผลหลักคือ “พบ” — หากตัวจริงไม่ไหว สามารถให้สำรองขึ้นแทนได้ทันที โดยยอดบนแสตนยังนับหนึ่งครั้ง
            </p>
            <button
              v-if="canManageCoverage"
              type="button"
              class="primary full"
              :disabled="coverageBusy || availableReserves.length === 0"
              @click="openPick"
            >
              เลือกสำรองขึ้นแทน
            </button>
            <p v-if="canManageCoverage && availableReserves.length === 0" class="muted pad small">
              ไม่มีสำรองว่างในรอบนี้ (ต้องยืนยันมาที่ห้องแล้ว)
            </p>
            <p v-if="!canManageCoverage && round?.state === 'open'" class="muted pad small">
              บัญชีนี้ดูได้อย่างเดียว ต้องมีสิทธิ์จัดการผู้แทนในหลักนี้
            </p>
          </template>
          <template v-else>
            <div class="card sheetcard">
              <button
                v-if="selectedSeat.coverage.status === 'waiting'"
                type="button"
                class="line"
                :disabled="coverageBusy || !canManageCoverage || selectedSeat.coverage.assigned_by === auth.user?.id"
                @click="coverageAction('confirm')"
              >
                <PixelIcon name="check" /><span class="grow">ยืนยันว่าเห็นสำรองเข้าที่แล้ว<small>ต้องเป็นผู้ยืนยันคนละคนกับผู้มอบหมาย</small></span>
              </button>
              <button
                type="button"
                class="line"
                :disabled="coverageBusy || !canManageCoverage"
                @click="coverageAction('cancel')"
              >
                <PixelIcon name="x" /><span class="grow">ยกเลิกคนแทน</span>
              </button>
              <button
                type="button"
                class="line"
                :disabled="coverageBusy || !canManageCoverage"
                @click="returnSeatOwner"
              >
                <PixelIcon name="check" /><span class="grow">ตัวจริงกลับมาแล้ว<small>คืนที่ให้ตัวจริง</small></span>
              </button>
            </div>
          </template>
          <div class="card sheetcard">
            <RouterLink
              v-if="round"
              class="line"
              :to="{ name: 'event-checkin-round', params: { eventId, roundId: round.id }, query: { phase: '2' } }"
              @click="sheet = null"
            >
              <PixelIcon name="grid" /><span class="grow">ดูยอดและผลหลักของรอบนี้</span>
              <span class="chev"><PixelIcon name="right" /></span>
            </RouterLink>
            <RouterLink
              class="line"
              :to="{ name: 'event-seat-viewer', params: { eventId }, query: { standId: String(selectedSeat.stand_id), row: String(selectedSeat.row_index), col: String(selectedSeat.col_index) } }"
              @click="sheet = null"
            >
              <PixelIcon name="book" /><span class="grow">ตรวจโพย {{ selectedSeat.label }}</span>
              <span class="chev"><PixelIcon name="right" /></span>
            </RouterLink>
          </div>
        </template>

        <template v-else-if="sheet === 'pick' && selectedSeat">
          <p class="muted small">เลือกสำรองที่ยืนยันมาที่ห้องแล้วและยังไม่มีงานในช่วงปฏิบัติงานนี้ เพื่อขึ้นแทน {{ selectedSeat.label }} ({{ selectedSeat.owner_name }})</p>
          <div v-if="availableReserves.length" class="card sheetcard">
            <button
              v-for="r in availableReserves"
              :key="r.key"
              type="button"
              class="line"
              :disabled="coverageBusy"
              @click="pickReserve(r)"
            >
              <span class="grow">{{ r.name }}<small>{{ r.room }}</small></span>
              <span class="tag">ว่าง</span>
              <span class="chev"><PixelIcon name="right" /></span>
            </button>
          </div>
          <p v-else class="muted pad">ไม่มีสำรองว่าง</p>
        </template>

        <template v-else-if="sheet === 'roomPerson' && selectedRoomPerson">
          <div class="box">
            <small>{{ selectedRoomPerson.isReserve ? 'ตำแหน่งสำรอง' : 'ขึ้นนั่ง' }} · {{ selectedRoomPerson.room }}</small>
            <strong>{{ selectedRoomPerson.name }}</strong>
            <p class="muted">รหัส {{ selectedRoomPerson.code || '—' }}<template v-if="selectedRoomPerson.seatLabel"> · ที่นั่ง {{ selectedRoomPerson.seatLabel }}</template></p>
          </div>
          <template v-if="selectedRoomPerson.seat">
            <div class="box">
              <small>ผลรอบนี้</small>
              <p v-if="selectedRoomPerson.seat.seat_result">ผลหลัก {{ SEAT_TH[selectedRoomPerson.seat.seat_result] }}
                <template v-if="selectedRoomPerson.seat.owner_room_status"> · ผลห้อง {{ ROOM_TH[selectedRoomPerson.seat.owner_room_status] }}</template>
              </p>
              <p v-else class="muted">ยังไม่มีผลหลักของรอบนี้</p>
              <p v-if="selectedRoomPerson.seat.coverage" class="muted">
                มีผู้แทน {{ selectedRoomPerson.seat.coverage.substitute_name }} · {{ selectedRoomPerson.seat.coverage.status === 'confirmed' ? 'เข้าที่แล้ว' : 'รอเข้าที่' }}
              </p>
            </div>
          </template>
          <div class="card sheetcard">
            <RouterLink
              v-if="round"
              class="line"
              :to="{ name: 'event-checkin-round', params: { eventId, roundId: round.id }, query: { phase: '2' } }"
              @click="sheet = null"
            >
              <PixelIcon name="grid" /><span class="grow">ดูยอดและผลหลักของรอบนี้</span>
              <span class="chev"><PixelIcon name="right" /></span>
            </RouterLink>
            <RouterLink
              v-if="selectedRoomPerson.seat"
              class="line"
              :to="{ name: 'event-seat-viewer', params: { eventId }, query: { standId: String(selectedRoomPerson.seat.stand_id), row: String(selectedRoomPerson.seat.row_index), col: String(selectedRoomPerson.seat.col_index) } }"
              @click="sheet = null"
            >
              <PixelIcon name="book" /><span class="grow">ตรวจโพย {{ selectedRoomPerson.seatLabel }}</span>
              <span class="chev"><PixelIcon name="right" /></span>
            </RouterLink>
          </div>
        </template>
      </section>
    </div>
    <div v-if="toast" class="toast" role="status">{{ toast }}</div>
  </div>
</template>

<style scoped>
.final-hub{max-width:1064px;margin:auto;color:#192332;font:15px/1.5 Arial,"Noto Sans Thai",Tahoma,sans-serif;--m:#606d7c;--r:#a81c37;--l:#e4e7eb;--g:#08765e}
.final-hub *{box-sizing:border-box}
:where(.final-hub) button,.final-hub select,.final-hub input{font:inherit;color:inherit;min-width:0}
:where(.final-hub) button{cursor:pointer;background:none;border:none;display:inline-flex;align-items:center;justify-content:center;gap:7px;min-height:48px;min-width:48px;padding:0;font-weight:600}
.final-hub button:focus-visible,.final-hub select:focus-visible,.final-hub input:focus-visible{outline:2px solid #306bb3}
.final-hub svg{width:20px;height:20px;flex:none;vertical-align:middle}
.final-hub h1,.final-hub h2,.final-hub p{margin:0}
.final-hub h1{font-size:23px;letter-spacing:-.4px}
.final-hub h2{font-size:17px}
.final-hub small,.muted,.chev{color:var(--m)}
.final-hub small{display:block;font-size:13px;font-weight:400}
.row{display:flex;align-items:center;gap:10px}
.between{justify-content:space-between}
.grow{min-width:0;flex:1}
.title{gap:10px;padding:6px 0 2px}
.smallbtn{min-width:48px;min-height:48px}
.tag{font-size:12px;font-weight:600;border-radius:7px;background:#e3f6ee;color:var(--g);padding:4px 9px;white-space:nowrap}
.tag.gray{background:#edf0f4;color:var(--m)}
.tag.warn{background:#fff2da;color:#925308}
.tabs{display:flex;gap:24px;border-bottom:1px solid #dde1e6;margin:3px 0 15px}
.tabs button{min-height:48px;min-width:48px;padding:0 8px;border-bottom:3px solid transparent;background:none;color:var(--m);font:600 14px inherit;cursor:pointer;border-radius:0}
.tabs .on{color:var(--r);border-color:currentColor}
.find{display:flex;align-items:center;gap:10px;background:#fff;border:1px solid #dce0e6;border-radius:11px;padding:0 12px;min-height:48px;color:var(--m)}
.find input{border:0;width:100%;height:43px;background:none;color:#192332;font-size:16px;min-width:0}
.find input::placeholder{font-size:14px}
.card{border-radius:16px;background:#fff;border:1px solid var(--l);padding:0 16px;margin-top:13px;min-width:0}
.pad{padding:15px}
.hubhead{padding:0}
.rowhub{padding-top:10px}
.hubhead .rowhub b{font-size:15px}
.hubhead .stats{margin-top:7px}
.textbtn{color:var(--r);font-size:13px;min-height:48px;padding:0 6px}
.textbtn.muted{color:var(--m);font-weight:500}
.stats{display:flex;margin:15px 0 0;gap:0}
.stats button{flex:1;display:block;color:var(--m);font-size:13px;font-weight:500;position:relative;padding-bottom:10px;border-bottom:2px solid transparent;border-radius:0;min-height:52px}
.stats b{font:bold 23px/1.35 Arial;display:block;color:#192332}
.stats .on{border-color:var(--r);color:var(--r)}
.stats .on b{color:inherit}
.stats button+button:before{content:"";position:absolute;left:0;top:5px;height:36px;border-left:1px solid var(--l)}
.hubnote{padding:8px 0 10px}
.line{display:flex;align-items:center;gap:10px;width:100%;min-height:56px;padding:12px 0;border:0;border-top:1px solid #edf0f3;background:none;text-align:left;text-decoration:none;color:inherit;font-size:15px;font-weight:600;line-height:1.6;cursor:pointer}
.line:first-child{border-top:0}
.line .grow{overflow-wrap:anywhere}
.line :deep(svg){width:20px;height:20px;flex:none}
.line>svg{color:#697785}
.chev{color:#697785}
.chev :deep(svg){width:16px;height:16px}
.line:disabled{opacity:.45;cursor:default}
.resume{border-top:1px solid #edf0f3}
.seat{display:grid;place-items:center;background:#f0f3f7;border-radius:9px;min-width:46px;height:39px;font:bold 15px Arial;flex:none;padding:0 4px}
.split{display:grid;gap:0}
.roster{margin-top:13px}
.rosterhead{padding:13px 0;border-bottom:1px solid #edf0f3;gap:8px}
.roster .line{gap:7px}
.roster .tag{max-width:36%;font-size:12px;white-space:normal}
.primary{display:inline-flex;align-items:center;justify-content:center;min-height:48px;border-radius:11px;background:var(--r);color:#fff;font-weight:600;text-decoration:none;border:0;padding:0 16px;cursor:pointer}
.primary.full{width:100%;margin-top:12px}
.outline{background:white;border:1px solid #dce0e6;border-radius:11px;padding:0 12px;min-height:48px;outline:0}
.selected{color:var(--r);background:#fff3f4;border-color:#c67383}
.toast{position:fixed;bottom:84px;background:#1b293b;color:#fff;padding:12px 17px;border-radius:12px;left:50%;transform:translateX(-50%);width:max-content;max-width:90%;z-index:70;font-size:14px}
.checkprog{padding:10px 0 0}
.checkroom{color:var(--r);font-weight:600}
.group{margin-top:20px}
.group h2{font-size:14px;color:var(--m);margin-bottom:7px}
.roomctl{margin-top:0}
.roomselect{border:1px solid #dce0e6;border-radius:11px;background:#fff url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' width='14' height='14' viewBox='0 0 24 24' fill='none' stroke='%23606d7c' stroke-width='2' stroke-linecap='round' stroke-linejoin='round'%3E%3Cpath d='m6 9 6 6 6-6'/%3E%3C/svg%3E") no-repeat right 11px center;min-height:48px;padding:0 32px 0 12px;font-weight:600;max-width:100%;appearance:none;-webkit-appearance:none}
.roomctl .pad{padding:11px 0}
.searchbar{margin:13px 0}
.chips{display:flex;gap:8px;margin:0 0 13px;flex-wrap:wrap}
.chips .outline{font-size:13px;font-weight:500}
.roomfile{margin-top:0}
.mapcard{margin-top:13px}
.maptitle{padding:11px 0 3px}
.mapwrap{margin-top:10px;overflow-x:auto}
.map{display:grid;gap:2px;align-items:center;margin-top:6px;font:10px Arial;color:var(--m);text-align:center}
.mapcolhead{width:48px;height:48px;min-width:48px;font:bold 11px Arial;color:var(--m);border-radius:8px;background:transparent;min-height:48px}
.mapcolhead.on{color:var(--r);background:#fff3f4}
.maprowlabel{display:grid;place-items:center;height:24px;font:bold 11px Arial;color:var(--m)}
.cell{width:18px;height:18px;border-radius:3px;background:#cad3df;justify-self:center}
.map .cellbtn{min-height:18px;padding:0;border:0;border-radius:3px;cursor:pointer}
.cell.sel{outline:1px solid #536882}
.cell.miss{background:#dd9223}
.cell.sub{background:#129879}
.cell.waiting{background:#a9b8ef}
.cell.recheck{background:#8d9bb0}
.cell.empty{background:#fff;border:1px solid #bac4d0}
.cell.blocked{background:#e8ebef;border:1px dashed #c4ccd6}
.cell.owned{background:#cad3df}
.cell.miss.selrow,.cell.sub.selrow,.cell.waiting.selrow,.cell.recheck.selrow,.cell.owned.selrow{box-shadow:0 0 0 1.5px #536882}
.legend{display:flex;gap:12px;font-size:12px;color:var(--m);justify-content:center;margin:12px 0 4px;flex-wrap:wrap}
.lg{display:inline-block;width:9px;height:9px;border-radius:3px;margin-right:4px}
.lg.owned{background:#cad3df}.lg.miss{background:#dd9223}.lg.sub{background:#129879}.lg.waiting{background:#a9b8ef}.lg.empty{background:#fff;border:1px solid #bac4d0}
.desktopmap{display:none}
.final-hub .overlay{position:fixed;inset:0;background:#101c3059;z-index:60;display:flex;align-items:flex-end;justify-content:center}
.panel{background:#fff;width:100%;max-width:560px;max-height:90dvh;overflow:auto;border-radius:22px 22px 0 0;padding:0 19px calc(21px + env(safe-area-inset-bottom))}
.panel .head{position:sticky;top:0;background:#fff;padding:9px 0;z-index:1}
.panel .head h2{font-size:17px}
.headbtn{margin-right:-10px}
.sheetcard{margin-top:7px}
.box{padding:15px;background:#f4f6f9;border-radius:13px;margin:5px 0 14px}
.box strong{font-size:19px;display:block}
.box p+p{margin-top:6px}
.staticrow{cursor:default}
.historyrow{display:block;font-size:14px;font-weight:500;width:100%}
.historyrow small{margin-top:2px}
.mapstands{display:flex;gap:8px;flex-wrap:wrap;margin:4px 0 10px}
@media(min-width:880px){
  .split{grid-template-columns:1fr 1.12fr;gap:22px;align-items:start}
  .roster{margin-top:0}
  .title{padding-top:0}
  .desktopmap{display:block}
  .panel{border-radius:20px;margin:auto;padding-bottom:21px}
  .overlay{align-items:center}
}
@media(max-width:359px){
  .tabs{gap:17px}
  .line{gap:6px;font-size:14px}
  .tag{padding:4px 6px}
  .card{padding-inline:11px}
  .stats button{font-size:12px}
  .stats b{font-size:20px}
}
</style>
