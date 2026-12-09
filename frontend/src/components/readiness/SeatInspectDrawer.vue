<script setup lang="ts">
import { computed } from 'vue'
import AppModal from '@/components/ui/AppModal.vue'
import {
  CUE_LABELS,
  CUE_MANUAL_LABEL,
  STATUS_LABELS,
  reasonLabel,
} from '@/constants/readiness'
import { isManualCue } from '@/lib/readiness'
import type { ReadinessSeat, ReadinessStand } from '@/types/presence'

const props = defineProps<{
  modelValue: boolean
  stand: ReadinessStand | null
  seat: ReadinessSeat | null
  cell: { row: number; col: number } | null
  liveSeq: number
}>()

const emit = defineEmits<{ 'update:modelValue': [value: boolean] }>()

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
</script>

<template>
  <AppModal
    :model-value="modelValue"
    :title="title"
    size="lg"
    @update:model-value="emit('update:modelValue', $event)"
  >
    <div v-if="seat" class="space-y-4 px-2 pb-4">
      <div class="flex flex-wrap items-center gap-2">
        <span class="text-body font-semibold text-ink-1">{{ seat.student_name }}</span>
        <span v-if="seat.student_code" class="font-mono text-caption text-ink-2">{{ seat.student_code }}</span>
        <span
          class="rounded-full px-2 py-0.5 text-[11px] font-bold"
          :class="statusClass[seat.state]"
        >
          {{ STATUS_LABELS[seat.state] }}
        </span>
      </div>

      <p v-if="seat.reason" class="text-caption text-ink-2">
        {{ reasonLabel(seat.reason) }}
      </p>

      <dl class="grid grid-cols-2 gap-x-4 gap-y-2 text-caption">
        <dt class="text-ink-3">ยืนยันล่าสุด (ณ ข้อมูลชุดนี้)</dt>
        <dd class="text-ink-1">{{ timeLabel(seat.last_verified_ms) }}</dd>
        <dt class="text-ink-3">หน้าที่เปิดอยู่</dt>
        <dd class="text-ink-1">
          {{ seat.network.mode === 'focus' ? 'โฟกัส' : seat.network.mode === 'list' ? 'รายการ' : '—' }}
          <span v-if="seat.network.visibility === 'hidden'" class="text-warn"> · หน้าจอไม่แสดง</span>
        </dd>
        <dt class="text-ink-3">ping / jitter</dt>
        <dd class="text-ink-1">
          {{ seat.network.srtt_ms !== null ? `${seat.network.srtt_ms} ms` : '—' }}
          <span v-if="seat.network.jitter_ms !== null"> / {{ Math.round(seat.network.jitter_ms) }} ms</span>
        </dd>
        <dt class="text-ink-3">ข้อมูลในเครื่องครบ</dt>
        <dd class="text-ink-1">{{ seat.network.cache_ok === null ? '—' : seat.network.cache_ok ? 'ครบ' : 'ไม่ครบ' }}</dd>
        <dt class="text-ink-3">แท็บที่เปิด</dt>
        <dd class="text-ink-1">{{ seat.sessions.length }} session</dd>
      </dl>

      <div class="rounded-control border border-line bg-canvas/60 p-3">
        <div class="flex flex-wrap items-center gap-2">
          <span class="text-caption font-semibold text-ink-2">การรับฉาก</span>
          <span class="rounded-full px-2 py-0.5 text-[11px] font-bold" :class="cueClass[seat.cue.state]">
            {{ cueText }}
          </span>
        </div>
        <p class="mt-1 text-caption text-ink-2">
          received seq {{ seat.cue.received_seq }} · applied seq {{ seat.cue.applied_seq }}
          <span v-if="seat.cue.ack_stunt_id !== null"> · ฉาก {{ seat.cue.ack_stunt_id }}</span>
        </p>
      </div>

      <div v-if="seat.sessions.length" class="space-y-2">
        <p class="text-caption font-semibold text-ink-2">Sessions</p>
        <div
          v-for="sess in seat.sessions"
          :key="sess.sid_short"
          class="flex flex-wrap items-center gap-2 rounded-control border border-line px-3 py-2 text-caption"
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

    <div v-else class="px-2 pb-4">
      <p class="text-body text-ink-2">
        {{ cellBlocked ? 'ช่องนี้ถูกมาร์กเป็นบันได/ทางเดิน (ไม่มีนักเรียน)' : 'ยังไม่มีนักเรียนในช่องนี้' }}
      </p>
      <p v-if="cell" class="mt-1 text-caption text-ink-3">
        พิกัดแถว {{ cell.row + 1 }} · หลัก {{ cell.col + 1 }} (0-based index)
      </p>
    </div>
  </AppModal>
</template>
