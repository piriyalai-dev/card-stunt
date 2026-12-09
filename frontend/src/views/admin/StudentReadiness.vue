<script setup lang="ts">
import { computed, ref } from 'vue'
import { useRoute } from 'vue-router'
import PageHeader from '@/components/ui/PageHeader.vue'
import StandReadinessCard from '@/components/readiness/StandReadinessCard.vue'
import SeatInspectDrawer from '@/components/readiness/SeatInspectDrawer.vue'
import { useEventContext } from '@/composables/eventContext'
import { useReadinessPoll } from '@/composables/useReadinessPoll'
import {
  CUE_LABELS,
  READINESS_COLORS,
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

const statusFilter = ref<'all' | ReadinessSeatState>('all')
const cueFilter = ref<'all' | ReadinessCueState>('all')
const search = ref('')
const selected = ref<{ standId: number; row: number; col: number } | null>(null)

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

const selectedStand = computed<ReadinessStand | null>(() => {
  if (!selected.value) return null
  return data.value?.stands.find((s) => s.id === selected.value?.standId) ?? null
})

const selectedSeat = computed<ReadinessSeat | null>(() =>
  findSeat(selectedStand.value, selected.value?.row ?? null, selected.value?.col ?? null),
)

const drawerOpen = computed({
  get: () => selected.value !== null,
  set: (open: boolean) => {
    if (!open) selected.value = null
  },
})

const summary = computed(() => data.value?.summary ?? null)

const statusChipClass: Record<string, string> = {
  healthy: 'border-ok-line bg-ok-soft text-ok-strong',
  degraded: 'border-warn/30 bg-warn-soft text-warn',
  unreachable: 'border-danger/30 bg-danger-soft text-danger',
  unknown: 'border-line bg-canvas text-ink-2',
}

const cueChipClass: Record<string, string> = {
  synced: 'border-ok-line bg-ok-soft text-ok-strong',
  received_not_applied: 'border-warn/30 bg-warn-soft text-warn',
  stale: 'border-danger/30 bg-danger-soft text-danger',
  none: 'border-line bg-canvas text-ink-2',
}

const statusOptions: Array<{ value: 'all' | ReadinessSeatState; label: string }> = [
  { value: 'all', label: 'ทั้งหมด' },
  { value: 'unreachable', label: 'แดง' },
  { value: 'degraded', label: 'เหลือง' },
  { value: 'unknown', label: 'เทา' },
  { value: 'healthy', label: 'เขียว' },
]

const cueOptions: Array<{ value: 'all' | ReadinessCueState; label: string }> = [
  { value: 'all', label: 'ทุกสถานะ ACK' },
  { value: 'received_not_applied', label: 'รับแล้วไม่แสดง' },
  { value: 'stale', label: 'ค้างเวอร์ชัน' },
  { value: 'none', label: 'ยังไม่มี ACK' },
  { value: 'synced', label: 'แสดงแล้ว' },
]

function selectSeat(stand: ReadinessStand, seat: ReadinessSeat): void {
  selected.value = { standId: stand.id, row: seat.row_index, col: seat.col_index }
}

function onMapClick(stand: ReadinessStand, cell: { row: number; col: number }): void {
  selected.value = { standId: stand.id, row: cell.row, col: cell.col }
}

function seatLabel(seat: ReadinessSeat): string {
  return `${seat.row_label}${seat.seat_label}`
}
</script>

<template>
  <div class="space-y-5">
    <PageHeader
      title="ตรวจความพร้อมนักเรียน"
      description="เขียว = ยืนยัน SSE แล้ว · เหลือง = ไม่เสถียร/หน้าจอไม่แสดง · แดง = ติดต่อไม่ได้ · เทา = ยังไม่เคยเชื่อมต่อ"
    >
      <template #actions>
        <button
          type="button"
          class="h-11 rounded-control border border-line px-4 text-sm font-semibold text-ink-2 hover:border-brand hover:text-brand disabled:opacity-50"
          :disabled="pulsing"
          @click="checkAgain"
        >
          {{ pulsing ? 'กำลังตรวจ…' : 'ตรวจซ้ำ' }}
        </button>
      </template>
    </PageHeader>

    <p
      v-if="stale"
      class="rounded-control border border-warn/30 bg-warn-soft px-3 py-2 text-caption font-semibold text-warn"
    >
      ข้อมูลอาจล่าช้า — เชื่อมต่อรอบล่าสุดไม่สำเร็จ หรือเกิน 10 วินาทีที่แล้ว
    </p>

    <p
      v-if="data && !data.presence_enabled"
      class="rounded-control border border-line bg-canvas px-3 py-2 text-caption font-semibold text-ink-2"
    >
      ระบบติดตามสถานะยังไม่เปิดใช้งาน (PRESENCE_ENABLED=false) — แสดงเฉพาะผังและรายชื่อ
    </p>
    <p
      v-else-if="data && !data.presence_available"
      class="rounded-control border border-warn/30 bg-warn-soft px-3 py-2 text-caption font-semibold text-warn"
    >
      อ่านสถานะเรียลไทม์ไม่ได้ (Redis) — ที่นั่งทั้งหมดแสดงเป็น “ยังไม่เชื่อมต่อ” ชั่วคราว
    </p>

    <div v-if="loading && !data" class="rounded-card border border-line bg-surface p-6 text-body text-ink-2">
      กำลังโหลดความพร้อม…
    </div>

    <div
      v-else-if="fatal"
      class="rounded-card border border-line bg-surface p-6 text-center text-body text-ink-2"
    >
      {{ error }}
    </div>

    <template v-else-if="data && summary">
      <section class="rounded-card border border-line bg-surface p-4">
        <div class="flex flex-wrap items-center gap-x-5 gap-y-2 text-caption">
          <span class="font-semibold text-ink-1">
            คิวสด seq {{ data.live.live_seq }}
            <span v-if="data.live.is_active" class="text-brand">· กำลังแสดง</span>
            <span v-else class="text-ink-3">· หยุดอยู่</span>
          </span>
          <span class="text-ink-3">
            อัปเดต {{ formatAgeMs(dataAgeMs) }}
            <span v-if="data.data_age_ms"> · cache {{ Math.round(data.data_age_ms / 1000) }} วิ</span>
          </span>
          <span class="ml-auto text-ink-2">มีชื่อ {{ summary.assigned }}/{{ summary.seats_total }} · ว่าง {{ summary.empty }}</span>
        </div>

        <div class="mt-3 grid grid-cols-2 gap-2 sm:grid-cols-3 lg:grid-cols-6">
          <div class="rounded-control border border-ok-line bg-ok-soft px-3 py-2">
            <p class="text-[11px] font-semibold text-ok-strong">เขียว</p>
            <p class="text-title-m font-bold text-ok-strong">{{ summary.healthy }}</p>
          </div>
          <div class="rounded-control border border-warn/30 bg-warn-soft px-3 py-2">
            <p class="text-[11px] font-semibold text-warn">เหลือง</p>
            <p class="text-title-m font-bold text-warn">{{ summary.degraded }}</p>
          </div>
          <div class="rounded-control border border-danger/30 bg-danger-soft px-3 py-2">
            <p class="text-[11px] font-semibold text-danger">แดง</p>
            <p class="text-title-m font-bold text-danger">{{ summary.unreachable }}</p>
          </div>
          <div class="rounded-control border border-line bg-canvas px-3 py-2">
            <p class="text-[11px] font-semibold text-ink-3">เทา</p>
            <p class="text-title-m font-bold text-ink-2">{{ summary.unknown }}</p>
          </div>
          <div class="rounded-control border border-line bg-canvas px-3 py-2">
            <p class="text-[11px] font-semibold text-ink-3">ว่าง</p>
            <p class="text-title-m font-bold text-ink-2">{{ summary.empty }}</p>
          </div>
          <div class="rounded-control border border-line bg-canvas px-3 py-2">
            <p class="text-[11px] font-semibold text-ink-3">บันได/ปิด</p>
            <p class="text-title-m font-bold text-ink-2">{{ summary.blocked }}</p>
          </div>
        </div>

        <div class="mt-3 flex flex-wrap items-center gap-2 text-[11px] font-semibold text-ink-2">
          <span class="flex items-center gap-1"><span class="h-3 w-3 rounded-sm border border-ink-3/30" :style="{ backgroundColor: READINESS_COLORS.healthy }" />{{ STATUS_LABELS.healthy }}</span>
          <span class="flex items-center gap-1"><span class="h-3 w-3 rounded-sm border border-ink-3/30" :style="{ backgroundColor: READINESS_COLORS.degraded }" />{{ STATUS_LABELS.degraded }}</span>
          <span class="flex items-center gap-1"><span class="h-3 w-3 rounded-sm border border-ink-3/30" :style="{ backgroundColor: READINESS_COLORS.unreachable }" />{{ STATUS_LABELS.unreachable }}</span>
          <span class="flex items-center gap-1"><span class="h-3 w-3 rounded-sm border border-ink-3/30" :style="{ backgroundColor: READINESS_COLORS.unknown }" />{{ STATUS_LABELS.unknown }}</span>
          <span class="flex items-center gap-1"><span class="h-3 w-3 rounded-sm border border-line" :style="{ backgroundColor: READINESS_COLORS.empty }" />ว่าง</span>
          <span class="flex items-center gap-1"><span class="h-3 w-3 rounded-sm" :style="{ backgroundColor: READINESS_COLORS.blocked }" />บันได/ปิด</span>
          <span class="ml-auto">ACK: {{ summary.cue.synced }} แสดง · {{ summary.cue.received_not_applied }} รับไม่แสดง · {{ summary.cue.stale }} ค้าง</span>
        </div>
        <p v-if="summary.unmapped || summary.unassigned_identities" class="mt-2 text-[11px] text-ink-3">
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
            class="h-9 rounded-full border px-3 text-caption font-semibold"
            :class="statusFilter === opt.value ? 'border-brand bg-brand-tint text-brand' : 'border-line text-ink-2'"
            @click="statusFilter = opt.value"
          >
            {{ opt.label }}
          </button>
          <select
            v-model="cueFilter"
            class="h-9 rounded-control border border-line bg-surface px-2 text-caption text-ink-2"
            aria-label="กรองตามการรับฉาก"
          >
            <option v-for="opt in cueOptions" :key="opt.value" :value="opt.value">{{ opt.label }}</option>
          </select>
          <input
            v-model="search"
            type="search"
            class="h-9 min-w-0 flex-1 rounded-control border border-line bg-surface px-3 text-caption text-ink-1"
            placeholder="ค้นชื่อ / รหัส / ที่นั่ง"
          />
          <span class="text-caption text-ink-3">{{ filteredSeats.length }} คน</span>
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
        <p v-if="filteredSeats.length === 0" class="text-caption text-ink-3">
          ไม่มีนักเรียนที่ตรงกับตัวกรอง
        </p>
        <div v-else class="max-h-[28rem] overflow-y-auto">
          <button
            v-for="{ stand, seat } in filteredSeats"
            :key="`${stand.id}:${seat.row_index}:${seat.col_index}`"
            type="button"
            class="flex w-full items-center gap-2 border-b border-line px-1 py-2 text-left last:border-b-0"
            @click="selectSeat(stand, seat)"
          >
            <span class="w-12 shrink-0 font-mono text-caption font-semibold text-ink-1">{{ seatLabel(seat) }}</span>
            <span class="min-w-0 flex-1 truncate text-caption text-ink-1">
              {{ seat.student_name }}
              <span class="text-ink-3">· {{ stand.name }}</span>
            </span>
            <span class="rounded-full border px-2 py-0.5 text-[10px] font-bold" :class="statusChipClass[seat.state]">
              {{ STATUS_LABELS[seat.state] }}
            </span>
            <span class="hidden rounded-full border px-2 py-0.5 text-[10px] font-bold sm:inline" :class="cueChipClass[seat.cue.state]">
              {{ CUE_LABELS[seat.cue.state] }}
            </span>
          </button>
        </div>
      </section>
    </template>

    <div v-else-if="error" class="rounded-card border border-line bg-surface p-6 text-center text-body text-ink-2">
      {{ error }}
    </div>

    <SeatInspectDrawer
      v-model="drawerOpen"
      :stand="selectedStand"
      :seat="selectedSeat"
      :cell="selected ? { row: selected.row, col: selected.col } : null"
      :live-seq="data?.live.live_seq ?? 0"
    />
  </div>
</template>
