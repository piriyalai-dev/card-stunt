<script setup lang="ts">
import { computed } from 'vue'
import AppButton from '@/components/ui/AppButton.vue'
import AppModal from '@/components/ui/AppModal.vue'
import {
  CUE_LABELS,
  CUE_MANUAL_LABEL,
  STATUS_LABELS,
  reasonLabel,
} from '@/constants/readiness'
import { isManualCue } from '@/lib/readiness'
import { useAuthStore } from '@/stores/auth'
import type { ReadinessSeat, ReadinessStand } from '@/types/presence'

const props = defineProps<{
  modelValue: boolean
  eventId: number | null
  stand: ReadinessStand | null
  seat: ReadinessSeat | null
  cell: { row: number; col: number } | null
  liveSeq: number
}>()

const emit = defineEmits<{ 'update:modelValue': [value: boolean] }>()
const auth = useAuthStore()

const canViewStunts = computed(() => auth.hasPermission('VIEW_STUNTS'))

const cellBlocked = computed(() => {
  if (!props.stand || !props.cell) return false
  return props.stand.blocked_seats.some(
    (b) => b.row === props.cell?.row && b.col === props.cell?.col,
  )
})

const title = computed(() => {
  if (props.seat) return `แถว ${props.seat.row_label} · ที่นั่ง ${props.seat.seat_label}`
  if (cellBlocked.value) return 'ช่องปิด / บันได'
  return 'ช่องว่าง'
})

const statusClass: Record<string, string> = {
  healthy: 'bg-ok-soft text-ok-strong',
  degraded: 'bg-warn-soft text-warn',
  unreachable: 'bg-danger-soft text-danger',
  unknown: 'bg-canvas text-ink-2',
}

const cueClass: Record<string, string> = {
  synced: 'bg-ok-soft text-ok-strong',
  received_not_applied: 'bg-warn-soft text-warn',
  stale: 'bg-danger-soft text-danger',
  none: 'bg-canvas text-ink-2',
}

function timeLabel(ms: number | null): string {
  if (!ms) return '—'
  return new Date(ms).toLocaleString('th-TH', {
    day: 'numeric',
    month: 'short',
    hour: '2-digit',
    minute: '2-digit',
    second: '2-digit',
  })
}

const cueText = computed(() => {
  if (!props.seat) return ''
  if (isManualCue(props.seat, props.liveSeq)) return CUE_MANUAL_LABEL
  return CUE_LABELS[props.seat.cue.state]
})

const fallbackReasonText = computed(() => {
  if (!props.seat) return ''
  if (props.seat.reason) return reasonLabel(props.seat.reason)
  if (props.seat.state === 'unknown') return 'ยังไม่พบสัญญาณเชื่อมต่อจากอุปกรณ์ของตำแหน่งนี้'
  return ''
})

const seatViewerRoute = computed(() => {
  if (!props.eventId || !props.stand || !props.cell) return null
  return {
    name: 'event-seat-viewer',
    params: { eventId: props.eventId },
    query: {
      standId: String(props.stand.id),
      row: String(props.cell.row),
      col: String(props.cell.col),
    },
  }
})
</script>

<template>
  <AppModal
    :model-value="modelValue"
    :title="title"
    size="lg"
    @update:model-value="emit('update:modelValue', $event)"
  >
    <div v-if="seat" class="space-y-4 px-1 pb-4">
      <div class="flex flex-wrap items-center gap-2">
        <span class="text-body font-semibold text-ink-1">{{ seat.student_name }}</span>
        <span v-if="seat.student_code" class="font-mono text-caption text-ink-2">{{ seat.student_code }}</span>
        <span
          class="rounded-full px-2.5 py-0.5 text-caption font-bold"
          :class="statusClass[seat.state]"
        >
          {{ STATUS_LABELS[seat.state] }}
        </span>
      </div>

      <p v-if="fallbackReasonText" class="text-caption text-ink-2">
        {{ fallbackReasonText }}
      </p>

      <dl class="grid grid-cols-1 gap-x-4 gap-y-2 text-caption sm:grid-cols-2">
        <div>
          <dt class="text-ink-3">ติดต่อยืนยันล่าสุด</dt>
          <dd class="font-medium text-ink-1">{{ timeLabel(seat.last_verified_ms) }}</dd>
        </div>
        <div>
          <dt class="text-ink-3">หน้าที่เปิดอยู่</dt>
          <dd class="font-medium text-ink-1">
            {{ seat.network.mode === 'focus' ? 'โฟกัส' : seat.network.mode === 'list' ? 'รายการ' : '—' }}
            <span v-if="seat.network.visibility === 'hidden'" class="text-warn"> · หน้าจอไม่แสดง</span>
          </dd>
        </div>
      </dl>

      <div v-if="canViewStunts && seatViewerRoute" class="pt-1">
        <AppButton variant="secondary" size="lg" block :to="seatViewerRoute" @click="emit('update:modelValue', false)">
          <template #icon><i class="bi bi-book" aria-hidden="true" /></template>
          ตรวจโพยที่นั่งนี้
        </AppButton>
      </div>

      <details class="rounded-control border border-line bg-canvas/60">
        <summary class="flex min-h-[48px] cursor-pointer items-center justify-between px-3 py-2 text-sm font-semibold text-ink-1">
          <span>รายละเอียดเครื่อง</span>
          <i class="bi bi-chevron-down text-ink-3" aria-hidden="true" />
        </summary>
        <div class="space-y-3 border-t border-line px-3 py-3 text-caption">
          <div class="flex flex-wrap items-center gap-2">
            <span class="font-semibold text-ink-2">การรับฉากของเครื่อง</span>
            <span class="rounded-full px-2 py-0.5 text-[11px] font-bold" :class="cueClass[seat.cue.state]">
              {{ cueText }}
            </span>
          </div>
          <p class="text-ink-2">
            received seq {{ seat.cue.received_seq }} · applied seq {{ seat.cue.applied_seq }}
            <span v-if="seat.cue.ack_stunt_id !== null"> · ฉาก {{ seat.cue.ack_stunt_id }}</span>
          </p>
          <dl class="grid grid-cols-1 gap-2 sm:grid-cols-2">
            <div>
              <dt class="text-ink-3">ping / jitter</dt>
              <dd class="text-ink-1">
                {{ seat.network.srtt_ms !== null ? `${seat.network.srtt_ms} ms` : '—' }}
                <span v-if="seat.network.jitter_ms !== null"> / {{ Math.round(seat.network.jitter_ms) }} ms</span>
              </dd>
            </div>
            <div>
              <dt class="text-ink-3">ข้อมูลในเครื่องครบ</dt>
              <dd class="text-ink-1">{{ seat.network.cache_ok === null ? '—' : seat.network.cache_ok ? 'ครบ' : 'ไม่ครบ' }}</dd>
            </div>
            <div>
              <dt class="text-ink-3">แท็บที่เปิด</dt>
              <dd class="text-ink-1">{{ seat.sessions.length }} session</dd>
            </div>
          </dl>

          <div v-if="seat.sessions.length" class="space-y-2">
            <p class="font-semibold text-ink-2">Sessions</p>
            <div
              v-for="sess in seat.sessions"
              :key="sess.sid_short"
              class="flex flex-wrap items-center gap-2 rounded-control border border-line bg-surface px-3 py-2 text-caption"
            >
              <span class="font-mono text-ink-1">{{ sess.sid_short }}</span>
              <span v-if="sess.primary" class="rounded-full bg-brand-tint px-2 py-0.5 text-[10px] font-bold text-brand">primary</span>
              <span class="text-ink-3">
                {{ sess.mode === 'focus' ? 'โฟกัส' : sess.mode === 'list' ? 'รายการ' : '—' }}
                <template v-if="sess.visibility === 'hidden'"> · หน้าจอไม่แสดง</template>
              </span>
              <span class="ml-auto text-ink-3">{{ CUE_LABELS[sess.cue_state] }}</span>
            </div>
          </div>
        </div>
      </details>
    </div>

    <div v-else class="space-y-3 px-1 pb-4">
      <p class="text-body text-ink-2">
        {{ cellBlocked ? 'ช่องนี้ถูกมาร์กเป็นบันได/ทางเดิน (ไม่มีนักเรียน)' : 'ยังไม่มีนักเรียนในช่องนี้' }}
      </p>
      <p v-if="cell" class="text-caption text-ink-3">
        พิกัดแถว {{ cell.row + 1 }} · หลัก {{ cell.col + 1 }} (0-based index)
      </p>
      <AppButton
        v-if="!cellBlocked && canViewStunts && seatViewerRoute"
        variant="secondary"
        size="lg"
        block
        :to="seatViewerRoute"
        @click="emit('update:modelValue', false)"
      >
        <template #icon><i class="bi bi-book" aria-hidden="true" /></template>
        ตรวจโพยตำแหน่งนี้
      </AppButton>
    </div>
  </AppModal>
</template>
