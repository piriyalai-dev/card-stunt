<script setup lang="ts">
import { computed, onMounted, reactive, ref } from 'vue'
import AppButton from '@/components/ui/AppButton.vue'
import AppCard from '@/components/ui/AppCard.vue'
import AppEmptyState from '@/components/ui/AppEmptyState.vue'
import AppSheet from '@/components/ui/AppSheet.vue'
import { useEventContext } from '@/composables/eventContext'
import { errorMessage } from '@/lib/format'
import * as propsService from '@/services/props'
import type { Prop, PropCreate, PropKind } from '@/types/domain'

const ctx = useEventContext()
const event = ctx?.event
const eventId = computed(() => event?.value?.id ?? null)

const propList = ref<Prop[]>([])
const loading = ref(true)
const error = ref('')

const KIND_OPTIONS: Array<{ value: PropKind; label: string }> = [
  { value: 'glove', label: 'ถุงมือ' },
  { value: 'pompom', label: 'พู่' },
  { value: 'placard', label: 'ป้าย/เพลท' },
  { value: 'flag', label: 'ธง' },
  { value: 'hand', label: 'มือเปล่า' },
  { value: 'other', label: 'อื่น ๆ' },
]

async function load() {
  if (!eventId.value) return
  loading.value = true
  error.value = ''
  try {
    propList.value = await propsService.listProps(eventId.value)
  } catch (e) {
    error.value = errorMessage(e)
  } finally {
    loading.value = false
  }
}

onMounted(load)

// ── สร้าง / แก้ไข ─────────────────────────────────────────────────
const showForm = ref(false)
const editingId = ref<number | null>(null)
const saving = ref(false)
const formError = ref('')
const form = reactive<PropCreate>({
  name: '',
  short: '',
  color_hex: '',
  kind: 'glove',
  is_default: false,
})

function openCreate() {
  editingId.value = null
  form.name = ''
  form.short = ''
  form.color_hex = ''
  form.kind = 'glove'
  form.is_default = false
  formError.value = ''
  showForm.value = true
}

function openEdit(p: Prop) {
  editingId.value = p.id
  form.name = p.name
  form.short = p.short ?? ''
  form.color_hex = p.color_hex ?? ''
  form.kind = p.kind
  form.is_default = p.is_default
  formError.value = ''
  showForm.value = true
}

async function submit() {
  if (!eventId.value) return
  if (!form.name.trim()) {
    formError.value = 'ต้องใส่ชื่ออุปกรณ์'
    return
  }
  saving.value = true
  formError.value = ''
  const body: PropCreate = {
    name: form.name.trim(),
    short: form.short?.trim() || null,
    color_hex: form.color_hex?.trim() || null,
    kind: form.kind,
    is_default: form.is_default,
  }
  try {
    if (editingId.value) {
      await propsService.updateProp(editingId.value, body)
    } else {
      await propsService.createProp(eventId.value, body)
    }
    showForm.value = false
    await load()
  } catch (e) {
    formError.value = errorMessage(e)
  } finally {
    saving.value = false
  }
}

async function move(index: number, dir: -1 | 1) {
  if (!eventId.value) return
  const target = index + dir
  if (target < 0 || target >= propList.value.length) return
  const reordered = [...propList.value]
  const [item] = reordered.splice(index, 1)
  reordered.splice(target, 0, item!)
  propList.value = reordered
  try {
    await propsService.reorderProps(eventId.value, reordered.map((p) => p.id))
  } catch (e) {
    error.value = errorMessage(e)
    await load()
  }
}

// ── ลบ + เลือกอุปกรณ์แทน (กรณีถูกใช้ในเฟรม) ────────────────────────
const deleteTarget = ref<Prop | null>(null)
const replacementId = ref<number | null>(null)
const deleting = ref(false)
const deleteError = ref('')
const replacementOptions = computed(() =>
  propList.value.filter((p) => p.id !== deleteTarget.value?.id),
)

function remove(p: Prop) {
  deleteTarget.value = p
  replacementId.value = replacementOptions.value[0]?.id ?? null
  deleteError.value = ''
}

function closeDeleteSheet(value: boolean) {
  if (!value) deleteTarget.value = null
}

async function confirmDelete() {
  if (!deleteTarget.value) return
  deleting.value = true
  deleteError.value = ''
  try {
    await propsService.deleteProp(deleteTarget.value.id, replacementId.value)
    deleteTarget.value = null
    await load()
  } catch (e) {
    deleteError.value = errorMessage(e)
  } finally {
    deleting.value = false
  }
}
</script>

<template>
  <div>
    <div class="mb-5 flex items-center justify-between gap-3">
      <div class="min-w-0">
        <h2 class="text-title-l font-bold text-ink-1">คลังอุปกรณ์ (Props)</h2>
        <p class="mt-0.5 truncate text-sm text-ink-2">อุปกรณ์ที่ใช้บนแสตน — สี ไอคอน และอุปกรณ์ตั้งต้น</p>
      </div>
      <AppButton @click="openCreate">
        <template #icon><i class="bi bi-plus-lg" aria-hidden="true" /></template>
        เพิ่มอุปกรณ์
      </AppButton>
    </div>

    <p v-if="error" class="mb-4 rounded-control border border-danger/30 bg-danger-soft px-3 py-2 text-caption text-danger">
      {{ error }}
    </p>

    <AppCard v-if="showForm" class="mb-5" :padded="true">
      <h3 class="mb-3 font-display text-title-m font-bold">{{ editingId ? 'แก้ไขอุปกรณ์' : 'เพิ่มอุปกรณ์' }}</h3>
      <form class="grid gap-3 sm:grid-cols-2" @submit.prevent="submit">
        <div>
          <label class="mb-1 block text-caption font-semibold text-ink-2" for="prop-name">ชื่อ</label>
          <input id="prop-name" v-model="form.name" class="field" placeholder="เช่น ถุงมือเขียวสด" required />
        </div>
        <div>
          <label class="mb-1 block text-caption font-semibold text-ink-2" for="prop-short">ชื่อย่อ</label>
          <input id="prop-short" v-model="form.short" class="field" placeholder="เช่น เขียว" />
        </div>
        <div>
          <label class="mb-1 block text-caption font-semibold text-ink-2" for="prop-kind">ประเภท</label>
          <select id="prop-kind" v-model="form.kind" class="field">
            <option v-for="k in KIND_OPTIONS" :key="k.value" :value="k.value">{{ k.label }}</option>
          </select>
        </div>
        <div>
          <label class="mb-1 block text-caption font-semibold text-ink-2" for="prop-color">สี (hex)</label>
          <div class="flex items-center gap-2">
            <input id="prop-color" v-model="form.color_hex" class="field" placeholder="#16a34a" />
            <span
              class="h-9 w-9 shrink-0 rounded-control border border-line"
              :style="form.color_hex ? { backgroundColor: form.color_hex } : {}"
            />
          </div>
        </div>
        <label class="flex items-center gap-2 text-sm text-ink-2 sm:col-span-2">
          <input v-model="form.is_default" type="checkbox" class="h-4 w-4" />
          ตั้งเป็นอุปกรณ์ตั้งต้น (เช่น มือเปล่า) — มีได้ตัวเดียวต่อ event
        </label>
        <p v-if="formError" class="text-caption text-danger sm:col-span-2">{{ formError }}</p>
        <div class="flex gap-2 sm:col-span-2">
          <AppButton type="submit" :loading="saving">{{ editingId ? 'บันทึก' : 'เพิ่ม' }}</AppButton>
          <AppButton variant="secondary" @click="showForm = false">ยกเลิก</AppButton>
        </div>
      </form>
    </AppCard>

    <div v-if="loading" class="grid gap-2 sm:grid-cols-2">
      <div v-for="n in 4" :key="n" class="h-20 rounded-card border border-line bg-surface skeleton-shimmer" />
    </div>

    <AppEmptyState
      v-else-if="propList.length === 0"
      icon="bi-hand-index-thumb"
      title="ยังไม่มีอุปกรณ์"
      description="เพิ่มอุปกรณ์ที่ใช้บนแสตน แล้วเลือกสี/ไอคอน"
    />

    <div v-else class="grid gap-3 sm:grid-cols-2">
      <AppCard v-for="(p, i) in propList" :key="p.id" :padded="true">
        <div class="flex items-center gap-3">
          <div class="flex flex-col">
            <button type="button" class="text-ink-3 hover:text-brand disabled:opacity-30" :disabled="i === 0" aria-label="เลื่อนขึ้น" @click="move(i, -1)">
              <i class="bi bi-chevron-up" aria-hidden="true" />
            </button>
            <button type="button" class="text-ink-3 hover:text-brand disabled:opacity-30" :disabled="i === propList.length - 1" aria-label="เลื่อนลง" @click="move(i, 1)">
              <i class="bi bi-chevron-down" aria-hidden="true" />
            </button>
          </div>
          <span class="h-7 w-7 shrink-0 rounded-full border border-line" :style="p.color_hex ? { backgroundColor: p.color_hex } : {}" />
          <div class="min-w-0 flex-1">
            <div class="flex items-center gap-2">
              <h3 class="truncate font-display text-title-m font-bold">{{ p.name }}</h3>
              <span v-if="p.is_default" class="rounded-full bg-brand-tint px-2 py-0.5 text-[11px] text-brand">ตั้งต้น</span>
            </div>
            <p class="truncate text-caption text-ink-3">
              {{ p.short || '—' }} · {{ KIND_OPTIONS.find((k) => k.value === p.kind)?.label }}
            </p>
          </div>
          <AppButton size="sm" variant="secondary" @click="openEdit(p)">แก้ไข</AppButton>
          <AppButton size="sm" variant="secondary" @click="remove(p)">
            <i class="bi bi-trash" aria-hidden="true" />
          </AppButton>
        </div>
      </AppCard>
    </div>

    <AppSheet
      :model-value="deleteTarget !== null"
      title="ลบอุปกรณ์"
      :description="
        deleteTarget ? `“${deleteTarget.name}” อาจถูกใช้ในเฟรม — เลือกอุปกรณ์ที่จะใช้แทน` : ''
      "
      @update:model-value="closeDeleteSheet"
    >
      <div class="space-y-3">
        <div v-if="replacementOptions.length === 0" class="text-caption text-ink-2">
          ไม่มีอุปกรณ์อื่นให้ใช้แทน — ลบได้เลยถ้ายังไม่ถูกใช้ในเฟรม
        </div>
        <div v-else class="space-y-1">
          <span class="block text-caption font-semibold text-ink-2">อุปกรณ์แทน</span>
          <label
            v-for="p in replacementOptions"
            :key="p.id"
            class="flex items-center gap-2 rounded-control border p-2"
            :class="replacementId === p.id ? 'border-brand' : 'border-line'"
          >
            <input v-model="replacementId" type="radio" :value="p.id" />
            <span
              class="h-4 w-4 rounded-full border border-line"
              :style="p.color_hex ? { backgroundColor: p.color_hex } : {}"
            />
            <span class="truncate text-sm">{{ p.name }}</span>
          </label>
        </div>
        <p v-if="deleteError" class="text-caption text-danger">{{ deleteError }}</p>
        <div class="flex gap-2">
          <AppButton :loading="deleting" @click="confirmDelete">ลบอุปกรณ์</AppButton>
          <AppButton variant="secondary" @click="deleteTarget = null">ยกเลิก</AppButton>
        </div>
      </div>
    </AppSheet>
  </div>
</template>
