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
import PixelIcon from '@/components/pixel/PixelIcon.vue'
import PixelTitle from '@/components/pixel/PixelTitle.vue'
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
  <div v-if="event" class="pixel-ref seatViewer">
    <PixelTitle title="ตรวจโพยรายที่นั่ง">
      <template #badge>
        <span class="pill" :class="includeUnpublished ? 'warn' : ''">
          {{ includeUnpublished ? 'รวมร่าง · ดูอย่างเดียว' : 'ดูอย่างเดียว' }}
          · ฉบับ v.{{ seat?.published_version ?? event.published_version }}
        </span>
      </template>
    </PixelTitle>

    <p v-if="includeUnpublished" role="status" class="notice">
      กำลังแสดงรวมฉากฉบับร่าง (ยังไม่เผยแพร่จริงให้นักเรียน)
    </p>
    <p v-if="rosterWarning" role="status" class="notice">{{ rosterWarning }}</p>
    <p v-if="stuntStatusWarning" role="status" class="notice">{{ stuntStatusWarning }}</p>
    <p v-if="error" class="notice" role="alert">{{ error }}</p>

    <div v-if="loadingStands || (loadingSeat && !seat)" class="empty" role="status">
      กำลังโหลดโพย…
    </div>

    <div v-else-if="!selectedStandId" class="card empty">
      <p>งานนี้ยังไม่มีแสตน — กรุณาตั้งค่าแสตนก่อน</p>
    </div>

    <div v-else-if="seat" class="cols seatViewerCols">
      <div class="stack">
        <!-- พื้นที่อ่านโพย 5×5 เต็มพื้นที่ทันที (section แรกของหน้า) -->
        <section class="card readerCard">
          <div class="reader">
            <div class="line readerMeta">
              <small class="meta">ตรวจโพย · {{ seat.row_label }}{{ seat.seat_label }}</small>
              <span v-if="followLive && liveConnected" class="pill yes">ตามคิวสด</span>
            </div>

            <div class="seatContext">
              <h2 class="seatTitle">แถว {{ seat.row_label }} · ที่นั่ง {{ seat.seat_label }}</h2>
              <p class="seatStudent">
                <span v-if="seat.student?.student_name" class="studentName">{{ seat.student.student_name }}</span>
                <span v-else>ยังไม่มีชื่อในผัง</span>
                <span v-if="seat.student?.student_code" class="mono"> · {{ seat.student.student_code }}</span>
              </p>
            </div>

            <div v-if="seat.is_blocked" class="readerEmpty">
              <PixelIcon name="x" />
              <p><b>แถว {{ seat.row_label }} · ที่นั่ง {{ seat.seat_label }} (ช่องปิด)</b></p>
              <p class="note">ตำแหน่งนี้ถูกตั้งค่าเป็นช่องปิดบนแสตน — ไม่มีเพลทสีให้เปิด</p>
            </div>

            <div v-else-if="seat.stunts.length === 0" class="readerEmpty">
              <p><b>ยังไม่มีฉากที่แสดงได้ในตำแหน่งนี้</b></p>
              <p class="note">
                {{ includeUnpublished ? 'แสตนนี้ยังไม่มีฉาก' : 'รอเผยแพร่ฉาก หรือเปิด "รวมฉากที่ยังไม่เผยแพร่"' }}
              </p>
            </div>

            <template v-else-if="currentStunt && currentCue">
              <div class="scenePicker">
                <button
                  type="button"
                  class="icon"
                  aria-label="ฉากก่อนหน้า"
                  @click="stepCue(-1)"
                >
                  <PixelIcon name="left" />
                </button>
                <select
                  :value="cueIndex"
                  aria-label="เลือกฉาก"
                  class="sceneSelect"
                  @change="onSceneSelect"
                >
                  <option v-for="(st, idx) in seat.stunts" :key="st.id" :value="idx">
                    {{ String(idx + 1).padStart(2, '0') }} · {{ st.code }} {{ st.title }} (ด้าน {{ st.side }})
                  </option>
                </select>
                <button
                  type="button"
                  class="icon primary"
                  aria-label="ฉากถัดไป"
                  @click="stepCue(1)"
                >
                  <PixelIcon name="right" />
                </button>
              </div>

              <div class="readerHeading">
                <h1>ด้าน {{ currentStunt.side }}</h1>
                <p class="sceneName">{{ currentStunt.code }} {{ currentStunt.title }}</p>
                <div class="row statusRow">
                  <span class="small">ฉาก {{ cueIndex + 1 }}/{{ seat.stunts.length }}</span>
                  <span v-if="currentStatusBadge" class="pill warn">{{ currentStatusBadge.label }}</span>
                  <span
                    v-else-if="includeUnpublished && currentStunt && isUnknownStuntStatus(currentStunt.id)"
                    class="pill"
                  >
                    ไม่ทราบสถานะ
                  </span>
                </div>
              </div>

              <!-- กริด 5×5 เต็มพื้นที่ (เป้าหมาย ≥ 304px ที่ 360×800) -->
              <div class="plateWrap">
                <PlateGrid
                  data-testid="admin-seat-plate"
                  :plate="currentCue.plate"
                  :colors="colors"
                  :show-codes="true"
                  :gap="4"
                  code-class="min-w-0 text-[clamp(12px,5.5vw,22px)] tabular-nums"
                />
              </div>

              <p class="note colorsNote">
                <template v-if="currentCue.colors.length">
                  <span v-if="mixCount > 1">ใช้ {{ mixCount }} สี — </span>
                  <span v-for="(color, i) in currentCue.colors" :key="color.id">
                    {{ color.code }} {{ color.name_th }}<span v-if="i < currentCue.colors.length - 1"> · </span>
                  </span>
                </template>
                <template v-else>ว่าง</template>
              </p>
              <p v-if="currentStunt.notes" class="note">{{ currentStunt.notes }}</p>

              <div class="readerNav">
                <button
                  type="button"
                  class="text"
                  :disabled="!canStepPrevSeat"
                  @click="stepSeat(-1)"
                >
                  <PixelIcon name="left" />ที่นั่งก่อนหน้า
                </button>
                <button type="button" class="text" @click="focusQuickSearch">เปลี่ยนที่</button>
                <button
                  type="button"
                  class="text"
                  :disabled="!canStepNextSeat"
                  @click="stepSeat(1)"
                >
                  ที่นั่งถัดไป<PixelIcon name="right" />
                </button>
              </div>

              <div class="readerActions">
                <button
                  v-if="seat.stunts.length > 1"
                  type="button"
                  class="text"
                  :aria-pressed="showAllScenes"
                  @click="showAllScenes = !showAllScenes"
                >
                  {{ showAllScenes ? 'ดูทีละฉาก' : `ทุกฉาก (${seat.stunts.length})` }}
                </button>
                <button
                  v-if="liveActive && liveStuntId !== null && currentStunt?.id !== liveStuntId"
                  type="button"
                  class="text"
                  @click="jumpToLiveCue"
                >
                  กลับคิวสด
                </button>
              </div>
            </template>
          </div>
        </section>

        <!-- แสดงทุกฉากเมื่อเลือกโหมดทุกฉาก -->
        <section v-if="seat && !seat.is_blocked && showAllScenes && allCues.length > 0" class="card">
          <div class="cardhead">
            <h2>ทุกฉากของแถว {{ seat.row_label }} · ที่นั่ง {{ seat.seat_label }}</h2>
          </div>
          <div class="allCues">
            <div v-for="cue in allCues" :key="cue.stunt.id" class="cueCard">
              <div class="between cueHead">
                <b>
                  {{ String(cue.index + 1).padStart(2, '0') }} · {{ cue.stunt.code }} {{ cue.stunt.title }}
                </b>
                <span class="row">
                  <span v-if="cue.statusBadge" class="pill warn">{{ cue.statusBadge.label }}</span>
                  <span
                    v-else-if="includeUnpublished && isUnknownStuntStatus(cue.stunt.id)"
                    class="pill"
                  >
                    ไม่ทราบสถานะ
                  </span>
                  <span class="pill">ด้าน {{ cue.stunt.side }}</span>
                </span>
              </div>
              <div class="cuePlate">
                <PlateGrid :plate="cue.plate" :colors="colors" :show-codes="true" :gap="3" />
              </div>
            </div>
          </div>
        </section>
      </div>

      <div class="stack">
        <!-- ตัวเลือกตำแหน่งและการค้นหา (ทางรองใต้กริด) -->
        <section class="card optionsCard">
          <div class="cardhead">
            <h2>เลือกตำแหน่งและตัวเลือกโพย</h2>
          </div>

          <label class="search">
            <PixelIcon name="search" />
            <input
              ref="quickSearchInput"
              v-model="quickQuery"
              type="search"
              aria-label="ค้นหาชื่อ รหัส หรือที่นั่ง"
              placeholder="ค้นหาตำแหน่ง (เช่น E17) หรือชื่อ / รหัสนักเรียน"
              autocomplete="off"
            />
          </label>
          <div v-if="quickQuery.trim().length > 0" class="searchResults">
            <p v-if="quickMatches.length === 0" class="empty">
              ไม่พบตำแหน่งหรือรายชื่อที่ตรงกับ “{{ quickQuery }}”
            </p>
            <button
              v-for="hit in quickMatches"
              :key="`${hit.standId}:${hit.rowIndex}:${hit.colIndex}`"
              type="button"
              class="item quickHit"
              @click="pickSearchHit(hit)"
            >
              <span class="seat">{{ hit.seatCode }}</span>
              <span class="grow min-w-0">
                <b class="cut">
                  <template v-if="hit.isBlocked">ช่องปิด / บันได</template>
                  <template v-else-if="hit.roster">
                    {{ hit.roster.student_name }}
                    <small v-if="hit.roster.student_code" class="inlineMeta">({{ hit.roster.student_code }})</small>
                  </template>
                  <template v-else>ว่าง (ยังไม่มีชื่อ)</template>
                </b>
                <small v-if="stands.length > 1" class="cut">{{ hit.standName }}</small>
              </span>
            </button>
          </div>

          <div class="optionsGrid">
            <label>
              <small>แสตน</small>
              <select
                v-model.number="selectedStandId"
                aria-label="เลือกแสตน"
                :disabled="loadingStands || stands.length === 0"
              >
                <option v-if="stands.length === 0" :value="null">— ไม่มีแสตน —</option>
                <option v-for="st in stands" :key="st.id" :value="st.id">
                  {{ st.name }} ({{ st.rows }}×{{ st.cols }})
                </option>
              </select>
            </label>

            <label>
              <small>แถว</small>
              <select
                v-model.number="selectedRow"
                aria-label="เลือกแถว"
                :disabled="!selectedStand || rowOptions.length === 0"
              >
                <option v-for="r in rowOptions" :key="r.index" :value="r.index">
                  แถว {{ r.label }}
                </option>
              </select>
            </label>

            <label>
              <small>หลัก</small>
              <select
                v-model.number="selectedCol"
                aria-label="เลือกหลัก"
                :disabled="!selectedStand || colOptions.length === 0"
              >
                <option v-for="c in colOptions" :key="c.index" :value="c.index">
                  หลัก {{ c.label }}{{ c.isBlocked ? ' (ช่องปิด)' : '' }}
                </option>
              </select>
            </label>
          </div>

          <div class="optionsFoot">
            <label class="checkLabel">
              <input v-model="includeUnpublished" type="checkbox" />
              <span>รวมฉากที่ยังไม่เผยแพร่</span>
            </label>

            <button
              v-if="canControlLive"
              type="button"
              class="text"
              :aria-pressed="followLive"
              @click="toggleFollowLive"
            >
              <span class="followDot" :class="{ on: followLive }" aria-hidden="true" />
              ตามคิวสด
            </button>
          </div>
        </section>
      </div>
    </div>
  </div>
</template>

<style scoped>
.seatViewer {
  min-width: 0;
}
.seatViewerCols {
  grid-template-columns: minmax(0, 1.25fr) minmax(0, 1fr);
  align-items: start;
}
.card.readerCard {
  padding: 14px 12px 16px;
}
.reader {
  max-width: 500px;
  margin: 0 auto;
  text-align: center;
}
.readerMeta {
  gap: 8px;
  justify-content: space-between;
}
.readerMeta .meta {
  margin: 0;
}
.seatContext {
  margin-top: 2px;
}
.seatTitle {
  font-size: 17px;
  line-height: 1.4;
}
.seatStudent {
  font-size: 14px;
  color: var(--muted);
}
.studentName {
  color: var(--ink);
  font-weight: 600;
}
.mono {
  font-family: ui-monospace, monospace;
  font-size: 13px;
}
.scenePicker {
  display: flex;
  align-items: center;
  gap: 8px;
  margin: 12px 0 4px;
}
.scenePicker .icon {
  width: 48px;
  min-width: 48px;
  min-height: 48px;
  flex: none;
  padding: 0;
  display: inline-flex;
  align-items: center;
  justify-content: center;
}
.sceneSelect {
  flex: 1;
  min-width: 0;
  font-size: 14px;
  font-weight: 600;
  text-overflow: ellipsis;
}
.readerHeading {
  margin: 6px 0 2px;
  text-align: center;
}
.readerHeading h1 {
  font-size: 31px;
  line-height: 1.3;
  margin: 2px 0 4px;
}
.sceneName {
  font-weight: 600;
  font-size: 15px;
}
.statusRow {
  justify-content: center;
  gap: 8px;
  margin-top: 4px;
}
.plateWrap {
  width: 100%;
  max-width: min(92vw, 24rem);
  margin: 10px auto 6px;
}
.colorsNote {
  text-align: center;
}
.readerEmpty {
  padding: 26px 8px;
  margin-top: 12px;
  border-radius: 10px;
  background: var(--paper);
}
.readerEmpty .note {
  margin-top: 6px;
}
.readerNav {
  display: flex;
  align-items: center;
  justify-content: space-between;
  flex-wrap: wrap;
  gap: 4px;
  margin-top: 12px;
  border-top: 1px solid var(--line);
  padding-top: 8px;
}
.readerNav .text,
.readerActions .text {
  font-size: 14px;
  min-height: 48px;
}
.readerActions {
  display: flex;
  justify-content: center;
  flex-wrap: wrap;
  gap: 4px 12px;
}
.allCues {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(210px, 1fr));
  gap: 12px;
  margin-top: 10px;
}
.cueCard {
  border: 1px solid var(--line);
  border-radius: 10px;
  padding: 10px;
}
.cueHead {
  align-items: flex-start;
  flex-wrap: wrap;
  gap: 6px;
  text-align: left;
}
.cueHead b {
  font-size: 14px;
}
.cueHead .pill {
  font-size: 12px;
}
.cuePlate {
  max-width: 250px;
  margin: 8px auto 0;
}
.optionsCard .cardhead {
  margin-bottom: 8px;
}
.optionsCard .search {
  margin-bottom: 10px;
}
.searchResults {
  max-height: 260px;
  overflow-y: auto;
  margin-bottom: 8px;
}
.quickHit {
  gap: 10px;
  text-align: left;
}
.quickHit .seat {
  width: 48px;
  height: 38px;
  font-size: 14px;
}
.inlineMeta {
  display: inline;
  font-weight: 400;
  font-size: 12px;
}
.optionsGrid {
  display: grid;
  grid-template-columns: 1fr;
  gap: 10px;
}
.optionsGrid small {
  display: block;
  margin-bottom: 4px;
}
.optionsFoot {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 6px 16px;
  border-top: 1px solid var(--line);
  margin-top: 12px;
  padding-top: 8px;
}
.checkLabel {
  display: inline-flex;
  align-items: center;
  gap: 8px;
  min-height: 48px;
  font-size: 14px;
  font-weight: 600;
  cursor: pointer;
}
.checkLabel input[type='checkbox'] {
  width: 20px;
  height: 20px;
  min-height: 20px;
  padding: 0;
  accent-color: var(--red);
  flex: none;
}
.followDot {
  width: 14px;
  height: 14px;
  border-radius: 50%;
  border: 2px solid #b6c0cc;
  display: inline-block;
  flex: none;
}
.followDot.on {
  border-color: var(--red);
  background: var(--red);
}
@media (min-width: 601px) {
  .optionsGrid {
    grid-template-columns: repeat(3, minmax(0, 1fr));
  }
}
@media (max-width: 960px) {
  .seatViewerCols {
    grid-template-columns: 1fr;
  }
}
@media (max-width: 420px) {
  .card.readerCard {
    padding: 10px 8px 14px;
  }
  .readerNav {
    justify-content: center;
  }
}
</style>
