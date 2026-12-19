<script setup lang="ts">
import { computed, onMounted, onUnmounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import PixelArt from '@/components/pixel/PixelArt.vue'
import PixelIcon from '@/components/pixel/PixelIcon.vue'
import PixelSheet from '@/components/pixel/PixelSheet.vue'
import PixelTitle from '@/components/pixel/PixelTitle.vue'
import PublishReview from '@/components/PublishReview.vue'
import QrCode from '@/components/QrCode.vue'
import { useEventContext } from '@/composables/eventContext'
import { useFieldGuard } from '@/composables/useFieldGuard'
import { errorMessage, formatDate, formatDateTime, formatNumber } from '@/lib/format'
import { alphaLabel } from '@/lib/geometry'
import { formatSeatCode } from '@/lib/standMap'
import * as attendanceService from '@/services/attendance'
import * as fieldService from '@/services/field'
import type { StaffIssue } from '@/services/field'
import * as palettesService from '@/services/palettes'
import * as queueService from '@/services/queue'
import * as standsService from '@/services/stands'
import * as stuntsService from '@/services/stunts'
import { EVENT_NAV_ITEMS, hasEventNavAccess } from '@/constants/nav'
import { useAuthStore } from '@/stores/auth'
import type { EffectiveQueue, FieldSnapshot, PaletteOut, StandOut, StuntOut } from '@/types/domain'
import type { AttendanceRounds } from '@/types/attendance'

const authStore = useAuthStore()
const router = useRouter()
const ctx = useEventContext()
const event = ctx?.event
const fieldGuard = useFieldGuard(() => event?.value?.id)
const fieldLockedMessage = fieldGuard.lockedMessage
const fieldState = fieldGuard.state

const loading = ref(true)
const error = ref('')

const stands = ref<StandOut[]>([])
const palettes = ref<PaletteOut[]>([])
const stunts = ref<StuntOut[]>([])
const effective = ref<EffectiveQueue | null>(null)
const fieldSnapshot = ref<FieldSnapshot | null>(null)
const fieldIssues = ref<StaffIssue[]>([])
const rounds = ref<AttendanceRounds | null>(null)

const snapshotState = ref<'idle' | 'loading' | 'ready' | 'error'>('idle')
const issuesState = ref<'idle' | 'loading' | 'ready' | 'error'>('idle')
const nowTick = ref(Date.now())
let unsubscribeField: (() => void) | undefined
let clockTimer: number | null = null

const canControlLive = computed(() => authStore.hasPermission('CONTROL_LIVE'))
const canPublish = computed(() => authStore.hasPermission('PUBLISH_STUNTS'))
const canStands = computed(() => authStore.hasPermission('MANAGE_STANDS'))
const canPalettes = computed(() => authStore.hasPermission('MANAGE_PALETTES'))
const canStunts = computed(() => authStore.hasPermission('MANAGE_STUNTS'))
const draftCount = computed(() => stunts.value.filter((s) => s.status !== 'published').length)
const publishRef = ref<InstanceType<typeof PublishReview> | null>(null)

function openPublish(): void {
  ;(publishRef.value as unknown as { show?: () => void } | null)?.show?.()
}

function canNav(name: string): boolean {
  const item = EVENT_NAV_ITEMS.find((entry) => entry.name === name)
  return !!item && hasEventNavAccess(item, (perm) => authStore.hasPermission(perm))
}

const canRoster = computed(() => canNav('event-roster'))
const canReadiness = computed(() => canNav('event-readiness'))
const canAttendance = computed(() => canNav('event-attendance'))
const canExports = computed(() => canNav('event-exports'))

const roundBadge = computed<{ label: string; tone: 'live' | 'pill' | 'warn' }>(() => {
  if (fieldState.value === 'open') return { label: 'กำลังซ้อม', tone: 'live' }
  if (fieldState.value === 'closed') return { label: 'พักรอบ', tone: 'pill' }
  if (fieldState.value === 'unknown') return { label: 'ไม่ทราบสถานะ', tone: 'warn' }
  if (fieldState.value === 'legacy') return { label: 'โหมดเดิม', tone: 'pill' }
  return { label: 'กำลังตรวจรอบ', tone: 'pill' }
})

const showGuardNotice = computed(() =>
  fieldState.value !== 'open' && fieldState.value !== 'closed' && !!fieldLockedMessage.value,
)

// ── current cue ─────────────────────────────────────────────────────
const stuntById = computed(() => new Map(stunts.value.map((s) => [s.id, s])))
const currentCue = computed(() => {
  const eq = effective.value
  if (!eq || eq.current_stunt_id === null || eq.current_stunt_id === undefined) return null
  const item = eq.items.find((i) => i.stunt_id === eq.current_stunt_id) ?? null
  const stunt = stuntById.value.get(eq.current_stunt_id) ?? null
  return {
    id: eq.current_stunt_id,
    position: eq.current_queue_number,
    title: stunt?.title ?? item?.title ?? 'ไม่พบฉาก',
    code: stunt?.code ?? item?.code ?? null,
    side: stunt?.side ?? item?.side ?? null,
    previewUrl: stunt?.preview_url ?? null,
  }
})

// ── readiness ───────────────────────────────────────────────────────
const requiredCount = computed(() => fieldSnapshot.value?.required ?? null)
const readyCount = computed(() => fieldSnapshot.value?.ready ?? null)
const unreadyCount = computed(() => {
  if (fieldSnapshot.value?.unready !== null && fieldSnapshot.value?.unready !== undefined) return fieldSnapshot.value.unready
  if (readyCount.value !== null && requiredCount.value !== null) return requiredCount.value - readyCount.value
  return null
})
const isCountable = computed(() =>
  fieldState.value === 'open'
  && fieldSnapshot.value?.collect === true
  && requiredCount.value !== null
  && readyCount.value !== null
  && requiredCount.value > 0,
)
const readyPct = computed<number | null>(() =>
  isCountable.value && requiredCount.value && readyCount.value !== null
    ? (100 * readyCount.value) / requiredCount.value
    : null,
)
const countStateText = computed(() => {
  if (fieldState.value === 'legacy') return 'โหมดเดิม — ไม่มีการนับยืนยันในรอบนี้'
  if (snapshotState.value === 'loading' || fieldState.value === 'loading') return 'กำลังโหลดยอดยืนยัน…'
  if (snapshotState.value === 'error') return 'โหลดยอดยืนยันไม่สำเร็จ'
  if (fieldState.value === 'closed') return 'พักรอบ'
  if (fieldState.value === 'unknown' || fieldState.value === 'unavailable') return 'ไม่ทราบสถานะรอบ'
  if (fieldSnapshot.value?.collect === false) return 'ปิดรับการยืนยัน'
  if (requiredCount.value === 0) return 'ยังไม่มีผู้มีสิทธิ์ยืนยัน'
  return 'ยังไม่มีข้อมูลการยืนยัน'
})

// ── help requests ───────────────────────────────────────────────────
const activeIssues = computed(() => fieldIssues.value.filter((i) => i.status === 'waiting' || i.status === 'claimed'))
const sortedIssues = computed(() =>
  [...activeIssues.value].sort((a, b) => {
    const ao = a.status === 'claimed' ? 1 : 0
    const bo = b.status === 'claimed' ? 1 : 0
    if (ao !== bo) return ao - bo
    const at = a.opened_at ? new Date(a.opened_at).getTime() : Number.MAX_SAFE_INTEGER
    const bt = b.opened_at ? new Date(b.opened_at).getTime() : Number.MAX_SAFE_INTEGER
    return at - bt
  }),
)
const topIssues = computed(() => sortedIssues.value.slice(0, 3))
const waitingCount = computed(() => activeIssues.value.filter((i) => i.status === 'waiting').length)
const claimedCount = computed(() => activeIssues.value.filter((i) => i.status === 'claimed').length)
const helpCount = computed(() => activeIssues.value.length)
const readinessSummary = computed(() =>
  isCountable.value
    ? `พร้อม ${readyCount.value} จาก ${requiredCount.value} คน`
    : countStateText.value,
)
const hasFieldNav = computed(() => canNav('event-field'))

function seatLabel(seat: StaffIssue['seat']): string {
  if (!seat) return 'ไม่ระบุที่นั่ง'
  const stand = stands.value.find((s) => s.id === seat.stand_id)
  return stand ? formatSeatCode(seat.row, seat.col, stand).code : `${alphaLabel(seat.row)}${seat.col + 1}`
}
function issueStatusLabel(issue: StaffIssue): string {
  return issue.status === 'waiting' ? 'รอรับเรื่อง' : 'กำลังช่วย'
}
function issueWaitText(issue: StaffIssue): string {
  if (issue.status === 'claimed') return issue.assignee_name ? `${issue.assignee_name} รับแล้ว` : 'กำลังช่วย'
  if (!issue.opened_at) return ''
  const ms = nowTick.value - new Date(issue.opened_at).getTime()
  return Number.isFinite(ms) && ms >= 0 ? `รอ ${Math.floor(ms / 60000)} นาที` : ''
}

// ── preparation + after rehearsal ──────────────────────────────────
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
const steps = computed(() => [
  {
    name: 'event-stands',
    title: 'ตั้งค่าแสตน',
    done: stats.value.stands > 0,
    can: canStands.value,
    desc: stats.value.stands > 0 ? `${stats.value.stands} แสตน · ${stats.value.seats} ที่นั่ง` : 'ยังไม่มีแสตน',
  },
  {
    name: 'event-palettes',
    title: 'สร้างชุดสี',
    done: stats.value.colorSets > 0,
    can: canPalettes.value,
    desc: stats.value.colorSets > 0 ? `${stats.value.colorSets} ชุด · ${stats.value.colors} สี` : 'ยังไม่มีชุดสี',
  },
  {
    name: 'event-stunts',
    title: 'สร้างฉาก',
    done: stats.value.stunts > 0,
    can: canStunts.value,
    desc: stats.value.stunts > 0 ? `${stats.value.stunts} ฉาก` : 'ยังไม่มีฉาก',
  },
])
const doneCount = computed(() => steps.value.filter((s) => s.done).length)
const allStepsDone = computed(() => doneCount.value === steps.value.length && steps.value.length > 0)
const latestRound = computed(() => rounds.value?.items?.[0] ?? null)

// ── share ───────────────────────────────────────────────────────────
const shareAvailable = computed(() => {
  const ev = event?.value
  return !!ev && ev.public_access_enabled && ev.published_version > 0
})
const viewerUrl = computed(() => {
  const ev = event?.value
  return ev ? `${window.location.origin}/e/${ev.slug}` : ''
})
const shareOpen = ref(false)
const copied = ref(false)
const qrRef = ref<InstanceType<typeof QrCode> | null>(null)

async function copyViewerUrl(): Promise<void> {
  try {
    await navigator.clipboard.writeText(viewerUrl.value)
    copied.value = true
    window.setTimeout(() => (copied.value = false), 2000)
  } catch {
    /* clipboard ต้องการ secure context */
  }
}
function downloadQr(): void {
  void qrRef.value?.download(`qr-${event?.value?.slug || 'event'}.png`)
}
function openViewer(): void {
  if (viewerUrl.value) window.open(viewerUrl.value, '_blank')
}
function openShare(): void {
  if (shareAvailable.value) shareOpen.value = true
}

function go(name: string): void {
  if (!event?.value) return
  void router.push({ name, params: { eventId: event.value.id } })
}

// ── loading ─────────────────────────────────────────────────────────
async function loadFieldSnapshot(id: number): Promise<void> {
  snapshotState.value = 'loading'
  try {
    const snap = await fieldService.fetchFieldSnapshot(id)
    if (snap.event_id === id) {
      fieldSnapshot.value = snap
      snapshotState.value = 'ready'
    }
  } catch {
    snapshotState.value = 'error'
  }
}
async function loadFieldIssues(id: number): Promise<void> {
  if (issuesState.value !== 'ready') issuesState.value = 'loading'
  try {
    const res = await fieldService.listFieldIssues(id, {})
    fieldIssues.value = res.items
    issuesState.value = 'ready'
  } catch {
    issuesState.value = 'error'
  }
}

async function load(): Promise<void> {
  if (!event?.value) return
  loading.value = true
  error.value = ''
  const id = event.value.id
  try {
    const [s, p, st] = await Promise.all([
      standsService.listStands(id),
      palettesService.listPalettes(id),
      stuntsService.listStunts(id),
    ])
    stands.value = s
    palettes.value = p
    stunts.value = st
  } catch (e) {
    error.value = errorMessage(e)
  } finally {
    loading.value = false
  }

  void queueService.getEffectiveQueue(id)
    .then((eff) => {
      if (eff.event_id === id) effective.value = eff
    })
    .catch(() => {})
  void loadFieldSnapshot(id)
  void loadFieldIssues(id)
  void attendanceService.fetchAttendanceRounds(id)
    .then((res) => {
      rounds.value = res
    })
    .catch(() => {})

  if (!unsubscribeField) {
    unsubscribeField = fieldService.subscribeFieldStream(id, {
      onSnapshot: (p) => {
        if (p.event_id === id) {
          fieldSnapshot.value = p
          snapshotState.value = 'ready'
        }
      },
      onReadySummary: (p) => {
        if (p.event_id === id) {
          fieldSnapshot.value = p
          snapshotState.value = 'ready'
        }
      },
      onIssueChanged: () => void loadFieldIssues(id),
    })
  }
}

onMounted(() => {
  void load()
  clockTimer = window.setInterval(() => {
    nowTick.value = Date.now()
  }, 30000)
})
onUnmounted(() => {
  if (clockTimer) window.clearInterval(clockTimer)
  if (unsubscribeField) unsubscribeField()
})
</script>

<template>
  <div v-if="event" class="pixel-ref overview-page">
    <PixelTitle title="ภาพรวม" />

    <p v-if="error" class="notice" role="alert" style="background: #fdecee; color: #a51d36">{{ error }}</p>
    <p v-if="showGuardNotice" class="notice" role="status">{{ fieldLockedMessage }}</p>

    <div v-if="loading" class="card" aria-busy="true">
      <p class="note">กำลังโหลดข้อมูลงาน…</p>
    </div>

    <div v-else class="cols overview">
      <div class="stack">
        <section class="card hero">
          <div class="between">
            <h2>{{ event.name }}</h2>
            <span v-if="roundBadge.tone === 'live'" class="liveTag">
              <i class="dot" aria-hidden="true" />{{ roundBadge.label }}
            </span>
            <span v-else class="pill" :class="{ warn: roundBadge.tone === 'warn' }">{{ roundBadge.label }}</span>
          </div>
          <p class="small mb">{{ formatDate(event.event_date) }} · แสตนแปรอักษร</p>

          <template v-if="currentCue">
            <PixelArt
              :preview-url="currentCue.previewUrl"
              :code="currentCue.code"
              :alt="`ภาพฉาก ${currentCue.code ?? ''} ${currentCue.title}`"
              class="now"
            />
            <h2 class="mt">คิว {{ currentCue.position ?? '—' }} · {{ currentCue.title }}</h2>
          </template>
          <template v-else>
            <div class="empty hero-empty">
              {{ fieldState === 'open' ? 'ยังไม่มีคิวที่กำลังแสดง — เริ่มส่งคิวแรกได้ที่หน้าคุมคิวสด' : 'ยังไม่มีคิวปัจจุบัน' }}
            </div>
          </template>

          <p class="note summaryLine">
            <button v-if="canControlLive" type="button" @click="go('event-live')">{{ readinessSummary }}</button>
            <span v-else>{{ readinessSummary }}</span>
            <span aria-hidden="true"> · </span>
            <button v-if="hasFieldNav" type="button" @click="go('event-field')">รอช่วย {{ helpCount }}</button>
            <span v-else>รอช่วย {{ helpCount }}</span>
          </p>

          <button v-if="canControlLive" type="button" class="primary full mt" @click="go('event-live')">
            {{ fieldState === 'open' ? 'ไปคุมคิวสด' : 'ไปคุมคิวสด' }}<PixelIcon name="next" />
          </button>
          <p v-else class="note">บัญชีนี้ไม่มีสิทธิ์ควบคุมคิวสด</p>
        </section>

      </div>

      <div class="stack">
        <section class="card prep">
          <div class="cardhead">
            <h2>เตรียมงาน</h2>
            <span class="pill" :class="{ yes: allStepsDone }">ตั้งค่าครบ {{ doneCount }}/{{ steps.length }}</span>
          </div>

          <button
            v-if="canPublish"
            type="button"
            class="item"
            aria-label="ตรวจผลเผยแพร่"
            @click="openPublish"
          >
            <PixelIcon name="image" />
            <span class="grow">
              <b>เผยแพร่แล้ว {{ stats.publishedStunts }}/{{ stats.stunts }} ฉาก</b>
              <small>
                ฉบับ v.{{ event.published_version }} ·
                {{ draftCount > 0 ? `รอเผยแพร่ ${draftCount} ฉาก` : 'ครบแล้ว' }}
              </small>
            </span>
            <span class="chev"><PixelIcon name="right" /></span>
          </button>
          <button v-else-if="canStunts" type="button" class="item" @click="go('event-stunts')">
            <PixelIcon name="image" />
            <span class="grow">
              <b>เผยแพร่แล้ว {{ stats.publishedStunts }}/{{ stats.stunts }} ฉาก</b>
              <small>ฉบับ v.{{ event.published_version }} · ตรวจชุดคิว</small>
            </span>
            <span class="chev"><PixelIcon name="right" /></span>
          </button>
          <div v-else class="item">
            <PixelIcon name="image" />
            <span class="grow">
              <b>เผยแพร่แล้ว {{ stats.publishedStunts }}/{{ stats.stunts }} ฉาก</b>
              <small>
                ฉบับ v.{{ event.published_version }} ·
                {{ draftCount > 0 ? `รอเผยแพร่ ${draftCount} ฉาก` : 'ครบแล้ว' }}
              </small>
            </span>
          </div>
          <PublishReview v-if="canPublish && event" ref="publishRef" :event-id="event.id" :trigger="false" />

          <button v-if="canRoster" type="button" class="item" @click="go('event-roster')">
            <PixelIcon name="people" />
            <span class="grow">
              <b>จัดที่นั่ง {{ formatNumber(stats.seats) }} ที่นั่ง</b>
              <small>{{ stats.stands }} แสตน · ตรวจรายชื่อและความพร้อม</small>
            </span>
            <span class="chev"><PixelIcon name="right" /></span>
          </button>
          <div v-else class="item">
            <PixelIcon name="people" />
            <span class="grow">
              <b>จัดที่นั่ง {{ formatNumber(stats.seats) }} ที่นั่ง</b>
              <small>{{ stats.stands }} แสตน · ตรวจรายชื่อและความพร้อม</small>
            </span>
          </div>

          <button v-if="canReadiness" type="button" class="item" @click="go('event-readiness')">
            <PixelIcon name="wifi" />
            <span class="grow"><b>ตรวจการเชื่อมต่อ</b><small>สถานะเครือข่ายอุปกรณ์ — ไม่ใช่การยืนยันพร้อม</small></span>
            <span class="chev"><PixelIcon name="right" /></span>
          </button>

          <button v-if="shareAvailable" type="button" class="item" @click="openShare">
            <PixelIcon name="grid" />
            <span class="grow"><b>แชร์ลิงก์นักเรียน</b><small>แสดง QR หรือคัดลอกลิงก์</small></span>
            <span class="chev"><PixelIcon name="right" /></span>
          </button>
          <div v-else class="item">
            <PixelIcon name="grid" />
            <span class="grow"><b>แชร์ลิงก์นักเรียน</b><small>ยังเผยแพร่งานไม่ได้ — ต้องเผยแพร่ก่อนจึงแชร์</small></span>
          </div>

          <details class="prep-details">
            <summary>รายละเอียดการเตรียมงาน</summary>
            <p class="small">{{ formatNumber(stats.seats) }} ที่นั่ง · {{ formatNumber(stats.colorSets) }} ชุดสี · {{ formatNumber(stats.stunts) }} ฉาก</p>
            <p class="small">อัปเดตล่าสุด {{ formatDateTime(event.updated_at) }}</p>
            <p v-for="entry in sideReadiness" :key="entry.side" class="small">ด้าน {{ entry.side }} · {{ entry.label }}</p>
            <div v-for="step in steps" :key="step.name" class="step-row">
              <template v-if="step.can">
                <button type="button" class="text" @click="go(step.name)">
                  {{ step.done ? '✓' : '○' }} {{ step.title }} — {{ step.desc }}
                </button>
              </template>
              <span v-else class="small">{{ step.done ? '✓' : '○' }} {{ step.title }} — {{ step.desc }}</span>
            </div>
          </details>
        </section>

        <section class="card after">
          <h2>ผลและเอกสาร</h2>
          <button v-if="canAttendance" type="button" class="item" @click="go('event-attendance')">
            <PixelIcon name="clock" />
            <span class="grow">
              <b>สถิติการเข้าใช้งาน</b>
              <small v-if="latestRound">รอบ {{ formatDateTime(latestRound.started_at) }}{{ latestRound.ended_at ? ' · สิ้นสุดแล้ว' : ' · กำลังเปิด' }}</small>
              <small v-else>ยังไม่มีรอบสถิติ</small>
            </span>
            <span class="chev"><PixelIcon name="right" /></span>
          </button>
          <button v-if="canExports" type="button" class="item" @click="go('event-exports')">
            <PixelIcon name="print" />
            <span class="grow"><b>พิมพ์และส่งออก</b><small>ใบโค้ด · รายชื่อ · ป้ายชื่อ</small></span>
            <span class="chev"><PixelIcon name="right" /></span>
          </button>
        </section>
      </div>
    </div>

    <div class="cols overview overviewExtra">
        <section class="card stats">
            <div class="cardhead">
              <h2>ความพร้อม</h2>
              <button v-if="canReadiness" type="button" class="text" @click="go('event-readiness')">
                ตรวจการเชื่อมต่อ<PixelIcon name="right" />
              </button>
            </div>
            <template v-if="isCountable">
              <div class="between pair">
                <div class="bare">
                  <span class="big">{{ readyCount }}</span>
                  <span class="base">/ {{ requiredCount }} คน</span>
                </div>
                <span class="pct">{{ (readyPct ?? 0).toFixed(1) }}%</span>
              </div>
              <div class="bar" role="progressbar" :aria-valuenow="Math.round(readyPct ?? 0)" aria-valuemin="0" aria-valuemax="100" aria-label="ความคืบหน้าการยืนยัน">
                <div :style="{ width: `${Math.max(0, Math.min(100, readyPct ?? 0))}%` }" />
              </div>
              <p class="note" style="margin-bottom: 0">ยังไม่ยืนยัน <b>{{ unreadyCount ?? 0 }} คน</b></p>
            </template>
            <p v-else class="note mt">{{ countStateText }}</p>
          </section>

          <section class="card tickets">
            <div class="cardhead">
              <h2>ขอความช่วยเหลือ</h2>
              <button v-if="canNav('event-field')" type="button" class="text" @click="go('event-field')">
                ดูทั้งหมด<PixelIcon name="right" />
              </button>
            </div>
            <template v-if="issuesState === 'ready'">
              <div class="counts">
                <button type="button" class="bare amber" @click="canNav('event-field') && go('event-field')">
                  <i class="dot" aria-hidden="true" />รอรับ <b>{{ waitingCount }}</b>
                </button>
                <span class="bare muted" style="display: inline-flex; align-items: center; gap: 6px">
                  <i class="dot" aria-hidden="true" />กำลังช่วย <b>{{ claimedCount }}</b>
                </span>
              </div>
              <div v-if="topIssues.length === 0" class="empty">ยังไม่มีคำขอ</div>
              <div v-for="issue in topIssues" :key="issue.case" class="caseRow">
                <button
                  type="button"
                  class="bare grow"
                  :disabled="!canNav('event-field')"
                  @click="go('event-field')"
                >
                  <span class="seat">{{ seatLabel(issue.seat) }}</span>
                  <span class="grow">
                    <b>{{ issueStatusLabel(issue) }}</b>
                    <small>{{ issueWaitText(issue) }}</small>
                  </span>
                  <span class="chev"><PixelIcon name="right" /></span>
                </button>
              </div>
            </template>
            <p v-else-if="issuesState === 'loading' || issuesState === 'idle'" class="note">กำลังโหลดรายการช่วยเหลือ…</p>
            <p v-else class="note">โหลดรายการช่วยเหลือไม่ได้</p>
          </section>
    </div>

    <PixelSheet v-model="shareOpen" title="แชร์ลิงก์นักเรียน">
      <div class="pixel-ref share-sheet">
        <p class="note">นักเรียนเปิดลิงก์นี้บนมือถือเพื่อดูโพยของตัวเอง · ต้องมีชื่อในรายชื่อที่นั่งก่อน</p>
        <div class="share-grid">
          <QrCode ref="qrRef" :value="viewerUrl" :size="168" />
          <div class="grow">
            <code class="share-url">{{ viewerUrl }}</code>
            <div class="row mt">
              <button type="button" @click="copyViewerUrl">คัดลอกลิงก์</button>
              <button type="button" @click="downloadQr">ดาวน์โหลด QR</button>
              <button type="button" class="primary" @click="openViewer">เปิดหน้าผู้ชม</button>
            </div>
            <p v-if="copied" class="note green">คัดลอกแล้ว</p>
          </div>
        </div>
      </div>
    </PixelSheet>
  </div>
</template>

<style scoped>
.overview-page .overviewExtra {
  margin-top: 18px;
}
.overview-page .hero h2 {
  margin-top: 0;
}
.overview-page .hero .now {
  margin-bottom: 10px;
}
.overview-page .summaryLine {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 2px;
  font-weight: 600;
}
.overview-page .summaryLine button {
  color: var(--brand);
  font-weight: 600;
  padding: 0;
  min-height: 0;
  text-decoration: underline;
  text-underline-offset: 3px;
}
.overview-page .hero-empty {
  background: #f3f5f8;
  border-radius: 10px;
  margin: 8px 0 4px;
  padding: 22px 10px;
}
.overview-page .prep-row {
  cursor: default;
}
.overview-page .prep-row:hover {
  background: transparent;
}
.overview-page .prep-row :deep(.prep-action button) {
  min-height: 44px;
}
.overview-page .prep-details {
  border-top: 0;
  padding-top: 4px;
  margin-top: 0;
}
.overview-page .prep-details summary {
  cursor: pointer;
  font-size: 14px;
  font-weight: 600;
  color: var(--muted);
  min-height: 44px;
  display: flex;
  align-items: center;
}
.overview-page .prep-details .step-row {
  padding: 4px 0;
}
.overview-page .prep-details .step-row .text {
  min-height: 44px;
  justify-content: flex-start;
  text-align: left;
}
.overview-page .tickets .counts span.bare {
  min-height: 48px;
}
.share-sheet {
  padding: 6px 0 16px;
}
.share-grid {
  display: flex;
  align-items: flex-start;
  gap: 16px;
  flex-wrap: wrap;
}
.share-url {
  display: block;
  word-break: break-all;
  background: #f3f5f8;
  border-radius: 8px;
  padding: 8px 10px;
  font-size: 13px;
}
@media (max-width: 480px) {
  .share-grid {
    flex-direction: column;
    align-items: center;
  }
  .share-grid .grow {
    width: 100%;
  }
}
</style>
