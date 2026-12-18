<script setup lang="ts">
/**
 * 👕 ชุดไซส์เสื้อ (Global Master Data)
 *
 * - หลายชุดตามร้าน (เช่น ร้าน A / ร้าน B) · แต่ละชุดมีไซส์ S/M/L/XL + เบอร์ 38/40/42
 * - event เลือกใช้ชุดหนึ่งชุดจากหน้ารายชื่อ/สรุป
 * - ลบชุด/ไซส์ที่ถูกใช้งาน → 409 (service เป็นผู้ตรวจ)
 */
import { computed, onMounted, reactive, ref } from 'vue'
import AppModal from '@/components/ui/AppModal.vue'
import PixelIcon from '@/components/pixel/PixelIcon.vue'
import PixelTitle from '@/components/pixel/PixelTitle.vue'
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
  <div class="pixel-ref shirtPage">
    <PixelTitle title="ชุดไซส์เสื้อ">
      <template v-if="canEdit" #actions>
        <button type="button" class="primary slim" @click="openCreateSet">
          <PixelIcon name="plus" />เพิ่มชุดไซส์
        </button>
      </template>
    </PixelTitle>
    <p class="small pageDesc">
      กำหนดชุดไซส์ของแต่ละร้าน — S/M/L/XL/2XL พร้อมเบอร์ 38/40/42 · แต่ละงานเลือกใช้ได้หนึ่งชุด
    </p>

    <p v-if="error" class="notice errorNotice">
      {{ error }}
    </p>
    <p v-if="actionError && !showSetForm && !showSizeForm" class="notice errorNotice">
      {{ actionError }}
    </p>
    <p v-if="message" class="notice good">
      {{ message }}
    </p>

    <div v-if="loading" class="card skeletonCard skeleton-shimmer" aria-hidden="true" />

    <div v-else-if="!error && sets.length === 0" class="card">
      <div class="empty">
        <p class="emptyTitle">ยังไม่มีชุดไซส์</p>
        <p class="small">เพิ่มชุดไซส์ของร้านแรก เช่น S=36, M=38, L=40, XL=42</p>
        <button v-if="canEdit" type="button" class="primary slim mt" @click="openCreateSet">
          เพิ่มชุดไซส์แรก
        </button>
      </div>
    </div>

    <div v-else-if="sets.length > 0" class="shirtCols">
      <!-- รายการชุด -->
      <section class="card setsCard">
        <div class="cardhead">
          <h2>ชุดไซส์ ({{ sets.length }})</h2>
          <button v-if="canEdit" type="button" class="slim" @click="openCreateSet">
            เพิ่ม
          </button>
        </div>
        <div class="setsList">
          <div
            v-for="set in sets"
            :key="set.id"
            class="entry setRow"
            :class="{ selected: selectedSetId === set.id }"
          >
            <button type="button" class="grow setMain" @click="selectedSetId = set.id">
              <span class="between setTop">
                <b class="setName">{{ set.name }}</b>
                <span class="setCount">{{ set.size_count }} ไซส์</span>
              </span>
              <span class="small setMeta">
                ใช้ใน {{ set.event_count }} งาน{{ set.note ? ` · ${set.note}` : '' }}
              </span>
            </button>
            <div v-if="canEdit" class="row setActions">
              <button type="button" class="link" @click="openEditSet(set)">แก้ไข</button>
              <button type="button" class="link" @click="removeSet(set)">ลบ</button>
            </div>
          </div>
        </div>
      </section>

      <!-- ไซส์ในชุดที่เลือก -->
      <section v-if="currentSet" class="card sizesCard">
        <div class="cardhead sizesHead">
          <div class="sizesTitle">
            <h2>{{ currentSet?.name }}</h2>
            <p class="small">
              {{ currentSizes.length }} ไซส์ · ใช้ใน {{ currentSet?.event_count ?? 0 }} งาน
            </p>
          </div>
          <button v-if="canEdit" type="button" class="primary slim" @click="openCreateSize">
            <PixelIcon name="plus" />เพิ่มไซส์
          </button>
        </div>

        <div v-if="currentSizes.length === 0" class="empty">
          <p class="emptyTitle">ชุดนี้ยังไม่มีไซส์</p>
          <p class="small">เพิ่มไซส์ เช่น S=36, M=38, L=40</p>
          <button v-if="canEdit" type="button" class="primary slim mt" @click="openCreateSize">
            เพิ่มไซส์แรก
          </button>
        </div>

        <div v-else class="tableScroll">
          <table class="sizesTable">
            <thead>
              <tr>
                <th>ไซส์</th>
                <th>ขนาด/เบอร์</th>
                <th>ลำดับ</th>
                <th>หมายเหตุ</th>
                <th v-if="canEdit"></th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="size in currentSizes" :key="size.id">
                <td class="sizeLabel">{{ size.label }}</td>
                <td class="sizeValue">{{ size.size_value || '—' }}</td>
                <td class="sizeOrder">{{ size.sort_order }}</td>
                <td class="sizeNote">{{ size.note || '—' }}</td>
                <td v-if="canEdit" class="sizeActions">
                  <div class="row sizeActionRow">
                    <button type="button" class="slim" @click="openEditSize(size)">แก้ไข</button>
                    <button type="button" class="text dangerBtn" @click="removeSize(size)">ลบ</button>
                  </div>
                </td>
              </tr>
            </tbody>
          </table>
        </div>
      </section>
    </div>

    <!-- Modal ชุดไซส์ -->
    <AppModal
      v-model="showSetForm"
      :title="editingSetId === null ? 'เพิ่มชุดไซส์' : 'แก้ไขชุดไซส์'"
      size="sm"
    >
      <div class="modalForm">
        <label class="block">
          <span class="fieldLabel">ชื่อชุด (เช่น ร้าน A)</span>
          <input v-model="setForm.name" type="text" placeholder="ร้าน A" />
        </label>
        <div class="grid grid-cols-2 gap-3">
          <label class="block">
            <span class="fieldLabel">ลำดับ</span>
            <input v-model.number="setForm.sort_order" type="number" />
          </label>
          <label class="block">
            <span class="fieldLabel">หมายเหตุ</span>
            <input v-model="setForm.note" type="text" placeholder="ไม่บังคับ" />
          </label>
        </div>
        <p v-if="actionError" class="formError">{{ actionError }}</p>
      </div>
      <template #footer>
        <div class="row modalActions">
          <button type="button" @click="showSetForm = false">ยกเลิก</button>
          <button
            type="button"
            class="primary"
            :disabled="savingSet"
            :aria-busy="savingSet || undefined"
            @click="saveSet"
          >
            <i v-if="savingSet" class="bi bi-arrow-repeat animate-spin" aria-hidden="true" />
            บันทึก
          </button>
        </div>
      </template>
    </AppModal>

    <!-- Modal ไซส์ -->
    <AppModal
      v-model="showSizeForm"
      :title="editingSizeId === null ? 'เพิ่มไซส์' : 'แก้ไขไซส์'"
      size="sm"
    >
      <div class="modalForm">
        <div class="grid grid-cols-2 gap-3">
          <label class="block">
            <span class="fieldLabel">ไซส์ (เช่น M)</span>
            <input v-model="sizeForm.label" type="text" placeholder="M" />
          </label>
          <label class="block">
            <span class="fieldLabel">ขนาด/เบอร์</span>
            <input v-model="sizeForm.size_value" type="text" placeholder="38" />
          </label>
        </div>
        <div class="grid grid-cols-2 gap-3">
          <label class="block">
            <span class="fieldLabel">ลำดับ</span>
            <input v-model.number="sizeForm.sort_order" type="number" />
          </label>
          <label class="block">
            <span class="fieldLabel">หมายเหตุ</span>
            <input v-model="sizeForm.note" type="text" placeholder="ไม่บังคับ" />
          </label>
        </div>
        <p v-if="actionError" class="formError">{{ actionError }}</p>
      </div>
      <template #footer>
        <div class="row modalActions">
          <button type="button" @click="showSizeForm = false">ยกเลิก</button>
          <button
            type="button"
            class="primary"
            :disabled="savingSize"
            :aria-busy="savingSize || undefined"
            @click="saveSize"
          >
            <i v-if="savingSize" class="bi bi-arrow-repeat animate-spin" aria-hidden="true" />
            บันทึก
          </button>
        </div>
      </template>
    </AppModal>
  </div>
</template>

<style scoped>
.shirtPage {
  display: grid;
  gap: 14px;
}
.shirtPage > .title {
  margin-bottom: 0;
}
.shirtPage > .notice {
  margin: 0;
}
.pageDesc {
  margin: -6px 0 0;
  overflow-wrap: anywhere;
}
@media (max-width: 960px) {
  .shirtPage {
    gap: 12px;
  }
}
.shirtPage .notice.errorNotice {
  background: #fdecee;
  color: #a51d36;
}
.skeletonCard {
  height: 176px;
}
.emptyTitle {
  margin-bottom: 4px;
  font-size: 16px;
  font-weight: 700;
  color: var(--ink);
}
.shirtCols {
  display: grid;
  grid-template-columns: minmax(0, 300px) minmax(0, 1fr);
  gap: 18px;
  align-items: start;
}
@media (max-width: 1100px) {
  .shirtCols {
    grid-template-columns: minmax(0, 260px) minmax(0, 1fr);
    gap: 14px;
  }
}
@media (max-width: 960px) {
  .shirtCols {
    grid-template-columns: 1fr;
    gap: 12px;
  }
}
.setsList {
  min-width: 0;
}
.shirtPage .setRow {
  position: relative;
  margin-inline: -10px;
  padding: 12px 10px;
  gap: 10px;
}
.shirtPage .setRow:first-child {
  border-top: 0;
}
.shirtPage .setRow:last-child {
  padding-bottom: 4px;
}
.shirtPage .setRow.selected {
  background: #fff8f9;
  border-radius: 10px;
  box-shadow: inset 3px 0 0 var(--red);
}
.shirtPage .setMain {
  display: flex;
  flex-direction: column;
  align-items: stretch;
  justify-content: flex-start;
  gap: 2px;
  min-height: 48px;
  padding: 0;
  border: 0;
  border-radius: 0;
  background: none;
  text-align: left;
  font-weight: 400;
}
@media (hover: hover) {
  .shirtPage .setMain:hover {
    background: none;
  }
}
.shirtPage .setTop {
  align-items: flex-start;
  gap: 8px;
}
.setName {
  font-size: 15px;
  line-height: 1.4;
  font-weight: 700;
  color: var(--ink);
  overflow-wrap: anywhere;
}
.shirtPage .setRow.selected .setName {
  color: var(--red);
}
.setCount {
  flex: none;
  font-size: 13px;
  font-weight: 600;
  color: var(--muted);
  white-space: nowrap;
  font-variant-numeric: tabular-nums;
}
.setMeta {
  display: block;
  overflow-wrap: anywhere;
}
.shirtPage .setActions {
  flex: none;
  flex-wrap: nowrap;
  gap: 14px;
}
.shirtPage .setActions .link {
  min-height: 48px;
}
.shirtPage .sizesHead {
  align-items: flex-start;
  flex-wrap: wrap;
  gap: 8px;
  margin-bottom: 8px;
}
.shirtPage .sizesHead button {
  margin: 0;
}
.sizesTitle {
  flex: 1;
  min-width: 0;
}
.sizesTitle h2 {
  margin: 0;
  font-size: 19px;
  line-height: 1.45;
  font-weight: 700;
  overflow-wrap: anywhere;
}
.sizesTitle .small {
  overflow-wrap: anywhere;
}
.tableScroll {
  overflow-x: auto;
}
.sizesTable {
  width: 100%;
  min-width: 360px;
  border-collapse: collapse;
  text-align: left;
  font-size: 14px;
}
.sizesTable thead th {
  padding: 8px 12px 8px 0;
  font-size: 13px;
  font-weight: 600;
  color: var(--muted);
  white-space: nowrap;
}
.sizesTable tbody tr {
  border-top: 1px solid var(--line);
}
.sizesTable td {
  padding: 10px 12px 10px 0;
  vertical-align: middle;
}
.sizesTable th:last-child,
.sizesTable td:last-child {
  padding-right: 0;
}
.sizeLabel {
  font-weight: 700;
  color: var(--ink);
}
.sizeValue {
  color: var(--ink);
  font-variant-numeric: tabular-nums;
}
.sizeOrder {
  color: var(--muted);
  font-variant-numeric: tabular-nums;
}
.sizeNote {
  min-width: 120px;
  color: var(--muted);
  overflow-wrap: anywhere;
}
.sizeActions {
  text-align: right;
  white-space: nowrap;
}
.shirtPage .sizeActionRow {
  justify-content: flex-end;
  flex-wrap: nowrap;
  gap: 8px;
}
.shirtPage .sizeActionRow .dangerBtn {
  color: var(--red);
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
.formError {
  color: #a51d36;
  font-size: 14px;
}
.modalActions {
  justify-content: flex-end;
  gap: 8px;
}
@media (max-width: 600px) {
  .tableScroll {
    overflow-x: visible;
  }
  .sizesTable {
    min-width: 0;
  }
  .sizesTable thead th:nth-child(3),
  .sizesTable tbody td:nth-child(3),
  .sizesTable thead th:nth-child(4),
  .sizesTable tbody td:nth-child(4) {
    display: none;
  }
  .sizesTable thead th,
  .sizesTable tbody td {
    padding-right: 8px;
  }
  .sizeActionRow {
    gap: 4px !important;
  }
  .sizeActionRow button {
    padding-left: 10px;
    padding-right: 10px;
  }
}
</style>
