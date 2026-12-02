<script setup lang="ts">
import { computed, onMounted, reactive, ref } from 'vue'
import AppButton from '@/components/ui/AppButton.vue'
import AppCard from '@/components/ui/AppCard.vue'
import AppEmptyState from '@/components/ui/AppEmptyState.vue'
import { useEventContext } from '@/composables/eventContext'
import { errorMessage } from '@/lib/format'
import * as actionsService from '@/services/actions'
import type { Action, ActionCreate } from '@/types/domain'

const ctx = useEventContext()
const event = ctx?.event
const eventId = computed(() => event?.value?.id ?? null)

const actionList = ref<Action[]>([])
const loading = ref(true)
const error = ref('')

async function load() {
  if (!eventId.value) return
  loading.value = true
  error.value = ''
  try {
    actionList.value = await actionsService.listActions(eventId.value)
  } catch (e) {
    error.value = errorMessage(e)
  } finally {
    loading.value = false
  }
}

onMounted(load)

const showForm = ref(false)
const editingId = ref<number | null>(null)
const saving = ref(false)
const formError = ref('')
const form = reactive<ActionCreate>({ name: '', icon: '', description: '' })

function openCreate() {
  editingId.value = null
  form.name = ''
  form.icon = ''
  form.description = ''
  formError.value = ''
  showForm.value = true
}

function openEdit(a: Action) {
  editingId.value = a.id
  form.name = a.name
  form.icon = a.icon ?? ''
  form.description = a.description ?? ''
  formError.value = ''
  showForm.value = true
}

async function submit() {
  if (!eventId.value) return
  if (!form.name.trim()) {
    formError.value = 'ต้องใส่ชื่อท่าทาง'
    return
  }
  saving.value = true
  formError.value = ''
  const body: ActionCreate = {
    name: form.name.trim(),
    icon: form.icon?.trim() || null,
    description: form.description?.trim() || null,
  }
  try {
    if (editingId.value) {
      await actionsService.updateAction(editingId.value, body)
    } else {
      await actionsService.createAction(eventId.value, body)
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
  if (target < 0 || target >= actionList.value.length) return
  const reordered = [...actionList.value]
  const [item] = reordered.splice(index, 1)
  reordered.splice(target, 0, item!)
  actionList.value = reordered
  try {
    await actionsService.reorderActions(eventId.value, reordered.map((a) => a.id))
  } catch (e) {
    error.value = errorMessage(e)
    await load()
  }
}

async function remove(a: Action) {
  if (!window.confirm(`ลบท่าทาง "${a.name}"?`)) return
  try {
    await actionsService.deleteAction(a.id)
    await load()
  } catch (e) {
    error.value = errorMessage(e)
  }
}
</script>

<template>
  <div>
    <div class="mb-5 flex items-center justify-between gap-3">
      <div class="min-w-0">
        <h2 class="text-title-l font-bold text-ink-1">คลังท่าทาง (Actions)</h2>
        <p class="mt-0.5 truncate text-sm text-ink-2">ชุดท่าที่ใช้ในงาน — ใช้อ้างบนไทม์ไลน์ (alt: global/zone/individual)</p>
      </div>
      <AppButton @click="openCreate">
        <template #icon><i class="bi bi-plus-lg" aria-hidden="true" /></template>
        เพิ่มท่าทาง
      </AppButton>
    </div>

    <p v-if="error" class="mb-4 rounded-control border border-danger/30 bg-danger-soft px-3 py-2 text-caption text-danger">
      {{ error }}
    </p>

    <AppCard v-if="showForm" class="mb-5" :padded="true">
      <h3 class="mb-3 font-display text-title-m font-bold">{{ editingId ? 'แก้ไขท่าทาง' : 'เพิ่มท่าทาง' }}</h3>
      <form class="grid gap-3 sm:grid-cols-2" @submit.prevent="submit">
        <div>
          <label class="mb-1 block text-caption font-semibold text-ink-2" for="act-name">ชื่อ</label>
          <input id="act-name" v-model="form.name" class="field" placeholder="เช่น ก้มซ่อน / ยกสูง" required />
        </div>
        <div>
          <label class="mb-1 block text-caption font-semibold text-ink-2" for="act-icon">ไอคอน (bootstrap-icons)</label>
          <input id="act-icon" v-model="form.icon" class="field" placeholder="bi-arrow-down" />
        </div>
        <div class="sm:col-span-2">
          <label class="mb-1 block text-caption font-semibold text-ink-2" for="act-desc">คำอธิบาย</label>
          <textarea id="act-desc" v-model="form.description" class="field" rows="2" placeholder="เช่น ก้ม 4 จังหวะ ขึ้น 8" />
        </div>
        <p v-if="formError" class="text-caption text-danger sm:col-span-2">{{ formError }}</p>
        <div class="flex gap-2 sm:col-span-2">
          <AppButton type="submit" :loading="saving">{{ editingId ? 'บันทึก' : 'เพิ่ม' }}</AppButton>
          <AppButton variant="secondary" @click="showForm = false">ยกเลิก</AppButton>
        </div>
      </form>
    </AppCard>

    <div v-if="loading" class="grid gap-2 sm:grid-cols-2">
      <div v-for="n in 4" :key="n" class="h-16 rounded-card border border-line bg-surface skeleton-shimmer" />
    </div>

    <AppEmptyState
      v-else-if="actionList.length === 0"
      icon="bi-person-arms-up"
      title="ยังไม่มีท่าทาง"
      description="เพิ่มชุดท่าที่ใช้ในงาน เช่น ก้มซ่อน ยกสูง สะบัด"
    />

    <div v-else class="grid gap-3 sm:grid-cols-2">
      <AppCard v-for="(a, i) in actionList" :key="a.id" :padded="true">
        <div class="flex items-center gap-3">
          <div class="flex flex-col">
            <button type="button" class="text-ink-3 hover:text-brand disabled:opacity-30" :disabled="i === 0" aria-label="เลื่อนขึ้น" @click="move(i, -1)">
              <i class="bi bi-chevron-up" aria-hidden="true" />
            </button>
            <button type="button" class="text-ink-3 hover:text-brand disabled:opacity-30" :disabled="i === actionList.length - 1" aria-label="เลื่อนลง" @click="move(i, 1)">
              <i class="bi bi-chevron-down" aria-hidden="true" />
            </button>
          </div>
          <span class="grid h-8 w-8 shrink-0 place-items-center rounded-control bg-brand-tint text-brand">
            <i :class="['bi', a.icon || 'bi-person-arms-up']" aria-hidden="true" />
          </span>
          <div class="min-w-0 flex-1">
            <h3 class="truncate font-display text-title-m font-bold">{{ a.name }}</h3>
            <p class="truncate text-caption text-ink-3">{{ a.description || '—' }}</p>
          </div>
          <AppButton size="sm" variant="secondary" @click="openEdit(a)">แก้ไข</AppButton>
          <AppButton size="sm" variant="secondary" @click="remove(a)">
            <i class="bi bi-trash" aria-hidden="true" />
          </AppButton>
        </div>
      </AppCard>
    </div>
  </div>
</template>
