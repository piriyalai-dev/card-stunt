<script setup lang="ts">
/**
 * 🪑 Tab 1: จัดที่นั่งแสตน — ค้นหาพิกัด/รายชื่อ + ผังหลัก (Wrapping Mini-Map) + ตารางรายชื่อในแสตน
 *
 * - รองรับค้นหาพิกัดแม้ยังไม่มีชื่อคนนั่ง (เช่น E17 หรือ A01 -> A1 เมื่อ geometry ชัดเจน)
 * - Mini-Map ใช้ Wrapping Grid เห็นครบทุกหลักบนมือถือ
 * - โหมด "ตารางรายชื่อ" แก้ไข/จัดคน/นำออกรายคนได้
 */
import { computed, nextTick, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import PixelIcon from '@/components/pixel/PixelIcon.vue'
import PixelSheet from '@/components/pixel/PixelSheet.vue'
import { errorMessage, formatNumber, naturalSortBy } from '@/lib/format'
import { searchStandSeats, type SeatSearchHit } from '@/lib/seatSearch'
import type { ApiError } from '@/services/api'
import * as rostersService from '@/services/rosters'
import {
  fetchVersionedColumn,
  readSeatSnapshot,
  fetchColsSummary,
  unassignSeat,
  type ColSeat,
  type ColSummary,
} from '@/services/staffSeats'
import { useAuthStore } from '@/stores/auth'
import type { RosterOut, StandOut } from '@/types/domain'

const props = defineProps<{
  eventId: number
  stands: StandOut[]
  canEdit: boolean
}>()

const emit = defineEmits<{
  goImport: []
  changed: []
}>()

const route = useRoute()
const router = useRouter()
const authStore = useAuthStore()
const viewMode = ref<'columns' | 'table'>(route.query.view === 'table' ? 'table' : 'columns')
const selectedStandId = ref<number | null>(Number(route.query.stand) || null)

const colsSummary = ref<ColSummary[]>([])
const selectedCol = ref(Number(route.query.col) || 0)
const colSeats = ref<ColSeat[]>([])
const rosters = ref<RosterOut[]>([])
const allRosters = ref<RosterOut[]>([])
const rosterQuery = ref('')
const coordQuery = ref('')
const highlightedSeat = ref<{ standId: number; rowIndex: number; colIndex: number } | null>(null)
const seatDetail = ref<SeatSearchHit | null>(null)
const seatDetailOpen = computed({
  get: () => Boolean(seatDetail.value),
  set: (open: boolean) => {
    if (!open) seatDetail.value = null
  },
})

const loadingCols = ref(false)
const loadingColSeats = ref(false)
const loadingRosters = ref(false)
const error = ref('')
const message = ref(route.query.assigned === '1' ? 'ลงชื่อที่นั่งแล้ว' : '')

const canViewStunts = computed(() => authStore.hasPermission('VIEW_STUNTS'))
const sortedCols = computed(() => naturalSortBy(colsSummary.value, (c) => c.col_label))
const totalSeats = computed(() => colsSummary.value.reduce((n, c) => n + c.total_seats - c.blocked_count, 0))
const assignedSeats = computed(() => colsSummary.value.reduce((n, c) => n + c.assigned_count, 0))
const progressPct = computed(() =>
  totalSeats.value > 0 ? Math.min(100, Math.round((assignedSeats.value / totalSeats.value) * 100)) : 0,
)

const selectedColMeta = computed(
  () => colsSummary.value.find((c) => c.col_index === selectedCol.value) ?? null,
)

const coordHits = computed<SeatSearchHit[]>(() =>
  searchStandSeats(coordQuery.value, props.stands, allRosters.value, 12),
)

const filteredRosters = computed(() => {
  const q = rosterQuery.value.trim().toLowerCase()
  const list = rosters.value.filter((r) => {
    if (!q) return true
    return [r.student_code, r.student_name, r.row_label, r.seat_label, r.note]
      .filter(Boolean)
      .some((v) => String(v).toLowerCase().includes(q))
  })
  return naturalSortBy(list, (r) => `${r.row_label ?? ''} ${r.seat_label ?? ''}`)
})

function colStatusClass(c: ColSummary): string {
  const available = Math.max(0, c.total_seats - c.blocked_count)
  if (selectedCol.value === c.col_index) return 'selected'
  if (available > 0 && c.assigned_count >= available) return 'full'
  if (c.assigned_count > 0) return 'some'
  return 'vacant'
}

async function loadAllRosters(): Promise<void> {
  try {
    allRosters.value = await rostersService.listRosters(props.eventId, undefined, true)
  } catch {
    allRosters.value = []
  }
}

async function loadCols(): Promise<void> {
  if (!selectedStandId.value) return
  loadingCols.value = true
  error.value = ''
  try {
    const summary = await fetchColsSummary(props.eventId, selectedStandId.value)
    colsSummary.value = summary
    if (!summary.some((c) => c.col_index === selectedCol.value)) {
      const firstSorted = naturalSortBy(summary, (c) => c.col_label)[0]
      selectedCol.value = firstSorted?.col_index ?? 0
    }
    await loadCol()
  } catch (e) {
    error.value = errorMessage(e)
  } finally {
    loadingCols.value = false
  }
}

let colRequest = 0
const colVersion = ref<number | null>(null)
const removing = ref(false)

async function loadCol(): Promise<void> {
  const request = ++colRequest
  const sid = selectedStandId.value
  const id = props.eventId
  const col = selectedCol.value
  colSeats.value = []
  colVersion.value = null
  if (!sid) return
  loadingColSeats.value = true
  try {
    const { seats, version } = await fetchVersionedColumn(id, sid, col)
    if (request !== colRequest || id !== props.eventId || sid !== selectedStandId.value || col !== selectedCol.value) return
    colSeats.value = seats
    colVersion.value = version
  } catch (e) {
    if (request === colRequest) error.value = errorMessage(e)
  } finally {
    if (request === colRequest) loadingColSeats.value = false
  }
  await nextTick()
  scrollToHighlighted()
}

function scrollToHighlighted(): void {
  const hl = highlightedSeat.value
  if (!hl || hl.standId !== selectedStandId.value || hl.colIndex !== selectedCol.value) return
  const row = document.querySelector(`[data-seat-row="${hl.rowIndex}"]`)
  row?.scrollIntoView({ block: 'center', behavior: 'smooth' })
}

const tableVersion = ref<number | null>(null)
let tableRequest = 0

async function loadRostersTable(): Promise<void> {
  const request = ++tableRequest
  const id = props.eventId
  const sid = selectedStandId.value
  rosters.value = []
  tableVersion.value = null
  if (!sid) return
  loadingRosters.value = true
  error.value = ''
  try {
    const { ev, data } = await readSeatSnapshot(id, () => rostersService.listRosters(id, sid, true))
    if (request !== tableRequest || id !== props.eventId || sid !== selectedStandId.value) return
    rosters.value = data
    tableVersion.value = ev.version
  } catch (e) {
    if (request === tableRequest) error.value = errorMessage(e)
  } finally {
    if (request === tableRequest) loadingRosters.value = false
  }
}

async function refreshActive(): Promise<void> {
  await Promise.all([loadCols(), loadAllRosters()])
  if (viewMode.value === 'table') {
    await loadRostersTable()
  }
  emit('changed')
}

defineExpose({ refreshActive })

function selectCol(index: number): void {
  selectedCol.value = index
  highlightedSeat.value = null
  void loadCol()
}

function jumpToHit(hit: SeatSearchHit): void {
  const switchedView = viewMode.value !== 'columns'
  highlightedSeat.value = {
    standId: hit.standId,
    rowIndex: hit.rowIndex,
    colIndex: hit.colIndex,
  }
  coordQuery.value = ''
  selectedCol.value = hit.colIndex
  viewMode.value = 'columns'
  if (selectedStandId.value !== hit.standId) {
    selectedStandId.value = hit.standId
  } else if (!switchedView) {
    void loadCol()
  }
}

function openAssign(row: number, col: number, standIdOverride?: number): void {
  const sid = standIdOverride ?? selectedStandId.value
  if (!sid || !props.canEdit) return
  void router.push({
    name: 'event-roster-assign',
    params: { eventId: props.eventId, standId: sid, rowIndex: row, colIndex: col },
    query: { view: viewMode.value },
  })
}

function openSeatViewer(row: number, col: number, standIdOverride?: number): void {
  const sid = standIdOverride ?? selectedStandId.value
  if (!sid || !canViewStunts.value) return
  void router.push({
    name: 'event-seat-viewer',
    params: { eventId: props.eventId },
    query: { standId: String(sid), row: String(row), col: String(col) },
  })
}

function openSeatDetail(hit: SeatSearchHit): void {
  seatDetail.value = hit
}

function closeSeatDetailThen(fn: (hit: SeatSearchHit) => void): void {
  const hit = seatDetail.value
  if (!hit) return
  seatDetail.value = null
  void nextTick(() => fn(hit))
}

function viewerFromDetail(): void {
  closeSeatDetailThen((hit) => openSeatViewer(hit.rowIndex, hit.colIndex, hit.standId))
}

function assignFromDetail(): void {
  closeSeatDetailThen((hit) => openAssign(hit.rowIndex, hit.colIndex, hit.standId))
}

function jumpFromDetail(): void {
  closeSeatDetailThen((hit) => jumpToHit(hit))
}

async function removeSeat(seat: ColSeat): Promise<void> {
  const sid = selectedStandId.value
  const version = colVersion.value
  if (!sid || !props.canEdit || !seat.roster || version === null || removing.value) return
  if (!window.confirm(`นำ ${seat.roster.student_name} ออกจากที่นั่งนี้?`)) return
  removing.value = true
  error.value = ''
  message.value = ''
  try {
    await unassignSeat(props.eventId, sid, seat.row_index, selectedCol.value, {
      expected_occupant_roster_id: seat.roster.id,
      expected_version: version,
    })
    message.value = 'นำออกจากที่นั่งแล้ว'
    await refreshActive()
  } catch (e) {
    if ((e as ApiError).status === 409) {
      await Promise.all([loadCols(), loadAllRosters()])
      error.value = 'ข้อมูลที่นั่งเปลี่ยนไปแล้ว กรุณาตรวจชื่อใหม่ก่อนนำออก'
    } else error.value = errorMessage(e)
  } finally {
    removing.value = false
  }
}

async function removeRosterRow(r: RosterOut): Promise<void> {
  if (!props.canEdit || removing.value || tableVersion.value === null) return
  if (!window.confirm(`นำ ${r.student_name} (${r.row_label ?? ''}·${r.seat_label ?? ''}) ออกจากที่นั่ง?`)) return
  error.value = ''
  message.value = ''
  removing.value = true
  try {
    await rostersService.deleteRoster(r.id, tableVersion.value)
    message.value = 'นำออกจากที่นั่งแล้ว'
    await refreshActive()
  } catch (e) {
    if ((e as ApiError).status === 409) {
      await Promise.all([loadRostersTable(), loadAllRosters()])
    }
    error.value = errorMessage(e)
  } finally {
    removing.value = false
  }
}

watch(
  () => props.eventId,
  () => {
    void loadAllRosters()
  },
  { immediate: true },
)

watch(
  () => props.stands,
  (list) => {
    if (list.length === 0) {
      selectedStandId.value = null
      colsSummary.value = []
      colSeats.value = []
      rosters.value = []
      return
    }
    if (!selectedStandId.value || !list.some((s) => s.id === selectedStandId.value)) {
      selectedStandId.value = list[0]!.id
    }
  },
  { immediate: true },
)

watch([selectedStandId, () => props.eventId], () => {
  ++colRequest
  colVersion.value = null
  colSeats.value = []
  ++tableRequest
  tableVersion.value = null
  rosters.value = []
  if (!selectedStandId.value) return
  void loadCols()
  if (viewMode.value === 'table') void loadRostersTable()
}, { immediate: true })

watch(viewMode, (mode) => {
  if (!selectedStandId.value) return
  if (mode === 'table') {
    void loadRostersTable()
  } else {
    void loadCols()
  }
})
</script>

<template>
  <div class="min-w-0 seatTab">
    <p v-if="error" class="notice" role="alert">{{ error }}</p>
    <p v-if="message" class="notice good" role="status">{{ message }}</p>

    <div v-if="stands.length === 0" class="card empty">
      <p><b>ยังไม่มีแสตนในงานนี้</b></p>
      <p class="note">ตั้งค่าแสตนให้เรียบร้อยก่อน จึงจะจัดที่นั่งนักเรียนได้</p>
    </div>

    <template v-else>
      <div class="seatToolbar">
        <div class="toolbarTop">
          <div class="line grow min-w-0">
            <select
              v-if="stands.length > 1"
              id="stand-select"
              v-model.number="selectedStandId"
              aria-label="เลือกแสตน"
              class="standSelect"
            >
              <option v-for="s in stands" :key="s.id" :value="s.id">{{ s.name }}</option>
            </select>
            <b v-else class="cut">{{ stands[0]?.name }}</b>
          </div>
          <div class="viewToggle" role="group" aria-label="มุมมองที่นั่ง">
            <button
              type="button"
              class="text"
              :aria-pressed="viewMode === 'columns'"
              @click="viewMode = 'columns'"
            >
              <PixelIcon name="grid" />ผังหลัก
            </button>
            <button
              type="button"
              class="text"
              :aria-pressed="viewMode === 'table'"
              @click="viewMode = 'table'"
            >
              <PixelIcon name="list" />ตารางรายชื่อ
            </button>
          </div>
        </div>
        <div class="progressLine">
          <small>จัดแล้ว <b class="tabular-nums">{{ formatNumber(assignedSeats) }}</b> / {{ formatNumber(totalSeats) }} · {{ progressPct }}%</small>
          <div class="progressBar" aria-hidden="true"><div :style="{ width: `${progressPct}%` }" /></div>
        </div>
      </div>

      <!-- โหมดผังหลัก: ค้นหาเป็นทางเข้าแรก, ผังย่อเป็นทางเข้าที่สอง -->
      <div v-if="viewMode === 'columns'" class="cols rosterCols">
        <div class="stack">
          <section class="card searchCard">
            <div class="cardhead">
              <h2>ค้นหาที่นั่ง</h2>
              <small v-if="!coordQuery">เช่น E17 หรือหลัก 17</small>
            </div>
            <label class="search">
              <PixelIcon name="search" />
              <input
                v-model="coordQuery"
                type="search"
                aria-label="ค้นหาตำแหน่งหรือรายชื่อ"
                placeholder="เช่น E17 หรือหลัก 17"
                autocomplete="off"
              />
            </label>

            <p v-if="coordQuery.trim().length === 0" class="note">
              พิมพ์รหัสที่นั่งหรือชื่อนักเรียน เพื่อเปิดรายละเอียดที่นั่ง
            </p>
            <div v-else class="searchResults">
              <p v-if="coordHits.length === 0" class="empty">
                ไม่พบตำแหน่งหรือรายชื่อที่ตรงกับ “{{ coordQuery }}”
              </p>
              <div
                v-for="hit in coordHits"
                :key="`${hit.standId}:${hit.rowIndex}:${hit.colIndex}`"
                :data-search-hit="`${hit.standId}:${hit.rowIndex}:${hit.colIndex}`"
                class="entry seatHit"
              >
                <button
                  type="button"
                  class="bare grow seatHitMain"
                  :aria-label="`เปิดรายละเอียดที่นั่ง ${hit.seatCode}`"
                  @click="openSeatDetail(hit)"
                >
                  <span class="seat">{{ hit.seatCode }}</span>
                  <span class="grow min-w-0">
                    <b class="cut">{{ hit.isBlocked ? 'ช่องปิด / บันได' : hit.roster ? hit.roster.student_name : 'ที่นั่งว่าง' }}</b>
                    <small class="cut">
                      {{ hit.standName }}{{ hit.roster?.student_code ? ` · ${hit.roster.student_code}` : '' }}
                    </small>
                  </span>
                </button>
                <div v-if="(canViewStunts || canEdit) && !hit.isBlocked" class="hitActions">
                  <button
                    v-if="canViewStunts"
                    type="button"
                    class="text"
                    @click="openSeatViewer(hit.rowIndex, hit.colIndex, hit.standId)"
                  >
                    ตรวจโพย
                  </button>
                  <button
                    v-if="canEdit"
                    type="button"
                    class="primary slim"
                    @click="openAssign(hit.rowIndex, hit.colIndex, hit.standId)"
                  >
                    {{ hit.roster ? 'จัดคนที่นั่งนี้' : 'จัดคน' }}
                  </button>
                </div>
              </div>
            </div>
          </section>

          <section class="card columnCard">
            <div class="cardhead">
              <h3>
                หลัก {{ selectedColMeta?.col_label ?? selectedCol + 1 }}
                <small v-if="selectedColMeta" class="headingMeta">
                  ({{ selectedColMeta.assigned_count }}/{{ Math.max(0, selectedColMeta.total_seats - selectedColMeta.blocked_count) }} ที่นั่ง)
                </small>
              </h3>
            </div>

            <div v-if="loadingColSeats" class="empty" role="status">กำลังโหลดรายชื่อ…</div>

            <div v-else class="seatList">
              <div
                v-for="seat in colSeats"
                :key="seat.row_index"
                :data-seat-row="seat.row_index"
                class="entry seatRow"
                :class="
                  highlightedSeat
                  && highlightedSeat.standId === selectedStandId
                  && highlightedSeat.colIndex === selectedCol
                  && highlightedSeat.rowIndex === seat.row_index
                    ? 'highlight'
                    : ''
                "
              >
                <span class="seat">{{ seat.seat_label }}</span>

                <template v-if="seat.is_blocked">
                  <span class="grow small muted">ช่องปิด (บันได/ทางเดิน)</span>
                </template>

                <template v-else-if="seat.roster">
                  <div class="grow min-w-0">
                    <b class="cut">{{ seat.roster.student_name }}</b>
                    <small class="cut">
                      {{ seat.roster.student_code || '' }}{{ seat.roster.classroom ? ` · ${seat.roster.classroom}` : '' }}
                    </small>
                  </div>
                  <div v-if="canEdit || canViewStunts" class="rowActions">
                    <button
                      v-if="canEdit"
                      type="button"
                      class="text"
                      @click="openAssign(seat.row_index, selectedCol)"
                    >
                      จัดคนที่นั่งนี้
                    </button>
                    <button
                      v-if="canViewStunts"
                      type="button"
                      class="text"
                      :aria-label="`ตรวจโพย ${seat.seat_label}`"
                      @click="openSeatViewer(seat.row_index, selectedCol)"
                    >
                      ตรวจโพย
                    </button>
                    <button
                      v-if="canEdit"
                      type="button"
                      class="text red"
                      :aria-label="`นำ ${seat.roster.student_name} ออกจาก ${seat.seat_label}`"
                      :disabled="removing || colVersion === null"
                      @click="removeSeat(seat)"
                    >
                      นำออก
                    </button>
                  </div>
                </template>

                <template v-else>
                  <span class="grow small muted">ว่าง</span>
                  <div class="rowActions">
                    <button
                      v-if="canViewStunts"
                      type="button"
                      class="text"
                      :aria-label="`ตรวจโพย ${seat.seat_label}`"
                      @click="openSeatViewer(seat.row_index, selectedCol)"
                    >
                      ตรวจโพย
                    </button>
                    <button
                      v-if="canEdit"
                      type="button"
                      class="primary slim"
                      @click="openAssign(seat.row_index, selectedCol)"
                    >
                      จัดคน
                    </button>
                  </div>
                </template>
              </div>
            </div>
          </section>
        </div>

        <div class="stack">
          <section class="card mapCard">
            <div class="cardhead">
              <h2>ผังแสตน</h2>
              <small v-if="!loadingCols">{{ sortedCols.length }} หลัก</small>
            </div>

            <div v-if="loadingCols" class="empty" role="status">กำลังโหลดผัง…</div>
            <template v-else>
              <div class="miniCols" role="group" aria-label="เลือกหลัก">
                <button
                  v-for="c in sortedCols"
                  :key="c.col_index"
                  type="button"
                  class="miniCol"
                  :class="colStatusClass(c)"
                  :aria-pressed="selectedCol === c.col_index"
                  @click="selectCol(c.col_index)"
                >
                  <b>หลัก {{ c.col_label }}</b>
                  <small>{{ c.assigned_count }}/{{ Math.max(0, c.total_seats - c.blocked_count) }}</small>
                </button>
              </div>
              <div class="legend">
                <span><i class="dot full" aria-hidden="true" /> เต็ม</span>
                <span><i class="dot some" aria-hidden="true" /> บางส่วน</span>
                <span><i class="dot emptyDot" aria-hidden="true" /> ว่าง</span>
              </div>
              <p class="note">มองจากสนาม · แถว A อยู่ล่าง · แตะหลักเพื่อดูรายชื่อ</p>
            </template>
          </section>
        </div>
      </div>

      <!-- โหมดตารางรายชื่อในแสตน -->
      <section v-else class="card tableCard">
        <div class="cardhead">
          <h2>รายชื่อในแสตน</h2>
          <small v-if="!loadingRosters">แสดง {{ formatNumber(filteredRosters.length) }} คน</small>
        </div>
        <label class="search">
          <PixelIcon name="search" />
          <input
            v-model="rosterQuery"
            type="search"
            placeholder="ค้นหาชื่อ / รหัส / ที่นั่ง…"
            aria-label="ค้นหารายชื่อในแสตน"
            autocomplete="off"
          />
        </label>

        <div v-if="loadingRosters" class="empty" role="status">กำลังโหลดรายชื่อ…</div>

        <div v-else-if="filteredRosters.length === 0" class="empty">
          <p><b>{{ rosters.length === 0 ? 'ยังไม่มีรายชื่อในแสตนนี้' : 'ไม่พบรายชื่อที่ค้นหา' }}</b></p>
          <p class="note">
            {{ rosters.length === 0 ? 'จัดคนในผังหลัก หรือนำเข้าจากไฟล์ CSV/XLSX' : 'ลองค้นหาด้วยคำอื่น' }}
          </p>
          <button
            v-if="rosters.length === 0 && canEdit"
            type="button"
            class="primary"
            @click="emit('goImport')"
          >
            ไปนำเข้าไฟล์
          </button>
        </div>

        <template v-else>
          <div class="desktopTable">
            <table class="rosterTable">
              <thead>
                <tr>
                  <th>ที่นั่ง</th>
                  <th>รหัส</th>
                  <th>ชื่อ-นามสกุล</th>
                  <th v-if="canEdit || canViewStunts" class="right">จัดการ</th>
                </tr>
              </thead>
              <tbody>
                <tr v-for="r in filteredRosters" :key="r.id">
                  <td class="seatCell">
                    {{ r.row_label || `แถว ${r.row_index + 1}` }} · {{ r.seat_label || r.col_index + 1 }}
                  </td>
                  <td class="mono">{{ r.student_code || '—' }}</td>
                  <td>{{ r.student_name }}</td>
                  <td v-if="canEdit || canViewStunts" class="right">
                    <div class="rowActions">
                      <button
                        v-if="canEdit"
                        type="button"
                        class="text"
                        @click="openAssign(r.row_index, r.col_index)"
                      >
                        จัดคนที่นั่งนี้
                      </button>
                      <button
                        v-if="canViewStunts"
                        type="button"
                        class="text"
                        :aria-label="`ตรวจโพย ${r.row_label ?? ''}${r.seat_label ?? ''}`"
                        @click="openSeatViewer(r.row_index, r.col_index)"
                      >
                        ตรวจโพย
                      </button>
                      <button
                        v-if="canEdit"
                        type="button"
                        class="text red"
                        :aria-label="`นำ ${r.student_name} ออกจากที่นั่ง`"
                        :disabled="removing || tableVersion === null"
                        @click="removeRosterRow(r)"
                      >
                        นำออก
                      </button>
                    </div>
                  </td>
                </tr>
              </tbody>
            </table>
          </div>

          <div class="mobileTable">
            <div v-for="r in filteredRosters" :key="r.id" class="entry">
              <div class="grow min-w-0">
                <div class="line seatLine">
                  <span class="seat">{{ r.row_label || `แถว ${r.row_index + 1}` }}{{ r.seat_label || r.col_index + 1 }}</span>
                  <span class="mono">{{ r.student_code || '—' }}</span>
                </div>
                <b>{{ r.student_name }}</b>
              </div>
              <div v-if="canEdit || canViewStunts" class="rowActions">
                <button
                  v-if="canEdit"
                  type="button"
                  class="text"
                  @click="openAssign(r.row_index, r.col_index)"
                >
                  จัดคนที่นั่งนี้
                </button>
                <button
                  v-if="canViewStunts"
                  type="button"
                  class="text"
                  :aria-label="`ตรวจโพย ${r.row_label ?? ''}${r.seat_label ?? ''}`"
                  @click="openSeatViewer(r.row_index, r.col_index)"
                >
                  ตรวจโพย
                </button>
                <button
                  v-if="canEdit"
                  type="button"
                  class="text red"
                  :aria-label="`นำ ${r.student_name} ออกจากที่นั่ง`"
                  :disabled="removing || tableVersion === null"
                  @click="removeRosterRow(r)"
                >
                  นำออก
                </button>
              </div>
            </div>
          </div>
        </template>
      </section>
    </template>

    <PixelSheet
      v-model="seatDetailOpen"
      :title="seatDetail ? `ตำแหน่ง ${seatDetail.seatCode}` : 'ตำแหน่งที่นั่ง'"
    >
      <template v-if="seatDetail">
        <p class="note">
          แถว {{ seatDetail.rowLabel }} · หลัก {{ seatDetail.colLabel }} · {{ seatDetail.standName }}
        </p>
        <div class="row mt">
          <span class="pill" :class="seatDetail.isBlocked ? 'warn' : seatDetail.roster ? 'yes' : ''">
            {{ seatDetail.isBlocked ? 'ช่องปิด' : seatDetail.roster ? 'มีผู้นั่ง' : 'ที่นั่งว่าง' }}
          </span>
        </div>
        <div v-if="seatDetail.roster" class="mt">
          <h2>{{ seatDetail.roster.student_name }}</h2>
          <p class="note">
            {{ seatDetail.roster.student_code || '' }}{{ seatDetail.roster.classroom ? ` · ${seatDetail.roster.classroom}` : '' }}
          </p>
        </div>
        <div class="divider"></div>
        <button
          v-if="canViewStunts && !seatDetail.isBlocked"
          type="button"
          class="item"
          @click="viewerFromDetail"
        >
          <PixelIcon name="book" />
          <span class="grow">
            <b>ตรวจโพย {{ seatDetail.seatCode }}</b>
            <small>ดูภาพฉากบนที่นั่งนี้</small>
          </span>
          <PixelIcon name="right" />
        </button>
        <button
          v-if="canEdit && !seatDetail.isBlocked"
          type="button"
          class="item"
          @click="assignFromDetail"
        >
          <PixelIcon name="edit" />
          <span class="grow">
            <b>{{ seatDetail.roster ? 'จัดคนที่นั่งนี้' : 'จัดคน' }}</b>
            <small>เปิดหน้าจัดคน / สลับที่นั่ง</small>
          </span>
          <PixelIcon name="right" />
        </button>
        <button type="button" class="item" @click="jumpFromDetail">
          <PixelIcon name="pin" />
          <span class="grow">
            <b>ชี้ตำแหน่งบนผัง</b>
            <small>ไปที่หลัก {{ seatDetail.colLabel }} · แถว {{ seatDetail.rowLabel }}</small>
          </span>
          <PixelIcon name="right" />
        </button>
      </template>
    </PixelSheet>
  </div>
</template>

<style scoped>
.seatToolbar {
  display: flex;
  flex-direction: column;
  gap: 4px;
  margin-bottom: 12px;
}
.toolbarTop {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 4px 12px;
}
.seatToolbar .standSelect {
  width: auto;
  max-width: 100%;
}
.progressLine {
  display: flex;
  align-items: center;
  gap: 8px;
  flex-wrap: wrap;
}
.progressBar {
  width: 88px;
  height: 6px;
  border-radius: 6px;
  background: #edf0f3;
  overflow: hidden;
}
.progressBar > div {
  height: 100%;
  border-radius: 6px;
  background: #168464;
}
.viewToggle {
  display: flex;
  gap: 4px;
  margin-left: auto;
  flex: none;
}
.viewToggle button {
  flex: none;
  white-space: nowrap;
}
.viewToggle .text[aria-pressed='true'] {
  color: var(--red);
  font-weight: 700;
}
.rosterCols {
  grid-template-columns: minmax(0, 1.45fr) minmax(0, 1fr);
  align-items: start;
}
.searchResults {
  margin-top: 10px;
}
.seatHit {
  flex-wrap: wrap;
  gap: 6px;
  min-height: 64px;
}
.seatHitMain {
  min-width: 0;
  gap: 10px;
  padding: 0;
}
.seatHitMain .seat {
  width: 48px;
  height: 40px;
  font-size: 15px;
}
.hitActions {
  display: flex;
  align-items: center;
  gap: 4px;
  flex-wrap: wrap;
  margin-left: auto;
}
.columnCard .cardhead h3 {
  font-size: 18px;
  line-height: 1.4;
}
.headingMeta {
  display: inline;
  font-weight: 400;
  margin-left: 4px;
}
.seatList {
  margin-top: 2px;
}
.seatRow {
  flex-wrap: wrap;
  gap: 8px 12px;
  min-height: 64px;
  padding: 8px 0;
}
.seatRow .seat {
  width: 48px;
  height: 40px;
  font-size: 14px;
}
.seatRow.highlight {
  border-radius: 10px;
  background: #fff1f3;
  padding-inline: 8px;
}
.rowActions {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 2px 6px;
  margin-left: auto;
}
.miniCols {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(62px, 1fr));
  gap: 6px;
  margin-top: 4px;
}
.miniCol {
  min-height: 52px;
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  gap: 2px;
  padding: 4px 2px;
  border-radius: 9px;
  border: 1px solid #d8dde4;
  background: white;
  line-height: 1.2;
  font-size: 13px;
}
.miniCol small {
  font-size: 12px;
  font-weight: 400;
  color: inherit;
  opacity: 0.85;
}
.miniCol.selected {
  background: var(--red);
  border-color: var(--red);
  color: white;
}
.miniCol.full {
  background: #e8f5ee;
  border-color: #a9d8c2;
  color: #168464;
}
.miniCol.some {
  background: #fbe9ed;
  border-color: #e5b6c1;
  color: #a51d36;
}
.legend {
  display: flex;
  flex-wrap: wrap;
  gap: 10px;
  margin-top: 10px;
  font-size: 13px;
  color: var(--muted);
}
.legend span {
  display: inline-flex;
  align-items: center;
  gap: 5px;
}
.legend .dot {
  width: 9px;
  height: 9px;
  border-radius: 3px;
  display: inline-block;
}
.legend .full { background: #a9d8c2; }
.legend .some { background: #e5b6c1; }
.legend .emptyDot { background: #dfe4ea; }
.cardhead h2,
.cardhead h3 {
  margin: 0;
}
.tableCard > .search {
  margin-top: 2px;
}
.rosterTable {
  width: 100%;
  border-collapse: collapse;
  margin-top: 12px;
  font-size: 14px;
}
.rosterTable th {
  text-align: left;
  font-weight: 600;
  color: var(--muted);
  font-size: 13px;
  padding: 6px 8px 8px 0;
  border-bottom: 1px solid var(--line);
}
.rosterTable td {
  padding: 9px 8px 9px 0;
  border-bottom: 1px solid var(--line);
  vertical-align: middle;
}
.rosterTable tr:last-child td {
  border-bottom: 0;
}
.rosterTable .right {
  text-align: right;
}
.seatCell {
  font-weight: 600;
  white-space: nowrap;
}
.mono {
  font-family: ui-monospace, monospace;
  font-size: 12px;
  color: var(--muted);
}
.desktopTable {
  display: block;
  overflow-x: auto;
}
.mobileTable {
  display: none;
  margin-top: 8px;
}
.mobileTable .entry {
  flex-wrap: wrap;
  gap: 6px 10px;
}
.seatLine {
  gap: 8px;
}
.mobileTable .seat {
  width: auto;
  min-width: 44px;
  height: 34px;
  padding: 0 8px;
  font-size: 14px;
}
@media (max-width: 960px) {
  .rosterCols {
    grid-template-columns: 1fr;
  }
}
@media (max-width: 720px) {
  .desktopTable {
    display: none;
  }
  .mobileTable {
    display: block;
  }
  .viewToggle {
    margin-left: 0;
  }
}
</style>
