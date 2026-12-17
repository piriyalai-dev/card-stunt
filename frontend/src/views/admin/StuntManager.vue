<script setup lang="ts">
import { computed, onMounted, reactive, ref } from 'vue'
import { useRouter } from 'vue-router'
import StuntThumb from '@/components/StuntThumb.vue'
import AppButton from '@/components/ui/AppButton.vue'
import AppCard from '@/components/ui/AppCard.vue'
import AppDropdown from '@/components/ui/AppDropdown.vue'
import AppEmptyState from '@/components/ui/AppEmptyState.vue'
import AppModal from '@/components/ui/AppModal.vue'
import type { DropdownItem } from '@/components/ui/types'
import { useEventContext } from '@/composables/eventContext'
import { useFieldGuard } from '@/composables/useFieldGuard'
import { STUNT_STATUS } from '@/constants/status'
import { errorMessage, formatDateTime } from '@/lib/format'
import { nextStuntCode } from '@/lib/stuntCode'
import PublishReview from '@/components/PublishReview.vue'
import * as standsService from '@/services/stands'
import * as stuntsService from '@/services/stunts'
import { useAuthStore } from '@/stores/auth'
import type { Side, StandOut, StuntCreate, StuntOut, StuntStatus } from '@/types/domain'

const authStore = useAuthStore()
const router = useRouter()
const event = useEventContext()?.event
const fieldGuard = useFieldGuard(() => event?.value?.id)
const fieldEditable = fieldGuard.editable
const fieldLockedMessage = fieldGuard.lockedMessage

function ensureEditable(): boolean {
  if (fieldEditable.value) return true
  error.value = fieldLockedMessage.value || 'ยังแก้ไขเนื้อหาไม่ได้ในขณะนี้'
  return false
}

function handleMutationError(e: unknown): void {
  error.value = errorMessage(e)
  if ((e as { status?: number }).status === 409) void fieldGuard.reload()
}

const canPublish = computed(() => authStore.hasPermission('PUBLISH_STUNTS'))

/** จำนวนฉากที่ยังไม่เผยแพร่ — ใช้แสดง strip "รอเผยแพร่" */
const draftCount = computed(() => stunts.value.filter((s) => s.status !== 'published').length)

const stunts = ref<StuntOut[]>([])
const stands = ref<StandOut[]>([])
const loading = ref(true)
const saving = ref(false)
const error = ref('')
const message = ref('')

const flatMode = ref(false)
const sideFilter = ref<'ALL' | Side>('ALL')

async function load() {
  if (!event?.value) return
  loading.value = true
  error.value = ''
  const id = event.value.id
  try {
    const [st, sd] = await Promise.all([
      stuntsService.listStunts(id),
      standsService.listStands(id),
    ])
    stunts.value = [...st].sort((a, b) => a.order_index - b.order_index || a.id - b.id)
    stands.value = sd
  } catch (e) {
    error.value = errorMessage(e)
  } finally {
    loading.value = false
  }
}

onMounted(load)

function standName(id: number): string {
  return stands.value.find((s) => s.id === id)?.name ?? `#${id}`
}

const visibleStunts = computed(() =>
  sideFilter.value === 'ALL' ? stunts.value : stunts.value.filter((s) => s.side === sideFilter.value),
)

const groups = computed(() => {
  const map = new Map<string, StuntOut[]>()
  for (const stunt of visibleStunts.value) {
    const key = stunt.section?.trim() || 'ไม่มีกลุ่ม'
    const list = map.get(key) ?? []
    list.push(stunt)
    map.set(key, list)
  }
  return Array.from(map, ([label, items]) => ({ label, items }))
})

// ── editor (create + edit) ───────────────────────────────────────
interface Draft {
  id: number | null
  code: string
  title: string
  owner_name: string
  section: string
  notes: string
  status: StuntStatus
  stand_id: number | null
  side: Side
  is_main: boolean
}

const editorOpen = ref(false)
const draft = reactive<Draft>({
  id: null,
  code: '',
  title: '',
  owner_name: '',
  section: '',
  notes: '',
  status: 'draft',
  stand_id: null,
  side: 'A',
  is_main: false,
})
const formError = ref('')
const duplicateTarget = ref<StuntOut | null>(null)
const duplicateCode = ref('')
const deleteTarget = ref<StuntOut | null>(null)
const mainSceneCount = computed(() => stunts.value.filter((stunt) => stunt.stand_id === draft.stand_id && stunt.is_main && stunt.id !== draft.id).length + (draft.is_main ? 1 : 0))

function openDuplicate(stunt: StuntOut) {
  if (!ensureEditable()) return
  duplicateTarget.value = stunt
  duplicateCode.value = `${stunt.code}-copy`
}

function openCreate() {
  if (!ensureEditable()) return
  if (stands.value.length === 0) {
    error.value = 'ต้องสร้างแสตนก่อนจึงจะสร้างฉากได้'
    return
  }
  Object.assign(draft, {
    id: null,
    code: nextStuntCode(stunts.value),
    title: '',
    owner_name: '',
    section: '',
    notes: '',
    status: 'draft',
    stand_id: stands.value[0]!.id,
    side: 'A' as Side,
    is_main: false,
  })
  formError.value = ''
  editorOpen.value = true
}

function openEdit(stunt: StuntOut) {
  if (!ensureEditable()) return
  Object.assign(draft, {
    id: stunt.id,
    code: stunt.code,
    title: stunt.title,
    owner_name: stunt.owner_name ?? '',
    section: stunt.section ?? '',
    notes: stunt.notes ?? '',
    status: stunt.status,
    stand_id: stunt.stand_id,
    side: stunt.side,
    is_main: stunt.is_main,
  })
  formError.value = ''
  editorOpen.value = true
}

async function saveDraft() {
  if (!event?.value || !ensureEditable()) return
  if (!draft.title.trim() || (draft.id !== null && !draft.code.trim())) {
    formError.value = draft.id === null ? 'ต้องใส่ชื่อฉาก' : 'ต้องใส่รหัสและชื่อฉาก'
    return
  }
  saving.value = true
  formError.value = ''
  try {
    if (draft.id === null) {
      const body: StuntCreate = {
        code: draft.code.trim() || null,
        title: draft.title.trim(),
        owner_name: draft.owner_name.trim() || null,
        section: draft.section.trim() || null,
        notes: draft.notes.trim() || null,
        order_index: stunts.value.length,
        stand_id: draft.stand_id,
        side: draft.side,
        is_main: draft.is_main,
      }
      await stuntsService.createStunt(event.value.id, body)
      message.value = 'สร้างฉากแล้ว'
    } else {
      await stuntsService.updateStunt(draft.id, {
        code: draft.code.trim(),
        title: draft.title.trim(),
        owner_name: draft.owner_name.trim() || null,
        section: draft.section.trim(),
        notes: draft.notes.trim(),
        ...(draft.status !== 'published' ? { status: draft.status } : {}),
        side: draft.side,
        is_main: draft.is_main,
      })
      message.value = 'บันทึกฉากแล้ว'
    }
    editorOpen.value = false
    await load()
  } catch (e) {
    formError.value = errorMessage(e)
    if ((e as { status?: number }).status === 409) void fieldGuard.reload()
  } finally {
    saving.value = false
  }
}

async function duplicateStunt() {
  const stunt = duplicateTarget.value
  const code = duplicateCode.value.trim()
  if (!event?.value || !stunt || !code || saving.value || !ensureEditable()) return
  saving.value = true
  error.value = ''
  message.value = ''
  let createdId: number | null = null
  try {
    const created = await stuntsService.createStunt(event.value.id, {
      code: code.trim(),
      title: `${stunt.title} (สำเนา)`,
      owner_name: stunt.owner_name,
      section: stunt.section,
      notes: stunt.notes,
      // order_index เดียวกับต้นฉบับ + id ใหม่ที่มากกว่า ⇒ อยู่ถัดจากต้นฉบับทันที
      order_index: stunt.order_index,
      stand_id: stunt.stand_id,
      side: stunt.side,
      is_main: stunt.is_main,
    })
    createdId = created.id
    const size = stunt.grid_width * stunt.grid_height
    const grid = await stuntsService.getGrid(stunt.id)
    if (grid.grid_data.length === size) {
      await stuntsService.saveGrid(created.id, {
        grid_data: grid.grid_data,
        note: `สำเนาจากฉาก ${stunt.code}`,
      })
    }
    await load()
    duplicateTarget.value = null
    message.value = `ทำสำเนาฉาก ${stunt.code} แล้ว`
  } catch (e) {
    if (createdId !== null) {
      try {
        await stuntsService.deleteStunt(createdId)
      } catch {
        /* ลบไม่ได้ก็ปล่อยเป็นฉากร่าง — ผู้ใช้ลบเองได้ */
      }
    }
    error.value = errorMessage(e)
    if ((e as { status?: number }).status === 409) void fieldGuard.reload()
  } finally {
    saving.value = false
  }
}

async function removeStunt() {
  const stunt = deleteTarget.value
  if (!stunt || saving.value || !ensureEditable()) return
  saving.value = true
  error.value = ''
  try {
    await stuntsService.deleteStunt(stunt.id)
    stunts.value = stunts.value.filter((s) => s.id !== stunt.id)
    deleteTarget.value = null
    message.value = 'ลบฉากแล้ว'
  } catch (e) {
    handleMutationError(e)
  } finally {
    saving.value = false
  }
}

// ── reorder ───────────────────────────────────────────────────────
async function persistOrder(ids: number[]) {
  if (!event?.value || !ensureEditable()) return
  const byId = new Map(stunts.value.map((s) => [s.id, s]))
  stunts.value = ids.map((id) => byId.get(id)!).filter(Boolean)
  saving.value = true
  try {
    await stuntsService.reorderStunts(event.value.id, ids)
  } catch (e) {
    handleMutationError(e)
    await load()
  } finally {
    saving.value = false
  }
}

async function move(stunt: StuntOut, delta: -1 | 1) {
  const ids = stunts.value.map((s) => s.id)
  const index = ids.indexOf(stunt.id)
  const target = index + delta
  if (index < 0 || target < 0 || target >= ids.length) return
  const [moved] = ids.splice(index, 1)
  ids.splice(target, 0, moved!)
  await persistOrder(ids)
}

const draggingId = ref<number | null>(null)

function onDragStart(stunt: StuntOut) {
  if (!fieldEditable.value) return
  draggingId.value = stunt.id
}

function onDrop(target: StuntOut) {
  const from = draggingId.value
  draggingId.value = null
  if (from === null || from === target.id || !fieldEditable.value) return
  const ids = stunts.value.map((s) => s.id)
  const fromIndex = ids.indexOf(from)
  const toIndex = ids.indexOf(target.id)
  if (fromIndex < 0 || toIndex < 0) return
  const [moved] = ids.splice(fromIndex, 1)
  ids.splice(toIndex, 0, moved!)
  void persistOrder(ids)
}

function openStudio(stunt: StuntOut) {
  router.push({ name: 'stunt-studio', params: { stuntId: stunt.id } })
}

function openConvert(stunt: StuntOut) {
  router.push({ name: 'event-stunt-convert', params: { eventId: stunt.event_id, stuntId: stunt.id } })
}

function openStadium(stunt: StuntOut) {
  router.push({
    name: 'event-stadium',
    params: { eventId: stunt.event_id },
    query: { stunt: String(stunt.id) },
  })
}

function openUpload() {
  if (!event?.value || !ensureEditable()) return
  router.push({ name: 'event-stunt-upload', params: { eventId: event.value.id } })
}

/** เมนู `⋮` ของการ์ดฉาก — รวม action รอง (แก้ไข/ทำสำเนา/ลบ) ให้การ์ดเหลือแค่ 2 ปุ่มหลัก */
function rowMenu(stunt: StuntOut): DropdownItem[] {
  if (!fieldEditable.value) {
    return [{ label: 'พรีวิว 3D', icon: 'bi-badge-3d', onClick: () => openStadium(stunt) }]
  }
  return [
    { label: 'แก้ไข', icon: 'bi-pencil', onClick: () => openEdit(stunt) },
    { label: 'พรีวิว 3D', icon: 'bi-badge-3d', onClick: () => openStadium(stunt) },
    { label: 'ทำสำเนา', icon: 'bi-copy', onClick: () => openDuplicate(stunt) },
    { label: 'ลบฉาก', icon: 'bi-trash', danger: true, onClick: () => { deleteTarget.value = stunt } },
  ]
}

const statusOptions = (Object.keys(STUNT_STATUS) as StuntStatus[]).map((key) => ({
  key,
  ...STUNT_STATUS[key],
}))
</script>

<template>
  <div class="space-y-4">
    <p v-if="error" class="rounded-control border border-danger/30 bg-danger-soft px-3 py-2 text-caption text-danger">
      {{ error }}
    </p>
    <p v-if="message" class="rounded-control border border-ok-line bg-ok-soft px-3 py-2 text-caption text-ok-strong">
      {{ message }}
    </p>
    <p
      v-if="fieldLockedMessage"
      role="status"
      class="rounded-control border px-3 py-2 text-caption"
      :class="fieldEditable ? 'border-warn/30 bg-warn-soft text-warn' : 'border-danger/30 bg-danger-soft text-danger'"
    >
      {{ fieldLockedMessage }}
    </p>

    <!-- Row 1: การกระทำหลัก -->
    <div class="flex flex-wrap items-center gap-2">
      <AppButton size="sm" :disabled="!fieldEditable || stands.length === 0" @click="openCreate">
        <template #icon><i class="bi bi-plus-lg" aria-hidden="true" /></template>
        สร้างฉาก
      </AppButton>
      <AppButton size="sm" variant="secondary" :disabled="!fieldEditable || stands.length === 0" @click="openUpload">
        <template #icon><i class="bi bi-image" aria-hidden="true" /></template>
        อัปโหลดรูป
      </AppButton>
      <AppButton size="sm" variant="secondary" class="ml-auto" @click="flatMode = !flatMode">
        <template #icon><i class="bi" :class="flatMode ? 'bi-grid' : 'bi-list-ol'" aria-hidden="true" /></template>
        {{ flatMode ? 'มุมมองกลุ่ม' : 'เรียงลำดับ' }}
      </AppButton>
    </div>

    <!-- Row 2: ฟิลเตอร์ด้าน (เต็มความกว้าง) -->
    <div class="grid grid-cols-3 gap-1 rounded-control border border-line bg-surface p-1">
      <button
        v-for="opt in (['ALL', 'A', 'B'] as const)"
        :key="opt"
        type="button"
        class="h-11 rounded-[10px] text-sm font-semibold transition-colors"
        :class="sideFilter === opt ? 'bg-brand text-white' : 'text-ink-2 hover:bg-canvas'"
        @click="sideFilter = opt"
      >
        {{ opt === 'ALL' ? 'ทั้งหมด' : `ด้าน ${opt}` }}
      </button>
    </div>

    <div v-if="canPublish && event" class="flex flex-wrap items-center justify-between gap-2">
      <p v-if="!loading && !error" class="text-sm text-ink-2">{{ draftCount }} ฉากรอเผยแพร่ในงานนี้</p>
      <PublishReview :event-id="event.id" />
    </div>

    <p v-if="stands.length === 0" class="rounded-control border border-warn/30 bg-warn-soft px-3 py-2 text-caption text-warn">
      ยังไม่มีแสตน — ไปที่แท็บ "ตั้งค่าแสตน" เพื่อสร้างก่อน แล้วจึงสร้างฉากได้
    </p>

    <div v-if="loading" class="grid gap-3 sm:grid-cols-2">
      <div v-for="n in 4" :key="n" class="h-32 rounded-card border border-line bg-surface skeleton-shimmer" />
    </div>

    <AppEmptyState
      v-else-if="stunts.length === 0"
      icon="bi-easel2"
      title="ยังไม่มีฉาก"
      description="สร้างฉากแรก แล้ววาดพิกเซลด้วยมือหรือแปลงจากรูป"
    >
      <AppButton size="sm" :disabled="!fieldEditable || stands.length === 0" @click="openCreate">สร้างฉากแรก</AppButton>
    </AppEmptyState>

    <!-- ฟอร์มสร้าง/แก้ไข -->
    <AppCard v-if="editorOpen" :padded="true">
      <h3 class="font-display text-title-m font-bold mb-3">
        {{ draft.id === null ? 'สร้างฉากใหม่' : `แก้ไขฉาก ${draft.code}` }}
      </h3>
      <form class="grid gap-3 sm:grid-cols-2" @submit.prevent="saveDraft">
        <div>
          <label class="block text-caption font-semibold text-ink-2 mb-1">รหัสฉาก</label>
          <input
            v-model="draft.code"
            class="field"
            placeholder="CODE_01 (เว้นว่างให้ระบบสร้างได้)"
            :required="draft.id !== null"
          />
        </div>
        <div>
          <label class="block text-caption font-semibold text-ink-2 mb-1">ชื่อฉาก</label>
          <input v-model="draft.title" class="field" placeholder="เปิดตัว" required />
        </div>
        <div>
          <label for="stunt-owner" class="block text-caption font-semibold text-ink-2 mb-1">เจ้าของรูป / ผู้ออกแบบ (ไม่บังคับ)</label>
          <input id="stunt-owner" v-model="draft.owner_name" class="field" maxlength="120" />
        </div>
        <div>
          <label class="block text-caption font-semibold text-ink-2 mb-1">กลุ่ม/ช่วง</label>
          <input v-model="draft.section" class="field" placeholder="เช่น เพลงเชียร์ 1" />
        </div>
        <div>
          <label class="block text-caption font-semibold text-ink-2 mb-1">แสตน</label>
          <select
            v-model.number="draft.stand_id"
            class="field"
            :disabled="draft.id !== null"
          >
            <option v-for="stand in stands" :key="stand.id" :value="stand.id">
              {{ stand.name }} ({{ stand.rows }}×{{ stand.cols }})
            </option>
          </select>
        </div>
        <div>
          <label class="block text-caption font-semibold text-ink-2 mb-1">ด้าน</label>
          <select v-model="draft.side" class="field">
            <option value="A">ด้าน A</option>
            <option value="B">ด้าน B</option>
          </select>
        </div>
        <div class="self-end">
          <label class="flex items-center gap-2 text-sm">
            <input v-model="draft.is_main" type="checkbox" class="h-4 w-4" aria-describedby="main-stunt-print-hint" />
            โค้ดหลัก (ปริ้นท์ลงแผ่น)
          </label>
          <p id="main-stunt-print-hint" class="mt-1 text-caption text-ink-3">
            แสตนนี้มี {{ mainSceneCount }} ฉากหลัก ·
            ใบโค้ดรายคนใช้ 3 คอลัมน์ × 4 แถว · แผ่นรวมภาพใช้ 2 คอลัมน์ × 6 แถว ·
            เกิน 12 ขึ้นแผ่นใหม่ (ใบโค้ดรายคนแยกตามคน) · เลือก/จัดลำดับได้ตอน export
          </p>
        </div>
        <div v-if="draft.id !== null">
          <label class="block text-caption font-semibold text-ink-2 mb-1">สถานะ</label>
          <select v-model="draft.status" class="field">
            <option v-for="opt in statusOptions" :key="opt.key" :value="opt.key" :disabled="opt.key === 'published'">{{ opt.label }}</option>
          </select>
        </div>
        <div class="sm:col-span-2">
          <label class="block text-caption font-semibold text-ink-2 mb-1">หมายเหตุ</label>
          <textarea v-model="draft.notes" class="field" rows="2" placeholder="คำใบ้ให้เด็ก เช่น ยกค้าง 8 จังหวะ" />
        </div>
        <p v-if="formError" class="sm:col-span-2 text-caption text-danger">{{ formError }}</p>
        <div class="sm:col-span-2 flex gap-2">
          <AppButton type="submit" :loading="saving" :disabled="!fieldEditable">บันทึก</AppButton>
          <AppButton variant="secondary" @click="editorOpen = false">ยกเลิก</AppButton>
        </div>
      </form>
    </AppCard>

    <!-- โหมดเรียงลำดับ (ลากได้) -->
    <AppCard v-if="flatMode && stunts.length > 0" :padded="true">
      <h3 class="font-display text-title-m font-bold mb-1">เรียงลำดับฉาก</h3>
      <p class="text-caption text-ink-2 mb-3">ลากการ์ดเพื่อจัดลำดับ หรือใช้ปุ่มขึ้น/ลง (ใช้งานได้บนมือถือ)</p>
      <ul class="space-y-2">
        <li
          v-for="(stunt, index) in stunts"
          :key="stunt.id"
          draggable="true"
          class="flex flex-wrap items-center gap-3 rounded-control border border-line bg-surface px-3 py-2 [overflow-wrap:anywhere]"
          :class="draggingId === stunt.id ? 'opacity-50' : ''"
          @dragstart="onDragStart(stunt)"
          @dragover.prevent
          @drop="onDrop(stunt)"
        >
          <span class="w-6 text-center text-caption font-bold text-ink-3 tabular-nums">{{ index + 1 }}</span>
          <i class="bi bi-grip-vertical text-ink-3" aria-hidden="true" />
          <StuntThumb
            :code="stunt.code"
            :preview-url="stunt.preview_url"
            class="h-9 w-14 shrink-0 text-xs"
          />
          <span class="font-mono text-[13px] font-semibold text-ink-2">{{ stunt.code }}</span>
          <div class="min-w-0 flex-[1_1_8rem]">
            <p class="truncate">{{ stunt.title }}</p>
            <p class="hidden truncate text-caption text-ink-3 sm:block">
              <span v-if="stunt.owner_name">เจ้าของ: {{ stunt.owner_name }} · </span>เพิ่มโดย {{ stunt.created_by_name || '—' }}
            </p>
          </div>
          <span class="text-caption text-ink-3">{{ stunt.section || 'ไม่มีกลุ่ม' }}</span>
          <AppButton size="sm" variant="secondary" :disabled="!fieldEditable || index === 0" @click="move(stunt, -1)">ขึ้น</AppButton>
          <AppButton
            size="sm"
            variant="secondary"
            :disabled="!fieldEditable || index === stunts.length - 1"
            @click="move(stunt, 1)"
          >
            ลง
          </AppButton>
        </li>
      </ul>
    </AppCard>

    <!-- มุมมองกลุ่ม -->
    <template v-else-if="!loading && stunts.length > 0">
      <section v-for="group in groups" :key="group.label" class="space-y-2 [overflow-wrap:anywhere]">
        <h3 class="text-caption font-bold text-ink-2">{{ group.label }}</h3>
        <div class="grid grid-cols-1 gap-3 sm:grid-cols-2 xl:grid-cols-3">
          <AppCard v-for="stunt in group.items" :key="stunt.id" :padded="true" class="flex flex-col">
            <div class="flex flex-wrap items-start gap-3">
              <StuntThumb
                :code="stunt.code"
                :preview-url="stunt.preview_url"
                class="h-16 w-28 max-w-full shrink-0 text-sm"
              />
              <div class="min-w-0 flex-[1_1_8rem]">
                <div class="flex items-start justify-between gap-2">
                  <h4 class="min-w-0 truncate font-semibold">
                    <span class="mr-1 font-mono text-caption font-bold text-ink-3">{{ stunt.code }}</span>{{ stunt.title }}
                  </h4>
                  <AppDropdown :items="rowMenu(stunt)" :label="`การกระทำสำหรับฉาก ${stunt.code}`" />
                </div>
                <p class="mt-0.5 text-caption text-ink-2">
                  {{ standName(stunt.stand_id) }} · {{ stunt.grid_width }}×{{ stunt.grid_height }}
                </p>
                <div class="mt-1.5 flex flex-wrap items-center gap-2">
                  <span
                    class="inline-flex items-center rounded-full px-2 py-0.5 text-[10px] font-bold"
                    :class="stunt.side === 'A' ? 'bg-brand-tint text-brand' : 'bg-canvas text-ink-2'"
                  >
                    ด้าน {{ stunt.side }}
                  </span>
                  <span
                    class="rounded-full border px-2 py-0.5 text-[11px] font-semibold"
                    :class="STUNT_STATUS[stunt.status].className"
                  >
                    {{ STUNT_STATUS[stunt.status].label }}
                  </span>
                  <span
                    v-if="stunt.is_main"
                    class="inline-flex items-center rounded-full bg-brand px-2 py-0.5 text-[10px] font-bold text-white"
                  >
                    โค้ดหลัก
                  </span>
                </div>
              </div>
            </div>

            <p v-if="stunt.notes" class="mt-2 line-clamp-2 text-caption text-ink-3">{{ stunt.notes }}</p>
            <div class="mt-1 space-y-0.5 break-words text-[11px] text-ink-3">
              <p v-if="stunt.owner_name">เจ้าของ: {{ stunt.owner_name }}</p>
              <p>เพิ่มโดย {{ stunt.created_by_name || '—' }}</p>
              <p>แก้ล่าสุด {{ formatDateTime(stunt.updated_at) }}<span v-if="stunt.updated_by_name"> โดย {{ stunt.updated_by_name }}</span></p>
            </div>

            <div class="mt-3 flex flex-wrap gap-2">
              <AppButton size="sm" @click="openStudio(stunt)">เปิด Studio</AppButton>
              <AppButton size="sm" variant="secondary" @click="openConvert(stunt)">แปลงรูป</AppButton>
            </div>
          </AppCard>
        </div>
      </section>
    </template>

    <AppModal :model-value="Boolean(duplicateTarget)" title="ทำสำเนาฉาก" @update:model-value="(open) => { if (!open && !saving) duplicateTarget = null }">
      <form class="space-y-3" @submit.prevent="duplicateStunt">
        <label class="block text-sm">
          รหัสของฉากสำเนา
          <input v-model="duplicateCode" class="field mt-1" required :disabled="saving" />
        </label>
        <p v-if="error" class="text-sm text-danger" role="alert">{{ error }}</p>
        <AppButton type="submit" :disabled="!fieldEditable || !duplicateCode.trim()" :loading="saving">ทำสำเนา</AppButton>
      </form>
    </AppModal>
    <AppModal :model-value="Boolean(deleteTarget)" title="ลบฉาก" @update:model-value="(open) => { if (!open && !saving) deleteTarget = null }">
      <p class="mb-3 text-sm">ลบฉาก {{ deleteTarget?.code }} · {{ deleteTarget?.title }} พร้อมประวัติการแก้ไข</p>
      <p v-if="error" class="mb-2 text-sm text-danger" role="alert">{{ error }}</p>
      <AppButton variant="danger" :loading="saving" :disabled="!fieldEditable" @click="removeStunt">ยืนยันลบฉาก</AppButton>
    </AppModal>
  </div>
</template>
