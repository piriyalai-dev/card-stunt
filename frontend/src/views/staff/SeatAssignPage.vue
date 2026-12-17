<script setup lang="ts">
/**
 * 📝 ลงชื่อที่นั่ง — หน้าเต็ม (แทน popup เดิม)
 *
 * route: /admin/events/:eventId/roster/assign/:standId/:rowIndex/:colIndex
 * - ค้นชื่อจาก PIRIvoice → เลือก → ยืนยันลงชื่อ
 * - ชนที่นั่งเดิม (409 STUDENT_ALREADY_ASSIGNED) → แสดงกล่องย้าย/สลับในหน้านี้เลย
 * - สำเร็จ → กลับหน้าจัดการที่นั่งพร้อม query (event/stand/row) เพื่อให้กลับไปแถวเดิม
 */
import { computed, onBeforeUnmount, onMounted, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { listStands } from '@/services/stands'
import { listRosters } from '@/services/rosters'
import {
  assignSeat,
  fetchColSeats,
  readSeatSnapshot,
  unassignSeat,
  type ColSeat,
} from '@/services/staffSeats'
import PirivoiceUserSearchInput from '@/components/PirivoiceUserSearchInput.vue'
import type { EventOut, StandOut, RosterOut, PirivoiceUserSearchItem } from '@/types/domain'
import type { ApiError } from '@/services/api'

interface ConflictSeat {
  row_index: number
  col_index: number
  row_label: string | null
  seat_label: string | null
}

interface SeatStateDetail {
  code?: string
  message?: string
  conflict_seat?: ConflictSeat
  current?: {
    version?: number
    occupant?: { id?: number; student_name?: string } | null
  }
}

const route = useRoute()
const router = useRouter()

const eventId = computed(() => Number(route.params.eventId))
const standId = computed(() => Number(route.params.standId))
const rowIndex = computed(() => Number(route.params.rowIndex))
const colIndex = computed(() => Number(route.params.colIndex))

const event = ref<EventOut | null>(null)
const stand = ref<StandOut | null>(null)
const stands = ref<StandOut[]>([])
const rosters = ref<RosterOut[]>([])
const seat = ref<ColSeat | null>(null)
const loading = ref(true)
const saving = ref(false)
const error = ref('')
let active = true
onBeforeUnmount(() => { active = false })

const selectedUser = ref<PirivoiceUserSearchItem | null>(null)
const conflict = ref<ConflictSeat | null>(null)
const eventVersion = computed(() => event.value?.version ?? null)

const backTarget = computed(() => ({
  name: 'event-roster',
  params: { eventId: eventId.value },
  query: {
    tab: 'seats',
    stand: String(standId.value),
    col: String(colIndex.value),
    view: route.query.view === 'table' ? 'table' : undefined,
  },
}))

const seatTitle = computed(() => seat.value?.seat_label ?? String(colIndex.value + 1))

const userLabel = computed(() => {
  const u = selectedUser.value
  if (!u) return ''
  const name = u.full_name || u.username
  const code = u.student_id ? ` · ${u.student_id}` : ''
  const room = u.classroom ? ` · ${u.classroom}` : ''
  return `${name}${code}${room}`
})

function normalizeCode(value: string | null | undefined): string | null {
  if (!value) return null
  const s = value.trim()
  if (!s) return null
  return s.endsWith('.0') ? s.slice(0, -2).trim() || null : s
}

const selectedUserRoster = computed<RosterOut | null>(() => {
  const u = selectedUser.value
  if (!u) return null
  const code = normalizeCode(u.student_id || u.username)
  return rosters.value.find((r) => {
    if (r.pirivoice_user_id !== null && r.pirivoice_user_id === u.pirivoice_user_id) return true
    const rosterCode = normalizeCode(r.student_code)
    return Boolean(code && rosterCode && code === rosterCode)
  }) ?? null
})

const isSameAsOccupant = computed(() => {
  const occ = seat.value?.roster
  const u = selectedUser.value
  if (!occ || !u) return false
  if (occ.pirivoice_user_id !== null && occ.pirivoice_user_id === u.pirivoice_user_id) return true
  const occCode = normalizeCode(occ.student_code)
  const userCode = normalizeCode(u.student_id || u.username)
  return Boolean(occCode && userCode && occCode === userCode)
})

function rosterSeatLabel(r: RosterOut | null): string {
  if (!r) return ''
  const row = r.row_label ?? String(r.row_index + 1)
  const col = r.seat_label ?? String(r.col_index + 1)
  return `${row}${col}`
}

const selectedUserSeatLabel = computed(() => rosterSeatLabel(selectedUserRoster.value))
const selectedUserStandName = computed(
  () => stands.value.find((s) => s.id === selectedUserRoster.value?.stand_id)?.name ?? '',
)

async function fetchSeatBundle(): Promise<{
  ev: EventOut
  standList: StandOut[]
  seats: ColSeat[]
  rosterList: RosterOut[]
}> {
  const id = eventId.value
  const sid = standId.value
  const col = colIndex.value
  const { ev, data: [standList, seats, rosterList] } = await readSeatSnapshot(id, () => Promise.all([
    listStands(id, true),
    fetchColSeats(id, sid, col),
    listRosters(id, undefined, true),
  ]))
  return { ev, standList, seats, rosterList }
}

function applySeatBundle(bundle: {
  ev: EventOut
  standList: StandOut[]
  seats: ColSeat[]
  rosterList: RosterOut[]
}): void {
  event.value = bundle.ev
  stands.value = bundle.standList
  stand.value = bundle.standList.find((s) => s.id === standId.value) ?? null
  rosters.value = bundle.rosterList
  seat.value = event.value && stand.value
    ? bundle.seats.find((s) => s.row_index === rowIndex.value) ?? null
    : null
}

async function load(): Promise<void> {
  loading.value = true
  error.value = ''
  try {
    const bundle = await fetchSeatBundle()
    if (!active) return
    applySeatBundle(bundle)
    if (!seat.value) error.value = 'ไม่พบตำแหน่งที่นั่งนี้ — อาจถูกลบหรือแสตนถูกปรับขนาด'
  } catch (e) {
    error.value = e instanceof Error ? e.message : 'โหลดข้อมูลไม่สำเร็จ'
  } finally {
    loading.value = false
  }
}

async function refreshSeatState(keepError: string): Promise<void> {
  selectedUser.value = null
  conflict.value = null
  seat.value = null
  event.value = null
  await load()
  if (active && seat.value) error.value = keepError
}

async function handleSeatWriteError(e: unknown, fallbackMessage: string): Promise<void> {
  const err = e as ApiError
  const detail = err.detail as SeatStateDetail | undefined
  if (err.status === 409 && detail?.code === 'SEAT_STATE_CHANGED') {
    const message = detail.message || 'ข้อมูลที่นั่งเปลี่ยนไปแล้ว — โหลดใหม่ก่อนยืนยัน'
    error.value = message
    await refreshSeatState(message)
    return
  }
  if (err.status === 409 && detail?.code === 'STUDENT_ALREADY_ASSIGNED' && detail.conflict_seat) {
    conflict.value = detail.conflict_seat
    return
  }
  error.value = err.message || fallbackMessage
}

function pickUser(user: PirivoiceUserSearchItem): void {
  selectedUser.value = user
  conflict.value = null
  error.value = ''
}

function clearUser(): void {
  selectedUser.value = null
  conflict.value = null
}

async function submit(conflictMode?: 'reject' | 'move'): Promise<void> {
  if (!selectedUser.value || saving.value) return
  // ที่นั่งมีคนนั่งแล้วต้องใช้เส้นทางสลับที่มี expected occupant/version เท่านั้น
  if (seat.value?.roster) return
  const version = eventVersion.value
  if (version === null) {
    error.value = 'ยังโหลดข้อมูลงานไม่ครบ — ลองใหม่อีกครั้ง'
    return
  }
  saving.value = true
  error.value = ''
  try {
    await assignSeat(eventId.value, standId.value, rowIndex.value, colIndex.value, {
      pirivoice_user_id: selectedUser.value.pirivoice_user_id,
      ...(conflictMode ? { conflict_mode: conflictMode } : {}),
      expected_occupant_roster_id: null,
      expected_version: version,
    })
    if (active) await router.push({
      ...backTarget.value,
      query: { ...backTarget.value.query, assigned: '1' },
    })
  } catch (e) {
    await handleSeatWriteError(e, 'ลงชื่อไม่สำเร็จ')
  } finally {
    saving.value = false
  }
}

async function submitSwap(): Promise<void> {
  const u = selectedUser.value
  const occ = seat.value?.roster
  const version = eventVersion.value
  if (!u || !occ || version === null || saving.value) return
  if (isSameAsOccupant.value || !selectedUserRoster.value) return
  saving.value = true
  error.value = ''
  try {
    await assignSeat(eventId.value, standId.value, rowIndex.value, colIndex.value, {
      pirivoice_user_id: u.pirivoice_user_id,
      conflict_mode: 'swap',
      expected_occupant_roster_id: occ.id,
      expected_version: version,
    })
    if (active) await router.push({
      ...backTarget.value,
      query: { ...backTarget.value.query, assigned: '1' },
    })
  } catch (e) {
    await handleSeatWriteError(e, 'สลับที่นั่งไม่สำเร็จ')
  } finally {
    saving.value = false
  }
}

async function removeOccupant(): Promise<void> {
  const occ = seat.value?.roster
  const version = eventVersion.value
  if (!occ || saving.value || version === null) return
  if (!window.confirm(`ถอด ${occ.student_name} ออกจากที่นั่งนี้?`)) return
  saving.value = true
  error.value = ''
  try {
    await unassignSeat(eventId.value, standId.value, rowIndex.value, colIndex.value, {
      expected_occupant_roster_id: occ.id,
      expected_version: version,
    })
    if (active) await router.push(backTarget.value)
  } catch (e) {
    await handleSeatWriteError(e, 'ถอดชื่อไม่สำเร็จ')
  } finally {
    saving.value = false
  }
}

onMounted(load)
</script>

<template>
  <div class="mx-auto w-full max-w-xl min-w-0">
    <RouterLink :to="backTarget" class="inline-flex min-h-[48px] items-center gap-1 text-sm font-semibold text-ink-2 hover:text-brand">
      <i class="bi bi-arrow-left" aria-hidden="true" /> กลับหน้าจัดที่นั่ง
    </RouterLink>

    <header class="mt-3 mb-4">
      <h1 class="font-display text-title-l font-bold text-ink-1">ลงชื่อที่นั่ง</h1>
      <p class="mt-0.5 text-caption text-ink-2">
        {{ event?.name || 'งาน' }} · {{ stand?.name || 'แสตน' }}
      </p>
    </header>

    <div v-if="loading" class="py-12 text-center text-ink-3">กำลังโหลด…</div>
    <div v-else-if="!seat" class="rounded-card border border-line bg-surface p-6 text-center">
      <i class="bi bi-exclamation-circle text-3xl text-warn" aria-hidden="true" />
      <p class="mt-2 text-body text-ink-2">{{ error || 'ไม่พบตำแหน่งที่นั่งนี้' }}</p>
      <button type="button" class="mr-3 min-h-[48px] font-semibold text-brand" @click="load">ลองใหม่</button>
      <RouterLink :to="backTarget" class="mt-4 inline-block rounded-control bg-brand px-4 py-2 text-sm font-bold text-white">
        กลับหน้าจัดที่นั่ง
      </RouterLink>
    </div>
    <template v-else>
      <div class="rounded-card border border-line bg-surface p-4">
        <div class="flex items-center justify-between gap-2">
          <div class="text-caption font-semibold text-ink-3">ตำแหน่งที่เลือก</div>
          <span class="rounded-full bg-brand-tint px-3 py-1 text-sm font-bold text-brand">{{ seatTitle }}</span>
        </div>

        <p v-if="error" class="mt-3 rounded-control bg-danger-soft px-3 py-2 text-sm text-danger">{{ error }}</p>

        <!-- ที่นั่งปิด -->
        <p v-if="seat.is_blocked" class="mt-4 rounded-control bg-line/40 px-3 py-3 text-sm text-ink-2">
          ที่นั่งนี้ถูกปิด (blocked) — แก้ได้ที่หน้าตั้งค่าแสตน
        </p>

        <!-- มีคนนั่งแล้ว: ก่อนมี atomic replace แสดงเฉพาะถอดออก (ซ่อนฟอร์มลงชื่อใหม่) -->
        <template v-if="!seat.is_blocked && seat.roster">
          <div class="mt-4 rounded-control border border-brand bg-brand-tint px-3 py-3">
            <div class="font-bold text-ink-1">{{ seat.roster.student_name }}</div>
            <div class="text-caption text-ink-2">
              {{ seat.roster.student_code || '—' }}
              <template v-if="seat.roster.classroom"> · {{ seat.roster.classroom }}</template>
            </div>
            <p class="mt-1.5 text-caption text-ink-2">
              ต้องนำชื่อเดิมออกจากที่นั่งก่อนจึงจะลงชื่อคนใหม่ได้ (คนใหม่ต้องกดยืนยันความพร้อมเอง)
            </p>
          </div>
          <button
            type="button"
            class="mt-3 min-h-[48px] w-full rounded-control border border-danger text-sm font-semibold text-danger disabled:opacity-50"
            :disabled="saving || eventVersion === null"
            @click="removeOccupant"
          >
            นำออกจากที่นั่ง
          </button>

          <!-- สลับสองคนที่มีที่นั่งอยู่แล้ว: แสดงชื่อ/ที่นั่งก่อน–หลัง + ส่ง expected occupant/version -->
          <div class="mt-4 rounded-control border border-line bg-canvas p-3">
            <h2 class="font-display text-title-m font-bold text-ink-1">สลับที่นั่งสองคน</h2>
            <p class="mt-1 text-caption text-ink-2">
              สลับกับนักเรียนที่มีที่นั่งอยู่แล้ว — ตรวจสอบชื่อและที่นั่งก่อน–หลังให้ครบก่อนยืนยัน
            </p>
            <div class="mt-3">
              <label class="mb-1 block text-caption font-semibold text-ink-2">ค้นชื่อนักเรียนที่จะสลับ</label>
              <PirivoiceUserSearchInput scope="students" @select="pickUser" />
            </div>
            <div v-if="selectedUser" class="mt-3 rounded-control border border-line bg-surface p-3">
              <div class="flex flex-wrap items-start gap-2">
                <i class="bi bi-person-check text-lg text-brand" aria-hidden="true" />
                <div class="min-w-0 flex-1">
                  <div class="break-words text-sm font-bold text-ink-1">{{ userLabel }}</div>
                  <div class="text-caption text-ink-3">
                    {{
                      isSameAsOccupant
                        ? 'นั่งอยู่ที่นี่แล้ว'
                        : selectedUserRoster
                          ? `มีที่นั่งอยู่ที่ ${selectedUserSeatLabel}`
                          : 'ยังไม่มีที่นั่งในงานนี้'
                    }}
                  </div>
                </div>
                <button
                  type="button"
                  class="min-h-[48px] px-2 text-caption font-semibold text-ink-2 hover:text-brand"
                  @click="clearUser"
                >
                  เลือกคนใหม่
                </button>
              </div>
              <p
                v-if="isSameAsOccupant"
                class="mt-2 rounded-control bg-warn-soft px-3 py-2 text-caption text-warn"
              >
                นักเรียนคนนี้เป็นผู้ครองที่นั่งนี้อยู่แล้ว — เลือกนักเรียนคนอื่นที่จะสลับ
              </p>
              <p
                v-else-if="!selectedUserRoster"
                class="mt-2 rounded-control bg-warn-soft px-3 py-2 text-caption text-warn"
              >
                นักเรียนคนนี้ยังไม่มีที่นั่งในงานนี้ จึงสลับไม่ได้ — ต้องนำคนเดิมออกก่อนแล้วจึงลงชื่อแยก
              </p>
              <template v-else>
                <div class="mt-2 space-y-1 rounded-control bg-canvas px-3 py-2 text-caption text-ink-2">
                  <div data-testid="swap-preview-out">
                    <strong class="text-ink-1">ออกจาก:</strong>
                    {{ selectedUser?.full_name || selectedUser?.username }} — {{ selectedUserSeatLabel }}
                    ({{ selectedUserStandName }})
                  </div>
                  <div data-testid="swap-preview-in">
                    <strong class="text-ink-1">เข้า:</strong>
                    {{ selectedUser?.full_name || selectedUser?.username }} → {{ seatTitle }}
                  </div>
                  <div data-testid="swap-preview-back">
                    <strong class="text-ink-1">ย้ายกลับ:</strong>
                    {{ seat.roster.student_name }} → {{ selectedUserSeatLabel }}
                    ({{ selectedUserStandName }})
                  </div>
                </div>
                <button
                  type="button"
                  class="mt-3 min-h-[48px] w-full rounded-control border border-brand text-sm font-bold text-brand disabled:opacity-50"
                  :disabled="saving || eventVersion === null"
                  @click="submitSwap"
                >
                  {{ saving ? 'กำลังสลับ…' : 'ยืนยันสลับที่นั่ง' }}
                </button>
              </template>
            </div>
          </div>
        </template>

        <template v-if="!seat.is_blocked && !seat.roster">
          <div class="mt-4">
            <label class="mb-1 block text-caption font-semibold text-ink-2">ค้นชื่อนักเรียนจาก PIRIvoice</label>
            <PirivoiceUserSearchInput scope="students" @select="pickUser" />
          </div>

          <div v-if="selectedUser" class="mt-4 rounded-control border border-line bg-canvas px-3 py-3">
            <div class="flex flex-wrap items-start gap-2">
              <i class="bi bi-person-check text-lg text-brand" aria-hidden="true" />
              <div class="min-w-0 flex-1">
                <div class="break-words text-sm font-bold text-ink-1">{{ userLabel }}</div>
                <div class="text-caption text-ink-3">พร้อมลงชื่อที่ {{ seatTitle }}</div>
              </div>
              <button
                type="button"
                class="min-h-[48px] px-2 text-caption font-semibold text-ink-2 hover:text-brand"
                @click="clearUser"
              >
                เลือกคนใหม่
              </button>
            </div>
            <button
              type="button"
              class="mt-3 min-h-[48px] w-full rounded-control bg-brand text-sm font-bold text-white disabled:opacity-50"
              :disabled="saving || eventVersion === null"
              @click="submit()"
            >
              {{ saving ? 'กำลังบันทึก…' : 'ลงชื่อที่นี่' }}
            </button>
          </div>

          <!-- ชนที่นั่งเดิม -->
          <div v-if="conflict" class="mt-4 rounded-card border border-warn bg-warn-soft/40 p-4">
            <div class="flex items-start gap-2">
              <i class="bi bi-exclamation-triangle-fill text-xl text-warn" aria-hidden="true" />
              <div class="min-w-0 flex-1">
                <h2 class="font-display text-title-m font-bold text-ink-1">นักเรียนนั่งอยู่แล้ว</h2>
                <p class="mt-1 text-sm text-ink-2">
                  {{ selectedUser?.full_name || selectedUser?.username }} นั่งอยู่ที่
                  แถว {{ conflict.row_label ?? conflict.row_index + 1 }} ที่นั่ง
                  {{ conflict.seat_label ?? conflict.col_index + 1 }} อยู่แล้ว
                </p>
              </div>
            </div>
            <div class="mt-3 space-y-2">
              <button
                type="button"
                class="min-h-[48px] w-full rounded-control bg-brand text-sm font-bold text-white disabled:opacity-50"
                :disabled="saving || eventVersion === null"
                @click="submit('move')"
              >
                ย้ายมาที่นี่
              </button>
              <button
                type="button"
                class="min-h-[48px] w-full rounded-control border border-line text-sm font-semibold text-ink-2"
                @click="conflict = null"
              >
                ยกเลิก
              </button>
            </div>
          </div>
        </template>
      </div>
    </template>
  </div>
</template>
