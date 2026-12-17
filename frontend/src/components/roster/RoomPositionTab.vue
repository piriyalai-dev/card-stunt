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
import {
  buildShirtSizeIndex,
  countFilledSizes,
  formatSizeLabel,
  matchesSeatedFilter,
  resolveShirtSize,
} from '@/lib/shirtSizes'
import { listGrade, listLevels } from '@/services/pirivoiceUsers'
import {
  fetchPositionState,
  listEventPositions,
  listPositionMembers,
  setStudentPositions,
  swapReserveSeated,
} from '@/services/positions'
import {
  fetchEventShirtSizes,
  listShirtSizeSets,
  setStudentShirtSize,
  updateEventShirtSizeSettings,
} from '@/services/shirtSizes'
import { useAuthStore } from '@/stores/auth'
import type {
  EventShirtSizeState,
  PirivoiceGrade,
  PirivoiceRosterStudent,
  PositionMemberOut,
  PositionOut,
  PositionStateOut,
  ShirtSizeEntry,
  ShirtSizeSetOut,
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

const shirtState = ref<EventShirtSizeState>({ set: null, entries: [] })
const shirtEventId = ref<number | null>(null)
const shirtSets = ref<ShirtSizeSetOut[]>([])
const shirtError = ref('')
const sizeSavingKey = ref<string | null>(null)
const switchingSet = ref(false)

const search = ref('')
const onlyOnStand = ref(false)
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
const shirtSizeIndex = computed(() => buildShirtSizeIndex(shirtState.value.entries))
const shirtSizes = computed(() => shirtState.value.set?.sizes ?? [])
const shirtReady = computed(() => shirtEventId.value === props.eventId)
const selectedShirtSetId = computed(() => shirtState.value.set?.id ?? null)
const shirtSetOptions = computed(() => {
  const list = [...shirtSets.value]
  const active = shirtState.value.set
  if (active && !list.some((set) => set.id === active.id)) list.unshift(active)
  return list
})

const sortedLevels = computed(() => naturalSortBy(levels.value, (l) => l))
const sortedRooms = computed(() =>
  grade.value ? naturalSortBy(grade.value.rooms, (r) => r.room_code) : [],
)
const currentRoom = computed(
  () => sortedRooms.value.find((r) => r.room_code === selectedRoomCode.value) ?? null,
)
const students = computed(() => currentRoom.value?.students ?? [])
const filledSizeCount = computed(
  () => countFilledSizes(students.value, shirtSizeIndex.value),
)

const filteredStudents = computed(() => {
  const q = search.value.trim().toLowerCase()
  let list = students.value
  if (onlyOnStand.value) {
    list = list.filter((s) => matchesSeatedFilter(studentSeat(s), true))
  }
  if (!q) return list
  return list.filter((s) =>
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

function sizeForStudent(student: PirivoiceRosterStudent): number | null {
  return resolveShirtSize(student, shirtSizeIndex.value)
}

function sizeLabelFor(student: PirivoiceRosterStudent): string {
  const sizeId = sizeForStudent(student)
  if (sizeId === null) return ''
  const size = shirtSizes.value.find((item) => item.id === sizeId)
  return size ? formatSizeLabel(size) : ''
}

function studentKey(student: PirivoiceRosterStudent): string {
  return String(student.pirivoice_user_id ?? student.student_id ?? '')
}

function canEditSize(student: PirivoiceRosterStudent): boolean {
  return (
    props.canEdit &&
    shirtReady.value &&
    shirtState.value.set !== null &&
    (student.pirivoice_user_id !== null || !!student.student_id)
  )
}

function sameShirtStudent(
  entry: ShirtSizeEntry,
  student: PirivoiceRosterStudent,
): boolean {
  if (entry.pirivoice_user_id !== null && student.pirivoice_user_id !== null) {
    return entry.pirivoice_user_id === student.pirivoice_user_id
  }
  return (
    !!entry.student_code
    && entry.student_code === String(student.student_id ?? '')
  )
}

async function onSizeChange(
  student: PirivoiceRosterStudent,
  domEvent: Event,
): Promise<void> {
  if (!canEditSize(student)) return
  const raw = (domEvent.target as HTMLSelectElement).value
  const sizeId = raw ? Number(raw) : null
  const key = studentKey(student)

  const previous = shirtState.value.entries.map((entry) => ({ ...entry }))
  const next = shirtState.value.entries.filter(
    (entry) => !sameShirtStudent(entry, student),
  )
  if (sizeId !== null) {
    next.push({
      pirivoice_user_id: student.pirivoice_user_id,
      student_code: student.student_id,
      student_name: student.full_name || student.student_id || '—',
      classroom: student.room_code ?? null,
      size_id: sizeId,
    })
  }
  shirtState.value = { ...shirtState.value, entries: next }

  sizeSavingKey.value = key
  actionError.value = ''
  try {
    await setStudentShirtSize(props.eventId, {
      pirivoice_user_id: student.pirivoice_user_id,
      student_code: student.student_id,
      student_name: student.full_name || student.student_id || '—',
      classroom: student.room_code ?? null,
      size_id: sizeId,
    })
    message.value = `อัปเดตไซส์เสื้อของ ${student.full_name || 'นักเรียน'} แล้ว`
  } catch (e) {
    shirtState.value = { ...shirtState.value, entries: previous }
    const restored = previous.find((entry) => sameShirtStudent(entry, student))
    ;(domEvent.target as HTMLSelectElement).value = restored
      ? String(restored.size_id)
      : ''
    actionError.value = errorMessage(e)
  } finally {
    sizeSavingKey.value = null
  }
}

async function onChangeSet(domEvent: Event): Promise<void> {
  const select = domEvent.target as HTMLSelectElement
  const nextId = Number(select.value)
  const previousId = selectedShirtSetId.value
  if (!nextId || nextId === previousId) return

  const entryCount = shirtState.value.entries.length
  if (entryCount > 0) {
    const ok = window.confirm(
      `เปลี่ยนชุดไซส์จะล้างไซส์ที่กรอกไว้ ${entryCount} รายการ ต้องการหรือไม่?`,
    )
    if (!ok) {
      select.value = previousId === null ? '' : String(previousId)
      return
    }
  }

  switchingSet.value = true
  actionError.value = ''
  try {
    shirtState.value = await updateEventShirtSizeSettings(
      props.eventId, nextId, entryCount > 0,
    )
    message.value = 'เปลี่ยนชุดไซส์แล้ว'
    await loadShirtSets()
  } catch (e) {
    select.value = previousId === null ? '' : String(previousId)
    actionError.value = errorMessage(e)
  } finally {
    switchingSet.value = false
  }
}

async function loadShirtSets(): Promise<void> {
  try {
    shirtSets.value = await listShirtSizeSets()
  } catch {
    // ใช้ชุดที่ event ใช้งานจาก state แทน — ไม่บล็อกหน้ารายชื่อ
    shirtSets.value = []
  }
}

async function loadPositionsAndState(): Promise<void> {
  const eventId = props.eventId
  stateLoading.value = true
  stateEventId.value = null
  shirtEventId.value = null
  state.value = { assignments: [], seated: [] }
  shirtState.value = { set: null, entries: [] }
  shirtError.value = ''
  try {
    const [posR, stR, shirtR] = await Promise.allSettled([
      listEventPositions(eventId),
      fetchPositionState(eventId),
      fetchEventShirtSizes(eventId),
    ])
    if (props.eventId !== eventId) return

    if (shirtR.status === 'fulfilled') {
      shirtState.value = shirtR.value
      shirtEventId.value = eventId
    } else {
      shirtError.value = errorMessage(shirtR.reason)
    }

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
    const [, lvls] = await Promise.all([
      loadPositionsAndState(),
      listLevels(),
      loadShirtSets(),
    ])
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

function goBadges(): void {
  if (!selectedLevel.value) return
  void router.push({
    name: 'event-exports',
    params: { eventId: props.eventId },
    query: {
      level: selectedLevel.value,
      ...(currentRoom.value?.room_code ? { room: currentRoom.value.room_code } : {}),
    },
  })
}

watch(() => props.eventId, () => {
  void loadPositionsAndState()
})

onMounted(init)
</script>

<template>
  <div class="min-w-0 space-y-4">
    <p v-if="error" class="rounded-control border border-danger/30 bg-danger-soft px-3 py-2 text-caption text-danger">{{ error }}</p>
    <p v-if="actionError" class="rounded-control border border-danger/30 bg-danger-soft px-3 py-2 text-caption text-danger">{{ actionError }}</p>
    <p v-if="shirtError" class="rounded-control border border-warn/30 bg-warn-soft px-3 py-2 text-caption text-warn">{{ shirtError }}</p>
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
              class="min-h-[48px] rounded-control px-3.5 text-sm font-semibold transition-colors"
              :class="selectedLevel === lvl ? 'bg-brand text-white' : 'bg-canvas text-ink-2 hover:bg-brand-tint hover:text-brand'"
              @click="selectLevel(lvl)"
            >
              {{ lvl }}
            </button>
          </div>

          <div class="flex min-w-0 max-w-full flex-wrap items-center gap-2">
            <AppButton
              v-if="canExport && selectedLevel"
              size="md"
              variant="secondary"
              class="!h-auto !min-h-[48px] !max-w-full !whitespace-normal !px-3.5 text-center"
              @click="goExportPositions"
            >
              <template #icon><i class="bi bi-file-earmark-excel" aria-hidden="true" /></template>
              Export Excel ตำแหน่ง
            </AppButton>
            <AppButton
              v-if="canExport && selectedLevel && currentRoom"
              size="md"
              variant="secondary"
              class="!h-auto !min-h-[48px] !max-w-full !whitespace-normal !px-3.5 text-center"
              @click="goBadges"
            >
              <template #icon><i class="bi bi-person-vcard" aria-hidden="true" /></template>
              ป้ายชื่อห้องนี้
            </AppButton>
          </div>
        </div>

        <div v-if="sortedRooms.length > 0" class="grid grid-cols-2 gap-1.5 sm:grid-cols-4 md:grid-cols-5 lg:grid-cols-7">
          <button
            v-for="room in sortedRooms"
            :key="room.room_code"
            type="button"
            class="flex min-h-[48px] min-w-0 items-center justify-between gap-1 rounded-control border px-2.5 py-2 text-sm font-semibold transition-colors"
            :class="selectedRoomCode === room.room_code
              ? 'border-brand bg-brand-tint text-brand'
              : 'border-line bg-surface text-ink-2 hover:border-brand/50 hover:text-ink-1'"
            @click="selectedRoomCode = room.room_code"
          >
            <span class="min-w-0 break-words">{{ room.room_code }}</span>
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
            <div class="flex flex-wrap items-center gap-2">
              <h3 class="font-display text-title-m font-bold text-ink-1">ห้อง {{ currentRoom?.room_code }}</h3>
              <span class="text-caption text-ink-2 tabular-nums">
                ขึ้นนั่ง {{ seatedCount }} / {{ students.length }} คน
              </span>
              <span class="text-caption text-ink-2 tabular-nums">
                กรอกไซส์ {{ filledSizeCount }} / {{ students.length }} คน
              </span>
              <span v-if="stateLoading" class="text-caption text-ink-3">(กำลังโหลดสถานะ…)</span>
            </div>
            <div class="mt-1.5 h-1.5 w-full max-w-xs overflow-hidden rounded-full bg-canvas">
              <div class="h-full rounded-full bg-brand transition-all" :style="{ width: `${seatedPct}%` }" />
            </div>
            <p v-if="canEdit && shirtReady && !shirtState.set" class="mt-1.5 text-caption text-warn">
              ยังไม่มีชุดไซส์ —
              <RouterLink :to="{ name: 'admin-shirt-sizes' }" class="inline-flex min-h-[48px] items-center font-semibold underline">
                ตั้งค่าชุดไซส์
              </RouterLink>
            </p>
          </div>

          <div class="flex flex-col gap-2 sm:items-end">
            <div class="flex flex-wrap items-center gap-2">
              <button
                type="button"
                class="flex min-h-[48px] items-center gap-1.5 rounded-control border px-3.5 text-xs font-semibold transition-colors disabled:cursor-not-allowed disabled:opacity-60"
                :class="onlyOnStand
                  ? 'border-brand bg-brand-tint text-brand'
                  : 'border-line bg-surface text-ink-2 hover:border-brand/50'"
                :aria-pressed="onlyOnStand"
                :disabled="!stateReady"
                @click="onlyOnStand = !onlyOnStand"
              >
                <i :class="onlyOnStand ? 'bi bi-check-circle-fill' : 'bi bi-circle'" aria-hidden="true" />
                เฉพาะคนที่ขึ้นแสตน
              </button>
              <div v-if="canEdit && shirtSetOptions.length > 0" class="flex w-full min-w-0 max-w-full flex-col gap-1 sm:w-auto">
                <select
                  class="field !min-h-[48px] w-full min-w-0 max-w-full !py-2 text-sm sm:w-auto"
                  :value="selectedShirtSetId ?? ''"
                  :disabled="switchingSet"
                  aria-label="ชุดไซส์ทั้งงาน (กระทบทุกห้อง)"
                  @change="onChangeSet"
                >
                  <option v-for="set in shirtSetOptions" :key="set.id" :value="set.id">
                    {{ set.name }}
                  </option>
                </select>
                <span class="text-[11px] text-ink-3">ชุดไซส์ทั้งงาน (กระทบทุกห้อง)</span>
              </div>
            </div>
            <div class="relative w-full sm:w-64">
              <i class="bi bi-search pointer-events-none absolute left-3 top-1/2 -translate-y-1/2 text-ink-3" aria-hidden="true" />
              <input
                v-model="search"
                type="search"
                placeholder="ค้นหาชื่อ / ชื่อเล่น / รหัส / เลขที่"
                class="field !min-h-[48px] !pl-9 !py-2 text-sm"
              />
            </div>
          </div>
        </div>

        <div v-if="filteredStudents.length === 0" class="py-10 text-center text-sm text-ink-3">
          {{ search
            ? 'ไม่พบนักเรียนที่ค้นหา'
            : onlyOnStand
              ? 'ไม่มีนักเรียนที่ขึ้นแสตนในห้องนี้'
              : 'ห้องนี้ยังไม่มีนักเรียน' }}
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
                  <th class="py-2 pr-3 font-semibold">ไซส์เสื้อ</th>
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
                    <select
                      v-if="canEditSize(s)"
                      class="field !min-h-[48px] !w-36 !py-2 text-sm"
                      :value="sizeForStudent(s) ?? ''"
                      :disabled="sizeSavingKey === studentKey(s)"
                      :aria-label="`ไซส์เสื้อของ ${s.full_name || 'นักเรียน'}`"
                      @change="onSizeChange(s, $event)"
                    >
                      <option value="">— ไม่ระบุ</option>
                      <option v-for="size in shirtSizes" :key="size.id" :value="size.id">
                        {{ formatSizeLabel(size) }}
                      </option>
                    </select>
                    <span v-else class="text-sm text-ink-2">{{ sizeLabelFor(s) || '—' }}</span>
                  </td>
                  <td class="py-3 pr-3">
                    <div class="flex flex-wrap gap-1.5">
                      <label
                        v-for="p in positionOptions"
                        :key="p.id"
                        class="inline-flex min-h-[48px] cursor-pointer items-center gap-1.5 rounded-full border px-3 py-1.5 text-xs font-semibold"
                        :class="isAssigned(s, p.id)
                          ? 'border-brand bg-brand-tint text-brand'
                          : 'border-line bg-surface text-ink-2'"
                      >
                        <input
                          type="checkbox"
                          class="h-4 w-4 shrink-0 accent-brand"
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
                  <td class="w-36 py-3 text-right">
                    <AppButton
                      v-if="studentSeat(s) && canEdit && reservePosition && s.pirivoice_user_id !== null"
                      size="md"
                      variant="secondary"
                      class="!min-h-[48px]"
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
              <div class="flex flex-wrap items-start justify-between gap-2">
                <div class="min-w-[min(100%,8rem)] flex-1">
                  <div class="break-words font-semibold text-ink-1">{{ s.full_name || '—' }}</div>
                  <div class="break-words text-caption text-ink-3">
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
                  class="inline-flex min-h-[48px] cursor-pointer items-center gap-1.5 rounded-full border px-3 py-1.5 text-xs font-semibold"
                  :class="isAssigned(s, p.id)
                    ? 'border-brand bg-brand-tint text-brand'
                    : 'border-line bg-surface text-ink-2'"
                >
                  <input
                    type="checkbox"
                    class="h-4 w-4 shrink-0 accent-brand"
                    :checked="isAssigned(s, p.id)"
                    :disabled="!canToggle(s) || savingUserId !== null"
                    @change="onToggle(s, p, $event)"
                  />
                  {{ p.name }}
                </label>
              </div>
              <div class="mt-2 flex items-center gap-2">
                <span class="shrink-0 text-caption text-ink-2">ไซส์เสื้อ</span>
                <select
                  v-if="canEditSize(s)"
                  class="field !min-h-[48px] min-w-0 flex-1 !py-2 text-sm"
                  :value="sizeForStudent(s) ?? ''"
                  :disabled="sizeSavingKey === studentKey(s)"
                  :aria-label="`ไซส์เสื้อของ ${s.full_name || 'นักเรียน'}`"
                  @change="onSizeChange(s, $event)"
                >
                  <option value="">— ไม่ระบุ</option>
                  <option v-for="size in shirtSizes" :key="`m-${size.id}`" :value="size.id">
                    {{ formatSizeLabel(size) }}
                  </option>
                </select>
                <span v-else class="text-sm text-ink-2">{{ sizeLabelFor(s) || '—' }}</span>
              </div>
              <div v-if="studentSeat(s) && canEdit && reservePosition && s.pirivoice_user_id !== null" class="mt-2">
                <AppButton block size="lg" variant="secondary" @click="openSwap(s)">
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
      :description="swapSeatedStudent ? `${swapSeatedStudent.full_name} (ขึ้นนั่ง ${studentSeat(swapSeatedStudent) || ''}) ↔ เลือกคนสำรองที่จะขึ้นนั่งแทน` : ''"
    >
      <div class="space-y-3">
        <div v-if="swapSeatedStudent" class="rounded-control border border-line bg-canvas p-3 text-caption">
          <div class="flex flex-wrap items-center justify-between gap-2">
            <span><strong class="text-ink-1">ออก:</strong> {{ swapSeatedStudent.full_name }} ({{ studentSeat(swapSeatedStudent) || 'ที่นั่ง' }})</span>
            <span class="font-semibold text-brand">เข้า: เลือกคนสำรองด้านล่าง</span>
          </div>
          <p class="mt-1.5 text-ink-3">
            หลังสลับ สถานะความพร้อมของที่นั่งจะรีเซ็ตสำหรับคนใหม่ ส่วนประวัติเหตุการณ์เดิมยังผูกกับผู้รายงานเดิม
          </p>
        </div>
        <input
          v-model="reserveSearch"
          type="search"
          placeholder="ค้นหาคนสำรอง"
          class="field !min-h-[48px]"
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
            class="flex min-h-[48px] w-full items-center gap-2 px-3 py-2.5 text-left text-body transition-colors hover:bg-brand-tint disabled:cursor-not-allowed disabled:bg-canvas disabled:text-ink-3"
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
