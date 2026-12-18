<script setup lang="ts">
/**
 * 🚩 Help Desk (staff) — รายการเรื่องช่วยเหลือ + รับ/โอน/ปิด/ยกเลิก/หมายเหตุ (B3-4)
 *
 * - สิทธิ์จัดการ (`help.manage`) ถูก enforce ฝั่ง backend; `can_manage=false` ซ่อนปุ่ม action
 * - อัปเดตสดผ่าน `event: issue.changed` (SSE) → refetch รายการ
 */
import { computed, onMounted, onUnmounted, ref } from 'vue'
import AppButton from '@/components/ui/AppButton.vue'
import AppCard from '@/components/ui/AppCard.vue'
import { useEventContext } from '@/composables/eventContext'
import { errorMessage } from '@/lib/format'
import * as fieldService from '@/services/field'
import type { IssueAction, IssueCategory, StaffIssue } from '@/services/field'
import { listUsers } from '@/services/users'
import type { UserOut } from '@/types/domain'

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
  waiting: 'รอดำเนินการ',
  claimed: 'รับแล้ว',
  resolved: 'ปิดแล้ว',
  cancelled: 'ยกเลิกแล้ว',
}

const STATUS_TONE: Record<StaffIssue['status'], string> = {
  waiting: 'bg-warn-soft text-warn',
  claimed: 'bg-brand-soft text-brand',
  resolved: 'bg-ok-soft text-ok-strong',
  cancelled: 'bg-line text-ink-3',
}

const issues = ref<StaffIssue[]>([])
const nextCursor = ref<string | null>(null)
const canManage = ref(false)
const filter = ref<'all' | 'mine'>('all')
const loading = ref(true)
const busy = ref<string | null>(null)
const error = ref('')
const toast = ref('')
let toastTimer: number | null = null

const users = ref<UserOut[]>([])

const dialog = ref<null | { mode: 'resolve' | 'note' | 'transfer'; issue: StaffIssue }>(null)
const dialogText = ref('')
const dialogUserId = ref<number | null>(null)

const visibleIssues = computed(() =>
  filter.value === 'mine' ? issues.value.filter((i) => i.mine) : issues.value,
)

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
    const result = await fieldService.listFieldIssues(id, { mine: filter.value === 'mine' })
    issues.value = result.items
    nextCursor.value = result.next_cursor
    canManage.value = result.can_manage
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
    const msg = errorMessage(e)
    // CAS/สิทธิ์เปลี่ยน → refetch ล่าสุดแล้วแจ้ง
    flash(msg)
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

onMounted(async () => {
  await load()
  try {
    users.value = (await listUsers()).filter((u) => u.role === 'staff' || u.role === 'admin')
  } catch {
    /* user list เป็น convenience — transfer ยังใช้ id ตรงไม่ได้ถ้าโหลดไม่ขึ้น */
  }
  const id = eventId.value
  if (id) {
    unsubscribe = fieldService.subscribeFieldIssues(id, {
      onIssueChanged: () => void load(),
    })
  }
})

let unsubscribe: (() => void) | undefined

onUnmounted(() => {
  if (unsubscribe) unsubscribe()
  if (toastTimer) window.clearTimeout(toastTimer)
})
</script>

<template>
  <div class="mx-auto max-w-4xl px-4 py-6">
    <div class="mb-4 flex flex-wrap items-center justify-between gap-3">
      <div>
        <h1 class="font-display text-title-m font-bold text-ink-1">เรื่องช่วยเหลือ (Help Desk)</h1>
        <p class="text-caption text-ink-3">รับ · โอน · ปิดเรื่องข้ามคิวจากสนาม</p>
      </div>
      <div class="flex items-center gap-2">
        <button
          type="button"
          class="rounded-control border border-line px-3 py-2 text-sm font-semibold"
          :class="filter === 'all' ? 'border-brand text-brand' : 'text-ink-2'"
          @click="filter = 'all'; load()"
        >
          ทั้งหมด
        </button>
        <button
          type="button"
          class="rounded-control border border-line px-3 py-2 text-sm font-semibold"
          :class="filter === 'mine' ? 'border-brand text-brand' : 'text-ink-2'"
          @click="filter = 'mine'; load()"
        >
          ของฉัน
        </button>
      </div>
    </div>

    <p v-if="toast" class="mb-3 rounded-control bg-ok-soft px-3 py-2 text-caption font-semibold text-ok-strong">
      {{ toast }}
    </p>
    <p v-if="error" class="mb-3 rounded-control bg-danger-soft px-3 py-2 text-caption font-semibold text-danger">
      {{ error }}
    </p>

    <p v-if="loading" class="text-center text-caption text-ink-3">กำลังโหลดเรื่อง…</p>

    <div v-else-if="!visibleIssues.length" class="rounded-card border border-line bg-surface p-6 text-center text-caption text-ink-3">
      ยังไม่มีเรื่องช่วยเหลือในขอบเขตของคุณ
    </div>

    <div v-else class="space-y-3">
      <AppCard v-for="c in visibleIssues" :key="c.case" class="p-4">
        <div class="flex flex-wrap items-start justify-between gap-3">
          <div class="min-w-0">
            <div class="flex flex-wrap items-center gap-2">
              <span class="text-sm font-bold text-ink-1">{{ CATEGORY_LABEL[c.category] }}</span>
              <span class="rounded-full px-2 py-0.5 text-caption font-semibold" :class="STATUS_TONE[c.status]">
                {{ STATUS_LABEL[c.status] }}
              </span>
            </div>
            <p class="mt-1 text-caption text-ink-3">
              <template v-if="c.seat">
                {{ c.seat.student_name || `ที่นั่ง ${c.seat.row}-${c.seat.col}` }}
                <span v-if="c.seat.student_code">· {{ c.seat.student_code }}</span>
              </template>
              <template v-else>ไม่ระบุที่นั่ง</template>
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

    <!-- Action dialog (reason / note / transfer target) -->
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
