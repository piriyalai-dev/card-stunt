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
import AppButton from '@/components/ui/AppButton.vue'
import AppEmptyState from '@/components/ui/AppEmptyState.vue'
import IconButton from '@/components/ui/IconButton.vue'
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
  if (selectedCol.value === c.col_index) {
    return 'border-brand bg-brand text-white'
  }
  if (available > 0 && c.assigned_count >= available) {
    return 'border-ok-line bg-ok-soft text-ok-strong hover:border-ok-solid'
  }
  if (c.assigned_count > 0) {
    return 'border-brand/30 bg-brand-tint text-brand hover:border-brand'
  }
  return 'border-line bg-surface text-ink-2 hover:border-ink-3 hover:text-ink-1'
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
  <div class="min-w-0 space-y-4">
    <p v-if="error" class="rounded-control border border-danger/30 bg-danger-soft px-3 py-2 text-caption text-danger">
      {{ error }}
    </p>
    <p v-if="message" class="rounded-control border border-ok-line bg-ok-soft px-3 py-2 text-caption font-semibold text-ok-strong">
      {{ message }}
    </p>

    <AppEmptyState
      v-if="stands.length === 0"
      icon="bi-grid-3x3-gap"
      title="ยังไม่มีแสตนในงานนี้"
      description="ตั้งค่าแสตนให้เรียบร้อยก่อน จึงจะจัดที่นั่งนักเรียนได้"
    />

    <template v-else>
      <!-- ค้นหาพิกัด (รวมที่นั่งว่าง) หรือชื่อนักเรียน -->
      <section class="rounded-card border border-line bg-surface p-3.5 space-y-2.5">
        <div class="relative">
          <i class="bi bi-search pointer-events-none absolute left-3 top-1/2 -translate-y-1/2 text-ink-3" aria-hidden="true" />
          <input
            v-model="coordQuery"
            type="search"
            aria-label="ค้นหาตำแหน่งหรือรายชื่อ"
            placeholder="ค้นหาตำแหน่ง (เช่น E17) หรือชื่อ / รหัสนักเรียน"
            class="field min-h-[48px] !pl-9 text-sm"
          />
        </div>

        <div
          v-if="coordQuery.trim().length > 0"
          class="divide-y divide-line overflow-hidden rounded-control border border-line bg-surface"
        >
          <p v-if="coordHits.length === 0" class="px-3 py-3 text-caption text-ink-3">
            ไม่พบตำแหน่งหรือรายชื่อที่ตรงกับ “{{ coordQuery }}”
          </p>
          <div
            v-for="hit in coordHits"
            :key="`${hit.standId}:${hit.rowIndex}:${hit.colIndex}`"
            :data-search-hit="`${hit.standId}:${hit.rowIndex}:${hit.colIndex}`"
            class="flex flex-wrap items-center gap-2 px-3 py-2"
          >
            <button
              type="button"
              class="flex min-h-[48px] min-w-[min(100%,11rem)] flex-1 items-start gap-2.5 text-left hover:text-brand"
              @click="jumpToHit(hit)"
            >
              <span class="min-w-[48px] shrink-0 rounded-control bg-canvas px-2 py-1 text-center font-mono text-sm font-bold text-ink-1">
                {{ hit.seatCode }}
              </span>
              <span class="min-w-0 flex-1">
                <span class="block break-words text-sm font-semibold text-ink-1">
                  {{ hit.isBlocked ? 'ช่องปิด / บันได' : hit.roster ? hit.roster.student_name : 'ที่นั่งว่าง' }}
                </span>
                <span class="block break-words text-caption text-ink-2">
                  {{ hit.standName }}{{ hit.roster?.student_code ? ` · ${hit.roster.student_code}` : '' }}
                </span>
              </span>
            </button>
            <div class="flex min-w-0 max-w-full flex-wrap items-center gap-1">
              <AppButton
                v-if="canViewStunts && !hit.isBlocked"
                size="lg"
                variant="secondary"
                class="!h-auto !min-h-12 !max-w-full !whitespace-normal !px-3 text-center"
                @click="openSeatViewer(hit.rowIndex, hit.colIndex, hit.standId)"
              >
                ตรวจโพย
              </AppButton>
              <AppButton
                v-if="canEdit && !hit.isBlocked"
                size="lg"
                variant="secondary"
                class="!h-auto !min-h-12 !max-w-full !whitespace-normal !px-3 text-center"
                @click="openAssign(hit.rowIndex, hit.colIndex, hit.standId)"
              >
                {{ hit.roster ? 'จัดคนที่นั่งนี้' : 'จัดคน' }}
              </AppButton>
            </div>
          </div>
        </div>
      </section>

      <!-- แถวควบคุม: เลือกแสตน + progress + ตัวสลับมุมมอง [ผังหลัก | ตารางรายชื่อ] -->
      <div class="rounded-card border border-line bg-surface p-3.5">
        <div class="flex flex-wrap items-center gap-3">
          <div v-if="stands.length > 1" class="min-w-[min(100%,11rem)] flex-1 sm:max-w-xs">
            <label class="sr-only" for="stand-select">เลือกแสตน</label>
            <select id="stand-select" v-model.number="selectedStandId" class="field min-h-[48px] text-sm">
              <option v-for="s in stands" :key="s.id" :value="s.id">{{ s.name }}</option>
            </select>
          </div>
          <div v-else class="text-sm font-bold text-ink-1">
            {{ stands[0]?.name }}
          </div>

          <div class="min-w-[min(100%,10rem)] flex-1">
            <div class="flex items-center justify-between text-caption text-ink-2">
              <span>จัดแล้ว <b class="text-ink-1 tabular-nums">{{ formatNumber(assignedSeats) }}</b> / {{ formatNumber(totalSeats) }} ที่นั่ง</span>
              <span class="tabular-nums font-semibold">{{ progressPct }}%</span>
            </div>
            <div class="mt-1 h-2 w-full overflow-hidden rounded-full bg-canvas">
              <div class="h-full rounded-full bg-brand transition-all" :style="{ width: `${progressPct}%` }" />
            </div>
          </div>

          <!-- View Toggle: ผังหลัก | ตารางรายชื่อ -->
          <div class="inline-flex max-w-full flex-wrap rounded-control border border-line bg-canvas p-0.5" role="group" aria-label="มุมมองที่นั่ง">
            <button
              type="button"
              class="flex min-h-[48px] items-center gap-1.5 rounded-[10px] px-3 text-xs font-semibold transition-colors"
              :class="viewMode === 'columns' ? 'bg-surface text-brand shadow-sm' : 'text-ink-2 hover:text-ink-1'"
              @click="viewMode = 'columns'"
            >
              <i class="bi bi-columns-gap" aria-hidden="true" />
              ผังหลัก
            </button>
            <button
              type="button"
              class="flex min-h-[48px] items-center gap-1.5 rounded-[10px] px-3 text-xs font-semibold transition-colors"
              :class="viewMode === 'table' ? 'bg-surface text-brand shadow-sm' : 'text-ink-2 hover:text-ink-1'"
              @click="viewMode = 'table'"
            >
              <i class="bi bi-table" aria-hidden="true" />
              ตารางรายชื่อ
            </button>
          </div>
        </div>
      </div>

      <!-- โหมด 1: ผังหลัก (Wrapping Mini-Map + รายการแถวของหลักที่เลือก) -->
      <template v-if="viewMode === 'columns'">
        <div v-if="loadingCols" class="h-44 rounded-card border border-line bg-surface skeleton-shimmer" />

        <template v-else>
          <!-- Mini-Map Wrapping Grid: เห็นครบทุกหลักใน 1 จอบนมือถือ ไม่ต้องไถข้าง -->
          <section class="rounded-card border border-line bg-surface p-3.5">
            <div class="mb-2.5 flex flex-wrap items-center justify-between gap-2">
              <h3 class="text-sm font-bold text-ink-1">ผังทุกหลัก ({{ sortedCols.length }} หลัก)</h3>
              <div class="flex flex-wrap items-center gap-3 text-[11px] text-ink-3">
                <span class="inline-flex items-center gap-1">
                  <span class="h-2.5 w-2.5 rounded-sm border border-ok-line bg-ok-soft" aria-hidden="true" /> เต็ม
                </span>
                <span class="inline-flex items-center gap-1">
                  <span class="h-2.5 w-2.5 rounded-sm border border-brand/30 bg-brand-tint" aria-hidden="true" /> บางส่วน
                </span>
                <span class="inline-flex items-center gap-1">
                  <span class="h-2.5 w-2.5 rounded-sm border border-line bg-surface" aria-hidden="true" /> ว่าง
                </span>
              </div>
            </div>

            <div class="grid grid-cols-[repeat(auto-fill,minmax(min(100%,3.75rem),1fr))] gap-1.5">
              <button
                v-for="c in sortedCols"
                :key="c.col_index"
                type="button"
                class="flex min-h-[48px] min-w-0 flex-col items-center justify-center rounded-control border px-1 py-1.5 text-center transition-colors"
                :class="colStatusClass(c)"
                @click="selectCol(c.col_index)"
              >
                <span class="max-w-full break-words text-xs font-bold leading-tight">หลัก {{ c.col_label }}</span>
                <span
                  class="mt-0.5 text-[11px] tabular-nums leading-tight"
                  :class="selectedCol === c.col_index ? 'text-white/90' : 'opacity-80'"
                >
                  {{ c.assigned_count }}/{{ Math.max(0, c.total_seats - c.blocked_count) }}
                </span>
              </button>
            </div>
          </section>

          <!-- รายชื่อที่นั่งในหลักที่เลือก (บน → ล่าง) -->
          <section class="rounded-card border border-line bg-surface p-3.5">
            <div class="mb-3 flex items-center justify-between gap-2">
              <h3 class="font-display text-title-m font-bold text-ink-1">
                หลัก {{ selectedColMeta?.col_label ?? selectedCol + 1 }}
                <span v-if="selectedColMeta" class="ml-1 text-caption font-normal text-ink-2">
                  ({{ selectedColMeta.assigned_count }}/{{ Math.max(0, selectedColMeta.total_seats - selectedColMeta.blocked_count) }} ที่นั่ง)
                </span>
              </h3>
            </div>

            <div v-if="loadingColSeats" class="space-y-2">
              <div v-for="n in 4" :key="n" class="h-12 rounded-control bg-canvas skeleton-shimmer" />
            </div>

            <div v-else class="divide-y divide-line">
              <div
                v-for="seat in colSeats"
                :key="seat.row_index"
                :data-seat-row="seat.row_index"
                class="flex flex-wrap items-center gap-2 py-2.5 first:pt-0 last:pb-0"
                :class="
                  highlightedSeat
                  && highlightedSeat.standId === selectedStandId
                  && highlightedSeat.colIndex === selectedCol
                  && highlightedSeat.rowIndex === seat.row_index
                    ? 'rounded-control bg-brand-tint/40 px-2'
                    : ''
                "
              >
                <span class="w-14 shrink-0 font-mono text-caption font-bold text-ink-2">{{ seat.seat_label }}</span>

                <template v-if="seat.is_blocked">
                  <span class="flex-1 text-sm text-ink-3">ช่องปิด (บันได/ทางเดิน)</span>
                  <i class="bi bi-slash-circle text-ink-3" aria-hidden="true" />
                </template>

                <template v-else-if="seat.roster">
                  <div class="min-w-[min(100%,11rem)] flex-1">
                    <div class="break-words text-sm font-semibold text-ink-1">{{ seat.roster.student_name }}</div>
                    <div class="break-words text-[11px] text-ink-3">
                      {{ seat.roster.student_code || '' }}{{ seat.roster.classroom ? ` · ${seat.roster.classroom}` : '' }}
                    </div>
                  </div>
                  <div v-if="canEdit || canViewStunts" class="flex min-w-0 max-w-full flex-wrap items-center gap-1">
                    <AppButton
                      v-if="canEdit"
                      size="lg"
                      variant="secondary"
                      class="!h-auto !min-h-12 !max-w-full !whitespace-normal !px-3 text-center"
                      @click="openAssign(seat.row_index, selectedCol)"
                    >
                      จัดคนที่นั่งนี้
                    </AppButton>
                    <IconButton
                      v-if="canViewStunts"
                      icon="bi-book"
                      size="lg"
                      :label="`ตรวจโพย ${seat.seat_label}`"
                      @click="openSeatViewer(seat.row_index, selectedCol)"
                    />
                    <IconButton
                      v-if="canEdit"
                      icon="bi-person-dash"
                      size="lg"
                      danger
                      :label="`นำ ${seat.roster.student_name} ออกจาก ${seat.seat_label}`"
                      :disabled="removing || colVersion === null"
                      @click="removeSeat(seat)"
                    />
                  </div>
                </template>

                <template v-else>
                  <span class="min-w-[min(100%,11rem)] flex-1 text-sm text-ink-3">ว่าง</span>
                  <div class="flex min-w-0 max-w-full flex-wrap items-center gap-1">
                    <IconButton
                      v-if="canViewStunts"
                      icon="bi-book"
                      size="lg"
                      :label="`ตรวจโพย ${seat.seat_label}`"
                      @click="openSeatViewer(seat.row_index, selectedCol)"
                    />
                    <AppButton
                      v-if="canEdit"
                      size="lg"
                      variant="secondary"
                      class="!h-auto !min-h-12 !max-w-full !whitespace-normal !px-3 text-center"
                      @click="openAssign(seat.row_index, selectedCol)"
                    >
                      <template #icon><i class="bi bi-person-plus" aria-hidden="true" /></template>
                      จัดคน
                    </AppButton>
                  </div>
                </template>
              </div>
            </div>
          </section>
        </template>
      </template>

      <!-- โหมด 2: ตารางรายชื่อในแสตน (แก้ไข/เปลี่ยนคน/นำออกได้) -->
      <section v-else class="rounded-card border border-line bg-surface p-3.5">
        <div class="mb-3 flex flex-wrap items-center justify-between gap-2">
          <div class="relative min-w-0 flex-1 sm:max-w-xs">
            <i class="bi bi-search pointer-events-none absolute left-3 top-1/2 -translate-y-1/2 text-ink-3" aria-hidden="true" />
            <input
              v-model="rosterQuery"
              type="search"
              placeholder="ค้นหาชื่อ / รหัส / ที่นั่ง…"
              class="field min-h-[48px] !pl-9 text-sm"
            />
          </div>
          <span class="text-caption text-ink-2">
            แสดง {{ formatNumber(filteredRosters.length) }} คน
          </span>
        </div>

        <div v-if="loadingRosters" class="h-32 rounded-control bg-canvas skeleton-shimmer" />

        <AppEmptyState
          v-else-if="filteredRosters.length === 0"
          compact
          icon="bi-people"
          :title="rosters.length === 0 ? 'ยังไม่มีรายชื่อในแสตนนี้' : 'ไม่พบรายชื่อที่ค้นหา'"
          :description="rosters.length === 0 ? 'จัดคนในผังหลัก หรือนำเข้าจากไฟล์ CSV/XLSX' : 'ลองค้นหาด้วยคำอื่น'"
        >
          <AppButton v-if="rosters.length === 0 && canEdit" size="lg" variant="secondary" @click="emit('goImport')">
            ไปนำเข้าไฟล์
          </AppButton>
        </AppEmptyState>

        <template v-else>
          <!-- Desktop Table -->
          <div class="hidden overflow-x-auto md:block">
            <table class="w-full text-sm">
              <thead class="border-b border-line text-left text-caption text-ink-2">
                <tr>
                  <th class="py-2 pr-3 font-semibold">ที่นั่ง</th>
                  <th class="py-2 pr-3 font-semibold">รหัส</th>
                  <th class="py-2 pr-3 font-semibold">ชื่อ-นามสกุล</th>
                  <th v-if="canEdit || canViewStunts" class="py-2 text-right font-semibold">จัดการ</th>
                </tr>
              </thead>
              <tbody class="divide-y divide-line">
                <tr v-for="r in filteredRosters" :key="r.id">
                  <td class="py-2.5 pr-3 font-semibold text-ink-1">
                    {{ r.row_label || `แถว ${r.row_index + 1}` }} · {{ r.seat_label || r.col_index + 1 }}
                  </td>
                  <td class="py-2.5 pr-3 font-mono text-xs text-ink-2">{{ r.student_code || '—' }}</td>
                  <td class="py-2.5 pr-3 font-medium text-ink-1">{{ r.student_name }}</td>
                  <td v-if="canEdit || canViewStunts" class="py-2.5 text-right">
                    <div class="inline-flex items-center gap-1">
                      <AppButton
                        v-if="canEdit"
                        size="lg"
                        variant="secondary"
                        @click="openAssign(r.row_index, r.col_index)"
                      >
                        จัดคนที่นั่งนี้
                      </AppButton>
                      <IconButton
                        v-if="canViewStunts"
                        icon="bi-book"
                        size="lg"
                        :label="`ตรวจโพย ${r.row_label ?? ''}${r.seat_label ?? ''}`"
                        @click="openSeatViewer(r.row_index, r.col_index)"
                      />
                      <IconButton
                        v-if="canEdit"
                        icon="bi-trash3"
                        size="lg"
                        danger
                        :label="`นำ ${r.student_name} ออกจากที่นั่ง`"
                        :disabled="removing || tableVersion === null"
                        @click="removeRosterRow(r)"
                      />
                    </div>
                  </td>
                </tr>
              </tbody>
            </table>
          </div>

          <!-- Mobile Card List -->
          <div class="divide-y divide-line md:hidden">
            <div v-for="r in filteredRosters" :key="r.id" class="flex flex-wrap items-center gap-2 py-2.5">
              <div class="min-w-[min(100%,11rem)] flex-1">
                <div class="flex flex-wrap items-baseline gap-2">
                  <span class="text-sm font-semibold text-brand">
                    {{ r.row_label || `แถว ${r.row_index + 1}` }} · {{ r.seat_label || r.col_index + 1 }}
                  </span>
                  <span class="font-mono text-xs text-ink-3">{{ r.student_code || '—' }}</span>
                </div>
                <div class="break-words text-sm font-medium text-ink-1">{{ r.student_name }}</div>
              </div>
              <div v-if="canEdit || canViewStunts" class="flex min-w-0 max-w-full flex-wrap items-center gap-1">
                <AppButton
                  v-if="canEdit"
                  size="lg"
                  variant="secondary"
                  class="!h-auto !min-h-12 !max-w-full !whitespace-normal !px-3 text-center"
                  @click="openAssign(r.row_index, r.col_index)"
                >
                  จัดคนที่นั่งนี้
                </AppButton>
                <IconButton
                  v-if="canViewStunts"
                  icon="bi-book"
                  size="lg"
                  :label="`ตรวจโพย ${r.row_label ?? ''}${r.seat_label ?? ''}`"
                  @click="openSeatViewer(r.row_index, r.col_index)"
                />
                <IconButton
                  v-if="canEdit"
                  icon="bi-trash3"
                  size="lg"
                  danger
                  :label="`นำ ${r.student_name} ออกจากที่นั่ง`"
                  :disabled="removing || tableVersion === null"
                  @click="removeRosterRow(r)"
                />
              </div>
            </div>
          </div>
        </template>
      </section>
    </template>
  </div>
</template>
