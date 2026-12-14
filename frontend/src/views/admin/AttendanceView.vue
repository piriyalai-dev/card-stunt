<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { useRoute } from 'vue-router'
import AttendanceNetworkModal from '@/components/attendance/AttendanceNetworkModal.vue'
import SeatMapEditor from '@/components/stand/SeatMapEditor.vue'
import AppButton from '@/components/ui/AppButton.vue'
import AppCard from '@/components/ui/AppCard.vue'
import PageHeader from '@/components/ui/PageHeader.vue'
import { READINESS_COLORS } from '@/constants/readiness'
import { attendanceSeat, attendanceTime } from '@/lib/attendance'
import { errorMessage } from '@/lib/format'
import {
  downloadAttendanceExcel, fetchAttendanceRound, fetchAttendanceRounds, startAttendanceRound, stopAttendanceRound,
} from '@/services/attendance'
import { saveBlob } from '@/services/exports'
import { useAuthStore } from '@/stores/auth'
import type { AttendanceDetail, AttendanceRound, AttendanceRounds } from '@/types/attendance'

const route = useRoute()
const auth = useAuthStore()
const eventId = computed(() => Number(route.params.eventId))
const canManage = computed(() => auth.hasPermission('CONTROL_LIVE'))

const rounds = ref<AttendanceRounds | null>(null)
const olderRounds = ref<AttendanceRound[]>([])
const olderCursor = ref<number | null>(null)
const selectedRoundId = ref<number | null>(null)
const detail = ref<AttendanceDetail | null>(null)
const selectedRosterId = ref<number | null>(null)
const search = ref('')
const filter = ref<'all' | 'present' | 'missing'>('all')
const listError = ref('')
const detailError = ref('')
const actionError = ref('')
const changing = ref(false)
const downloading = ref(false)
const loadingOlder = ref(false)
const confirmStopId = ref<number | null>(null)
let listRequest: AbortController | undefined
let detailRequest: AbortController | undefined
let pollTimer: number | undefined

const members = computed(() => detail.value?.members ?? [])
const selectedMember = computed(() => members.value.find(member => member.roster_id === selectedRosterId.value))
const present = computed(() => members.value.filter(member => member.first_seen_at).length)
const allRounds = computed(() => {
  const current = rounds.value?.items ?? []
  const recentIds = new Set(current.map(round => round.id))
  return [...current, ...olderRounds.value.filter(round => !recentIds.has(round.id))]
})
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
const maps = computed(() => {
  const byStand = new Map<number, Record<string, string>>()
  for (const member of members.value) {
    const cells = byStand.get(member.stand_id) ?? {}
    cells[`${member.row_index},${member.col_index}`] = member.first_seen_at ? 'healthy' : 'unknown'
    byStand.set(member.stand_id, cells)
  }
  return byStand
})

async function refreshRounds(): Promise<void> {
  listRequest?.abort()
  const controller = new AbortController()
  listRequest = controller
  try {
    const result = await fetchAttendanceRounds(eventId.value, null, controller.signal)
    if (controller.signal.aborted) return
    // Keep the rounds that move off the first page while someone is browsing older rounds.
    const oldestRecent = result.items.at(-1)
    if (olderRounds.value.length && oldestRecent) {
      const displaced = rounds.value?.items.filter(round => round.id < oldestRecent.id) ?? []
      olderRounds.value = [...displaced, ...olderRounds.value]
    } else {
      olderCursor.value = result.next_before
    }
    rounds.value = result
    if (selectedRoundId.value === null) selectedRoundId.value = result.active_round_id ?? result.items[0]?.id ?? null
    listError.value = ''
  } catch (err) {
    if (!controller.signal.aborted) listError.value = errorMessage(err)
  } finally {
    if (listRequest === controller) listRequest = undefined
  }
}

async function loadOlder(): Promise<void> {
  if (!olderCursor.value || loadingOlder.value) return
  const id = eventId.value
  loadingOlder.value = true
  actionError.value = ''
  try {
    const result = await fetchAttendanceRounds(id, olderCursor.value)
    if (eventId.value !== id) return
    olderRounds.value = [...olderRounds.value, ...result.items]
    olderCursor.value = result.next_before
  } catch (err) {
    if (eventId.value === id) actionError.value = errorMessage(err)
  } finally {
    if (eventId.value === id) loadingOlder.value = false
  }
}

async function refreshDetail(): Promise<void> {
  detailRequest?.abort()
  const roundId = selectedRoundId.value
  if (roundId === null) return
  const controller = new AbortController()
  detailRequest = controller
  try {
    const result = await fetchAttendanceRound(eventId.value, roundId, controller.signal)
    if (controller.signal.aborted) return
    detail.value = result
    detailError.value = ''
  } catch (err) {
    if (!controller.signal.aborted) detailError.value = errorMessage(err)
  } finally {
    if (detailRequest === controller) detailRequest = undefined
  }
}

async function changeRound(stopId?: number): Promise<void> {
  if (changing.value) return
  const id = eventId.value
  changing.value = true
  actionError.value = ''
  try {
    const result = stopId === undefined
      ? await startAttendanceRound(id)
      : await stopAttendanceRound(id, stopId)
    if (eventId.value !== id) return
    const selectionChanged = selectedRoundId.value !== result.id
    selectedRoundId.value = result.id
    if (!selectionChanged) await refreshDetail()
  } catch (err) {
    if (eventId.value === id) actionError.value = errorMessage(err)
  } finally {
    if (eventId.value === id) {
      confirmStopId.value = null
      await refreshRounds()
      changing.value = false
    }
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

watch(eventId, () => {
  detailRequest?.abort()
  rounds.value = null
  olderRounds.value = []
  olderCursor.value = null
  selectedRoundId.value = null
  loadingOlder.value = false
  changing.value = false
  confirmStopId.value = null
  listError.value = ''
  actionError.value = ''
  void refreshRounds()
}, { immediate: true })

watch(selectedRoundId, () => {
  selectedRosterId.value = null
  detail.value = null
  detailError.value = ''
  void refreshDetail()
})

onMounted(() => {
  pollTimer = window.setInterval(() => {
    if (document.hidden || changing.value) return
    if (!listRequest) void refreshRounds()
    if (!detailRequest && detail.value?.ended_at == null) void refreshDetail()
  }, 5000)
})
onBeforeUnmount(() => {
  window.clearInterval(pollTimer)
  listRequest?.abort()
  detailRequest?.abort()
})
</script>

<template>
  <div class="space-y-5">
    <PageHeader title="เช็กชื่อนักเรียน" description="นับจากการเข้าใช้ Viewer ด้วยบัญชีในรายชื่อระหว่างที่เปิดรอบ">
      <template v-if="canManage && rounds" #actions>
        <AppButton
          v-if="rounds.active_round_id === null"
          :loading="changing"
          @click="changeRound()"
        >
          เพิ่มรอบเช็กชื่อ
        </AppButton>
        <AppButton v-else variant="secondary" :disabled="changing" @click="confirmStopId = rounds.active_round_id">
          หยุดรอบที่กำลังเปิด
        </AppButton>
      </template>
    </PageHeader>

    <p v-if="listError || actionError" role="alert" class="rounded-control bg-danger-soft p-3 text-sm text-danger">
      {{ actionError || listError }}
    </p>

    <AppCard v-if="confirmStopId !== null" class="space-y-3">
      <p class="font-semibold">หยุดรอบนี้และปิดการนับผู้เข้าใช้งาน</p>
      <div class="flex flex-wrap gap-2">
        <AppButton :loading="changing" @click="changeRound(confirmStopId)">ยืนยันหยุดรอบ</AppButton>
        <AppButton variant="secondary" :disabled="changing" @click="confirmStopId = null">ยกเลิก</AppButton>
      </div>
    </AppCard>

    <p v-if="!rounds && !listError" role="status" class="text-sm text-ink-2">กำลังโหลดรอบเช็กชื่อ…</p>
    <AppCard v-else-if="rounds && !allRounds.length && !listError">
      <p class="font-semibold">ยังไม่มีรอบเช็กชื่อ</p>
      <p v-if="canManage" class="mt-1 text-sm text-ink-2">กดเพิ่มรอบเช็กชื่อเพื่อเริ่มนับจากเวลาปัจจุบัน</p>
    </AppCard>

    <div v-if="allRounds.length" class="flex flex-wrap items-end gap-2">
      <label class="grid flex-1 gap-1 text-sm font-semibold sm:flex-none">
        รอบเช็กชื่อ
        <select v-model="selectedRoundId" class="form-input min-h-11 rounded-control border border-line bg-surface px-3">
          <option v-for="round in allRounds" :key="round.id" :value="round.id">
            {{ attendanceTime(round.started_at) }} · {{ round.ended_at ? 'จบรอบ' : 'กำลังเช็กชื่อ' }}
          </option>
        </select>
      </label>
      <AppButton v-if="olderCursor" variant="secondary" :loading="loadingOlder" @click="loadOlder">
        โหลดรอบย้อนหลัง
      </AppButton>
      <AppButton
        v-if="auth.hasPermission('EXPORT') && detail?.id === selectedRoundId"
        variant="secondary" :loading="downloading" @click="exportExcel"
      >
        ส่งออก Excel
      </AppButton>
    </div>

    <p v-if="detailError" role="alert" class="rounded-control bg-danger-soft p-3 text-sm text-danger">
      {{ detailError }}
    </p>
    <p v-else-if="selectedRoundId && !detail" role="status" class="text-sm text-ink-2">กำลังโหลดข้อมูลรอบ…</p>

    <template v-if="detail">
      <p class="text-sm text-ink-2">
        เริ่ม {{ attendanceTime(detail.started_at) }} ·
        {{ detail.ended_at ? `สิ้นสุด ${attendanceTime(detail.ended_at)}` : 'กำลังเช็กชื่อ' }}
      </p>
      <p v-if="!detail.ended_at && rounds && !rounds.presence_enabled" class="rounded-control bg-warn-soft p-3 text-sm text-ink-2">
        รอบนี้ยังนับผู้เข้า Viewer ได้ ระบบวัดปิงถูกปิดอยู่
      </p>

      <div class="grid grid-cols-3 gap-2 sm:gap-4">
        <AppCard><p class="text-sm text-ink-2">มีรายชื่อ</p><p class="text-title-m font-bold tabular-nums">{{ members.length }}</p></AppCard>
        <AppCard><p class="text-sm text-ink-2">เข้าแล้ว</p><p class="text-title-m font-bold tabular-nums text-ok-strong">{{ present }}</p></AppCard>
        <AppCard><p class="text-sm text-ink-2">ยังไม่พบการเข้า</p><p class="text-title-m font-bold tabular-nums">{{ members.length - present }}</p></AppCard>
      </div>

      <section v-if="detail.stands.length" class="space-y-3" aria-labelledby="attendance-map">
        <div class="flex flex-wrap items-baseline justify-between gap-2">
          <h2 id="attendance-map" class="text-title-m font-bold">ผังแสตนรวม</h2>
          <p class="text-sm text-ink-2"><span class="text-ok-strong">เขียว = เข้าแล้ว</span> · เทา = ยังไม่พบการเข้า</p>
        </div>
        <div class="grid gap-3 xl:grid-cols-2">
          <AppCard v-for="stand in detail.stands" :key="stand.id" class="min-w-0">
            <h3 class="mb-2 font-semibold">{{ stand.name }}</h3>
            <SeatMapEditor
              :rows="stand.rows"
              :cols="stand.cols"
              :row-direction="stand.row_direction"
              :col-direction="stand.col_direction"
              :row-label-style="stand.row_label_style"
              :col-label-style="stand.col_label_style"
              :row-prefix="stand.row_label_prefix"
              :col-prefix="stand.col_label_prefix"
              :blocked="stand.blocked_seats"
              :statuses="maps.get(stand.id)"
              :status-colors="READINESS_COLORS"
              :selected="selectedMember?.stand_id === stand.id
                ? { row: selectedMember.row_index, col: selectedMember.col_index } : null"
              :inspect-label="`ผังเช็กชื่อ ${stand.name}`"
              readonly inspect pan-mode
              hint="แตะที่นั่งเพื่อดูเวลาเข้าและประวัติปิง"
              @seat-click="inspect(stand.id, $event)"
            />
          </AppCard>
        </div>
      </section>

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
        @close="selectedRosterId = null"
      />
    </template>
  </div>
</template>
