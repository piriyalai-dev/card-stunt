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
  <div class="min-w-0 space-y-5">
    <AppButton variant="text" size="lg" :to="listRoute">
      <i class="bi bi-arrow-left mr-1" aria-hidden="true" />
      กลับรายการรอบ
    </AppButton>

    <div class="flex flex-wrap items-start justify-between gap-3">
      <PageHeader
        class="mb-0 min-w-0 flex-1"
        :title="detail ? attendanceTime(detail.started_at) : 'รายละเอียดรอบเช็กชื่อ'"
        :description="
          detail?.ended_at
            ? `สิ้นสุด ${attendanceTime(detail.ended_at)} · ข้อมูล ณ เปิดรอบ`
            : (detail ? 'กำลังเปิดรับหลักฐานการเข้าเว็บจากอุปกรณ์' : undefined)
        "
      >
        <template v-if="detail" #actions>
          <AppButton v-if="auth.hasPermission('EXPORT')" variant="secondary" size="lg" :loading="downloading" @click="exportExcel">
            ส่งออก Excel
          </AppButton>
          <AppButton
            v-if="canManage && !detail.ended_at"
            variant="secondary" size="lg" :disabled="stopping || deleting" @click="confirmStop = true"
          >
            หยุดรอบที่กำลังเปิด
          </AppButton>
          <AppDropdown v-if="canManage && !stopping" :items="menuItems" label="ตัวเลือกรอบเช็กชื่อ" />
        </template>
      </PageHeader>

      <span
        v-if="detail"
        class="shrink-0 rounded-full border px-3 py-1 text-caption font-semibold"
        :class="isStopped ? 'border-line bg-canvas text-ink-2' : 'border-ok-line bg-ok-soft text-ok-strong'"
      >
        {{ isStopped ? 'สิ้นสุดแล้ว' : 'กำลังเช็กชื่อ' }}
      </span>
    </div>

    <div v-if="detailError || actionError" role="alert" class="space-y-2 rounded-control bg-danger-soft p-3 text-sm text-danger">
      <p>{{ actionError || detailError }}</p>
      <AppButton v-if="detailError && !detail" variant="secondary" size="lg" @click="refreshDetail">ลองใหม่</AppButton>
    </div>
    <p v-else-if="!detail" role="status" class="text-sm text-ink-2">กำลังโหลดข้อมูลรอบ…</p>

    <AppCard v-if="confirmStop" class="space-y-3">
      <p class="font-semibold">หยุดรอบนี้และปิดการนับการเข้าเว็บ</p>
      <div class="flex flex-wrap gap-2">
        <AppButton size="lg" :loading="stopping" @click="stopRound">ยืนยันหยุดรอบ</AppButton>
        <AppButton variant="secondary" size="lg" :disabled="stopping" @click="confirmStop = false">ยกเลิก</AppButton>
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
          <AppButton variant="secondary" size="lg" :disabled="deleting" @click="confirmDelete = false">ยกเลิก</AppButton>
          <AppButton variant="danger" size="lg" :loading="deleting" @click="deleteRound">ยืนยันลบรอบ</AppButton>
        </div>
      </template>
    </AppModal>

    <template v-if="detail">
      <p v-if="!detail.ended_at && !detail.presence_enabled" class="rounded-control bg-warn-soft p-3 text-sm text-warn">
        รอบนี้ยังนับการเข้าเว็บได้ ระบบวัดปิงขณะนี้ถูกปิดอยู่
      </p>

      <AppCard class="space-y-2">
        <p class="text-body font-semibold text-ink-1">
          พบการเข้าเว็บ {{ snapshotSummary.present }}/{{ snapshotSummary.total }} คน
        </p>
        <p class="text-caption text-ink-2">
          ยังไม่พบการเข้าเว็บ {{ snapshotSummary.missing }} คน
          <template v-if="canShowAbnormalCount">
            · ใน {{ snapshotSummary.present }} คนที่พบการเข้าเว็บ พบค่าผิดปกติ {{ snapshotSummary.abnormalInPresent }} คน
          </template>
        </p>
      </AppCard>

      <div class="grid grid-cols-2 gap-2 sm:grid-cols-4 sm:gap-4" aria-label="สรุปรอบเช็กชื่อ">
        <AppCard>
          <p class="text-caption text-ink-2">มีรายชื่อ (ณ เปิดรอบ)</p>
          <p class="text-title-m font-bold tabular-nums">{{ snapshotSummary.total }}</p>
        </AppCard>
        <AppCard>
          <p class="text-caption text-ink-2">พบการเข้าเว็บ</p>
          <p class="text-title-m font-bold tabular-nums text-ok-strong">{{ snapshotSummary.present }}</p>
        </AppCard>
        <AppCard>
          <p class="text-caption text-ink-2">ยังไม่พบการเข้าเว็บ</p>
          <p class="text-title-m font-bold tabular-nums">{{ snapshotSummary.missing }}</p>
        </AppCard>
        <AppCard>
          <p class="text-caption text-ink-2">พบค่าผิดปกติ (ในกลุ่มเข้าเว็บ)</p>
          <p class="text-title-m font-bold tabular-nums text-warn">
            {{ canShowAbnormalCount ? snapshotSummary.abnormalInPresent : '–' }}
          </p>
        </AppCard>
      </div>

      <section v-if="detail.stands.length" class="min-w-0 space-y-3" aria-labelledby="attendance-map">
        <h2 id="attendance-map" class="text-title-m font-bold">ผังแสตนของรอบ</h2>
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
            <p class="text-sm text-ink-2">
              {{ isStopped ? 'ข้อมูลที่บันทึกในรอบนี้ (ไม่นำสถานะสดมาทับ)' : 'การเข้าเว็บในรอบ + การเชื่อมต่อขณะนี้' }}
            </p>
            <p v-if="connectionUnavailable" role="status" class="text-sm text-warn">
              ข้อมูลการเชื่อมต่อขณะนี้ขาดช่วง
            </p>
          </template>
        </AttendanceStandMap>
      </section>

      <AppCard class="min-w-0 space-y-3">
        <div class="flex flex-wrap items-baseline justify-between gap-2">
          <h2 class="text-title-m font-bold">รายชื่อในรอบ</h2>
          <span class="text-caption text-ink-2 tabular-nums">
            ตรงตามตัวกรอง {{ visibleMembers.length }} คน
          </span>
        </div>

        <div class="flex flex-wrap gap-2">
          <input
            v-model="search"
            type="search"
            aria-label="ค้นหานักเรียน"
            placeholder="ค้นหาชื่อ รหัส หรือที่นั่ง"
            class="field min-h-[48px] min-w-[160px] flex-1 px-3"
          />
          <select
            v-model="filter"
            aria-label="กรองสถานะการเข้า"
            class="field min-h-[48px] min-w-[160px] bg-surface px-3 sm:w-auto"
          >
            <option value="all">ทุกสถานะ</option>
            <option value="present">พบการเข้าเว็บ</option>
            <option value="abnormal">พบค่าผิดปกติ</option>
            <option value="missing">ยังไม่พบการเข้าเว็บ</option>
          </select>
        </div>

        <div v-if="!visibleMembers.length" class="space-y-2 text-sm text-ink-2">
          <p>{{ members.length ? 'ไม่มีรายชื่อในตัวกรองนี้' : 'รอบนี้ไม่มีรายชื่อที่นั่ง' }}</p>
          <AppButton
            v-if="members.length && (filter !== 'all' || search.trim())"
            variant="secondary"
            size="lg"
            @click="() => { filter = 'all'; search = '' }"
          >
            ล้างตัวกรอง
          </AppButton>
        </div>

        <template v-else>
          <div class="max-w-full overflow-x-auto">
            <table class="w-full text-left text-sm">
              <thead class="bg-canvas text-ink-2">
                <tr>
                  <th scope="col" class="p-2">นักเรียน</th>
                  <th scope="col" class="p-2">ที่นั่ง</th>
                  <th scope="col" class="p-2">สถานะ</th>
                  <th scope="col" class="p-2">เข้าแรก</th>
                </tr>
              </thead>
              <tbody>
                <tr v-for="member in displayedMembers" :key="member.roster_id" class="border-b border-line">
                  <td class="p-1.5">
                    <button
                      type="button"
                      class="inline-flex min-h-[48px] items-center text-left font-semibold text-brand hover:underline"
                      @click="openMemberModal(member)"
                    >
                      {{ member.student_name }}
                    </button>
                    <span v-if="member.student_code" class="ml-1.5 font-mono text-caption text-ink-2">{{ member.student_code }}</span>
                  </td>
                  <td class="p-2 font-mono text-caption">{{ standNames.get(member.stand_id) }} · {{ attendanceSeat(member) }}</td>
                  <td class="p-2" :class="member.first_seen_at ? 'text-ok-strong' : 'text-ink-2'">
                    {{ member.first_seen_at ? 'พบการเข้าเว็บ' : 'ยังไม่พบการเข้าเว็บ' }}
                    <span
                      v-if="member.first_seen_at && (statesByRoster.get(member.roster_id) === 'degraded' || statesByRoster.get(member.roster_id) === 'unreachable')"
                      class="block text-caption font-semibold text-warn"
                    >
                      พบค่าผิดปกติ
                    </span>
                  </td>
                  <td class="p-2 text-caption">{{ attendanceTime(member.first_seen_at) }}</td>
                </tr>
              </tbody>
            </table>
          </div>

          <AppButton
            v-if="visibleMembers.length > visibleLimit"
            variant="secondary"
            size="lg"
            block
            @click="visibleLimit += PAGE_SIZE"
          >
            ดูเพิ่ม (เหลืออีก {{ visibleMembers.length - visibleLimit }} คน)
          </AppButton>
        </template>
      </AppCard>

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
