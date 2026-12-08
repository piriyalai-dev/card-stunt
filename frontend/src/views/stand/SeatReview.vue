<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { useRoute } from 'vue-router'
import '@/styles/stand.css'
import { useStudentLiveSync } from '@/composables/stand/useStudentLiveSync'
import {
  PRACTICE_SPEED_OPTIONS,
  computeCueDurationMs,
  type PracticeSpeed,
} from '@/lib/stand/liveHelpers'
import {
  LookaheadMetronome,
  type MetronomeAudioState,
} from '@/lib/stand/metronome'
import { useWakeLock } from '@/lib/wakeLock'
import { useAuthStore } from '@/stores/auth'
import {
  describe,
  fetchStudentReviewHome,
  fetchStudentReviewOverview,
  fetchStudentReviewSong,
  highlightLyricParts,
  keys,
  swatch,
  type Move,
  type SeatEquipmentSummary,
  type StudentLivePollState,
  type StudentOverviewPayload,
  type StudentReviewHome,
  type StudentReviewSheet,
} from '@/services/stand/rehearsal'
import {
  ACTIVE_USER_KEY,
  isCacheFallbackAllowed,
  isTerminalAuthError,
  purgeLegacyReviewV1Keys,
  purgeProjectReviewCache,
  readReviewCache,
  writeReviewCache,
} from '@/services/stand/reviewCache'

const REVALIDATE_INTERVAL_MS = 60_000

const route = useRoute()
const authStore = useAuthStore()
const wakeLock = useWakeLock()

const home = ref<StudentReviewHome>()
const sheet = ref<StudentReviewSheet>()
const song = ref(0)
const index = ref(0)
const selectedLayoutId = ref(0)
const playing = ref(false)
const playbackRate = ref<PracticeSpeed>(1.0)
const metronomeEnabled = ref(false)
const metronomeAudioState = ref<MetronomeAudioState>('running')
const onlyChangedCues = ref(false)
const overview = ref<StudentOverviewPayload>()
const error = ref('')
const offlineNotice = ref('')
const loop = ref(false)
const cacheExpiresAt = ref<number | null>(null)

const slug = computed(() => String(route.params.slug || ''))
const current = computed(() => sheet.value?.cues[index.value])
const nextCue = computed(() => sheet.value?.cues[index.value + 1])

const layoutEntries = computed<Array<{ id: number; seatLabel: string }>>(() => {
  const seats = home.value?.seats ?? {}
  return Object.entries(seats)
    .map(([idStr, seatLabel]) => ({ id: Number(idStr), seatLabel }))
    .filter((entry) => Number.isFinite(entry.id) && entry.id > 0)
})

const visibleSongs = computed(() => {
  const all = home.value?.songs ?? []
  if (layoutEntries.value.length <= 1 || !selectedLayoutId.value) return all
  return all.filter((s) => s.layout_id === selectedLayoutId.value)
})

const activeSongMeta = computed(() => home.value?.songs.find((s) => s.id === song.value))
const activeEquipment = computed<SeatEquipmentSummary[]>(() => {
  if (sheet.value?.equipment?.length) return sheet.value.equipment
  const lid = activeSongMeta.value?.layout_id || selectedLayoutId.value
  if (lid && home.value?.equipment?.[lid]) return home.value.equipment[lid]!
  const all = Object.values(home.value?.equipment ?? {})
  return all[0] ?? []
})

const filteredCueEntries = computed(() => {
  const cues = sheet.value?.cues ?? []
  const entries = cues.map((cue, cueIndex) => ({ cue, cueIndex }))
  if (!onlyChangedCues.value) return entries
  return entries.filter((item) => item.cue.moves.length > 0)
})

let timer: ReturnType<typeof setTimeout> | undefined
let revalidateTimer: ReturnType<typeof setInterval> | undefined
let expiryTimer: ReturnType<typeof setTimeout> | undefined
let metronome: LookaheadMetronome | null = null
let generation = 0
let revalidation = 0
let browserSessionChanged = false

function currentUserId(): number | null {
  const id = authStore.user?.id
  if (id == null || !authStore.isAuthenticated || browserSessionChanged) return null
  return localStorage.getItem(ACTIVE_USER_KEY) === String(id) ? id : null
}

function stop() {
  playing.value = false
  clearTimeout(timer)
  if (metronome) {
    metronome.stop()
  }
}

function clearReviewState(purgeSlugCache: boolean, targetUserId?: number | null, targetSlug?: string) {
  generation++
  stop()
  liveSync.disableLiveFollow()
  liveSync.invalidateOverview('')
  home.value = undefined
  sheet.value = undefined
  overview.value = undefined
  offlineNotice.value = ''
  cacheExpiresAt.value = null
  index.value = 0
  void wakeLock.disable()
  if (purgeSlugCache) {
    const uid = targetUserId ?? currentUserId()
    const s = targetSlug ?? slug.value
    if (uid !== null && s) {
      purgeProjectReviewCache(uid, s)
    }
  }
}

function checkCacheExpiry(): boolean {
  if (cacheExpiresAt.value !== null && Date.now() >= cacheExpiresAt.value) {
    clearReviewState(true)
    error.value = 'ข้อมูลที่บันทึกไว้หมดอายุแล้ว กรุณาเชื่อมต่ออินเทอร์เน็ตเพื่อโหลดใหม่'
    return true
  }
  return false
}

function syncSelectedLayout(h: StudentReviewHome | undefined, activeSongId?: number): void {
  if (!h) {
    selectedLayoutId.value = 0
    return
  }
  const ids = Object.keys(h.seats)
    .map(Number)
    .filter((id) => Number.isFinite(id) && id > 0)
  if (!ids.length) {
    selectedLayoutId.value = 0
    return
  }
  if (activeSongId) {
    const matchedSong = h.songs.find((s) => s.id === activeSongId)
    if (matchedSong && ids.includes(matchedSong.layout_id)) {
      selectedLayoutId.value = matchedSong.layout_id
      return
    }
  }
  if (!ids.includes(selectedLayoutId.value)) {
    selectedLayoutId.value = ids[0]!
  }
}

function songScope(h: StudentReviewHome | undefined, id: number): string | undefined {
  const meta = h?.songs.find((s) => s.id === id)
  if (!h || !meta) return undefined
  return JSON.stringify([meta.layout_id, h.seat_keys?.[meta.layout_id] ?? h.seats[meta.layout_id], meta.release_id])
}

function matchesSongScope(h: StudentReviewHome, id: number, next: StudentReviewSheet): boolean {
  const meta = h.songs.find((s) => s.id === id)
  return !!meta &&
    (next.layout_id === undefined || next.layout_id === meta.layout_id) &&
    (next.my_seat_key === undefined || next.my_seat_key === h.seat_keys?.[meta.layout_id]) &&
    (next.release_id === undefined || next.release_id === meta.release_id)
}

function clampCueIndex(frameIndex: number, total: number): number {
  if (total <= 0) return 0
  return Math.max(0, Math.min(total - 1, Math.trunc(frameIndex)))
}

async function loadLiveTargetSong(
  poll: StudentLivePollState,
  purgeOldCache: boolean,
  isStalePoll: () => boolean,
): Promise<void> {
  const gen = ++generation
  const reqUserId = currentUserId()
  const reqSlug = slug.value
  stop()
  liveSync.invalidateOverview()
  if (reqUserId === null || !reqSlug) return
  if (purgeOldCache) {
    purgeProjectReviewCache(reqUserId, reqSlug)
    sheet.value = undefined
    index.value = 0
  }

  const isStale = () =>
    isStalePoll() || gen !== generation || currentUserId() !== reqUserId || slug.value !== reqSlug

  try {
    const freshHome = await fetchStudentReviewHome(reqSlug)
    if (isStale()) return
    home.value = freshHome
    syncSelectedLayout(freshHome, poll.song_id ?? undefined)
    const homeExpiry = writeReviewCache(reqUserId, reqSlug, 'home', freshHome)
    cacheExpiresAt.value = homeExpiry

    if (poll.is_active && poll.song_id !== null) {
      const nextSheet = await fetchStudentReviewSong(reqSlug, poll.song_id)
      if (isStale()) return
      if (
        !matchesSongScope(freshHome, poll.song_id, nextSheet) ||
        (nextSheet.layout_id !== undefined && nextSheet.layout_id !== poll.layout_id) ||
        nextSheet.release_id !== poll.release_id ||
        (nextSheet.my_seat_key !== undefined && nextSheet.my_seat_key !== poll.my_seat_key)
      ) {
        return
      }
      song.value = poll.song_id
      sheet.value = nextSheet
      index.value = clampCueIndex(poll.frame_index, nextSheet.cues.length)
      cacheExpiresAt.value = Math.min(
        homeExpiry,
        writeReviewCache(reqUserId, reqSlug, `song:${poll.song_id}`, nextSheet),
      )
    } else if (purgeOldCache) {
      song.value = 0
      sheet.value = undefined
      index.value = 0
    }
    offlineNotice.value = ''
    error.value = ''
  } catch (e) {
    if (isStale()) return
    if (isTerminalAuthError(e)) {
      clearReviewState(true, reqUserId, reqSlug)
      error.value = (e as Error).message
    }
  }
}

const liveSync = useStudentLiveSync({
  slug,
  currentUserId,
  selectedLayoutId,
  song,
  index,
  home,
  sheet,
  overview,
  checkCacheExpiry,
  onStopLocalPractice: stop,
  onApplyLiveCue: (poll) => {
    if (!sheet.value) return
    index.value = clampCueIndex(poll.frame_index, sheet.value.cues.length)
  },
  onReloadForRelease: (poll, isStalePoll) => loadLiveTargetSong(poll, false, isStalePoll),
  onSeatChanged: (poll, isStalePoll) => loadLiveTargetSong(poll, true, isStalePoll),
  onTerminalAuthError: (err, uid, targetSlug) => {
    clearReviewState(true, uid, targetSlug)
    error.value = (err as Error).message
  },
  onOverviewRevoked: async (reqUserId, reqSlug) => {
    const gen = generation
    const isStale = () =>
      gen !== generation || currentUserId() !== reqUserId || slug.value !== reqSlug
    try {
      const freshHome = await fetchStudentReviewHome(reqSlug)
      if (isStale()) return
      home.value = freshHome
      const homeExpiry = writeReviewCache(reqUserId, reqSlug, 'home', freshHome)
      cacheExpiresAt.value = homeExpiry
    } catch (e) {
      if (isStale()) return
      if (isTerminalAuthError(e)) {
        clearReviewState(true, reqUserId, reqSlug)
        error.value = (e as Error).message
      }
    }
  },
})

async function open(id: number) {
  const gen = ++generation
  const reqUserId = currentUserId()
  const reqSlug = slug.value
  stop()
  liveSync.invalidateOverview('')
  error.value = ''
  offlineNotice.value = ''
  sheet.value = undefined
  overview.value = undefined
  index.value = 0
  song.value = id

  purgeLegacyReviewV1Keys()
  if (reqUserId === null || !reqSlug) {
    clearReviewState(false)
    return
  }
  const isStale = () =>
    gen !== generation || currentUserId() !== reqUserId || slug.value !== reqSlug

  let freshHome: StudentReviewHome | undefined
  try {
    freshHome = await fetchStudentReviewHome(reqSlug)
    if (isStale()) return
    let next: StudentReviewSheet | undefined
    if (id) {
      next = await fetchStudentReviewSong(reqSlug, id)
      if (isStale()) return
      if (!matchesSongScope(freshHome, id, next)) {
        clearReviewState(true)
        return
      }
    }
    home.value = freshHome
    syncSelectedLayout(freshHome, id)
    sheet.value = next
    const homeExpiry = writeReviewCache(reqUserId, reqSlug, 'home', freshHome)
    cacheExpiresAt.value = next
      ? Math.min(homeExpiry, writeReviewCache(reqUserId, reqSlug, `song:${id}`, next))
      : homeExpiry
  } catch (e) {
    if (isStale()) return
    if (isTerminalAuthError(e)) {
      clearReviewState(true, reqUserId, reqSlug)
      error.value = (e as Error).message
      return
    }
    if (isCacheFallbackAllowed(e)) {
      const cachedHome = readReviewCache<StudentReviewHome>(reqUserId, reqSlug, 'home')
      const cachedSong = id
        ? readReviewCache<StudentReviewSheet>(reqUserId, reqSlug, `song:${id}`)
        : null
      if (cachedHome && (!id || (cachedSong &&
        (!freshHome || songScope(freshHome, id) === songScope(cachedHome.value, id)) &&
        matchesSongScope(cachedHome.value, id, cachedSong.value)))) {
        home.value = freshHome ?? cachedHome.value
        syncSelectedLayout(home.value, id)
        if (cachedSong) sheet.value = cachedSong.value
        cacheExpiresAt.value = cachedSong
          ? Math.min(cachedHome.expiresAt, cachedSong.expiresAt)
          : cachedHome.expiresAt
        offlineNotice.value = 'กำลังแสดงข้อมูลที่บันทึกไว้ในเครื่อง (ไม่สามารถเชื่อมต่อเซิร์ฟเวอร์ได้)'
        return
      }
      clearReviewState(true, reqUserId, reqSlug)
      error.value = (e as Error).message
      return
    }
    error.value = (e as Error).message
  }
}

function canRevalidateReview(): boolean {
  return !liveSync.liveFollowEnabled.value || liveSync.liveState.value?.is_active === false
}

async function revalidate() {
  checkCacheExpiry()
  if (!canRevalidateReview()) return
  if (typeof navigator !== 'undefined' && navigator.onLine === false) return
  let gen = generation
  const attempt = ++revalidation
  const reqUserId = currentUserId()
  const reqSlug = slug.value
  const reqSong = song.value
  if (reqUserId === null || !reqSlug) return

  const isStale = () =>
    gen !== generation ||
    attempt !== revalidation ||
    currentUserId() !== reqUserId ||
    slug.value !== reqSlug ||
    !canRevalidateReview()

  try {
    const h = await fetchStudentReviewHome(reqSlug)
    if (isStale()) return
    const scope = songScope(h, reqSong)
    if (
      reqSong &&
      (!scope ||
        scope !== songScope(home.value, reqSong) ||
        (sheet.value && !matchesSongScope(h, reqSong, sheet.value)))
    ) {
      if (liveSync.liveFollowEnabled.value) {
        purgeProjectReviewCache(reqUserId, reqSlug)
        liveSync.invalidateOverview()
        sheet.value = undefined
        index.value = 0
      } else {
        clearReviewState(true)
        gen = generation
      }
      if (!scope) song.value = 0
    }

    home.value = h
    syncSelectedLayout(h, reqSong)
    const homeExpiry = writeReviewCache(reqUserId, reqSlug, 'home', h)
    if (!sheet.value) cacheExpiresAt.value = homeExpiry
    if (!h.songs.find((s) => s.id === reqSong)?.overview_enabled) {
      liveSync.invalidateOverview()
    }
    if (scope) {
      const next = await fetchStudentReviewSong(reqSlug, reqSong)
      if (isStale()) return
      if (!matchesSongScope(h, reqSong, next)) {
        clearReviewState(true)
        return
      }
      sheet.value = next
      index.value = Math.min(index.value, Math.max(0, next.cues.length - 1))
      cacheExpiresAt.value = Math.min(homeExpiry, writeReviewCache(reqUserId, reqSlug, `song:${reqSong}`, next))
    }
    offlineNotice.value = ''
    error.value = ''
  } catch (e) {
    if (isStale()) return
    if (isTerminalAuthError(e)) {
      clearReviewState(true, reqUserId, reqSlug)
      error.value = (e as Error).message
    }
  }
}

async function toggleOverview() {
  if (checkCacheExpiry()) return
  if (overview.value) {
    liveSync.invalidateOverview('')
    return
  }
  const gen = generation
  const reqUserId = currentUserId()
  const reqSlug = slug.value
  const reqSong = song.value
  const reqReleaseId = sheet.value?.release_id ?? null
  const reqSeatKey = sheet.value?.my_seat_key ?? null
  if (reqUserId === null || !reqSlug || !reqSong) return

  const isStale = () =>
    gen !== generation ||
    currentUserId() !== reqUserId ||
    slug.value !== reqSlug ||
    song.value !== reqSong ||
    (sheet.value?.release_id ?? null) !== reqReleaseId ||
    (sheet.value?.my_seat_key ?? null) !== reqSeatKey

  try {
    const result = await fetchStudentReviewOverview(reqSlug, reqSong)
    if (isStale() || !activeSongMeta.value?.overview_enabled) return
    if (
      (result.release_id !== undefined && reqReleaseId !== null && result.release_id !== reqReleaseId) ||
      (result.my_seat !== undefined && reqSeatKey !== null && result.my_seat !== reqSeatKey)
    ) {
      return
    }
    overview.value = result
  } catch (e) {
    if (isStale()) return
    if (isTerminalAuthError(e)) {
      clearReviewState(true, reqUserId, reqSlug)
    }
    error.value = (e as Error).message
  }
}

function go(i: number) {
  if (checkCacheExpiry()) return
  if (liveSync.liveFollowEnabled.value) return
  stop()
  index.value = i
}

function scheduleNextPracticeCue() {
  if (!playing.value || !sheet.value || !current.value) return
  const durationMs = computeCueDurationMs(
    sheet.value.cues,
    index.value,
    sheet.value.bpm,
    sheet.value.timing_mode ?? 'legacy',
    playbackRate.value,
  )
  timer = setTimeout(() => {
    if (checkCacheExpiry() || !playing.value || !sheet.value || !current.value) return
    const cues = sheet.value.cues
    let next = index.value + 1
    if (loop.value && (next >= cues.length || cues[next]!.line !== current.value.line)) {
      next = index.value
      while (next > 0 && cues[next - 1]!.line === current.value.line) next--
    }
    if (next >= cues.length) {
      stop()
      return
    }
    index.value = next
    scheduleNextPracticeCue()
  }, durationMs)
}

async function play() {
  if (checkCacheExpiry()) return
  if (liveSync.liveFollowEnabled.value) return
  if (!sheet.value || !current.value) return
  playing.value = true
  if (metronomeEnabled.value) {
    if (!metronome) {
      metronome = new LookaheadMetronome({
        bpm: sheet.value.bpm,
        meter: sheet.value.meter,
        playbackRate: playbackRate.value,
        onAudioStateChange: (s) => {
          metronomeAudioState.value = s
        },
      })
    } else {
      metronome.setTempo(sheet.value.bpm, sheet.value.meter)
      metronome.setPlaybackRate(playbackRate.value)
    }
    metronomeAudioState.value = await metronome.start(0)
    if (!playing.value) return
  }
  scheduleNextPracticeCue()
}

function setSpeed(rate: PracticeSpeed) {
  playbackRate.value = rate
  if (metronome) {
    metronome.setPlaybackRate(rate)
  }
  if (playing.value) {
    clearTimeout(timer)
    scheduleNextPracticeCue()
  }
}

async function unlockMetronomeAudio() {
  if (!metronome) return
  const ok = await metronome.unlockAudio()
  if (ok) metronomeAudioState.value = 'running'
}

function onSelectLayout(nextLid: number) {
  selectedLayoutId.value = nextLid
  if (song.value && activeSongMeta.value && activeSongMeta.value.layout_id !== nextLid) {
    void open(0)
  }
}

function moveColor(m: Move): string {
  if (m.appearance) return m.appearance
  const eq = activeEquipment.value.find((g) => g.item === m.item && g.hand === m.hand)
  if (eq && m.state && eq.states[m.state]) return eq.states[m.state]!
  return ''
}

function kindBadgeClass(kind: string): string {
  if (kind === 'กลองเปลี่ยนเพลง') return 'sr-kind--transition'
  if (kind === 'กลอง') return 'sr-kind--drum'
  if (kind === 'คำร้อง') return 'sr-kind--lyric'
  return 'sr-kind--count'
}

function onVisibilityChange() {
  if (typeof document !== 'undefined' && document.visibilityState === 'visible') {
    void revalidate()
  }
}

function onOnline() {
  void revalidate()
}

function onStorage(event: StorageEvent) {
  if (event.key !== null && event.key !== ACTIVE_USER_KEY) return
  if (localStorage.getItem(ACTIVE_USER_KEY) === String(authStore.user?.id)) return
  browserSessionChanged = true
  clearReviewState(false)
}

watch(metronomeEnabled, (enabled) => {
  if (!enabled && metronome) {
    metronome.stop()
  }
})

watch(
  [slug, () => authStore.user?.id, () => authStore.isAuthenticated],
  ([nextSlug, nextUserId], previous) => {
    if (nextUserId !== previous?.[1]) browserSessionChanged = false
    clearReviewState(false)
    if (currentUserId() !== null && nextSlug) {
      void open(0)
    }
  },
  { immediate: true },
)

watch(cacheExpiresAt, (expiresAt) => {
  clearTimeout(expiryTimer)
  if (expiresAt !== null) {
    expiryTimer = setTimeout(checkCacheExpiry, Math.max(0, expiresAt - Date.now()))
  }
})

watch(
  [() => liveSync.liveState.value?.is_active, () => liveSync.liveState.value?.seq],
  ([isActive]) => {
    if (isActive === false && song.value) void revalidate()
  },
)

onMounted(() => {
  purgeLegacyReviewV1Keys()
  if (typeof document !== 'undefined') {
    document.addEventListener('visibilitychange', onVisibilityChange)
  }
  if (typeof window !== 'undefined') {
    window.addEventListener('online', onOnline)
    window.addEventListener('storage', onStorage)
  }
  revalidateTimer = setInterval(() => {
    void revalidate()
  }, REVALIDATE_INTERVAL_MS)
})

onBeforeUnmount(() => {
  generation++
  stop()
  if (metronome) {
    metronome.dispose()
    metronome = null
  }
  if (typeof document !== 'undefined') {
    document.removeEventListener('visibilitychange', onVisibilityChange)
  }
  if (typeof window !== 'undefined') {
    window.removeEventListener('online', onOnline)
    window.removeEventListener('storage', onStorage)
  }
  clearInterval(revalidateTimer)
  clearTimeout(expiryTimer)
  void wakeLock.disable()
})

const print = () => window.print()
</script>

<template>
  <div class="stand-root sr-shell">
    <main class="sr-main">
      <header class="sr-header">
        <div>
          <p class="sr-kicker">ทบทวนแสตนเชียร์</p>
          <h1 class="sr-title">{{ home?.name || 'ทบทวนแสตนเชียร์' }}</h1>
        </div>
        <div v-if="home && Object.keys(home.seats).length" class="sr-seat-pill">
          ที่นั่งของฉัน · {{ Object.values(home.seats).join(' / ') }}
        </div>
      </header>

      <p v-if="error" role="status" class="sr-alert sr-alert--err">{{ error }}</p>
      <p v-if="offlineNotice" role="status" class="sr-alert sr-alert--warn">{{ offlineNotice }}</p>
      <p v-if="liveSync.overviewNotice.value" role="status" class="sr-alert sr-alert--warn">
        {{ liveSync.overviewNotice.value }}
      </p>

      <section v-if="home && !Object.keys(home.seats).length" class="st-panel sr-empty-box">
        <p>รอสตาฟจัดที่นั่งให้คุณ</p>
      </section>

      <!-- Live Sync & Multi-Layout Bar -->
      <section
        v-if="home && Object.keys(home.seats).length"
        class="st-panel sr-live-bar sr-no-print"
        aria-label="โหมดซ้อมสดและผังที่นั่ง"
      >
        <div class="sr-live-row">
          <label v-if="layoutEntries.length > 1" class="sr-field sr-layout-field">
            <span>ผังที่นั่ง</span>
            <select
              aria-label="เลือกผังที่นั่ง"
              :value="selectedLayoutId"
              @change="onSelectLayout(Number(($event.target as HTMLSelectElement).value))"
            >
              <option v-for="entry in layoutEntries" :key="entry.id" :value="entry.id">
                ผัง #{{ entry.id }} · ที่นั่ง {{ entry.seatLabel }}
              </option>
            </select>
          </label>

          <button
            type="button"
            class="st-btn"
            :class="liveSync.liveFollowEnabled.value ? 'st-btn--solid' : 'st-btn--outline'"
            :aria-pressed="liveSync.liveFollowEnabled.value"
            data-testid="live-follow-toggle"
            @click="liveSync.toggleLiveFollow()"
          >
            <i class="bi bi-broadcast" aria-hidden="true" />
            {{ liveSync.liveFollowEnabled.value ? 'กำลังตามคิวซ้อมสด (ปิด)' : 'ตามคิวซ้อมสด' }}
          </button>

          <button
            v-if="wakeLock.supported"
            type="button"
            class="st-btn st-btn--outline st-btn--sm"
            :aria-pressed="wakeLock.active.value"
            @click="void wakeLock.toggle()"
          >
            {{ wakeLock.active.value ? 'กันจอดับ: เปิด' : 'กันจอดับ' }}
          </button>
        </div>

        <div
          v-if="liveSync.liveFollowEnabled.value && liveSync.liveStale.value"
          class="sr-alert sr-alert--warn sr-live-banner"
          role="status"
          data-testid="live-stale-banner"
        >
          <span>{{ liveSync.liveNotice.value }}</span>
          <button
            type="button"
            class="st-btn st-btn--outline st-btn--sm"
            @click="liveSync.disableLiveFollow()"
          >
            สลับไปซ้อมเอง
          </button>
        </div>

        <p
          v-else-if="liveSync.liveFollowEnabled.value && liveSync.liveConnectionLost.value"
          class="sr-alert sr-alert--warn"
          role="status"
        >
          ขาดการเชื่อมต่อชั่วคราว กำลังเชื่อมต่อซ้อมสดใหม่…
        </p>

        <p
          v-else-if="liveSync.liveFollowEnabled.value && liveSync.liveNotice.value"
          class="sr-muted"
          role="status"
        >
          {{ liveSync.liveNotice.value }}
        </p>

        <p v-else-if="liveSync.liveFollowEnabled.value" class="sr-live-ok" role="status">
          กำลังตามคิวซ้อมสดจากผู้กำกับ (ปิดตัวเดินเวลาอัตโนมัติในเครื่องแล้ว)
        </p>
      </section>

      <!-- Gear Checklist -->
      <section v-if="activeEquipment.length" class="st-panel sr-gear-panel">
        <h2 class="st-panel-title">อุปกรณ์ที่ต้องเตรียมประจำที่นั่ง</h2>
        <div class="sr-gear-list">
          <div v-for="(g, i) in activeEquipment" :key="i" class="sr-gear-item">
            <span class="sr-hand-tag">มือ{{ g.hand }}</span>
            <strong>{{ g.item }}</strong>
            <span class="sr-gear-kind">({{ g.kind }})</span>
            <span
              v-for="(col, face) in g.states"
              :key="face"
              class="sr-face-pill"
            >
              <span class="sr-dot" :style="{ backgroundColor: col }" />
              {{ face }}
            </span>
          </div>
        </div>
      </section>

      <!-- Song Picker -->
      <section v-if="home && Object.keys(home.seats).length" class="st-panel sr-picker sr-no-print">
        <p v-if="!visibleSongs.length" class="sr-muted">ยังไม่มีเพลงเผยแพร่</p>
        <div class="sr-picker-row">
          <label class="sr-field">
            <span>ใบเพลง</span>
            <select
              aria-label="ใบเพลง"
              :value="song"
              :disabled="liveSync.liveFollowEnabled.value"
              @change="open(Number(($event.target as HTMLSelectElement).value))"
            >
              <option :value="0">เลือกเพลง</option>
              <option v-for="s in visibleSongs" :key="s.id" :value="s.id">{{ s.title }}</option>
            </select>
          </label>
          <button
            type="button"
            class="st-btn st-btn--outline"
            :disabled="liveSync.liveFollowEnabled.value"
            @click="open(song)"
          >
            โหลดล่าสุด
          </button>
        </div>
      </section>

      <!-- Active Song Practice / Live View -->
      <article v-if="sheet && current" class="sr-article">
        <section class="st-panel sr-now-card">
          <div class="sr-song-head">
            <div>
              <h2 class="sr-song-title">{{ sheet.title }}</h2>
              <p class="sr-muted">
                {{ sheet.bpm }} BPM · จังหวะ {{ sheet.meter }} · คิว {{ index + 1 }} /
                {{ sheet.cues.length }}
                <template v-if="sheet.seat_label"> · ที่นั่ง {{ sheet.seat_label }}</template>
              </p>
            </div>
            <label class="sr-jump sr-no-print">
              <span>ข้ามไปยังคิว</span>
              <select
                :value="index"
                :disabled="liveSync.liveFollowEnabled.value"
                @change="go(Number(($event.target as HTMLSelectElement).value))"
              >
                <option
                  v-for="entry in filteredCueEntries"
                  :key="entry.cueIndex"
                  :value="entry.cueIndex"
                >
                  {{ entry.cueIndex + 1 }} {{ entry.cue.signal }}
                </option>
              </select>
            </label>
          </div>

          <div class="sr-signal-box">
            <span class="sr-kind" :class="kindBadgeClass(current.kind)">{{ current.kind }}</span>
            <h3 class="sr-signal-heading">{{ current.kind }} · {{ current.signal }}</h3>
            <p v-if="current.line && sheet.lyrics[current.line - 1]" class="sr-lyric-line">
              <template
                v-for="(seg, si) in highlightLyricParts(sheet.lyrics[current.line - 1]!, current.highlight)"
                :key="si"
              >
                <mark v-if="seg.highlighted">{{ seg.text }}</mark>
                <span v-else>{{ seg.text }}</span>
              </template>
            </p>
          </div>

          <!-- Action / Hands Display -->
          <div class="sr-action-box">
            <template v-if="current.moves.length">
              <div v-for="(m, mi) in current.moves" :key="mi" class="sr-move-card">
                <span
                  v-if="moveColor(m)"
                  class="sr-move-swatch"
                  :style="{ backgroundColor: moveColor(m) }"
                />
                <div class="sr-move-body">
                  <div class="sr-move-main">{{ describe(m) }}</div>
                  <div class="sr-move-sub">
                    {{ m.visible === false ? 'ซ่อน/เก็บอุปกรณ์หลังทำท่า' : 'แสดงให้เห็นชัดเจน' }}
                  </div>
                </div>
              </div>
            </template>
            <div v-else class="sr-hold-card">
              <strong>{{ current.held.length ? 'ค้างท่าเดิม' : 'รอสัญญาณ' }}</strong>
              <p v-if="current.held.length" class="sr-muted">
                {{ current.held.map(describe).join(' / ') }}
              </p>
            </div>

            <div class="sr-timing-row">
              <span>{{ current.beats }} จังหวะ</span>
              <span>
                ค้างถึง:
                <strong>
                  {{
                    current.until
                      ? `คิว ${current.until} · ${sheet.cues[current.until - 1]?.signal}`
                      : 'จบเพลง'
                  }}
                </strong>
              </span>
            </div>
          </div>

          <!-- Next Cue Preview -->
          <div v-if="nextCue" class="sr-next-box">
            <span class="sr-next-label">ถัดไป (คิว {{ index + 2 }}):</span>
            <strong>{{ nextCue.signal }}</strong>
            <span>—</span>
            <span>
              {{ nextCue.moves.length ? nextCue.moves.map(describe).join(' / ') : 'ค้างท่าเดิม' }}
            </span>
          </div>

          <!-- Playback Controls -->
          <div class="sr-controls sr-no-print">
            <button
              type="button"
              class="st-btn st-btn--outline"
              :disabled="liveSync.liveFollowEnabled.value || index === 0"
              @click="go(index - 1)"
            >
              ก่อนหน้า
            </button>
            <button
              type="button"
              class="st-btn st-btn--solid"
              :disabled="liveSync.liveFollowEnabled.value"
              @click="playing ? stop() : void play()"
            >
              {{ playing ? 'หยุด' : 'เล่นตามจังหวะ' }}
            </button>
            <button
              type="button"
              class="st-btn st-btn--outline"
              :disabled="liveSync.liveFollowEnabled.value || index === sheet.cues.length - 1"
              @click="go(index + 1)"
            >
              ถัดไป
            </button>
            <label class="sr-loop">
              <input v-model="loop" type="checkbox" :disabled="liveSync.liveFollowEnabled.value" />
              วนท่อนนี้
            </label>
            <label class="sr-loop">
              <input
                v-model="metronomeEnabled"
                type="checkbox"
                :disabled="liveSync.liveFollowEnabled.value"
              />
              เสียงเมโทรนอม
            </label>
            <button
              v-if="metronomeEnabled && metronomeAudioState === 'suspended'"
              type="button"
              class="st-btn st-btn--outline st-btn--sm"
              @click="void unlockMetronomeAudio()"
            >
              🔇 แตะเพื่อเปิดเสียงเคาะจังหวะ
            </button>
            <button
              v-if="activeSongMeta?.overview_enabled"
              type="button"
              class="st-btn st-btn--outline"
              @click="void toggleOverview()"
            >
              {{ overview ? 'ปิดภาพ' : 'ดูภาพทั้งแสตน' }}
            </button>
            <button
              v-if="
                !liveSync.liveFollowEnabled.value &&
                visibleSongs.length > 0 &&
                index === sheet.cues.length - 1 &&
                visibleSongs.findIndex((s) => s.id === song) >= 0 &&
                visibleSongs.findIndex((s) => s.id === song) < visibleSongs.length - 1
              "
              type="button"
              class="st-btn st-btn--solid"
              @click="open(visibleSongs[visibleSongs.findIndex((s) => s.id === song) + 1]!.id)"
            >
              ทวนเพลงถัดไป
            </button>
          </div>

          <!-- Practice Speed Selector (0.5x .. 1.15x) -->
          <div class="sr-speed-row sr-no-print" role="group" aria-label="ความเร็วซ้อม">
            <span class="sr-muted">ความเร็วซ้อม:</span>
            <button
              v-for="rate in PRACTICE_SPEED_OPTIONS"
              :key="rate"
              type="button"
              class="sr-speed-btn st-mono"
              :class="{ 'sr-speed-btn--active': playbackRate === rate }"
              :disabled="liveSync.liveFollowEnabled.value"
              @click="setSpeed(rate)"
            >
              {{ rate }}x
            </button>
          </div>

          <!-- Full Stand Overview (only if staff enabled) -->
          <div v-if="overview" class="sr-overview" data-testid="student-overview-panel">
            <p class="sr-muted">ภาพรวมทั้งแสตน (มุมพี่สตาฟ · กรอบแดงคือตำแหน่งของคุณ)</p>
            <div
              class="sr-grid"
              :style="{ gridTemplateColumns: `repeat(${overview.cols}, 1fr)` }"
            >
              <span
                v-for="k in keys(overview)"
                :key="k"
                class="sr-cell"
                :class="{ 'sr-cell--mine': overview.my_seat === k }"
                :title="overview.frames[index]?.[k]"
                :style="swatch(overview.frames[index]?.[k])"
              />
            </div>
          </div>
        </section>

        <!-- Full Lyrics & Cue Sheet -->
        <section class="st-panel">
          <div class="sr-sheet-head">
            <h3 class="st-panel-title">ใบเพลงของฉัน</h3>
            <div class="sr-sheet-tools sr-no-print">
              <label class="sr-loop">
                <input v-model="onlyChangedCues" type="checkbox" />
                กรองเฉพาะคิวที่เปลี่ยน
              </label>
              <button type="button" class="st-btn st-btn--outline st-btn--sm" @click="print">
                พิมพ์
              </button>
            </div>
          </div>

          <div v-if="sheet.lyrics.length" class="sr-lyrics-list">
            <p v-for="(line, n) in sheet.lyrics" :key="n" class="sr-lyric-row">
              <button
                v-if="sheet.cues.some((c) => c.line === n + 1)"
                type="button"
                class="sr-lyric-btn"
                :class="{ 'sr-lyric-btn--active': current.line === n + 1 }"
                :disabled="liveSync.liveFollowEnabled.value"
                @click="go(sheet.cues.findIndex((c) => c.line === n + 1))"
              >
                {{ line }}
              </button>
              <span v-else>{{ line }}</span>
            </p>
          </div>

          <div v-if="onlyChangedCues && !filteredCueEntries.length" class="sr-empty-filter">
            <p>เพลงนี้ไม่มีคิวที่ต้องเปลี่ยนท่าสำหรับที่นั่งของคุณ (ค้างท่าตลอดเพลง)</p>
            <button
              type="button"
              class="st-btn st-btn--outline st-btn--sm"
              @click="onlyChangedCues = false"
            >
              แสดงทุกคิว
            </button>
          </div>

          <ol v-else class="sr-cue-ol">
            <li
              v-for="entry in filteredCueEntries"
              :key="entry.cueIndex"
              class="sr-cue-li"
              :class="{ 'sr-cue-li--active': entry.cueIndex === index }"
            >
              <button
                type="button"
                class="sr-cue-jump"
                :disabled="liveSync.liveFollowEnabled.value"
                @click="go(entry.cueIndex)"
              >
                <span class="sr-cue-num">{{ entry.cueIndex + 1 }}.</span>
                <strong>
                  {{ entry.cue.line ? sheet.lyrics[entry.cue.line - 1] : entry.cue.kind }} ·
                  {{ entry.cue.signal }}
                </strong>
              </button>
              <div class="sr-cue-desc">
                {{
                  entry.cue.moves.map(describe).join(' / ') ||
                  (entry.cue.held.length ? 'ค้างท่าเดิม' : 'รอสัญญาณ')
                }}
                · {{ entry.cue.beats }} จังหวะ
              </div>
            </li>
          </ol>
        </section>
      </article>
    </main>
  </div>
</template>

<style scoped>
.sr-shell {
  padding: 16px 12px 48px;
}
.sr-main {
  max-width: 48rem;
  margin: 0 auto;
  display: grid;
  gap: 14px;
}
.sr-header {
  display: flex;
  flex-wrap: wrap;
  justify-content: space-between;
  align-items: center;
  gap: 10px;
}
.sr-kicker {
  font-size: 12px;
  color: var(--st-text-2);
  margin: 0;
}
.sr-title {
  font-size: 22px;
  font-weight: 700;
  margin: 2px 0 0;
}
.sr-seat-pill {
  padding: 6px 14px;
  border-radius: 999px;
  background: var(--st-accent);
  color: var(--st-accent-ink);
  font-weight: 700;
  font-size: 14px;
}
.sr-alert {
  padding: 10px 12px;
  border-radius: var(--st-r-ctl);
  font-size: 13px;
  margin: 0;
}
.sr-alert--err {
  background: #fee2e2;
  color: #991b1b;
}
.sr-alert--warn {
  background: #fef3c7;
  color: #92400e;
}
.sr-live-bar {
  display: grid;
  gap: 8px;
}
.sr-live-row {
  display: flex;
  flex-wrap: wrap;
  align-items: flex-end;
  gap: 8px;
}
.sr-layout-field {
  flex: 1 1 180px;
}
.sr-live-banner {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
}
.sr-live-ok {
  font-size: 12px;
  font-weight: 600;
  color: var(--st-ok);
  margin: 0;
}
.sr-empty-box {
  text-align: center;
  padding: 24px;
  color: var(--st-text-2);
}
.sr-gear-list {
  display: grid;
  gap: 8px;
  margin-top: 8px;
}
.sr-gear-item {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 6px;
  font-size: 13px;
}
.sr-hand-tag {
  padding: 2px 8px;
  border-radius: 4px;
  background: var(--st-panel-2);
  border: 1px solid var(--st-line);
  font-weight: 600;
  font-size: 12px;
}
.sr-gear-kind {
  font-size: 12px;
  color: var(--st-text-2);
}
.sr-face-pill {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  padding: 1px 6px;
  border-radius: 999px;
  border: 1px solid var(--st-line);
  font-size: 11px;
}
.sr-dot {
  width: 10px;
  height: 10px;
  border-radius: 50%;
  border: 1px solid rgba(0, 0, 0, 0.2);
}
.sr-picker-row {
  display: flex;
  flex-wrap: wrap;
  align-items: flex-end;
  gap: 8px;
}
.sr-field {
  display: grid;
  gap: 4px;
  flex: 1 1 200px;
  font-size: 12px;
  color: var(--st-text-2);
}
.sr-field select,
.sr-jump select {
  padding: 8px 10px;
  font-size: 14px;
}
.sr-article {
  display: grid;
  gap: 14px;
}
.sr-song-head {
  display: flex;
  flex-wrap: wrap;
  justify-content: space-between;
  align-items: flex-start;
  gap: 10px;
}
.sr-song-title {
  font-size: 18px;
  font-weight: 700;
  margin: 0;
}
.sr-muted {
  font-size: 12px;
  color: var(--st-text-2);
  margin: 2px 0 0;
}
.sr-jump {
  display: grid;
  gap: 4px;
  font-size: 11px;
  color: var(--st-text-2);
}
.sr-signal-box {
  margin-top: 12px;
  padding: 12px;
  border-radius: var(--st-r-panel);
  background: var(--st-panel-2);
  border: 1px solid var(--st-line);
}
.sr-kind {
  display: inline-block;
  padding: 2px 8px;
  border-radius: 999px;
  font-size: 11px;
  font-weight: 600;
  margin-bottom: 4px;
}
.sr-kind--count {
  background: #e0e7ff;
  color: #3730a3;
}
.sr-kind--lyric {
  background: #dcfce7;
  color: #166534;
}
.sr-kind--drum {
  background: #fef3c7;
  color: #92400e;
}
.sr-kind--transition {
  background: #fee2e2;
  color: #991b1b;
}
.sr-signal-heading {
  font-size: 20px;
  font-weight: 700;
  margin: 2px 0 0;
}
.sr-lyric-line {
  margin: 6px 0 0;
  font-size: 16px;
}
.sr-lyric-line mark {
  background: #fde047;
  color: #1f2328;
  padding: 0 3px;
  border-radius: 3px;
}
.sr-action-box {
  margin-top: 12px;
  display: grid;
  gap: 8px;
}
.sr-move-card {
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 10px 12px;
  border-radius: var(--st-r-ctl);
  border: 1px solid var(--st-line);
  background: var(--st-panel);
}
.sr-move-swatch {
  width: 24px;
  height: 24px;
  border-radius: 6px;
  border: 1px solid rgba(0, 0, 0, 0.2);
  flex-shrink: 0;
}
.sr-move-main {
  font-size: 15px;
  font-weight: 700;
}
.sr-move-sub {
  font-size: 12px;
  color: var(--st-text-2);
}
.sr-hold-card {
  padding: 10px 12px;
  border-radius: var(--st-r-ctl);
  border: 1px dashed var(--st-line-strong);
  background: var(--st-panel-2);
}
.sr-timing-row {
  display: flex;
  flex-wrap: wrap;
  justify-content: space-between;
  gap: 8px;
  font-size: 12px;
  color: var(--st-text-2);
}
.sr-next-box {
  margin-top: 10px;
  padding: 8px 10px;
  border-radius: var(--st-r-ctl);
  background: var(--st-panel-2);
  font-size: 13px;
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
}
.sr-next-label {
  color: var(--st-text-2);
}
.sr-controls {
  margin-top: 12px;
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 8px;
}
.sr-loop {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  font-size: 13px;
  color: var(--st-text-2);
}
.sr-speed-row {
  margin-top: 10px;
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 6px;
}
.sr-speed-btn {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  min-height: 44px;
  min-width: 44px;
  padding: 8px 12px;
  border-radius: var(--st-r-ctl);
  border: 1px solid var(--st-line-strong);
  font-size: 13px;
  color: var(--st-text-2);
}
.sr-speed-btn--active {
  background: var(--st-accent);
  border-color: var(--st-accent);
  color: var(--st-accent-ink);
  font-weight: 600;
}
.sr-speed-btn:disabled {
  opacity: 0.5;
  cursor: not-allowed;
}
.sr-overview {
  margin-top: 12px;
  display: grid;
  gap: 6px;
}
.sr-grid {
  display: grid;
  gap: 2px;
  padding: 6px;
  border-radius: var(--st-r-ctl);
  border: 1px solid var(--st-line);
  background: var(--st-panel-2);
}
.sr-cell {
  aspect-ratio: 1;
  border-radius: 2px;
  background: var(--st-panel);
  border: 1px solid var(--st-line);
}
.sr-cell--mine {
  outline: 2px solid var(--st-accent);
  outline-offset: -1px;
}
.sr-sheet-head {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  margin-bottom: 10px;
}
.sr-sheet-tools {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 10px;
}
.sr-lyrics-list {
  display: grid;
  gap: 4px;
  margin-bottom: 12px;
}
.sr-lyric-row {
  margin: 0;
  font-size: 13px;
}
.sr-lyric-btn {
  text-align: left;
  padding: 2px 6px;
  border-radius: 4px;
}
.sr-lyric-btn--active {
  background: rgba(185, 28, 28, 0.1);
  color: var(--st-accent);
  font-weight: 600;
}
.sr-empty-filter {
  padding: 16px;
  text-align: center;
  display: grid;
  gap: 8px;
  justify-items: center;
  color: var(--st-text-2);
  font-size: 13px;
}
.sr-cue-ol {
  list-style: none;
  padding: 0;
  margin: 0;
  display: grid;
  gap: 6px;
}
.sr-cue-li {
  padding: 8px 10px;
  border-radius: var(--st-r-ctl);
  border: 1px solid var(--st-line);
}
.sr-cue-li--active {
  border-color: var(--st-accent);
  background: rgba(185, 28, 28, 0.06);
}
.sr-cue-jump {
  display: flex;
  gap: 6px;
  text-align: left;
  width: 100%;
  font-size: 13px;
}
.sr-cue-num {
  color: var(--st-text-2);
}
.sr-cue-desc {
  margin-top: 4px;
  font-size: 12px;
  color: var(--st-text-2);
}
@media print {
  .sr-no-print {
    display: none !important;
  }
}
</style>
