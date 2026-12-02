<script setup lang="ts">
/**
 * 🎞️ Showcase — แกลเลอรี/แอนิเมชันรวมหลังจบงาน (Phase 5.3)
 *
 * - เปิดได้ด้วยลิงก์เมื่อผู้ดูแลเปิด `showcase_enabled` (ไม่ต้องมีชื่อในรายชื่อ)
 * - เล่นเฟรมตามบีตของแต่ละ section · ผังมุมกรรมการ (dual-hand แสดงสองครึ่ง)
 * - ติดลายน้ำไดนามิก (บัญชีผู้ชม + เวลา) ตามการตั้งค่าของงาน
 */
import { computed, onBeforeUnmount, onMounted, ref } from 'vue'
import { useRoute } from 'vue-router'
import WatermarkOverlay from '@/components/viewer/WatermarkOverlay.vue'
import { errorMessage } from '@/lib/format'
import { fetchShowcase } from '@/services/publicApi'
import { useAuthStore } from '@/stores/auth'
import type { Showcase, ShowcaseFrame, ShowcaseProp, ShowcaseSection } from '@/types/public'

const route = useRoute()
const authStore = useAuthStore()
const slug = String(route.params.slug ?? '').trim()

const data = ref<Showcase | null>(null)
const error = ref('')
const loading = ref(true)

const activeId = ref<number | null>(null)
const index = ref(0)
const elapsed = ref(0)
const playing = ref(true)
let timer: number | null = null

const active = computed<ShowcaseSection | null>(
  () => data.value?.sections.find((s) => s.id === activeId.value) ?? null,
)
const frames = computed<ShowcaseFrame[]>(() => active.value?.frames ?? [])
const current = computed<ShowcaseFrame | null>(() => frames.value[index.value] ?? null)

const propMap = computed<Record<number, ShowcaseProp>>(() => {
  const m: Record<number, ShowcaseProp> = {}
  for (const p of data.value?.props ?? []) m[p.id] = p
  return m
})

const accountName = computed(() => authStore.user?.username || authStore.user?.display_name || '')
const watermarkText = computed(() => {
  if (!data.value?.watermark.enabled) return null
  return ['Showcase', accountName.value].filter(Boolean).join(' · ')
})

function errorText(raw: string): string {
  if (raw.includes('SHOWCASE_CLOSED')) return 'งานนี้ยังไม่เปิดแกลเลอรี — รอผู้ดูแลเปิดการแสดงผลย้อนหลัง'
  if (raw.includes('VIEWER_LOCKED')) return 'ผู้ดูแลปิดการเข้าดูงานนี้ชั่วคราว'
  if (raw.includes('NOT_PUBLISHED')) return 'งานนี้ยังไม่เผยแพร่'
  if (raw.toLowerCase().includes('not found') || raw.includes('ไม่พบ')) return 'ไม่พบงานนี้'
  return raw
}

async function load() {
  loading.value = true
  error.value = ''
  try {
    data.value = await fetchShowcase(slug)
    activeId.value = data.value.sections[0]?.id ?? null
  } catch (e) {
    error.value = errorText(errorMessage(e))
  } finally {
    loading.value = false
  }
}

function colorOf(propId: number | null | undefined): string | null {
  if (propId == null) return null
  const p = propMap.value[propId]
  return p?.color_hex ?? '#cbd5e1'
}

function titleOf(propId: number | null | undefined): string {
  if (propId == null) return ''
  return propMap.value[propId]?.name ?? ''
}

function isDual(s: ShowcaseSection): boolean {
  return s.slot_mode === 'dual'
}

function openSection(s: ShowcaseSection) {
  activeId.value = s.id
  index.value = 0
  elapsed.value = 0
  playing.value = true
}

function tick() {
  const f = current.value
  if (!f || !playing.value) return
  elapsed.value += 100
  if (elapsed.value >= f.duration_ms) {
    elapsed.value = 0
    index.value = (index.value + 1) % Math.max(1, frames.value.length)
  }
}

function step(delta: number) {
  if (!frames.value.length) return
  index.value = (index.value + delta + frames.value.length) % frames.value.length
  elapsed.value = 0
}

onMounted(() => {
  void load()
  timer = window.setInterval(tick, 100)
})

onBeforeUnmount(() => {
  if (timer) window.clearInterval(timer)
})
</script>

<template>
  <div class="relative flex min-h-[100dvh] flex-col bg-canvas">
    <WatermarkOverlay :text="watermarkText ?? ''" :enabled="!!watermarkText" />

    <header class="border-b border-line bg-surface px-4 py-3">
      <div class="mx-auto flex max-w-3xl items-center gap-3">
        <div class="min-w-0 flex-1">
          <p class="text-[11px] font-bold uppercase tracking-wide text-ink-3">แกลเลอรีงาน</p>
          <h1 class="truncate font-display text-title-m font-bold text-ink-1">
            {{ data?.name || (loading ? 'กำลังโหลด…' : 'Showcase') }}
          </h1>
        </div>
        <RouterLink to="/e" class="shrink-0 rounded-control border border-line px-3 py-2 text-xs font-semibold text-ink-2">
          โพยของฉัน
        </RouterLink>
      </div>
    </header>

    <div class="mx-auto w-full max-w-3xl flex-1 px-4 py-4">
      <p v-if="loading" class="py-10 text-center text-caption text-ink-2">กำลังโหลดแกลเลอรี…</p>

      <div v-else-if="error" class="rounded-card border border-line bg-surface p-6 text-center">
        <i class="bi bi-lock text-3xl text-ink-3" aria-hidden="true" />
        <p class="mt-3 font-semibold text-ink-1">เปิดแกลเลอรีไม่ได้</p>
        <p class="mt-1 text-caption text-ink-2">{{ error }}</p>
      </div>

      <template v-else-if="data">
        <!-- section tabs -->
        <div v-if="data.sections.length" class="mb-4 flex gap-2 overflow-x-auto pb-1">
          <button
            v-for="s in data.sections"
            :key="s.id"
            type="button"
            class="shrink-0 rounded-full border px-3 py-1.5 text-caption font-semibold"
            :class="s.id === activeId ? 'border-brand bg-brand-tint text-brand' : 'border-line text-ink-2'"
            @click="openSection(s)"
          >
            {{ s.code }} · {{ s.title }}
          </button>
        </div>

        <p v-if="!data.sections.length" class="rounded-card border border-line bg-surface p-6 text-center text-caption text-ink-2">
          ยังไม่มีโค้ดที่เผยแพร่ให้ชมย้อนหลัง
        </p>

        <div v-else-if="active" class="rounded-card border border-line bg-surface p-4">
          <div class="mb-3 flex items-center justify-between text-caption text-ink-2">
            <span class="font-semibold text-ink-1">
              {{ current?.name || current?.code || `เฟรม ${index + 1}` }}
            </span>
            <span class="tabular-nums">{{ index + 1 }}/{{ frames.length }}</span>
          </div>

          <!-- ผังมุมกรรมการ -->
          <div v-if="current && isDual(active)" class="grid gap-3 sm:grid-cols-2">
            <div>
              <p class="mb-1 text-center text-[11px] font-semibold text-ink-3">มือซ้าย (มุมกรรมการ)</p>
              <div
                class="grid gap-[2px]"
                :style="{ gridTemplateColumns: `repeat(${active.cols}, minmax(0, 1fr))` }"
              >
                <div
                  v-for="(p, i) in current.grid_l ?? []"
                  :key="`l${i}`"
                  class="aspect-square rounded-[2px] border border-black/5"
                  :style="{ backgroundColor: colorOf(p) ?? 'transparent' }"
                  :title="titleOf(p)"
                />
              </div>
            </div>
            <div>
              <p class="mb-1 text-center text-[11px] font-semibold text-ink-3">มือขวา (มุมกรรมการ)</p>
              <div
                class="grid gap-[2px]"
                :style="{ gridTemplateColumns: `repeat(${active.cols}, minmax(0, 1fr))` }"
              >
                <div
                  v-for="(p, i) in current.grid_r ?? []"
                  :key="`r${i}`"
                  class="aspect-square rounded-[2px] border border-black/5"
                  :style="{ backgroundColor: colorOf(p) ?? 'transparent' }"
                  :title="titleOf(p)"
                />
              </div>
            </div>
          </div>
          <div
            v-else-if="current && current.grid_data"
            class="grid gap-[2px]"
            :style="{ gridTemplateColumns: `repeat(${active.cols}, minmax(0, 1fr))` }"
          >
            <div
              v-for="(p, i) in current.grid_data"
              :key="i"
              class="aspect-square rounded-[2px] border border-black/5"
              :style="{ backgroundColor: colorOf(p) ?? 'transparent' }"
              :title="titleOf(p)"
            />
          </div>
          <p v-else class="py-10 text-center text-caption text-ink-3">
            {{ active.kind === 'choreography' ? 'สคริปต์ท่า — ดูคำสั่งด้านล่าง' : 'เฟรมนี้ไม่มีผังอุปกรณ์' }}
          </p>

          <div v-if="current?.cue" class="mt-3 rounded-control bg-canvas px-3 py-2 text-center text-title-m font-bold text-ink-1">
            {{ current.cue }}
          </div>
          <p v-if="current?.lyric_line" class="mt-2 text-center text-sm text-ink-2">{{ current.lyric_line }}</p>

          <!-- legend -->
          <div v-if="data.props.length" class="mt-3 flex flex-wrap justify-center gap-2 text-[11px] text-ink-2">
            <span v-for="p in data.props" :key="p.id" class="flex items-center gap-1">
              <span class="h-3 w-3 rounded-full border border-line" :style="{ backgroundColor: p.color_hex ?? 'transparent' }" />
              {{ p.name }}
            </span>
          </div>

          <!-- controls -->
          <div class="mt-4 flex items-center justify-center gap-2">
            <button type="button" class="h-11 w-11 rounded-control border border-line" aria-label="ก่อนหน้า" @click="step(-1)">
              <i class="bi bi-skip-backward" aria-hidden="true" />
            </button>
            <button
              type="button"
              class="h-11 min-w-28 rounded-control bg-brand px-4 font-bold text-white"
              @click="playing = !playing"
            >
              {{ playing ? 'หยุด' : 'เล่น' }}
            </button>
            <button type="button" class="h-11 w-11 rounded-control border border-line" aria-label="ถัดไป" @click="step(1)">
              <i class="bi bi-skip-forward" aria-hidden="true" />
            </button>
          </div>
          <p class="mt-2 text-center text-caption text-ink-3">{{ active.bpm }} BPM · {{ active.frames.length }} เฟรม</p>
        </div>

        <p class="mt-6 text-center text-[11px] text-ink-3">
          แกลเลอรีแสดงผลหลังจบงาน · เนื้อหาสงวนสิทธิ์ของคณะผู้จัด
        </p>
      </template>
    </div>
  </div>
</template>
