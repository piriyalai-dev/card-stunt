<script setup lang="ts">
/**
 * 🏷️ ตำแหน่ง & ทะเบียนนักเรียน (Global Master Data)
 *
 * - Tab 1: นิยามตำแหน่ง/ฝ่ายที่ใช้ร่วมทุกงาน (CRUD ด้วย AppModal — ไม่มี dropdown เลือกงาน)
 * - Tab 2: ทะเบียนนักเรียนรายห้องจาก PIRIvoice (ดูอย่างเดียว · เรียงห้องแบบ Natural Sort)
 */
import { computed, onMounted, reactive, ref } from 'vue'
import AppButton from '@/components/ui/AppButton.vue'
import AppCard from '@/components/ui/AppCard.vue'
import AppEmptyState from '@/components/ui/AppEmptyState.vue'
import AppModal from '@/components/ui/AppModal.vue'
import AppTabs from '@/components/ui/AppTabs.vue'
import PageHeader from '@/components/ui/PageHeader.vue'
import type { AppTabOption } from '@/components/ui/types'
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
  <div class="space-y-4">
    <PageHeader
      title="ตำแหน่ง & ทะเบียนนักเรียน"
      description="ข้อมูลกลางที่ใช้ร่วมทุกงาน — การกำหนดคนเข้าที่นั่งหรือตำแหน่งทำภายในแต่ละงาน"
    >
      <template v-if="activeTab === 'positions' && canEdit" #actions>
        <AppButton @click="openCreate">
          <template #icon><i class="bi bi-plus-lg" aria-hidden="true" /></template>
          เพิ่มตำแหน่ง
        </AppButton>
      </template>
    </PageHeader>

    <AppTabs :tabs="tabs" :model-value="activeTab" @update:model-value="onTabChange" />

    <p v-if="error" class="rounded-control border border-danger/30 bg-danger-soft px-3 py-2 text-caption text-danger">{{ error }}</p>
    <p v-if="actionError && !showForm" class="rounded-control border border-danger/30 bg-danger-soft px-3 py-2 text-caption text-danger">{{ actionError }}</p>
    <p v-if="message" class="rounded-control border border-ok-line bg-ok-soft px-3 py-2 text-caption font-semibold text-ok-strong">{{ message }}</p>

    <!-- Tab 1: Global Position Definitions -->
    <template v-if="activeTab === 'positions'">
      <div v-if="loadingPositions" class="h-40 rounded-card border border-line bg-surface skeleton-shimmer" />

      <AppCard v-else :padded="false">
        <AppEmptyState
          v-if="positions.length === 0"
          icon="bi-tags"
          title="ยังไม่มีตำแหน่ง"
          description="เพิ่มตำแหน่ง/ฝ่ายที่ใช้ร่วมกันทุกงาน เช่น ฝ่ายดนตรี, สวัสดิการ"
        >
          <AppButton v-if="canEdit" size="sm" @click="openCreate">เพิ่มตำแหน่งแรก</AppButton>
        </AppEmptyState>

        <div v-else class="divide-y divide-line">
          <div
            v-for="p in positions"
            :key="p.id"
            class="flex flex-wrap items-center gap-3 px-4 py-3"
          >
            <span
              class="h-4 w-4 shrink-0 rounded-full border border-ink-3/30"
              :style="{ backgroundColor: p.color || '#E7E7EA' }"
              aria-hidden="true"
            />
            <div class="min-w-0 flex-1">
              <div class="flex flex-wrap items-center gap-2">
                <span class="font-semibold text-ink-1">{{ p.name }}</span>
                <span
                  v-if="p.is_system"
                  class="rounded-full border border-line bg-canvas px-2 py-0.5 text-[11px] font-semibold text-ink-3"
                >
                  {{ p.system_key === 'seated' ? 'ระบบ · จากที่นั่ง' : 'ระบบ · สำรอง' }}
                </span>
              </div>
              <p v-if="p.note" class="mt-0.5 text-caption text-ink-2">{{ p.note }}</p>
            </div>
            <div v-if="canEdit && !p.is_system" class="flex shrink-0 items-center gap-1">
              <AppButton size="sm" variant="secondary" @click="openEdit(p)">แก้ไข</AppButton>
              <AppButton size="sm" variant="danger" @click="removePosition(p)">ลบ</AppButton>
            </div>
          </div>
        </div>
      </AppCard>
    </template>

    <!-- Tab 2: Read-Only Student Directory -->
    <template v-else>
      <p v-if="dirError" class="rounded-control border border-danger/30 bg-danger-soft px-3 py-2 text-caption text-danger">
        {{ dirError }}
      </p>

      <div v-if="dirLoading" class="h-44 rounded-card border border-line bg-surface skeleton-shimmer" />

      <template v-else>
        <AppCard :padded="true" class="space-y-3">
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
            <span class="text-caption text-ink-3">ข้อมูลรายชื่อดึงจาก PIRIvoice (ดูอย่างเดียว)</span>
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
        </AppCard>

        <div v-if="gradeLoading" class="h-44 rounded-card border border-line bg-surface skeleton-shimmer" />

        <AppEmptyState
          v-else-if="!grade || sortedRooms.length === 0"
          icon="bi-door-closed"
          title="ไม่พบห้องเรียนในระดับนี้"
          description="ตรวจสอบข้อมูลห้องเรียนในระบบ PIRIvoice"
        />

        <AppCard v-else :padded="true">
          <div class="mb-3 flex flex-col gap-2 sm:flex-row sm:items-center sm:justify-between">
            <h3 class="font-display text-title-m font-bold text-ink-1">
              ห้อง {{ currentRoom?.room_code }} ({{ filteredStudents.length }} คน)
            </h3>
            <div class="relative sm:w-64">
              <i class="bi bi-search pointer-events-none absolute left-3 top-1/2 -translate-y-1/2 text-ink-3" aria-hidden="true" />
              <input
                v-model="studentSearch"
                type="search"
                placeholder="ค้นหาชื่อ / ชื่อเล่น / รหัส"
                class="field !h-10 !pl-9 !py-1.5 text-sm"
              />
            </div>
          </div>

          <div v-if="filteredStudents.length === 0" class="py-8 text-center text-sm text-ink-3">
            ไม่พบรายชื่อนักเรียน
          </div>

          <template v-else>
            <div class="hidden overflow-x-auto md:block">
              <table class="w-full text-left text-sm">
                <thead class="border-b border-line text-caption text-ink-2">
                  <tr>
                    <th class="py-2 pr-3 font-semibold">เลขที่</th>
                    <th class="py-2 pr-3 font-semibold">รหัส</th>
                    <th class="py-2 pr-3 font-semibold">ชื่อ-นามสกุล</th>
                    <th class="py-2 pr-3 font-semibold">ชื่อเล่น</th>
                    <th class="py-2 font-semibold">บัญชี PIRIvoice</th>
                  </tr>
                </thead>
                <tbody class="divide-y divide-line">
                  <tr v-for="s in filteredStudents" :key="`${s.pirivoice_user_id ?? s.student_id}-${s.student_no}`">
                    <td class="w-16 py-2.5 pr-3 font-semibold text-ink-2 tabular-nums">{{ s.student_no ?? '—' }}</td>
                    <td class="py-2.5 pr-3 font-mono text-xs text-ink-2">{{ s.student_id || '—' }}</td>
                    <td class="py-2.5 pr-3 font-medium text-ink-1">{{ s.full_name || '—' }}</td>
                    <td class="py-2.5 pr-3 text-ink-2">{{ s.nickname || '—' }}</td>
                    <td class="py-2.5">
                      <span
                        class="inline-flex rounded-full border px-2 py-0.5 text-[11px] font-semibold"
                        :class="s.has_account ? 'border-ok-line bg-ok-soft text-ok-strong' : 'border-line bg-canvas text-ink-3'"
                      >
                        {{ s.has_account ? 'มีบัญชี' : 'ยังไม่มีบัญชี' }}
                      </span>
                    </td>
                  </tr>
                </tbody>
              </table>
            </div>

            <div class="divide-y divide-line md:hidden">
              <div
                v-for="s in filteredStudents"
                :key="`m-${s.pirivoice_user_id ?? s.student_id}-${s.student_no}`"
                class="flex items-center justify-between gap-2 py-2.5"
              >
                <div class="min-w-0">
                  <div class="truncate font-semibold text-ink-1">{{ s.full_name || '—' }}</div>
                  <div class="text-caption text-ink-3">
                    เลขที่ {{ s.student_no ?? '—' }}{{ s.nickname ? ` · ${s.nickname}` : '' }}{{ s.student_id ? ` · ${s.student_id}` : '' }}
                  </div>
                </div>
                <span
                  class="shrink-0 rounded-full border px-2 py-0.5 text-[11px] font-semibold"
                  :class="s.has_account ? 'border-ok-line bg-ok-soft text-ok-strong' : 'border-line bg-canvas text-ink-3'"
                >
                  {{ s.has_account ? 'มีบัญชี' : 'ไม่มีบัญชี' }}
                </span>
              </div>
            </div>
          </template>
        </AppCard>
      </template>
    </template>

    <!-- Create / Edit Position Modal -->
    <AppModal
      v-model="showForm"
      :title="editingId === null ? 'เพิ่มตำแหน่ง/ฝ่าย' : 'แก้ไขตำแหน่ง/ฝ่าย'"
      size="sm"
    >
      <div class="space-y-3">
        <label class="block">
          <span class="mb-1 block text-caption font-semibold text-ink-2">ชื่อตำแหน่ง</span>
          <input v-model="form.name" type="text" class="field" placeholder="เช่น ฝ่ายดนตรี" />
        </label>
        <div class="grid grid-cols-2 gap-3">
          <label class="block">
            <span class="mb-1 block text-caption font-semibold text-ink-2">สี</span>
            <input v-model="form.color" type="color" class="h-11 w-full rounded-control border border-line bg-surface px-1" />
          </label>
          <label class="block">
            <span class="mb-1 block text-caption font-semibold text-ink-2">ลำดับ</span>
            <input v-model.number="form.sort_order" type="number" class="field" />
          </label>
        </div>
        <label class="block">
          <span class="mb-1 block text-caption font-semibold text-ink-2">หมายเหตุ</span>
          <textarea v-model="form.note" rows="2" class="field" />
        </label>
        <p v-if="actionError" class="text-caption text-danger">{{ actionError }}</p>
      </div>
      <template #footer>
        <div class="flex justify-end gap-2">
          <AppButton variant="secondary" @click="showForm = false">ยกเลิก</AppButton>
          <AppButton :loading="saving" @click="saveForm">บันทึก</AppButton>
        </div>
      </template>
    </AppModal>
  </div>
</template>
