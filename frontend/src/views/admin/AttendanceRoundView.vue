<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import AttendanceNetworkModal from '@/components/attendance/AttendanceNetworkModal.vue'
import AttendanceStandMap from '@/components/attendance/AttendanceStandMap.vue'
import AppButton from '@/components/ui/AppButton.vue'
import AppCard from '@/components/ui/AppCard.vue'
import AppDropdown from '@/components/ui/AppDropdown.vue'
import AppModal from '@/components/ui/AppModal.vue'
import PageHeader from '@/components/ui/PageHeader.vue'
import type { DropdownItem } from '@/components/ui/types'
import { useReadinessPoll } from '@/composables/useReadinessPoll'
import { reasonLabel, STATUS_LABELS } from '@/constants/readiness'
import { attendanceSeat, attendanceTime } from '@/lib/attendance'
import { errorMessage } from '@/lib/format'
import {
  deleteAttendanceRound, downloadAttendanceExcel, fetchAttendanceRound, stopAttendanceRound,
} from '@/services/attendance'
import { saveBlob } from '@/services/exports'
import { useAuthStore } from '@/stores/auth'
import type { AttendanceDetail } from '@/types/attendance'
import type { ReadinessSeat, ReadinessSeatState } from '@/types/presence'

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
const selectedRosterId = ref<number | null>(null)
const { data: readiness, stale, error: readinessError } = useReadinessPoll(() =>
  detail.value?.presence_enabled && !detail.value.ended_at ? eventId.value : null,
)
const search = ref('')
const filter = ref<'all' | 'present' | 'missing'>('all')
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
const present = computed(() => members.value.filter(member => member.first_seen_at).length)
const visibleMembers = computed(() => {
  const term = search.value.trim().toLowerCase()
  return members.value.filter(member =>
    (filter.value === 'all' || Boolean(member.first_seen_at) === (filter.value === 'present'))
    && [member.student_name, member.student_code, attendanceSeat(member)].some(
      field => field?.toLowerCase().includes(term),
    ),
  )
})
const standNames = computed(() => new Map(detail.value?.stands.map(stand => [stand.id, stand.name])))
const liveSeats = computed(() => {
  const byRoster = new Map<number, ReadinessSeat>()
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
  Boolean(detail.value?.presence_enabled && !detail.value.ended_at && (
    stale.value || readinessError.value || readiness.value?.presence_available === false
  )),
)
const legend = computed(() => {
  const items = [
    { symbol: '✓', label: 'เข้าแล้ว', color: 'text-ink-1' },
    { symbol: '–', label: 'ยังไม่พบการเข้า', color: 'text-ink-1' },
    { symbol: '●', label: detail.value?.ended_at ? 'ค่าที่วัดอยู่ในเกณฑ์' : 'เชื่อมต่อดี', color: 'text-ok-strong' },
    { symbol: '!', label: detail.value?.ended_at ? 'พบค่าผิดปกติ' : 'ควรตรวจ', color: 'text-warn' },
  ]
  if (!detail.value?.ended_at) items.push({ symbol: '×', label: 'ติดต่อไม่ได้', color: 'text-danger' })
  items.push({ symbol: '●', label: 'ไม่มีข้อมูล', color: 'text-ink-3' })
  return items
})
const statesByRoster = computed(() => {
  const states = new Map<number, ReadinessSeatState>()
  for (const member of members.value) {
    const live = liveSeats.value.get(member.roster_id)
    const state = detail.value?.ended_at
      ? member.round_network ?? 'unknown'
      : live && live.reason !== 'unverified' ? live.state : 'unknown'
    states.set(member.roster_id, state)
  }
  return states
})
const checkedInWithIssues = computed(() => members.value.filter(member => {
  const state = statesByRoster.value.get(member.roster_id)
  return member.first_seen_at && (state === 'degraded' || state === 'unreachable')
}).length)
const selectedLiveSeat = computed(() =>
  selectedMember.value && !detail.value?.ended_at
    ? liveSeats.value.get(selectedMember.value.roster_id)
    : undefined,
)
const maps = computed(() => {
  const byStand = new Map<number, { statuses: Record<string, ReadinessSeatState>; marks: Record<string, string> }>()
  for (const member of members.value) {
    const cells = byStand.get(member.stand_id) ?? { statuses: {}, marks: {} }
    const key = `${member.row_index},${member.col_index}`
    const state = statesByRoster.value.get(member.roster_id) ?? 'unknown'
    cells.statuses[key] = state
    const attendanceMark = member.first_seen_at ? '✓' : '–'
    const networkMark = { healthy: '', degraded: '!', unreachable: '×', unknown: '' }[state]
    cells.marks[key] = networkMark ? `${attendanceMark} ${networkMark}` : attendanceMark
    byStand.set(member.stand_id, cells)
  }
  return byStand
})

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
  const member = members.value.find(item =>
    item.stand_id === standId && item.row_index === cell.row && item.col_index === cell.col,
  )
  if (member) selectedRosterId.value = member.roster_id
}

watch([eventId, roundId], () => {
  selectedRosterId.value = null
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
  <div class="space-y-5">
    <AppButton variant="text" :to="listRoute">
      <i class="bi bi-arrow-left mr-1" aria-hidden="true" />
      กลับรายการรอบ
    </AppButton>

    <PageHeader
      :title="detail ? attendanceTime(detail.started_at) : 'รายละเอียดรอบเช็กชื่อ'"
      :description="detail?.ended_at ? `สิ้นสุด ${attendanceTime(detail.ended_at)}` : (detail ? 'กำลังเช็กชื่อ' : undefined)"
    >
      <template v-if="detail" #actions>
        <AppButton v-if="auth.hasPermission('EXPORT')" variant="secondary" :loading="downloading" @click="exportExcel">
          ส่งออก Excel
        </AppButton>
        <AppButton
          v-if="canManage && !detail.ended_at"
          variant="secondary" :disabled="stopping || deleting" @click="confirmStop = true"
        >
          หยุดรอบที่กำลังเปิด
        </AppButton>
        <AppDropdown v-if="canManage && !stopping" :items="menuItems" label="ตัวเลือกรอบเช็กชื่อ" />
      </template>
    </PageHeader>

    <p v-if="detailError || actionError" role="alert" class="rounded-control bg-danger-soft p-3 text-sm text-danger">
      {{ actionError || detailError }}
    </p>
    <p v-else-if="!detail" role="status" class="text-sm text-ink-2">กำลังโหลดข้อมูลรอบ…</p>

    <AppCard v-if="confirmStop" class="space-y-3">
      <p class="font-semibold">หยุดรอบนี้และปิดการนับผู้เข้าใช้งาน</p>
      <div class="flex flex-wrap gap-2">
        <AppButton :loading="stopping" @click="stopRound">ยืนยันหยุดรอบ</AppButton>
        <AppButton variant="secondary" :disabled="stopping" @click="confirmStop = false">ยกเลิก</AppButton>
      </div>
    </AppCard>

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
          <AppButton variant="secondary" :disabled="deleting" @click="confirmDelete = false">ยกเลิก</AppButton>
          <AppButton variant="danger" :loading="deleting" @click="deleteRound">ยืนยันลบรอบ</AppButton>
        </div>
      </template>
    </AppModal>

    <template v-if="detail">
      <p v-if="!detail.ended_at && !detail.presence_enabled" class="rounded-control bg-warn-soft p-3 text-sm text-ink-2">
        รอบนี้ยังนับผู้เข้า Viewer ได้ ระบบวัดปิงถูกปิดอยู่
      </p>

      <section v-if="detail.stands.length" class="space-y-3" aria-labelledby="attendance-map">
        <h2 id="attendance-map" class="text-title-m font-bold">ผังแสตนรวม</h2>
        <AttendanceStandMap
          v-for="stand in detail.stands" :key="stand.id"
          :stand="stand"
          :statuses="maps.get(stand.id)?.statuses"
          :marks="maps.get(stand.id)?.marks"
          :selected="selectedMember?.stand_id === stand.id
            ? { row: selectedMember.row_index, col: selectedMember.col_index } : null"
          @inspect="inspect(stand.id, $event)"
        >
          <template #legend>
            <p class="text-sm text-ink-2">{{ detail.ended_at ? 'การเชื่อมต่อที่บันทึกในรอบ' : 'การเชื่อมต่อตอนนี้' }}</p>
            <p v-if="connectionUnavailable" role="status" class="text-sm text-warn">ข้อมูลการเชื่อมต่อสดขาดช่วง</p>
            <ul class="mb-2 flex shrink-0 flex-wrap gap-x-3 gap-y-1 text-sm text-ink-2" aria-label="ความหมายบนผัง">
              <li v-for="item in legend" :key="item.label">
                <span class="mr-0.5 font-bold" :class="item.color" aria-hidden="true">{{ item.symbol }}</span>
                {{ item.label }}
              </li>
            </ul>
          </template>
        </AttendanceStandMap>
      </section>

      <div class="grid grid-cols-2 gap-2 sm:grid-cols-4 sm:gap-4" aria-label="สรุปรอบเช็กชื่อ">
        <AppCard><p class="text-sm text-ink-2">มีรายชื่อ</p><p class="text-title-m font-bold tabular-nums">{{ members.length }}</p></AppCard>
        <AppCard><p class="text-sm text-ink-2">เข้าแล้ว</p><p class="text-title-m font-bold tabular-nums text-ok-strong">{{ present }}</p></AppCard>
        <AppCard><p class="text-sm text-ink-2">ยังไม่พบการเข้า</p><p class="text-title-m font-bold tabular-nums">{{ members.length - present }}</p></AppCard>
        <AppCard>
          <p class="text-sm text-ink-2">เข้าแล้วและพบปัญหา</p>
          <p class="text-title-m font-bold tabular-nums text-warn">
            {{ connectionUnavailable || (!detail.ended_at && (!detail.presence_enabled || !readiness)) ? '–' : checkedInWithIssues }}
          </p>
        </AppCard>
      </div>

      <AppCard class="space-y-3">
        <h2 class="text-title-m font-bold">รายชื่อนักเรียน</h2>
        <div class="flex flex-wrap gap-2">
          <input v-model="search" type="search" aria-label="ค้นหานักเรียน"
            placeholder="ค้นหาชื่อ รหัส หรือที่นั่ง" class="min-h-11 rounded-control border border-line px-3" />
          <select v-model="filter" aria-label="กรองสถานะการเข้า" class="min-h-11 rounded-control border border-line bg-surface px-3">
            <option value="all">ทุกสถานะ</option>
            <option value="present">เข้าแล้ว</option>
            <option value="missing">ยังไม่พบการเข้า</option>
          </select>
        </div>
        <p v-if="!visibleMembers.length" class="text-sm text-ink-2">
          {{ members.length ? 'ไม่พบรายชื่อที่ตรงกับตัวกรอง' : 'รอบนี้ไม่มีรายชื่อที่นั่ง' }}
        </p>
        <div v-else class="overflow-auto">
          <table class="w-full whitespace-nowrap text-left text-sm">
            <thead class="bg-canvas text-ink-2">
              <tr>
                <th scope="col" class="p-2">นักเรียน</th>
                <th scope="col" class="p-2">ที่นั่ง</th>
                <th scope="col" class="p-2">สถานะ</th>
                <th scope="col" class="p-2">เข้าแรก</th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="member in visibleMembers" :key="member.roster_id" class="border-b border-line">
                <td class="p-2">
                  <button type="button" class="font-semibold text-brand hover:underline" @click="selectedRosterId = member.roster_id">
                    {{ member.student_name }}
                  </button>
                  <span v-if="member.student_code" class="ml-2 text-ink-2">{{ member.student_code }}</span>
                </td>
                <td class="p-2">{{ standNames.get(member.stand_id) }} · {{ attendanceSeat(member) }}</td>
                <td class="p-2" :class="member.first_seen_at ? 'text-ok-strong' : 'text-ink-2'">
                  {{ member.first_seen_at ? 'เข้าแล้ว' : 'ยังไม่พบการเข้า' }}
                </td>
                <td class="p-2">{{ attendanceTime(member.first_seen_at) }}</td>
              </tr>
            </tbody>
          </table>
        </div>
      </AppCard>

      <AttendanceNetworkModal
        :event-id="eventId" :round-id="detail.id" :member="selectedMember"
        :live-status="selectedLiveSeat && (reasonLabel(selectedLiveSeat.reason) || STATUS_LABELS[selectedLiveSeat.state])"
        :live-rtt="selectedLiveSeat?.network.srtt_ms"
        @close="selectedRosterId = null"
      />
    </template>
  </div>
</template>
