<script setup lang="ts">
import { computed, onMounted, reactive, ref } from 'vue'
import { useRouter } from 'vue-router'
import AppButton from '@/components/ui/AppButton.vue'
import AppCard from '@/components/ui/AppCard.vue'
import AppEmptyState from '@/components/ui/AppEmptyState.vue'
import { useEventContext } from '@/composables/eventContext'
import { SECTION_KIND, SECTION_STATUS } from '@/constants/status'
import { errorMessage } from '@/lib/format'
import * as sectionsService from '@/services/sections'
import type {
  SectionCreate,
  SectionKind,
  SectionOut,
  SectionStatus,
  SlotMode,
} from '@/types/domain'

const ctx = useEventContext()
const event = ctx?.event
const eventId = computed(() => event?.value?.id ?? null)
const router = useRouter()

function openStudio(s: SectionOut) {
  void router.push({ name: 'section-studio', params: { sectionId: s.id } })
}

const sections = ref<SectionOut[]>([])
const loading = ref(true)
const error = ref('')

const KIND_OPTIONS = (Object.keys(SECTION_KIND) as SectionKind[]).map((k) => ({
  value: k,
  label: SECTION_KIND[k].label,
}))
const STATUS_OPTIONS = (Object.keys(SECTION_STATUS) as SectionStatus[]).map((s) => s)

async function load() {
  if (!eventId.value) return
  loading.value = true
  error.value = ''
  try {
    sections.value = await sectionsService.listSections(eventId.value)
  } catch (e) {
    error.value = errorMessage(e)
  } finally {
    loading.value = false
  }
}

onMounted(load)

// ── สร้าง section ─────────────────────────────────────────────────
const showCreate = ref(false)
const saving = ref(false)
const formError = ref('')
const form = reactive<SectionCreate>({
  code: '',
  title: '',
  kind: 'grid_timeline',
  bpm: 180,
  default_beats: 16,
  slot_mode: 'single',
})

function openCreate() {
  form.code = ''
  form.title = ''
  form.kind = 'grid_timeline'
  form.bpm = 180
  form.default_beats = 16
  form.slot_mode = 'single'
  formError.value = ''
  showCreate.value = true
}

async function submitCreate() {
  if (!eventId.value) return
  if (!form.code.trim() || !form.title.trim()) {
    formError.value = 'ต้องใส่รหัสและชื่อ section'
    return
  }
  saving.value = true
  formError.value = ''
  try {
    await sectionsService.createSection(eventId.value, {
      code: form.code.trim(),
      title: form.title.trim(),
      kind: form.kind,
      bpm: form.bpm,
      default_beats: form.default_beats,
      slot_mode: form.slot_mode,
    })
    showCreate.value = false
    await load()
  } catch (e) {
    formError.value = errorMessage(e)
  } finally {
    saving.value = false
  }
}

// ── แก้ไข / จัดลำดับ / ลบ ──────────────────────────────────────────
async function setStatus(s: SectionOut, status: SectionStatus) {
  try {
    await sectionsService.updateSection(s.id, { status })
    await load()
  } catch (e) {
    error.value = errorMessage(e)
  }
}

async function move(index: number, dir: -1 | 1) {
  if (!eventId.value) return
  const target = index + dir
  if (target < 0 || target >= sections.value.length) return
  const reordered = [...sections.value]
  const [item] = reordered.splice(index, 1)
  reordered.splice(target, 0, item!)
  sections.value = reordered
  try {
    await sectionsService.reorderSections(eventId.value, reordered.map((s) => s.id))
  } catch (e) {
    error.value = errorMessage(e)
    await load()
  }
}

async function remove(s: SectionOut) {
  if (!window.confirm(`ลบ section "${s.code} · ${s.title}"?`)) return
  try {
    await sectionsService.deleteSection(s.id)
    await load()
  } catch (e) {
    error.value = errorMessage(e)
  }
}

const slotLabel = (m: SlotMode) => (m === 'dual' ? '2 มือ' : '1 ตำแหน่ง')
</script>

<template>
  <div>
    <div class="mb-5 flex items-center justify-between gap-3">
      <div class="min-w-0">
        <h2 class="text-title-l font-bold text-ink-1">ใบเพลง (Sections)</h2>
        <p class="mt-0.5 truncate text-sm text-ink-2">
          ลำดับโค้ด/เพลงของงาน — ตั้งจังหวะ (BPM/บีต) และระดับการมองเห็นราย section
        </p>
      </div>
      <AppButton @click="openCreate">
        <template #icon><i class="bi bi-plus-lg" aria-hidden="true" /></template>
        เพิ่ม section
      </AppButton>
    </div>

    <p v-if="error" class="mb-4 rounded-control border border-danger/30 bg-danger-soft px-3 py-2 text-caption text-danger">
      {{ error }}
    </p>

    <AppCard v-if="showCreate" class="mb-5" :padded="true">
      <h3 class="mb-3 font-display text-title-m font-bold">เพิ่ม section ใหม่</h3>
      <form class="grid gap-3 sm:grid-cols-2" @submit.prevent="submitCreate">
        <div>
          <label class="mb-1 block text-caption font-semibold text-ink-2" for="sec-code">รหัส</label>
          <input id="sec-code" v-model="form.code" class="field" placeholder="เช่น 01" required />
        </div>
        <div>
          <label class="mb-1 block text-caption font-semibold text-ink-2" for="sec-title">ชื่อ</label>
          <input id="sec-title" v-model="form.title" class="field" placeholder="เช่น เพลงเปิด" required />
        </div>
        <div>
          <label class="mb-1 block text-caption font-semibold text-ink-2" for="sec-kind">ประเภท</label>
          <select id="sec-kind" v-model="form.kind" class="field">
            <option v-for="k in KIND_OPTIONS" :key="k.value" :value="k.value">{{ k.label }}</option>
          </select>
        </div>
        <div>
          <label class="mb-1 block text-caption font-semibold text-ink-2" for="sec-slot">โหมดมือ</label>
          <select id="sec-slot" v-model="form.slot_mode" class="field">
            <option value="single">1 ตำแหน่ง</option>
            <option value="dual">2 มือ (ซ้าย/ขวา)</option>
          </select>
        </div>
        <div>
          <label class="mb-1 block text-caption font-semibold text-ink-2" for="sec-bpm">BPM</label>
          <input id="sec-bpm" v-model.number="form.bpm" type="number" min="40" max="240" class="field" />
        </div>
        <div>
          <label class="mb-1 block text-caption font-semibold text-ink-2" for="sec-beats">บีต/เฟรม (default)</label>
          <input id="sec-beats" v-model.number="form.default_beats" type="number" min="1" max="128" class="field" />
        </div>
        <p v-if="formError" class="text-caption text-danger sm:col-span-2">{{ formError }}</p>
        <div class="flex gap-2 sm:col-span-2">
          <AppButton type="submit" :loading="saving">เพิ่ม</AppButton>
          <AppButton variant="secondary" @click="showCreate = false">ยกเลิก</AppButton>
        </div>
      </form>
    </AppCard>

    <div v-if="loading" class="space-y-2">
      <div v-for="n in 3" :key="n" class="h-20 rounded-card border border-line bg-surface skeleton-shimmer" />
    </div>

    <AppEmptyState
      v-else-if="sections.length === 0"
      icon="bi-music-note-list"
      title="ยังไม่มี section"
      description="เพิ่มโค้ด/เพลงแรก แล้วตั้งจังหวะและลำดับ"
    />

    <div v-else class="grid gap-3">
      <AppCard v-for="(s, i) in sections" :key="s.id" :padded="true">
        <div class="flex items-center gap-3">
          <div class="flex flex-col">
            <button
              type="button"
              class="text-ink-3 hover:text-brand disabled:opacity-30"
              :disabled="i === 0"
              aria-label="เลื่อนขึ้น"
              @click="move(i, -1)"
            >
              <i class="bi bi-chevron-up" aria-hidden="true" />
            </button>
            <button
              type="button"
              class="text-ink-3 hover:text-brand disabled:opacity-30"
              :disabled="i === sections.length - 1"
              aria-label="เลื่อนลง"
              @click="move(i, 1)"
            >
              <i class="bi bi-chevron-down" aria-hidden="true" />
            </button>
          </div>
          <div class="min-w-0 flex-1">
            <div class="flex flex-wrap items-center gap-2">
              <span class="rounded bg-canvas px-1.5 py-0.5 text-caption font-bold tabular-nums">{{ s.code }}</span>
              <h3 class="truncate font-display text-title-m font-bold">{{ s.title }}</h3>
              <span class="rounded-full border border-line px-2 py-0.5 text-[11px] text-ink-2">
                {{ SECTION_KIND[s.kind].label }}
              </span>
            </div>
            <p class="mt-0.5 text-caption text-ink-3">
              {{ s.bpm }} BPM · {{ s.default_beats }} บีต/เฟรม · {{ slotLabel(s.slot_mode) }}
            </p>
          </div>
          <select
            :value="s.status"
            class="field !w-auto !py-1 text-caption"
            @change="setStatus(s, ($event.target as HTMLSelectElement).value as SectionStatus)"
          >
            <option v-for="st in STATUS_OPTIONS" :key="st" :value="st">{{ SECTION_STATUS[st].label }}</option>
          </select>
          <AppButton size="sm" @click="openStudio(s)">
            <i class="bi bi-film" aria-hidden="true" /> สตูดิโอ
          </AppButton>
          <AppButton size="sm" variant="secondary" @click="remove(s)">
            <i class="bi bi-trash" aria-hidden="true" />
          </AppButton>
        </div>
      </AppCard>
    </div>
  </div>
</template>
