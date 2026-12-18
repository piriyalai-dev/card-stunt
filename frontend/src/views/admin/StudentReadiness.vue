<script setup lang="ts">
import { computed, ref } from 'vue'
import { useRoute } from 'vue-router'
import PixelIcon from '@/components/pixel/PixelIcon.vue'
import PixelTitle from '@/components/pixel/PixelTitle.vue'
import StandReadinessCard from '@/components/readiness/StandReadinessCard.vue'
import SeatInspectDrawer from '@/components/readiness/SeatInspectDrawer.vue'
import { useEventContext } from '@/composables/eventContext'
import { useReadinessPoll } from '@/composables/useReadinessPoll'
import {
  CUE_LABELS,
  STATUS_LABELS,
} from '@/constants/readiness'
import { findSeat, formatAgeMs } from '@/lib/readiness'
import { pulseReadiness } from '@/services/readiness'
import type {
  ReadinessCueState,
  ReadinessSeat,
  ReadinessSeatState,
  ReadinessStand,
} from '@/types/presence'

const route = useRoute()
const ctx = useEventContext()

const eventId = computed<number | null>(() => {
  const fromCtx = ctx?.event.value?.id
  if (fromCtx) return fromCtx
  const raw = Number(route.params.eventId)
  return Number.isFinite(raw) && raw > 0 ? raw : null
})

const {
  data, loading, error, fatal, stale, dataAgeMs, refresh,
} = useReadinessPoll(() => eventId.value)

const pulsing = ref(false)

async function checkAgain(): Promise<void> {
  const id = eventId.value
  if (!id || pulsing.value) return
  pulsing.value = true
  try {
    // ให้ generator ส่ง probe รอบถัดไป (budget-guarded) แล้วค่อย poll ข้อมูลใหม่
    await pulseReadiness(id)
  } catch {
    /* pulse ล้มเหลวไม่ควรทำให้หน้าพัง — poll ปกติยังทำงาน */
  } finally {
    pulsing.value = false
  }
  refresh()
}

const PAGE_SIZE = 20
const statusFilter = ref<'all' | ReadinessSeatState>('all')
const cueFilter = ref<'all' | ReadinessCueState>('all')
const search = ref('')
const visibleLimit = ref(PAGE_SIZE)
/** เน้นตำแหน่งที่เลือกค้างบนผังจนกว่าจะเปลี่ยนพิกัด */
const selected = ref<{ standId: number; row: number; col: number } | null>(null)
const drawerOpen = ref(false)

const SEVERITY: Record<ReadinessSeatState, number> = {
  unreachable: 0,
  degraded: 1,
  unknown: 2,
  healthy: 3,
}

const allSeats = computed(() => {
  const stands = data.value?.stands ?? []
  return stands.flatMap((stand) =>
    stand.seats.map((seat) => ({ stand, seat })),
  )
})

const filteredSeats = computed(() => {
  const needle = search.value.trim().toLowerCase()
  return allSeats.value
    .filter(({ seat }) => statusFilter.value === 'all' || seat.state === statusFilter.value)
    .filter(({ seat }) => cueFilter.value === 'all' || seat.cue.state === cueFilter.value)
    .filter(({ seat }) => {
      if (!needle) return true
      return (
        seat.student_name.toLowerCase().includes(needle)
        || (seat.student_code ?? '').toLowerCase().includes(needle)
        || `${seat.row_label}${seat.seat_label}`.toLowerCase().includes(needle)
      )
    })
    .sort(
      (a, b) =>
        SEVERITY[a.seat.state] - SEVERITY[b.seat.state]
        || a.seat.row_index - b.seat.row_index
        || a.seat.col_index - b.seat.col_index,
    )
})

const hasActiveFilters = computed(
  () => statusFilter.value !== 'all' || cueFilter.value !== 'all' || search.value.trim().length > 0,
)

function clearFilters(): void {
  statusFilter.value = 'all'
  cueFilter.value = 'all'
  search.value = ''
  visibleLimit.value = PAGE_SIZE
}

const displayedSeats = computed(() => filteredSeats.value.slice(0, visibleLimit.value))

const selectedStand = computed<ReadinessStand | null>(() => {
  if (!selected.value) return null
  return data.value?.stands.find((s) => s.id === selected.value?.standId) ?? null
})

const selectedSeat = computed<ReadinessSeat | null>(() =>
  findSeat(selectedStand.value, selected.value?.row ?? null, selected.value?.col ?? null),
)

const summary = computed(() => data.value?.summary ?? null)

const summaryStats = computed(() => {
  const s = summary.value
  if (!s) return []
  return [
    { key: 'healthy', label: STATUS_LABELS.healthy, value: s.healthy, tone: 'ok' },
    { key: 'degraded', label: STATUS_LABELS.degraded, value: s.degraded, tone: 'warn' },
    { key: 'unreachable', label: STATUS_LABELS.unreachable, value: s.unreachable, tone: 'bad' },
    { key: 'unknown', label: STATUS_LABELS.unknown, value: s.unknown, tone: 'muted' },
    { key: 'empty', label: 'ว่าง', value: s.empty, tone: 'muted' },
    { key: 'blocked', label: 'บันได/ปิด', value: s.blocked, tone: 'muted' },
  ]
})

const statusOptions: Array<{ value: 'all' | ReadinessSeatState; label: string }> = [
  { value: 'all', label: 'ทั้งหมด' },
  { value: 'unreachable', label: STATUS_LABELS.unreachable },
  { value: 'degraded', label: STATUS_LABELS.degraded },
  { value: 'unknown', label: STATUS_LABELS.unknown },
  { value: 'healthy', label: STATUS_LABELS.healthy },
]

const cueOptions: Array<{ value: 'all' | ReadinessCueState; label: string }> = [
  { value: 'all', label: 'ทุกสถานะการรับคิว' },
  { value: 'received_not_applied', label: CUE_LABELS.received_not_applied },
  { value: 'stale', label: CUE_LABELS.stale },
  { value: 'none', label: CUE_LABELS.none },
  { value: 'synced', label: CUE_LABELS.synced },
]

function selectSeat(stand: ReadinessStand, seat: ReadinessSeat): void {
  selected.value = { standId: stand.id, row: seat.row_index, col: seat.col_index }
  drawerOpen.value = true
}

function onMapClick(stand: ReadinessStand, cell: { row: number; col: number }): void {
  selected.value = { standId: stand.id, row: cell.row, col: cell.col }
  drawerOpen.value = true
}

function seatLabel(seat: ReadinessSeat): string {
  return `${seat.row_label}${seat.seat_label}`
}

function isSelectedRow(standId: number, seat: ReadinessSeat): boolean {
  return selected.value?.standId === standId
    && selected.value.row === seat.row_index
    && selected.value.col === seat.col_index
}
</script>

<template>
  <div class="pixel-ref readiness-page">
    <PixelTitle title="การเชื่อมต่อ">
      <template #badge>
        <span v-if="data" :class="data.live.is_active ? 'liveTag' : 'pill'">
          <i class="dot" />{{ data.live.is_active ? 'กำลังคุมคิวสด' : 'รอบคิวสดยังไม่เริ่ม' }}
        </span>
      </template>
      <template #actions>
        <button type="button" class="text" :disabled="pulsing" @click="checkAgain">
          <PixelIcon name="wifi" />{{ pulsing ? 'กำลังตรวจ…' : 'ตรวจสัญญาณอีกครั้ง' }}
        </button>
      </template>
    </PixelTitle>

    <p class="note connectivity-note">
      สถานะเครือข่ายและหน้าจออุปกรณ์ขณะนี้ (ไม่ใช้แทนการมาถึงสนามหรือการยืนยันพร้อมของคน)
      · <b>สถานะเครือข่ายไม่ใช่การยืนยันพร้อม</b>
    </p>

    <div v-if="stale" class="notice" role="status">
      ข้อมูลล่าสุด {{ formatAgeMs(dataAgeMs) }} · อาจเปลี่ยนแล้ว (กำลังเชื่อมต่อใหม่)
    </div>

    <div v-if="data && !data.presence_enabled" class="notice">
      ระบบติดตามการเชื่อมต่อยังไม่เปิดใช้งาน (แสดงเป็น “{{ STATUS_LABELS.unknown }}” พร้อมรายชื่อในผัง)
    </div>
    <div v-else-if="data && !data.presence_available" class="notice">
      อ่านสถานะเครือข่ายชั่วคราวไม่ได้ — ตำแหน่งทั้งหมดแสดงเป็น “{{ STATUS_LABELS.unknown }}”
    </div>

    <section v-if="loading && !data" class="card loading-card" role="status">
      <p class="note">กำลังโหลดข้อมูลการเชื่อมต่อ…</p>
    </section>

    <section
      v-else-if="(fatal || error) && !data"
      class="card error-card"
      role="alert"
    >
      <p class="red">{{ error }}</p>
      <button v-if="!fatal" type="button" @click="refresh">ลองใหม่</button>
    </section>

    <template v-else-if="data && summary">
      <div class="cols readiness-grid">
        <div class="stack">
          <section class="card summary-card">
            <div class="cardhead">
              <h2>สรุปสถานะเครือข่าย</h2>
              <span class="small">ล่าสุด {{ formatAgeMs(dataAgeMs) }}</span>
            </div>
            <p class="note summary-note">
              มีชื่อ {{ summary.assigned }}/{{ summary.seats_total }} · ว่าง {{ summary.empty }}
              · <b>สถานะเครือข่ายไม่ใช่การยืนยันพร้อม</b>
            </p>
            <div class="conn-grid" role="list" aria-label="สรุปสถานะการเชื่อมต่อ">
              <div
                v-for="item in summaryStats"
                :key="item.key"
                class="conn-stat"
                :class="`tone-${item.tone}`"
                role="listitem"
              >
                <span class="conn-label">{{ item.label }}</span>
                <b class="conn-value">{{ item.value }}</b>
              </div>
            </div>
            <p v-if="summary.unmapped || summary.unassigned_identities" class="note">
              <span v-if="summary.unmapped">ไม่ถูกวาดในผัง {{ summary.unmapped }} แถว (ช่องปิด/ซ้ำ/นอกผัง)</span>
              <span v-if="summary.unassigned_identities"> · เชื่อมต่อแต่ไม่มีชื่อในผัง {{ summary.unassigned_identities }} คน</span>
            </p>
          </section>

          <div v-if="data.stands.length > 0" class="stack readiness-maps">
            <div class="between map-title">
              <h2>ผังแสตน</h2>
              <span class="small">{{ data.stands.length }} แสตน · แตะแถวเพื่อดูรายละเอียด</span>
            </div>
            <StandReadinessCard
              v-for="stand in data.stands"
              :key="stand.id"
              class="readiness-stand-card"
              :stand="stand"
              :selected="selected && selected.standId === stand.id ? { row: selected.row, col: selected.col } : null"
              @seat-click="onMapClick(stand, $event)"
            />
          </div>
          <section v-else class="card">
            <p class="empty">งานนี้ยังไม่มีผังแสตน</p>
          </section>
        </div>

        <div class="stack">
          <section class="card list-card">
            <div class="cardhead">
              <h2>รายชื่อตามตัวกรอง</h2>
              <span class="small">{{ filteredSeats.length }} คน</span>
            </div>

            <label class="search">
              <PixelIcon name="search" />
              <input
                v-model="search"
                type="search"
                placeholder="ค้นชื่อ / รหัส / ที่นั่ง"
                aria-label="ค้นหาชื่อ รหัส หรือที่นั่ง"
              />
            </label>

            <div class="tabs status-tabs" role="group" aria-label="กรองตามสถานะ">
              <button
                v-for="opt in statusOptions"
                :key="opt.value"
                type="button"
                :class="{ selected: statusFilter === opt.value }"
                :aria-pressed="statusFilter === opt.value"
                @click="statusFilter = opt.value"
              >
                {{ opt.label }}
              </button>
            </div>

            <select v-model="cueFilter" class="cue-filter" aria-label="กรองตามการรับฉาก">
              <option v-for="opt in cueOptions" :key="opt.value" :value="opt.value">{{ opt.label }}</option>
            </select>

            <div v-if="filteredSeats.length === 0" class="empty-block">
              <p class="empty">
                {{ allSeats.length === 0 ? 'ยังไม่มีรายชื่อในผังแสตน' : 'ไม่มีรายการในตัวกรองนี้' }}
              </p>
              <button v-if="hasActiveFilters" type="button" @click="clearFilters">
                ล้างตัวกรอง
              </button>
            </div>

            <div v-else class="seat-list">
              <button
                v-for="{ stand, seat } in displayedSeats"
                :key="`${stand.id}:${seat.row_index}:${seat.col_index}`"
                type="button"
                class="item readiness-row"
                :class="{ highlight: isSelectedRow(stand.id, seat) }"
                @click="selectSeat(stand, seat)"
              >
                <span class="seat">{{ seatLabel(seat) }}</span>
                <span class="grow">
                  <b class="cut">{{ seat.student_name }}</b>
                  <small class="cut">
                    {{ stand.name }} · {{ STATUS_LABELS[seat.state] }}<template v-if="seat.student_code"> · {{ seat.student_code }}</template>
                  </small>
                </span>
                <span class="status-pill" :class="`state-${seat.state}`">
                  {{ STATUS_LABELS[seat.state] }}
                </span>
                <span class="chev"><PixelIcon name="right" /></span>
              </button>
            </div>

            <button
              v-if="filteredSeats.length > visibleLimit"
              type="button"
              class="full mt"
              @click="visibleLimit += PAGE_SIZE"
            >
              ดูเพิ่ม (เหลืออีก {{ filteredSeats.length - visibleLimit }} คน)
            </button>
          </section>
        </div>
      </div>
    </template>

    <SeatInspectDrawer
      v-model="drawerOpen"
      :event-id="eventId"
      :stand="selectedStand"
      :seat="selectedSeat"
      :cell="selected ? { row: selected.row, col: selected.col } : null"
      :live-seq="data?.live.live_seq ?? 0"
    />
  </div>
</template>

<style scoped>
.readiness-page {
  display: grid;
  gap: 4px;
}
.connectivity-note {
  margin: 0 0 10px;
}
.readiness-grid {
  align-items: start;
}
.loading-card,
.error-card {
  display: grid;
  gap: 10px;
  justify-items: start;
}
.summary-card .summary-note {
  margin-top: 0;
}
.conn-grid {
  display: grid;
  grid-template-columns: repeat(6, minmax(0, 1fr));
  gap: 8px;
  margin-top: 12px;
}
.conn-stat {
  border: 1px solid var(--line);
  border-radius: 10px;
  padding: 9px 10px;
  background: var(--paper);
  display: grid;
  gap: 2px;
}
.conn-label {
  font-size: 12px;
  color: var(--muted);
  line-height: 1.35;
}
.conn-value {
  font-size: 22px;
  line-height: 1.2;
  font-weight: 700;
}
.conn-stat.tone-ok .conn-value {
  color: var(--green);
}
.conn-stat.tone-warn .conn-value {
  color: var(--amber);
}
.conn-stat.tone-bad .conn-value {
  color: var(--red);
}
.conn-stat.tone-muted .conn-value {
  color: var(--ink);
}
.readiness-maps {
  gap: 12px;
}
.map-title {
  gap: 8px;
  align-items: baseline;
}
/* Restyle the shared readiness map card to the approved Reference card language
   without touching its component logic or the shared StandStatusMap. */
.readiness-stand-card {
  background: #fff;
  border: 1px solid var(--line);
  border-radius: 16px;
  padding: var(--pad);
  box-shadow: 0 2px 3px #13244102;
}
.readiness-stand-card :deep(header) {
  margin-bottom: 6px;
}
.readiness-stand-card :deep(h3) {
  font-size: 19px;
  line-height: 1.45;
  font-weight: 700;
}
.readiness-stand-card :deep(ul[aria-label="คำอธิบายสีบนผัง"]) {
  gap: 4px 10px;
  font-size: 13px;
  padding-top: 8px;
}
.readiness-stand-card :deep(select),
.readiness-stand-card :deep(.field) {
  border: 1px solid #d8dde4;
  border-radius: 10px;
  background: #fff;
  min-height: 48px;
}
.list-card {
  display: grid;
  gap: 10px;
}
.list-card .cardhead {
  margin-bottom: 0;
}
.status-tabs {
  flex-wrap: wrap;
  gap: 2px 14px;
  margin-bottom: 2px;
}
.status-tabs button {
  min-height: 44px;
}
.cue-filter {
  width: 100%;
}
.seat-list {
  display: grid;
}
.readiness-row {
  min-height: 60px;
  gap: 10px;
  padding: 8px 6px;
  margin-inline: -6px;
  border-radius: 10px;
}
.readiness-row.highlight {
  background: #fff1f3;
}
.readiness-row .seat {
  width: 48px;
  height: 40px;
  font-size: 16px;
}
.readiness-row .grow {
  overflow: hidden;
}
.readiness-row b {
  font-size: 15px;
  line-height: 1.35;
}
.readiness-row small {
  font-size: 13px;
}
.status-pill {
  font-size: 12px;
  font-weight: 600;
  padding: 3px 7px;
  border-radius: 6px;
  white-space: nowrap;
  flex: none;
}
.status-pill.state-healthy {
  background: #e8f5ee;
  color: var(--green);
}
.status-pill.state-degraded {
  background: #fff3df;
  color: var(--amber);
}
.status-pill.state-unreachable {
  background: #fff0f2;
  color: var(--red);
}
.status-pill.state-unknown {
  background: #f1f3f6;
  color: #526071;
}
.empty-block {
  display: grid;
  gap: 10px;
  justify-items: start;
}
@media (max-width: 700px) {
  .conn-grid {
    grid-template-columns: repeat(3, minmax(0, 1fr));
  }
  .readiness-stand-card {
    border-radius: 14px;
  }
}
@media (max-width: 600px) {
  .status-pill {
    display: none;
  }
  .readiness-row {
    gap: 8px;
  }
}
@media (max-width: 359px) {
  .conn-grid {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }
}
</style>
