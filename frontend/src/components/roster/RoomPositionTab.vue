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
import AppModal from '@/components/ui/AppModal.vue'
import PixelIcon from '@/components/pixel/PixelIcon.vue'
import PixelSheet from '@/components/pixel/PixelSheet.vue'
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

const positionNameById = computed(() => new Map(positions.value.map((p) => [p.id, p.name])))

function positionNamesFor(student: PirivoiceRosterStudent): string[] {
  if (student.pirivoice_user_id === null) return []
  return [...positionsForStudent(assignIndex.value, student.pirivoice_user_id)]
    .filter((id) => {
      const position = positions.value.find((p) => p.id === id)
      return !!position && position.system_key !== 'seated'
    })
    .map((id) => positionNameById.value.get(id))
    .filter((name): name is string => !!name)
}

function sizeSummaryFor(student: PirivoiceRosterStudent): string {
  const sizeId = sizeForStudent(student)
  if (sizeId === null) return ''
  const size = shirtSizes.value.find((item) => item.id === sizeId)
  if (!size) return ''
  return size.size_value && size.size_value !== size.label ? formatSizeLabel(size) : size.label
}

function studentSummary(student: PirivoiceRosterStudent): string {
  const parts: string[] = []
  const seat = studentSeat(student)
  if (seat) parts.push('ขึ้นนั่ง', seat)
  parts.push(...positionNamesFor(student))
  const size = sizeSummaryFor(student)
  parts.push(size ? `เสื้อ ${size}` : 'ยังไม่ระบุไซส์')
  return parts.join(' · ')
}

// Compact Reference-style rows: full position/size editing opens in a detail sheet.
const detailStudentId = ref<string | null>(null)
const detailStudent = computed(() =>
  detailStudentId.value === null
    ? null
    : students.value.find((s) => studentKey(s) === detailStudentId.value) ?? null,
)
const detailOpen = computed({
  get: () => detailStudent.value !== null,
  set: (value: boolean) => {
    if (!value) detailStudentId.value = null
  },
})

function openStudentDetail(student: PirivoiceRosterStudent): void {
  detailStudentId.value = studentKey(student)
}

function swapFromDetail(student: PirivoiceRosterStudent): void {
  detailStudentId.value = null
  void openSwap(student)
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
  <div class="pixel-ref roomTab">
    <p v-if="error" class="notice errorNotice" role="alert">{{ error }}</p>
    <p v-if="actionError" class="notice errorNotice" role="alert">{{ actionError }}</p>
    <p v-if="shirtError" class="notice warnNotice" role="status">{{ shirtError }}</p>
    <p v-if="message" class="notice good" role="status">{{ message }}</p>

    <div v-if="loading" class="card" role="status" aria-busy="true">
      <p class="note">กำลังโหลดรายชื่อห้อง…</p>
    </div>

    <template v-else>
      <!-- เลือกระดับชั้น + ห้อง -->
      <section class="card roomPicker">
        <div class="pickerTop">
          <div class="tabs levelTabs" role="group" aria-label="เลือกระดับชั้น">
            <button
              v-for="lvl in sortedLevels"
              :key="lvl"
              type="button"
              :class="{ selected: selectedLevel === lvl }"
              :aria-pressed="selectedLevel === lvl"
              @click="selectLevel(lvl)"
            >
              {{ lvl }}
            </button>
          </div>

          <div v-if="canExport && selectedLevel" class="row pickerActions">
            <button type="button" class="text" @click="goExportPositions">
              <PixelIcon name="list" />
              Export Excel ตำแหน่ง
            </button>
            <button v-if="currentRoom" type="button" class="text" @click="goBadges">
              <PixelIcon name="book" />
              ป้ายชื่อห้องนี้
            </button>
          </div>
        </div>

        <div
          v-if="sortedRooms.length > 0"
          class="roomGrid"
          role="group"
          aria-label="เลือกห้อง"
        >
          <button
            v-for="room in sortedRooms"
            :key="room.room_code"
            type="button"
            class="roomBtn"
            :class="{ selected: selectedRoomCode === room.room_code }"
            :aria-pressed="selectedRoomCode === room.room_code"
            @click="selectedRoomCode = room.room_code"
          >
            <span class="cut">{{ room.room_code }}</span>
            <small>{{ room.students.length }}</small>
          </button>
        </div>
      </section>

      <div v-if="gradeLoading" class="card" role="status" aria-busy="true">
        <p class="note">กำลังโหลดรายชื่อห้อง…</p>
      </div>

      <div v-else-if="!grade || sortedRooms.length === 0" class="card empty">
        <p><b>ไม่พบห้องในระดับนี้</b></p>
        <p class="note">ตรวจสอบข้อมูลห้องเรียนในระบบ PIRIvoice</p>
      </div>

      <section v-else class="card roomCard">
        <div class="cardhead roomHead">
          <div class="min-w-0">
            <div class="roomTitleRow">
              <h3>ห้อง {{ currentRoom?.room_code }}</h3>
              <span v-if="stateLoading" class="small">กำลังโหลดสถานะ…</span>
            </div>
            <p class="note roomCounts">
              ขึ้นนั่ง {{ seatedCount }} / {{ students.length }} คน
              · กรอกไซส์ {{ filledSizeCount }} / {{ students.length }} คน
            </p>
          </div>

          <div class="row roomHeadActions">
            <button
              type="button"
              class="text onlyToggle"
              :aria-pressed="onlyOnStand"
              :disabled="!stateReady"
              @click="onlyOnStand = !onlyOnStand"
            >
              <PixelIcon v-if="onlyOnStand" name="check" />
              เฉพาะคนที่ขึ้นแสตน
            </button>
          </div>
        </div>

        <div class="bar roomBar" aria-hidden="true">
          <div :style="{ width: `${seatedPct}%` }" />
        </div>

        <p v-if="canEdit && shirtReady && !shirtState.set" class="note warnText">
          ยังไม่มีชุดไซส์ —
          <RouterLink :to="{ name: 'admin-shirt-sizes' }" class="link">
            ตั้งค่าชุดไซส์
          </RouterLink>
        </p>

        <div class="roomTools">
          <label v-if="canEdit && shirtSetOptions.length > 0" class="shirtSetField">
            <select
              class="shirtSetSelect"
              :value="selectedShirtSetId ?? ''"
              :disabled="switchingSet"
              aria-label="ชุดไซส์ทั้งงาน (กระทบทุกห้อง)"
              @change="onChangeSet"
            >
              <option v-for="set in shirtSetOptions" :key="set.id" :value="set.id">
                {{ set.name }}
              </option>
            </select>
            <span class="small">ชุดไซส์ทั้งงาน (กระทบทุกห้อง)</span>
          </label>

          <label class="search roomSearch">
            <PixelIcon name="search" />
            <input
              v-model="search"
              type="search"
              placeholder="ค้นหาชื่อ / ชื่อเล่น / รหัส / เลขที่"
              aria-label="ค้นหานักเรียนในห้อง"
              autocomplete="off"
            />
          </label>
        </div>

        <div v-if="filteredStudents.length === 0" class="empty">
          {{
            search
              ? 'ไม่พบนักเรียนที่ค้นหา'
              : onlyOnStand
                ? 'ไม่มีนักเรียนที่ขึ้นแสตนในห้องนี้'
                : 'ห้องนี้ยังไม่มีนักเรียน'
          }}
        </div>

        <div v-else class="studentList">
          <div
            v-for="s in filteredStudents"
            :key="`${s.pirivoice_user_id ?? s.student_id}-${s.student_no}`"
            class="entry studentEntry"
          >
            <button
              type="button"
              class="bare grow studentRow"
              :aria-label="`ดูรายละเอียด ${s.full_name || 'นักเรียน'}`"
              @click="openStudentDetail(s)"
            >
              <span class="studentNo">{{ s.student_no ?? '—' }}</span>
              <span class="grow min-w-0 studentMain">
                <b class="cut">{{ s.full_name || '—' }}</b>
                <small class="cut">{{ studentSummary(s) }}</small>
              </span>
              <span class="chev"><PixelIcon name="right" /></span>
            </button>
          </div>
        </div>
      </section>
    </template>

    <!-- Student detail: full position/size controls keep the room list compact -->
    <PixelSheet
      v-model="detailOpen"
      :title="detailStudent?.full_name || 'รายละเอียดนักเรียน'"
      :description="detailStudent ? `${detailStudent.student_id || ''}${detailStudent.nickname ? ` · ${detailStudent.nickname}` : ''}${detailStudent.room_code ? ` · ${detailStudent.room_code}` : ''}` : undefined"
    >
      <div v-if="detailStudent" class="pixel-ref room-student-sheet">
        <div class="row sheetPills">
          <span v-if="studentSeat(detailStudent)" class="pill yes">ขึ้นนั่ง · {{ studentSeat(detailStudent) }}</span>
          <span class="pill">{{ sizeLabelFor(detailStudent) ? `เสื้อ ${sizeLabelFor(detailStudent)}` : 'ยังไม่ระบุไซส์' }}</span>
        </div>

        <div class="fieldGroup">
          <span class="fieldLabel">ตำแหน่ง/ฝ่าย</span>
          <div class="posRow">
            <label
              v-for="p in positionOptions"
              :key="p.id"
              class="posChip"
              :class="{ assigned: isAssigned(detailStudent, p.id) }"
            >
              <input
                type="checkbox"
                :checked="isAssigned(detailStudent, p.id)"
                :disabled="!canToggle(detailStudent) || savingUserId !== null"
                @change="onToggle(detailStudent, p, $event)"
              />
              {{ p.name }}
            </label>
          </div>
          <div v-if="!canToggle(detailStudent)" class="fieldHint">
            {{
              stateLoading
                ? 'กำลังโหลดสถานะตำแหน่ง…'
                : stateEventId !== eventId
                  ? 'โหลดสถานะตำแหน่งไม่สำเร็จ'
                  : !detailStudent.has_account
                    ? 'ไม่มีบัญชี PIRIvoice — ดูได้อย่างเดียว'
                    : 'ไม่มีสิทธิ์แก้ไข'
            }}
          </div>
        </div>

        <div class="fieldGroup sizeGroup">
          <span class="fieldLabel">ไซส์เสื้อ</span>
          <select
            v-if="canEditSize(detailStudent)"
            class="sizeSelect"
            :value="sizeForStudent(detailStudent) ?? ''"
            :disabled="sizeSavingKey === studentKey(detailStudent)"
            :aria-label="`ไซส์เสื้อของ ${detailStudent.full_name || 'นักเรียน'}`"
            @change="onSizeChange(detailStudent, $event)"
          >
            <option value="">— ไม่ระบุ</option>
            <option v-for="size in shirtSizes" :key="size.id" :value="size.id">
              {{ formatSizeLabel(size) }}
            </option>
          </select>
          <span v-else class="small sizeReadonly">{{ sizeLabelFor(detailStudent) || '—' }}</span>
        </div>

        <button
          v-if="studentSeat(detailStudent) && canEdit && reservePosition && detailStudent.pirivoice_user_id !== null"
          type="button"
          class="text swapBtn"
          @click="swapFromDetail(detailStudent)"
        >
          สลับกับสำรอง
        </button>
      </div>
    </PixelSheet>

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

<style scoped>
.roomTab {
  min-width: 0;
}
.roomTab .card + .card {
  margin-top: 12px;
}
.roomTab .notice.errorNotice {
  background: #fdecee;
  color: var(--red);
}
.roomTab .notice.warnNotice {
  background: #fff5e4;
  color: #814902;
}

/* ── room picker ─────────────────────────────────────────────────── */
.roomPicker {
  display: grid;
  gap: 10px;
}
.pickerTop {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px 12px;
  flex-wrap: wrap;
}
.roomTab .levelTabs {
  flex: 1 1 auto;
  min-width: 0;
  margin: 0;
  gap: 14px;
}
.pickerActions {
  margin-left: auto;
  gap: 2px;
  flex-wrap: wrap;
}
.pickerActions .text {
  flex: none;
  white-space: nowrap;
  padding: 0 6px;
  min-height: 48px;
}
.roomGrid {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(88px, 1fr));
  gap: 6px;
}
.roomBtn {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 6px;
  min-width: 0;
  min-height: 48px;
  padding: 6px 10px;
  border-radius: 10px;
  font-size: 14px;
  font-weight: 600;
  text-align: left;
}
.roomGrid .roomBtn.selected {
  border-color: var(--red);
  background: #fdecee;
  color: var(--red);
}
.roomBtn small {
  flex: none;
  font-size: 12px;
  color: var(--muted);
}
.roomBtn.selected small {
  color: var(--red);
}

/* ── room card ───────────────────────────────────────────────────── */
.roomHead {
  align-items: flex-start;
  flex-wrap: wrap;
  min-height: 0;
}
.roomTitleRow {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 4px 8px;
}
.roomTitleRow h3 {
  margin: 0;
}
.roomCounts {
  margin: 2px 0 0;
}
.roomHeadActions {
  margin-left: auto;
  flex: none;
}
.roomTab .onlyToggle {
  border: 1px solid var(--line);
  border-radius: 10px;
  padding: 0 10px;
  min-height: 48px;
  white-space: nowrap;
  font-size: 13px;
  color: #526071;
}
.roomTab .onlyToggle[aria-pressed='true'] {
  border-color: #e5b6c1;
  background: #fdecee;
  color: var(--red);
  font-weight: 700;
}
.roomTab .roomBar {
  max-width: 280px;
  margin: 4px 0 8px;
}
.warnText {
  color: #814902;
}
.roomTools {
  display: flex;
  align-items: flex-end;
  flex-wrap: wrap;
  gap: 8px 12px;
  margin: 4px 0 10px;
}
.shirtSetField {
  display: flex;
  flex-direction: column;
  gap: 2px;
  flex: 1 1 200px;
  max-width: 320px;
  min-width: 0;
}
.shirtSetField .small {
  font-size: 12px;
}
.shirtSetSelect {
  width: 100%;
  min-height: 48px;
}
.roomTab .roomSearch {
  flex: 1 1 200px;
  max-width: 340px;
  min-width: 0;
}
.roomTab .roomSearch input {
  width: 100%;
  min-height: 46px;
  padding-right: 10px;
}

/* ── student rows ───────────────────────────────────────────────── */
.studentList {
  margin-top: 2px;
}
.roomTab .studentEntry {
  display: block;
  min-height: 0;
  padding: 10px 0;
  border-top: 1px solid var(--line);
}
.studentTop {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 4px 10px;
}
.studentNo {
  width: 24px;
  flex: none;
  text-align: center;
  font: 700 14px/1 Arial, sans-serif;
  color: var(--muted);
}
.roomTab .studentTop b {
  display: block;
  font-size: 15px;
}
.roomTab .studentTop small {
  display: block;
  font-size: 13px;
}
.seatPill {
  flex: none;
}
.roomTab .swapBtn {
  flex: none;
  margin-left: auto;
  min-height: 48px;
  padding: 0 6px;
  white-space: nowrap;
  font-size: 13px;
}
.studentFields {
  display: grid;
  grid-template-columns: minmax(0, 1fr) minmax(150px, 200px);
  align-items: start;
  gap: 8px 14px;
  margin-top: 6px;
  padding-left: 34px;
}
.fieldGroup {
  min-width: 0;
}
.fieldLabel {
  display: block;
  margin-bottom: 2px;
  font-size: 12px;
  color: var(--muted);
}
.posRow {
  display: flex;
  flex-wrap: wrap;
  gap: 4px 6px;
}
.posChip {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  min-height: 48px;
  padding: 4px 10px;
  border: 1px solid var(--line);
  border-radius: 999px;
  background: white;
  color: #526071;
  font-size: 13px;
  font-weight: 600;
  cursor: pointer;
}
.posChip.assigned {
  border-color: #e5b6c1;
  background: #fdecee;
  color: var(--red);
}
.roomTab .posChip input[type='checkbox'] {
  width: 18px;
  height: 18px;
  min-height: 0;
  padding: 0;
  margin: 0;
  flex: none;
  border-radius: 4px;
  background: white;
  accent-color: var(--red);
}
.fieldHint {
  margin-top: 2px;
  font-size: 12px;
  color: var(--muted);
}
.sizeSelect {
  width: 100%;
  max-width: 200px;
  min-height: 48px;
}
.sizeReadonly {
  display: inline-flex;
  align-items: center;
  min-height: 48px;
}


.roomTab .studentRow {
  display: flex;
  align-items: center;
  gap: 10px;
  width: 100%;
  min-height: 56px;
  text-align: left;
  background: none;
  border: 0;
  padding: 4px 0;
}
.studentMain {
  display: grid;
  gap: 2px;
}
.roomTab .studentRow b {
  display: block;
  font-size: 15px;
}
.roomTab .studentRow small {
  display: block;
  font-size: 13px;
  color: var(--muted);
}
.roomTab .studentRow .chev {
  flex: none;
}
.room-student-sheet {
  display: grid;
  gap: 14px;
  padding: 6px 0 16px;
}
.room-student-sheet .sheetPills {
  flex-wrap: wrap;
  gap: 6px;
}
.room-student-sheet .posRow {
  gap: 6px;
}
.room-student-sheet .swapBtn {
  justify-self: start;
  border: 1px solid var(--line);
  border-radius: 10px;
  padding: 0 12px;
  margin-left: 0;
}

@media (max-width: 600px) {
  .pickerActions {
    margin-left: 0;
    width: 100%;
  }
  .roomHeadActions {
    width: 100%;
    margin-left: 0;
  }
  .roomTab .onlyToggle {
    width: 100%;
  }
  .roomTools {
    align-items: stretch;
  }
  .shirtSetField,
  .roomTab .roomSearch {
    flex: 1 1 100%;
    max-width: none;
  }
  .studentFields {
    grid-template-columns: 1fr;
    padding-left: 0;
  }
  .roomTab .swapBtn {
    margin-left: 0;
  }
  .roomGrid {
    grid-template-columns: repeat(auto-fill, minmax(78px, 1fr));
  }
}
@media (max-width: 359px) {
  .studentNo {
    width: 20px;
  }
  .posChip {
    padding-inline: 8px;
  }
}
</style>
