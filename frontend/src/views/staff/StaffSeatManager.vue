<script setup lang="ts">
/**
 * 👥 จัดการที่นั่งแสตนรายแถว (admin + staff)
 *
 * Flow: เลือกงาน → เลือกแสตน → แถบเลือกแถว (progress) → การ์ดตำแหน่ง → วางคนลงที่นั่ง
 * - ค้นชื่อจาก PIRIvoice (scope=students) → PUT seat · ชนที่นั่งเดิม → conflict modal (move/swap)
 */
import { computed, onMounted, ref, watch } from 'vue'
import { listEvents } from '@/services/events'
import { listStands } from '@/services/stands'
import { importRoster } from '@/services/rosters'
import { createExport } from '@/services/exports'
import PirivoiceUserSearchInput from '@/components/PirivoiceUserSearchInput.vue'
import {
  assignSeat,
  fetchRowsSummary,
  fetchRowSeats,
  unassignSeat,
  type RowSeat,
  type RowSummary,
} from '@/services/staffSeats'
import type { EventOut, StandOut, PirivoiceUserSearchItem } from '@/types/domain'
import type { ApiError } from '@/services/api'

const events = ref<EventOut[]>([])
const stands = ref<StandOut[]>([])
const selectedEventId = ref<number | null>(null)
const selectedStandId = ref<number | null>(null)
const rowsSummary = ref<RowSummary[]>([])
const selectedRow = ref(0)
const rowSeats = ref<RowSeat[]>([])
const loading = ref(false)
const error = ref('')
const message = ref('')

// assign modal
const assignTarget = ref<{ row: number; col: number } | null>(null)
const assigning = ref(false)

// conflict modal (409)
const conflict = ref<{
  pirivoice_user_id: number
  user: PirivoiceUserSearchItem
  conflict_seat: { row_index: number; col_index: number; row_label: string | null; seat_label: string | null }
} | null>(null)

const totalSeats = computed(() => rowsSummary.value.reduce((n, r) => n + r.total_seats, 0))
const assignedSeats = computed(() => rowsSummary.value.reduce((n, r) => n + r.assigned_count, 0))

async function loadEvents(): Promise<void> {
  try {
    events.value = await listEvents()
  } catch (e) {
    error.value = e instanceof Error ? e.message : 'โหลดงานไม่สำเร็จ'
  }
}

async function loadStands(): Promise<void> {
  if (!selectedEventId.value) return
  stands.value = await listStands(selectedEventId.value)
  selectedStandId.value = stands.value[0]?.id ?? null
}

async function loadRowsSummary(): Promise<void> {
  if (!selectedEventId.value || !selectedStandId.value) return
  rowsSummary.value = await fetchRowsSummary(selectedEventId.value, selectedStandId.value)
  selectedRow.value = rowsSummary.value[0]?.row_index ?? 0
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

function selectEvent(id: number): void {
  selectedEventId.value = id
  void loadStands()
}

function selectStand(id: number): void {
  selectedStandId.value = id
  void reloadAll()
}

function selectRow(index: number): void {
  selectedRow.value = index
  void loadRow()
}

function openAssign(row: number, col: number): void {
  assignTarget.value = { row, col }
}

function closeAssign(): void {
  assignTarget.value = null
}

async function onPickUser(user: PirivoiceUserSearchItem): Promise<void> {
  if (!assignTarget.value || !selectedEventId.value || !selectedStandId.value) return
  assigning.value = true
  try {
    await assignSeat(selectedEventId.value, selectedStandId.value, assignTarget.value.row, assignTarget.value.col, {
      pirivoice_user_id: user.pirivoice_user_id,
    })
    closeAssign()
    await reloadAll()
  } catch (e) {
    const err = e as ApiError
    const detail = err.detail as
      | { code?: string; conflict_seat?: { row_index: number; col_index: number; row_label: string | null; seat_label: string | null } }
      | undefined
    if (err.status === 409 && detail?.code === 'STUDENT_ALREADY_ASSIGNED' && detail.conflict_seat) {
      conflict.value = {
        pirivoice_user_id: user.pirivoice_user_id,
        user,
        conflict_seat: detail.conflict_seat,
      }
    } else {
      error.value = err.message
    }
  } finally {
    assigning.value = false
  }
}

async function resolveConflict(mode: 'move' | 'swap'): Promise<void> {
  if (!conflict.value || !assignTarget.value || !selectedEventId.value || !selectedStandId.value) return
  assigning.value = true
  try {
    await assignSeat(selectedEventId.value, selectedStandId.value, assignTarget.value.row, assignTarget.value.col, {
      pirivoice_user_id: conflict.value.pirivoice_user_id,
      conflict_mode: mode,
    })
    conflict.value = null
    closeAssign()
    await reloadAll()
  } catch (e) {
    error.value = e instanceof Error ? e.message : 'ไม่สำเร็จ'
  } finally {
    assigning.value = false
  }
}

function cancelConflict(): void {
  conflict.value = null
}

async function removeSeat(col: number): Promise<void> {
  if (!selectedEventId.value || !selectedStandId.value) return
  await unassignSeat(selectedEventId.value, selectedStandId.value, selectedRow.value, col)
  await reloadAll()
}

async function onImport(event: Event): Promise<void> {
  const input = event.target as HTMLInputElement
  const file = input.files?.[0]
  if (!file || !selectedEventId.value || !selectedStandId.value) return
  message.value = ''
  try {
    const res = await importRoster(selectedEventId.value, selectedStandId.value, file)
    await reloadAll()
    message.value = `นำเข้า ${res.inserted} รายการ${res.errors.length ? ` · มีข้อผิดพลาด ${res.errors.length} รายการ` : ''}`
  } catch (e) {
    error.value = e instanceof Error ? e.message : 'นำเข้าไม่สำเร็จ'
  }
  input.value = ''
}

async function onExport(format: 'pdf' | 'csv'): Promise<void> {
  if (!selectedEventId.value) return
  message.value = ''
  try {
    await createExport(selectedEventId.value, { format, stand_id: selectedStandId.value, scope: selectedStandId.value ? 'stand' : 'event' })
    message.value = 'สร้างงานส่งออกแล้ว — ดูสถานะที่แท็บ "รายชื่อ & Export"'
  } catch (e) {
    error.value = e instanceof Error ? e.message : 'ส่งออกไม่สำเร็จ'
  }
}

onMounted(async () => {
  await loadEvents()
  if (events.value[0]) selectEvent(events.value[0].id)
})

watch(selectedEventId, () => {
  if (selectedEventId.value) void loadStands()
})

watch(selectedStandId, () => {
  if (selectedStandId.value) void reloadAll()
})
</script>

<template>
  <div class="mx-auto w-full max-w-5xl">
    <header class="mb-4">
      <h1 class="font-display text-title-l font-bold text-ink-1">จัดการที่นั่งแสตน</h1>
      <p class="mt-0.5 text-caption text-ink-2">ค้นชื่อจาก PIRIvoice แล้ววางลงตำแหน่ง · สลับ/ย้ายได้เมื่อชนที่นั่งเดิม</p>
    </header>

    <p v-if="error" class="mb-3 rounded-control bg-danger-soft px-3 py-2 text-sm text-danger">{{ error }}</p>
    <p v-if="message" class="mb-3 rounded-control border border-ok-line bg-ok-soft px-3 py-2 text-sm font-semibold text-ok-strong">{{ message }}</p>

    <!-- เลือกงาน + แสตน -->
    <div class="mb-4 grid gap-3 sm:grid-cols-2">
      <label class="block">
        <span class="text-caption font-semibold text-ink-2">งาน</span>
        <select v-model="selectedEventId" class="mt-1 h-11 w-full rounded-control border border-line bg-surface px-3 text-body" @change="selectedEventId && selectEvent(selectedEventId)">
          <option v-for="e in events" :key="e.id" :value="e.id">{{ e.name }}</option>
        </select>
      </label>
      <label class="block">
        <span class="text-caption font-semibold text-ink-2">แสตน</span>
        <select v-model="selectedStandId" class="mt-1 h-11 w-full rounded-control border border-line bg-surface px-3 text-body" @change="selectedStandId && selectStand(selectedStandId)">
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
      <label class="inline-flex h-11 cursor-pointer items-center rounded-control border border-line px-3 text-sm font-semibold text-ink-2 hover:border-brand">
        นำเข้า Excel
        <input type="file" accept=".csv,.xlsx" class="hidden" @change="onImport" />
      </label>
      <button type="button" class="inline-flex h-11 items-center rounded-control border border-line px-3 text-sm font-semibold text-ink-2 hover:border-brand" @click="onExport('pdf')">ส่งออก PDF</button>
      <button type="button" class="inline-flex h-11 items-center rounded-control border border-line px-3 text-sm font-semibold text-ink-2 hover:border-brand" @click="onExport('csv')">ส่งออก CSV</button>
    </div>

    <!-- แถบเลือกแถว -->
    <div class="mb-4 flex gap-2 overflow-x-auto pb-1">
      <button
        v-for="r in rowsSummary"
        :key="r.row_index"
        type="button"
        class="flex min-h-11 shrink-0 items-center gap-1 rounded-control px-3 text-sm font-semibold transition-colors"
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
      <template v-for="seat in rowSeats" :key="seat.col_index">
        <div v-if="seat.is_blocked" class="rounded-control border border-line bg-line/40 p-2 text-center opacity-50">
          <div class="text-caption font-semibold text-ink-2">{{ seat.seat_label }}</div>
          <i class="bi bi-x-circle text-ink-3" aria-hidden="true" />
        </div>
        <div
          v-else-if="seat.roster"
          class="flex flex-col items-center rounded-control border border-brand bg-brand-tint p-2 text-center"
        >
          <div class="text-caption font-semibold text-ink-2">{{ seat.seat_label }}</div>
          <div class="mt-0.5 w-full truncate text-[11px] font-semibold text-ink-1">{{ seat.roster.student_name }}</div>
          <div v-if="seat.roster.student_code" class="w-full truncate text-[10px] text-ink-3">{{ seat.roster.student_code }}</div>
          <button type="button" class="mt-1.5 h-8 w-full rounded-md text-[11px] font-semibold text-danger hover:bg-danger/5" @click="removeSeat(seat.col_index)">ถอด</button>
        </div>
        <button
          v-else
          type="button"
          class="flex min-h-[72px] flex-col items-center justify-center gap-0.5 rounded-control border border-line bg-surface p-2 transition-colors hover:border-brand"
          @click="openAssign(selectedRow, seat.col_index)"
        >
          <span class="text-caption font-semibold text-ink-2">{{ seat.seat_label }}</span>
          <span class="text-[11px] font-semibold text-brand">ลงชื่อ</span>
        </button>
      </template>
    </div>

    <!-- Assign Modal -->
    <div v-if="assignTarget" class="fixed inset-0 z-50 flex items-end justify-center bg-black/40 p-4" @click.self="closeAssign">
      <div class="w-full max-w-md rounded-sheet bg-surface p-4">
        <h2 class="font-display text-title-m font-bold text-ink-1">
          ลงชื่อที่นั่ง {{ assignTarget.row + 1 }} · ตำแหน่ง {{ assignTarget.col + 1 }}
        </h2>
        <p class="mt-1 text-caption text-ink-2">ค้นชื่อนักเรียนจาก PIRIvoice</p>
        <div class="mt-3">
          <PirivoiceUserSearchInput scope="students" @select="onPickUser" />
        </div>
        <button type="button" class="mt-3 h-11 w-full rounded-control border border-line text-sm font-semibold text-ink-2" @click="closeAssign">ยกเลิก</button>
      </div>
    </div>

    <!-- Conflict Modal -->
    <div v-if="conflict" class="fixed inset-0 z-50 flex items-center justify-center bg-black/40 p-4">
      <div class="w-full max-w-sm rounded-sheet bg-surface p-5 text-center">
        <i class="bi bi-exclamation-triangle-fill text-4xl text-warn" aria-hidden="true" />
        <h2 class="mt-2 font-display text-title-m font-bold text-ink-1">นักเรียนนั่งอยู่แล้ว</h2>
        <p class="mt-1 text-body text-ink-2">
          {{ conflict.user.full_name || conflict.user.username }} นั่งอยู่ที่
          แถว {{ conflict.conflict_seat.row_label }} ที่นั่ง {{ conflict.conflict_seat.seat_label }} อยู่แล้ว
        </p>
        <div class="mt-4 space-y-2">
          <button type="button" class="h-11 w-full rounded-control bg-brand text-sm font-bold text-white" :disabled="assigning" @click="resolveConflict('move')">ย้ายมาที่นี่</button>
          <button type="button" class="h-11 w-full rounded-control border border-brand text-sm font-bold text-brand" :disabled="assigning" @click="resolveConflict('swap')">สลับที่นั่ง</button>
          <button type="button" class="h-11 w-full rounded-control border border-line text-sm font-semibold text-ink-2" @click="cancelConflict">ยกเลิก</button>
        </div>
      </div>
    </div>
  </div>
</template>
