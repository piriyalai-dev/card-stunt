<script setup lang="ts">
/**
 * 🚩 งานช่วยเหลือ · หน้าทีมเดิน (B4-3)
 *
 * ต่างจาก Help Desk (`FieldIssuesView`) ตรงนี้เน้นหน้างาน: ผังแสตน + กรองโซน +
 * ค้นที่นั่ง + แท็บ รอรับ/ของฉัน/ทั้งหมด — action รับ/คืน/โอน/ปิด/หมายเหตุ/ยกเลิก
 * สิทธิ์จัดการ (`help.manage`) enforce ฝั่ง backend (`can_manage=false` ซ่อนปุ่ม)
 */
import { computed, onMounted, onUnmounted, ref } from 'vue'
import AppButton from '@/components/ui/AppButton.vue'
import AppCard from '@/components/ui/AppCard.vue'
import FieldSeatMap from '@/components/field/FieldSeatMap.vue'
import type { FieldMapLayer } from '@/components/field/FieldSeatMap.vue'
import { useEventContext } from '@/composables/eventContext'
import { alphaLabel } from '@/lib/geometry'
import { errorMessage } from '@/lib/format'
import * as fieldService from '@/services/field'
import type { IssueAction, IssueCategory, StaffIssue } from '@/services/field'
import * as standsService from '@/services/stands'
import { listUsers } from '@/services/users'
import type { FieldSeatMap as FieldSeatMapData, StandOut, UserOut } from '@/types/domain'

const ctx = useEventContext()
const eventId = computed(() => ctx?.event.value?.id ?? null)

const CATEGORY_LABEL: Record<IssueCategory, string> = {
  lost: 'สมุดหาย',
  torn: 'สมุดฉีก',
  no_page: 'หาหน้าไม่เจอ',
  mismatch: 'โพยไม่ขึ้น / ไม่ตรง',
  other: 'อื่น ๆ',
  no_access: 'เข้าเว็บไม่ได้',
}

const STATUS_LABEL: Record<StaffIssue['status'], string> = {
  waiting: 'รอรับ',
  claimed: 'รับแล้ว',
  resolved: 'ปิดแล้ว',
  cancelled: 'ยกเลิกแล้ว',
}

const STATUS_TONE: Record<StaffIssue['status'], string> = {
  waiting: 'bg-warn-soft text-warn',
  claimed: 'bg-brand-tint text-brand',
  resolved: 'bg-ok-soft text-ok-strong',
  cancelled: 'bg-canvas text-ink-3',
}

const issues = ref<StaffIssue[]>([])
const canManage = ref(false)
const loading = ref(true)
const busy = ref<string | null>(null)
const error = ref('')
const toast = ref('')
let toastTimer: number | null = null

const filter = ref<'waiting' | 'mine' | 'all'>('waiting')
const zone = ref<number | null>(null)

const stands = ref<StandOut[]>([])
const seatMap = ref<FieldSeatMapData | null>(null)
const mapLayer = ref<FieldMapLayer>('issues')
const seatQuery = ref('')

const users = ref<UserOut[]>([])

const dialog = ref<null | { mode: 'resolve' | 'note' | 'transfer'; issue: StaffIssue }>(null)
const dialogText = ref('')
const dialogUserId = ref<number | null>(null)

const MAP_LAYER_OPTIONS: Array<{ key: FieldMapLayer; label: string }> = [
  { key: 'issues', label: 'ขอช่วย' },
  { key: 'ready', label: 'ความพร้อม' },
]

function seatLabel(seat: StaffIssue['seat']): string {
  if (!seat) return 'ไม่ระบุที่นั่ง'
  return `${alphaLabel(seat.row)}${seat.col + 1}`
}

function zoneOf(seat: StaffIssue['seat']): number | null {
  if (!seat) return null
  const cols = stands.value[0]?.cols ?? 33
  const groups = cols <= 6 ? 1 : cols <= 16 ? 2 : 3
  const chunk = Math.ceil(cols / groups)
  return Math.floor(seat.col / chunk)
}

const zoneOptions = computed(() => {
  const cols = stands.value[0]?.cols ?? 33
  const groups = cols <= 6 ? 1 : cols <= 16 ? 2 : 3
  const chunk = Math.ceil(cols / groups)
  return Array.from({ length: groups }, (_, i) => ({
    index: i,
    label: `หลัก ${i * chunk + 1}–${Math.min(cols, (i + 1) * chunk)}`,
  }))
})

const visibleIssues = computed(() => {
  const q = seatQuery.value.trim().toUpperCase()
  return issues.value.filter((i) => {
    if (filter.value === 'waiting' && i.status !== 'waiting') return false
    if (filter.value === 'mine' && !i.mine) return false
    if (zone.value !== null && zoneOf(i.seat) !== zone.value) return false
    if (q && !seatLabel(i.seat).includes(q)) return false
    return true
  })
})

const tabCounts = computed(() => ({
  waiting: issues.value.filter((i) => i.status === 'waiting').length,
  mine: issues.value.filter((i) => i.mine).length,
  all: issues.value.length,
}))

function flash(msg: string): void {
  toast.value = msg
  if (toastTimer) window.clearTimeout(toastTimer)
  toastTimer = window.setTimeout(() => (toast.value = ''), 4000)
}

async function load(): Promise<void> {
  const id = eventId.value
  if (!id) return
  loading.value = true
  error.value = ''
  try {
    const [result, s, m] = await Promise.all([
      fieldService.listFieldIssues(id, {}),
      standsService.listStands(id),
      fieldService.fetchFieldMap(id),
    ])
    issues.value = result.items
    canManage.value = result.can_manage
    stands.value = s
    if (m.event_id === id) seatMap.value = m
  } catch (e) {
    error.value = errorMessage(e)
  } finally {
    loading.value = false
  }
}

async function act(issue: StaffIssue, action: IssueAction, extra: Record<string, unknown> = {}): Promise<void> {
  const id = eventId.value
  if (!id || busy.value) return
  busy.value = issue.case
  error.value = ''
  try {
    await fieldService.transitionFieldIssue(id, issue.case, {
      action,
      expected_revision: issue.revision,
      request_id: fieldService.newRequestId(),
      ...extra,
    })
    flash({ claim: 'รับเรื่องแล้ว', transfer: 'โอนเรื่องแล้ว', resolve: 'ปิดเรื่องแล้ว', cancel: 'ยกเลิกเรื่องแล้ว', note: 'บันทึกหมายเหตุแล้ว' }[action])
    await load()
  } catch (e) {
    flash(errorMessage(e))
    await load()
  } finally {
    busy.value = null
  }
}

function openDialog(issue: StaffIssue, mode: 'resolve' | 'note' | 'transfer'): void {
  dialog.value = { mode, issue }
  dialogText.value = ''
  dialogUserId.value = null
}

async function submitDialog(): Promise<void> {
  const d = dialog.value
  if (!d) return
  if (d.mode === 'resolve' && !dialogText.value.trim()) {
    flash('ระบุเหตุผลที่ปิดเรื่อง')
    return
  }
  if (d.mode === 'note' && !dialogText.value.trim()) {
    flash('ระบุข้อความหมายเหตุ')
    return
  }
  if (d.mode === 'transfer' && dialogUserId.value == null) {
    flash('เลือกผู้รับโอน')
    return
  }
  const issue = d.issue
  dialog.value = null
  if (d.mode === 'resolve') await act(issue, 'resolve', { reason: dialogText.value.trim() })
  else if (d.mode === 'note') await act(issue, 'note', { note: dialogText.value.trim() })
  else await act(issue, 'transfer', { assignee_id: dialogUserId.value })
}

let unsubscribe: (() => void) | undefined

onMounted(async () => {
  await load()
  try {
    users.value = (await listUsers()).filter((u) => u.role === 'staff' || u.role === 'admin')
  } catch {
    /* user list เป็น convenience */
  }
  const id = eventId.value
  if (id) {
    unsubscribe = fieldService.subscribeFieldIssues(id, {
      onIssueChanged: () => void load(),
    })
  }
})

onUnmounted(() => {
  if (unsubscribe) unsubscribe()
  if (toastTimer) window.clearTimeout(toastTimer)
})
</script>

<template>
  <div class="mx-auto max-w-6xl px-4 py-6">
    <div class="mb-4 flex flex-wrap items-center justify-between gap-3">
      <div>
        <h1 class="font-display text-title-m font-bold text-ink-1">งานช่วยเหลือ</h1>
        <p class="text-caption text-ink-3">รับ · โอน · ปิดเรื่องข้ามคิวจากสนาม</p>
      </div>
      <div v-if="zoneOptions.length > 1" class="flex items-center gap-2">
        <select v-model.number="zone" class="field min-h-[48px] min-w-[140px] text-sm font-semibold">
          <option :value="null">ทุกโซน</option>
          <option v-for="z in zoneOptions" :key="z.index" :value="z.index">{{ z.label }}</option>
        </select>
      </div>
    </div>

    <p v-if="toast" class="mb-3 rounded-control bg-ok-soft px-3 py-2 text-caption font-semibold text-ok-strong">
      {{ toast }}
    </p>
    <p v-if="error" class="mb-3 rounded-control bg-danger-soft px-3 py-2 text-caption font-semibold text-danger">
      {{ error }}
    </p>

    <div class="grid gap-4 lg:grid-cols-[minmax(0,55fr)_minmax(0,45fr)]">
      <!-- รายการเรื่อง -->
      <div class="space-y-3">
        <div class="flex flex-wrap items-center gap-2 border-b border-line pb-2">
          <button
            v-for="tab in (['waiting', 'mine', 'all'] as const)"
            :key="tab"
            type="button"
            class="rounded-full px-3 py-1.5 text-sm font-semibold transition-colors"
            :class="filter === tab ? 'bg-brand-tint text-brand' : 'text-ink-2 hover:text-ink-1'"
            :aria-pressed="filter === tab"
            @click="filter = tab"
          >
            {{ tab === 'waiting' ? 'รอรับ' : tab === 'mine' ? 'ของฉัน' : 'ทั้งหมด' }}
            <span class="tabular-nums">{{ tabCounts[tab] }}</span>
          </button>
          <div class="ml-auto">
            <input
              v-model="seatQuery"
              type="text"
              class="field min-h-[48px] min-w-[140px]"
              placeholder="ค้นที่นั่ง เช่น E17"
            />
          </div>
        </div>

        <p v-if="loading" class="text-center text-caption text-ink-3">กำลังโหลดเรื่อง…</p>

        <div v-else-if="!visibleIssues.length" class="rounded-card border border-line bg-surface p-6 text-center text-caption text-ink-3">
          ไม่มีเรื่องช่วยเหลือในตัวกรองนี้
        </div>

        <div v-else class="space-y-3">
          <AppCard v-for="c in visibleIssues" :key="c.case" class="p-4">
            <div class="flex flex-wrap items-start justify-between gap-3">
              <div class="min-w-0">
                <div class="flex flex-wrap items-center gap-2">
                  <span class="grid h-9 min-w-[2.5rem] place-items-center rounded-control bg-canvas px-2 text-sm font-bold tabular-nums text-ink-1">
                    {{ seatLabel(c.seat) }}
                  </span>
                  <span class="text-sm font-bold text-ink-1">{{ CATEGORY_LABEL[c.category] }}</span>
                  <span class="rounded-full px-2 py-0.5 text-caption font-semibold" :class="STATUS_TONE[c.status]">
                    {{ STATUS_LABEL[c.status] }}
                  </span>
                </div>
                <p class="mt-1 text-caption text-ink-3">
                  <template v-if="c.seat && c.seat.student_name">{{ c.seat.student_name }}</template>
                  <span v-if="c.assignee_name"> · รับโดย {{ c.assignee_name }}</span>
                </p>
                <p class="mt-0.5 text-caption text-ink-3">
                  เปิด {{ c.opened_at ? new Date(c.opened_at).toLocaleTimeString('th-TH') : '—' }}
                  · ครั้งที่ {{ c.revision }}
                </p>
              </div>

              <div v-if="canManage" class="flex shrink-0 flex-wrap items-center gap-2">
                <AppButton
                  v-if="c.status === 'waiting'"
                  size="sm"
                  :disabled="busy === c.case"
                  @click="act(c, 'claim')"
                >
                  รับเรื่อง
                </AppButton>
                <AppButton
                  v-if="c.status === 'claimed' && (c.mine || c.assignee === null)"
                  size="sm"
                  variant="secondary"
                  :disabled="busy === c.case"
                  @click="act(c, 'transfer', { assignee_id: null })"
                >
                  คืนคิว
                </AppButton>
                <AppButton
                  v-if="c.status === 'claimed'"
                  size="sm"
                  variant="secondary"
                  :disabled="busy === c.case"
                  @click="openDialog(c, 'transfer')"
                >
                  โอน
                </AppButton>
                <AppButton
                  v-if="c.status === 'claimed'"
                  size="sm"
                  :disabled="busy === c.case"
                  @click="openDialog(c, 'resolve')"
                >
                  ปิดเรื่อง
                </AppButton>
                <AppButton
                  v-if="c.status === 'waiting' || c.status === 'claimed'"
                  size="sm"
                  variant="danger"
                  :disabled="busy === c.case"
                  @click="act(c, 'cancel')"
                >
                  ยกเลิก
                </AppButton>
                <AppButton
                  v-if="c.status === 'waiting' || c.status === 'claimed'"
                  size="sm"
                  variant="text"
                  :disabled="busy === c.case"
                  @click="openDialog(c, 'note')"
                >
                  หมายเหตุ
                </AppButton>
              </div>
            </div>
          </AppCard>
        </div>
      </div>

      <!-- ผังแสตน + ค้นที่นั่ง -->
      <div class="space-y-3">
        <AppCard :padded="true">
          <div class="flex flex-wrap items-center justify-between gap-2">
            <h3 class="font-display text-title-m font-bold text-ink-1">ผังแสตน</h3>
            <div class="flex flex-wrap gap-1" role="group" aria-label="เลือกชั้นข้อมูลผัง">
              <button
                v-for="opt in MAP_LAYER_OPTIONS"
                :key="opt.key"
                type="button"
                class="rounded-full px-3 py-1.5 text-sm font-semibold transition-colors"
                :class="mapLayer === opt.key ? 'bg-brand-tint text-brand' : 'bg-canvas text-ink-2 hover:text-ink-1'"
                :aria-pressed="mapLayer === opt.key"
                @click="mapLayer = opt.key"
              >
                {{ opt.label }}
              </button>
            </div>
          </div>
          <div v-if="stands.length > 0" class="mt-3 space-y-4">
            <FieldSeatMap
              v-for="stand in stands"
              :key="stand.id"
              :stand="stand"
              :seat-map="seatMap"
              :readiness="null"
              :layer="mapLayer"
            />
          </div>
          <p v-else class="mt-3 text-caption text-ink-3">ยังไม่มีแสตน</p>
        </AppCard>
      </div>
    </div>

    <!-- Action dialog -->
    <div v-if="dialog" class="fixed inset-0 z-50 flex items-center justify-center bg-black/40 px-4" @click.self="dialog = null">
      <div class="w-full max-w-md rounded-card border border-line bg-surface p-5">
        <h2 class="font-display text-title-s font-bold text-ink-1">
          {{ dialog.mode === 'resolve' ? 'ปิดเรื่อง' : dialog.mode === 'note' ? 'เพิ่มหมายเหตุ' : 'โอนเรื่อง' }}
        </h2>
        <p class="mt-1 text-caption text-ink-3">{{ CATEGORY_LABEL[dialog.issue.category] }} · ครั้งที่ {{ dialog.issue.revision }}</p>

        <div v-if="dialog.mode === 'transfer'" class="mt-4">
          <label class="text-caption font-semibold text-ink-2">โอนให้ (ผู้มีสิทธิ์จัดการเรื่อง)</label>
          <select v-model.number="dialogUserId" class="field mt-1 w-full">
            <option :value="null" disabled>เลือกผู้รับโอน…</option>
            <option v-for="u in users" :key="u.id" :value="u.id">
              {{ u.display_name || u.username }}
            </option>
          </select>
        </div>

        <div v-else class="mt-4">
          <label class="text-caption font-semibold text-ink-2">
            {{ dialog.mode === 'resolve' ? 'เหตุผลที่ปิดเรื่อง' : 'หมายเหตุ' }}
          </label>
          <textarea
            v-model="dialogText"
            class="field mt-1 w-full"
            rows="3"
            maxlength="200"
            :placeholder="dialog.mode === 'resolve' ? 'เช่น สมุดเจอแล้วที่ห้องรับเรื่อง' : 'ข้อมูลเพิ่มเติมสำหรับทีม'"
          />
        </div>

        <div class="mt-4 flex justify-end gap-2">
          <AppButton variant="secondary" @click="dialog = null">ยกเลิก</AppButton>
          <AppButton @click="submitDialog">ยืนยัน</AppButton>
        </div>
      </div>
    </div>
  </div>
</template>
