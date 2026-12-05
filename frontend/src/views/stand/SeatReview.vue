<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { useRoute } from 'vue-router'
import '@/styles/stand.css'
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
const home = ref<StudentReviewHome>()
const sheet = ref<StudentReviewSheet>()
const song = ref(0)
const index = ref(0)
const playing = ref(false)
const overview = ref<StudentOverviewPayload>()
const error = ref('')
const offlineNotice = ref('')
const loop = ref(false)
const cacheExpiresAt = ref<number | null>(null)

const slug = computed(() => String(route.params.slug || ''))
const current = computed(() => sheet.value?.cues[index.value])
const nextCue = computed(() => sheet.value?.cues[index.value + 1])

const activeSongMeta = computed(() => home.value?.songs.find((s) => s.id === song.value))
const activeEquipment = computed<SeatEquipmentSummary[]>(() => {
  if (sheet.value?.equipment?.length) return sheet.value.equipment
  const lid = activeSongMeta.value?.layout_id
  if (lid && home.value?.equipment?.[lid]) return home.value.equipment[lid]!
  const all = Object.values(home.value?.equipment ?? {})
  return all[0] ?? []
})

let timer: ReturnType<typeof setTimeout> | undefined
let revalidateTimer: ReturnType<typeof setInterval> | undefined
let expiryTimer: ReturnType<typeof setTimeout> | undefined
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
}

function clearReviewState(purgeSlugCache: boolean, targetUserId?: number | null, targetSlug?: string) {
  generation++
  stop()
  home.value = undefined
  sheet.value = undefined
  overview.value = undefined
  offlineNotice.value = ''
  cacheExpiresAt.value = null
  index.value = 0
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

async function open(id: number) {
  const gen = ++generation
  const reqUserId = currentUserId()
  const reqSlug = slug.value
  stop()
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

async function revalidate() {
  checkCacheExpiry()
  if (typeof navigator !== 'undefined' && navigator.onLine === false) return
  let gen = generation
  const attempt = ++revalidation
  const reqUserId = currentUserId()
  const reqSlug = slug.value
  const reqSong = song.value
  if (reqUserId === null || !reqSlug) return

  const isStale = () =>
    gen !== generation || currentUserId() !== reqUserId || slug.value !== reqSlug

  try {
    const h = await fetchStudentReviewHome(reqSlug)
    if (isStale() || attempt !== revalidation) return
    const scope = songScope(h, reqSong)
    if (reqSong && scope !== songScope(home.value, reqSong)) {
      clearReviewState(true)
      gen = generation
    }

    home.value = h
    const homeExpiry = writeReviewCache(reqUserId, reqSlug, 'home', h)
    if (!sheet.value) cacheExpiresAt.value = homeExpiry
    if (!h.songs.find((s) => s.id === reqSong)?.overview_enabled) overview.value = undefined
    if (scope) {
      const next = await fetchStudentReviewSong(reqSlug, reqSong)
      if (isStale() || attempt !== revalidation) return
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
    overview.value = undefined
    return
  }
  const gen = generation
  const reqUserId = currentUserId()
  const reqSlug = slug.value
  if (reqUserId === null || !reqSlug) return

  const isStale = () =>
    gen !== generation || currentUserId() !== reqUserId || slug.value !== reqSlug

  try {
    const result = await fetchStudentReviewOverview(reqSlug, song.value)
    if (isStale() || !activeSongMeta.value?.overview_enabled) return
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
  stop()
  index.value = i
}

function play() {
  if (checkCacheExpiry()) return
  if (!sheet.value || !current.value) return
  playing.value = true
  timer = setTimeout(
    () => {
      if (checkCacheExpiry() || !sheet.value || !current.value) return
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
      play()
    },
    (60000 * current.value.beats) / sheet.value.bpm,
  )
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

onMounted(() => {
  purgeLegacyReviewV1Keys()
  if (typeof document !== 'undefined') {
    document.addEventListener('visibilitychange', onVisibilityChange)
  }
  if (typeof window !== 'undefined') {
    window.addEventListener('online', onOnline)
    window.addEventListener('storage', onStorage)
  }
  revalidateTimer = setInterval(() => void revalidate(), REVALIDATE_INTERVAL_MS)
})

onBeforeUnmount(() => {
  generation++
  stop()
  if (typeof document !== 'undefined') {
    document.removeEventListener('visibilitychange', onVisibilityChange)
  }
  if (typeof window !== 'undefined') {
    window.removeEventListener('online', onOnline)
    window.removeEventListener('storage', onStorage)
  }
  clearInterval(revalidateTimer)
  clearTimeout(expiryTimer)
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

      <section v-if="home && !Object.keys(home.seats).length" class="st-panel sr-empty-box">
        <p>รอสตาฟจัดที่นั่งให้คุณ</p>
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
        <p v-if="!home.songs.length" class="sr-muted">ยังไม่มีเพลงเผยแพร่</p>
        <div class="sr-picker-row">
          <label class="sr-field">
            <span>ใบเพลง</span>
            <select
              aria-label="ใบเพลง"
              :value="song"
              @change="open(Number(($event.target as HTMLSelectElement).value))"
            >
              <option :value="0">เลือกเพลง</option>
              <option v-for="s in home.songs" :key="s.id" :value="s.id">{{ s.title }}</option>
            </select>
          </label>
          <button type="button" class="st-btn st-btn--outline" @click="open(song)">
            โหลดล่าสุด
          </button>
        </div>
      </section>

      <!-- Active Song Practice View -->
      <article v-if="sheet && current" class="sr-article">
        <section class="st-panel sr-now-card">
          <div class="sr-song-head">
            <div>
              <h2 class="sr-song-title">{{ sheet.title }}</h2>
              <p class="sr-muted">
                {{ sheet.bpm }} BPM · จังหวะ {{ sheet.meter }} · คิว {{ index + 1 }} /
                {{ sheet.cues.length }}
              </p>
            </div>
            <label class="sr-jump sr-no-print">
              <span>ข้ามไปยังคิว</span>
              <select :value="index" @change="go(Number(($event.target as HTMLSelectElement).value))">
                <option v-for="(c, i) in sheet.cues" :key="i" :value="i">
                  {{ i + 1 }} {{ c.signal }}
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
              :disabled="index === 0"
              @click="go(index - 1)"
            >
              ก่อนหน้า
            </button>
            <button type="button" class="st-btn st-btn--solid" @click="playing ? stop() : play()">
              {{ playing ? 'หยุด' : 'เล่นตามจังหวะ' }}
            </button>
            <button
              type="button"
              class="st-btn st-btn--outline"
              :disabled="index === sheet.cues.length - 1"
              @click="go(index + 1)"
            >
              ถัดไป
            </button>
            <label class="sr-loop">
              <input v-model="loop" type="checkbox" /> วนท่อนนี้
            </label>
            <button
              v-if="activeSongMeta?.overview_enabled"
              type="button"
              class="st-btn st-btn--outline"
              @click="toggleOverview"
            >
              {{ overview ? 'ปิดภาพ' : 'ดูภาพทั้งแสตน' }}
            </button>
            <button
              v-if="
                home &&
                index === sheet.cues.length - 1 &&
                home.songs.findIndex((s) => s.id === song) < home.songs.length - 1
              "
              type="button"
              class="st-btn st-btn--solid"
              @click="open(home!.songs[home!.songs.findIndex((s) => s.id === song) + 1]!.id)"
            >
              ทวนเพลงถัดไป
            </button>
          </div>

          <!-- Full Stand Overview (only if staff enabled) -->
          <div v-if="overview" class="sr-overview">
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
            <button type="button" class="st-btn st-btn--outline st-btn--sm sr-no-print" @click="print">
              พิมพ์
            </button>
          </div>

          <div v-if="sheet.lyrics.length" class="sr-lyrics-list">
            <p v-for="(line, n) in sheet.lyrics" :key="n" class="sr-lyric-row">
              <button
                v-if="sheet.cues.some((c) => c.line === n + 1)"
                type="button"
                class="sr-lyric-btn"
                :class="{ 'sr-lyric-btn--active': current.line === n + 1 }"
                @click="go(sheet.cues.findIndex((c) => c.line === n + 1))"
              >
                {{ line }}
              </button>
              <span v-else>{{ line }}</span>
            </p>
          </div>

          <ol class="sr-cue-ol">
            <li
              v-for="(c, i) in sheet.cues"
              :key="i"
              class="sr-cue-li"
              :class="{ 'sr-cue-li--active': i === index }"
            >
              <button type="button" class="sr-cue-jump" @click="go(i)">
                <span class="sr-cue-num">{{ i + 1 }}.</span>
                <strong>{{ c.line ? sheet.lyrics[c.line - 1] : c.kind }} · {{ c.signal }}</strong>
              </button>
              <div class="sr-cue-desc">
                {{
                  c.moves.map(describe).join(' / ') ||
                  (c.held.length ? 'ค้างท่าเดิม' : 'รอสัญญาณ')
                }}
                · {{ c.beats }} จังหวะ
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
  font-size: 18px;
  font-weight: 700;
  margin: 2px 0 4px;
}
.sr-lyric-line {
  font-size: 15px;
  margin: 4px 0 0;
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
  padding: 12px;
  border-radius: var(--st-r-panel);
  border: 2px solid var(--st-accent);
  background: #fff;
}
.sr-move-swatch {
  width: 36px;
  height: 36px;
  border-radius: 8px;
  border: 1px solid rgba(0, 0, 0, 0.2);
  flex-shrink: 0;
}
.sr-move-main {
  font-size: 16px;
  font-weight: 700;
}
.sr-move-sub {
  font-size: 12px;
  color: var(--st-text-2);
}
.sr-hold-card {
  padding: 12px;
  border-radius: var(--st-r-panel);
  border: 1px dashed var(--st-line-strong);
  background: var(--st-panel-2);
}
.sr-timing-row {
  display: flex;
  flex-wrap: wrap;
  justify-content: space-between;
  gap: 8px;
  font-size: 13px;
  color: var(--st-text-2);
}
.sr-next-box {
  margin-top: 12px;
  padding: 8px 10px;
  border-radius: var(--st-r-ctl);
  background: #f8fafc;
  border: 1px solid var(--st-line);
  font-size: 12px;
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
}
.sr-next-label {
  color: var(--st-text-2);
  font-weight: 600;
}
.sr-controls {
  margin-top: 14px;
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
}
.sr-overview {
  margin-top: 14px;
  padding-top: 12px;
  border-top: 1px solid var(--st-line);
}
.sr-grid {
  display: grid;
  gap: 2px;
  margin-top: 8px;
  max-width: 34rem;
}
.sr-cell {
  aspect-ratio: 1;
  border-radius: 2px;
  border: 1px solid rgba(0, 0, 0, 0.1);
}
.sr-cell--mine {
  outline: 2px solid var(--st-accent);
  outline-offset: -1px;
  transform: scale(1.1);
  z-index: 1;
}
.sr-sheet-head {
  display: flex;
  justify-content: space-between;
  align-items: center;
  margin-bottom: 10px;
}
.sr-lyrics-list {
  display: grid;
  gap: 4px;
  margin-bottom: 14px;
}
.sr-lyric-row {
  margin: 0;
  font-size: 14px;
}
.sr-lyric-btn {
  text-align: left;
  padding: 4px 8px;
  border-radius: 4px;
  background: var(--st-panel-2);
  border: 1px solid var(--st-line);
}
.sr-lyric-btn--active {
  border-color: var(--st-accent);
  background: #fef2f2;
  font-weight: 600;
}
.sr-cue-ol {
  list-style: none;
  padding: 0;
  margin: 0;
  display: grid;
  gap: 6px;
}
.sr-cue-li {
  padding: 8px;
  border-radius: var(--st-r-ctl);
  border: 1px solid var(--st-line);
}
.sr-cue-li--active {
  border-color: var(--st-accent);
  background: #fef2f2;
}
.sr-cue-jump {
  display: flex;
  gap: 6px;
  text-align: left;
  font-size: 13px;
}
.sr-cue-num {
  font-family: 'JetBrains Mono', monospace;
  color: var(--st-text-2);
}
.sr-cue-desc {
  font-size: 12px;
  color: var(--st-text-2);
  margin-top: 2px;
  padding-left: 20px;
}
@media print {
  .sr-no-print {
    display: none !important;
  }
}
</style>
