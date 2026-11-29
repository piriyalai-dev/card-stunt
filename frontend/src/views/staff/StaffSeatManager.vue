<script setup lang="ts">
/**
 * 👥 จัดการที่นั่งแสตนรายแถว (admin + staff)
 *
 * Flow: เลือกงาน → เลือกแสตน → แถบเลือกแถว (progress) → การ์ดตำแหน่ง
 * - กด "ลงชื่อ" → เปิดหน้าใหม่ /admin/staff-seats/assign/... (ไม่ใช้ popup)
 * - กลับจากหน้าลงชื่อจะมี query event/stand/row → กลับไปแถวเดิม
 * - "ถอด" ยังทำในหน้านี้ (ยืนยันก่อน)
 */
import { computed, onMounted, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { listEvents } from '@/services/events'
import { listStands } from '@/services/stands'
import { importRoster } from '@/services/rosters'
import { createExport } from '@/services/exports'
import {
  fetchRowsSummary,
  fetchRowSeats,
  unassignSeat,
  type RowSeat,
  type RowSummary,
} from '@/services/staffSeats'
import type { EventOut, StandOut } from '@/types/domain'

const route = useRoute()
const router = useRouter()

const events = ref<EventOut[]>([])
const stands = ref<StandOut[]>([])
const selectedEventId = ref<number | null>(null)
const selectedStandId = ref<number | null>(null)
const rowsSummary = ref<RowSummary[]>([])
const selectedRow = ref(0)
const rowSeats = ref<RowSeat[]>([])
const loading = ref(false)
const error = ref('')
const notice = ref('')

// 🎯 ค่าที่ส่งกลับมาจากหน้าลงชื่อ (ใช้แค่รอบแรก — ไม่ให้ทับแถวที่ผู้ใช้เลือกทีหลัง)
const initial = {
  event: Number(route.query.event),
  stand: Number(route.query.stand),
  row: Number(route.query.row),
  assigned: route.query.assigned === '1',
}
let restoredEvent = false
let restoredStand = false
let restoredRow = false

const totalSeats = computed(() => rowsSummary.value.reduce((n, r) => n + r.total_seats, 0))
const assignedSeats = computed(() => rowsSummary.value.reduce((n, r) => n + r.assigned_count, 0))

async function loadEvents(): Promise<void> {
  events.value = await listEvents()
  selectedEventId.value =
    !restoredEvent && events.value.some((e) => e.id === initial.event)
      ? initial.event
      : (events.value[0]?.id ?? null)
  restoredEvent = true
}

async function loadStands(): Promise<void> {
  if (!selectedEventId.value) return
  stands.value = await listStands(selectedEventId.value)
  selectedStandId.value =
    !restoredStand && stands.value.some((s) => s.id === initial.stand)
      ? initial.stand
      : (stands.value[0]?.id ?? null)
  restoredStand = true
}

async function loadRowsSummary(): Promise<void> {
  if (!selectedEventId.value || !selectedStandId.value) return
  rowsSummary.value = await fetchRowsSummary(selectedEventId.value, selectedStandId.value)
  const exists = rowsSummary.value.some((r) => r.row_index === selectedRow.value)
  if (!restoredRow && rowsSummary.value.some((r) => r.row_index === initial.row)) {
    selectedRow.value = initial.row
  } else if (!exists) {
    selectedRow.value = rowsSummary.value[0]?.row_index ?? 0
  }
  restoredRow = true
}

async function loadRow(): Promise<void> {
  if (!selectedEventId.value || !selectedStandId.value) return
  rowSeats.value = await fetchRowSeats(selectedEventId.value, selectedStandId.value, selectedRow.value)
}

async function reloadAll(): Promise<void> {
  loading.value = true
  error.value = ''
  try {
    await loadRowsSummary()
    await loadRow()
  } catch (e) {
    error.value = e instanceof Error ? e.message : 'โหลดข้อมูลไม่สำเร็จ'
  } finally {
    loading.value = false
  }
}

async function onEventChange(): Promise<void> {
  selectedStandId.value = null
  stands.value = []
  rowsSummary.value = []
  rowSeats.value = []
  loading.value = true
  error.value = ''
  try {
    await loadStands()
    await reloadAll()
  } catch (e) {
    error.value = e instanceof Error ? e.message : 'โหลดแสตนไม่สำเร็จ'
    loading.value = false
  }
}

async function onStandChange(): Promise<void> {
  await reloadAll()
}

function selectRow(index: number): void {
  selectedRow.value = index
  void loadRow().catch((e: unknown) => {
    error.value = e instanceof Error ? e.message : 'โหลดแถวไม่สำเร็จ'
  })
}

function goAssign(col: number): void {
  if (!selectedEventId.value || !selectedStandId.value) return
  void router.push({
    name: 'staff-seat-assign',
    params: {
      eventId: selectedEventId.value,
      standId: selectedStandId.value,
      rowIndex: selectedRow.value,
      colIndex: col,
    },
  })
}

async function removeSeat(col: number): Promise<void> {
  if (!selectedEventId.value || !selectedStandId.value) return
  const seat = rowSeats.value.find((s) => s.col_index === col)
  const name = seat?.roster?.student_name
  if (!window.confirm(name ? `ถอด ${name} ออกจากที่นั่งนี้?` : 'ถอดชื่อออกจากที่นั่งนี้?')) return
  try {
    await unassignSeat(selectedEventId.value, selectedStandId.value, selectedRow.value, col)
    await reloadAll()
  } catch (e) {
    error.value = e instanceof Error ? e.message : 'ถอดชื่อไม่สำเร็จ'
  }
}

async function onImport(event: Event): Promise<void> {
  const input = event.target as HTMLInputElement
  const file = input.files?.[0]
  if (!file || !selectedEventId.value || !selectedStandId.value) return
  try {
    const res = await importRoster(selectedEventId.value, selectedStandId.value, file)
    await reloadAll()
    notice.value = `นำเข้า ${res.inserted} รายการ${res.errors.length ? ` · มีข้อผิดพลาด ${res.errors.length} รายการ` : ''}`
  } catch (e) {
    error.value = e instanceof Error ? e.message : 'นำเข้าไม่สำเร็จ'
  }
  input.value = ''
}

async function onExport(format: 'pdf' | 'csv'): Promise<void> {
  if (!selectedEventId.value) return
  try {
    await createExport(selectedEventId.value, {
      format,
      stand_id: selectedStandId.value,
      scope: selectedStandId.value ? 'stand' : 'event',
    })
    notice.value = 'สร้างงานส่งออกแล้ว — ดูสถานะที่แท็บ "รายชื่อ & Export"'
  } catch (e) {
    error.value = e instanceof Error ? e.message : 'ส่งออกไม่สำเร็จ'
  }
}

onMounted(async () => {
  loading.value = true
  try {
    await loadEvents()
    await loadStands()
    await reloadAll()
    if (initial.assigned) notice.value = 'ลงชื่อที่นั่งเรียบร้อยแล้ว'
  } catch (e) {
    error.value = e instanceof Error ? e.message : 'โหลดข้อมูลไม่สำเร็จ'
    loading.value = false
  }
})
</script>

<template>
  <div class="mx-auto w-full max-w-5xl">
    <header class="mb-4">
      <h1 class="font-display text-title-l font-bold text-ink-1">จัดการที่นั่งแสตน</h1>
      <p class="mt-0.5 text-caption text-ink-2">
        ค้นชื่อจาก PIRIvoice แล้ววางลงตำแหน่ง · กด “ลงชื่อ” เพื่อเปิดหน้าลงชื่อที่นั่ง
      </p>
    </header>

    <p v-if="error" class="mb-3 rounded-control bg-danger-soft px-3 py-2 text-sm text-danger">{{ error }}</p>
    <p v-if="notice" class="mb-3 rounded-control bg-brand-tint px-3 py-2 text-sm font-semibold text-brand">{{ notice }}</p>

    <!-- เลือกงาน + แสตน -->
    <div class="mb-4 grid gap-3 sm:grid-cols-2">
      <label class="block">
        <span class="text-caption font-semibold text-ink-2">งาน</span>
        <select v-model="selectedEventId" class="mt-1 h-11 w-full rounded-control border border-line bg-surface px-3 text-body" @change="onEventChange">
          <option v-for="e in events" :key="e.id" :value="e.id">{{ e.name }}</option>
        </select>
      </label>
      <label class="block">
        <span class="text-caption font-semibold text-ink-2">แสตน</span>
        <select v-model="selectedStandId" class="mt-1 h-11 w-full rounded-control border border-line bg-surface px-3 text-body" @change="onStandChange">
          <option v-for="s in stands" :key="s.id" :value="s.id">{{ s.name }}</option>
        </select>
      </label>
    </div>

    <!-- progress + ปุ่ม import/export -->
    <div class="mb-4 flex flex-wrap items-center gap-3 rounded-card border border-line bg-surface p-3">
      <div class="flex-1">
        <div class="text-caption text-ink-2">จัดแล้ว {{ assignedSeats }} / {{ totalSeats }} ที่นั่ง</div>
        <div class="mt-1 h-2 w-full overflow-hidden rounded-full bg-line">
          <div class="h-full rounded-full bg-brand transition-all" :style="{ width: `${totalSeats ? (assignedSeats / totalSeats) * 100 : 0}%` }" />
        </div>
      </div>
      <label class="cursor-pointer rounded-control border border-line px-3 py-2 text-sm font-semibold text-ink-2 hover:border-brand">
        นำเข้า Excel
        <input type="file" accept=".csv,.xlsx" class="hidden" @change="onImport" />
      </label>
      <button type="button" class="rounded-control border border-line px-3 py-2 text-sm font-semibold text-ink-2 hover:border-brand" @click="onExport('pdf')">ส่งออก PDF</button>
      <button type="button" class="rounded-control border border-line px-3 py-2 text-sm font-semibold text-ink-2 hover:border-brand" @click="onExport('csv')">ส่งออก CSV</button>
    </div>

    <!-- แถบเลือกแถว -->
    <div class="mb-4 flex gap-2 overflow-x-auto pb-1">
      <button
        v-for="r in rowsSummary"
        :key="r.row_index"
        type="button"
        class="shrink-0 rounded-control px-3 py-2 text-sm font-semibold transition-colors"
        :class="selectedRow === r.row_index ? 'bg-brand text-white' : 'bg-surface text-ink-2 hover:bg-brand-tint'"
        @click="selectRow(r.row_index)"
      >
        แถว {{ r.row_label }}
        <span class="ml-1 text-[11px]" :class="selectedRow === r.row_index ? 'text-white/80' : 'text-ink-3'">
          {{ r.assigned_count }}/{{ r.total_seats - r.blocked_count }}
        </span>
      </button>
    </div>

    <!-- การ์ดตำแหน่งในแถว -->
    <div v-if="loading" class="py-10 text-center text-ink-3">กำลังโหลด…</div>
    <div v-else class="grid grid-cols-4 gap-2 sm:grid-cols-6 md:grid-cols-8">
      <div
        v-for="seat in rowSeats"
        :key="seat.col_index"
        class="rounded-control border p-2 text-center transition-colors"
        :class="seat.is_blocked ? 'border-line bg-line/40 opacity-50' : seat.roster ? 'border-brand bg-brand-tint' : 'border-line bg-surface hover:border-brand'"
      >
        <div class="text-caption font-semibold text-ink-2">{{ seat.seat_label }}</div>
        <template v-if="seat.is_blocked">
          <i class="bi bi-x-circle text-ink-3" aria-hidden="true" />
        </template>
        <template v-else-if="seat.roster">
          <div class="mt-0.5 truncate text-[11px] font-semibold text-ink-1">{{ seat.roster.student_name }}</div>
          <div v-if="seat.roster.student_code" class="truncate text-[10px] text-ink-3">{{ seat.roster.student_code }}</div>
          <button type="button" class="mt-1 text-[10px] font-semibold text-danger hover:underline" @click="removeSeat(seat.col_index)">ถอด</button>
        </template>
        <template v-else>
          <button type="button" class="mt-1 text-[11px] font-semibold text-brand hover:underline" @click="goAssign(seat.col_index)">ลงชื่อ</button>
        </template>
      </div>
    </div>
  </div>
</template>
