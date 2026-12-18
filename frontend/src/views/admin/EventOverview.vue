<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import AppButton from '@/components/ui/AppButton.vue'
import AppCard from '@/components/ui/AppCard.vue'
import QrCode from '@/components/QrCode.vue'
import { useEventContext } from '@/composables/eventContext'
import { useFieldGuard } from '@/composables/useFieldGuard'
import { errorMessage, formatDate, formatDateTime, formatNumber } from '@/lib/format'
import PublishReview from '@/components/PublishReview.vue'
import * as fieldService from '@/services/field'
import * as palettesService from '@/services/palettes'
import * as queueService from '@/services/queue'
import * as standsService from '@/services/stands'
import * as stuntsService from '@/services/stunts'
import { useAuthStore } from '@/stores/auth'
import type { FieldSnapshot, PaletteOut, StandOut, StuntOut } from '@/types/domain'

const authStore = useAuthStore()
const router = useRouter()
const event = useEventContext()?.event
const fieldGuard = useFieldGuard(() => event?.value?.id)
const fieldLockedMessage = fieldGuard.lockedMessage
const fieldEditable = fieldGuard.editable
const fieldState = fieldGuard.state

const loading = ref(true)
const error = ref('')

const stands = ref<StandOut[]>([])
const palettes = ref<PaletteOut[]>([])
const stunts = ref<StuntOut[]>([])

// ข้อมูลรอบสนาม/คิว (best-effort — งาน legacy หรือบัญชีไม่มี grant จะได้ 403/404 แล้วข้าม)
const queueTotal = ref<number | null>(null)
const fieldSnapshot = ref<FieldSnapshot | null>(null)
const fieldWaiting = ref(0)
const fieldActive = ref(0)

const roundLabel = computed(() => {
  if (fieldState.value === 'open') return 'รอบเปิด'
  if (fieldState.value === 'closed') return 'ปิดรอบ'
  if (fieldState.value === 'unknown') return 'ไม่ทราบสถานะ'
  return ''
})
const heroSummary = computed(() => {
  if (fieldState.value === 'open' && fieldSnapshot.value?.required != null) {
    return `${fieldSnapshot.value.ready ?? 0} จาก ${fieldSnapshot.value.required} พร้อม · รอรับ ${fieldWaiting.value} เรื่อง`
  }
  if (fieldState.value === 'open') return 'กำลังซ้อม · ตรวจชุดคิวและสิทธิ์'
  if (fieldState.value === 'closed') return 'ตรวจผลรอบและส่งต่อเรื่องค้าง'
  if (fieldState.value === 'unknown') return 'ตรวจสอบสถานะรอบสนามก่อนดำเนินการ'
  return 'ตรวจชุดคิวและสิทธิ์ก่อนซ้อม'
})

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
  // คิว + รอบสนาม (best-effort — งาน legacy หรือบัญชีไม่มี grant จะได้ 403/404 แล้วข้าม)
  void queueService.getEffectiveQueue(id).then((eff) => {
    if (eff.event_id === id) queueTotal.value = eff.total
  }).catch(() => {})
  void fieldService.fetchFieldSnapshot(id).then((snap) => {
    if (snap.event_id === id) fieldSnapshot.value = snap
  }).catch(() => {})
  void fieldService.listFieldIssues(id).then((res) => {
    fieldWaiting.value = res.items.filter((i) => i.status === 'waiting').length
    fieldActive.value = res.items.filter((i) => i.status === 'waiting' || i.status === 'claimed').length
  }).catch(() => {})
}

onMounted(() => {
  void load()
})

function go(name: string) {
  if (!event?.value) return
  router.push({ name, params: { eventId: event.value.id } })
}
</script>

<template>
  <div v-if="event" class="space-y-4">
    <p v-if="error" class="rounded-control border border-danger/30 bg-danger-soft px-3 py-2 text-caption text-danger">
      {{ error }}
    </p>
    <p
      v-if="fieldLockedMessage"
      role="status"
      class="rounded-control border px-3 py-2 text-caption"
      :class="fieldEditable ? 'border-warn/30 bg-warn-soft text-warn' : 'border-danger/30 bg-danger-soft text-danger'"
    >
      {{ fieldLockedMessage }}
    </p>

    <div class="grid gap-4 lg:grid-cols-[minmax(0,55fr)_minmax(0,45fr)] lg:gap-5">
      <!-- คอลัมน์ซ้าย: สรุปงาน + ตั้งค่าพื้นฐาน -->
      <div class="space-y-4">
        <AppCard :padded="true">
          <p class="text-caption text-ink-2">
            {{ formatDate(event.event_date) }} · {{ event.name }}
            <template v-if="roundLabel"> · {{ roundLabel }}</template>
          </p>
          <h2 class="mt-2 font-display text-title-l font-bold text-ink-1">{{ heroSummary }}</h2>
          <div class="mt-3 flex flex-wrap items-center gap-2">
            <AppButton v-if="fieldState === 'open'" size="lg" class="!h-[54px]" @click="go('event-live')">
              <i class="bi bi-broadcast" aria-hidden="true" /> กลับไปคุมคิว
            </AppButton>
            <PublishReview v-if="canPublish" :event-id="event.id" />
            <AppButton v-else-if="fieldState !== 'open'" size="lg" variant="secondary" @click="go('event-stunts')">
              ตรวจชุดคิว
            </AppButton>
          </div>
          <div class="mt-3 border-t border-line pt-2">
            <button
              type="button"
              class="flex min-h-[48px] w-full items-center justify-between gap-2 text-left text-sm"
              @click="go('event-readiness')"
            >
              <span class="font-semibold text-ink-1">ตรวจการเชื่อมต่อ</span>
              <i class="bi bi-chevron-right text-ink-3" aria-hidden="true" />
            </button>
          </div>
        </AppCard>

        <AppCard :padded="true">
          <div class="flex items-center justify-between gap-2">
            <h3 class="font-display text-title-m font-bold text-ink-1">
              ตั้งค่าพื้นฐานครบ {{ doneCount }}/{{ steps.length }}
            </h3>
            <AppButton v-if="allStepsDone" size="sm" variant="text" @click="showSteps = !showSteps">
              {{ showSteps ? 'ซ่อน' : 'ดูรายละเอียด' }}
            </AppButton>
          </div>
          <p class="mt-1 text-caption text-ink-2">
            {{ formatNumber(stats.seats) }} ที่นั่ง · {{ formatNumber(stats.colorSets) }} ชุดสี · {{ formatNumber(stats.stunts) }} ฉาก
          </p>
          <p class="mt-0.5 text-caption text-ink-2">
            เผยแพร่แล้ว {{ stats.publishedStunts }}/{{ stats.stunts }} ฉาก
          </p>
          <p class="text-caption text-ink-3">
            ฉบับ v.{{ event.published_version }} · อัปเดตล่าสุด {{ formatDateTime(event.updated_at) }}
          </p>
          <p v-for="entry in sideReadiness" :key="entry.side" class="text-caption text-ink-2">
            ด้าน {{ entry.side }} · {{ entry.label }}
          </p>
          <div v-if="stepsExpanded" class="mt-3 divide-y divide-line border-t border-line pt-2">
            <template v-for="(step, i) in steps" :key="step.name">
              <button
                v-if="step.can"
                type="button"
                class="flex w-full items-center gap-3 py-2.5 text-left transition-colors first:pt-1 last:pb-0 hover:text-brand"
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
              <div v-else class="flex items-center gap-3 py-2.5 text-ink-3 first:pt-1 last:pb-0">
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
      </div>

      <!-- คอลัมน์ขวา: ลิงก์นักเรียน + คิว + เรื่องค้าง -->
      <div class="space-y-4">
        <AppCard v-if="event.public_access_enabled && event.published_version > 0" :padded="true">
          <h3 class="mb-1 font-display text-title-m font-bold text-ink-1">แชร์ลิงก์นักเรียน</h3>
          <p class="mb-3 text-caption text-ink-2">นักเรียนเปิดลิงก์นี้บนมือถือเพื่อดูโพยของตัวเอง</p>
          <div class="flex flex-wrap items-center gap-4">
            <QrCode ref="qrRef" :value="viewerUrl" :size="140" />
            <div class="min-w-0 flex-[1_1_14rem]">
              <code class="block truncate rounded-control bg-canvas px-3 py-2 text-xs">{{ viewerUrl }}</code>
              <div class="mt-2 flex flex-wrap gap-2">
                <AppButton size="sm" variant="secondary" class="!h-auto min-h-[48px] max-w-full !whitespace-normal py-2" @click="copyViewerUrl">
                  <template #icon><i class="bi bi-clipboard" aria-hidden="true" /></template>
                  คัดลอกลิงก์
                </AppButton>
                <AppButton size="sm" variant="secondary" class="!h-auto min-h-[48px] max-w-full !whitespace-normal py-2" @click="downloadQr">
                  <template #icon><i class="bi bi-download" aria-hidden="true" /></template>
                  ดาวน์โหลด QR (PNG)
                </AppButton>
                <AppButton size="sm" variant="text" class="!h-auto min-h-[48px] max-w-full !whitespace-normal py-2" @click="openViewer">
                  <template #icon><i class="bi bi-box-arrow-up-right" aria-hidden="true" /></template>
                  เปิด
                </AppButton>
              </div>
              <p v-if="copied" class="mt-2 text-caption text-ok-strong">คัดลอกแล้ว</p>
            </div>
          </div>
        </AppCard>

        <AppCard :padded="false">
          <button
            type="button"
            class="flex min-h-[56px] w-full items-center justify-between gap-2 border-b border-line px-4 py-3 text-left text-sm"
            @click="go('event-live')"
          >
            <span class="font-semibold text-ink-1">ชุดคิวแสดง</span>
            <span class="text-caption text-ink-2">{{ queueTotal ?? '—' }} คิว</span>
          </button>
          <button
            type="button"
            class="flex min-h-[56px] w-full items-center justify-between gap-2 px-4 py-3 text-left text-sm"
            @click="go('event-field-issues')"
          >
            <span class="font-semibold text-ink-1">เรื่องค้าง</span>
            <span class="text-caption text-ink-2">{{ fieldActive }} เรื่อง</span>
          </button>
        </AppCard>
      </div>
    </div>

    <p v-if="loading" class="text-caption text-ink-3">กำลังโหลดข้อมูลงาน…</p>
  </div>
</template>
