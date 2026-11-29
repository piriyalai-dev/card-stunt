<script setup lang="ts">
/**
 * 🎓 Student Viewer — /e/:slug?
 *
 * 2 สถานะ: list (โพยทุกฉากของที่นั่งตัวเอง) → focus (โฟกัสกลางแสตน)
 *
 * - ล็อกอินผ่าน SSO (PIRIvoice) · ที่นั่งผูกกับ identity ของบัญชี ⇒ เห็นเฉพาะที่นั่งตัวเอง
 * - ข้อมูล my-seat ถูก cache ลง localStorage ⇒ เปิดออฟไลน์กลางสนามได้หลังเคยเปิดออนไลน์
 * - SSE live sync เป็น "ของแถม": หลุดได้โดยผู้ใช้ยังเลื่อนเองได้ (ห้าม block UI)
 */
import { computed, onMounted, onUnmounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import CueList from '@/components/viewer/CueList.vue'
import FocusMode from '@/components/viewer/FocusMode.vue'
import StagingBanner from '@/components/StagingBanner.vue'
import { errorMessage } from '@/lib/format'
import { getLastSlug, setLastSlug, cacheKeys } from '@/services/publicCache'
import { checkVersion, loadMySeat, subscribeLive, fetchMyEvents } from '@/services/publicApi'
import type { MyEvent, PublicSeat, ViewerMeta } from '@/types/public'

const route = useRoute()
const router = useRouter()

const slug = ref(String(route.params.slug ?? '').trim() || getLastSlug() || '')
const slugInput = ref(slug.value)
const seat = ref<PublicSeat | null>(null)
const loading = ref(true)
const error = ref('')
const seatError = ref('')
const offline = ref(false)
const savedAt = ref<number | null>(null)
const view = ref<'list' | 'focus'>('list')
const focusIndex = ref(0)
const liveStuntId = ref<number | null>(null)
const liveActive = ref(false)
const liveConnected = ref(false)
const notice = ref('')
const followLive = ref(true)

// 🏠 Smart Landing — เมื่อไม่มี slug (next=/ จาก PIRIvoice) ให้เลือกงานจาก my-events
const myEvents = ref<MyEvent[] | null>(null)

let closeLive: (() => void) | null = null
let versionTimer: number | null = null
let noticeTimer: number | null = null
let onlineHandler: (() => void) | null = null

const hasEvent = computed(() => !!slug.value)
const showOfflineBanner = computed(() => offline.value && !!seat.value)
const viewerMeta = computed<ViewerMeta | null>(() =>
  seat.value ? { name: seat.value.name, published_version: seat.value.published_version } : null,
)

// แปลง error ของ my-seat เป็นข้อความที่นักเรียนเข้าใจ (raw จาก API เป็นรหัส/อังกฤษ)
const seatErrorText = computed(() => {
  const raw = seatError.value
  if (!raw) return ''
  if (raw.includes('NOT_IN_ROSTER')) {
    return 'บัญชีนี้ยังไม่มีชื่อในรายชื่อที่นั่งของงานนี้ — หรือผู้ดูแลยังไม่เพิ่มชื่อ / ยังไม่เผยแพร่งาน'
  }
  if (raw.includes('ยังไม่เผยแพร่') || raw.toLowerCase().includes('not published')) {
    return 'งานนี้ยังไม่เปิดให้ผู้ชม — ผู้ดูแลต้องกด “เผยแพร่” และเปิดให้ผู้ชมเข้าดูก่อน'
  }
  if (raw.includes('ไม่พบ event') || raw.toLowerCase().includes('not found')) {
    return 'ไม่พบงานนี้ — ตรวจรหัสงานอีกครั้ง'
  }
  return raw
})

function showNotice(text: string): void {
  notice.value = text
  if (noticeTimer) window.clearTimeout(noticeTimer)
  noticeTimer = window.setTimeout(() => (notice.value = ''), 6000)
}

function savedAtText(ts: number | null): string {
  if (!ts) return ''
  const date = new Date(ts)
  return date.toLocaleString('th-TH', {
    day: 'numeric',
    month: 'short',
    hour: '2-digit',
    minute: '2-digit',
  })
}

async function loadSeat(): Promise<void> {
  seatError.value = ''
  try {
    const result = await loadMySeat(slug.value)
    seat.value = result.data
    offline.value = offline.value || result.offline
    savedAt.value = result.saved_at
    view.value = 'list'
    window.scrollTo({ top: 0 })
  } catch (e) {
    seatError.value = errorMessage(e)
  }
}

function openFocus(index: number): void {
  focusIndex.value = index
  view.value = 'focus'
}

function closeFocus(): void {
  view.value = 'list'
}

function stopLive(): void {
  closeLive?.()
  closeLive = null
  liveConnected.value = false
}

function startLive(): void {
  stopLive()
  if (!slug.value || !followLive.value) return
  closeLive = subscribeLive(slug.value, {
    onState(state) {
      liveConnected.value = true
      liveStuntId.value = state.current_stunt_id
      liveActive.value = state.is_active
    },
    onOpen() {
      liveConnected.value = true
    },
    onError() {
      liveConnected.value = false
    },
  })
}

function toggleFollowLive(): void {
  followLive.value = !followLive.value
  if (followLive.value) startLive()
  else stopLive()
  try {
    localStorage.setItem(cacheKeys.followLive(), followLive.value ? '1' : '0')
  } catch {
    /* ignore */
  }
}

// ผู้คุม advance แล้วต้องตามทันที แม้ผู้ชมอยู่หน้าโพย (list) — ดึงเข้าโฟกัสที่ฉากล่าสุด
watch(
  () => liveStuntId.value,
  (stuntId) => {
    if (!liveActive.value || stuntId === null || !seat.value) return
    if (view.value === 'focus') return
    const found = seat.value.stunts.findIndex((s) => s.id === stuntId)
    if (found >= 0) {
      focusIndex.value = found
      view.value = 'focus'
    }
  },
)

async function refreshData(reason?: string): Promise<void> {
  if (!slug.value) return
  try {
    const previousVersion = seat.value?.published_version ?? 0
    await loadSeat()
    const newVersion = seat.value?.published_version ?? 0
    if (reason) showNotice(reason)
    else if (newVersion > previousVersion && previousVersion > 0) {
      showNotice(`มีอัปเดตใหม่ v.${newVersion}`)
    }
  } catch (e) {
    if (!seat.value) error.value = errorMessage(e)
  }
}

async function init(): Promise<void> {
  // 🏠 Smart Landing — ไม่มี slug → เรียก my-events (student เห็นงานตัวเอง · admin อยู่ /admin อยู่แล้ว)
  if (!slug.value) {
    loading.value = true
    try {
      const events = await fetchMyEvents()
      myEvents.value = events
      const [first] = events
      if (events.length === 1 && first) {
        router.replace('/e/' + first.slug)
        return
      }
    } catch {
      myEvents.value = []
    } finally {
      loading.value = false
    }
    return
  }
  setLastSlug(slug.value)
  loading.value = true
  error.value = ''
  try {
    await loadSeat()
    startLive()
  } catch (e) {
    error.value = errorMessage(e)
  } finally {
    loading.value = false
  }
}

async function tickVersion(): Promise<void> {
  if (!slug.value || !seat.value) return
  const version = await checkVersion(slug.value)
  if (version !== null && version > seat.value.published_version) {
    await refreshData()
  }
}

function openSlug(): void {
  const value = slugInput.value.trim().toLowerCase()
  if (!value) return
  slug.value = value
}

watch(slug, () => {
  seat.value = null
  view.value = 'list'
  void init()
})

onMounted(() => {
  try {
    followLive.value = localStorage.getItem(cacheKeys.followLive()) !== '0'
  } catch {
    /* ignore */
  }
  void init()
  versionTimer = window.setInterval(() => void tickVersion(), 60_000)
  onlineHandler = () => void refreshData('กลับมาออนไลน์แล้ว — อัปเดตข้อมูลล่าสุด')
  window.addEventListener('online', onlineHandler)
})

onUnmounted(() => {
  stopLive()
  if (versionTimer) window.clearInterval(versionTimer)
  if (noticeTimer) window.clearTimeout(noticeTimer)
  if (onlineHandler) window.removeEventListener('online', onlineHandler)
  document.body.style.overflow = ''
})
</script>

<template>
  <div class="min-h-[100dvh] bg-canvas">
    <!-- ⚠️ แถบเตือน Staging — เฉพาะหน้าแรก (ไม่มี slug) ไม่ทับโหมดดูโพย -->
    <StagingBanner v-if="!hasEvent" />

    <!-- ไม่มี slug: Smart Landing — เลือกงานจาก my-events / แจ้งไม่มีรายชื่อ -->
    <div v-if="!hasEvent" class="mx-auto flex min-h-[100dvh] max-w-md flex-col items-center justify-center px-5 py-8">
      <div class="grid h-16 w-16 place-items-center rounded-2xl bg-brand font-display text-3xl font-extrabold text-white">P</div>
      <h1 class="mt-4 font-display text-title-l font-bold text-ink-1">Pixel Stand</h1>

      <p v-if="loading" class="mt-4 text-body text-ink-2">กำลังโหลดงานของคุณ…</p>

      <div v-else-if="myEvents && myEvents.length > 1" class="mt-5 w-full space-y-3 text-left">
        <p class="text-caption font-semibold text-ink-2">เลือกงานของคุณ</p>
        <button
          v-for="ev in myEvents"
          :key="ev.slug"
          type="button"
          class="w-full rounded-card border border-line bg-surface p-4 text-left transition-colors hover:border-brand"
          @click="router.replace('/e/' + ev.slug)"
        >
          <div class="font-semibold text-ink-1">{{ ev.name }}</div>
          <div class="mt-0.5 text-caption text-ink-2">
            <span v-if="ev.row_label">แถว {{ ev.row_label }} · ที่นั่ง {{ ev.seat_label }}</span>
            <span v-if="ev.event_date"> · {{ ev.event_date }}</span>
          </div>
        </button>
      </div>

      <template v-else-if="myEvents && myEvents.length === 0">
        <p class="mt-4 max-w-xs text-body text-ink-2">
          ยังไม่มีรายชื่อที่นั่งแปรอักษรของคุณในระบบ
        </p>
        <p class="mt-1 text-caption text-ink-3">
          ถ้าคิดว่าน่าจะมีชื่อ กรุณาติดต่อผู้ดูแลงานแปรอักษร
        </p>
      </template>

      <form class="mt-6 flex w-full gap-2" @submit.prevent="openSlug">
        <input
          v-model="slugInput"
          placeholder="รหัสงาน เช่น sport69"
          class="h-11 min-w-0 flex-1 rounded-control border border-line bg-surface px-3 text-body"
        />
        <button class="h-11 shrink-0 rounded-control bg-brand px-4 text-sm font-semibold text-white" type="submit">
          เปิด
        </button>
      </form>
    </div>

    <!-- กำลังโหลด -->
    <div v-else-if="loading" class="mx-auto max-w-2xl px-4 py-10">
      <div class="h-8 w-48 rounded-control bg-surface skeleton-shimmer" />
      <div class="mt-4 h-64 rounded-card border border-line bg-surface skeleton-shimmer" />
      <p class="mt-3 text-center text-caption text-ink-3">กำลังโหลดโพย…</p>
    </div>

    <!-- ⚠️ ไม่มี seat (403 NOT_IN_ROSTER / 404 ยังไม่เผยแพร่ / network) — ต้องมี branch นี้ ไม่งั้นจอขาว -->
    <div v-else-if="!seat" class="mx-auto flex min-h-[100dvh] max-w-md flex-col items-center justify-center px-5 text-center">
      <i :class="seatError ? 'bi bi-person-x' : 'bi bi-wifi-off'" class="text-4xl text-ink-3" aria-hidden="true" />
      <h1 class="mt-3 font-display text-title-m font-bold text-ink-1">
        {{ seatError ? 'ยังเห็นโพยไม่ได้' : 'เปิดงานไม่ได้' }}
      </h1>
      <p class="mt-1 text-body text-ink-2">{{ seatErrorText || error || 'ไม่พบข้อมูลที่นั่ง' }}</p>
      <button class="mt-4 h-11 rounded-control bg-brand px-5 text-sm font-bold text-white" @click="loadSeat">
        ลองใหม่
      </button>
      <button class="mt-2 text-sm text-ink-2 hover:text-brand" @click="slug = ''">กลับหน้าแรก</button>
    </div>

    <template v-else-if="viewerMeta">
      <!-- แบนเนอร์สถานะ -->
      <div v-if="showOfflineBanner" class="sticky top-0 z-30 bg-warn-soft px-4 py-2 text-center text-caption font-semibold text-warn">
        กำลังใช้ข้อมูลออฟไลน์{{ savedAt ? ` (บันทึก ${savedAtText(savedAt)})` : '' }} —
        ข้อมูลอาจไม่ใช่เวอร์ชันล่าสุด
      </div>
      <div v-if="notice" class="sticky top-0 z-30 bg-ok-soft px-4 py-2 text-center text-caption font-semibold text-ok-strong">
        {{ notice }}
      </div>

      <!-- สวิตช์ปิด Live Sync ชั่วคราว -->
      <div class="mx-auto flex max-w-2xl items-center justify-end px-4 pt-3">
        <button
          type="button"
          class="flex min-h-11 items-center gap-2"
          :aria-pressed="followLive"
          @click="toggleFollowLive"
        >
          <span class="text-caption text-ink-3">ติดตามคิวสด</span>
          <span class="relative h-6 w-11 rounded-full transition-colors" :class="followLive ? 'bg-brand' : 'bg-line'">
            <span class="absolute top-0.5 h-5 w-5 rounded-full bg-white transition-all" :class="followLive ? 'left-[22px]' : 'left-0.5'" />
          </span>
        </button>
      </div>

      <CueList
        v-if="view === 'list'"
        :meta="viewerMeta"
        :seat="seat"
        :offline="offline"
        :saved-at="savedAt"
        :live-connected="liveConnected"
        @focus="openFocus"
      />

      <FocusMode
        v-if="view === 'focus'"
        :meta="viewerMeta"
        :seat="seat"
        :start-index="focusIndex"
        :live-stunt-id="liveStuntId"
        :live-active="liveActive"
        @close="closeFocus"
      />
    </template>
  </div>
</template>
