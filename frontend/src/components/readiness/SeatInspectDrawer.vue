<script setup lang="ts">
import { computed } from 'vue'
import { RouterLink } from 'vue-router'
import PixelIcon from '@/components/pixel/PixelIcon.vue'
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
  healthy: 'yes',
  degraded: 'warn',
  unreachable: 'bad',
  unknown: '',
}

const cueClass: Record<string, string> = {
  synced: 'yes',
  received_not_applied: 'warn',
  stale: 'bad',
  none: '',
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
    <div v-if="seat" class="stack seat-inspect">
      <section class="card seat-card">
        <div class="row identity-row">
          <strong class="student-name">{{ seat.student_name }}</strong>
          <span v-if="seat.student_code" class="code">{{ seat.student_code }}</span>
          <span class="pill" :class="statusClass[seat.state]">
            {{ STATUS_LABELS[seat.state] }}
          </span>
        </div>

        <p v-if="fallbackReasonText" class="note reason-line">
          {{ fallbackReasonText }}
        </p>

        <dl class="detail-grid seat-grid">
          <div class="detail-item">
            <dt>ติดต่อยืนยันล่าสุด</dt>
            <dd>{{ timeLabel(seat.last_verified_ms) }}</dd>
          </div>
          <div class="detail-item">
            <dt>หน้าที่เปิดอยู่</dt>
            <dd>
              {{ seat.network.mode === 'focus' ? 'โฟกัส' : seat.network.mode === 'list' ? 'รายการ' : '—' }}
              <span v-if="seat.network.visibility === 'hidden'" class="amber"> · หน้าจอไม่แสดง</span>
            </dd>
          </div>
        </dl>

        <RouterLink
          v-if="canViewStunts && seatViewerRoute"
          :to="seatViewerRoute"
          class="primary seat-action full"
          @click="emit('update:modelValue', false)"
        >
          <PixelIcon name="book" />ตรวจโพยที่นั่งนี้
        </RouterLink>
      </section>

      <section class="card seat-tools">
        <details class="seat-details">
          <summary class="details-summary">
            <span>รายละเอียดเครื่อง</span>
            <span class="chev"><PixelIcon name="down" /></span>
          </summary>
          <div class="details-body">
            <div class="row cue-row">
              <span class="small cue-label">การรับฉากของเครื่อง</span>
              <span class="pill" :class="cueClass[seat.cue.state]">
                {{ cueText }}
              </span>
            </div>
            <p class="small seq-line">
              received seq {{ seat.cue.received_seq }} · applied seq {{ seat.cue.applied_seq }}
              <span v-if="seat.cue.ack_stunt_id !== null"> · ฉาก {{ seat.cue.ack_stunt_id }}</span>
            </p>
            <dl class="detail-grid telemetry-grid">
              <div class="detail-item">
                <dt>ping / jitter</dt>
                <dd>
                  {{ seat.network.srtt_ms !== null ? `${seat.network.srtt_ms} ms` : '—' }}
                  <span v-if="seat.network.jitter_ms !== null"> / {{ Math.round(seat.network.jitter_ms) }} ms</span>
                </dd>
              </div>
              <div class="detail-item">
                <dt>ข้อมูลในเครื่องครบ</dt>
                <dd>{{ seat.network.cache_ok === null ? '—' : seat.network.cache_ok ? 'ครบ' : 'ไม่ครบ' }}</dd>
              </div>
              <div class="detail-item">
                <dt>แท็บที่เปิด</dt>
                <dd>{{ seat.sessions.length }} session</dd>
              </div>
            </dl>

            <div v-if="seat.sessions.length" class="sessions">
              <p class="sessions-title"><strong>Sessions</strong></p>
              <div
                v-for="sess in seat.sessions"
                :key="sess.sid_short"
                class="entry session-row"
              >
                <span class="sid">{{ sess.sid_short }}</span>
                <span v-if="sess.primary" class="pill">primary</span>
                <span class="small session-meta">
                  {{ sess.mode === 'focus' ? 'โฟกัส' : sess.mode === 'list' ? 'รายการ' : '—' }}
                  <template v-if="sess.visibility === 'hidden'"> · หน้าจอไม่แสดง</template>
                </span>
                <span class="small session-cue">{{ CUE_LABELS[sess.cue_state] }}</span>
              </div>
            </div>
          </div>
        </details>
      </section>
    </div>

    <div v-else class="stack">
      <section class="card seat-empty">
        <p class="empty">
          {{ cellBlocked ? 'ช่องนี้ถูกมาร์กเป็นบันได/ทางเดิน (ไม่มีนักเรียน)' : 'ยังไม่มีนักเรียนในช่องนี้' }}
        </p>
        <p v-if="cell" class="note center empty-coord">
          พิกัดแถว {{ cell.row + 1 }} · หลัก {{ cell.col + 1 }} (0-based index)
        </p>
        <RouterLink
          v-if="!cellBlocked && canViewStunts && seatViewerRoute"
          :to="seatViewerRoute"
          class="primary seat-action full"
          @click="emit('update:modelValue', false)"
        >
          <PixelIcon name="book" />ตรวจโพยตำแหน่งนี้
        </RouterLink>
      </section>
    </div>
  </AppModal>
</template>

<style scoped>
.seat-inspect {
  padding-bottom: 4px;
}
.identity-row {
  gap: 8px;
}
.student-name {
  font-size: 17px;
  line-height: 1.35;
  color: var(--ink);
}
.code {
  font-family: "JetBrains Mono", ui-monospace, SFMono-Regular, monospace;
  font-size: 13px;
  color: var(--muted);
}
.pill.bad {
  color: var(--red);
  background: var(--redbg);
}
.reason-line {
  margin: 8px 0 0;
}
.detail-grid {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(160px, 1fr));
  gap: 10px 16px;
  margin: 0;
}
.detail-item dt {
  font-size: 13px;
  color: var(--muted);
  margin-bottom: 2px;
}
.detail-item dd {
  margin: 0;
  font-size: 15px;
  font-weight: 600;
  color: var(--ink);
}
.seat-grid {
  margin-top: 12px;
  padding-top: 12px;
  border-top: 1px solid var(--line);
}
.seat-action {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  gap: 8px;
  margin-top: 14px;
  min-height: 48px;
  padding: 8px 14px;
  border: 1px solid var(--red);
  border-radius: 10px;
  color: #fff;
  font-weight: 600;
  text-decoration: none;
  transition: background 0.15s;
}
@media (hover: hover) {
  .seat-action:hover {
    background: #87132a;
  }
}
.seat-action:active {
  transform: translateY(1px);
}
.details-summary {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  min-height: 48px;
  cursor: pointer;
  font-weight: 600;
  color: var(--ink);
  list-style: none;
}
.details-summary::-webkit-details-marker {
  display: none;
}
.details-summary .chev {
  transition: transform 0.15s;
}
.seat-details[open] .details-summary .chev {
  transform: rotate(180deg);
}
.details-body {
  display: grid;
  gap: 10px;
  padding-top: 12px;
  border-top: 1px solid var(--line);
}
.cue-label {
  font-weight: 600;
}
.seq-line {
  margin: 0;
}
.telemetry-grid {
  margin-top: 2px;
  padding-top: 10px;
  border-top: 1px solid var(--line);
}
.sessions-title {
  margin: 0;
  font-size: 14px;
  color: var(--ink);
}
.details-body .session-row {
  min-height: 0;
  padding: 9px 0;
  gap: 6px 10px;
  flex-wrap: wrap;
}
.sid {
  font-family: "JetBrains Mono", ui-monospace, SFMono-Regular, monospace;
  font-size: 13px;
  color: var(--ink);
}
.session-meta {
  color: var(--muted);
}
.session-cue {
  margin-left: auto;
  color: var(--muted);
}
.empty-coord {
  margin: 0 0 4px;
}
</style>
