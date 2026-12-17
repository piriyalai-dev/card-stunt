<script setup lang="ts">
/**
 * 👁 ตรวจโพยรายที่นั่งในงาน (admin / designer / staff · S5)
 *
 * - เปิดกริด 5×5 เต็มพื้นที่ทันที (ไม่ซ่อนไว้หลังปุ่ม "เปิดโหมดโฟกัส")
 * - แสดงป้าย "ดูอย่างเดียว · ฉบับ v.X" และป้ายเตือนค้างเมื่อเปิด "รวมร่าง"
 * - ไม่มีปุ่มพร้อมและไม่เรียก telemetry ของนักเรียน (my-seat / version / pong / ack)
 */
import { computed, nextTick, onMounted, onUnmounted, ref, watch } from 'vue'
import { useRoute } from 'vue-router'
import AppButton from '@/components/ui/AppButton.vue'
import AppCard from '@/components/ui/AppCard.vue'
import PlateGrid from '@/components/viewer/PlateGrid.vue'
import { useEventContext } from '@/composables/eventContext'
import { errorMessage } from '@/lib/format'
import { searchStandSeats, type SeatSearchHit } from '@/lib/seatSearch'
import { buildColOptions, buildRowOptions, colorIndex, cueView } from '@/lib/seatView'
import * as liveService from '@/services/live'
import * as rostersService from '@/services/rosters'
import { fetchAdminSeatView } from '@/services/staffSeats'
import * as standsService from '@/services/stands'
import * as stuntsService from '@/services/stunts'
import { useAuthStore } from '@/stores/auth'
import type { ApiError } from '@/services/api'
import type { RosterOut, StandOut, StuntStatus } from '@/types/domain'
import type { AdminSeatView } from '@/types/public'

const route = useRoute()
const authStore = useAuthStore()
const ctx = useEventContext()
const event = ctx?.event

const stands = ref<StandOut[]>([])
const rosters = ref<RosterOut[]>([])
const stuntStatusById = ref<Map<number, StuntStatus>>(new Map())
const stuntStatusWarning = ref('')
const rosterWarning = ref('')
const quickQuery = ref('')
const quickSearchInput = ref<HTMLInputElement | null>(null)
const selectedStandId = ref<number | null>(null)
const selectedRow = ref(0)
const selectedCol = ref(0)
const includeUnpublished = ref(false)
const showAllScenes = ref(false)

const seat = ref<AdminSeatView | null>(null)
const loadingStands = ref(false)
const loadingSeat = ref(false)
const error = ref('')

const cueIndex = ref(0)

// ── Live sync (opt-in polling ผ่าน endpoint admin CONTROL_LIVE เท่านั้น) ───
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

const quickMatches = computed<SeatSearchHit[]>(() =>
  searchStandSeats(quickQuery.value, stands.value, rosters.value, 10),
)

const colors = computed(() => (seat.value ? colorIndex(seat.value.palettes) : new Map()))
const currentStunt = computed(() => seat.value?.stunts[cueIndex.value] ?? null)
const currentCue = computed(() =>
  currentStunt.value ? cueView(currentStunt.value, colors.value, cueIndex.value) : null,
)
const allCues = computed(() =>
  seat.value
    ? seat.value.stunts.map((stunt, idx) => ({
        ...cueView(stunt, colors.value, idx),
        statusBadge: stuntStatusBadge(stunt.id),
      }))
    : [],
)
const mixCount = computed(() => currentCue.value?.colors.length ?? 0)

function stuntStatusBadge(stuntId: number): { label: string; className: string } | null {
  const status = stuntStatusById.value.get(stuntId)
  if (status === undefined || status === 'published') return null
  if (status === 'ready') return { label: 'พร้อมเผยแพร่', className: 'bg-warn-soft text-warn' }
  if (status === 'draft') return { label: 'ฉบับร่าง', className: 'bg-warn-soft text-warn' }
  return { label: 'ยังไม่เผยแพร่', className: 'bg-warn-soft text-warn' }
}

function isUnknownStuntStatus(stuntId: number): boolean {
  return !stuntStatusById.value.has(stuntId)
}

const currentStatusBadge = computed(() =>
  currentStunt.value ? stuntStatusBadge(currentStunt.value.id) : null,
)

const canStepPrevSeat = computed(() => {
  if (!selectedStand.value) return false
  return selectedRow.value > 0 || selectedCol.value > 0
})

const canStepNextSeat = computed(() => {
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

function pickSearchHit(hit: SeatSearchHit): void {
  quickQuery.value = ''
  if (selectedStandId.value !== hit.standId) {
    pendingJump = { row: hit.rowIndex, col: hit.colIndex }
    selectedStandId.value = hit.standId
  } else {
    selectedRow.value = hit.rowIndex
    selectedCol.value = hit.colIndex
  }
}

function focusQuickSearch(): void {
  void nextTick(() => {
    quickSearchInput.value?.scrollIntoView({ block: 'center', behavior: 'smooth' })
    quickSearchInput.value?.focus()
  })
}

function parsePositiveId(value: unknown): number | null {
  const n = Number(value)
  return Number.isInteger(n) && n > 0 ? n : null
}

function parseNonNegInt(value: unknown): number | null {
  if (value === undefined || value === null || value === '') return null
  const n = Number(value)
  return Number.isInteger(n) && n >= 0 ? n : null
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

function jumpToLiveCue(): void {
  if (!seat.value || liveStuntId.value === null) return
  const found = seat.value.stunts.findIndex((s) => s.id === liveStuntId.value)
  if (found >= 0) cueIndex.value = found
}

watch(
  () => [liveStuntId.value, followLive.value, liveActive.value] as const,
  ([stuntId, follow, active]) => {
    if (!follow || !active || stuntId === null || !seat.value) return
    const found = seat.value.stunts.findIndex((s) => s.id === stuntId)
    if (found >= 0) cueIndex.value = found
  },
)

function stepCue(delta: -1 | 1): void {
  const total = seat.value?.stunts.length ?? 0
  if (total === 0) return
  cueIndex.value = (cueIndex.value + delta + total) % total
}

function onSceneSelect(eventArg: Event): void {
  const idx = Number((eventArg.target as HTMLSelectElement).value)
  if (Number.isInteger(idx) && idx >= 0 && idx < (seat.value?.stunts.length ?? 0)) {
    cueIndex.value = idx
  }
}

function applyRouteTarget(): void {
  const queryStandId = parsePositiveId(route.query.standId)
  const matched = queryStandId ? stands.value.find((s) => s.id === queryStandId) : undefined
  const preferred = matched ?? stands.value[0] ?? null
  if (!preferred) {
    selectedStandId.value = null
    return
  }
  const qRow = parseNonNegInt(route.query.row)
  const qCol = parseNonNegInt(route.query.col)
  const hasCoords = qRow !== null && qCol !== null && qRow < preferred.rows && qCol < preferred.cols
  if (preferred.id === selectedStandId.value) {
    if (hasCoords) {
      selectedRow.value = qRow
      selectedCol.value = qCol
    }
  } else {
    pendingJump = hasCoords ? { row: qRow, col: qCol } : null
    selectedStandId.value = preferred.id
  }
}

async function loadStands(id: number): Promise<void> {
  loadingStands.value = true
  error.value = ''
  rosterWarning.value = ''
  stuntStatusWarning.value = ''
  stands.value = []
  rosters.value = []
  stuntStatusById.value = new Map()
  pendingJump = null
  selectedStandId.value = null
  seat.value = null
  try {
    const [standRes, rosterRes, stuntsRes] = await Promise.allSettled([
      standsService.listStands(id),
      rostersService.listRosters(id),
      stuntsService.listStunts(id),
    ])
    if (standRes.status === 'rejected') throw standRes.reason
    stands.value = standRes.value

    if (rosterRes.status === 'fulfilled') {
      rosters.value = rosterRes.value
    } else {
      rosters.value = []
      const reason = rosterRes.reason as ApiError | undefined
      // 403 = บทบาทนี้มี VIEW_STUNTS แต่ไม่มี VIEW_ROSTERS — เงียบได้ ค้นพิกัดต่อได้ตามปกติ
      if (reason?.status !== 403) {
        rosterWarning.value = `โหลดรายชื่อนักเรียนไม่ได้ — ค้นหาได้เฉพาะพิกัด (${errorMessage(reason)})`
      }
    }

    if (stuntsRes.status === 'fulfilled') {
      const statusMap = new Map<number, StuntStatus>()
      for (const s of stuntsRes.value) statusMap.set(s.id, s.status)
      stuntStatusById.value = statusMap
    } else {
      stuntStatusById.value = new Map()
      // ห้ามถือสถานะที่ไม่ทราบว่าเผยแพร่แล้ว — แจ้งเตือนและติดป้าย "ไม่ทราบสถานะ" เมื่อแสดงรวมร่าง
      stuntStatusWarning.value = `โหลดสถานะฉากไม่ได้ — ไม่สามารถระบุว่าฉากใดเป็นฉบับร่าง/พร้อมเผยแพร่ (${errorMessage(stuntsRes.reason)})`
    }

    applyRouteTarget()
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
    if (followLive.value && liveActive.value && liveStuntId.value !== null) {
      const liveIdx = data.stunts.findIndex((s) => s.id === liveStuntId.value)
      cueIndex.value = liveIdx >= 0 ? liveIdx : 0
    } else if (cueIndex.value >= data.stunts.length) {
      cueIndex.value = 0
    }
  } catch (e) {
    if (seq !== seatSeq) return
    seat.value = null
    error.value = errorMessage(e)
  } finally {
    if (seq === seatSeq) loadingSeat.value = false
  }
}

watch(
  eventId,
  (id) => {
    cueIndex.value = 0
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
  if (pendingJump) {
    selectedRow.value = pendingJump.row
    selectedCol.value = pendingJump.col
    pendingJump = null
  } else {
    selectedRow.value = 0
    selectedCol.value = 0
  }
  if (!id) seat.value = null
})

// จุดเดียวที่เรียก loadSeat — สลับแสตน/แถว/หลัก/โหมดรวมร่างใน flush เดียวกันยิงครั้งเดียว
watch([selectedStandId, selectedRow, selectedCol, includeUnpublished], () => {
  if (selectedStandId.value) void loadSeat()
  else seat.value = null
})

watch(
  () => [route.query.standId, route.query.row, route.query.col] as const,
  () => {
    if (!eventId.value || loadingStands.value || stands.value.length === 0) return
    applyRouteTarget()
  },
)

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
  <div v-if="event" class="min-w-0 space-y-4">
    <header class="flex flex-wrap items-start justify-between gap-2">
      <div class="min-w-0">
        <h1 class="font-display text-title-l font-bold text-ink-1">ตรวจโพยรายที่นั่ง</h1>
        <p class="mt-0.5 text-caption text-ink-2">
          ใช้กริดและคำอธิบายสีชุดเดียวกับฝั่งนักเรียน ไม่มีผลต่อยอดหรือการเข้าเว็บของนักเรียน
        </p>
      </div>
      <span
        class="shrink-0 rounded-full border px-3 py-1 text-caption font-semibold"
        :class="
          includeUnpublished
            ? 'border-warn/40 bg-warn-soft text-warn'
            : 'border-line bg-surface text-ink-2'
        "
      >
        {{ includeUnpublished ? 'รวมร่าง · ดูอย่างเดียว' : 'ดูอย่างเดียว' }}
        · ฉบับ v.{{ seat?.published_version ?? event.published_version }}
      </span>
    </header>

    <p
      v-if="includeUnpublished"
      role="status"
      class="rounded-control border border-warn/40 bg-warn-soft px-3 py-2 text-caption font-semibold text-warn"
    >
      กำลังแสดงรวมฉากฉบับร่าง (ยังไม่เผยแพร่จริงให้นักเรียน)
    </p>

    <p
      v-if="rosterWarning"
      role="status"
      class="rounded-control border border-warn/40 bg-warn-soft px-3 py-2 text-caption font-semibold text-warn"
    >
      {{ rosterWarning }}
    </p>

    <p
      v-if="stuntStatusWarning"
      role="status"
      class="rounded-control border border-warn/40 bg-warn-soft px-3 py-2 text-caption font-semibold text-warn"
    >
      {{ stuntStatusWarning }}
    </p>

    <p
      v-if="error"
      class="rounded-control border border-danger/30 bg-danger-soft px-3 py-2 text-caption text-danger"
    >
      {{ error }}
    </p>

    <div v-else-if="loadingStands || (loadingSeat && !seat)" class="space-y-3">
      <div class="h-72 rounded-card border border-line bg-surface skeleton-shimmer" />
      <div class="h-32 rounded-card border border-line bg-surface skeleton-shimmer" />
    </div>

    <AppCard v-else-if="!selectedStandId" :padded="true" class="text-center">
      <p class="text-body text-ink-2">งานนี้ยังไม่มีแสตน — กรุณาตั้งค่าแสตนก่อน</p>
    </AppCard>

    <!-- พื้นที่อ่านโพย 5×5 เต็มพื้นที่ทันที (กริดมาก่อนตัวเลือกตำแหน่ง) -->
    <section
      v-else-if="seat"
      class="min-w-0 rounded-card border border-line bg-surface px-2 py-4 sm:p-5"
    >
      <div class="mx-auto max-w-md space-y-3 text-center">
        <div class="space-y-0.5">
          <h2 class="font-display text-title-l font-bold text-ink-1">
            แถว {{ seat.row_label }} · ที่นั่ง {{ seat.seat_label }}
          </h2>
          <p class="text-caption text-ink-2">
            <span v-if="seat.student?.student_name" class="font-semibold text-ink-1">
              {{ seat.student.student_name }}
            </span>
            <span v-else>ยังไม่มีชื่อในผัง</span>
            <span v-if="seat.student?.student_code" class="font-mono"> · {{ seat.student.student_code }}</span>
          </p>
        </div>

        <div
          v-if="seat.is_blocked"
          class="rounded-control border border-line bg-canvas px-4 py-8 text-center"
        >
          <i class="bi bi-slash-circle text-3xl text-ink-3" aria-hidden="true" />
          <p class="mt-2 font-display text-title-m font-bold text-ink-1">
            แถว {{ seat.row_label }} · ที่นั่ง {{ seat.seat_label }} (ช่องปิด)
          </p>
          <p class="mt-1 text-caption text-ink-2">
            ตำแหน่งนี้ถูกตั้งค่าเป็นช่องปิดบนแสตน — ไม่มีเพลทสีให้เปิด
          </p>
        </div>

        <div
          v-else-if="seat.stunts.length === 0"
          class="rounded-control border border-line bg-canvas px-4 py-8 text-center"
        >
          <p class="text-body font-semibold text-ink-2">ยังไม่มีฉากที่แสดงได้ในตำแหน่งนี้</p>
          <p class="mt-1 text-caption text-ink-3">
            {{ includeUnpublished ? 'แสตนนี้ยังไม่มีฉาก' : 'รอเผยแพร่ฉาก หรือเปิด "รวมฉากที่ยังไม่เผยแพร่"' }}
          </p>
        </div>

        <template v-else-if="currentStunt && currentCue">
          <div class="space-y-2">
            <div class="flex flex-wrap items-center justify-center gap-2 text-caption text-ink-2">
              <span>ฉาก {{ cueIndex + 1 }}/{{ seat.stunts.length }}</span>
              <span v-if="followLive && liveConnected" class="rounded-full bg-brand-tint px-2 py-0.5 font-semibold text-brand">
                ตามคิวสด
              </span>
              <span
                v-if="currentStatusBadge"
                class="rounded-full px-2 py-0.5 font-semibold"
                :class="currentStatusBadge.className"
              >
                {{ currentStatusBadge.label }}
              </span>
              <span
                v-else-if="includeUnpublished && currentStunt && isUnknownStuntStatus(currentStunt.id)"
                class="rounded-full bg-canvas px-2 py-0.5 font-semibold text-ink-2"
              >
                ไม่ทราบสถานะ
              </span>
            </div>

            <div class="font-display text-3xl font-extrabold leading-tight text-ink-1">
              ด้าน {{ currentStunt.side }}
            </div>
            <p class="text-body font-semibold text-ink-1">
              {{ currentStunt.code }} {{ currentStunt.title }}
            </p>
          </div>

          <!-- กริด 5×5 เต็มพื้นที่ (เป้าหมาย ≥ 304px ที่ 360×800) -->
          <div class="mx-auto w-full max-w-[min(92vw,24rem)]">
            <PlateGrid
              data-testid="admin-seat-plate"
              :plate="currentCue.plate"
              :colors="colors"
              :show-codes="true"
              :gap="4"
              code-class="min-w-0 text-[clamp(12px,5.5vw,22px)] tabular-nums"
            />
          </div>

          <p class="text-caption text-ink-2">
            <template v-if="currentCue.colors.length">
              <span v-if="mixCount > 1">ใช้ {{ mixCount }} สี — </span>
              <span v-for="(color, i) in currentCue.colors" :key="color.id">
                {{ color.code }} {{ color.name_th }}<span v-if="i < currentCue.colors.length - 1"> · </span>
              </span>
            </template>
            <template v-else>ว่าง</template>
          </p>
          <p v-if="currentStunt.notes" class="text-caption text-ink-2">{{ currentStunt.notes }}</p>

          <!-- เลือกฉากก่อน/ถัดไป -->
          <div class="flex flex-wrap items-center gap-2 pt-1">
            <button
              type="button"
              aria-label="ฉากก่อนหน้า"
              class="flex h-12 min-w-[48px] shrink-0 items-center justify-center rounded-control border border-line bg-surface px-3 text-ink-1 hover:bg-canvas"
              @click="stepCue(-1)"
            >
              <i class="bi bi-chevron-left text-lg" aria-hidden="true" />
            </button>
            <label class="min-w-[140px] flex-1">
              <span class="sr-only">เลือกฉาก</span>
              <select
                :value="cueIndex"
                aria-label="เลือกฉาก"
                class="field min-h-[48px] w-full text-sm font-semibold"
                @change="onSceneSelect"
              >
                <option v-for="(st, idx) in seat.stunts" :key="st.id" :value="idx">
                  {{ String(idx + 1).padStart(2, '0') }} · {{ st.code }} {{ st.title }} (ด้าน {{ st.side }})
                </option>
              </select>
            </label>
            <button
              type="button"
              aria-label="ฉากถัดไป"
              class="flex h-12 min-w-[48px] shrink-0 items-center justify-center rounded-control bg-brand px-3 text-white hover:bg-brand-strong"
              @click="stepCue(1)"
            >
              <i class="bi bi-chevron-right text-lg" aria-hidden="true" />
            </button>
          </div>
        </template>

        <!-- เดินหน้า/ถอยหลังที่นั่ง + เปลี่ยนที่ + ตัวเลือกโพย -->
        <div class="flex flex-wrap items-center justify-center gap-2 border-t border-line pt-3">
          <AppButton size="lg" variant="secondary" :disabled="!canStepPrevSeat" @click="stepSeat(-1)">
            <i class="bi bi-chevron-left" aria-hidden="true" /> ที่นั่งก่อนหน้า
          </AppButton>
          <AppButton size="lg" variant="secondary" @click="focusQuickSearch">
            เปลี่ยนที่
          </AppButton>
          <AppButton size="lg" variant="secondary" :disabled="!canStepNextSeat" @click="stepSeat(1)">
            ที่นั่งถัดไป <i class="bi bi-chevron-right" aria-hidden="true" />
          </AppButton>
        </div>

        <div class="flex flex-wrap items-center justify-center gap-2 border-t border-line pt-3">
          <button
            v-if="seat.stunts.length > 1"
            type="button"
            class="min-h-[48px] rounded-control border px-3 text-caption font-semibold transition-colors"
            :class="showAllScenes ? 'border-brand bg-brand-tint text-brand' : 'border-line text-ink-2 hover:bg-canvas'"
            :aria-pressed="showAllScenes"
            @click="showAllScenes = !showAllScenes"
          >
            {{ showAllScenes ? 'ดูทีละฉาก' : `ทุกฉาก (${seat.stunts.length})` }}
          </button>

          <button
            v-if="liveActive && liveStuntId !== null && currentStunt?.id !== liveStuntId"
            type="button"
            class="min-h-[48px] rounded-control border border-brand bg-brand-tint px-3 text-caption font-semibold text-brand"
            @click="jumpToLiveCue"
          >
            กลับคิวสด
          </button>
        </div>
      </div>
    </section>

    <!-- แสดงทุกฉากเมื่อเลือกโหมดทุกฉาก -->
    <AppCard v-if="seat && !seat.is_blocked && showAllScenes && allCues.length > 0" :padded="true">
      <h2 class="mb-3 font-display text-title-m font-bold text-ink-1">
        ทุกฉากของแถว {{ seat.row_label }} · ที่นั่ง {{ seat.seat_label }}
      </h2>
      <div class="grid gap-4 sm:grid-cols-2">
        <div
          v-for="cue in allCues"
          :key="cue.stunt.id"
          class="space-y-2 rounded-control border border-line p-3"
        >
          <div class="flex flex-wrap items-center justify-between gap-2">
            <span class="min-w-0 break-words font-display text-sm font-bold text-ink-1">
              {{ String(cue.index + 1).padStart(2, '0') }} · {{ cue.stunt.code }} {{ cue.stunt.title }}
            </span>
            <span class="flex shrink-0 flex-wrap items-center gap-1">
              <span
                v-if="cue.statusBadge"
                class="rounded-full px-2 py-0.5 text-caption font-semibold"
                :class="cue.statusBadge.className"
              >
                {{ cue.statusBadge.label }}
              </span>
              <span
                v-else-if="includeUnpublished && isUnknownStuntStatus(cue.stunt.id)"
                class="rounded-full bg-canvas px-2 py-0.5 text-caption font-semibold text-ink-2"
              >
                ไม่ทราบสถานะ
              </span>
              <span class="rounded-full bg-canvas px-2 py-0.5 text-caption font-semibold text-ink-2">
                ด้าน {{ cue.stunt.side }}
              </span>
            </span>
          </div>
          <div class="mx-auto max-w-[16rem]">
            <PlateGrid :plate="cue.plate" :colors="colors" :show-codes="true" :gap="3" />
          </div>
        </div>
      </div>
    </AppCard>

    <!-- ตัวเลือกตำแหน่งและการค้นหา (ทางรองใต้กริด) -->
    <AppCard :padded="true" class="space-y-3">
      <h2 class="text-title-m font-bold text-ink-1">เลือกตำแหน่งและตัวเลือกโพย</h2>

      <div class="relative">
        <i class="bi bi-search pointer-events-none absolute left-3 top-1/2 -translate-y-1/2 text-ink-3" aria-hidden="true" />
        <input
          ref="quickSearchInput"
          v-model="quickQuery"
          type="search"
          aria-label="ค้นหาชื่อ รหัส หรือที่นั่ง"
          placeholder="ค้นหาตำแหน่ง (เช่น E17) หรือชื่อ / รหัสนักเรียน"
          class="field min-h-[48px] !pl-9"
        />
        <div
          v-if="quickQuery.trim().length > 0"
          class="mt-1 max-h-60 divide-y divide-line overflow-y-auto rounded-control border border-line bg-surface"
        >
          <div v-if="quickMatches.length === 0" class="px-3 py-3 text-caption text-ink-3">
            ไม่พบตำแหน่งหรือรายชื่อที่ตรงกับ “{{ quickQuery }}”
          </div>
          <button
            v-for="hit in quickMatches"
            :key="`${hit.standId}:${hit.rowIndex}:${hit.colIndex}`"
            type="button"
            class="flex min-h-[48px] w-full items-center justify-between gap-2 px-3 py-2 text-left text-sm hover:bg-brand-tint"
            @click="pickSearchHit(hit)"
          >
            <span class="min-w-0 flex-1 truncate">
              <span class="font-mono font-bold text-brand">{{ hit.seatCode }}</span>
              <span v-if="hit.isBlocked" class="ml-2 text-ink-3">ช่องปิด / บันได</span>
              <span v-else-if="hit.roster" class="ml-2 font-medium text-ink-1">
                {{ hit.roster.student_name }}
                <span v-if="hit.roster.student_code" class="text-caption text-ink-2">({{ hit.roster.student_code }})</span>
              </span>
              <span v-else class="ml-2 text-ink-2">ว่าง (ยังไม่มีชื่อ)</span>
            </span>
            <span v-if="stands.length > 1" class="shrink-0 text-caption text-ink-3">{{ hit.standName }}</span>
          </button>
        </div>
      </div>

      <div class="grid gap-3 sm:grid-cols-3">
        <label class="block">
          <span class="mb-1 block text-caption font-semibold text-ink-2">แสตน</span>
          <select
            v-model.number="selectedStandId"
            aria-label="เลือกแสตน"
            class="field min-h-[48px]"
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
            class="field min-h-[48px]"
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
            class="field min-h-[48px]"
            :disabled="!selectedStand || colOptions.length === 0"
          >
            <option v-for="c in colOptions" :key="c.index" :value="c.index">
              หลัก {{ c.label }}{{ c.isBlocked ? ' (ช่องปิด)' : '' }}
            </option>
          </select>
        </label>
      </div>

      <div class="flex flex-wrap items-center gap-4 border-t border-line pt-3">
        <label class="inline-flex min-h-[48px] cursor-pointer items-center gap-2 text-caption font-semibold text-ink-2">
          <input
            v-model="includeUnpublished"
            type="checkbox"
            class="h-5 w-5 rounded border-line text-brand"
          />
          รวมฉากที่ยังไม่เผยแพร่
        </label>

        <button
          v-if="canControlLive"
          type="button"
          class="flex min-h-[48px] items-center gap-2"
          :aria-pressed="followLive"
          @click="toggleFollowLive"
        >
          <span class="text-caption font-semibold text-ink-2">ตามคิวสด</span>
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
  </div>
</template>
