<script setup lang="ts">
/**
 * 👥 จัดการที่นั่งแสตนรายหลัก (admin + staff)
 *
 * Flow: เลือกงาน → เลือกแสตน → แถบเลือกหลัก (progress) → รายชื่อที่นั่งในหลัก (บน→ล่าง) → วางคนลงที่นั่ง
 * - หลักมีสมาชิกเท่าแถว (default 9) ดูแลง่ายกว่าไล่เป็นแถวทีละ 33 ที่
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
  fetchColsSummary,
  fetchVersionedColumn,
  unassignSeat,
  type ColSeat,
  type ColSummary,
} from '@/services/staffSeats'
import type { EventOut, StandOut, PirivoiceUserSearchItem } from '@/types/domain'
import type { ApiError } from '@/services/api'

const events = ref<EventOut[]>([])
const stands = ref<StandOut[]>([])
const selectedEventId = ref<number | null>(null)
const selectedStandId = ref<number | null>(null)
const colsSummary = ref<ColSummary[]>([])
const selectedCol = ref(0)
const colSeats = ref<ColSeat[]>([])
const loading = ref(false)
const error = ref('')
const message = ref('')

// assign modal
const assignTarget = ref<{ row: number; col: number; seatLabel: string } | null>(null)
const assigning = ref(false)

// เมนู 3 จุดของที่นั่งที่จ่ายชื่อแล้ว (แตะง่ายกว่าปุ่ม "ถอด" เล็กๆ)
const seatMenuRow = ref<number | null>(null)

function toggleSeatMenu(row: number): void {
  seatMenuRow.value = seatMenuRow.value === row ? null : row
}

function closeSeatMenu(): void {
  seatMenuRow.value = null
}

// conflict modal (409)
const conflict = ref<{
  pirivoice_user_id: number
  user: PirivoiceUserSearchItem
  conflict_seat: { row_index: number; col_index: number; row_label: string | null; seat_label: string | null }
} | null>(null)

const totalSeats = computed(() => colsSummary.value.reduce((n, c) => n + c.total_seats, 0))
const assignedSeats = computed(() => colsSummary.value.reduce((n, c) => n + c.assigned_count, 0))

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

async function loadColsSummary(): Promise<void> {
  if (!selectedEventId.value || !selectedStandId.value) return
  colsSummary.value = await fetchColsSummary(selectedEventId.value, selectedStandId.value)
  // คงหลักที่กำลังดูอยู่หลัง assign/ถอด — ไม่ดีดกลับไปหลัก 1 ทุกครั้ง
  if (!colsSummary.value.some((c) => c.col_index === selectedCol.value)) {
    selectedCol.value = colsSummary.value[0]?.col_index ?? 0
  }
}

const colVersion = ref<number | null>(null)
let colRequest = 0

async function loadCol(): Promise<void> {
  const request = ++colRequest
  const id = selectedEventId.value
  const sid = selectedStandId.value
  const col = selectedCol.value
  colSeats.value = []
  colVersion.value = null
  if (!id || !sid) return
  try {
    const { seats, version } = await fetchVersionedColumn(id, sid, col)
    if (request !== colRequest || id !== selectedEventId.value || sid !== selectedStandId.value || col !== selectedCol.value) return
    colSeats.value = seats
    colVersion.value = version
  } catch (e) {
    if (request === colRequest) error.value = e instanceof Error ? e.message : 'โหลดข้อมูลไม่สำเร็จ'
  }
}

async function reloadAll(): Promise<void> {
  loading.value = true
  error.value = ''
  try {
    await loadColsSummary()
    await loadCol()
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

function selectCol(index: number): void {
  closeSeatMenu()
  selectedCol.value = index
  void loadCol()
}

function openAssign(row: number, col: number, seatLabel: string): void {
  assignTarget.value = { row, col, seatLabel }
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
  if (!conflict.value || !assignTarget.value || !selectedEventId.value || !selectedStandId.value || colVersion.value === null) return
  const occupant = colSeats.value.find(s => s.row_index === assignTarget.value?.row)?.roster ?? null
  assigning.value = true
  try {
    await assignSeat(selectedEventId.value, selectedStandId.value, assignTarget.value.row, assignTarget.value.col, {
      pirivoice_user_id: conflict.value.pirivoice_user_id,
      conflict_mode: mode,
      expected_occupant_roster_id: occupant?.id ?? null,
      expected_version: colVersion.value,
    })
    conflict.value = null
    closeAssign()
    await reloadAll()
  } catch (e) {
    const err = e as ApiError
    error.value = err.message || (e instanceof Error ? e.message : 'ไม่สำเร็จ')
    if (err.status === 409) {
      conflict.value = null
      closeAssign()
      await loadCol()
    }
  } finally {
    assigning.value = false
  }
}

function cancelConflict(): void {
  conflict.value = null
}

async function removeSeat(row: number, col: number): Promise<void> {
  closeSeatMenu()
  if (!selectedEventId.value || !selectedStandId.value) return
  const occupant = colSeats.value.find(s => s.row_index === row)?.roster
  if (!occupant || colVersion.value === null) return
  try {
    await unassignSeat(selectedEventId.value, selectedStandId.value, row, col, {
      expected_occupant_roster_id: occupant.id,
      expected_version: colVersion.value,
    })
  } catch (e) {
    error.value = e instanceof Error ? e.message : 'นำชื่อออกไม่สำเร็จ'
    await loadCol()
    return
  }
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
      <p class="mt-0.5 text-caption text-ink-2">เลือกหลัก แล้วไล่วางคนทีละแถว (บน→ล่าง) · สลับ/ย้ายได้เมื่อชนที่นั่งเดิม</p>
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

    <!-- แถบเลือกหลัก -->
    <div class="mb-4 flex gap-2 overflow-x-auto pb-1">
      <button
        v-for="c in colsSummary"
        :key="c.col_index"
        type="button"
        class="flex min-h-11 shrink-0 items-center gap-1 rounded-control px-3 text-sm font-semibold transition-colors"
        :class="selectedCol === c.col_index ? 'bg-brand text-white' : 'bg-surface text-ink-2 hover:bg-brand-tint'"
        @click="selectCol(c.col_index)"
      >
        หลัก {{ c.col_label }}
        <span class="ml-1 text-[11px]" :class="selectedCol === c.col_index ? 'text-white/80' : 'text-ink-3'">
          {{ c.assigned_count }}/{{ c.total_seats - c.blocked_count }}
        </span>
      </button>
    </div>

    <!-- รายชื่อที่นั่งในหลักนี้ (บน → ล่าง) -->
    <div v-if="loading" class="py-10 text-center text-ink-3">กำลังโหลด…</div>
    <div v-else class="flex flex-col gap-2">
      <template v-for="seat in colSeats" :key="seat.row_index">
        <div v-if="seat.is_blocked" class="flex items-center gap-3 rounded-control border border-line bg-line/40 px-3 py-2 opacity-60">
          <span class="w-14 shrink-0 text-caption font-semibold text-ink-2">{{ seat.seat_label }}</span>
          <span class="flex-1 text-sm text-ink-3">ช่องปิด</span>
          <i class="bi bi-x-circle text-ink-3" aria-hidden="true" />
        </div>
        <div
          v-else-if="seat.roster"
          class="flex items-center gap-3 rounded-control border border-brand bg-brand-tint px-3 py-2"
        >
          <span class="w-14 shrink-0 text-caption font-semibold text-ink-2">{{ seat.seat_label }}</span>
          <div class="min-w-0 flex-1">
            <div class="truncate text-sm font-semibold text-ink-1">{{ seat.roster.student_name }}</div>
            <div v-if="seat.roster.student_code" class="text-[11px] text-ink-3">{{ seat.roster.student_code }}</div>
          </div>

          <!-- เมนู 3 จุด -->
          <div class="relative shrink-0">
            <button
              type="button"
              class="flex h-11 w-11 items-center justify-center rounded-control text-ink-2 transition-colors hover:bg-surface active:bg-surface"
              :aria-expanded="seatMenuRow === seat.row_index"
              aria-haspopup="menu"
              :aria-label="`ตัวเลือกที่นั่ง ${seat.seat_label}`"
              @click="toggleSeatMenu(seat.row_index)"
            >
              <i class="bi bi-three-dots-vertical" aria-hidden="true" />
            </button>

            <template v-if="seatMenuRow === seat.row_index">
              <!-- พื้นหลังโปร่งใสสำหรับปิดเมนูเมื่อแตะที่อื่น -->
              <button
                type="button"
                class="fixed inset-0 z-40 cursor-default"
                tabindex="-1"
                aria-hidden="true"
                @click="closeSeatMenu"
              />
              <div
                class="absolute right-0 top-full z-50 mt-1 w-44 overflow-hidden rounded-control border border-line bg-surface shadow-lg"
                role="menu"
              >
                <button
                  type="button"
                  role="menuitem"
                  class="flex w-full items-center gap-2 px-3 py-3 text-left text-sm font-semibold text-danger hover:bg-danger/5"
                  @click="removeSeat(seat.row_index, selectedCol)"
                >
                  <i class="bi bi-person-dash" aria-hidden="true" />
                  ถอดออกจากที่นั่ง
                </button>
              </div>
            </template>
          </div>
        </div>
        <button
          v-else
          type="button"
          class="flex items-center gap-3 rounded-control border border-line bg-surface px-3 py-2 text-left transition-colors hover:border-brand"
          @click="openAssign(seat.row_index, selectedCol, seat.seat_label)"
        >
          <span class="w-14 shrink-0 text-caption font-semibold text-ink-2">{{ seat.seat_label }}</span>
          <span class="flex-1 text-sm font-semibold text-brand">ลงชื่อ</span>
        </button>
      </template>
    </div>

    <!-- Assign Modal — กลางจอบน desktop (sm:items-center) · bottom-sheet บนมือถือ -->
    <div v-if="assignTarget" class="fixed inset-0 z-50 flex items-end justify-center bg-black/40 p-0 sm:items-center sm:p-4" @click.self="closeAssign">
      <div class="flex max-h-[85vh] w-full flex-col overflow-hidden rounded-t-2xl bg-surface shadow-xl sm:max-w-lg sm:rounded-2xl">
        <div class="flex shrink-0 items-start justify-between gap-3 border-b border-line p-4">
          <div class="min-w-0">
            <h2 class="font-display text-title-m font-bold text-ink-1">
              ลงชื่อที่นั่ง {{ assignTarget.seatLabel }}
            </h2>
            <p class="mt-1 text-caption text-ink-2">ค้นชื่อนักเรียนจาก PIRIvoice</p>
          </div>
          <button
            type="button"
            class="flex h-9 w-9 shrink-0 items-center justify-center rounded-control text-ink-2 hover:bg-canvas hover:text-ink-1"
            aria-label="ปิด"
            @click="closeAssign"
          >
            <i class="bi bi-x-lg" aria-hidden="true" />
          </button>
        </div>

        <div class="min-h-0 flex-1 overflow-y-auto p-4">
          <PirivoiceUserSearchInput scope="students" @select="onPickUser" />
        </div>

        <div class="flex shrink-0 items-center justify-between gap-3 border-t border-line bg-canvas p-3">
          <span class="text-caption text-ink-3">กดเลือกชื่อเพื่อลงที่นั่งทันที</span>
          <button type="button" class="h-11 rounded-control border border-line px-4 text-sm font-semibold text-ink-2" @click="closeAssign">ยกเลิก</button>
        </div>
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
