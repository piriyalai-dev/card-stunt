<script setup lang="ts">
/**
 * 🏷️ ตำแหน่ง & ทะเบียนนักเรียน (Global Master Data)
 *
 * - Tab 1: นิยามตำแหน่ง/ฝ่ายที่ใช้ร่วมทุกงาน (CRUD ด้วย AppModal — ไม่มี dropdown เลือกงาน)
 * - Tab 2: ทะเบียนนักเรียนรายห้องจาก PIRIvoice (ดูอย่างเดียว · เรียงห้องแบบ Natural Sort)
 */
import { computed, onMounted, reactive, ref } from 'vue'
import AppModal from '@/components/ui/AppModal.vue'
import type { AppTabOption } from '@/components/ui/types'
import PixelIcon from '@/components/pixel/PixelIcon.vue'
import PixelTitle from '@/components/pixel/PixelTitle.vue'
import { errorMessage, naturalSortBy } from '@/lib/format'
import { listGrade, listLevels } from '@/services/pirivoiceUsers'
import {
  createPosition,
  deletePosition,
  listPositions,
  updatePosition,
} from '@/services/positions'
import { useAuthStore } from '@/stores/auth'
import type { PirivoiceGrade, PositionOut } from '@/types/domain'

const authStore = useAuthStore()
const canEdit = computed(() => authStore.hasPermission('MANAGE_ROSTERS'))

const activeTab = ref<'positions' | 'directory'>('positions')
const tabs: AppTabOption[] = [
  { key: 'positions', label: 'นิยามตำแหน่ง/ฝ่าย' },
  { key: 'directory', label: 'ทะเบียนนักเรียน (PIRIvoice)' },
]

// ── Tab 1: Global Position CRUD ────────────────────────────────────
const positions = ref<PositionOut[]>([])
const loadingPositions = ref(true)
const error = ref('')
const actionError = ref('')
const message = ref('')

const showForm = ref(false)
const editingId = ref<number | null>(null)
const form = reactive({ name: '', color: '#B91C1C', sort_order: 0, note: '' })
const saving = ref(false)

async function loadPositions(): Promise<void> {
  loadingPositions.value = true
  error.value = ''
  try {
    positions.value = await listPositions()
  } catch (e) {
    error.value = errorMessage(e)
  } finally {
    loadingPositions.value = false
  }
}

function openCreate(): void {
  editingId.value = null
  form.name = ''
  form.color = '#B91C1C'
  form.sort_order = positions.value.length
  form.note = ''
  actionError.value = ''
  showForm.value = true
}

function openEdit(position: PositionOut): void {
  if (position.is_system || !canEdit.value) return
  editingId.value = position.id
  form.name = position.name
  form.color = position.color || '#B91C1C'
  form.sort_order = position.sort_order
  form.note = position.note || ''
  actionError.value = ''
  showForm.value = true
}

async function saveForm(): Promise<void> {
  if (!form.name.trim()) {
    actionError.value = 'กรุณากรอกชื่อตำแหน่ง'
    return
  }
  saving.value = true
  actionError.value = ''
  try {
    const body = {
      name: form.name.trim(),
      color: form.color || null,
      sort_order: Number(form.sort_order) || 0,
      note: form.note.trim() || null,
    }
    if (editingId.value !== null) {
      await updatePosition(editingId.value, body)
      message.value = 'แก้ไขตำแหน่งแล้ว'
    } else {
      await createPosition(body)
      message.value = 'เพิ่มตำแหน่งแล้ว'
    }
    showForm.value = false
    await loadPositions()
  } catch (e) {
    actionError.value = errorMessage(e)
  } finally {
    saving.value = false
  }
}

async function removePosition(position: PositionOut): Promise<void> {
  if (position.is_system || !canEdit.value) return
  if (!window.confirm(`ลบตำแหน่ง "${position.name}"? (กระทบทุกงานที่ใช้ตำแหน่งนี้)`)) return
  actionError.value = ''
  try {
    await deletePosition(position.id)
    message.value = 'ลบตำแหน่งแล้ว'
    await loadPositions()
  } catch (e) {
    actionError.value = errorMessage(e)
  }
}

// ── Tab 2: Read-only PIRIvoice Student Directory ───────────────────
const dirInitialized = ref(false)
const dirLoading = ref(false)
const gradeLoading = ref(false)
const dirError = ref('')
const levels = ref<string[]>([])
const selectedLevel = ref<string | null>(null)
const grade = ref<PirivoiceGrade | null>(null)
const selectedRoomCode = ref<string | null>(null)
const studentSearch = ref('')

const sortedLevels = computed(() => naturalSortBy(levels.value, (l) => l))
const sortedRooms = computed(() =>
  grade.value ? naturalSortBy(grade.value.rooms, (r) => r.room_code) : [],
)
const currentRoom = computed(
  () => sortedRooms.value.find((r) => r.room_code === selectedRoomCode.value) ?? null,
)
const filteredStudents = computed(() => {
  const list = currentRoom.value?.students ?? []
  const q = studentSearch.value.trim().toLowerCase()
  if (!q) return list
  return list.filter((s) =>
    [s.full_name, s.nickname, s.student_id, s.student_no, s.room_code]
      .join(' ')
      .toLowerCase()
      .includes(q),
  )
})

async function loadGrade(level: string): Promise<void> {
  const requested = level
  gradeLoading.value = true
  dirError.value = ''
  grade.value = null
  selectedRoomCode.value = null
  try {
    const result = await listGrade(requested)
    if (selectedLevel.value !== requested) return
    grade.value = result
    selectedRoomCode.value = naturalSortBy(result.rooms, (r) => r.room_code)[0]?.room_code ?? null
  } catch (e) {
    if (selectedLevel.value === requested) dirError.value = errorMessage(e)
  } finally {
    if (selectedLevel.value === requested) gradeLoading.value = false
  }
}

async function initDirectory(): Promise<void> {
  if (dirInitialized.value) return
  dirInitialized.value = true
  dirLoading.value = true
  dirError.value = ''
  try {
    const lvls = await listLevels()
    levels.value = lvls
    const first = naturalSortBy(lvls, (l) => l)[0] ?? null
    selectedLevel.value = first
    if (first) await loadGrade(first)
  } catch (e) {
    dirError.value = errorMessage(e)
  } finally {
    dirLoading.value = false
  }
}

function selectLevel(level: string): void {
  if (!level || level === selectedLevel.value) return
  selectedLevel.value = level
  void loadGrade(level)
}

function onTabChange(key: string): void {
  activeTab.value = key === 'directory' ? 'directory' : 'positions'
  if (activeTab.value === 'directory') {
    void initDirectory()
  }
}

onMounted(loadPositions)
</script>

<template>
  <div class="pixel-ref positionsPage">
    <PixelTitle title="ตำแหน่ง & ทะเบียนนักเรียน">
      <template v-if="activeTab === 'positions' && canEdit" #actions>
        <button type="button" class="primary slim" @click="openCreate">
          <PixelIcon name="plus" />เพิ่มตำแหน่ง
        </button>
      </template>
    </PixelTitle>
    <p class="small pageDesc">
      ข้อมูลกลางที่ใช้ร่วมทุกงาน — การกำหนดคนเข้าที่นั่งหรือตำแหน่งทำภายในแต่ละงาน
    </p>

    <div class="tabs no-scrollbar" role="tablist">
      <button
        v-for="tab in tabs"
        :key="tab.key"
        type="button"
        role="tab"
        :aria-selected="activeTab === tab.key"
        :class="{ selected: activeTab === tab.key }"
        @click="onTabChange(tab.key)"
      >
        {{ tab.label }}
      </button>
    </div>

    <p v-if="error" class="notice errorNotice">{{ error }}</p>
    <p v-if="actionError && !showForm" class="notice errorNotice">{{ actionError }}</p>
    <p v-if="message" class="notice good">{{ message }}</p>

    <!-- Tab 1: Global Position Definitions -->
    <template v-if="activeTab === 'positions'">
      <div v-if="loadingPositions" class="card skeletonCard skeleton-shimmer" aria-hidden="true" />

      <div v-else-if="positions.length === 0" class="card">
        <div class="empty">
          <p class="emptyTitle">ยังไม่มีตำแหน่ง</p>
          <p class="small">เพิ่มตำแหน่ง/ฝ่ายที่ใช้ร่วมกันทุกงาน เช่น ฝ่ายดนตรี, สวัสดิการ</p>
          <button v-if="canEdit" type="button" class="primary slim mt" @click="openCreate">
            เพิ่มตำแหน่งแรก
          </button>
        </div>
      </div>

      <section v-else class="card positionsCard">
        <div
          v-for="p in positions"
          :key="p.id"
          class="entry positionRow"
        >
          <span
            class="colorDot"
            :style="{ backgroundColor: p.color || '#E7E7EA' }"
            aria-hidden="true"
          />
          <div class="grow posMain">
            <div class="row posHead">
              <b class="posName">{{ p.name }}</b>
              <span
                v-if="p.is_system"
                class="pill"
              >
                {{ p.system_key === 'seated' ? 'ระบบ · จากที่นั่ง' : 'ระบบ · สำรอง' }}
              </span>
            </div>
            <p v-if="p.note" class="small posNote">{{ p.note }}</p>
          </div>
          <div v-if="canEdit && !p.is_system" class="row posActions">
            <button type="button" class="slim" @click="openEdit(p)">แก้ไข</button>
            <button type="button" class="text dangerBtn" @click="removePosition(p)">ลบ</button>
          </div>
        </div>
      </section>
    </template>

    <!-- Tab 2: Read-Only Student Directory -->
    <template v-else>
      <p v-if="dirError" class="notice errorNotice">
        {{ dirError }}
      </p>

      <div v-if="dirLoading" class="card skeletonCard skeleton-shimmer" aria-hidden="true" />

      <template v-else>
        <section class="card dirControls">
          <div class="row dirTop">
            <div class="row levelRow">
              <button
                v-for="lvl in sortedLevels"
                :key="lvl"
                type="button"
                class="levelBtn"
                :class="{ selected: selectedLevel === lvl }"
                @click="selectLevel(lvl)"
              >
                {{ lvl }}
              </button>
            </div>
            <span class="small dirSource">ข้อมูลรายชื่อดึงจาก PIRIvoice (ดูอย่างเดียว)</span>
          </div>

          <div v-if="sortedRooms.length > 0" class="roomGrid">
            <button
              v-for="room in sortedRooms"
              :key="room.room_code"
              type="button"
              class="roomBtn"
              :class="{ selected: selectedRoomCode === room.room_code }"
              @click="selectedRoomCode = room.room_code"
            >
              <span class="cut">{{ room.room_code }}</span>
              <span class="roomCount">{{ room.students.length }}</span>
            </button>
          </div>
        </section>

        <div v-if="gradeLoading" class="card skeletonCard skeleton-shimmer" aria-hidden="true" />

        <div v-else-if="!grade || sortedRooms.length === 0" class="card">
          <div class="empty">
            <p class="emptyTitle">ไม่พบห้องเรียนในระดับนี้</p>
            <p class="small">ตรวจสอบข้อมูลห้องเรียนในระบบ PIRIvoice</p>
          </div>
        </div>

        <section v-else class="card studentsCard">
          <div class="between studentsHead">
            <h2>ห้อง {{ currentRoom?.room_code }} ({{ filteredStudents.length }} คน)</h2>
            <label class="search studentSearch">
              <PixelIcon name="search" />
              <input
                v-model="studentSearch"
                type="search"
                placeholder="ค้นหาชื่อ / ชื่อเล่น / รหัส"
              />
            </label>
          </div>

          <div v-if="filteredStudents.length === 0" class="empty">
            ไม่พบรายชื่อนักเรียน
          </div>

          <template v-else>
            <div class="hidden overflow-x-auto md:block">
              <table class="studentTable">
                <thead>
                  <tr>
                    <th>เลขที่</th>
                    <th>รหัส</th>
                    <th>ชื่อ-นามสกุล</th>
                    <th>ชื่อเล่น</th>
                    <th>บัญชี PIRIvoice</th>
                  </tr>
                </thead>
                <tbody>
                  <tr v-for="s in filteredStudents" :key="`${s.pirivoice_user_id ?? s.student_id}-${s.student_no}`">
                    <td class="studentNo">{{ s.student_no ?? '—' }}</td>
                    <td class="studentId">{{ s.student_id || '—' }}</td>
                    <td class="studentName">{{ s.full_name || '—' }}</td>
                    <td class="studentNick">{{ s.nickname || '—' }}</td>
                    <td>
                      <span
                        class="pill"
                        :class="{ yes: s.has_account }"
                      >
                        {{ s.has_account ? 'มีบัญชี' : 'ยังไม่มีบัญชี' }}
                      </span>
                    </td>
                  </tr>
                </tbody>
              </table>
            </div>

            <div class="md:hidden">
              <div
                v-for="s in filteredStudents"
                :key="`m-${s.pirivoice_user_id ?? s.student_id}-${s.student_no}`"
                class="entry studentRow"
              >
                <div class="grow studentRowMain">
                  <div class="cut studentRowName">{{ s.full_name || '—' }}</div>
                  <div class="small studentRowMeta">
                    เลขที่ {{ s.student_no ?? '—' }}{{ s.nickname ? ` · ${s.nickname}` : '' }}{{ s.student_id ? ` · ${s.student_id}` : '' }}
                  </div>
                </div>
                <span
                  class="pill studentRowPill"
                  :class="{ yes: s.has_account }"
                >
                  {{ s.has_account ? 'มีบัญชี' : 'ไม่มีบัญชี' }}
                </span>
              </div>
            </div>
          </template>
        </section>
      </template>
    </template>

    <!-- Create / Edit Position Modal -->
    <AppModal
      v-model="showForm"
      :title="editingId === null ? 'เพิ่มตำแหน่ง/ฝ่าย' : 'แก้ไขตำแหน่ง/ฝ่าย'"
      size="sm"
    >
      <div class="modalForm">
        <label class="block">
          <span class="fieldLabel">ชื่อตำแหน่ง</span>
          <input v-model="form.name" type="text" placeholder="เช่น ฝ่ายดนตรี" />
        </label>
        <div class="grid grid-cols-2 gap-3">
          <label class="block">
            <span class="fieldLabel">สี</span>
            <input v-model="form.color" type="color" class="colorInput" />
          </label>
          <label class="block">
            <span class="fieldLabel">ลำดับ</span>
            <input v-model.number="form.sort_order" type="number" />
          </label>
        </div>
        <label class="block">
          <span class="fieldLabel">หมายเหตุ</span>
          <textarea v-model="form.note" rows="2"></textarea>
        </label>
        <p v-if="actionError" class="formError">{{ actionError }}</p>
      </div>
      <template #footer>
        <div class="row modalActions">
          <button type="button" @click="showForm = false">ยกเลิก</button>
          <button
            type="button"
            class="primary"
            :disabled="saving"
            :aria-busy="saving || undefined"
            @click="saveForm"
          >
            <i v-if="saving" class="bi bi-arrow-repeat animate-spin" aria-hidden="true" />
            บันทึก
          </button>
        </div>
      </template>
    </AppModal>
  </div>
</template>

<style scoped>
.positionsPage {
  display: grid;
  gap: 14px;
}
.positionsPage > .title {
  margin-bottom: 0;
  flex-wrap: wrap;
  row-gap: 8px;
}
.positionsPage > .notice {
  margin: 0;
}
.pageDesc {
  margin: -6px 0 0;
  overflow-wrap: anywhere;
}
.positionsPage .tabs {
  margin: 0;
  overflow-x: auto;
}
.positionsPage .tabs button {
  white-space: nowrap;
}
@media (max-width: 960px) {
  .positionsPage {
    gap: 12px;
  }
}
.positionsPage .notice.errorNotice {
  background: #fdecee;
  color: #a51d36;
}
.skeletonCard {
  height: 160px;
}
.emptyTitle {
  margin-bottom: 4px;
  font-size: 16px;
  font-weight: 700;
  color: var(--ink);
}
.colorDot {
  width: 16px;
  height: 16px;
  flex: none;
  border-radius: 50%;
  border: 1px solid rgb(90 104 120 / 30%);
}
.posMain {
  min-width: 0;
}
.posHead {
  gap: 8px;
}
.posName {
  font-size: 16px;
  overflow-wrap: anywhere;
}
.posNote {
  margin-top: 2px;
  overflow-wrap: anywhere;
}
.positionsPage .posActions {
  flex: none;
  gap: 8px;
  flex-wrap: nowrap;
}
.positionsPage .positionRow .dangerBtn {
  color: var(--red);
}
.dirTop {
  justify-content: space-between;
  gap: 8px 12px;
  margin-bottom: 10px;
}
.dirSource {
  overflow-wrap: anywhere;
}
.levelRow {
  gap: 8px;
}
.positionsPage .levelBtn {
  padding: 7px 14px;
  font-size: 14px;
  font-weight: 600;
}
.positionsPage .levelBtn.selected {
  background: #edf1f5;
  border-color: #96a3b3;
  color: var(--ink);
}
.roomGrid {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: 8px;
}
@media (min-width: 640px) {
  .roomGrid {
    grid-template-columns: repeat(5, minmax(0, 1fr));
  }
}
@media (min-width: 1024px) {
  .roomGrid {
    grid-template-columns: repeat(7, minmax(0, 1fr));
  }
}
.positionsPage .roomBtn {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 6px;
  min-height: 48px;
  padding: 8px 10px;
  font-size: 14px;
  font-weight: 600;
}
.positionsPage .roomBtn.selected {
  border-color: var(--red);
  background: var(--redbg);
  color: var(--red);
}
@media (hover: hover) {
  .positionsPage .roomBtn.selected:hover {
    background: var(--redbg);
  }
}
.roomCount {
  flex: none;
  font-size: 12px;
  font-weight: 600;
  color: var(--muted);
  font-variant-numeric: tabular-nums;
}
.positionsPage .roomBtn.selected .roomCount {
  color: var(--red);
}
.positionsPage .studentsHead {
  flex-wrap: wrap;
  gap: 10px 16px;
  margin-bottom: 10px;
}
.studentsHead h2 {
  overflow-wrap: anywhere;
}
.studentSearch {
  flex: 0 1 260px;
  min-width: 0;
}
.studentSearch input {
  flex: 1;
  min-width: 0;
}
.studentTable {
  width: 100%;
  min-width: 560px;
  border-collapse: collapse;
  text-align: left;
  font-size: 14px;
}
.studentTable thead th {
  padding: 8px 12px 8px 0;
  font-size: 13px;
  font-weight: 600;
  color: var(--muted);
  white-space: nowrap;
}
.studentTable tbody tr {
  border-top: 1px solid var(--line);
}
.studentTable td {
  padding: 10px 12px 10px 0;
  vertical-align: middle;
}
.studentTable th:last-child,
.studentTable td:last-child {
  padding-right: 0;
}
.studentNo {
  width: 64px;
  font-weight: 600;
  color: var(--muted);
  font-variant-numeric: tabular-nums;
}
.studentId {
  font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace;
  font-size: 12px;
  color: var(--muted);
}
.studentName {
  font-weight: 500;
  color: var(--ink);
  overflow-wrap: anywhere;
}
.studentNick {
  color: var(--muted);
}
.studentRowName {
  font-weight: 600;
  color: var(--ink);
}
.studentRowMeta {
  margin-top: 1px;
}
.studentRowPill {
  flex: none;
}
.modalForm {
  display: grid;
  gap: 12px;
}
.fieldLabel {
  display: block;
  margin-bottom: 4px;
  font-size: 13px;
  font-weight: 600;
  color: var(--muted);
}
.modalForm .colorInput {
  height: 48px;
  padding: 4px;
}
.modalForm textarea {
  width: 100%;
  min-height: 76px;
  padding: 10px 14px;
  border-radius: 10px;
  border: 1px solid #d8dde4;
  background: white;
  resize: vertical;
}
.formError {
  color: #a51d36;
  font-size: 14px;
}
.modalActions {
  justify-content: flex-end;
  gap: 8px;
}
@media (max-width: 640px) {
  .studentSearch {
    flex: 1 1 100%;
  }
  .dirSource {
    flex-basis: 100%;
  }
}
</style>
