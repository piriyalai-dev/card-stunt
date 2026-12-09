<script setup lang="ts">
/**
 * 👁 ดูโพยรายที่นั่งในงาน (admin / designer / staff)
 *
 * ใช้หน้าตาเดียวกับฝั่งเด็ก (CueList + FocusMode + PlateGrid)
 * แต่เลือก แสตน / แถว / หลัก ได้จาก dropdown เผื่อกรณีน้องเน็ตไม่ดี
 */
import { computed, onMounted, onUnmounted, ref, watch } from 'vue'
import { useRoute } from 'vue-router'
import AppButton from '@/components/ui/AppButton.vue'
import AppCard from '@/components/ui/AppCard.vue'
import CueList from '@/components/viewer/CueList.vue'
import FocusMode from '@/components/viewer/FocusMode.vue'
import { useEventContext } from '@/composables/eventContext'
import { errorMessage } from '@/lib/format'
import { buildColOptions, buildRowOptions } from '@/lib/seatView'
import * as liveService from '@/services/live'
import * as rostersService from '@/services/rosters'
import { fetchAdminSeatView } from '@/services/staffSeats'
import * as standsService from '@/services/stands'
import { useAuthStore } from '@/stores/auth'
import type { RosterOut, StandOut } from '@/types/domain'
import type { AdminSeatView, ViewerMeta } from '@/types/public'

const route = useRoute()
const authStore = useAuthStore()
const ctx = useEventContext()
const event = ctx?.event

const stands = ref<StandOut[]>([])
const rosters = ref<RosterOut[]>([])
const quickQuery = ref('')
const selectedStandId = ref<number | null>(null)
const selectedRow = ref(0)
const selectedCol = ref(0)
const includeUnpublished = ref(false)

const seat = ref<AdminSeatView | null>(null)
const loadingStands = ref(false)
const loadingSeat = ref(false)
const error = ref('')

const view = ref<'list' | 'focus'>('list')
const focusIndex = ref(0)

// ── Live sync (opt-in polling ผ่าน endpoint admin CONTROL_LIVE) ───
const canControlLive = computed(() => authStore.hasPermission('CONTROL_LIVE'))
const followLive = ref(false)
const liveStuntId = ref<number | null>(null)
const liveActive = ref(false)
const liveConnected = ref(false)
let liveTimer: number | null = null
let seatSeq = 0

const eventId = computed(() => event?.value?.id ?? null)

const selectedStand = computed(
  () => stands.value.find((s) => s.id === selectedStandId.value) ?? null,
)
const rowOptions = computed(() =>
  selectedStand.value ? buildRowOptions(selectedStand.value) : [],
)
const colOptions = computed(() =>
  selectedStand.value ? buildColOptions(selectedStand.value, selectedRow.value) : [],
)

const quickMatches = computed(() => {
  const q = quickQuery.value.trim().toLowerCase()
  if (!q) return []
  return rosters.value
    .filter((r) => {
      const seatKey = `${r.row_label ?? ''}${r.seat_label ?? ''}`.toLowerCase()
      return (
        seatKey.includes(q.replace(/\s+/g, '')) ||
        [r.student_name, r.student_code, r.row_label, r.seat_label]
          .filter(Boolean)
          .some((v) => String(v).toLowerCase().includes(q))
      )
    })
    .slice(0, 8)
})

const canStepPrev = computed(() => {
  if (!selectedStand.value) return false
  return selectedRow.value > 0 || selectedCol.value > 0
})

const canStepNext = computed(() => {
  const st = selectedStand.value
  if (!st) return false
  return selectedRow.value < st.rows - 1 || selectedCol.value < st.cols - 1
})

function stepSeat(delta: -1 | 1): void {
  const st = selectedStand.value
  if (!st || st.rows <= 0 || st.cols <= 0) return
  let r = selectedRow.value
  let c = selectedCol.value + delta
  if (c < 0) {
    if (r === 0) return
    r -= 1
    c = st.cols - 1
  } else if (c >= st.cols) {
    if (r >= st.rows - 1) return
    r += 1
    c = 0
  }
  selectedRow.value = r
  selectedCol.value = c
}

let pendingJump: { row: number; col: number } | null = null

function pickRosterJump(r: RosterOut): void {
  quickQuery.value = ''
  if (selectedStandId.value !== r.stand_id) {
    pendingJump = { row: r.row_index, col: r.col_index }
    selectedStandId.value = r.stand_id
  } else {
    selectedRow.value = r.row_index
    selectedCol.value = r.col_index
  }
}

function standNameOf(id: number): string {
  return stands.value.find((s) => s.id === id)?.name ?? ''
}

const viewerMeta = computed<ViewerMeta | null>(() =>
  seat.value ? { name: seat.value.name, published_version: seat.value.published_version } : null,
)

function parsePositiveId(value: unknown): number | null {
  const n = Number(value)
  return Number.isInteger(n) && n > 0 ? n : null
}

function stopLivePolling(): void {
  if (liveTimer) {
    window.clearInterval(liveTimer)
    liveTimer = null
  }
  liveConnected.value = false
  liveStuntId.value = null
  liveActive.value = false
}

async function pollLive(): Promise<void> {
  if (!followLive.value || !canControlLive.value || !eventId.value) return
  try {
    const state = await liveService.getLive(eventId.value)
    liveConnected.value = true
    liveStuntId.value = state.current_stunt_id
    liveActive.value = state.is_active
  } catch {
    liveConnected.value = false
  }
}

function startLivePolling(): void {
  stopLivePolling()
  if (!followLive.value || !canControlLive.value || !eventId.value) return
  void pollLive()
  liveTimer = window.setInterval(() => void pollLive(), 5000)
}

function toggleFollowLive(): void {
  followLive.value = !followLive.value
  if (followLive.value) startLivePolling()
  else stopLivePolling()
}

// เมื่อเปิดติดตามคิวสดและผู้คุมมีฉาก active อยู่ → พาเข้าโหมดโฟกัสที่ฉากนั้นเหมือนฝั่งเด็ก
watch(
  () => liveStuntId.value,
  (stuntId) => {
    if (!followLive.value || !liveActive.value || stuntId === null || !seat.value) return
    if (view.value === 'focus') return
    const found = seat.value.stunts.findIndex((s) => s.id === stuntId)
    if (found >= 0) {
      focusIndex.value = found
      view.value = 'focus'
    }
  },
)

async function loadStands(id: number): Promise<void> {
  loadingStands.value = true
  error.value = ''
  stands.value = []
  rosters.value = []
  selectedStandId.value = null
  seat.value = null
  try {
    const [standList, rosterList] = await Promise.all([
      standsService.listStands(id),
      rostersService.listRosters(id).catch(() => [] as RosterOut[]),
    ])
    stands.value = standList
    rosters.value = rosterList
    const queryStandId = parsePositiveId(route.query.standId)
    const matched = queryStandId
      ? stands.value.find((s) => s.id === queryStandId)
      : undefined
    const preferred = matched ?? stands.value[0] ?? null
    selectedStandId.value = preferred?.id ?? null
    selectedRow.value = 0
    selectedCol.value = 0
  } catch (e) {
    error.value = errorMessage(e)
  } finally {
    loadingStands.value = false
  }
}

async function loadSeat(): Promise<void> {
  if (!eventId.value || !selectedStandId.value || !selectedStand.value) {
    seat.value = null
    return
  }
  const stand = selectedStand.value
  const r = Math.min(Math.max(0, selectedRow.value), Math.max(0, stand.rows - 1))
  const c = Math.min(Math.max(0, selectedCol.value), Math.max(0, stand.cols - 1))
  if (r !== selectedRow.value) selectedRow.value = r
  if (c !== selectedCol.value) selectedCol.value = c

  const seq = ++seatSeq
  loadingSeat.value = true
  error.value = ''
  try {
    const data = await fetchAdminSeatView(
      eventId.value,
      selectedStandId.value,
      r,
      c,
      includeUnpublished.value,
    )
    if (seq !== seatSeq) return
    seat.value = data
  } catch (e) {
    if (seq !== seatSeq) return
    seat.value = null
    error.value = errorMessage(e)
  } finally {
    if (seq === seatSeq) loadingSeat.value = false
  }
}

function openFocus(index: number): void {
  focusIndex.value = index
  view.value = 'focus'
}

function closeFocus(): void {
  view.value = 'list'
}

watch(
  eventId,
  (id) => {
    view.value = 'list'
    if (followLive.value) startLivePolling()
    if (id) void loadStands(id)
    else {
      stands.value = []
      selectedStandId.value = null
      seat.value = null
    }
  },
  { immediate: true },
)

watch(selectedStandId, (id) => {
  view.value = 'list'
  if (pendingJump) {
    selectedRow.value = pendingJump.row
    selectedCol.value = pendingJump.col
    pendingJump = null
  } else {
    selectedRow.value = 0
    selectedCol.value = 0
  }
  if (id) void loadSeat()
  else seat.value = null
})

watch([selectedRow, selectedCol, includeUnpublished], () => {
  if (selectedStandId.value) void loadSeat()
})

onMounted(() => {
  if (eventId.value && stands.value.length === 0 && !loadingStands.value) {
    void loadStands(eventId.value)
  }
})

onUnmounted(() => {
  stopLivePolling()
})
</script>

<template>
  <div v-if="event" class="space-y-4">
    <header>
      <h1 class="font-display text-title-l font-bold text-ink-1">ดูโพยรายที่นั่ง</h1>
      <p class="mt-0.5 text-caption text-ink-2">
        เลือกแถวและหลักเพื่อดูสีที่เด็กตำแหน่งนั้นต้องเปิด (หน้าตาเดียวกับฝั่งนักเรียน)
      </p>
    </header>

    <!-- ตัวเลือก ค้นหาด่วน + แสตน / แถว / หลัก -->
    <AppCard :padded="true">
      <div v-if="rosters.length > 0" class="relative mb-3">
        <i class="bi bi-search pointer-events-none absolute left-3 top-1/2 -translate-y-1/2 text-ink-3" aria-hidden="true" />
        <input
          v-model="quickQuery"
          type="search"
          aria-label="ค้นหาชื่อ รหัส หรือที่นั่ง"
          placeholder="ค้นหาด่วน: ชื่อนักเรียน / รหัส / เลขที่นั่ง (เช่น A1)"
          class="field !pl-9"
        />
        <div
          v-if="quickQuery.trim().length > 0"
          class="mt-1 max-h-60 overflow-y-auto divide-y divide-line rounded-control border border-line bg-surface"
        >
          <div v-if="quickMatches.length === 0" class="px-3 py-2.5 text-caption text-ink-3">
            ไม่พบรายชื่อที่ตรงกับ “{{ quickQuery }}”
          </div>
          <button
            v-for="r in quickMatches"
            :key="r.id"
            type="button"
            class="flex w-full items-center justify-between gap-2 px-3 py-2 text-left text-sm hover:bg-brand-tint"
            @click="pickRosterJump(r)"
          >
            <span class="min-w-0 flex-1 truncate">
              <span class="font-semibold text-brand">{{ r.row_label }} · {{ r.seat_label }}</span>
              <span class="ml-2 font-medium text-ink-1">{{ r.student_name }}</span>
              <span v-if="r.student_code" class="ml-1 text-caption text-ink-3">({{ r.student_code }})</span>
            </span>
            <span v-if="stands.length > 1" class="shrink-0 text-caption text-ink-3">{{ standNameOf(r.stand_id) }}</span>
          </button>
        </div>
      </div>

      <div class="grid gap-3 sm:grid-cols-3">
        <label class="block">
          <span class="mb-1 block text-caption font-semibold text-ink-2">แสตน</span>
          <select
            v-model.number="selectedStandId"
            aria-label="เลือกแสตน"
            class="field"
            :disabled="loadingStands || stands.length === 0"
          >
            <option v-if="stands.length === 0" :value="null">— ไม่มีแสตน —</option>
            <option v-for="st in stands" :key="st.id" :value="st.id">
              {{ st.name }} ({{ st.rows }}×{{ st.cols }})
            </option>
          </select>
        </label>

        <label class="block">
          <span class="mb-1 block text-caption font-semibold text-ink-2">แถว</span>
          <select
            v-model.number="selectedRow"
            aria-label="เลือกแถว"
            class="field"
            :disabled="!selectedStand || rowOptions.length === 0"
          >
            <option v-for="r in rowOptions" :key="r.index" :value="r.index">
              แถว {{ r.label }}
            </option>
          </select>
        </label>

        <label class="block">
          <span class="mb-1 block text-caption font-semibold text-ink-2">หลัก</span>
          <select
            v-model.number="selectedCol"
            aria-label="เลือกหลัก"
            class="field"
            :disabled="!selectedStand || colOptions.length === 0"
          >
            <option v-for="c in colOptions" :key="c.index" :value="c.index">
              หลัก {{ c.label }}{{ c.isBlocked ? ' (ช่องปิด)' : '' }}
            </option>
          </select>
        </label>
      </div>

      <div class="mt-3 flex flex-wrap items-center justify-between gap-2 border-t border-line pt-3">
        <div class="flex items-center gap-1.5">
          <AppButton size="sm" variant="secondary" :disabled="!canStepPrev" @click="stepSeat(-1)">
            <i class="bi bi-chevron-left" aria-hidden="true" /> ที่นั่งก่อนหน้า
          </AppButton>
          <AppButton size="sm" variant="secondary" :disabled="!canStepNext" @click="stepSeat(1)">
            ที่นั่งถัดไป <i class="bi bi-chevron-right" aria-hidden="true" />
          </AppButton>
        </div>

        <div class="flex flex-wrap items-center gap-3">
          <label class="inline-flex min-h-11 cursor-pointer items-center gap-2 text-caption font-semibold text-ink-2">
            <input
              v-model="includeUnpublished"
              type="checkbox"
              class="h-4 w-4 rounded border-line text-brand"
            />
            รวมฉากที่ยังไม่เผยแพร่
          </label>

          <button
            v-if="canControlLive"
            type="button"
            class="flex min-h-11 items-center gap-2"
            :aria-pressed="followLive"
            @click="toggleFollowLive"
          >
            <span class="text-caption text-ink-2">ติดตามคิวสด</span>
            <span
              class="relative h-6 w-11 rounded-full transition-colors"
              :class="followLive ? 'bg-brand' : 'bg-line'"
            >
              <span
                class="absolute top-0.5 h-5 w-5 rounded-full bg-white transition-all"
                :class="followLive ? 'left-[22px]' : 'left-0.5'"
              />
            </span>
          </button>
        </div>
      </div>
    </AppCard>

    <p
      v-if="error"
      class="rounded-control border border-danger/30 bg-danger-soft px-3 py-2 text-caption text-danger"
    >
      {{ error }}
    </p>

    <div v-else-if="loadingStands || (loadingSeat && !seat)" class="space-y-3">
      <div class="h-24 rounded-card border border-line bg-surface skeleton-shimmer" />
      <div class="h-40 rounded-card border border-line bg-surface skeleton-shimmer" />
    </div>

    <AppCard v-else-if="!selectedStandId" :padded="true" class="text-center">
      <p class="text-body text-ink-2">งานนี้ยังไม่มีแสตน — กรุณาตั้งค่าแสตนก่อน</p>
    </AppCard>

    <AppCard v-else-if="seat?.is_blocked" :padded="true" class="text-center">
      <i class="bi bi-slash-circle text-3xl text-ink-3" aria-hidden="true" />
      <h2 class="mt-2 font-display text-title-m font-bold text-ink-1">
        แถว {{ seat.row_label }} · ที่นั่ง {{ seat.seat_label }} (ช่องปิด)
      </h2>
      <p class="mt-1 text-caption text-ink-2">ตำแหน่งนี้ถูกตั้งค่าเป็นช่องปิดบนแสตน — ไม่มีเพลทสีให้เปิด</p>
    </AppCard>

    <template v-else-if="seat && viewerMeta">
      <AppButton
        v-if="view === 'list'"
        block
        class="mb-3"
        :disabled="seat.stunts.length === 0"
        @click="openFocus(0)"
      >
        <template #icon><i class="bi bi-arrows-fullscreen" aria-hidden="true" /></template>
        เปิดโหมดโฟกัส
      </AppButton>

      <CueList
        v-if="view === 'list'"
        :meta="viewerMeta"
        :seat="seat"
        :offline="false"
        :saved-at="null"
        :live-connected="liveConnected"
        :show-live-status="followLive"
        :embedded="true"
        @focus="openFocus"
      />

      <FocusMode
        v-if="view === 'focus'"
        :meta="viewerMeta"
        :seat="seat"
        :start-index="focusIndex"
        :live-stunt-id="liveStuntId"
        :live-active="followLive && liveActive"
        @close="closeFocus"
      />
    </template>
  </div>
</template>
