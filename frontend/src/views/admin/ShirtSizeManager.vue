<script setup lang="ts">
/**
 * 👕 ชุดไซส์เสื้อ (Global Master Data)
 *
 * - หลายชุดตามร้าน (เช่น ร้าน A / ร้าน B) · แต่ละชุดมีไซส์ S/M/L/XL + เบอร์ 38/40/42
 * - event เลือกใช้ชุดหนึ่งชุดจากหน้ารายชื่อ/สรุป
 * - ลบชุด/ไซส์ที่ถูกใช้งาน → 409 (service เป็นผู้ตรวจ)
 */
import { computed, onMounted, reactive, ref } from 'vue'
import AppButton from '@/components/ui/AppButton.vue'
import AppCard from '@/components/ui/AppCard.vue'
import AppEmptyState from '@/components/ui/AppEmptyState.vue'
import AppModal from '@/components/ui/AppModal.vue'
import PageHeader from '@/components/ui/PageHeader.vue'
import { errorMessage } from '@/lib/format'
import {
  createShirtSize,
  createShirtSizeSet,
  deleteShirtSize,
  deleteShirtSizeSet,
  listShirtSizeSets,
  updateShirtSize,
  updateShirtSizeSet,
} from '@/services/shirtSizes'
import { useAuthStore } from '@/stores/auth'
import type { ShirtSizeOut, ShirtSizeSetOut } from '@/types/domain'

const authStore = useAuthStore()
const canEdit = computed(() => authStore.hasPermission('MANAGE_ROSTERS'))

const sets = ref<ShirtSizeSetOut[]>([])
const selectedSetId = ref<number | null>(null)
const loading = ref(true)
const error = ref('')
const actionError = ref('')
const message = ref('')

const currentSet = computed(
  () => sets.value.find((set) => set.id === selectedSetId.value) ?? null,
)
const currentSizes = computed(() => currentSet.value?.sizes ?? [])

async function loadSets(): Promise<void> {
  loading.value = true
  error.value = ''
  try {
    const list = await listShirtSizeSets()
    sets.value = list
    if (
      selectedSetId.value === null
      || !list.some((set) => set.id === selectedSetId.value)
    ) {
      selectedSetId.value = list[0]?.id ?? null
    }
  } catch (e) {
    error.value = errorMessage(e)
  } finally {
    loading.value = false
  }
}

// ── ชุดไซส์ ────────────────────────────────────────────────────────
const showSetForm = ref(false)
const editingSetId = ref<number | null>(null)
const setForm = reactive({ name: '', note: '', sort_order: 0 })
const savingSet = ref(false)

function openCreateSet(): void {
  editingSetId.value = null
  setForm.name = ''
  setForm.note = ''
  setForm.sort_order = sets.value.length
  actionError.value = ''
  showSetForm.value = true
}

function openEditSet(set: ShirtSizeSetOut): void {
  if (!canEdit.value) return
  editingSetId.value = set.id
  setForm.name = set.name
  setForm.note = set.note || ''
  setForm.sort_order = set.sort_order
  actionError.value = ''
  showSetForm.value = true
}

async function saveSet(): Promise<void> {
  if (!setForm.name.trim()) {
    actionError.value = 'กรุณากรอกชื่อชุดไซส์'
    return
  }
  savingSet.value = true
  actionError.value = ''
  try {
    const body = {
      name: setForm.name.trim(),
      note: setForm.note.trim() || null,
      sort_order: Number(setForm.sort_order) || 0,
    }
    if (editingSetId.value !== null) {
      await updateShirtSizeSet(editingSetId.value, body)
      message.value = 'แก้ไขชุดไซส์แล้ว'
    } else {
      const created = await createShirtSizeSet(body)
      selectedSetId.value = created.id
      message.value = 'เพิ่มชุดไซส์แล้ว'
    }
    showSetForm.value = false
    await loadSets()
  } catch (e) {
    actionError.value = errorMessage(e)
  } finally {
    savingSet.value = false
  }
}

async function removeSet(set: ShirtSizeSetOut): Promise<void> {
  if (!canEdit.value) return
  if (!window.confirm(`ลบชุดไซส์ "${set.name}"?`)) return
  actionError.value = ''
  try {
    await deleteShirtSizeSet(set.id)
    message.value = 'ลบชุดไซส์แล้ว'
    if (selectedSetId.value === set.id) selectedSetId.value = null
    await loadSets()
  } catch (e) {
    actionError.value = errorMessage(e)
  }
}

// ── ไซส์ในชุด ──────────────────────────────────────────────────────
const showSizeForm = ref(false)
const editingSizeId = ref<number | null>(null)
const sizeForm = reactive({ label: '', size_value: '', sort_order: 0, note: '' })
const savingSize = ref(false)

function openCreateSize(): void {
  if (!currentSet.value) return
  editingSizeId.value = null
  sizeForm.label = ''
  sizeForm.size_value = ''
  sizeForm.sort_order = currentSizes.value.length
  sizeForm.note = ''
  actionError.value = ''
  showSizeForm.value = true
}

function openEditSize(size: ShirtSizeOut): void {
  if (!canEdit.value) return
  editingSizeId.value = size.id
  sizeForm.label = size.label
  sizeForm.size_value = size.size_value || ''
  sizeForm.sort_order = size.sort_order
  sizeForm.note = size.note || ''
  actionError.value = ''
  showSizeForm.value = true
}

async function saveSize(): Promise<void> {
  if (!currentSet.value) return
  if (!sizeForm.label.trim()) {
    actionError.value = 'กรุณากรอกชื่อไซส์'
    return
  }
  savingSize.value = true
  actionError.value = ''
  try {
    const body = {
      label: sizeForm.label.trim(),
      size_value: sizeForm.size_value.trim() || null,
      sort_order: Number(sizeForm.sort_order) || 0,
      note: sizeForm.note.trim() || null,
    }
    if (editingSizeId.value !== null) {
      await updateShirtSize(editingSizeId.value, body)
      message.value = 'แก้ไขไซส์แล้ว'
    } else {
      await createShirtSize(currentSet.value.id, body)
      message.value = 'เพิ่มไซส์แล้ว'
    }
    showSizeForm.value = false
    await loadSets()
  } catch (e) {
    actionError.value = errorMessage(e)
  } finally {
    savingSize.value = false
  }
}

async function removeSize(size: ShirtSizeOut): Promise<void> {
  if (!canEdit.value) return
  if (!window.confirm(`ลบไซส์ "${size.label}"?`)) return
  actionError.value = ''
  try {
    await deleteShirtSize(size.id)
    message.value = 'ลบไซส์แล้ว'
    await loadSets()
  } catch (e) {
    actionError.value = errorMessage(e)
  }
}

onMounted(loadSets)
</script>

<template>
  <div class="space-y-4">
    <PageHeader
      title="ชุดไซส์เสื้อ"
      description="กำหนดชุดไซส์ของแต่ละร้าน — S/M/L/XL/2XL พร้อมเบอร์ 38/40/42 · แต่ละงานเลือกใช้ได้หนึ่งชุด"
    >
      <template v-if="canEdit" #actions>
        <AppButton @click="openCreateSet">
          <template #icon><i class="bi bi-plus-lg" aria-hidden="true" /></template>
          เพิ่มชุดไซส์
        </AppButton>
      </template>
    </PageHeader>

    <p v-if="error" class="rounded-control border border-danger/30 bg-danger-soft px-3 py-2 text-caption text-danger">
      {{ error }}
    </p>
    <p v-if="actionError && !showSetForm && !showSizeForm" class="rounded-control border border-danger/30 bg-danger-soft px-3 py-2 text-caption text-danger">
      {{ actionError }}
    </p>
    <p v-if="message" class="rounded-control border border-ok-line bg-ok-soft px-3 py-2 text-caption font-semibold text-ok-strong">
      {{ message }}
    </p>

    <div v-if="loading" class="h-44 rounded-card border border-line bg-surface skeleton-shimmer" />

    <AppEmptyState
      v-else-if="!error && sets.length === 0"
      icon="bi-rulers"
      title="ยังไม่มีชุดไซส์"
      description="เพิ่มชุดไซส์ของร้านแรก เช่น S=36, M=38, L=40, XL=42"
    >
      <AppButton v-if="canEdit" size="sm" @click="openCreateSet">เพิ่มชุดไซส์แรก</AppButton>
    </AppEmptyState>

    <div v-else-if="sets.length > 0" class="grid items-start gap-4 lg:grid-cols-[18rem,minmax(0,1fr)]">
      <!-- รายการชุด -->
      <AppCard :padded="false">
        <div class="flex items-center justify-between gap-2 border-b border-line px-4 py-3">
          <h2 class="text-sm font-semibold text-ink-1">ชุดไซส์ ({{ sets.length }})</h2>
          <AppButton v-if="canEdit" size="sm" variant="secondary" @click="openCreateSet">
            เพิ่ม
          </AppButton>
        </div>
        <div class="divide-y divide-line">
          <div
            v-for="set in sets"
            :key="set.id"
            class="px-4 py-3 transition-colors"
            :class="selectedSetId === set.id ? 'bg-brand-tint' : 'hover:bg-canvas'"
          >
            <button type="button" class="block w-full text-left" @click="selectedSetId = set.id">
              <div class="flex items-center justify-between gap-2">
                <span class="font-semibold" :class="selectedSetId === set.id ? 'text-brand' : 'text-ink-1'">
                  {{ set.name }}
                </span>
                <span class="shrink-0 text-[11px] text-ink-3 tabular-nums">{{ set.size_count }} ไซส์</span>
              </div>
              <p class="mt-0.5 text-caption text-ink-3">
                ใช้ใน {{ set.event_count }} งาน{{ set.note ? ` · ${set.note}` : '' }}
              </p>
            </button>
            <div v-if="canEdit" class="mt-1.5 flex gap-1">
              <AppButton size="sm" variant="text" @click="openEditSet(set)">แก้ไข</AppButton>
              <AppButton size="sm" variant="text" @click="removeSet(set)">ลบ</AppButton>
            </div>
          </div>
        </div>
      </AppCard>

      <!-- ไซส์ในชุดที่เลือก -->
      <AppCard v-if="currentSet" :padded="false">
        <div class="flex flex-wrap items-center justify-between gap-2 border-b border-line px-4 py-3">
          <div>
            <h2 class="font-display text-title-m font-bold text-ink-1">{{ currentSet?.name }}</h2>
            <p class="text-caption text-ink-2">
              {{ currentSizes.length }} ไซส์ · ใช้ใน {{ currentSet?.event_count ?? 0 }} งาน
            </p>
          </div>
          <AppButton v-if="canEdit" size="sm" @click="openCreateSize">
            <template #icon><i class="bi bi-plus-lg" aria-hidden="true" /></template>
            เพิ่มไซส์
          </AppButton>
        </div>

        <AppEmptyState
          v-if="currentSizes.length === 0"
          compact
          icon="bi-rulers"
          title="ชุดนี้ยังไม่มีไซส์"
          description="เพิ่มไซส์ เช่น S=36, M=38, L=40"
        >
          <AppButton v-if="canEdit" size="sm" @click="openCreateSize">เพิ่มไซส์แรก</AppButton>
        </AppEmptyState>

        <div v-else class="overflow-x-auto">
          <table class="w-full min-w-[480px] text-left text-sm">
            <thead class="border-b border-line text-caption text-ink-2">
              <tr>
                <th class="px-4 py-2 font-semibold">ไซส์</th>
                <th class="px-4 py-2 font-semibold">ขนาด/เบอร์</th>
                <th class="px-4 py-2 font-semibold">ลำดับ</th>
                <th class="px-4 py-2 font-semibold">หมายเหตุ</th>
                <th v-if="canEdit" class="px-4 py-2" />
              </tr>
            </thead>
            <tbody class="divide-y divide-line">
              <tr v-for="size in currentSizes" :key="size.id">
                <td class="px-4 py-2.5 font-semibold text-ink-1">{{ size.label }}</td>
                <td class="px-4 py-2.5 tabular-nums text-ink-2">{{ size.size_value || '—' }}</td>
                <td class="px-4 py-2.5 text-ink-2">{{ size.sort_order }}</td>
                <td class="px-4 py-2.5 text-caption text-ink-3">{{ size.note || '—' }}</td>
                <td v-if="canEdit" class="px-4 py-2.5 text-right">
                  <div class="flex justify-end gap-1">
                    <AppButton size="sm" variant="secondary" @click="openEditSize(size)">แก้ไข</AppButton>
                    <AppButton size="sm" variant="danger" @click="removeSize(size)">ลบ</AppButton>
                  </div>
                </td>
              </tr>
            </tbody>
          </table>
        </div>
      </AppCard>
    </div>

    <!-- Modal ชุดไซส์ -->
    <AppModal
      v-model="showSetForm"
      :title="editingSetId === null ? 'เพิ่มชุดไซส์' : 'แก้ไขชุดไซส์'"
      size="sm"
    >
      <div class="space-y-3">
        <label class="block">
          <span class="mb-1 block text-caption font-semibold text-ink-2">ชื่อชุด (เช่น ร้าน A)</span>
          <input v-model="setForm.name" type="text" class="field" placeholder="ร้าน A" />
        </label>
        <div class="grid grid-cols-2 gap-3">
          <label class="block">
            <span class="mb-1 block text-caption font-semibold text-ink-2">ลำดับ</span>
            <input v-model.number="setForm.sort_order" type="number" class="field" />
          </label>
          <label class="block">
            <span class="mb-1 block text-caption font-semibold text-ink-2">หมายเหตุ</span>
            <input v-model="setForm.note" type="text" class="field" placeholder="ไม่บังคับ" />
          </label>
        </div>
        <p v-if="actionError" class="text-caption text-danger">{{ actionError }}</p>
      </div>
      <template #footer>
        <div class="flex justify-end gap-2">
          <AppButton variant="secondary" @click="showSetForm = false">ยกเลิก</AppButton>
          <AppButton :loading="savingSet" @click="saveSet">บันทึก</AppButton>
        </div>
      </template>
    </AppModal>

    <!-- Modal ไซส์ -->
    <AppModal
      v-model="showSizeForm"
      :title="editingSizeId === null ? 'เพิ่มไซส์' : 'แก้ไขไซส์'"
      size="sm"
    >
      <div class="space-y-3">
        <div class="grid grid-cols-2 gap-3">
          <label class="block">
            <span class="mb-1 block text-caption font-semibold text-ink-2">ไซส์ (เช่น M)</span>
            <input v-model="sizeForm.label" type="text" class="field" placeholder="M" />
          </label>
          <label class="block">
            <span class="mb-1 block text-caption font-semibold text-ink-2">ขนาด/เบอร์</span>
            <input v-model="sizeForm.size_value" type="text" class="field" placeholder="38" />
          </label>
        </div>
        <div class="grid grid-cols-2 gap-3">
          <label class="block">
            <span class="mb-1 block text-caption font-semibold text-ink-2">ลำดับ</span>
            <input v-model.number="sizeForm.sort_order" type="number" class="field" />
          </label>
          <label class="block">
            <span class="mb-1 block text-caption font-semibold text-ink-2">หมายเหตุ</span>
            <input v-model="sizeForm.note" type="text" class="field" placeholder="ไม่บังคับ" />
          </label>
        </div>
        <p v-if="actionError" class="text-caption text-danger">{{ actionError }}</p>
      </div>
      <template #footer>
        <div class="flex justify-end gap-2">
          <AppButton variant="secondary" @click="showSizeForm = false">ยกเลิก</AppButton>
          <AppButton :loading="savingSize" @click="saveSize">บันทึก</AppButton>
        </div>
      </template>
    </AppModal>
  </div>
</template>
