<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { createMetronome } from '@/lib/metronome'
import { errorMessage } from '@/lib/format'
import * as sectionsService from '@/services/sections'
import * as timelineService from '@/services/timeline'
import * as liveService from '@/services/live'
import { useEventContext } from '@/composables/eventContext'
import type { Frame, SectionOut } from '@/types/domain'

/**
 * 🎤 Conductor Mode — หน้าจอคนคุมหน้าแสตน (ตัวหนังสือใหญ่ อ่านกลางแจ้ง)
 * เลือก section → กดเฟรมก่อน/ถัดไป · ดู NOW/NEXT + คำร้อง/บีต · เมโทรนอม
 */
const ctx = useEventContext()
const event = ctx?.event
const eventId = computed(() => event?.value?.id ?? null)

const sections = ref<SectionOut[]>([])
const sectionId = ref<number | null>(null)
const frames = ref<Frame[]>([])
const index = ref(0)
const error = ref('')
const loading = ref(true)
const metroOn = ref(false)
const metronome = createMetronome()
const broadcasting = ref(false)

async function publish() {
  if (!eventId.value || !sectionId.value) return
  try {
    await liveService.setCheeringLive(eventId.value, {
      section_id: sectionId.value, frame_index: index.value, is_active: true,
    })
  } catch (e) {
    error.value = errorMessage(e)
  }
}

function toggleBroadcast() {
  broadcasting.value = !broadcasting.value
  if (broadcasting.value) {
    void publish()
  } else if (eventId.value && sectionId.value) {
    void liveService.setCheeringLive(eventId.value, {
      section_id: sectionId.value, frame_index: index.value, is_active: false,
    })
  }
}

const active = computed(() => sections.value.find((s) => s.id === sectionId.value) ?? null)
const current = computed<Frame | null>(() => frames.value[index.value] ?? null)
const next = computed<Frame | null>(() => frames.value[index.value + 1] ?? null)

async function loadSections() {
  if (!eventId.value) return
  loading.value = true
  try {
    sections.value = await sectionsService.listSections(eventId.value)
    if (sections.value.length && sectionId.value === null) sectionId.value = sections.value[0]!.id
  } catch (e) {
    error.value = errorMessage(e)
  } finally {
    loading.value = false
  }
}

async function loadFrames() {
  if (!sectionId.value) return
  try {
    frames.value = await timelineService.listFrames(sectionId.value)
    index.value = 0
  } catch (e) {
    error.value = errorMessage(e)
  }
}

onMounted(async () => {
  await loadSections()
  await loadFrames()
})
watch(sectionId, () => {
  void loadFrames().then(() => {
    if (broadcasting.value) void publish()
  })
})

function step(delta: number) {
  index.value = Math.max(0, Math.min(frames.value.length - 1, index.value + delta))
  if (broadcasting.value) void publish()
}

function toggleMetronome() {
  if (!active.value) return
  if (metroOn.value) {
    metronome.stop()
    metroOn.value = false
  } else {
    metronome.start(active.value.bpm, 4)
    metroOn.value = true
  }
}

onBeforeUnmount(() => metronome.stop())
</script>

<template>
  <div class="mx-auto w-full max-w-2xl px-4 py-4">
    <p v-if="error" class="mb-3 rounded-control border border-danger/30 bg-danger-soft px-3 py-2 text-caption text-danger">{{ error }}</p>

    <div class="mb-3 flex items-center gap-2">
      <select v-model.number="sectionId" class="h-11 flex-1 rounded-control border border-line bg-surface px-2 text-sm">
        <option v-for="s in sections" :key="s.id" :value="s.id">{{ s.code }} · {{ s.title }}</option>
      </select>
      <button
        type="button"
        class="h-11 rounded-control border px-3 text-sm font-semibold"
        :class="metroOn ? 'border-brand text-brand' : 'border-line text-ink-2'"
        @click="toggleMetronome"
      >
        <i class="bi bi-music-note-beamed" aria-hidden="true" /> เมโทรนอม
      </button>
      <button
        type="button"
        class="h-11 rounded-control px-3 text-sm font-bold"
        :class="broadcasting ? 'bg-brand text-white' : 'border border-line text-ink-2'"
        @click="toggleBroadcast"
      >
        <i class="bi bi-broadcast" aria-hidden="true" /> {{ broadcasting ? 'ออกอากาศอยู่' : 'ออกอากาศ' }}
      </button>
    </div>

    <div v-if="loading" class="text-ink-3">กำลังโหลด…</div>
    <div v-else-if="!active" class="text-ink-3">ยังไม่มี section</div>

    <template v-else>
      <div class="rounded-card border-2 border-brand bg-brand-tint/30 p-4">
        <div class="text-caption font-bold uppercase tracking-wide text-brand">NOW</div>
        <div class="mt-1 text-[2.5rem] font-extrabold leading-tight text-ink-1">
          {{ current?.name || current?.code || (frames.length ? `เฟรม ${index + 1}` : '—') }}
        </div>
        <div v-if="current?.cue" class="mt-1 text-title-l font-bold text-ink-1">{{ current.cue }}</div>
        <div v-if="current?.lyric_highlight" class="mt-2 text-title-m text-ink-2">ไฮไลต์: {{ current.lyric_highlight }}</div>
        <div class="mt-2 text-caption text-ink-3">
          {{ index + 1 }}/{{ frames.length }} · {{ current?.beats ?? active.default_beats }} บีต · {{ active.bpm }} BPM
        </div>
      </div>

      <div class="mt-3 rounded-card border border-dashed border-line p-3">
        <div class="text-[11px] font-bold uppercase tracking-wide text-ink-3">NEXT</div>
        <div class="mt-1 text-title-l font-bold text-ink-2">
          {{ next ? (next.name || next.code || `เฟรม ${index + 2}`) : '— จบโค้ด —' }}
        </div>
        <div v-if="next?.cue" class="text-sm text-ink-3">{{ next.cue }}</div>
      </div>

      <div class="mt-4 flex items-center gap-2">
        <button type="button" class="h-14 flex-1 rounded-control border border-line text-title-m font-bold" @click="step(-1)">
          ← ก่อนหน้า
        </button>
        <button type="button" class="h-14 flex-1 rounded-control bg-brand text-title-m font-bold text-white" @click="step(1)">
          ถัดไป →
        </button>
      </div>
    </template>
  </div>
</template>
