<script setup lang="ts">
import { computed, ref } from 'vue'
import { useRoute } from 'vue-router'
import AppButton from '@/components/ui/AppButton.vue'
import PageHeader from '@/components/ui/PageHeader.vue'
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

const statusChipClass: Record<string, string> = {
  healthy: 'border-ok-line bg-ok-soft text-ok-strong',
  degraded: 'border-warn/30 bg-warn-soft text-warn',
  unreachable: 'border-danger/30 bg-danger-soft text-danger',
  unknown: 'border-line bg-canvas text-ink-2',
}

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
</script>

<template>
  <div class="min-w-0 space-y-5">
    <PageHeader
      title="การเชื่อมต่อ"
      description="สถานะเครือข่ายและหน้าจออุปกรณ์ขณะนี้ (ไม่ใช้แทนการมาถึงสนามหรือการยืนยันพร้อมของคน)"
    >
      <template #actions>
        <AppButton
          variant="secondary"
          size="lg"
          :loading="pulsing"
          @click="checkAgain"
        >
          {{ pulsing ? 'กำลังตรวจ…' : 'ตรวจสัญญาณอีกครั้ง' }}
        </AppButton>
      </template>
    </PageHeader>

    <p
      v-if="stale"
      class="rounded-control border border-warn/30 bg-warn-soft px-3 py-2 text-caption font-semibold text-warn"
    >
      ข้อมูลล่าสุด {{ formatAgeMs(dataAgeMs) }} · อาจเปลี่ยนแล้ว (กำลังเชื่อมต่อใหม่)
    </p>

    <p
      v-if="data && !data.presence_enabled"
      class="rounded-control border border-line bg-canvas px-3 py-2 text-caption font-semibold text-ink-2"
    >
      ระบบติดตามการเชื่อมต่อยังไม่เปิดใช้งาน (แสดงเป็น “{{ STATUS_LABELS.unknown }}” พร้อมรายชื่อในผัง)
    </p>
    <p
      v-else-if="data && !data.presence_available"
      class="rounded-control border border-warn/30 bg-warn-soft px-3 py-2 text-caption font-semibold text-warn"
    >
      อ่านสถานะเครือข่ายชั่วคราวไม่ได้ — ตำแหน่งทั้งหมดแสดงเป็น “{{ STATUS_LABELS.unknown }}”
    </p>

    <div v-if="loading && !data" class="rounded-card border border-line bg-surface p-6 text-body text-ink-2">
      กำลังโหลดข้อมูลการเชื่อมต่อ…
    </div>

    <div
      v-else-if="(fatal || error) && !data"
      class="space-y-3 rounded-card border border-danger/30 bg-danger-soft p-6 text-center text-body text-danger"
    >
      <p>{{ error }}</p>
      <AppButton v-if="!fatal" variant="secondary" size="lg" @click="refresh">
        ลองใหม่
      </AppButton>
    </div>

    <template v-else-if="data && summary">
      <section class="rounded-card border border-line bg-surface p-4">
        <div class="flex flex-wrap items-center gap-x-4 gap-y-1 text-caption">
          <span class="font-semibold text-ink-1">
            {{ data.live.is_active ? 'กำลังคุมคิวสด' : 'รอบคิวสดยังไม่เริ่ม' }}
          </span>
          <span class="text-ink-3">
            ล่าสุด {{ formatAgeMs(dataAgeMs) }}
          </span>
          <span class="ml-auto text-ink-2">
            มีชื่อ {{ summary.assigned }}/{{ summary.seats_total }} · ว่าง {{ summary.empty }}
          </span>
        </div>

        <div class="mt-3 grid grid-cols-2 gap-2 sm:grid-cols-3 lg:grid-cols-6">
          <div class="rounded-control border border-ok-line bg-ok-soft px-3 py-2">
            <p class="text-caption font-semibold text-ok-strong">{{ STATUS_LABELS.healthy }}</p>
            <p class="text-title-m font-bold tabular-nums text-ok-strong">{{ summary.healthy }}</p>
          </div>
          <div class="rounded-control border border-warn/30 bg-warn-soft px-3 py-2">
            <p class="text-caption font-semibold text-warn">{{ STATUS_LABELS.degraded }}</p>
            <p class="text-title-m font-bold tabular-nums text-warn">{{ summary.degraded }}</p>
          </div>
          <div class="rounded-control border border-danger/30 bg-danger-soft px-3 py-2">
            <p class="text-caption font-semibold text-danger">{{ STATUS_LABELS.unreachable }}</p>
            <p class="text-title-m font-bold tabular-nums text-danger">{{ summary.unreachable }}</p>
          </div>
          <div class="rounded-control border border-line bg-canvas px-3 py-2">
            <p class="text-caption font-semibold text-ink-2">{{ STATUS_LABELS.unknown }}</p>
            <p class="text-title-m font-bold tabular-nums text-ink-1">{{ summary.unknown }}</p>
          </div>
          <div class="rounded-control border border-line bg-canvas px-3 py-2">
            <p class="text-caption font-semibold text-ink-2">ว่าง</p>
            <p class="text-title-m font-bold tabular-nums text-ink-1">{{ summary.empty }}</p>
          </div>
          <div class="rounded-control border border-line bg-canvas px-3 py-2">
            <p class="text-caption font-semibold text-ink-2">บันได/ปิด</p>
            <p class="text-title-m font-bold tabular-nums text-ink-1">{{ summary.blocked }}</p>
          </div>
        </div>

        <p v-if="summary.unmapped || summary.unassigned_identities" class="mt-2 text-caption text-ink-2">
          <span v-if="summary.unmapped">ไม่ถูกวาดในผัง {{ summary.unmapped }} แถว (ช่องปิด/ซ้ำ/นอกผัง)</span>
          <span v-if="summary.unassigned_identities"> · เชื่อมต่อแต่ไม่มีชื่อในผัง {{ summary.unassigned_identities }} คน</span>
        </p>
      </section>

      <section class="rounded-card border border-line bg-surface p-4">
        <div class="flex flex-wrap items-center gap-2">
          <button
            v-for="opt in statusOptions"
            :key="opt.value"
            type="button"
            class="min-h-[48px] rounded-full border px-3.5 text-caption font-semibold transition-colors"
            :class="statusFilter === opt.value ? 'border-brand bg-brand-tint text-brand' : 'border-line text-ink-2 hover:bg-canvas'"
            :aria-pressed="statusFilter === opt.value"
            @click="statusFilter = opt.value"
          >
            {{ opt.label }}
          </button>
          <select
            v-model="cueFilter"
            class="field min-h-[48px] min-w-[160px] flex-1 text-caption text-ink-1 sm:flex-none"
            aria-label="กรองตามการรับฉาก"
          >
            <option v-for="opt in cueOptions" :key="opt.value" :value="opt.value">{{ opt.label }}</option>
          </select>
          <input
            v-model="search"
            type="search"
            class="field min-h-[48px] min-w-[160px] flex-1 text-sm text-ink-1"
            placeholder="ค้นชื่อ / รหัส / ที่นั่ง"
            aria-label="ค้นหาชื่อ รหัส หรือที่นั่ง"
          />
          <span class="text-caption text-ink-2 tabular-nums">{{ filteredSeats.length }} คน</span>
        </div>
      </section>

      <div v-if="data.stands.length === 0" class="rounded-card border border-line bg-surface p-6 text-center text-body text-ink-2">
        งานนี้ยังไม่มีผังแสตน
      </div>

      <StandReadinessCard
        v-for="stand in data.stands"
        :key="stand.id"
        :stand="stand"
        :selected="selected && selected.standId === stand.id ? { row: selected.row, col: selected.col } : null"
        @seat-click="onMapClick(stand, $event)"
      />

      <section class="rounded-card border border-line bg-surface p-4">
        <h3 class="mb-2 text-title-m font-bold text-ink-1">รายชื่อตามตัวกรอง</h3>
        <div v-if="filteredSeats.length === 0" class="space-y-3 py-2 text-caption text-ink-2">
          <p>{{ allSeats.length === 0 ? 'ยังไม่มีรายชื่อในผังแสตน' : 'ไม่มีรายการในตัวกรองนี้' }}</p>
          <AppButton v-if="hasActiveFilters" variant="secondary" size="lg" @click="clearFilters">
            ล้างตัวกรอง
          </AppButton>
        </div>
        <div v-else class="space-y-3">
          <div class="divide-y divide-line">
            <button
              v-for="{ stand, seat } in displayedSeats"
              :key="`${stand.id}:${seat.row_index}:${seat.col_index}`"
              type="button"
              class="flex min-h-[48px] w-full flex-wrap items-center gap-2 px-2 py-2 text-left transition-colors hover:bg-canvas"
              @click="selectSeat(stand, seat)"
            >
              <span class="min-w-[48px] shrink-0 font-mono text-caption font-bold text-ink-1">{{ seatLabel(seat) }}</span>
              <span class="min-w-0 flex-1 truncate text-sm font-medium text-ink-1">
                {{ seat.student_name }}
                <span class="text-caption text-ink-2">· {{ stand.name }}</span>
              </span>
              <span class="rounded-full border px-2.5 py-0.5 text-[11px] font-bold" :class="statusChipClass[seat.state]">
                {{ STATUS_LABELS[seat.state] }}
              </span>
            </button>
          </div>
          <AppButton
            v-if="filteredSeats.length > visibleLimit"
            variant="secondary"
            size="lg"
            block
            @click="visibleLimit += PAGE_SIZE"
          >
            ดูเพิ่ม (เหลืออีก {{ filteredSeats.length - visibleLimit }} คน)
          </AppButton>
        </div>
      </section>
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
