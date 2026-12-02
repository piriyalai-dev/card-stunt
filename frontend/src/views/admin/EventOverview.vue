<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import AppButton from '@/components/ui/AppButton.vue'
import AppCard from '@/components/ui/AppCard.vue'
import QrCode from '@/components/QrCode.vue'
import { useEventContext } from '@/composables/eventContext'
import { errorMessage, formatDate, formatDateTime, formatNumber } from '@/lib/format'
import * as actionsService from '@/services/actions'
import * as eventsService from '@/services/events'
import * as palettesService from '@/services/palettes'
import * as propsService from '@/services/props'
import * as sectionsService from '@/services/sections'
import * as standsService from '@/services/stands'
import * as stuntsService from '@/services/stunts'
import { useAuthStore } from '@/stores/auth'
import type { Action, PaletteOut, Prop, SectionOut, StandOut, StuntOut } from '@/types/domain'

const authStore = useAuthStore()
const router = useRouter()
const ctx = useEventContext()
const event = ctx?.event

const loading = ref(true)
const error = ref('')
const actionError = ref('')
const actionMessage = ref('')

const stands = ref<StandOut[]>([])
const palettes = ref<PaletteOut[]>([])
const stunts = ref<StuntOut[]>([])
const sections = ref<SectionOut[]>([])
const props = ref<Prop[]>([])
const actions = ref<Action[]>([])

const isCheering = computed(() => event?.value?.project_mode === 'cheering_stand')

const canPublish = computed(() => authStore.hasPermission('PUBLISH_STUNTS'))
const canStands = computed(() => authStore.hasPermission('MANAGE_STANDS'))
const canPalettes = computed(() => authStore.hasPermission('MANAGE_PALETTES'))
const canStunts = computed(() => authStore.hasPermission('MANAGE_STUNTS'))
const canSections = computed(() => authStore.hasPermission('MANAGE_SECTIONS'))
const canProps = computed(() => authStore.hasPermission('MANAGE_PROPS'))
const canActions = computed(() => authStore.hasPermission('MANAGE_ACTIONS'))

// ── ลิงก์ผู้ชม + QR ────────────────────────────────────────────────
const viewerUrl = computed(() => {
  const ev = event?.value
  return ev ? `${window.location.origin}/e/${ev.slug}` : ''
})
const copied = ref(false)

async function copyViewerUrl(): Promise<void> {
  try {
    await navigator.clipboard.writeText(viewerUrl.value)
    copied.value = true
    window.setTimeout(() => (copied.value = false), 2000)
  } catch {
    /* clipboard ต้องการ secure context — ปล่อยให้ copy เองจาก code block */
  }
}

function openViewer(): void {
  if (viewerUrl.value) window.open(viewerUrl.value, '_blank')
}

const stats = computed(() => {
  const seats = stands.value.reduce((sum, s) => sum + s.rows * s.cols - s.blocked_seats.length, 0)
  const colors = palettes.value.reduce((sum, p) => sum + p.colors.length, 0)
  return {
    seats,
    colors,
    stands: stands.value.length,
    stunts: stunts.value.length,
    colorSets: palettes.value.length,
    publishedStunts: stunts.value.filter((s) => s.status === 'published').length,
    sections: sections.value.length,
    publishedSections: sections.value.filter((s) => s.status === 'published').length,
    props: props.value.length,
    actions: actions.value.length,
  }
})

/** จำนวนเนื้อหาหลักที่ publish ได้ — ฉาก (card) หรือใบเพลง (cheering) */
const contentCount = computed(() => (isCheering.value ? stats.value.sections : stats.value.stunts))

// ── ขั้นตอนเตรียมงาน (stepper) ────────────────────────────────────
const steps = computed(() => {
  if (isCheering.value) {
    return [
      {
        name: 'event-stands',
        title: 'ตั้งค่าแสตน',
        done: stats.value.stands > 0,
        can: canStands.value,
        desc:
          stats.value.stands > 0
            ? `${stats.value.stands} แสตน · ${stats.value.seats} ที่นั่ง`
            : 'ยังไม่มีแสตน — กดเพื่อตั้งค่า',
      },
      {
        name: 'event-sections',
        title: 'สร้างใบเพลง',
        done: stats.value.sections > 0,
        can: canSections.value,
        desc:
          stats.value.sections > 0
            ? `${stats.value.sections} ใบเพลง`
            : 'ยังไม่มีใบเพลง — สร้างและใส่เฟรม/ไทม์ไลน์',
      },
      {
        name: 'event-props',
        title: 'คลังอุปกรณ์',
        done: stats.value.props > 0,
        can: canProps.value,
        desc: stats.value.props > 0 ? `${stats.value.props} อุปกรณ์` : 'ยังไม่มีอุปกรณ์ — เพิ่มสีถุงมือ/ป้าย',
      },
      {
        name: 'event-actions',
        title: 'คลังท่าทาง',
        done: stats.value.actions > 0,
        can: canActions.value,
        desc: stats.value.actions > 0 ? `${stats.value.actions} ท่าทาง` : 'ยังไม่มีท่าทาง — เพิ่มท่าก้ม/โบก',
      },
    ]
  }
  return [
    {
      name: 'event-stands',
      title: 'ตั้งค่าแสตน',
      done: stats.value.stands > 0,
      can: canStands.value,
      desc:
        stats.value.stands > 0
          ? `${stats.value.stands} แสตน · ${stats.value.seats} ที่นั่ง`
          : 'ยังไม่มีแสตน — กดเพื่อตั้งค่า',
    },
    {
      name: 'event-palettes',
      title: 'สร้างชุดสี',
      done: stats.value.colorSets > 0,
      can: canPalettes.value,
      desc:
        stats.value.colorSets > 0
          ? `${stats.value.colorSets} ชุด · ${stats.value.colors} สี`
          : 'ยังไม่มีชุดสี — กดเพื่อตั้งค่า',
    },
    {
      name: 'event-stunts',
      title: 'สร้างฉาก',
      done: stats.value.stunts > 0,
      can: canStunts.value,
      desc: stats.value.stunts > 0 ? `${stats.value.stunts} ฉาก` : 'ยังไม่มีฉาก — สร้างหรือแปลงรูป',
    },
  ]
})

const doneCount = computed(() => steps.value.filter((s) => s.done).length)

async function load() {
  if (!event?.value) return
  loading.value = true
  error.value = ''
  const id = event.value.id
  try {
    stands.value = await standsService.listStands(id)
    if (event.value.project_mode === 'cheering_stand') {
      const [sec, pr, ac] = await Promise.all([
        sectionsService.listSections(id),
        propsService.listProps(id),
        actionsService.listActions(id),
      ])
      sections.value = sec
      props.value = pr
      actions.value = ac
    } else {
      const [p, st] = await Promise.all([
        palettesService.listPalettes(id),
        stuntsService.listStunts(id),
      ])
      palettes.value = p
      stunts.value = st
    }
  } catch (e) {
    error.value = errorMessage(e)
  } finally {
    loading.value = false
  }
}

onMounted(() => {
  void load()
})

// ── เผยแพร่ ───────────────────────────────────────────────────────
const publishing = ref(false)

async function publish() {
  if (!event?.value) return
  const ok = window.confirm(
    isCheering.value
      ? `เผยแพร่ให้ผู้ชมเห็น (${stats.value.sections} ใบเพลง — เฉพาะที่ตั้งสถานะ published)?\n` +
          'ผู้ชมจะเห็นเวอร์ชันนี้ทันที'
      : `เผยแพร่ทุกฉาก (${stats.value.stunts} ฉาก) ให้ผู้ชมเห็น และเริ่ม live ที่ฉากแรก?\n` +
          'ผู้ชมจะเห็นเวอร์ชันนี้ทันที',
  )
  if (!ok) return
  publishing.value = true
  actionError.value = ''
  actionMessage.value = ''
  try {
    await eventsService.publishEvent(event.value.id)
    await ctx?.reload()
    await load()
    actionMessage.value = 'เผยแพร่แล้ว — ลิงก์ผู้ชมพร้อมใช้งาน'
  } catch (e) {
    actionError.value = errorMessage(e)
  } finally {
    publishing.value = false
  }
}

function go(name: string) {
  if (!event?.value) return
  router.push({ name, params: { eventId: event.value.id } })
}
</script>

<template>
  <div v-if="event" class="space-y-5">
    <p v-if="error" class="rounded-control border border-danger/30 bg-danger-soft px-3 py-2 text-caption text-danger">
      {{ error }}
    </p>
    <p
      v-if="actionError"
      class="rounded-control border border-danger/30 bg-danger-soft px-3 py-2 text-caption text-danger"
    >
      {{ actionError }}
    </p>
    <p
      v-if="actionMessage"
      class="rounded-control border border-ok-line bg-ok-soft px-3 py-2 text-caption text-ok-strong"
    >
      {{ actionMessage }}
    </p>

    <!-- สถานะเผยแพร่ (เด่นที่สุด) -->
    <AppCard :padded="true">
      <div class="flex flex-wrap items-center gap-3">
        <div class="min-w-0 flex-1">
          <div class="text-sm font-semibold">
            <span v-if="event.published_version > 0" class="text-ok-strong">
              เผยแพร่แล้ว v.{{ event.published_version }}
            </span>
            <span v-else>สถานะเผยแพร่: ยังไม่เผยแพร่</span>
          </div>
          <div class="mt-0.5 text-caption text-ink-2">อัปเดตล่าสุด {{ formatDateTime(event.updated_at) }}</div>
        </div>
        <AppButton
          v-if="canPublish"
          :loading="publishing"
          :disabled="contentCount === 0"
          @click="publish"
        >
          <template #icon><i class="bi bi-send" aria-hidden="true" /></template>
          {{ isCheering ? 'เผยแพร่ให้ผู้ชม' : 'เผยแพร่ทุกฉาก' }}
        </AppButton>
      </div>
    </AppCard>

    <!-- สถิติ (2×2 compact) -->
    <div class="grid grid-cols-2 gap-3">
      <AppCard class="!p-4">
        <template v-if="isCheering">
          <div class="text-xl font-bold tabular-nums">{{ formatNumber(stats.sections) }}</div>
          <div class="mt-0.5 text-caption text-ink-2">ใบเพลง · เผยแพร่แล้ว {{ stats.publishedSections }}</div>
        </template>
        <template v-else>
          <div class="text-xl font-bold tabular-nums">{{ formatNumber(stats.stunts) }}</div>
          <div class="mt-0.5 text-caption text-ink-2">ฉาก · เผยแพร่แล้ว {{ stats.publishedStunts }}</div>
        </template>
      </AppCard>
      <AppCard class="!p-4">
        <template v-if="isCheering">
          <div class="text-xl font-bold tabular-nums">{{ formatNumber(stats.props) }}</div>
          <div class="mt-0.5 text-caption text-ink-2">อุปกรณ์ · {{ stats.actions }} ท่าทาง</div>
        </template>
        <template v-else>
          <div class="text-xl font-bold tabular-nums">{{ formatNumber(stats.colorSets) }}</div>
          <div class="mt-0.5 text-caption text-ink-2">ชุดสี · {{ stats.colors }} สีรวม</div>
        </template>
      </AppCard>
      <AppCard class="!p-4">
        <div class="text-xl font-bold tabular-nums">{{ formatNumber(stats.seats) }}</div>
        <div class="mt-0.5 text-caption text-ink-2">ที่นั่ง · {{ stats.stands }} แสตน</div>
      </AppCard>
      <AppCard class="!p-4">
        <div class="truncate text-lg font-bold">{{ formatDate(event.event_date) }}</div>
        <div class="mt-0.5 text-caption text-ink-2">วันจัดงาน</div>
      </AppCard>
    </div>

    <!-- ขั้นตอนเตรียมงาน (stepper) -->
    <AppCard :padded="true">
      <h3 class="mb-3 font-display text-title-m font-bold">
        ขั้นตอนเตรียมงาน
        <span class="ml-1 text-caption font-normal text-ink-2">({{ doneCount }}/{{ steps.length }} เสร็จแล้ว)</span>
      </h3>
      <div class="space-y-2">
        <template v-for="(step, i) in steps" :key="step.name">
          <button
            v-if="step.can"
            type="button"
            class="flex w-full items-center gap-3 rounded-control border border-line p-3 text-left transition-colors hover:border-brand/40"
            @click="go(step.name)"
          >
            <span
              class="grid h-7 w-7 shrink-0 place-items-center rounded-full text-sm font-bold"
              :class="step.done ? 'bg-ok-tint text-ok-strong' : 'bg-canvas text-ink-2'"
            >
              <i v-if="step.done" class="bi bi-check-lg" aria-hidden="true" />
              <template v-else>{{ i + 1 }}</template>
            </span>
            <span class="min-w-0 flex-1">
              <span class="block text-sm font-semibold">{{ step.title }}</span>
              <span class="block truncate text-caption text-ink-2">{{ step.desc }}</span>
            </span>
            <i class="bi bi-chevron-right shrink-0 text-ink-3" aria-hidden="true" />
          </button>
          <div v-else class="flex items-center gap-3 rounded-control border border-line p-3 opacity-60">
            <span
              class="grid h-7 w-7 shrink-0 place-items-center rounded-full text-sm font-bold"
              :class="step.done ? 'bg-ok-tint text-ok-strong' : 'bg-canvas text-ink-2'"
            >
              <i v-if="step.done" class="bi bi-check-lg" aria-hidden="true" />
              <template v-else>{{ i + 1 }}</template>
            </span>
            <span class="min-w-0 flex-1">
              <span class="block text-sm font-semibold">{{ step.title }}</span>
              <span class="block truncate text-caption text-ink-2">{{ step.desc }}</span>
            </span>
            <i class="bi bi-lock shrink-0 text-ink-3" aria-hidden="true" />
          </div>
        </template>
      </div>
    </AppCard>

    <!-- ลิงก์ผู้ชม -->
    <AppCard v-if="event.public_access_enabled && event.published_version > 0" :padded="true">
      <h3 class="mb-1 font-display text-title-m font-bold">ลิงก์แจกผู้ชม</h3>
      <p class="mb-3 text-caption text-ink-2">นักเรียนเปิดลิงก์นี้บนมือถือเพื่อดูโพยของตัวเอง</p>
      <div class="flex flex-wrap items-center gap-4">
        <QrCode :value="viewerUrl" :size="160" />
        <div class="min-w-0 flex-1">
          <code class="block truncate rounded-control bg-canvas px-3 py-2 text-sm">{{ viewerUrl }}</code>
          <div class="mt-2 flex gap-2">
            <AppButton size="sm" variant="secondary" @click="copyViewerUrl">
              <template #icon><i class="bi bi-clipboard" aria-hidden="true" /></template>
              คัดลอกลิงก์
            </AppButton>
            <AppButton size="sm" variant="text" @click="openViewer">
              <template #icon><i class="bi bi-box-arrow-up-right" aria-hidden="true" /></template>
              เปิด
            </AppButton>
          </div>
          <p v-if="copied" class="mt-2 text-caption text-ok-strong">คัดลอกแล้ว</p>
        </div>
      </div>
    </AppCard>

    <p v-if="loading" class="text-caption text-ink-3">กำลังโหลดข้อมูลงาน…</p>
  </div>
</template>
