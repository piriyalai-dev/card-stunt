<script setup lang="ts">
/**
 * 👥 จัดการนักเรียนรายห้อง — เลือกงาน → ระดับชั้น → ห้อง → กำหนดตำแหน่ง/ฝ่ายรายคน
 *
 * - รายชื่อจาก PIRIvoice (/pirivoice-users/grade) · ระดับ active ปีปัจจุบัน
 * - ตำแหน่งเป็น global แต่ assignment ผูก event · 'ขึ้นนั่ง' derive จาก seat_rosters
 * - 'สำรอง' เป็นตำแหน่งพิเศษ (checkbox ปกติ) + สลับกับคนขึ้นนั่งได้
 */
import { computed, onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import AppButton from '@/components/ui/AppButton.vue'
import AppEmptyState from '@/components/ui/AppEmptyState.vue'
import { useAuthStore } from '@/stores/auth'
import { listEvents } from '@/services/events'
import { listGrade, listLevels } from '@/services/pirivoiceUsers'
import {
  fetchPositionState,
  listEventPositions,
  listPositionMembers,
  setStudentPositions,
  swapReserveSeated,
} from '@/services/positions'
import {
  buildAssignmentIndex,
  buildSeatedIndex,
  positionsForStudent,
  resolveSeat,
  togglePosition,
} from '@/lib/positions'
import { errorMessage, naturalSortBy } from '@/lib/format'
import type {
  EventOut,
  PirivoiceGrade,
  PirivoiceRosterStudent,
  PositionMemberOut,
  PositionOut,
  PositionStateOut,
} from '@/types/domain'

const authStore = useAuthStore()
const router = useRouter()

const events = ref<EventOut[]>([])
const selectedEventId = ref<number | null>(null)
const levels = ref<string[]>([])
const selectedLevel = ref<string | null>(null)
const grade = ref<PirivoiceGrade | null>(null)
const selectedRoomCode = ref<string | null>(null)
const positions = ref<PositionOut[]>([])
const state = ref<PositionStateOut>({ assignments: [], seated: [] })
/** event ที่ state ปัจจุบันโหลดสำเร็จแล้ว — กันติ๊กตอน state ยังไม่ตรงงาน */
const stateEventId = ref<number | null>(null)
const search = ref('')
const loading = ref(false)
const gradeLoading = ref(false)
const stateLoading = ref(false)
const savingUserId = ref<number | null>(null)
const error = ref('')
const actionError = ref('')
const message = ref('')

// swap modal
const swapSeatedStudent = ref<PirivoiceRosterStudent | null>(null)
const reserveCandidates = ref<PositionMemberOut[]>([])
const reserveLoading = ref(false)
const reserveSearch = ref('')
const swapping = ref(false)

const canEdit = computed(() => authStore.hasPermission('MANAGE_ROSTERS'))
const canExport = computed(() => authStore.hasPermission('EXPORT'))
const positionOptions = computed(() => positions.value.filter((p) => p.system_key !== 'seated'))
const reservePosition = computed(
  () => positions.value.find((p) => p.system_key === 'reserve') ?? null,
)
const assignIndex = computed(() => buildAssignmentIndex(state.value.assignments))
const seatedIndex = computed(() => buildSeatedIndex(state.value.seated))
const sortedRooms = computed(() =>
  grade.value ? naturalSortBy(grade.value.rooms, (r) => r.room_code) : [],
)
const currentRoom = computed(
  () => sortedRooms.value.find((r) => r.room_code === selectedRoomCode.value) ?? null,
)
const students = computed(() => currentRoom.value?.students ?? [])
const filteredStudents = computed(() => {
  const q = search.value.trim().toLowerCase()
  if (!q) return students.value
  return students.value.filter((s) =>
    [s.full_name, s.nickname, s.student_id, s.student_no, s.room_code]
      .join(' ')
      .toLowerCase()
      .includes(q),
  )
})
const seatedCount = computed(
  () => students.value.filter((s) => resolveSeat(s, seatedIndex.value)).length,
)
const stateReady = computed(
  () => !stateLoading.value && stateEventId.value === selectedEventId.value,
)
const filteredReserveCandidates = computed(() => {
  const q = reserveSearch.value.trim().toLowerCase()
  if (!q) return reserveCandidates.value
  return reserveCandidates.value.filter((m) =>
    [m.student_name, m.classroom, m.student_code].join(' ').toLowerCase().includes(q),
  )
})

function studentSeat(student: PirivoiceRosterStudent): string | null {
  return resolveSeat(student, seatedIndex.value)
}

function isAssigned(student: PirivoiceRosterStudent, positionId: number): boolean {
  return positionsForStudent(assignIndex.value, student.pirivoice_user_id).has(positionId)
}

function canToggle(student: PirivoiceRosterStudent): boolean {
  return (
    canEdit.value &&
    stateReady.value &&
    student.pirivoice_user_id !== null &&
    student.has_account
  )
}

function defaultEvent(): EventOut | null {
  return events.value.find((e) => e.status === 'active') ?? events.value[0] ?? null
}

async function loadPositionsAndState(): Promise<void> {
  if (!selectedEventId.value) return
  const eventId = selectedEventId.value
  stateLoading.value = true
  // 🔒 ล้าง state งานเก่าทันที + ห้ามติ๊กจนกว่าจะโหลดงานใหม่สำเร็จ
  stateEventId.value = null
  state.value = { assignments: [], seated: [] }
  try {
    const [pos, st] = await Promise.all([
      listEventPositions(eventId),
      fetchPositionState(eventId),
    ])
    if (selectedEventId.value !== eventId) return // ผู้ใช้สลับงานไปแล้ว — ทิ้งผลเก่า
    positions.value = pos
    state.value = st
    stateEventId.value = eventId
  } catch (e) {
    if (selectedEventId.value === eventId) actionError.value = errorMessage(e)
  } finally {
    if (selectedEventId.value === eventId) stateLoading.value = false
  }
}

async function loadGrade(level: string): Promise<void> {
  const requested = level
  gradeLoading.value = true
  error.value = ''
  // เคลียร์ของเก่าทันที — response ของชั้นก่อนหน้าต้องไม่ทับชั้นที่เลือกใหม่
  grade.value = null
  selectedRoomCode.value = null
  try {
    const result = await listGrade(requested)
    if (selectedLevel.value !== requested) return
    grade.value = result
    selectedRoomCode.value =
      naturalSortBy(result.rooms, (r) => r.room_code)[0]?.room_code ?? null
  } catch (e) {
    if (selectedLevel.value === requested) {
      grade.value = null
      selectedRoomCode.value = null
      error.value = errorMessage(e)
    }
  } finally {
    if (selectedLevel.value === requested) gradeLoading.value = false
  }
}

async function loadLevels(): Promise<void> {
  try {
    levels.value = await listLevels()
    const first = levels.value[0] ?? null
    selectedLevel.value = first
    if (first) await loadGrade(first)
  } catch (e) {
    error.value = errorMessage(e)
  }
}

async function loadEvents(): Promise<void> {
  try {
    events.value = await listEvents()
    const ev = defaultEvent()
    if (ev) {
      selectedEventId.value = ev.id
      await Promise.all([loadPositionsAndState(), loadLevels()])
    }
  } catch (e) {
    error.value = errorMessage(e)
  }
}

async function onEventChange(): Promise<void> {
  message.value = ''
  await loadPositionsAndState()
}

function selectLevel(level: string): void {
  if (!level || level === selectedLevel.value) return
  selectedLevel.value = level
  void loadGrade(level)
}

async function onToggle(
  student: PirivoiceRosterStudent,
  position: PositionOut,
  event: Event,
): Promise<void> {
  const checked = (event.target as HTMLInputElement).checked
  const uid = student.pirivoice_user_id
  if (uid === null || !selectedEventId.value || !canToggle(student)) return

  const current = [...positionsForStudent(assignIndex.value, uid)]
  const next = togglePosition(current, position.id, checked)
  const previous = state.value.assignments.map((a) => ({ ...a }))

  // optimistic
  if (checked) {
    state.value.assignments.push({ pirivoice_user_id: uid, position_id: position.id })
  } else {
    state.value.assignments = state.value.assignments.filter(
      (a) => !(a.pirivoice_user_id === uid && a.position_id === position.id),
    )
  }

  savingUserId.value = uid
  actionError.value = ''
  try {
    await setStudentPositions(selectedEventId.value, uid, next)
    message.value = `อัปเดตตำแหน่งของ ${student.full_name || 'นักเรียน'} แล้ว`
  } catch (e) {
    state.value.assignments = previous
    actionError.value = errorMessage(e)
  } finally {
    savingUserId.value = null
  }
}

async function openSwap(student: PirivoiceRosterStudent): Promise<void> {
  if (!selectedEventId.value || !reservePosition.value) return
  swapSeatedStudent.value = student
  reserveSearch.value = ''
  reserveLoading.value = true
  actionError.value = ''
  try {
    reserveCandidates.value = await listPositionMembers(
      selectedEventId.value,
      reservePosition.value.id,
    )
  } catch (e) {
    actionError.value = errorMessage(e)
    swapSeatedStudent.value = null
  } finally {
    reserveLoading.value = false
  }
}

async function confirmSwap(member: PositionMemberOut): Promise<void> {
  const seatedUid = swapSeatedStudent.value?.pirivoice_user_id
  const reserveUid = member.pirivoice_user_id
  if (!selectedEventId.value || seatedUid === null || seatedUid === undefined || reserveUid === null) {
    return
  }
  swapping.value = true
  actionError.value = ''
  try {
    const res = await swapReserveSeated(selectedEventId.value, seatedUid, reserveUid)
    message.value = `สลับสำเร็จ — ${member.student_name} ขึ้นนั่งที่ ${res.seat_label || '—'}`
    swapSeatedStudent.value = null
    await loadPositionsAndState()
  } catch (e) {
    actionError.value = errorMessage(e)
  } finally {
    swapping.value = false
  }
}

function goExport(): void {
  if (!selectedEventId.value || !selectedLevel.value) return
  void router.push({
    name: 'admin-positions-export',
    query: { event: String(selectedEventId.value), level: selectedLevel.value },
  })
}

onMounted(async () => {
  loading.value = true
  try {
    await loadEvents()
  } finally {
    loading.value = false
  }
})
</script>

<template>
  <div class="mx-auto w-full max-w-5xl">
    <header class="mb-4 flex flex-wrap items-start justify-between gap-3">
      <div>
        <h1 class="font-display text-title-l font-bold text-ink-1">จัดการนักเรียนรายห้อง</h1>
        <p class="mt-0.5 text-caption text-ink-2">
          เลือกงาน → ระดับชั้น → ห้อง แล้วกำหนดตำแหน่ง/ฝ่ายรายคน (กำหนดได้หลายตำแหน่ง)
        </p>
      </div>
      <AppButton v-if="canExport" variant="secondary" :disabled="!selectedEventId || !selectedLevel" @click="goExport">
        <template #icon><i class="bi bi-file-earmark-excel" aria-hidden="true" /></template>
        Export Excel
      </AppButton>
    </header>

    <p v-if="error" class="mb-3 rounded-control bg-danger-soft px-3 py-2 text-sm text-danger">{{ error }}</p>
    <p v-if="actionError" class="mb-3 rounded-control bg-danger-soft px-3 py-2 text-sm text-danger">{{ actionError }}</p>
    <p v-if="message" class="mb-3 rounded-control border border-ok-line bg-ok-soft px-3 py-2 text-sm font-semibold text-ok-strong">{{ message }}</p>

    <div v-if="loading" class="py-12 text-center text-ink-3">กำลังโหลด…</div>
    <template v-else>
      <div v-if="events.length === 0">
        <AppEmptyState icon="bi-calendar-x" title="ยังไม่มีงาน" description="สร้างงานในแดชบอร์ดก่อน แล้วกลับมาจัดรายชื่อ" />
      </div>

      <template v-else>
        <div class="mb-4 grid gap-3 sm:grid-cols-2">
          <label class="block">
            <span class="text-caption font-semibold text-ink-2">งาน</span>
            <select
              v-model="selectedEventId"
              class="mt-1 h-11 w-full rounded-control border border-line bg-surface px-3 text-body"
              @change="onEventChange"
            >
              <option v-for="e in events" :key="e.id" :value="e.id">{{ e.name }}</option>
            </select>
          </label>
          <div class="rounded-control border border-line bg-surface px-3 py-2">
            <div class="text-caption text-ink-2">
              ห้องนี้ขึ้นนั่ง {{ seatedCount }} / {{ students.length }} คน
            </div>
            <div v-if="stateLoading" class="mt-1 text-caption text-ink-3">กำลังโหลดสถานะ…</div>
          </div>
        </div>

        <!-- ระดับชั้น -->
        <div v-if="levels.length" class="mb-3 flex gap-2 overflow-x-auto pb-1">
          <button
            v-for="lvl in levels"
            :key="lvl"
            type="button"
            class="flex min-h-11 shrink-0 items-center rounded-control px-3 text-sm font-semibold transition-colors"
            :class="selectedLevel === lvl ? 'bg-brand text-white' : 'bg-surface text-ink-2 hover:bg-brand-tint'"
            @click="selectLevel(lvl)"
          >
            {{ lvl }}
          </button>
        </div>

        <!-- ห้อง -->
        <div v-if="sortedRooms.length" class="mb-3 flex gap-2 overflow-x-auto pb-1">
          <button
            v-for="room in sortedRooms"
            :key="room.room_code"
            type="button"
            class="flex min-h-11 shrink-0 items-center gap-1 rounded-control border px-3 text-sm font-semibold transition-colors"
            :class="selectedRoomCode === room.room_code
              ? 'border-brand bg-brand-tint text-brand'
              : 'border-line bg-surface text-ink-2 hover:border-brand'"
            @click="selectedRoomCode = room.room_code"
          >
            {{ room.room_code }}
            <span class="text-[11px] text-ink-3">{{ room.students.length }}</span>
          </button>
        </div>

        <div v-if="gradeLoading" class="py-10 text-center text-ink-3">กำลังโหลดรายชื่อ…</div>
        <div v-else-if="!grade || grade.rooms.length === 0">
          <AppEmptyState icon="bi-door-closed" title="ไม่พบห้องในระดับนี้" description="ตรวจสอบข้อมูลห้องใน PIRIvoice" />
        </div>
        <template v-else>
          <input
            v-model="search"
            type="search"
            placeholder="ค้นหาชื่อ / ชื่อเล่น / รหัส / เลขที่"
            class="mb-3 h-11 w-full rounded-control border border-line bg-surface px-3 text-body focus:border-brand focus:outline-none"
          />

          <div v-if="filteredStudents.length === 0" class="py-10 text-center text-ink-3">
            {{ search ? 'ไม่พบนักเรียนที่ค้นหา' : 'ห้องนี้ยังไม่มีนักเรียน' }}
          </div>

          <template v-else>
          <!-- desktop table -->
          <div class="hidden overflow-x-auto rounded-card border border-line bg-surface md:block">
            <table class="w-full text-left text-sm">
              <thead class="bg-canvas text-caption text-ink-2">
                <tr>
                  <th class="px-3 py-2">เลขที่</th>
                  <th class="px-3 py-2">ชื่อ</th>
                  <th class="px-3 py-2">ขึ้นนั่ง</th>
                  <th class="px-3 py-2">ตำแหน่ง/ฝ่าย</th>
                  <th class="px-3 py-2" />
                </tr>
              </thead>
              <tbody>
                <tr
                  v-for="s in filteredStudents"
                  :key="`${s.pirivoice_user_id ?? s.student_id}-${s.student_no}`"
                  class="border-t border-line align-top"
                >
                  <td class="w-14 px-3 py-3 text-center font-semibold text-ink-2">{{ s.student_no ?? '—' }}</td>
                  <td class="px-3 py-3">
                    <div class="font-semibold text-ink-1">{{ s.full_name || '—' }}</div>
                    <div class="text-caption text-ink-3">
                      {{ s.nickname ? `(${s.nickname}) · ` : '' }}{{ s.student_id || '' }}
                    </div>
                  </td>
                  <td class="px-3 py-3">
                    <span v-if="studentSeat(s)" class="rounded-full bg-brand-tint px-2 py-0.5 text-[11px] font-bold text-brand">
                      ขึ้นนั่ง · {{ studentSeat(s) }}
                    </span>
                    <span v-else class="text-caption text-ink-3">—</span>
                  </td>
                  <td class="px-3 py-3">
                    <div class="flex flex-wrap gap-1.5">
                      <label
                        v-for="p in positionOptions"
                        :key="p.id"
                        class="inline-flex items-center gap-1 rounded-full border px-2.5 py-1 text-xs font-semibold"
                        :class="isAssigned(s, p.id)
                          ? 'border-brand bg-brand-tint text-brand'
                          : 'border-line bg-surface text-ink-3'"
                      >
                        <input
                          type="checkbox"
                          class="h-3.5 w-3.5 accent-brand"
                          :checked="isAssigned(s, p.id)"
                          :disabled="!canToggle(s) || savingUserId !== null"
                          @change="onToggle(s, p, $event)"
                        />
                        {{ p.name }}
                      </label>
                    </div>
                    <div v-if="!canToggle(s)" class="mt-1 text-[11px] text-ink-3">
                      {{
                        stateLoading
                          ? 'กำลังโหลดสถานะตำแหน่ง…'
                          : stateEventId !== selectedEventId
                            ? 'โหลดสถานะตำแหน่งไม่สำเร็จ — ลองเลือกงานใหม่'
                            : !s.has_account
                              ? 'ไม่มีบัญชี PIRIvoice — ดูได้อย่างเดียว'
                              : 'ไม่มีสิทธิ์แก้ไข'
                      }}
                    </div>
                  </td>
                  <td class="w-28 px-3 py-3 text-right">
                    <button
                      v-if="studentSeat(s) && canEdit && reservePosition && s.pirivoice_user_id !== null"
                      type="button"
                      class="rounded-control border border-line px-2 py-1 text-caption font-semibold text-ink-2 hover:border-brand"
                      @click="openSwap(s)"
                    >
                      สลับกับสำรอง
                    </button>
                  </td>
                </tr>
              </tbody>
            </table>
          </div>

          <!-- mobile cards -->
          <div class="flex flex-col gap-2 md:hidden">
            <div
              v-for="s in filteredStudents"
              :key="`m-${s.pirivoice_user_id ?? s.student_id}-${s.student_no}`"
              class="rounded-card border border-line bg-surface p-3"
            >
              <div class="flex items-start justify-between gap-2">
                <div class="min-w-0">
                  <div class="truncate font-semibold text-ink-1">{{ s.full_name || '—' }}</div>
                  <div class="text-caption text-ink-3">
                    เลขที่ {{ s.student_no ?? '—' }}{{ s.nickname ? ` · ${s.nickname}` : '' }}
                  </div>
                </div>
                <span v-if="studentSeat(s)" class="shrink-0 rounded-full bg-brand-tint px-2 py-0.5 text-[11px] font-bold text-brand">
                  ขึ้นนั่ง · {{ studentSeat(s) }}
                </span>
              </div>
              <div class="mt-2 flex flex-wrap gap-1.5">
                <label
                  v-for="p in positionOptions"
                  :key="`m-${p.id}`"
                  class="inline-flex items-center gap-1 rounded-full border px-2.5 py-1 text-xs font-semibold"
                  :class="isAssigned(s, p.id)
                    ? 'border-brand bg-brand-tint text-brand'
                    : 'border-line bg-surface text-ink-3'"
                >
                  <input
                    type="checkbox"
                    class="h-3.5 w-3.5 accent-brand"
                    :checked="isAssigned(s, p.id)"
                    :disabled="!canToggle(s) || savingUserId !== null"
                    @change="onToggle(s, p, $event)"
                  />
                  {{ p.name }}
                </label>
              </div>
              <button
                v-if="studentSeat(s) && canEdit && reservePosition && s.pirivoice_user_id !== null"
                type="button"
                class="mt-2 h-9 w-full rounded-control border border-line text-caption font-semibold text-ink-2"
                @click="openSwap(s)"
              >
                สลับกับสำรอง
              </button>
            </div>
          </div>
          </template>
        </template>
      </template>
    </template>

    <!-- swap modal: seated student ↔ reserve member -->
    <div
      v-if="swapSeatedStudent"
      class="fixed inset-0 z-50 flex items-end justify-center bg-black/40 p-0 sm:items-center sm:p-4"
      @click.self="swapSeatedStudent = null"
    >
      <div class="flex max-h-[85vh] w-full flex-col overflow-hidden rounded-t-2xl bg-surface shadow-xl sm:max-w-lg sm:rounded-2xl">
        <div class="flex shrink-0 items-start justify-between gap-3 border-b border-line p-4">
          <div class="min-w-0">
            <h2 class="font-display text-title-m font-bold text-ink-1">สลับกับคนสำรอง</h2>
            <p class="mt-1 text-caption text-ink-2">
              {{ swapSeatedStudent.full_name }} (ขึ้นนั่ง) ↔ เลือกคนสำรองที่จะขึ้นนั่งแทน
            </p>
          </div>
          <button
            type="button"
            class="flex h-9 w-9 shrink-0 items-center justify-center rounded-control text-ink-2 hover:bg-canvas"
            aria-label="ปิด"
            @click="swapSeatedStudent = null"
          >
            <i class="bi bi-x-lg" aria-hidden="true" />
          </button>
        </div>
        <div class="min-h-0 flex-1 overflow-y-auto p-4">
          <input
            v-model="reserveSearch"
            type="search"
            placeholder="ค้นหาคนสำรอง"
            class="mb-2 h-11 w-full rounded-control border border-line bg-surface px-3 text-body"
          />
          <div v-if="reserveLoading" class="py-6 text-center text-ink-3">กำลังโหลด…</div>
          <div v-else-if="filteredReserveCandidates.length === 0" class="py-6 text-center text-ink-3">
            ไม่พบสมาชิกตำแหน่งสำรอง
          </div>
          <button
            v-for="m in filteredReserveCandidates"
            :key="m.pirivoice_user_id ?? m.student_code ?? m.student_name"
            type="button"
            class="flex w-full items-center gap-2 rounded-control px-3 py-2.5 text-left text-body hover:bg-brand-tint disabled:opacity-50"
            :disabled="swapping || m.pirivoice_user_id === null"
            @click="confirmSwap(m)"
          >
            <i class="bi bi-arrow-left-right text-ink-3" aria-hidden="true" />
            <span class="min-w-0 flex-1 truncate">
              {{ m.student_name }}
              <span class="text-caption text-ink-3">{{ m.classroom ? ` · ${m.classroom}` : '' }}</span>
            </span>
          </button>
        </div>
      </div>
    </div>
  </div>
</template>
