<script setup lang="ts">
/**
 * 📍 จัดการตำแหน่ง/ฝ่าย — global CRUD + สมาชิกราย event
 *
 * - 'ขึ้นนั่ง' (seated) derive จาก seat_rosters → read-only
 * - 'สำรอง' (reserve) เป็นตำแหน่งพิเศษ seed ไว้ → เพิ่ม/ถอดสมาชิก + สลับกับคนขึ้นนั่งได้
 * - ตำแหน่งอื่น ๆ เพิ่ม/แก้/ลบได้ (มีผลทุกงาน) · ค้นหา/เพิ่มคนด้วย PirivoiceUserSearchInput
 */
import { computed, onMounted, reactive, ref } from 'vue'
import AppButton from '@/components/ui/AppButton.vue'
import AppEmptyState from '@/components/ui/AppEmptyState.vue'
import PirivoiceUserSearchInput from '@/components/PirivoiceUserSearchInput.vue'
import { useAuthStore } from '@/stores/auth'
import { listEvents } from '@/services/events'
import {
  addPositionMember,
  createPosition,
  deletePosition,
  listEventPositions,
  listPositions,
  listPositionMembers,
  removePositionMember,
  swapReserveSeated,
  updatePosition,
} from '@/services/positions'
import { errorMessage } from '@/lib/format'
import type {
  EventOut,
  PirivoiceUserSearchItem,
  PositionMemberOut,
  PositionOut,
} from '@/types/domain'

const authStore = useAuthStore()

const events = ref<EventOut[]>([])
const selectedEventId = ref<number | null>(null)
const positions = ref<PositionOut[]>([])
const selectedPositionId = ref<number | null>(null)
const members = ref<PositionMemberOut[]>([])
const memberSearch = ref('')
const loading = ref(false)
const memberLoading = ref(false)
const error = ref('')
const actionError = ref('')
const message = ref('')

// create/edit form
const showForm = ref(false)
const editingId = ref<number | null>(null)
const form = reactive({ name: '', color: '#B91C1C', sort_order: 0, note: '' })
const saving = ref(false)

// swap modal
const swapMember = ref<PositionMemberOut | null>(null)
const seatedCandidates = ref<PositionMemberOut[]>([])
const seatedSearch = ref('')
const seatedLoading = ref(false)
const swapping = ref(false)

const canEdit = computed(() => authStore.hasPermission('MANAGE_ROSTERS'))
const selectedPosition = computed(
  () => positions.value.find((p) => p.id === selectedPositionId.value) ?? null,
)
const isSeated = computed(() => selectedPosition.value?.system_key === 'seated')
const isReserve = computed(() => selectedPosition.value?.system_key === 'reserve')
const canAssign = computed(() => canEdit.value && !!selectedPosition.value && !isSeated.value)
const canModifyPosition = computed(
  () => canEdit.value && !!selectedPosition.value && !selectedPosition.value.is_system,
)
const seatedPosition = computed(
  () => positions.value.find((p) => p.system_key === 'seated') ?? null,
)
const filteredMembers = computed(() => {
  const q = memberSearch.value.trim().toLowerCase()
  if (!q) return members.value
  return members.value.filter((m) =>
    [m.student_name, m.nickname, m.classroom, m.student_code]
      .join(' ')
      .toLowerCase()
      .includes(q),
  )
})
const filteredSeatedCandidates = computed(() => {
  const q = seatedSearch.value.trim().toLowerCase()
  if (!q) return seatedCandidates.value
  return seatedCandidates.value.filter((m) =>
    [m.student_name, m.classroom, m.seat_label].join(' ').toLowerCase().includes(q),
  )
})

function defaultEvent(): EventOut | null {
  return events.value.find((e) => e.status === 'active') ?? events.value[0] ?? null
}

async function loadMembers(): Promise<void> {
  if (!selectedEventId.value || !selectedPositionId.value) {
    members.value = []
    return
  }
  const eventId = selectedEventId.value
  const positionId = selectedPositionId.value
  memberLoading.value = true
  // เคลียร์ของเก่าก่อน — response ของตำแหน่ง/งานก่อนหน้าต้องไม่ทับ selection ใหม่
  members.value = []
  try {
    const result = await listPositionMembers(eventId, positionId)
    if (selectedEventId.value !== eventId || selectedPositionId.value !== positionId) return
    members.value = result
  } catch (e) {
    if (selectedEventId.value === eventId && selectedPositionId.value === positionId) {
      actionError.value = errorMessage(e)
    }
  } finally {
    if (selectedEventId.value === eventId && selectedPositionId.value === positionId) {
      memberLoading.value = false
    }
  }
}

async function loadPositions(): Promise<void> {
  try {
    positions.value = selectedEventId.value
      ? await listEventPositions(selectedEventId.value)
      : await listPositions()
    if (
      selectedPositionId.value === null ||
      !positions.value.some((p) => p.id === selectedPositionId.value)
    ) {
      const preferred =
        positions.value.find((p) => p.system_key === 'reserve') ??
        positions.value.find((p) => p.system_key !== 'seated') ??
        positions.value[0] ??
        null
      selectedPositionId.value = preferred?.id ?? null
    }
    await loadMembers()
  } catch (e) {
    error.value = errorMessage(e)
  }
}

async function loadEvents(): Promise<void> {
  try {
    events.value = await listEvents()
    const ev = defaultEvent()
    selectedEventId.value = ev?.id ?? null
    await loadPositions()
  } catch (e) {
    error.value = errorMessage(e)
  }
}

async function onEventChange(): Promise<void> {
  message.value = ''
  await loadPositions()
}

async function selectPosition(id: number): Promise<void> {
  selectedPositionId.value = id
  memberSearch.value = ''
  await loadMembers()
}

function openCreate(): void {
  editingId.value = null
  form.name = ''
  form.color = '#B91C1C'
  form.sort_order = positions.value.length
  form.note = ''
  showForm.value = true
}

function openEdit(position: PositionOut): void {
  if (position.is_system || !canEdit.value) return
  editingId.value = position.id
  form.name = position.name
  form.color = position.color || '#B91C1C'
  form.sort_order = position.sort_order
  form.note = position.note || ''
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
      const created = await createPosition(body)
      selectedPositionId.value = created.id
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
  if (position.is_system) return
  if (!window.confirm(`ลบตำแหน่ง "${position.name}"? (กระทบทุกงาน)`)) return
  actionError.value = ''
  try {
    await deletePosition(position.id)
    if (selectedPositionId.value === position.id) selectedPositionId.value = null
    message.value = 'ลบตำแหน่งแล้ว'
    await loadPositions()
  } catch (e) {
    actionError.value = errorMessage(e)
  }
}

async function onAddMember(user: PirivoiceUserSearchItem): Promise<void> {
  if (!selectedEventId.value || !selectedPosition.value || !canAssign.value) return
  actionError.value = ''
  try {
    await addPositionMember(selectedEventId.value, selectedPosition.value.id, user.pirivoice_user_id)
    message.value = `เพิ่ม ${user.full_name || user.username} เข้าตำแหน่งแล้ว`
    await loadPositions()
  } catch (e) {
    actionError.value = errorMessage(e)
  }
}

async function onRemoveMember(member: PositionMemberOut): Promise<void> {
  if (!selectedEventId.value || !selectedPosition.value || !canAssign.value) return
  if (member.pirivoice_user_id === null) return
  if (!window.confirm(`ถอด ${member.student_name} ออกจาก "${selectedPosition.value.name}"?`)) return
  actionError.value = ''
  try {
    await removePositionMember(
      selectedEventId.value,
      selectedPosition.value.id,
      member.pirivoice_user_id,
    )
    message.value = 'ถอดสมาชิกแล้ว'
    await loadPositions()
  } catch (e) {
    actionError.value = errorMessage(e)
  }
}

async function openSwap(member: PositionMemberOut): Promise<void> {
  if (!selectedEventId.value || !seatedPosition.value) return
  swapMember.value = member
  seatedSearch.value = ''
  seatedLoading.value = true
  actionError.value = ''
  try {
    seatedCandidates.value = await listPositionMembers(
      selectedEventId.value,
      seatedPosition.value.id,
    )
  } catch (e) {
    actionError.value = errorMessage(e)
    swapMember.value = null
  } finally {
    seatedLoading.value = false
  }
}

async function confirmSwap(seated: PositionMemberOut): Promise<void> {
  const reserveUid = swapMember.value?.pirivoice_user_id
  const seatedUid = seated.pirivoice_user_id
  if (!selectedEventId.value || reserveUid === null || reserveUid === undefined || seatedUid === null) {
    return
  }
  swapping.value = true
  actionError.value = ''
  try {
    const res = await swapReserveSeated(selectedEventId.value, seatedUid, reserveUid)
    message.value = `สลับสำเร็จ — ${swapMember.value?.student_name} ขึ้นนั่งที่ ${res.seat_label || '—'}`
    swapMember.value = null
    await loadPositions()
  } catch (e) {
    actionError.value = errorMessage(e)
  } finally {
    swapping.value = false
  }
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
        <h1 class="font-display text-title-l font-bold text-ink-1">จัดการตำแหน่ง/ฝ่าย</h1>
        <p class="mt-0.5 text-caption text-ink-2">
          ตำแหน่งใช้ร่วมทุกงาน · การกำหนดคนเป็นรายงาน · เพิ่ม/ถอด/สลับสมาชิกได้
        </p>
      </div>
      <AppButton v-if="canEdit" variant="primary" @click="openCreate">
        <template #icon><i class="bi bi-plus-lg" aria-hidden="true" /></template>
        เพิ่มตำแหน่ง
      </AppButton>
    </header>

    <p v-if="error" class="mb-3 rounded-control bg-danger-soft px-3 py-2 text-sm text-danger">{{ error }}</p>
    <p v-if="actionError" class="mb-3 rounded-control bg-danger-soft px-3 py-2 text-sm text-danger">{{ actionError }}</p>
    <p v-if="message" class="mb-3 rounded-control border border-ok-line bg-ok-soft px-3 py-2 text-sm font-semibold text-ok-strong">{{ message }}</p>

    <div v-if="loading" class="py-12 text-center text-ink-3">กำลังโหลด…</div>
    <div v-else-if="events.length === 0">
      <AppEmptyState icon="bi-calendar-x" title="ยังไม่มีงาน" description="สร้างงานในแดชบอร์ดก่อน แล้วกลับมาจัดสมาชิกตำแหน่ง" />
    </div>
    <template v-else>
      <label class="mb-4 block max-w-md">
        <span class="text-caption font-semibold text-ink-2">งาน</span>
        <select
          v-model="selectedEventId"
          class="mt-1 h-11 w-full rounded-control border border-line bg-surface px-3 text-body"
          @change="onEventChange"
        >
          <option v-for="e in events" :key="e.id" :value="e.id">{{ e.name }}</option>
        </select>
      </label>

      <div class="grid gap-4 lg:grid-cols-12">
        <!-- position list -->
        <section class="lg:col-span-4">
          <div class="flex flex-col gap-2">
            <button
              v-for="p in positions"
              :key="p.id"
              type="button"
              class="flex items-center justify-between gap-2 rounded-card border px-3 py-3 text-left transition-colors"
              :class="selectedPositionId === p.id
                ? 'border-brand bg-brand-tint'
                : 'border-line bg-surface hover:border-brand'"
              @click="selectPosition(p.id)"
            >
              <span class="min-w-0">
                <span class="block truncate font-semibold text-ink-1">{{ p.name }}</span>
                <span v-if="p.is_system" class="text-[11px] text-ink-3">
                  {{ p.system_key === 'seated' ? 'ระบบ · จากที่นั่ง' : 'ระบบ · สำรอง' }}
                </span>
              </span>
              <span class="shrink-0 rounded-full bg-canvas px-2 py-0.5 text-caption font-semibold text-ink-2">
                {{ p.member_count ?? 0 }}
              </span>
            </button>
            <div v-if="positions.length === 0" class="py-8 text-center text-ink-3">ยังไม่มีตำแหน่ง</div>
          </div>
        </section>

        <!-- detail -->
        <section class="lg:col-span-8">
          <div v-if="!selectedPosition" class="py-12 text-center text-ink-3">เลือกตำแหน่งทางซ้าย</div>
          <div v-else class="rounded-card border border-line bg-surface">
            <div class="flex flex-wrap items-start justify-between gap-2 border-b border-line p-4">
              <div class="min-w-0">
                <h2 class="font-display text-title-m font-bold text-ink-1">{{ selectedPosition.name }}</h2>
                <p v-if="isSeated" class="mt-1 text-caption text-ink-3">
                  ตำแหน่งนี้มาจากระบบที่นั่ง (seat_rosters) — แก้ไขที่หน้าจัดการที่นั่ง
                </p>
                <p v-else-if="isReserve" class="mt-1 text-caption text-ink-3">
                  ตำแหน่งสำรองมีมาให้ตั้งแต่ต้น · เพิ่ม/ถอด/สลับกับคนขึ้นนั่งได้
                </p>
                <p v-else-if="selectedPosition.note" class="mt-1 text-caption text-ink-3">
                  {{ selectedPosition.note }}
                </p>
              </div>
              <div v-if="canModifyPosition" class="flex gap-2">
                <button type="button" class="h-9 rounded-control border border-line px-3 text-caption font-semibold text-ink-2" @click="openEdit(selectedPosition)">แก้ไข</button>
                <button type="button" class="h-9 rounded-control border border-danger px-3 text-caption font-semibold text-danger" @click="removePosition(selectedPosition)">ลบ</button>
              </div>
            </div>

            <div class="p-4">
              <div v-if="canAssign" class="mb-3">
                <p class="mb-1 text-caption font-semibold text-ink-2">เพิ่มสมาชิก</p>
                <PirivoiceUserSearchInput scope="students" @select="onAddMember" />
              </div>

              <input
                v-model="memberSearch"
                type="search"
                placeholder="ค้นหาในรายการ"
                class="mb-3 h-11 w-full rounded-control border border-line bg-surface px-3 text-body"
              />

              <div v-if="memberLoading" class="py-6 text-center text-ink-3">กำลังโหลด…</div>
              <div v-else-if="filteredMembers.length === 0" class="py-6 text-center text-ink-3">
                {{ memberSearch ? 'ไม่พบสมาชิกที่ค้นหา' : 'ยังไม่มีสมาชิกในตำแหน่งนี้' }}
              </div>
              <div v-else class="flex flex-col gap-2">
                <div
                  v-for="m in filteredMembers"
                  :key="m.pirivoice_user_id ?? m.student_code ?? m.student_name"
                  class="flex items-center gap-3 rounded-control border border-line px-3 py-2"
                >
                  <div class="min-w-0 flex-1">
                    <div class="truncate font-semibold text-ink-1">{{ m.student_name }}</div>
                    <div class="text-caption text-ink-3">
                      {{ m.nickname ? `${m.nickname} · ` : '' }}{{ m.classroom || '—' }}
                      <span v-if="m.seat_label"> · ขึ้นนั่ง {{ m.seat_label }}</span>
                    </div>
                  </div>
                  <button
                    v-if="isReserve && m.pirivoice_user_id !== null && selectedEventId"
                    type="button"
                    class="shrink-0 rounded-control border border-line px-2 py-1 text-caption font-semibold text-ink-2 hover:border-brand"
                    @click="openSwap(m)"
                  >
                    สลับกับคนขึ้นนั่ง
                  </button>
                  <button
                    v-if="canAssign && m.pirivoice_user_id !== null"
                    type="button"
                    class="shrink-0 rounded-control border border-danger px-2 py-1 text-caption font-semibold text-danger"
                    @click="onRemoveMember(m)"
                  >
                    ถอด
                  </button>
                </div>
              </div>
            </div>
          </div>
        </section>
      </div>
    </template>

    <!-- create/edit modal -->
    <div
      v-if="showForm"
      class="fixed inset-0 z-50 flex items-center justify-center bg-black/40 p-4"
      @click.self="showForm = false"
    >
      <div class="w-full max-w-md rounded-sheet bg-surface p-5">
        <h2 class="font-display text-title-m font-bold text-ink-1">
          {{ editingId === null ? 'เพิ่มตำแหน่ง' : 'แก้ไขตำแหน่ง' }}
        </h2>
        <div class="mt-3 space-y-3">
          <label class="block">
            <span class="text-caption font-semibold text-ink-2">ชื่อตำแหน่ง</span>
            <input v-model="form.name" type="text" class="mt-1 h-11 w-full rounded-control border border-line px-3 text-body" placeholder="เช่น ฝ่ายดนตรี" />
          </label>
          <div class="grid grid-cols-2 gap-3">
            <label class="block">
              <span class="text-caption font-semibold text-ink-2">สี</span>
              <input v-model="form.color" type="color" class="mt-1 h-11 w-full rounded-control border border-line bg-surface px-1" />
            </label>
            <label class="block">
              <span class="text-caption font-semibold text-ink-2">ลำดับ</span>
              <input v-model.number="form.sort_order" type="number" class="mt-1 h-11 w-full rounded-control border border-line px-3 text-body" />
            </label>
          </div>
          <label class="block">
            <span class="text-caption font-semibold text-ink-2">หมายเหตุ</span>
            <textarea v-model="form.note" rows="2" class="mt-1 w-full rounded-control border border-line px-3 py-2 text-body" />
          </label>
        </div>
        <div class="mt-4 flex justify-end gap-2">
          <button type="button" class="h-11 rounded-control border border-line px-4 text-sm font-semibold text-ink-2" @click="showForm = false">ยกเลิก</button>
          <AppButton variant="primary" :loading="saving" @click="saveForm">บันทึก</AppButton>
        </div>
      </div>
    </div>

    <!-- swap modal: reserve member → choose seated -->
    <div
      v-if="swapMember"
      class="fixed inset-0 z-50 flex items-end justify-center bg-black/40 p-0 sm:items-center sm:p-4"
      @click.self="swapMember = null"
    >
      <div class="flex max-h-[85vh] w-full flex-col overflow-hidden rounded-t-2xl bg-surface shadow-xl sm:max-w-lg sm:rounded-2xl">
        <div class="flex shrink-0 items-start justify-between gap-3 border-b border-line p-4">
          <div class="min-w-0">
            <h2 class="font-display text-title-m font-bold text-ink-1">สลับกับคนขึ้นนั่ง</h2>
            <p class="mt-1 text-caption text-ink-2">
              {{ swapMember.student_name }} (สำรอง) ↔ เลือกคนขึ้นนั่งที่จะสลับลงมา
            </p>
          </div>
          <button type="button" class="flex h-9 w-9 shrink-0 items-center justify-center rounded-control text-ink-2 hover:bg-canvas" aria-label="ปิด" @click="swapMember = null">
            <i class="bi bi-x-lg" aria-hidden="true" />
          </button>
        </div>
        <div class="min-h-0 flex-1 overflow-y-auto p-4">
          <input v-model="seatedSearch" type="search" placeholder="ค้นหาคนขึ้นนั่ง / เลขที่นั่ง" class="mb-2 h-11 w-full rounded-control border border-line bg-surface px-3 text-body" />
          <div v-if="seatedLoading" class="py-6 text-center text-ink-3">กำลังโหลด…</div>
          <div v-else-if="filteredSeatedCandidates.length === 0" class="py-6 text-center text-ink-3">ไม่พบคนขึ้นนั่ง</div>
          <button
            v-for="m in filteredSeatedCandidates"
            :key="m.pirivoice_user_id ?? m.student_code ?? m.student_name"
            type="button"
            class="flex w-full items-center gap-2 rounded-control px-3 py-2.5 text-left text-body hover:bg-brand-tint disabled:opacity-50"
            :disabled="swapping || m.pirivoice_user_id === null"
            @click="confirmSwap(m)"
          >
            <i class="bi bi-arrow-left-right text-ink-3" aria-hidden="true" />
            <span class="min-w-0 flex-1 truncate">
              {{ m.student_name }}
              <span class="text-caption text-ink-3">
                {{ m.seat_label ? ` · ที่นั่ง ${m.seat_label}` : '' }}{{ m.classroom ? ` · ${m.classroom}` : '' }}
              </span>
            </span>
          </button>
        </div>
      </div>
    </div>
  </div>
</template>
