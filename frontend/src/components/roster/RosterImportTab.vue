<script setup lang="ts">
/**
 * 📥 Tab 3: นำเข้าไฟล์รายชื่อ (CSV / XLSX) เข้าที่นั่งแสตนของงานปัจจุบัน
 */
import { ref, watch } from 'vue'
import AppCard from '@/components/ui/AppCard.vue'
import AppEmptyState from '@/components/ui/AppEmptyState.vue'
import { errorMessage } from '@/lib/format'
import * as rostersService from '@/services/rosters'
import type { StandOut } from '@/types/domain'

const props = defineProps<{
  eventId: number
  stands: StandOut[]
  canEdit: boolean
}>()

const emit = defineEmits<{
  imported: []
}>()

const importStandId = ref<number | null>(null)
const fileInput = ref<HTMLInputElement | null>(null)
const importing = ref(false)
const error = ref('')
const message = ref('')
const importResult = ref<{ inserted: number; errors: string[]; total: number } | null>(null)

watch(
  () => props.stands,
  (list) => {
    if (list.length === 0) {
      importStandId.value = null
      return
    }
    if (!importStandId.value || !list.some((s) => s.id === importStandId.value)) {
      importStandId.value = list[0]!.id
    }
  },
  { immediate: true },
)

async function onFileChange(domEvent: Event): Promise<void> {
  const input = domEvent.target as HTMLInputElement
  const file = input.files?.[0] ?? null
  importResult.value = null
  error.value = ''
  message.value = ''
  if (!file || !importStandId.value || !props.canEdit) return
  importing.value = true
  try {
    const res = await rostersService.importRoster(props.eventId, importStandId.value, file)
    importResult.value = res
    message.value = `นำเข้ารายชื่อแล้ว ${res.inserted}/${res.total} แถว`
    emit('imported')
  } catch (e) {
    error.value = errorMessage(e)
  } finally {
    importing.value = false
    if (fileInput.value) fileInput.value.value = ''
  }
}
</script>

<template>
  <div class="space-y-4">
    <p v-if="error" class="rounded-control border border-danger/30 bg-danger-soft px-3 py-2 text-caption text-danger">
      {{ error }}
    </p>
    <p v-if="message" class="rounded-control border border-ok-line bg-ok-soft px-3 py-2 text-caption font-semibold text-ok-strong">
      {{ message }}
    </p>

    <AppEmptyState
      v-if="stands.length === 0"
      icon="bi-grid-3x3-gap"
      title="ยังไม่มีแสตนในงานนี้"
      description="สร้างแสตนที่เมนูตั้งค่าแสตนก่อน จึงจะนำเข้ารายชื่อได้"
    />

    <AppCard v-else :padded="true">
      <h3 class="font-display text-title-m font-bold">นำเข้าไฟล์ CSV / XLSX</h3>
      <p class="mt-1 text-caption text-ink-2">
        ไฟล์ต้องมีคอลัมน์ <code class="font-mono">row</code>, <code class="font-mono">col</code>,
        <code class="font-mono">student_code</code>, <code class="font-mono">student_name</code>
        (row/col เป็นเลข 1-based ตามป้ายแสตน)
      </p>

      <div class="mt-4 grid gap-3 sm:grid-cols-2">
        <label class="block">
          <span class="mb-1 block text-caption font-semibold text-ink-2">แสตนปลายทาง</span>
          <select v-model.number="importStandId" class="field" :disabled="!canEdit">
            <option v-for="s in stands" :key="s.id" :value="s.id">{{ s.name }}</option>
          </select>
        </label>

        <label class="block">
          <span class="mb-1 block text-caption font-semibold text-ink-2">เลือกไฟล์ (.csv / .xlsx)</span>
          <input
            ref="fileInput"
            type="file"
            accept=".csv,.xlsx,text/csv"
            class="block w-full rounded-control border border-line bg-surface px-3 py-2 text-sm file:mr-3 file:rounded-md file:border-0 file:bg-brand-tint file:px-3 file:py-1.5 file:text-brand disabled:cursor-not-allowed disabled:bg-canvas disabled:text-ink-3"
            :disabled="!canEdit || importing"
            @change="onFileChange"
          />
        </label>
      </div>

      <p v-if="!canEdit" class="mt-2 text-caption text-ink-3">บัญชีนี้มีสิทธิ์ดูอย่างเดียว — ไม่สามารถนำเข้าไฟล์ได้</p>
      <p v-if="importing" class="mt-2 text-caption text-ink-2">กำลังนำเข้าข้อมูล…</p>

      <div v-if="importResult" class="mt-4 rounded-control bg-canvas p-3 text-caption">
        <div class="font-semibold text-ink-1">
          นำเข้าสำเร็จ {{ importResult.inserted }} / {{ importResult.total }} แถว
        </div>
        <ul v-if="importResult.errors.length" class="mt-1.5 list-inside list-disc space-y-0.5 text-danger">
          <li v-for="(err, i) in importResult.errors.slice(0, 10)" :key="i">{{ err }}</li>
          <li v-if="importResult.errors.length > 10">… และอีก {{ importResult.errors.length - 10 }} แถว</li>
        </ul>
      </div>
    </AppCard>
  </div>
</template>
