<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import AppButton from '@/components/ui/AppButton.vue'
import AppCard from '@/components/ui/AppCard.vue'
import AppModal from '@/components/ui/AppModal.vue'
import QrCode from '@/components/QrCode.vue'
import { useEventContext } from '@/composables/eventContext'
import { errorMessage, formatDate, formatDateTime, formatNumber } from '@/lib/format'
import * as eventsService from '@/services/events'
import * as palettesService from '@/services/palettes'
import * as standsService from '@/services/stands'
import * as stuntsService from '@/services/stunts'
import { useAuthStore } from '@/stores/auth'
import type { PaletteOut, StandOut, StuntOut } from '@/types/domain'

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

const canPublish = computed(() => authStore.hasPermission('PUBLISH_STUNTS'))
const canStands = computed(() => authStore.hasPermission('MANAGE_STANDS'))
const canPalettes = computed(() => authStore.hasPermission('MANAGE_PALETTES'))
const canStunts = computed(() => authStore.hasPermission('MANAGE_STUNTS'))

// ── ลิงก์ผู้ชม + QR ────────────────────────────────────────────────
const viewerUrl = computed(() => {
  const ev = event?.value
  return ev ? `${window.location.origin}/e/${ev.slug}` : ''
})
const qrRef = ref<InstanceType<typeof QrCode> | null>(null)
const copied = ref(false)
const showSteps = ref(false)

async function copyViewerUrl(): Promise<void> {
  try {
    await navigator.clipboard.writeText(viewerUrl.value)
    copied.value = true
    window.setTimeout(() => (copied.value = false), 2000)
  } catch {
    /* clipboard ต้องการ secure context — ปล่อยให้ copy เองจาก code block */
  }
}

function downloadQr(): void {
  const slug = event?.value?.slug || 'event'
  void qrRef.value?.download(`qr-${slug}.png`)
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
  }
})

const contentCount = computed(() => stats.value.stunts)
const sideReadiness = computed(() => (['A', 'B'] as const).map((side) => {
  const id = side === 'A' ? event?.value?.palette_a_id : event?.value?.palette_b_id
  const palette = palettes.value.find((entry) => entry.id === id)
  return { side, label: palette?.colors.length ? palette.name : id ? 'ยังไม่มีสีที่ใช้ได้' : 'ยังไม่ได้กำหนดชุดสี' }
}))

// ── ขั้นตอนเตรียมงาน (stepper) ────────────────────────────────────
const steps = computed(() => {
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
const allStepsDone = computed(() => steps.value.length > 0 && doneCount.value === steps.value.length)
const stepsExpanded = computed(() => !allStepsDone.value || showSteps.value)

async function load() {
  if (!event?.value) return
  loading.value = true
  error.value = ''
  const id = event.value.id
  try {
    stands.value = await standsService.listStands(id)
    const [p, st] = await Promise.all([
      palettesService.listPalettes(id),
      stuntsService.listStunts(id),
    ])
    palettes.value = p
    stunts.value = st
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
const confirmPublishOpen = ref(false)

async function publish() {
  if (!event?.value) return
  confirmPublishOpen.value = false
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
          @click="confirmPublishOpen = true"
        >
          <template #icon><i class="bi bi-send" aria-hidden="true" /></template>
          เผยแพร่ทุกฉาก
        </AppButton>
      </div>
    </AppCard>

    <!-- สถิติแถวเดียว (แทนการ์ด 2×2 ที่ซ้ำกับ Checklist) -->
    <AppCard :padded="false">
      <div class="grid grid-cols-2 divide-y divide-line sm:grid-cols-4 sm:divide-x sm:divide-y-0">
        <div class="px-4 py-3">
          <div class="text-caption text-ink-2">ฉาก</div>
          <div class="mt-0.5 text-lg font-bold tabular-nums text-ink-1">
            {{ formatNumber(stats.stunts) }}
            <span class="text-caption font-normal text-ink-3">(เผยแพร่ {{ stats.publishedStunts }})</span>
          </div>
        </div>
        <div class="px-4 py-3">
          <div class="text-caption text-ink-2">ชุดสี</div>
          <div class="mt-0.5 text-lg font-bold tabular-nums text-ink-1">
            {{ formatNumber(stats.colorSets) }}
            <span class="text-caption font-normal text-ink-3">({{ stats.colors }} สี)</span>
          </div>
          <p v-for="entry in sideReadiness" :key="entry.side" class="text-caption text-ink-2">ด้าน {{ entry.side }} · {{ entry.label }}</p>
        </div>
        <div class="px-4 py-3">
          <div class="text-caption text-ink-2">ที่นั่ง</div>
          <div class="mt-0.5 text-lg font-bold tabular-nums text-ink-1">
            {{ formatNumber(stats.seats) }}
            <span class="text-caption font-normal text-ink-3">({{ stats.stands }} แสตน)</span>
          </div>
        </div>
        <div class="px-4 py-3">
          <div class="text-caption text-ink-2">วันจัดงาน</div>
          <div class="mt-0.5 truncate text-base font-bold text-ink-1">{{ formatDate(event.event_date) }}</div>
        </div>
      </div>
    </AppCard>

    <!-- ขั้นตอนเตรียมงาน (พับอัตโนมัติเมื่อครบ 3/3) -->
    <AppCard :padded="true">
      <div class="flex items-center justify-between gap-2">
        <div class="flex items-center gap-2">
          <span
            v-if="allStepsDone"
            class="grid h-6 w-6 shrink-0 place-items-center rounded-full bg-ok-tint text-xs font-bold text-ok-strong"
          >
            <i class="bi bi-check-lg" aria-hidden="true" />
          </span>
          <h3 class="font-display text-title-m font-bold">
            ขั้นตอนเตรียมงาน
            <span class="ml-1 text-caption font-normal text-ink-2">({{ doneCount }}/{{ steps.length }} เสร็จแล้ว)</span>
          </h3>
        </div>
        <AppButton
          v-if="allStepsDone"
          size="sm"
          variant="text"
          @click="showSteps = !showSteps"
        >
          {{ showSteps ? 'ซ่อน' : 'ดูรายละเอียด' }}
        </AppButton>
      </div>
      <div v-if="stepsExpanded" class="mt-3 divide-y divide-line">
        <template v-for="(step, i) in steps" :key="step.name">
          <button
            v-if="step.can"
            type="button"
            class="flex w-full items-center gap-3 py-2.5 text-left transition-colors first:pt-0 last:pb-0 hover:text-brand"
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
          <div v-else class="flex items-center gap-3 py-2.5 text-ink-3 first:pt-0 last:pb-0">
            <span
              class="grid h-7 w-7 shrink-0 place-items-center rounded-full text-sm font-bold"
              :class="step.done ? 'bg-ok-tint text-ok-strong' : 'bg-canvas text-ink-3'"
            >
              <i v-if="step.done" class="bi bi-check-lg" aria-hidden="true" />
              <template v-else>{{ i + 1 }}</template>
            </span>
            <span class="min-w-0 flex-1">
              <span class="block text-sm font-semibold">{{ step.title }}</span>
              <span class="block truncate text-caption">{{ step.desc }}</span>
            </span>
            <i class="bi bi-lock shrink-0" aria-hidden="true" />
          </div>
        </template>
      </div>
    </AppCard>

    <!-- ลิงก์ผู้ชม -->
    <AppCard v-if="event.public_access_enabled && event.published_version > 0" :padded="true">
      <h3 class="mb-1 font-display text-title-m font-bold">ลิงก์แจกผู้ชม</h3>
      <p class="mb-3 text-caption text-ink-2">นักเรียนเปิดลิงก์นี้บนมือถือเพื่อดูโพยของตัวเอง</p>
      <div class="flex flex-wrap items-center gap-4">
        <QrCode ref="qrRef" :value="viewerUrl" :size="160" />
        <div class="min-w-0 flex-1">
          <code class="block truncate rounded-control bg-canvas px-3 py-2 text-sm">{{ viewerUrl }}</code>
          <div class="mt-2 flex flex-wrap gap-2">
            <AppButton size="sm" variant="secondary" @click="copyViewerUrl">
              <template #icon><i class="bi bi-clipboard" aria-hidden="true" /></template>
              คัดลอกลิงก์
            </AppButton>
            <AppButton size="sm" variant="secondary" @click="downloadQr">
              <template #icon><i class="bi bi-download" aria-hidden="true" /></template>
              ดาวน์โหลด QR (PNG)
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

    <AppModal v-model="confirmPublishOpen" title="ยืนยันเผยแพร่ทุกฉาก">
      <p class="text-sm text-ink-2">
        เผยแพร่ทุกฉาก ({{ formatNumber(stats.stunts) }} ฉาก) ให้ผู้ชมเห็น และเริ่ม live ที่ฉากแรก
      </p>
      <template #footer>
        <div class="flex justify-end gap-2">
          <AppButton variant="secondary" @click="confirmPublishOpen = false">ยกเลิก</AppButton>
          <AppButton :loading="publishing" @click="publish">ยืนยันเผยแพร่</AppButton>
        </div>
      </template>
    </AppModal>
  </div>
</template>
