<script setup lang="ts">
/**
 * 👁 ดูโพยรายที่นั่ง (admin / designer / staff)
 *
 * ใช้หน้าตาเดียวกับฝั่งเด็ก (CueList + FocusMode + PlateGrid)
 * แต่เลือก งาน / แสตน / แถว / หลัก ได้จาก dropdown เผื่อกรณีน้องเน็ตไม่ดี
 */
import { computed, onMounted, onUnmounted, ref, watch } from 'vue'
import { useRoute } from 'vue-router'
import AppCard from '@/components/ui/AppCard.vue'
import CueList from '@/components/viewer/CueList.vue'
import FocusMode from '@/components/viewer/FocusMode.vue'
import { errorMessage } from '@/lib/format'
import { buildColOptions, buildRowOptions } from '@/lib/seatView'
import * as eventsService from '@/services/events'
import * as liveService from '@/services/live'
import { fetchAdminSeatView } from '@/services/staffSeats'
import * as standsService from '@/services/stands'
import { useAuthStore } from '@/stores/auth'
import type { EventOut, StandOut } from '@/types/domain'
import type { AdminSeatView, ViewerMeta } from '@/types/public'

const route = useRoute()
const authStore = useAuthStore()

const events = ref<EventOut[]>([])
const stands = ref<StandOut[]>([])
const selectedEventId = ref<number | null>(null)
const selectedStandId = ref<number | null>(null)
const selectedRow = ref(0)
const selectedCol = ref(0)
const includeUnpublished = ref(false)

const seat = ref<AdminSeatView | null>(null)
const loadingEvents = ref(true)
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

const selectedStand = computed(
  () => stands.value.find((s) => s.id === selectedStandId.value) ?? null,
)
const rowOptions = computed(() =>
  selectedStand.value ? buildRowOptions(selectedStand.value) : [],
)
const colOptions = computed(() =>
  selectedStand.value ? buildColOptions(selectedStand.value, selectedRow.value) : [],
)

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
  if (!followLive.value || !canControlLive.value || !selectedEventId.value) return
  try {
    const state = await liveService.getLive(selectedEventId.value)
    liveConnected.value = true
    liveStuntId.value = state.current_stunt_id
    liveActive.value = state.is_active
  } catch {
    liveConnected.value = false
  }
}

function startLivePolling(): void {
  stopLivePolling()
  if (!followLive.value || !canControlLive.value || !selectedEventId.value) return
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

async function loadEvents(): Promise<void> {
  loadingEvents.value = true
  error.value = ''
  try {
    events.value = await eventsService.listEvents()
    const queryEventId = parsePositiveId(route.query.eventId)
    const matched = queryEventId
      ? events.value.find((e) => e.id === queryEventId)
      : undefined
    const preferred =
      matched ??
      events.value.find((e) => e.status === 'active') ??
      events.value[0] ??
      null
    selectedEventId.value = preferred?.id ?? null
  } catch (e) {
    error.value = errorMessage(e)
  } finally {
    loadingEvents.value = false
  }
}

async function loadStands(eventId: number): Promise<void> {
  loadingStands.value = true
  error.value = ''
  stands.value = []
  selectedStandId.value = null
  seat.value = null
  try {
    stands.value = await standsService.listStands(eventId)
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
  if (!selectedEventId.value || !selectedStandId.value || !selectedStand.value) {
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
      selectedEventId.value,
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

watch(selectedEventId, (id) => {
  view.value = 'list'
  if (followLive.value) startLivePolling()
  if (id) void loadStands(id)
  else {
    stands.value = []
    selectedStandId.value = null
    seat.value = null
  }
})

watch(selectedStandId, (id) => {
  view.value = 'list'
  selectedRow.value = 0
  selectedCol.value = 0
  if (id) void loadSeat()
  else seat.value = null
})

watch([selectedRow, selectedCol, includeUnpublished], () => {
  if (selectedStandId.value) void loadSeat()
})

onMounted(() => {
  void loadEvents()
})

onUnmounted(() => {
  stopLivePolling()
})
</script>

<template>
  <div class="mx-auto w-full max-w-3xl space-y-4">
    <header>
      <h1 class="font-display text-title-l font-bold text-ink-1">ดูโพยรายที่นั่ง</h1>
      <p class="mt-0.5 text-caption text-ink-2">
        เลือกแถวและหลักเพื่อดูสีที่เด็กตำแหน่งนั้นต้องเปิด (หน้าตาเดียวกับฝั่งนักเรียน)
      </p>
    </header>

    <!-- ตัวเลือก งาน / แสตน / แถว / หลัก -->
    <AppCard :padded="true">
      <div class="grid gap-3 sm:grid-cols-2">
        <label class="block">
          <span class="mb-1 block text-caption font-semibold text-ink-2">งาน</span>
          <select
            v-model.number="selectedEventId"
            aria-label="เลือกงาน"
            class="field"
            :disabled="loadingEvents || events.length === 0"
          >
            <option v-if="events.length === 0" :value="null">— ไม่มีงาน —</option>
            <option v-for="ev in events" :key="ev.id" :value="ev.id">
              {{ ev.name }}
            </option>
          </select>
        </label>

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

      <div class="mt-3 flex flex-wrap items-center justify-between gap-3 border-t border-line pt-3">
        <label class="inline-flex min-h-11 cursor-pointer items-center gap-2 text-caption font-semibold text-ink-2">
          <input
            v-model="includeUnpublished"
            type="checkbox"
            class="h-4 w-4 rounded border-line text-brand"
          />
          รวมฉากที่ยังไม่เผยแพร่
        </label>

        <button
          v-if="canControlLive && selectedEventId"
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
    </AppCard>

    <p
      v-if="error"
      class="rounded-control border border-danger/30 bg-danger-soft px-3 py-2 text-caption text-danger"
    >
      {{ error }}
    </p>

    <div v-else-if="loadingEvents || loadingStands || (loadingSeat && !seat)" class="space-y-3">
      <div class="h-24 rounded-card border border-line bg-surface skeleton-shimmer" />
      <div class="h-40 rounded-card border border-line bg-surface skeleton-shimmer" />
    </div>

    <AppCard v-else-if="!selectedEventId || !selectedStandId" :padded="true" class="text-center">
      <p class="text-body text-ink-2">
        {{ !selectedEventId ? 'ยังไม่มีงานในระบบ' : 'งานนี้ยังไม่มีแสตน — กรุณาตั้งค่าแสตนก่อน' }}
      </p>
    </AppCard>

    <AppCard v-else-if="seat?.is_blocked" :padded="true" class="text-center">
      <i class="bi bi-slash-circle text-3xl text-ink-3" aria-hidden="true" />
      <h2 class="mt-2 font-display text-title-m font-bold text-ink-1">
        แถว {{ seat.row_label }} · ที่นั่ง {{ seat.seat_label }} (ช่องปิด)
      </h2>
      <p class="mt-1 text-caption text-ink-2">ตำแหน่งนี้ถูกตั้งค่าเป็นช่องปิดบนแสตน — ไม่มีเพลทสีให้เปิด</p>
    </AppCard>

    <template v-else-if="seat && viewerMeta">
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
