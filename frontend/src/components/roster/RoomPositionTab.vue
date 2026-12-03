<script setup lang="ts">
/**
 * 👥 Tab 2: ตำแหน่ง/ฝ่ายรายห้อง — เลือกชั้น → ห้อง (Natural Sort) → ติ๊กตำแหน่ง/สลับตัวสำรอง
 *
 * - ผูกกับ eventId ของ Workspace โดยตรง (ไม่ต้องเลือกงานซ้ำ)
 * - รายชื่อนักเรียนและห้องดึงจาก PIRIvoice (Natural Sort: ม.1/1..ม.1/14)
 * - กล่องความคืบหน้า "ขึ้นนั่ง" แนบเป็น progress bar กะทัดรัดในหัวรายการ (ไม่ปล่อยกล่องว่าง)
 */
import { computed, onMounted, ref, watch } from 'vue'
import { useRouter } from 'vue-router'
import AppButton from '@/components/ui/AppButton.vue'
import AppEmptyState from '@/components/ui/AppEmptyState.vue'
import AppModal from '@/components/ui/AppModal.vue'
import { errorMessage, naturalSortBy } from '@/lib/format'
import {
  buildAssignmentIndex,
  buildSeatedIndex,
  positionsForStudent,
  resolveSeat,
  togglePosition,
} from '@/lib/positions'
import { listGrade, listLevels } from '@/services/pirivoiceUsers'
import {
  fetchPositionState,
  listEventPositions,
  listPositionMembers,
  setStudentPositions,
  swapReserveSeated,
} from '@/services/positions'
import { useAuthStore } from '@/stores/auth'
import type {
  PirivoiceGrade,
  PirivoiceRosterStudent,
  PositionMemberOut,
  PositionOut,
  PositionStateOut,
} from '@/types/domain'

const props = defineProps<{
  eventId: number
  canEdit: boolean
}>()

const emit = defineEmits<{
  changed: []
}>()

const router = useRouter()
const authStore = useAuthStore()

const levels = ref<string[]>([])
const selectedLevel = ref<string | null>(null)
const grade = ref<PirivoiceGrade | null>(null)
const selectedRoomCode = ref<string | null>(null)

const positions = ref<PositionOut[]>([])
const state = ref<PositionStateOut>({ assignments: [], seated: [] })
const stateEventId = ref<number | null>(null)

const search = ref('')
const loading = ref(true)
const gradeLoading = ref(false)
const stateLoading = ref(false)
const savingUserId = ref<number | null>(null)
const error = ref('')
const actionError = ref('')
const message = ref('')

// ── Swap Modal ─────────────────────────────────────────────────────
const swapSeatedStudent = ref<PirivoiceRosterStudent | null>(null)
const swapOpen = computed({
  get: () => swapSeatedStudent.value !== null,
  set: (v: boolean) => {
    if (!v) swapSeatedStudent.value = null
  },
})
const reserveCandidates = ref<PositionMemberOut[]>([])
const reserveLoading = ref(false)
const reserveSearch = ref('')
const swapping = ref(false)

const canExport = computed(() => authStore.hasPermission('EXPORT'))
const positionOptions = computed(() => positions.value.filter((p) => p.system_key !== 'seated'))
const reservePosition = computed(
  () => positions.value.find((p) => p.system_key === 'reserve') ?? null,
)
const assignIndex = computed(() => buildAssignmentIndex(state.value.assignments))
const seatedIndex = computed(() => buildSeatedIndex(state.value.seated))

const sortedLevels = computed(() => naturalSortBy(levels.value, (l) => l))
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
const seatedPct = computed(() =>
  students.value.length > 0 ? Math.min(100, Math.round((seatedCount.value / students.value.length) * 100)) : 0,
)
const stateReady = computed(
  () => !stateLoading.value && stateEventId.value === props.eventId,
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
    props.canEdit &&
    stateReady.value &&
    student.pirivoice_user_id !== null &&
    student.has_account
  )
}

async function loadPositionsAndState(): Promise<void> {
  const eventId = props.eventId
  stateLoading.value = true
  stateEventId.value = null
  state.value = { assignments: [], seated: [] }
  try {
    const [posR, stR] = await Promise.allSettled([
      listEventPositions(eventId),
      fetchPositionState(eventId),
    ])
    if (props.eventId !== eventId) return
    if (posR.status === 'fulfilled') positions.value = posR.value
    if (posR.status === 'rejected') throw posR.reason
    if (stR.status === 'rejected') throw stR.reason
    state.value = stR.value
    stateEventId.value = eventId
  } catch (e) {
    if (props.eventId === eventId) actionError.value = errorMessage(e)
  } finally {
    if (props.eventId === eventId) stateLoading.value = false
  }
}

async function loadGrade(level: string): Promise<void> {
  const requested = level
  gradeLoading.value = true
  error.value = ''
  grade.value = null
  selectedRoomCode.value = null
  try {
    const result = await listGrade(requested)
    if (selectedLevel.value !== requested) return
    grade.value = result
    const firstSorted = naturalSortBy(result.rooms, (r) => r.room_code)[0]
    selectedRoomCode.value = firstSorted?.room_code ?? null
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

function selectLevel(level: string): void {
  if (!level || level === selectedLevel.value) return
  selectedLevel.value = level
  void loadGrade(level)
}

async function init(): Promise<void> {
  loading.value = true
  error.value = ''
  try {
    const [, lvls] = await Promise.all([loadPositionsAndState(), listLevels()])
    levels.value = lvls
    const first = naturalSortBy(lvls, (l) => l)[0] ?? null
    selectedLevel.value = first
    if (first) await loadGrade(first)
  } catch (e) {
    error.value = errorMessage(e)
  } finally {
    loading.value = false
  }
}

defineExpose({ reloadState: loadPositionsAndState })

async function onToggle(
  student: PirivoiceRosterStudent,
  position: PositionOut,
  domEvent: Event,
): Promise<void> {
  const checked = (domEvent.target as HTMLInputElement).checked
  const uid = student.pirivoice_user_id
  if (uid === null || !canToggle(student)) return

  const current = [...positionsForStudent(assignIndex.value, uid)]
  const next = togglePosition(current, position.id, checked)
  const previous = state.value.assignments.map((a) => ({ ...a }))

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
    await setStudentPositions(props.eventId, uid, next)
    message.value = `อัปเดตตำแหน่งของ ${student.full_name || 'นักเรียน'} แล้ว`
  } catch (e) {
    state.value.assignments = previous
    actionError.value = errorMessage(e)
  } finally {
    savingUserId.value = null
  }
}

async function openSwap(student: PirivoiceRosterStudent): Promise<void> {
  if (!reservePosition.value) return
  swapSeatedStudent.value = student
  reserveSearch.value = ''
  reserveLoading.value = true
  actionError.value = ''
  try {
    reserveCandidates.value = await listPositionMembers(props.eventId, reservePosition.value.id)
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
  if (seatedUid === null || seatedUid === undefined || reserveUid === null) return
  swapping.value = true
  actionError.value = ''
  try {
    const res = await swapReserveSeated(props.eventId, seatedUid, reserveUid)
    message.value = `สลับสำเร็จ — ${member.student_name} ขึ้นนั่งที่ ${res.seat_label || '—'}`
    swapSeatedStudent.value = null
    await loadPositionsAndState()
    emit('changed')
  } catch (e) {
    actionError.value = errorMessage(e)
  } finally {
    swapping.value = false
  }
}

function goExportPositions(): void {
  if (!selectedLevel.value) return
  void router.push({
    name: 'event-exports',
    params: { eventId: props.eventId },
    query: { level: selectedLevel.value },
  })
}

watch(() => props.eventId, () => {
  void loadPositionsAndState()
})

onMounted(init)
</script>

<template>
  <div class="space-y-4">
    <p v-if="error" class="rounded-control border border-danger/30 bg-danger-soft px-3 py-2 text-caption text-danger">{{ error }}</p>
    <p v-if="actionError" class="rounded-control border border-danger/30 bg-danger-soft px-3 py-2 text-caption text-danger">{{ actionError }}</p>
    <p v-if="message" class="rounded-control border border-ok-line bg-ok-soft px-3 py-2 text-caption font-semibold text-ok-strong">{{ message }}</p>

    <div v-if="loading" class="h-44 rounded-card border border-line bg-surface skeleton-shimmer" />

    <template v-else>
      <!-- เลือกระดับชั้น + ห้อง (Wrapping Grid + Natural Sort ไม่ต้องไถข้าง) -->
      <section class="rounded-card border border-line bg-surface p-3.5 space-y-3">
        <div class="flex flex-wrap items-center justify-between gap-2">
          <div class="flex flex-wrap gap-1.5">
            <button
              v-for="lvl in sortedLevels"
              :key="lvl"
              type="button"
              class="min-h-10 rounded-control px-3 text-sm font-semibold transition-colors"
              :class="selectedLevel === lvl ? 'bg-brand text-white' : 'bg-canvas text-ink-2 hover:bg-brand-tint hover:text-brand'"
              @click="selectLevel(lvl)"
            >
              {{ lvl }}
            </button>
          </div>

          <AppButton
            v-if="canExport && selectedLevel"
            size="sm"
            variant="secondary"
            @click="goExportPositions"
          >
            <template #icon><i class="bi bi-file-earmark-excel" aria-hidden="true" /></template>
            Export Excel ตำแหน่ง
          </AppButton>
        </div>

        <div v-if="sortedRooms.length > 0" class="grid grid-cols-3 gap-1.5 sm:grid-cols-5 lg:grid-cols-7">
          <button
            v-for="room in sortedRooms"
            :key="room.room_code"
            type="button"
            class="flex min-h-10 items-center justify-between gap-1 rounded-control border px-2.5 py-1.5 text-sm font-semibold transition-colors"
            :class="selectedRoomCode === room.room_code
              ? 'border-brand bg-brand-tint text-brand'
              : 'border-line bg-surface text-ink-2 hover:border-brand/50 hover:text-ink-1'"
            @click="selectedRoomCode = room.room_code"
          >
            <span class="truncate">{{ room.room_code }}</span>
            <span class="shrink-0 text-[11px] tabular-nums opacity-75">{{ room.students.length }}</span>
          </button>
        </div>
      </section>

      <div v-if="gradeLoading" class="h-44 rounded-card border border-line bg-surface skeleton-shimmer" />

      <AppEmptyState
        v-else-if="!grade || sortedRooms.length === 0"
        icon="bi-door-closed"
        title="ไม่พบห้องในระดับนี้"
        description="ตรวจสอบข้อมูลห้องเรียนในระบบ PIRIvoice"
      />

      <section v-else class="rounded-card border border-line bg-surface p-3.5">
        <!-- หัวตาราง: ชื่อห้อง + Progress Bar กะทัดรัด + ช่องค้นหา -->
        <div class="mb-3 flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
          <div class="min-w-0 flex-1">
            <div class="flex items-center gap-2">
              <h3 class="font-display text-title-m font-bold text-ink-1">ห้อง {{ currentRoom?.room_code }}</h3>
              <span class="text-caption text-ink-2 tabular-nums">
                ขึ้นนั่ง {{ seatedCount }} / {{ students.length }} คน
              </span>
              <span v-if="stateLoading" class="text-caption text-ink-3">(กำลังโหลดสถานะ…)</span>
            </div>
            <div class="mt-1.5 h-1.5 w-full max-w-xs overflow-hidden rounded-full bg-canvas">
              <div class="h-full rounded-full bg-brand transition-all" :style="{ width: `${seatedPct}%` }" />
            </div>
          </div>

          <div class="relative sm:w-64">
            <i class="bi bi-search pointer-events-none absolute left-3 top-1/2 -translate-y-1/2 text-ink-3" aria-hidden="true" />
            <input
              v-model="search"
              type="search"
              placeholder="ค้นหาชื่อ / ชื่อเล่น / รหัส / เลขที่"
              class="field !h-10 !pl-9 !py-1.5 text-sm"
            />
          </div>
        </div>

        <div v-if="filteredStudents.length === 0" class="py-10 text-center text-sm text-ink-3">
          {{ search ? 'ไม่พบนักเรียนที่ค้นหา' : 'ห้องนี้ยังไม่มีนักเรียน' }}
        </div>

        <template v-else>
          <!-- Desktop Table -->
          <div class="hidden overflow-x-auto md:block">
            <table class="w-full text-left text-sm">
              <thead class="border-b border-line text-caption text-ink-2">
                <tr>
                  <th class="py-2 pr-3 font-semibold">เลขที่</th>
                  <th class="py-2 pr-3 font-semibold">ชื่อ</th>
                  <th class="py-2 pr-3 font-semibold">ขึ้นนั่ง</th>
                  <th class="py-2 pr-3 font-semibold">ตำแหน่ง/ฝ่าย</th>
                  <th class="py-2" />
                </tr>
              </thead>
              <tbody class="divide-y divide-line">
                <tr
                  v-for="s in filteredStudents"
                  :key="`${s.pirivoice_user_id ?? s.student_id}-${s.student_no}`"
                  class="align-top"
                >
                  <td class="w-14 py-3 pr-3 font-semibold text-ink-2 tabular-nums">{{ s.student_no ?? '—' }}</td>
                  <td class="py-3 pr-3">
                    <div class="font-semibold text-ink-1">{{ s.full_name || '—' }}</div>
                    <div class="text-caption text-ink-3">
                      {{ s.nickname ? `(${s.nickname}) · ` : '' }}{{ s.student_id || '' }}
                    </div>
                  </td>
                  <td class="py-3 pr-3">
                    <span v-if="studentSeat(s)" class="rounded-full bg-brand-tint px-2 py-0.5 text-[11px] font-bold text-brand">
                      ขึ้นนั่ง · {{ studentSeat(s) }}
                    </span>
                    <span v-else class="text-caption text-ink-3">—</span>
                  </td>
                  <td class="py-3 pr-3">
                    <div class="flex flex-wrap gap-1.5">
                      <label
                        v-for="p in positionOptions"
                        :key="p.id"
                        class="inline-flex items-center gap-1 rounded-full border px-2.5 py-1 text-xs font-semibold"
                        :class="isAssigned(s, p.id)
                          ? 'border-brand bg-brand-tint text-brand'
                          : 'border-line bg-surface text-ink-2'"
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
                          : stateEventId !== eventId
                            ? 'โหลดสถานะตำแหน่งไม่สำเร็จ'
                            : !s.has_account
                              ? 'ไม่มีบัญชี PIRIvoice — ดูได้อย่างเดียว'
                              : 'ไม่มีสิทธิ์แก้ไข'
                      }}
                    </div>
                  </td>
                  <td class="w-32 py-3 text-right">
                    <AppButton
                      v-if="studentSeat(s) && canEdit && reservePosition && s.pirivoice_user_id !== null"
                      size="sm"
                      variant="secondary"
                      @click="openSwap(s)"
                    >
                      สลับกับสำรอง
                    </AppButton>
                  </td>
                </tr>
              </tbody>
            </table>
          </div>

          <!-- Mobile Card List -->
          <div class="divide-y divide-line md:hidden">
            <div
              v-for="s in filteredStudents"
              :key="`m-${s.pirivoice_user_id ?? s.student_id}-${s.student_no}`"
              class="py-3 first:pt-0 last:pb-0"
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
                    : 'border-line bg-surface text-ink-2'"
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
              <div v-if="studentSeat(s) && canEdit && reservePosition && s.pirivoice_user_id !== null" class="mt-2">
                <AppButton block size="sm" variant="secondary" @click="openSwap(s)">
                  สลับกับสำรอง
                </AppButton>
              </div>
            </div>
          </div>
        </template>
      </section>
    </template>

    <!-- Swap Modal -->
    <AppModal
      v-model="swapOpen"
      title="สลับกับคนสำรอง"
      :description="swapSeatedStudent ? `${swapSeatedStudent.full_name} (ขึ้นนั่ง) ↔ เลือกคนสำรองที่จะขึ้นนั่งแทน` : ''"
    >
      <div class="space-y-2">
        <input
          v-model="reserveSearch"
          type="search"
          placeholder="ค้นหาคนสำรอง"
          class="field"
        />
        <div v-if="reserveLoading" class="py-6 text-center text-sm text-ink-3">กำลังโหลด…</div>
        <div v-else-if="filteredReserveCandidates.length === 0" class="py-6 text-center text-sm text-ink-3">
          ไม่พบสมาชิกตำแหน่งสำรอง
        </div>
        <div v-else class="divide-y divide-line">
          <button
            v-for="m in filteredReserveCandidates"
            :key="m.pirivoice_user_id ?? m.student_code ?? m.student_name"
            type="button"
            class="flex w-full items-center gap-2 px-2 py-2.5 text-left text-body transition-colors hover:bg-brand-tint disabled:cursor-not-allowed disabled:bg-canvas disabled:text-ink-3"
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
    </AppModal>
  </div>
</template>
