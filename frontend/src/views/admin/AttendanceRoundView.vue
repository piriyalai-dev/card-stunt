<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { RouterLink, useRoute, useRouter } from 'vue-router'
import AttendanceNetworkModal from '@/components/attendance/AttendanceNetworkModal.vue'
import AttendanceStandMap from '@/components/attendance/AttendanceStandMap.vue'
import PixelIcon from '@/components/pixel/PixelIcon.vue'
import PixelTitle from '@/components/pixel/PixelTitle.vue'
import AppButton from '@/components/ui/AppButton.vue'
import AppDropdown from '@/components/ui/AppDropdown.vue'
import AppModal from '@/components/ui/AppModal.vue'
import type { DropdownItem } from '@/components/ui/types'
import { useReadinessPoll } from '@/composables/useReadinessPoll'
import { reasonLabel, STATUS_LABELS } from '@/constants/readiness'
import { attendanceSeat, attendanceTime } from '@/lib/attendance'
import { errorMessage } from '@/lib/format'
import {
  summarizeAttendanceSnapshot,
  type StandColGroup,
  type StandLegendItem,
  type StandMapCellData,
} from '@/lib/standMap'
import {
  deleteAttendanceRound, downloadAttendanceExcel, fetchAttendanceRound, stopAttendanceRound,
} from '@/services/attendance'
import { saveBlob } from '@/services/exports'
import { useAuthStore } from '@/stores/auth'
import type { AttendanceDetail } from '@/types/attendance'
import type { ReadinessSeat, ReadinessSeatState } from '@/types/presence'

const PAGE_SIZE = 20

const route = useRoute()
const router = useRouter()
const auth = useAuthStore()
const eventId = computed(() => Number(route.params.eventId))
const roundId = computed(() => Number(route.params.roundId))
const listRoute = computed(() => ({
  name: 'event-attendance',
  params: { eventId: eventId.value },
  query: typeof route.query.before === 'string' ? { before: route.query.before } : {},
}))
const canManage = computed(() => auth.hasPermission('CONTROL_LIVE'))
const detail = ref<AttendanceDetail | null>(null)
const isStopped = computed(() => Boolean(detail.value?.ended_at))
const selectedRosterId = ref<number | null>(null)
const selectedCell = ref<{ standId: number; row: number; col: number } | null>(null)
const { data: readiness, stale, error: readinessError } = useReadinessPoll(() =>
  detail.value?.presence_enabled && !detail.value.ended_at ? eventId.value : null,
)
const search = ref('')
const filter = ref<'all' | 'present' | 'abnormal' | 'missing'>('all')
const visibleLimit = ref(PAGE_SIZE)
const detailError = ref('')
const actionError = ref('')
const deleteError = ref('')
const stopping = ref(false)
const deleting = ref(false)
const downloading = ref(false)
const confirmStop = ref(false)
const confirmDelete = ref(false)
let detailRequest: AbortController | undefined
let pollTimer: number | undefined

const menuItems: DropdownItem[] = [{
  label: 'ลบรอบเช็กชื่อ',
  icon: 'bi-trash',
  danger: true,
  onClick: () => {
    confirmStop.value = false
    deleteError.value = ''
    confirmDelete.value = true
  },
}]

const members = computed(() => detail.value?.members ?? [])
const selectedMember = computed(() => members.value.find(member => member.roster_id === selectedRosterId.value))
const standNames = computed(() => new Map(detail.value?.stands.map(stand => [stand.id, stand.name])))

const liveSeats = computed(() => {
  const byRoster = new Map<number, ReadinessSeat>()
  if (isStopped.value) return byRoster
  const data = readiness.value
  if (data?.event_id !== eventId.value || !data.presence_available || stale.value) return byRoster
  for (const stand of data.stands) {
    for (const seat of stand.seats) {
      if (seat.roster_id !== undefined) byRoster.set(seat.roster_id, seat)
    }
  }
  return byRoster
})

const connectionUnavailable = computed(() =>
  Boolean(!isStopped.value && detail.value?.presence_enabled && (
    stale.value || readinessError.value || readiness.value?.presence_available === false
  )),
)

const statesByRoster = computed(() => {
  const states = new Map<number, ReadinessSeatState>()
  for (const member of members.value) {
    if (isStopped.value) {
      states.set(member.roster_id, member.round_network ?? 'unknown')
      continue
    }
    const live = liveSeats.value.get(member.roster_id)
    const state = live && live.reason !== 'unverified' ? live.state : 'unknown'
    states.set(member.roster_id, state)
  }
  return states
})

const snapshotSummary = computed(() =>
  summarizeAttendanceSnapshot(members.value, statesByRoster.value),
)

const canShowAbnormalCount = computed(() =>
  isStopped.value
    ? Boolean(detail.value?.presence_enabled)
    : Boolean(detail.value?.presence_enabled && readiness.value && !connectionUnavailable.value),
)

const presentPct = computed(() => {
  const total = snapshotSummary.value.total
  if (total <= 0) return null
  return Math.round((snapshotSummary.value.present / total) * 1000) / 10
})

const visibleMembers = computed(() => {
  const term = search.value.trim().toLowerCase()
  return members.value.filter((member) => {
    const state = statesByRoster.value.get(member.roster_id) ?? 'unknown'
    if (filter.value === 'present' && !member.first_seen_at) return false
    if (filter.value === 'missing' && member.first_seen_at) return false
    if (filter.value === 'abnormal' && (!member.first_seen_at || (state !== 'degraded' && state !== 'unreachable'))) {
      return false
    }
    if (!term) return true
    return [member.student_name, member.student_code, attendanceSeat(member)].some(
      field => field?.toLowerCase().includes(term),
    )
  })
})

const displayedMembers = computed(() => visibleMembers.value.slice(0, visibleLimit.value))

const legend = computed<StandLegendItem[]>(() => [
  { state: 'healthy', label: isStopped.value ? 'พบการเข้าเว็บ' : 'พบการเข้าเว็บ · เชื่อมต่อดี', symbol: '✓' },
  {
    state: 'degraded',
    label: isStopped.value ? 'พบค่าผิดปกติ' : 'ควรตรวจ (ไม่เสถียร)',
    symbol: '!',
  },
  ...(!isStopped.value ? [{ state: 'unreachable' as const, label: 'ติดต่อไม่ได้ (ขณะนี้)', symbol: '×' }] : []),
  { state: 'unknown', label: 'ยังไม่พบการเข้าเว็บ', symbol: '–' },
  { state: 'blocked', label: 'ช่องปิด/บันได' },
])

const selectedLiveSeat = computed(() =>
  selectedMember.value && !isStopped.value
    ? liveSeats.value.get(selectedMember.value.roster_id)
    : undefined,
)

const standCells = computed(() => {
  const byStand = new Map<number, Record<string, StandMapCellData>>()
  for (const member of members.value) {
    const cells = byStand.get(member.stand_id) ?? {}
    const key = `${member.row_index},${member.col_index}`
    const state = statesByRoster.value.get(member.roster_id) ?? 'unknown'
    const seen = Boolean(member.first_seen_at)
    const abnormal = state === 'degraded' || state === 'unreachable'

    let visualState: StandMapCellData['state'] = 'unknown'
    let statusText = 'ยังไม่พบการเข้าเว็บ'
    let badge = '–'
    let alert = false

    if (seen) {
      if (state === 'degraded') {
        visualState = 'degraded'
        statusText = isStopped.value ? 'พบการเข้าเว็บ · พบค่าผิดปกติ' : 'พบการเข้าเว็บ · ไม่เสถียร'
        badge = '✓ !'
        alert = true
      } else if (!isStopped.value && state === 'unreachable') {
        visualState = 'unreachable'
        statusText = 'พบการเข้าเว็บ · ติดต่อไม่ได้ขณะนี้'
        badge = '✓ ×'
        alert = true
      } else {
        visualState = 'healthy'
        statusText = isStopped.value && state === 'healthy'
          ? 'พบการเข้าเว็บ · ค่าที่วัดอยู่ในเกณฑ์'
          : 'พบการเข้าเว็บ'
        badge = '✓'
      }
    } else if (!isStopped.value && abnormal) {
      visualState = state === 'unreachable' ? 'unreachable' : 'degraded'
      statusText = state === 'unreachable' ? 'ยังไม่พบการเข้า · ติดต่อไม่ได้' : 'ยังไม่พบการเข้า · ไม่เสถียร'
      badge = state === 'unreachable' ? '– ×' : '– !'
      alert = true
    }

    cells[key] = {
      state: visualState,
      statusText,
      studentName: member.student_name,
      studentCode: member.student_code,
      badge,
      alert,
    }
    byStand.set(member.stand_id, cells)
  }
  return byStand
})

function summarizeStandGroup(standId: number) {
  return (group: StandColGroup): string => {
    const colSet = new Set(group.colIndices)
    let seenCount = 0
    let abnormalCount = 0
    for (const member of members.value) {
      if (member.stand_id !== standId || !colSet.has(member.col_index)) continue
      if (!member.first_seen_at) continue
      seenCount += 1
      const state = statesByRoster.value.get(member.roster_id)
      if (state === 'degraded' || state === 'unreachable') abnormalCount += 1
    }
    return abnormalCount > 0
      ? `พบการเข้าเว็บ ${seenCount} · ผิดปกติ ${abnormalCount}`
      : `พบการเข้าเว็บ ${seenCount}`
  }
}

async function refreshDetail(): Promise<void> {
  detailRequest?.abort()
  const id = roundId.value
  if (!Number.isSafeInteger(id) || id < 1) {
    detailError.value = 'ไม่พบรอบเช็กชื่อ'
    return
  }
  const controller = new AbortController()
  detailRequest = controller
  try {
    const result = await fetchAttendanceRound(eventId.value, id, controller.signal)
    if (controller.signal.aborted) return
    detail.value = result
    detailError.value = ''
  } catch (err) {
    if (!controller.signal.aborted) detailError.value = errorMessage(err)
  } finally {
    if (detailRequest === controller) detailRequest = undefined
  }
}

async function stopRound(): Promise<void> {
  if (stopping.value || deleting.value) return
  const targetPath = route.path
  stopping.value = true
  actionError.value = ''
  try {
    const stopped = await stopAttendanceRound(eventId.value, roundId.value)
    if (route.path !== targetPath) return
    if (detail.value?.id === stopped.id) detail.value = { ...detail.value, ...stopped }
    await refreshDetail()
  } catch (err) {
    actionError.value = errorMessage(err)
  } finally {
    confirmStop.value = false
    stopping.value = false
  }
}

async function deleteRound(): Promise<void> {
  if (deleting.value || stopping.value) return
  const destination = listRoute.value
  const targetPath = route.path
  deleting.value = true
  deleteError.value = ''
  try {
    await deleteAttendanceRound(eventId.value, roundId.value)
    if (route.path === targetPath) {
      await router.replace(destination)
    }
  } catch (err) {
    deleteError.value = errorMessage(err)
  } finally {
    deleting.value = false
  }
}

async function exportExcel(): Promise<void> {
  const id = eventId.value
  const round = detail.value
  if (!round || downloading.value) return
  downloading.value = true
  actionError.value = ''
  try {
    const workbook = await downloadAttendanceExcel(id, round.id)
    saveBlob(workbook, `attendance-${id}-round-${round.id}.xlsx`)
  } catch (err) {
    if (eventId.value === id) actionError.value = errorMessage(err)
  } finally {
    downloading.value = false
  }
}

function inspect(standId: number, cell: { row: number; col: number }): void {
  selectedCell.value = { standId, row: cell.row, col: cell.col }
  const member = members.value.find(item =>
    item.stand_id === standId && item.row_index === cell.row && item.col_index === cell.col,
  )
  if (member) selectedRosterId.value = member.roster_id
}

function openMemberModal(member: AttendanceDetail['members'][number]): void {
  selectedCell.value = { standId: member.stand_id, row: member.row_index, col: member.col_index }
  selectedRosterId.value = member.roster_id
}

watch([filter, search], () => {
  visibleLimit.value = PAGE_SIZE
})

watch([eventId, roundId], () => {
  selectedRosterId.value = null
  selectedCell.value = null
  visibleLimit.value = PAGE_SIZE
  detail.value = null
  detailError.value = ''
  actionError.value = ''
  confirmStop.value = false
  confirmDelete.value = false
  void refreshDetail()
}, { immediate: true })

onMounted(() => {
  pollTimer = window.setInterval(() => {
    if (document.hidden || stopping.value || deleting.value) return
    if (!detailRequest && !detail.value?.ended_at) void refreshDetail()
  }, 5000)
})
onBeforeUnmount(() => {
  window.clearInterval(pollTimer)
  detailRequest?.abort()
})
</script>

<template>
  <div class="pixel-ref attendance-round">
    <RouterLink :to="listRoute" class="text back-link">
      <PixelIcon name="left" />กลับรายการรอบ
    </RouterLink>

    <PixelTitle :title="detail ? attendanceTime(detail.started_at) : 'รายละเอียดรอบเช็กชื่อ'">
      <template v-if="detail" #badge>
        <span class="pill" :class="{ yes: !isStopped }">
          {{ isStopped ? 'สิ้นสุดแล้ว' : 'กำลังเช็กชื่อ' }}
        </span>
      </template>
      <template v-if="detail" #actions>
        <button
          v-if="auth.hasPermission('EXPORT')"
          type="button"
          class="text"
          :disabled="downloading"
          @click="exportExcel"
        >
          <PixelIcon name="print" />{{ downloading ? 'กำลังส่งออก…' : 'ส่งออก Excel' }}
        </button>
        <button
          v-if="canManage && !detail.ended_at"
          type="button"
          :disabled="stopping || deleting"
          @click="confirmStop = true"
        >
          หยุดรอบที่กำลังเปิด
        </button>
        <AppDropdown v-if="canManage && !stopping" :items="menuItems" label="ตัวเลือกรอบเช็กชื่อ" />
      </template>
    </PixelTitle>

    <p v-if="detail" class="note round-lead">
      {{
        detail.ended_at
          ? `สิ้นสุด ${attendanceTime(detail.ended_at)} · ข้อมูล ณ เปิดรอบ`
          : 'กำลังเปิดรับหลักฐานการเข้าเว็บจากอุปกรณ์'
      }}
    </p>

    <div v-if="detailError || actionError" role="alert" class="notice error-notice">
      <p>{{ actionError || detailError }}</p>
      <button v-if="detailError && !detail" type="button" @click="refreshDetail">ลองใหม่</button>
    </div>
    <section v-else-if="!detail" role="status" class="card">
      <p class="note">กำลังโหลดข้อมูลรอบ…</p>
    </section>

    <section v-if="confirmStop" class="card confirm-card" aria-label="ยืนยันหยุดรอบ">
      <p><b>หยุดรอบนี้และปิดการนับการเข้าเว็บ</b></p>
      <div class="row">
        <button type="button" class="primary" :disabled="stopping" @click="stopRound">
          {{ stopping ? 'กำลังหยุด…' : 'ยืนยันหยุดรอบ' }}
        </button>
        <button type="button" :disabled="stopping" @click="confirmStop = false">ยกเลิก</button>
      </div>
    </section>

    <AppModal
      :model-value="confirmDelete"
      title="ลบรอบเช็กชื่อ"
      :close-on-backdrop="!deleting"
      @update:model-value="!deleting && (confirmDelete = $event)"
    >
      <p class="text-sm text-ink-2">
        รอบ {{ attendanceTime(detail?.started_at ?? null) }} จะหายจากรายการพร้อมผลเช็กชื่อและประวัติการเชื่อมต่อ
        <template v-if="detail && !detail.ended_at"> การเช็กชื่อของรอบนี้จะหยุดทันที</template>
      </p>
      <p v-if="deleteError" role="alert" class="mt-3 text-sm text-danger">{{ deleteError }}</p>
      <template #footer>
        <div class="flex justify-end gap-2">
          <AppButton variant="secondary" size="lg" :disabled="deleting" @click="confirmDelete = false">ยกเลิก</AppButton>
          <AppButton variant="danger" size="lg" :loading="deleting" @click="deleteRound">ยืนยันลบรอบ</AppButton>
        </div>
      </template>
    </AppModal>

    <template v-if="detail">
      <p v-if="!detail.ended_at && !detail.presence_enabled" class="notice">
        รอบนี้ยังนับการเข้าเว็บได้ ระบบวัดปิงขณะนี้ถูกปิดอยู่
      </p>

      <section class="card round-summary" aria-label="สรุปรอบเช็กชื่อ">
        <div class="cardhead">
          <h2>สรุปการเข้าเว็บในรอบ</h2>
          <span class="small">{{ isStopped ? 'ภาพ ณ เปิดรอบ' : 'อัปเดตระหว่างรอบ' }}</span>
        </div>

        <p class="summary-headline">
          พบการเข้าเว็บ {{ snapshotSummary.present }}/{{ snapshotSummary.total }} คน
        </p>
        <p class="note summary-note">
          ยังไม่พบการเข้าเว็บ {{ snapshotSummary.missing }} คน
          <template v-if="canShowAbnormalCount">
            · ใน {{ snapshotSummary.present }} คนที่พบการเข้าเว็บ พบค่าผิดปกติ {{ snapshotSummary.abnormalInPresent }} คน
          </template>
          <template v-else-if="detail.presence_enabled">
            · ยังแสดงจำนวนค่าผิดปกติไม่ได้เพราะข้อมูลการเชื่อมต่อขาดช่วง
          </template>
        </p>

        <div v-if="presentPct !== null" class="bar" aria-hidden="true">
          <div :style="{ width: `${presentPct}%` }" />
        </div>
        <p v-if="presentPct !== null" class="small pct-line">
          พบการเข้าเว็บ {{ presentPct }}% ของรายชื่อ ณ เปิดรอบ
        </p>

        <div class="stat-grid">
          <div class="stat-cell">
            <span class="small">มีรายชื่อ (ณ เปิดรอบ)</span>
            <b>{{ snapshotSummary.total }}</b>
          </div>
          <div class="stat-cell stat-ok">
            <span class="small">พบการเข้าเว็บ</span>
            <b>{{ snapshotSummary.present }}</b>
          </div>
          <div class="stat-cell">
            <span class="small">ยังไม่พบการเข้าเว็บ</span>
            <b>{{ snapshotSummary.missing }}</b>
          </div>
          <div class="stat-cell" :class="{ 'stat-warn': canShowAbnormalCount && snapshotSummary.abnormalInPresent > 0 }">
            <span class="small">พบค่าผิดปกติ (ในกลุ่มเข้าเว็บ)</span>
            <b>{{ canShowAbnormalCount ? snapshotSummary.abnormalInPresent : '–' }}</b>
          </div>
        </div>
      </section>

      <section v-if="detail.stands.length" class="map-section" aria-labelledby="attendance-map">
        <div class="between map-head">
          <h2 id="attendance-map">ผังแสตนของรอบ</h2>
          <span class="small">{{ isStopped ? 'ภาพ ณ เปิดรอบ' : 'อัปเดตระหว่างรอบ' }}</span>
        </div>
        <AttendanceStandMap
          v-for="stand in detail.stands"
          :key="stand.id"
          :stand="stand"
          :cells="standCells.get(stand.id) ?? {}"
          :legend="legend"
          :selected="selectedCell?.standId === stand.id
            ? { row: selectedCell.row, col: selectedCell.col } : null"
          :summary-label="`พบการเข้าเว็บ ${snapshotSummary.present} จาก ${snapshotSummary.total} คน`"
          :group-summary="summarizeStandGroup(stand.id)"
          :orientation-note="isStopped ? 'ภาพ ณ เปิดรอบ' : 'อัปเดตระหว่างรอบ'"
          @inspect="inspect(stand.id, $event)"
        >
          <template #legend>
            <p class="note">
              {{ isStopped ? 'ข้อมูลที่บันทึกในรอบนี้ (ไม่นำสถานะสดมาทับ)' : 'การเข้าเว็บในรอบ + การเชื่อมต่อขณะนี้' }}
            </p>
            <p v-if="connectionUnavailable" role="status" class="notice">
              ข้อมูลการเชื่อมต่อขณะนี้ขาดช่วง
            </p>
          </template>
        </AttendanceStandMap>
      </section>

      <section class="card members-card">
        <div class="cardhead">
          <h2>รายชื่อในรอบ</h2>
          <span class="small">ตรงตามตัวกรอง {{ visibleMembers.length }} คน</span>
        </div>

        <div class="member-filters">
          <label class="search">
            <PixelIcon name="search" />
            <input
              v-model="search"
              type="search"
              aria-label="ค้นหานักเรียน"
              placeholder="ค้นหาชื่อ รหัส หรือที่นั่ง"
            />
          </label>
          <select v-model="filter" aria-label="กรองสถานะการเข้า" class="member-filter">
            <option value="all">ทุกสถานะ</option>
            <option value="present">พบการเข้าเว็บ</option>
            <option value="abnormal">พบค่าผิดปกติ</option>
            <option value="missing">ยังไม่พบการเข้าเว็บ</option>
          </select>
        </div>

        <div v-if="!visibleMembers.length" class="empty-block">
          <p class="empty">{{ members.length ? 'ไม่มีรายชื่อในตัวกรองนี้' : 'รอบนี้ไม่มีรายชื่อที่นั่ง' }}</p>
          <button
            v-if="members.length && (filter !== 'all' || search.trim())"
            type="button"
            @click="() => { filter = 'all'; search = '' }"
          >
            ล้างตัวกรอง
          </button>
        </div>

        <template v-else>
          <div class="member-table" role="table" aria-label="รายชื่อนักเรียนในรอบ">
            <div class="member-head" role="row">
              <span role="columnheader">นักเรียน</span>
              <span role="columnheader">ที่นั่ง</span>
              <span role="columnheader">สถานะ</span>
              <span role="columnheader">เข้าแรก</span>
            </div>
            <div
              v-for="member in displayedMembers"
              :key="member.roster_id"
              class="member-row"
              role="row"
            >
              <span class="member-cell cell-student" role="cell">
                <button
                  type="button"
                  class="member-name"
                  @click="openMemberModal(member)"
                >
                  {{ member.student_name }}
                </button>
                <span v-if="member.student_code" class="member-code">{{ member.student_code }}</span>
              </span>
              <span class="member-cell cell-seat" role="cell">
                <span class="cell-label">ที่นั่ง</span>
                {{ standNames.get(member.stand_id) }} · {{ attendanceSeat(member) }}
              </span>
              <span
                class="member-cell cell-status"
                :class="member.first_seen_at ? 'is-present' : 'is-missing'"
                role="cell"
              >
                <span class="cell-label">สถานะ</span>
                {{ member.first_seen_at ? 'พบการเข้าเว็บ' : 'ยังไม่พบการเข้าเว็บ' }}
                <span
                  v-if="member.first_seen_at && (statesByRoster.get(member.roster_id) === 'degraded' || statesByRoster.get(member.roster_id) === 'unreachable')"
                  class="abnormal"
                >
                  พบค่าผิดปกติ
                </span>
              </span>
              <span class="member-cell cell-time" role="cell">
                <span class="cell-label">เข้าแรก</span>
                {{ attendanceTime(member.first_seen_at) }}
              </span>
            </div>
          </div>

          <button
            v-if="visibleMembers.length > visibleLimit"
            type="button"
            class="full mt"
            @click="visibleLimit += PAGE_SIZE"
          >
            ดูเพิ่ม (เหลืออีก {{ visibleMembers.length - visibleLimit }} คน)
          </button>
        </template>
      </section>

      <AttendanceNetworkModal
        :event-id="eventId"
        :round-id="detail.id"
        :member="selectedMember"
        :live-status="selectedLiveSeat && (reasonLabel(selectedLiveSeat.reason) || STATUS_LABELS[selectedLiveSeat.state])"
        :live-rtt="selectedLiveSeat?.network.srtt_ms"
        @close="selectedRosterId = null"
      />
    </template>
  </div>
</template>

<style scoped>
.attendance-round {
  display: grid;
  gap: 14px;
}
.back-link {
  justify-self: start;
  display: inline-flex;
  align-items: center;
  gap: 6px;
  min-height: 44px;
  text-decoration: none;
  margin-bottom: -4px;
}
.attendance-round :deep(.title) {
  margin-bottom: 0;
}
.attendance-round :deep(.title .actions .relative > button) {
  border: 0;
  background: none;
  width: 48px;
  padding: 0;
}
.round-lead {
  margin: -8px 0 0;
}
.error-notice {
  display: grid;
  gap: 6px;
  justify-items: start;
  background: #fff0f2;
  color: var(--red);
}
.error-notice p {
  margin: 0;
}
.confirm-card {
  display: grid;
  gap: 10px;
}
.summary-headline {
  font-size: 19px;
  line-height: 1.45;
  font-weight: 700;
  margin: 4px 0 2px;
}
.summary-note {
  margin-top: 0;
}
.pct-line {
  margin-top: 4px;
}
.round-summary .bar {
  margin: 10px 0 2px;
}
.stat-grid {
  display: grid;
  grid-template-columns: repeat(4, minmax(0, 1fr));
  gap: 8px;
  margin-top: 14px;
}
.stat-cell {
  border: 1px solid var(--line);
  border-radius: 10px;
  padding: 8px 10px;
  background: var(--paper);
  display: grid;
  gap: 2px;
}
.stat-cell b {
  font-size: 22px;
  line-height: 1.2;
}
.stat-cell.stat-ok b {
  color: var(--green);
}
.stat-cell.stat-warn b {
  color: var(--amber);
}
.stat-cell .small {
  font-size: 12px;
  line-height: 1.35;
}
.map-section {
  display: grid;
  gap: 10px;
}
.map-head {
  gap: 8px;
  align-items: baseline;
}
.members-card {
  display: grid;
  gap: 10px;
}
.member-filters {
  display: grid;
  grid-template-columns: minmax(0, 1fr) 210px;
  gap: 8px;
}
.member-filter {
  width: 100%;
}
.empty-block {
  display: grid;
  gap: 10px;
  justify-items: start;
}
.member-table {
  display: grid;
  margin-top: 2px;
}
.member-head,
.member-row {
  display: grid;
  grid-template-columns: minmax(0, 1.5fr) minmax(0, 0.9fr) minmax(0, 1.1fr) minmax(0, 0.8fr);
  gap: 10px;
  align-items: center;
  padding: 10px 0;
  border-top: 1px solid var(--line);
}
.member-head {
  border-top: 0;
  padding: 4px 0 8px;
  font-size: 12px;
  color: var(--muted);
  font-weight: 600;
}
.member-row:last-child {
  padding-bottom: 0;
}
.member-cell {
  min-width: 0;
  font-size: 14px;
  line-height: 1.45;
  overflow-wrap: anywhere;
}
.cell-label {
  display: none;
  font-size: 12px;
  color: var(--muted);
  margin-right: 4px;
}
.member-name {
  background: none;
  border: 0;
  padding: 0;
  min-height: 44px;
  color: var(--red);
  font-weight: 700;
  justify-content: flex-start;
  text-align: left;
}
.member-code {
  display: inline-block;
  font-family: ui-monospace, SFMono-Regular, Menlo, monospace;
  font-size: 12px;
  color: var(--muted);
  margin-left: 4px;
}
.cell-seat,
.cell-time {
  font-size: 13px;
  color: var(--muted);
}
.cell-status.is-present {
  color: var(--green);
}
.cell-status.is-missing {
  color: var(--muted);
}
.abnormal {
  display: block;
  font-size: 12px;
  font-weight: 600;
  color: var(--amber);
}
@media (max-width: 760px) {
  .stat-grid {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }
  .member-filters {
    grid-template-columns: 1fr;
  }
  .member-head {
    display: none;
  }
  .member-row {
    grid-template-columns: minmax(0, 1fr) minmax(0, 0.9fr);
    gap: 2px 10px;
    align-items: start;
    padding: 12px 0;
  }
  .cell-student {
    grid-column: 1 / -1;
  }
  .cell-label {
    display: inline;
  }
}
@media (max-width: 359px) {
  .stat-grid {
    grid-template-columns: 1fr 1fr;
    gap: 6px;
  }
  .member-row {
    grid-template-columns: 1fr;
  }
}
</style>
