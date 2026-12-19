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
import PixelTitle from '@/components/pixel/PixelTitle.vue'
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
  name: 'event-roster-legacy',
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
  <div class="pixel-ref assignPage">
    <div class="assignHeader">
      <PixelTitle title="ลงชื่อที่นั่ง">
        <template #actions>
          <RouterLink :to="backTarget" class="text backLink">
            <i class="bi bi-arrow-left" aria-hidden="true" /> กลับหน้าจัดที่นั่ง
          </RouterLink>
        </template>
      </PixelTitle>
      <p class="small assignContext">
        {{ event?.name || 'งาน' }} · {{ stand?.name || 'แสตน' }}
      </p>
    </div>

    <div v-if="loading" class="card empty">กำลังโหลด…</div>

    <section v-else-if="!seat" class="card noSeat">
      <i class="bi bi-exclamation-circle noSeatIcon" aria-hidden="true" />
      <p class="note">{{ error || 'ไม่พบตำแหน่งที่นั่งนี้' }}</p>
      <div class="row noSeatActions">
        <button type="button" class="slim" @click="load">ลองใหม่</button>
        <RouterLink :to="backTarget" class="primary linkButton">กลับหน้าจัดที่นั่ง</RouterLink>
      </div>
    </section>

    <template v-else>
      <section class="card seatCard">
        <div class="cardhead seatHead">
          <div class="small seatLabel">ตำแหน่งที่เลือก</div>
          <span class="pill seatPill">{{ seatTitle }}</span>
        </div>

        <p v-if="error" class="notice errorNotice">{{ error }}</p>

        <!-- ที่นั่งปิด -->
        <p v-if="seat.is_blocked" class="note blockedNote">
          ที่นั่งนี้ถูกปิด (blocked) — แก้ได้ที่หน้าตั้งค่าแสตน
        </p>

        <!-- มีคนนั่งแล้ว: ก่อนมี atomic replace แสดงเฉพาะถอดออก (ซ่อนฟอร์มลงชื่อใหม่) -->
        <template v-if="!seat.is_blocked && seat.roster">
          <div class="seatBox">
            <b class="occupantName">{{ seat.roster.student_name }}</b>
            <div class="small">
              {{ seat.roster.student_code || '—' }}
              <template v-if="seat.roster.classroom"> · {{ seat.roster.classroom }}</template>
            </div>
            <p class="note occupantNote">
              ต้องนำชื่อเดิมออกจากที่นั่งก่อนจึงจะลงชื่อคนใหม่ได้ (คนใหม่ต้องกดยืนยันความพร้อมเอง)
            </p>
          </div>
          <button
            type="button"
            class="dangerBtn full mt"
            :disabled="saving || eventVersion === null"
            @click="removeOccupant"
          >
            นำออกจากที่นั่ง
          </button>
        </template>
      </section>

      <!-- สลับสองคนที่มีที่นั่งอยู่แล้ว: แสดงชื่อ/ที่นั่งก่อน–หลัง + ส่ง expected occupant/version -->
      <section v-if="!seat.is_blocked && seat.roster" class="card">
        <div class="cardhead">
          <h2>สลับที่นั่งสองคน</h2>
        </div>
        <p class="note swapIntro">
          สลับกับนักเรียนที่มีที่นั่งอยู่แล้ว — ตรวจสอบชื่อและที่นั่งก่อน–หลังให้ครบก่อนยืนยัน
        </p>
        <div class="fieldBlock">
          <label class="fieldLabel">ค้นชื่อนักเรียนที่จะสลับ</label>
          <PirivoiceUserSearchInput scope="students" @select="pickUser" />
        </div>
        <div v-if="selectedUser" class="resultBox">
          <div class="row resultTop">
            <i class="bi bi-person-check resultIcon" aria-hidden="true" />
            <div class="grow">
              <div class="userName">{{ userLabel }}</div>
              <div class="small">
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
              class="text newPick"
              @click="clearUser"
            >
              เลือกคนใหม่
            </button>
          </div>
          <p
            v-if="isSameAsOccupant"
            class="notice"
          >
            นักเรียนคนนี้เป็นผู้ครองที่นั่งนี้อยู่แล้ว — เลือกนักเรียนคนอื่นที่จะสลับ
          </p>
          <p
            v-else-if="!selectedUserRoster"
            class="notice"
          >
            นักเรียนคนนี้ยังไม่มีที่นั่งในงานนี้ จึงสลับไม่ได้ — ต้องนำคนเดิมออกก่อนแล้วจึงลงชื่อแยก
          </p>
          <template v-else>
            <div class="swapPreview">
              <div data-testid="swap-preview-out">
                <strong>ออกจาก:</strong>
                {{ selectedUser?.full_name || selectedUser?.username }} — {{ selectedUserSeatLabel }}
                ({{ selectedUserStandName }})
              </div>
              <div data-testid="swap-preview-in">
                <strong>เข้า:</strong>
                {{ selectedUser?.full_name || selectedUser?.username }} → {{ seatTitle }}
              </div>
              <div data-testid="swap-preview-back">
                <strong>ย้ายกลับ:</strong>
                {{ seat.roster.student_name }} → {{ selectedUserSeatLabel }}
                ({{ selectedUserStandName }})
              </div>
            </div>
            <button
              type="button"
              class="primary full mt"
              :disabled="saving || eventVersion === null"
              @click="submitSwap"
            >
              {{ saving ? 'กำลังสลับ…' : 'ยืนยันสลับที่นั่ง' }}
            </button>
          </template>
        </div>
      </section>

      <!-- ที่นั่งว่าง: ค้นชื่อแล้วลงชื่อ -->
      <section v-if="!seat.is_blocked && !seat.roster" class="card">
        <div class="cardhead">
          <h2>ค้นชื่อนักเรียนจาก PIRIvoice</h2>
        </div>
        <PirivoiceUserSearchInput scope="students" @select="pickUser" />
        <div v-if="selectedUser" class="resultBox">
          <div class="row resultTop">
            <i class="bi bi-person-check resultIcon" aria-hidden="true" />
            <div class="grow">
              <div class="userName">{{ userLabel }}</div>
              <div class="small">พร้อมลงชื่อที่ {{ seatTitle }}</div>
            </div>
            <button
              type="button"
              class="text newPick"
              @click="clearUser"
            >
              เลือกคนใหม่
            </button>
          </div>
          <button
            type="button"
            class="primary full mt"
            :disabled="saving || eventVersion === null"
            @click="submit()"
          >
            {{ saving ? 'กำลังบันทึก…' : 'ลงชื่อที่นี่' }}
          </button>
        </div>
      </section>

      <!-- ชนที่นั่งเดิม -->
      <section v-if="!seat.is_blocked && !seat.roster && conflict" class="card conflictCard">
        <div class="cardhead">
          <div class="line conflictTitle">
            <i class="bi bi-exclamation-triangle-fill" aria-hidden="true" />
            <h2>นักเรียนนั่งอยู่แล้ว</h2>
          </div>
        </div>
        <p class="notice conflictText">
          {{ selectedUser?.full_name || selectedUser?.username }} นั่งอยู่ที่
          แถว {{ conflict.row_label ?? conflict.row_index + 1 }} ที่นั่ง
          {{ conflict.seat_label ?? conflict.col_index + 1 }} อยู่แล้ว
        </p>
        <div class="conflictActions">
          <button
            type="button"
            class="primary full"
            :disabled="saving || eventVersion === null"
            @click="submit('move')"
          >
            ย้ายมาที่นี่
          </button>
          <button
            type="button"
            class="full"
            @click="conflict = null"
          >
            ยกเลิก
          </button>
        </div>
      </section>
    </template>
  </div>
</template>

<style scoped>
.assignPage {
  display: grid;
  gap: 14px;
  max-width: 680px;
  width: 100%;
  margin: 0 auto;
  min-width: 0;
  padding-bottom: 8px;
}
.assignHeader {
  min-width: 0;
}
.assignPage .title {
  margin-bottom: 0;
}
.assignContext {
  margin: -8px 0 0;
}
.backLink {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  min-height: 48px;
  text-decoration: none;
  font-weight: 600;
  color: var(--muted);
  white-space: nowrap;
}
.assignPage .backLink:hover {
  color: var(--ink);
}
.assignPage .cardhead {
  height: auto;
  min-height: 36px;
  flex-wrap: wrap;
  margin-bottom: 10px;
}
.assignPage .cardhead h2 {
  margin: 0;
  font-size: 17px;
}
.assignPage .seatHead {
  margin-bottom: 0;
}
.assignPage .seatLabel {
  font-weight: 600;
}
.assignPage .seatPill {
  background: var(--redbg);
  color: var(--red);
  font-size: 15px;
  font-weight: 700;
  padding: 5px 12px;
  border-radius: 8px;
  flex: none;
}
.seatCard .notice,
.resultBox .notice {
  margin: 8px 0 0;
}
.assignPage .notice.errorNotice {
  background: #fdecef;
  color: #8b1e2d;
}
.assignPage .blockedNote {
  background: #f1f3f6;
  border-radius: 10px;
  padding: 10px 12px;
  margin: 10px 0 0;
  color: var(--muted);
}
.seatBox {
  background: #f6f7f9;
  border: 1px solid var(--line);
  border-radius: 12px;
  padding: 12px;
  margin-top: 12px;
}
.occupantName {
  display: block;
  font-size: 16px;
  line-height: 1.4;
}
.seatBox .occupantNote {
  margin: 6px 0 0;
}
.dangerBtn {
  border-color: #e6b7bf;
  color: var(--red);
  background: white;
}
@media (hover: hover) {
  .dangerBtn:not(:disabled):hover {
    background: #fff5f6;
  }
}
.assignPage .swapIntro {
  margin: 0 0 10px;
}
.fieldBlock {
  min-width: 0;
}
.fieldLabel {
  display: block;
  font-size: 13px;
  font-weight: 600;
  color: var(--muted);
  margin-bottom: 4px;
}
.resultBox {
  margin-top: 12px;
  background: #f6f7f9;
  border: 1px solid var(--line);
  border-radius: 12px;
  padding: 12px;
  min-width: 0;
}
.resultBox .resultTop {
  display: flex;
  align-items: flex-start;
  flex-wrap: wrap;
  gap: 8px;
  min-width: 0;
}
.resultIcon {
  font-size: 20px;
  line-height: 1.4;
  color: var(--red);
  flex: none;
}
.resultTop .grow {
  min-width: 0;
}
.userName {
  font-size: 15px;
  font-weight: 700;
  overflow-wrap: anywhere;
}
.resultTop .newPick {
  flex: none;
  margin-left: auto;
  padding: 0 4px;
}
.swapPreview {
  display: grid;
  gap: 5px;
  margin-top: 10px;
  background: white;
  border: 1px solid var(--line);
  border-radius: 10px;
  padding: 10px 12px;
  font-size: 13px;
  color: var(--muted);
}
.swapPreview > div {
  min-width: 0;
  overflow-wrap: anywhere;
}
.swapPreview strong {
  color: var(--ink);
}
.conflictCard .conflictTitle {
  gap: 8px;
}
.conflictCard .conflictTitle i {
  font-size: 20px;
  line-height: 1.4;
  color: var(--amber);
  flex: none;
}
.conflictCard .conflictText {
  margin: 0;
}
.conflictActions {
  display: grid;
  gap: 8px;
  margin-top: 10px;
}
.assignPage .noSeat {
  display: grid;
  justify-items: center;
  text-align: center;
  gap: 8px;
  padding: 28px 16px;
}
.noSeatIcon {
  font-size: 32px;
  line-height: 1;
  color: var(--amber);
}
.noSeat .noSeatActions {
  justify-content: center;
  margin-top: 4px;
}
.linkButton {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  gap: 8px;
  min-height: 48px;
  padding: 8px 14px;
  border: 1px solid var(--red);
  border-radius: 10px;
  background: var(--red);
  color: #fff;
  font-weight: 600;
  text-decoration: none;
}
@media (hover: hover) {
  .linkButton:hover {
    background: #87132a;
  }
}
@media (max-width: 600px) {
  .assignPage .title .row {
    flex-wrap: wrap;
  }
  .assignPage .noSeatActions {
    width: 100%;
    flex-direction: column;
  }
  .noSeat .noSeatActions > * {
    width: 100%;
  }
}
</style>
