<script setup lang="ts">
/**
 * 🎬 Cheering Practice — ศูนย์ฝึกซ้อมเฉพาะที่นั่ง (Phase 3)
 *
 * - แสดงใบเพลง (sections) + รายการอุปกรณ์ของที่นั่งตัวเอง
 * - Practice Player: NOW/NEXT, ปรับความเร็ว, A-B loop, เมโทรนอม (WebAudio), สั่นเตือน, แถบเพื่อนซ้าย/ขวา
 * - section kind=choreography: โชว์สคริปต์ท่า/คำร้อง (กริดอุปกรณ์อาจว่าง)
 */
import { computed, onBeforeUnmount, ref, watch } from 'vue'
import { createMetronome } from '@/lib/metronome'
import type { CheeringLiveState } from '@/types/domain'
import type { MyCueFrame, MyCueProp, MyCueSection, MyCues } from '@/types/public'

const props = defineProps<{
  cues: MyCues
  offline?: boolean
  savedAt?: number | null
  live?: CheeringLiveState | null
}>()
defineEmits<{ back: [] }>()

const activeId = ref<number | null>(null)
const active = computed<MyCueSection | null>(
  () => props.cues.sections.find((s) => s.id === activeId.value) ?? null,
)

// แผนที่ prop (รวมทุก section) สำหรับแปลง id → ชื่อ/สี
const propMap = computed<Record<number, MyCueProp>>(() => {
  const m: Record<number, MyCueProp> = {}
  for (const s of props.cues.sections) for (const p of s.props_used) m[p.id] = p
  return m
})

// เช็กลิสต์อุปกรณ์ประจำที่นั่ง (aggregate ทั้งงาน)
const checklist = computed<MyCueProp[]>(() => Object.values(propMap.value))

// ── player state ───────────────────────────────────────────────────
const index = ref(0)
const elapsed = ref(0)
const playing = ref(false)
const speed = ref(1)
const loopA = ref<number | null>(null)
const loopB = ref<number | null>(null)
const metroOn = ref(false)
const vibrateOn = ref(false)
const metronome = createMetronome()
let timer: number | null = null

const frames = computed<MyCueFrame[]>(() => active.value?.frames ?? [])
const current = computed<MyCueFrame | null>(() => frames.value[index.value] ?? null)
const next = computed<MyCueFrame | null>(() => frames.value[index.value + 1] ?? null)

function propOf(id: number | null | undefined): MyCueProp | null {
  return id == null ? null : (propMap.value[id] ?? null)
}

function isDual(f: MyCueFrame): boolean {
  return !('prop' in f) || f.prop === undefined
}

function openSection(s: MyCueSection) {
  stop()
  activeId.value = s.id
  index.value = 0
  elapsed.value = 0
  loopA.value = null
  loopB.value = null
}

function stop() {
  playing.value = false
  if (timer) window.clearInterval(timer)
  timer = null
}

function bump() {
  if (vibrateOn.value && typeof navigator !== 'undefined' && navigator.vibrate) {
    navigator.vibrate(40)
  }
}

function tick() {
  const f = current.value
  if (!f) {
    stop()
    return
  }
  elapsed.value += 100 * speed.value
  if (elapsed.value >= f.duration_ms) {
    elapsed.value = 0
    if (loopA.value !== null && loopB.value !== null && index.value >= loopB.value) {
      index.value = loopA.value
    } else if (index.value < frames.value.length - 1) {
      index.value += 1
    } else {
      index.value = 0
      stop()
      return
    }
    bump()
  }
}

function togglePlay() {
  if (playing.value) {
    stop()
    return
  }
  if (!frames.value.length) return
  playing.value = true
  timer = window.setInterval(tick, 100)
}

function goTo(i: number) {
  stop()
  index.value = Math.max(0, Math.min(frames.value.length - 1, i))
  elapsed.value = 0
  bump()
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

function setA() {
  loopA.value = index.value
}
function setB() {
  loopB.value = index.value
}
function clearLoop() {
  loopA.value = null
  loopB.value = null
}

watch(activeId, () => {
  stop()
  if (metroOn.value) {
    metronome.stop()
    metroOn.value = false
  }
})

// 🎤 live: สตาฟสั่งไป section/frame ไหน → กระโดดตามทันที
watch(
  () => props.live,
  (live) => {
    if (!live || !live.is_active || live.section_id == null) return
    const target = props.cues.sections.find((s) => s.id === live.section_id)
    if (!target) return
    if (activeId.value !== target.id) {
      openSection(target)
    }
    goTo(live.frame_index)
  },
)

onBeforeUnmount(() => {
  stop()
  metronome.stop()
})
</script>

<template>
  <div class="mx-auto w-full max-w-2xl px-4 py-5">
    <div v-if="offline" class="mb-3 rounded-control bg-warn-soft px-3 py-2 text-caption font-semibold text-warn">
      กำลังใช้ข้อมูลออฟไลน์ — ข้อมูลอาจไม่ใช่เวอร์ชันล่าสุด
    </div>

    <!-- seat card -->
    <div class="flex items-center gap-3 rounded-card border border-line bg-surface p-4">
      <div class="grid h-12 w-12 shrink-0 place-items-center rounded-control bg-brand-tint font-display text-title-m font-bold text-brand">
        {{ cues.row_label }}{{ cues.seat_label }}
      </div>
      <div class="min-w-0 flex-1">
        <h1 class="truncate font-display text-title-m font-bold text-ink-1">{{ cues.name }}</h1>
        <p class="truncate text-caption text-ink-2">
          ที่นั่ง {{ cues.row_label }}{{ cues.seat_label }}
          <span v-if="cues.student?.student_name"> · {{ cues.student.student_name }}</span>
        </p>
      </div>
      <button type="button" class="h-11 shrink-0 rounded-control border border-line px-3 text-xs font-semibold text-ink-2" @click="$emit('back')">
        งานอื่น
      </button>
    </div>

    <!-- prop checklist -->
    <div v-if="checklist.length" class="mt-3 rounded-card border border-line bg-surface p-3">
      <div class="mb-2 text-caption font-semibold text-ink-2">อุปกรณ์ประจำที่นั่งนี้</div>
      <div class="flex flex-wrap gap-2">
        <span
          v-for="p in checklist"
          :key="p.id"
          class="flex items-center gap-1.5 rounded-full border border-line px-2.5 py-1 text-caption text-ink-1"
        >
          <span class="h-3.5 w-3.5 rounded-full border border-line" :style="p.color_hex ? { backgroundColor: p.color_hex } : {}" />
          {{ p.name }}
        </span>
      </div>
    </div>

    <!-- section list -->
    <div v-if="!active" class="mt-4 space-y-2">
      <p v-if="cues.sections.length === 0" class="rounded-card border border-line bg-surface p-4 text-center text-caption text-ink-2">
        ยังไม่มีโค้ดที่เผยแพร่ให้ซ้อม — รอครูเผยแพร่ section
      </p>
      <button
        v-for="s in cues.sections"
        :key="s.id"
        type="button"
        class="flex w-full items-center gap-3 rounded-card border border-line bg-surface p-4 text-left hover:border-brand"
        @click="openSection(s)"
      >
        <span class="grid h-9 w-9 shrink-0 place-items-center rounded-control bg-canvas text-caption font-bold">{{ s.code }}</span>
        <span class="min-w-0 flex-1">
          <span class="block truncate font-semibold text-ink-1">{{ s.title }}</span>
          <span class="block text-caption text-ink-2">
            {{ s.kind === 'choreography' ? 'สคริปต์ท่า' : s.kind === 'transition' ? 'พัก/เปลี่ยนอุปกรณ์' : 'มีผัง' }}
            · {{ s.frames.length }} เฟรม · {{ s.bpm }} BPM
          </span>
        </span>
        <i class="bi bi-chevron-right shrink-0 text-ink-3" aria-hidden="true" />
      </button>
    </div>

    <!-- practice player -->
    <div v-else class="mt-4">
      <button type="button" class="mb-2 flex items-center gap-1 text-sm text-ink-2" @click="activeId = null">
        <i class="bi bi-arrow-left" aria-hidden="true" /> กลับไปเลือกโค้ด
      </button>

      <div class="rounded-card border border-line bg-surface p-4">
        <div class="mb-3 flex items-center justify-between text-caption text-ink-2">
          <span class="font-semibold text-ink-1">{{ active.code }} · {{ active.title }}</span>
          <span class="tabular-nums">{{ index + 1 }}/{{ frames.length }}</span>
        </div>

        <div class="grid grid-cols-2 gap-3">
          <!-- NOW -->
          <div class="rounded-control border-2 border-brand bg-brand-tint/40 p-3">
            <div class="text-[11px] font-bold uppercase tracking-wide text-brand">ตอนนี้ (NOW)</div>
            <div class="mt-2 flex items-center gap-2">
              <template v-if="current && !isDual(current)">
                <span class="h-8 w-8 rounded-full border border-line" :style="propOf(current.prop)?.color_hex ? { backgroundColor: propOf(current.prop)?.color_hex ?? undefined } : {}" />
                <span class="text-sm font-semibold">{{ propOf(current.prop)?.name || 'ว่าง' }}</span>
              </template>
              <template v-else-if="current">
                <div class="flex flex-1 items-center gap-1.5">
                  <span class="h-6 w-6 rounded-full border border-line" :style="propOf(current.prop_student_left)?.color_hex ? { backgroundColor: propOf(current.prop_student_left)?.color_hex ?? undefined } : {}" />
                  <span class="text-[11px]">ซ้าย</span>
                </div>
                <div class="flex flex-1 items-center gap-1.5">
                  <span class="h-6 w-6 rounded-full border border-line" :style="propOf(current.prop_student_right)?.color_hex ? { backgroundColor: propOf(current.prop_student_right)?.color_hex ?? undefined } : {}" />
                  <span class="text-[11px]">ขวา</span>
                </div>
              </template>
            </div>
            <p v-if="current?.actions.length" class="mt-2 text-title-m font-bold text-ink-1">{{ current.actions.join(' · ') }}</p>
            <p v-if="current?.lyrics.length" class="mt-1 text-sm text-ink-2">{{ current.lyrics.join(' ') }}</p>
          </div>

          <!-- NEXT -->
          <div class="rounded-control border border-dashed border-line p-3">
            <div class="text-[11px] font-bold uppercase tracking-wide text-ink-3">ต่อไป (NEXT)</div>
            <div class="mt-2 flex items-center gap-2">
              <template v-if="next && !isDual(next)">
                <span class="h-8 w-8 rounded-full border border-line" :style="propOf(next.prop)?.color_hex ? { backgroundColor: propOf(next.prop)?.color_hex ?? undefined } : {}" />
                <span class="text-sm text-ink-2">{{ propOf(next.prop)?.name || 'ว่าง' }}</span>
              </template>
              <template v-else-if="next">
                <div class="flex flex-1 items-center gap-1.5">
                  <span class="h-6 w-6 rounded-full border border-line" :style="propOf(next.prop_student_left)?.color_hex ? { backgroundColor: propOf(next.prop_student_left)?.color_hex ?? undefined } : {}" />
                  <span class="text-[11px]">ซ้าย</span>
                </div>
                <div class="flex flex-1 items-center gap-1.5">
                  <span class="h-6 w-6 rounded-full border border-line" :style="propOf(next.prop_student_right)?.color_hex ? { backgroundColor: propOf(next.prop_student_right)?.color_hex ?? undefined } : {}" />
                  <span class="text-[11px]">ขวา</span>
                </div>
              </template>
              <span v-else class="text-caption text-ink-3">— จบโค้ด —</span>
            </div>
            <p v-if="next?.actions.length" class="mt-2 text-sm text-ink-2">{{ next.actions.join(' · ') }}</p>
          </div>
        </div>

        <!-- neighbor strip -->
        <div class="mt-3 flex items-center gap-2 text-caption text-ink-3">
          <span>เพื่อนข้าง:</span>
          <span class="flex items-center gap-1">
            <span class="h-3 w-3 rounded-full border border-line" :style="propOf(current?.neighbor_left)?.color_hex ? { backgroundColor: propOf(current?.neighbor_left)?.color_hex ?? undefined } : {}" />
            ซ้าย
          </span>
          <span class="flex items-center gap-1">
            <span class="h-3 w-3 rounded-full border border-line" :style="propOf(current?.neighbor_right)?.color_hex ? { backgroundColor: propOf(current?.neighbor_right)?.color_hex ?? undefined } : {}" />
            ขวา
          </span>
        </div>
      </div>

      <!-- controls -->
      <div class="mt-3 flex flex-wrap items-center gap-2">
        <button type="button" class="h-11 w-11 rounded-control border border-line" aria-label="ก่อนหน้า" @click="goTo(index - 1)">
          <i class="bi bi-skip-backward" aria-hidden="true" />
        </button>
        <button type="button" class="h-11 flex-1 rounded-control bg-brand px-4 font-bold text-white" @click="togglePlay">
          {{ playing ? 'หยุด' : 'เล่น' }}
        </button>
        <button type="button" class="h-11 w-11 rounded-control border border-line" aria-label="ถัดไป" @click="goTo(index + 1)">
          <i class="bi bi-skip-forward" aria-hidden="true" />
        </button>
        <select v-model.number="speed" class="h-11 rounded-control border border-line px-2 text-sm">
          <option :value="0.5">0.5x</option>
          <option :value="0.75">0.75x</option>
          <option :value="1">1x</option>
          <option :value="1.15">1.15x</option>
        </select>
      </div>
      <div class="mt-2 flex flex-wrap items-center gap-2 text-caption">
        <button type="button" class="h-9 rounded-control border px-3" :class="loopA !== null ? 'border-brand text-brand' : 'border-line text-ink-2'" @click="setA">A{{ loopA !== null ? `=${loopA + 1}` : '' }}</button>
        <button type="button" class="h-9 rounded-control border px-3" :class="loopB !== null ? 'border-brand text-brand' : 'border-line text-ink-2'" @click="setB">B{{ loopB !== null ? `=${loopB + 1}` : '' }}</button>
        <button type="button" class="h-9 rounded-control border px-3" @click="clearLoop">ล้าง loop</button>
        <button type="button" class="h-9 rounded-control border px-3" :class="metroOn ? 'border-brand text-brand' : 'border-line text-ink-2'" @click="toggleMetronome">
          <i class="bi bi-music-note-beamed" aria-hidden="true" /> เมโทรนอม
        </button>
        <button type="button" class="h-9 rounded-control border px-3" :class="vibrateOn ? 'border-brand text-brand' : 'border-line text-ink-2'" @click="vibrateOn = !vibrateOn">
          <i class="bi bi-phone-vibrate" aria-hidden="true" /> สั่น
        </button>
      </div>

      <!-- script list (แตะเพื่อข้ามเฟรม) -->
      <div class="mt-4 space-y-1">
        <div class="text-caption font-semibold text-ink-2">สคริปต์เฟรม</div>
        <button
          v-for="(f, i) in frames"
          :key="i"
          type="button"
          class="flex w-full items-center gap-2 rounded-control border px-2 py-1.5 text-left text-caption"
          :class="i === index ? 'border-brand bg-brand-tint' : 'border-line'"
          @click="goTo(i)"
        >
          <span class="w-5 text-center font-bold tabular-nums">{{ i + 1 }}</span>
          <span class="min-w-0 flex-1 truncate">{{ f.name || f.code || `เฟรม ${i + 1}` }}</span>
          <span v-if="f.actions.length" class="truncate text-ink-2">{{ f.actions.join('·') }}</span>
        </button>
      </div>
    </div>
  </div>
</template>
