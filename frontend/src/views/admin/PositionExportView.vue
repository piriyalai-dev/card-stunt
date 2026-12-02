<script setup lang="ts">
/**
 * 📗 Export ตำแหน่ง/ฝ่าย — ฟอร์มเลือกคอลัมน์ (ยึด Classroom Management)
 *
 * - เลือกงาน + ระดับชั้น + คอลัมน์ → POST /events/{id}/positions/export
 * - ไฟล์ Excel: ชีต `สรุป` + 1 ชีตต่อห้อง · มีคอลัมน์ `ขึ้นนั่ง (เลขที่นั่ง)`
 */
import { computed, onMounted, ref } from 'vue'
import { useRoute } from 'vue-router'
import AppButton from '@/components/ui/AppButton.vue'
import AppEmptyState from '@/components/ui/AppEmptyState.vue'
import { listEvents } from '@/services/events'
import { listLevels } from '@/services/pirivoiceUsers'
import { exportPositionsXlsx, listPositions } from '@/services/positions'
import { saveBlob } from '@/services/exports'
import {
  buildPositionExportCategories,
  DEFAULT_EXPORT_FIELD_IDS,
  type ExportCategory,
  type ExportField,
} from '@/constants/positionExportFields'
import { errorMessage } from '@/lib/format'
import type { EventOut, PositionOut } from '@/types/domain'

const route = useRoute()

const events = ref<EventOut[]>([])
const selectedEventId = ref<number | null>(null)
const levels = ref<string[]>([])
const selectedLevel = ref<string | null>(null)
const positions = ref<PositionOut[]>([])
const selectedFields = ref<string[]>([...DEFAULT_EXPORT_FIELD_IDS])
const loading = ref(false)
const exporting = ref(false)
const error = ref('')
const actionError = ref('')
const message = ref('')

const categories = computed<ExportCategory[]>(() =>
  buildPositionExportCategories(positions.value),
)
const fieldLabels = computed(() => {
  const map = new Map<string, string>()
  for (const category of categories.value) {
    for (const field of category.fields) map.set(field.id, field.label)
  }
  return map
})

function isSelected(field: ExportField): boolean {
  return selectedFields.value.includes(field.id)
}

function toggleField(field: ExportField): void {
  selectedFields.value = isSelected(field)
    ? selectedFields.value.filter((id) => id !== field.id)
    : [...selectedFields.value, field.id]
}

function removeField(id: string): void {
  selectedFields.value = selectedFields.value.filter((f) => f !== id)
}

function moveField(index: number, delta: number): void {
  const next = [...selectedFields.value]
  const target = index + delta
  if (target < 0 || target >= next.length) return
  const a = next[index]
  const b = next[target]
  if (a === undefined || b === undefined) return
  next[index] = b
  next[target] = a
  selectedFields.value = next
}

function clearAll(): void {
  selectedFields.value = []
}

function defaultEvent(): EventOut | null {
  return events.value.find((e) => e.status === 'active') ?? events.value[0] ?? null
}

function localDateStamp(): string {
  const now = new Date()
  return `${now.getFullYear()}${String(now.getMonth() + 1).padStart(2, '0')}${String(now.getDate()).padStart(2, '0')}`
}

async function load(): Promise<void> {
  loading.value = true
  error.value = ''
  try {
    // แยกผลรายตัว — API ตัวเดียวล่มไม่ควรทำให้ทั้งหน้าเหมือน "ไม่มีข้อมูล"
    const [evsR, lvlsR, posR] = await Promise.allSettled([
      listEvents(),
      listLevels(),
      listPositions(),
    ])
    if (evsR.status === 'fulfilled') events.value = evsR.value
    if (posR.status === 'fulfilled') positions.value = posR.value

    if (posR.status === 'fulfilled') {
      // ค่าเริ่มต้น: เพิ่มคอลัมน์ "สำรอง" ให้ด้วย (ตำแหน่งพิเศษที่ผู้ใช้เน้น)
      const reserve = positions.value.find((p) => p.system_key === 'reserve')
      if (reserve) {
        const reserveField = `pos:${reserve.id}`
        if (!selectedFields.value.includes(reserveField)) {
          selectedFields.value = [...selectedFields.value, reserveField]
        }
      }
    }

    if (lvlsR.status === 'fulfilled') {
      levels.value = lvlsR.value
      const qEvent = typeof route.query.event === 'string' ? Number(route.query.event) : NaN
      const qLevel = typeof route.query.level === 'string' ? route.query.level : ''
      selectedEventId.value =
        (Number.isFinite(qEvent) && events.value.some((e) => e.id === qEvent) ? qEvent : null) ??
        defaultEvent()?.id ??
        null
      selectedLevel.value =
        (qLevel && levels.value.includes(qLevel) ? qLevel : null) ?? levels.value[0] ?? null
    } else {
      error.value = errorMessage(lvlsR.reason)
    }

    if (evsR.status === 'rejected' && !error.value) error.value = errorMessage(evsR.reason)
    if (posR.status === 'rejected' && !error.value) error.value = errorMessage(posR.reason)
  } finally {
    loading.value = false
  }
}

async function handleExport(): Promise<void> {
  if (!selectedEventId.value || !selectedLevel.value) {
    actionError.value = 'กรุณาเลือกงานและระดับชั้น'
    return
  }
  if (selectedFields.value.length === 0) {
    actionError.value = 'กรุณาเลือกอย่างน้อย 1 คอลัมน์'
    return
  }
  exporting.value = true
  actionError.value = ''
  message.value = ''
  try {
    const blob = await exportPositionsXlsx(
      selectedEventId.value,
      selectedLevel.value,
      selectedFields.value,
    )
    const event = events.value.find((e) => e.id === selectedEventId.value)
    const safeEvent = (event?.slug || `event-${selectedEventId.value}`).replace(/[/\\:*?"<>|]/g, '-')
    const safeLevel = selectedLevel.value.replace(/[/\\:*?"<>|]/g, '-')
    saveBlob(blob, `positions-${safeEvent}-${safeLevel}-${localDateStamp()}.xlsx`)
    message.value = 'สร้างไฟล์ Excel แล้ว'
  } catch (e) {
    actionError.value = errorMessage(e)
  } finally {
    exporting.value = false
  }
}

onMounted(load)
</script>

<template>
  <div class="mx-auto w-full max-w-5xl">
    <header class="mb-4 flex flex-wrap items-start justify-between gap-3">
      <div>
        <h1 class="font-display text-title-l font-bold text-ink-1">Export ตำแหน่ง/ฝ่าย</h1>
        <p class="mt-0.5 text-caption text-ink-2">
          เลือกงาน + ระดับชั้น + คอลัมน์ แล้วสร้าง Excel (ชีตสรุป + ชีตต่อห้อง)
        </p>
      </div>
      <AppButton variant="primary" :loading="exporting" :disabled="loading" @click="handleExport">
        <template #icon><i class="bi bi-file-earmark-excel-fill" aria-hidden="true" /></template>
        สร้างไฟล์ Excel
      </AppButton>
    </header>

    <div v-if="error" class="mb-3 flex items-center justify-between gap-3 rounded-control bg-danger-soft px-3 py-2 text-sm text-danger">
      <span>{{ error }}</span>
      <button
        type="button"
        class="shrink-0 rounded-control border border-danger px-2 py-1 text-caption font-semibold"
        @click="load"
      >
        ลองใหม่
      </button>
    </div>
    <p v-if="actionError" class="mb-3 rounded-control bg-danger-soft px-3 py-2 text-sm text-danger">{{ actionError }}</p>
    <p v-if="message" class="mb-3 rounded-control border border-ok-line bg-ok-soft px-3 py-2 text-sm font-semibold text-ok-strong">{{ message }}</p>

    <div v-if="loading" class="py-12 text-center text-ink-3">กำลังโหลด…</div>
    <template v-else>
      <div class="mb-4 grid gap-3 sm:grid-cols-2">
        <label class="block">
          <span class="text-caption font-semibold text-ink-2">งาน</span>
          <select v-model="selectedEventId" class="mt-1 h-11 w-full rounded-control border border-line bg-surface px-3 text-body">
            <option v-for="e in events" :key="e.id" :value="e.id">{{ e.name }}</option>
          </select>
        </label>
        <label class="block">
          <span class="text-caption font-semibold text-ink-2">ระดับชั้น</span>
          <select v-model="selectedLevel" class="mt-1 h-11 w-full rounded-control border border-line bg-surface px-3 text-body">
            <option v-for="lvl in levels" :key="lvl" :value="lvl">{{ lvl }}</option>
          </select>
        </label>
      </div>

      <div v-if="!error && levels.length === 0">
        <AppEmptyState icon="bi-cloud-slash" title="ยังไม่มีข้อมูลระดับชั้น" description="PIRIvoice ไม่พร้อมหรือยังไม่มีนักเรียน active ในปีนี้" />
      </div>
      <div v-else class="grid items-start gap-4 xl:grid-cols-12">
        <!-- categories -->
        <div class="space-y-4 xl:col-span-7">
          <section v-for="cat in categories" :key="cat.id" class="overflow-hidden rounded-card border border-line bg-surface">
            <div class="flex items-center gap-2.5 border-b border-line bg-canvas px-4 py-3">
              <span class="flex h-8 w-8 items-center justify-center rounded-control bg-surface ring-1 ring-line">
                <i :class="[cat.icon, 'text-base text-brand']" aria-hidden="true" />
              </span>
              <h3 class="font-semibold text-ink-1">{{ cat.name }}</h3>
            </div>
            <div class="flex flex-wrap gap-2 p-4">
              <button
                v-for="field in cat.fields"
                :key="field.id"
                type="button"
                class="flex min-h-11 items-center gap-2 rounded-control border px-3 py-2 text-sm font-semibold transition-colors"
                :class="isSelected(field)
                  ? 'border-brand bg-brand-tint text-brand'
                  : 'border-line text-ink-3 hover:border-brand hover:bg-canvas'"
                @click="toggleField(field)"
              >
                <i :class="isSelected(field) ? 'bi bi-check-circle-fill' : 'bi bi-circle'" aria-hidden="true" />
                {{ field.label }}
              </button>
            </div>
          </section>
        </div>

        <!-- selected columns -->
        <aside class="xl:col-span-5">
          <div class="rounded-card border border-line bg-surface">
            <div class="flex items-center justify-between gap-2 border-b border-line px-4 py-3">
              <div>
                <h3 class="font-semibold text-ink-1">คอลัมน์ที่เลือก</h3>
                <p class="text-caption text-ink-3">{{ selectedFields.length }} คอลัมน์</p>
              </div>
              <button
                type="button"
                class="text-caption font-semibold text-danger disabled:opacity-40"
                :disabled="selectedFields.length === 0"
                @click="clearAll"
              >
                ล้างทั้งหมด
              </button>
            </div>
            <div v-if="selectedFields.length === 0" class="px-4 py-8 text-center text-caption text-ink-3">
              ยังไม่ได้เลือกคอลัมน์
            </div>
            <ol v-else class="divide-y divide-line">
              <li
                v-for="(id, index) in selectedFields"
                :key="id"
                class="flex items-center gap-2 px-3 py-2"
              >
                <span class="w-5 text-center text-caption text-ink-3">{{ index + 1 }}</span>
                <span class="min-w-0 flex-1 truncate text-sm font-semibold text-ink-1">
                  {{ fieldLabels.get(id) ?? id }}
                </span>
                <button
                  type="button"
                  class="flex h-8 w-8 items-center justify-center rounded-control text-ink-3 hover:bg-canvas disabled:opacity-30"
                  :disabled="index === 0"
                  aria-label="เลื่อนขึ้น"
                  @click="moveField(index, -1)"
                >
                  <i class="bi bi-arrow-up" aria-hidden="true" />
                </button>
                <button
                  type="button"
                  class="flex h-8 w-8 items-center justify-center rounded-control text-ink-3 hover:bg-canvas disabled:opacity-30"
                  :disabled="index === selectedFields.length - 1"
                  aria-label="เลื่อนลง"
                  @click="moveField(index, 1)"
                >
                  <i class="bi bi-arrow-down" aria-hidden="true" />
                </button>
                <button
                  type="button"
                  class="flex h-8 w-8 items-center justify-center rounded-control text-danger hover:bg-danger-soft"
                  aria-label="ลบคอลัมน์"
                  @click="removeField(id)"
                >
                  <i class="bi bi-x-lg" aria-hidden="true" />
                </button>
              </li>
            </ol>
          </div>
          <p class="mt-2 text-caption text-ink-3">
            ไฟล์จะมีชีต <b>สรุป</b> (จำนวนต่อตำแหน่ง/ขึ้นนั่ง) + 1 ชีตต่อห้องของระดับที่เลือก
          </p>
        </aside>
      </div>
    </template>
  </div>
</template>
