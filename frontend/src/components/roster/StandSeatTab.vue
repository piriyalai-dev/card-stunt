<script setup lang="ts">
/**
 * 🪑 Tab 1: จัดที่นั่งแสตน — ผังหลัก (Wrapping Mini-Map) + ตารางรายชื่อในแสตน
 *
 * - ผูกกับ eventId ของ Workspace โดยตรง (ไม่ต้องเลือกงานซ้ำ)
 * - Mini-Map ใช้ Wrapping Grid (grid-cols-4 sm:grid-cols-8 lg:grid-cols-11) เห็นครบทุกหลักบนมือถือ
 * - โหมด "ตารางรายชื่อ" แก้ไข/เปลี่ยนคน/ถอดรายคนได้ (ไม่จำกัดแค่ลบ)
 */
import { computed, ref, watch } from 'vue'
import AppButton from '@/components/ui/AppButton.vue'
import AppEmptyState from '@/components/ui/AppEmptyState.vue'
import AppModal from '@/components/ui/AppModal.vue'
import IconButton from '@/components/ui/IconButton.vue'
import PirivoiceUserSearchInput from '@/components/PirivoiceUserSearchInput.vue'
import { errorMessage, formatNumber, naturalSortBy } from '@/lib/format'
import * as rostersService from '@/services/rosters'
import {
  assignSeat,
  fetchColSeats,
  fetchColsSummary,
  unassignSeat,
  type ColSeat,
  type ColSummary,
} from '@/services/staffSeats'
import type { ApiError } from '@/services/api'
import type { PirivoiceUserSearchItem, RosterOut, StandOut } from '@/types/domain'

const props = defineProps<{
  eventId: number
  stands: StandOut[]
  canEdit: boolean
}>()

const emit = defineEmits<{
  goImport: []
  changed: []
}>()

const viewMode = ref<'columns' | 'table'>('columns')
const selectedStandId = ref<number | null>(null)

const colsSummary = ref<ColSummary[]>([])
const selectedCol = ref(0)
const colSeats = ref<ColSeat[]>([])
const rosters = ref<RosterOut[]>([])
const rosterQuery = ref('')

const loadingCols = ref(false)
const loadingColSeats = ref(false)
const loadingRosters = ref(false)
const error = ref('')
const message = ref('')

// ── Assign & Conflict Modal ────────────────────────────────────────
const assignTarget = ref<{ standId: number; row: number; col: number; seatLabel: string } | null>(null)
const assignOpen = computed({
  get: () => assignTarget.value !== null,
  set: (v: boolean) => {
    if (!v) assignTarget.value = null
  },
})
const assigning = ref(false)

const conflict = ref<{
  pirivoice_user_id: number
  user: PirivoiceUserSearchItem
  conflict_seat: { row_index: number; col_index: number; row_label: string | null; seat_label: string | null }
} | null>(null)
const conflictOpen = computed({
  get: () => conflict.value !== null,
  set: (v: boolean) => {
    if (!v) conflict.value = null
  },
})

const sortedCols = computed(() => naturalSortBy(colsSummary.value, (c) => c.col_label))
const totalSeats = computed(() => colsSummary.value.reduce((n, c) => n + c.total_seats - c.blocked_count, 0))
const assignedSeats = computed(() => colsSummary.value.reduce((n, c) => n + c.assigned_count, 0))
const progressPct = computed(() =>
  totalSeats.value > 0 ? Math.min(100, Math.round((assignedSeats.value / totalSeats.value) * 100)) : 0,
)

const selectedColMeta = computed(
  () => colsSummary.value.find((c) => c.col_index === selectedCol.value) ?? null,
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

async function loadCol(): Promise<void> {
  if (!selectedStandId.value) {
    colSeats.value = []
    return
  }
  loadingColSeats.value = true
  try {
    colSeats.value = await fetchColSeats(props.eventId, selectedStandId.value, selectedCol.value)
  } catch (e) {
    error.value = errorMessage(e)
  } finally {
    loadingColSeats.value = false
  }
}

async function loadRostersTable(): Promise<void> {
  if (!selectedStandId.value) {
    rosters.value = []
    return
  }
  loadingRosters.value = true
  error.value = ''
  try {
    rosters.value = await rostersService.listRosters(props.eventId, selectedStandId.value)
  } catch (e) {
    error.value = errorMessage(e)
  } finally {
    loadingRosters.value = false
  }
}

async function refreshActive(): Promise<void> {
  await loadCols()
  if (viewMode.value === 'table') {
    await loadRostersTable()
  }
  emit('changed')
}

defineExpose({ refreshActive })

function selectCol(index: number): void {
  selectedCol.value = index
  void loadCol()
}

function openAssign(row: number, col: number, seatLabel: string): void {
  if (!selectedStandId.value || !props.canEdit) return
  error.value = ''
  assignTarget.value = { standId: selectedStandId.value, row, col, seatLabel }
}

async function onPickUser(user: PirivoiceUserSearchItem): Promise<void> {
  if (!assignTarget.value) return
  assigning.value = true
  error.value = ''
  message.value = ''
  try {
    await assignSeat(props.eventId, assignTarget.value.standId, assignTarget.value.row, assignTarget.value.col, {
      pirivoice_user_id: user.pirivoice_user_id,
    })
    message.value = `ลงชื่อ ${user.full_name || user.username} ที่นั่ง ${assignTarget.value.seatLabel} แล้ว`
    assignTarget.value = null
    await refreshActive()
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
      error.value = errorMessage(e)
    }
  } finally {
    assigning.value = false
  }
}

async function resolveConflict(mode: 'move' | 'swap'): Promise<void> {
  if (!conflict.value || !assignTarget.value) return
  assigning.value = true
  error.value = ''
  try {
    await assignSeat(props.eventId, assignTarget.value.standId, assignTarget.value.row, assignTarget.value.col, {
      pirivoice_user_id: conflict.value.pirivoice_user_id,
      conflict_mode: mode,
    })
    message.value = mode === 'move' ? 'ย้ายที่นั่งสำเร็จ' : 'สลับที่นั่งสำเร็จ'
    conflict.value = null
    assignTarget.value = null
    await refreshActive()
  } catch (e) {
    error.value = errorMessage(e)
  } finally {
    assigning.value = false
  }
}

async function removeSeat(row: number, col: number, name?: string): Promise<void> {
  if (!selectedStandId.value || !props.canEdit) return
  if (name && !window.confirm(`ถอด ${name} ออกจากที่นั่งนี้?`)) return
  error.value = ''
  try {
    await unassignSeat(props.eventId, selectedStandId.value, row, col)
    message.value = 'ถอดออกจากที่นั่งแล้ว'
    await refreshActive()
  } catch (e) {
    error.value = errorMessage(e)
  }
}

async function removeRosterRow(r: RosterOut): Promise<void> {
  if (!props.canEdit) return
  if (!window.confirm(`ถอด ${r.student_name} (${r.row_label ?? ''}·${r.seat_label ?? ''})?`)) return
  error.value = ''
  try {
    await rostersService.deleteRoster(r.id)
    message.value = 'ถอดออกจากที่นั่งแล้ว'
    await refreshActive()
  } catch (e) {
    error.value = errorMessage(e)
  }
}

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

watch(selectedStandId, () => {
  if (!selectedStandId.value) return
  void loadCols()
  if (viewMode.value === 'table') void loadRostersTable()
}, { immediate: true })

watch(viewMode, (mode) => {
  if (mode === 'table' && selectedStandId.value) {
    void loadRostersTable()
  }
})
</script>

<template>
  <div class="space-y-4">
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
      <!-- แถวควบคุม: เลือกแสตน + progress + ตัวสลับมุมมอง [ผังหลัก | ตารางรายชื่อ] -->
      <div class="rounded-card border border-line bg-surface p-3.5">
        <div class="flex flex-wrap items-center gap-3">
          <div v-if="stands.length > 1" class="min-w-[11rem] flex-1 sm:max-w-xs">
            <label class="sr-only" for="stand-select">เลือกแสตน</label>
            <select id="stand-select" v-model.number="selectedStandId" class="field !h-10 !py-1.5 text-sm">
              <option v-for="s in stands" :key="s.id" :value="s.id">{{ s.name }}</option>
            </select>
          </div>
          <div v-else class="text-sm font-bold text-ink-1">
            {{ stands[0]?.name }}
          </div>

          <div class="min-w-[10rem] flex-1">
            <div class="flex items-center justify-between text-caption text-ink-2">
              <span>จัดแล้ว <b class="text-ink-1 tabular-nums">{{ formatNumber(assignedSeats) }}</b> / {{ formatNumber(totalSeats) }} ที่นั่ง</span>
              <span class="tabular-nums font-semibold">{{ progressPct }}%</span>
            </div>
            <div class="mt-1 h-2 w-full overflow-hidden rounded-full bg-canvas">
              <div class="h-full rounded-full bg-brand transition-all" :style="{ width: `${progressPct}%` }" />
            </div>
          </div>

          <!-- View Toggle: ผังหลัก | ตารางรายชื่อ -->
          <div class="inline-flex shrink-0 rounded-control border border-line bg-canvas p-0.5" role="group" aria-label="มุมมองที่นั่ง">
            <button
              type="button"
              class="flex h-9 items-center gap-1.5 rounded-[10px] px-3 text-xs font-semibold transition-colors"
              :class="viewMode === 'columns' ? 'bg-surface text-brand shadow-sm' : 'text-ink-2 hover:text-ink-1'"
              @click="viewMode = 'columns'"
            >
              <i class="bi bi-columns-gap" aria-hidden="true" />
              ผังหลัก
            </button>
            <button
              type="button"
              class="flex h-9 items-center gap-1.5 rounded-[10px] px-3 text-xs font-semibold transition-colors"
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

            <div class="grid grid-cols-4 gap-1.5 sm:grid-cols-8 lg:grid-cols-11">
              <button
                v-for="c in sortedCols"
                :key="c.col_index"
                type="button"
                class="flex min-h-[48px] flex-col items-center justify-center rounded-control border px-1 py-1.5 text-center transition-colors"
                :class="colStatusClass(c)"
                @click="selectCol(c.col_index)"
              >
                <span class="text-xs font-bold leading-tight">หลัก {{ c.col_label }}</span>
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
                class="flex items-center gap-3 py-2.5 first:pt-0 last:pb-0"
              >
                <span class="w-14 shrink-0 text-caption font-bold text-ink-2">{{ seat.seat_label }}</span>

                <template v-if="seat.is_blocked">
                  <span class="flex-1 text-sm text-ink-3">ช่องปิด (บันได/ทางเดิน)</span>
                  <i class="bi bi-slash-circle text-ink-3" aria-hidden="true" />
                </template>

                <template v-else-if="seat.roster">
                  <div class="min-w-0 flex-1">
                    <div class="truncate text-sm font-semibold text-ink-1">{{ seat.roster.student_name }}</div>
                    <div class="truncate text-[11px] text-ink-3">
                      {{ seat.roster.student_code || '' }}{{ seat.roster.classroom ? ` · ${seat.roster.classroom}` : '' }}
                    </div>
                  </div>
                  <div v-if="canEdit" class="flex shrink-0 items-center gap-1">
                    <AppButton
                      size="sm"
                      variant="secondary"
                      @click="openAssign(seat.row_index, selectedCol, seat.seat_label)"
                    >
                      เปลี่ยน
                    </AppButton>
                    <IconButton
                      icon="bi-person-dash"
                      danger
                      :label="`ถอด ${seat.roster.student_name} ออกจาก ${seat.seat_label}`"
                      @click="removeSeat(seat.row_index, selectedCol, seat.roster.student_name)"
                    />
                  </div>
                </template>

                <template v-else>
                  <span class="flex-1 text-sm text-ink-3">ว่าง</span>
                  <AppButton
                    v-if="canEdit"
                    size="sm"
                    variant="secondary"
                    @click="openAssign(seat.row_index, selectedCol, seat.seat_label)"
                  >
                    <template #icon><i class="bi bi-person-plus" aria-hidden="true" /></template>
                    ลงชื่อ
                  </AppButton>
                </template>
              </div>
            </div>
          </section>
        </template>
      </template>

      <!-- โหมด 2: ตารางรายชื่อในแสตน (แก้ไข/เปลี่ยนคน/ถอดได้) -->
      <section v-else class="rounded-card border border-line bg-surface p-3.5">
        <div class="mb-3 flex flex-wrap items-center justify-between gap-2">
          <div class="relative min-w-0 flex-1 sm:max-w-xs">
            <i class="bi bi-search pointer-events-none absolute left-3 top-1/2 -translate-y-1/2 text-ink-3" aria-hidden="true" />
            <input
              v-model="rosterQuery"
              type="search"
              placeholder="ค้นหาชื่อ / รหัส / ที่นั่ง…"
              class="field !h-10 !pl-9 !py-1.5 text-sm"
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
          :description="rosters.length === 0 ? 'ลงชื่อในผังหลัก หรือนำเข้าจากไฟล์ CSV/XLSX' : 'ลองค้นหาด้วยคำอื่น'"
        >
          <AppButton v-if="rosters.length === 0 && canEdit" size="sm" variant="secondary" @click="emit('goImport')">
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
                  <th v-if="canEdit" class="py-2 text-right font-semibold">จัดการ</th>
                </tr>
              </thead>
              <tbody class="divide-y divide-line">
                <tr v-for="r in filteredRosters" :key="r.id">
                  <td class="py-2.5 pr-3 font-semibold text-ink-1">
                    {{ r.row_label || `แถว ${r.row_index + 1}` }} · {{ r.seat_label || r.col_index + 1 }}
                  </td>
                  <td class="py-2.5 pr-3 font-mono text-xs text-ink-2">{{ r.student_code || '—' }}</td>
                  <td class="py-2.5 pr-3 font-medium text-ink-1">{{ r.student_name }}</td>
                  <td v-if="canEdit" class="py-2.5 text-right">
                    <div class="inline-flex items-center gap-1">
                      <AppButton
                        size="sm"
                        variant="secondary"
                        @click="openAssign(r.row_index, r.col_index, r.seat_label || `${r.row_index + 1}-${r.col_index + 1}`)"
                      >
                        เปลี่ยน
                      </AppButton>
                      <IconButton
                        icon="bi-trash3"
                        danger
                        :label="`ถอด ${r.student_name} ออกจากที่นั่ง`"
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
            <div v-for="r in filteredRosters" :key="r.id" class="flex items-center gap-2 py-2.5">
              <div class="min-w-0 flex-1">
                <div class="flex items-baseline gap-2">
                  <span class="text-sm font-semibold text-brand">
                    {{ r.row_label || `แถว ${r.row_index + 1}` }} · {{ r.seat_label || r.col_index + 1 }}
                  </span>
                  <span class="font-mono text-xs text-ink-3">{{ r.student_code || '—' }}</span>
                </div>
                <div class="truncate text-sm font-medium text-ink-1">{{ r.student_name }}</div>
              </div>
              <div v-if="canEdit" class="flex shrink-0 items-center gap-1">
                <AppButton
                  size="sm"
                  variant="secondary"
                  @click="openAssign(r.row_index, r.col_index, r.seat_label || `${r.row_index + 1}-${r.col_index + 1}`)"
                >
                  เปลี่ยน
                </AppButton>
                <IconButton
                  icon="bi-trash3"
                  danger
                  :label="`ถอด ${r.student_name} ออกจากที่นั่ง`"
                  @click="removeRosterRow(r)"
                />
              </div>
            </div>
          </div>
        </template>
      </section>
    </template>

    <!-- Assign Modal -->
    <AppModal
      v-model="assignOpen"
      :title="`ลงชื่อที่นั่ง ${assignTarget?.seatLabel ?? ''}`"
      description="ค้นชื่อ ชื่อเล่น หรือรหัสนักเรียนจาก PIRIvoice แล้วกดเลือกเพื่อวางลงที่นั่ง"
    >
      <PirivoiceUserSearchInput scope="students" @select="onPickUser" />
      <template #footer>
        <div class="flex items-center justify-between gap-2">
          <span class="text-caption text-ink-3">เลือกชื่อเพื่อลงที่นั่งทันที</span>
          <AppButton variant="secondary" @click="assignOpen = false">ยกเลิก</AppButton>
        </div>
      </template>
    </AppModal>

    <!-- Conflict Modal (409) -->
    <AppModal v-model="conflictOpen" title="นักเรียนนั่งอยู่แล้ว" size="sm">
      <div v-if="conflict" class="space-y-3 text-center">
        <i class="bi bi-exclamation-triangle-fill text-4xl text-warn" aria-hidden="true" />
        <p class="text-sm text-ink-2">
          <b class="text-ink-1">{{ conflict.user.full_name || conflict.user.username }}</b>
          นั่งอยู่ที่แถว {{ conflict.conflict_seat.row_label }} ที่นั่ง {{ conflict.conflict_seat.seat_label }} อยู่แล้ว
        </p>
        <div class="space-y-2 pt-2">
          <AppButton block :loading="assigning" @click="resolveConflict('move')">ย้ายมาที่นี่</AppButton>
          <AppButton block variant="secondary" :loading="assigning" @click="resolveConflict('swap')">สลับที่นั่ง</AppButton>
          <AppButton block variant="text" @click="conflictOpen = false">ยกเลิก</AppButton>
        </div>
      </div>
    </AppModal>
  </div>
</template>
