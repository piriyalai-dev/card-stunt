<script setup lang="ts">
import { onBeforeUnmount, watch, ref } from 'vue'
import AppModal from '@/components/ui/AppModal.vue'
import { attendanceSeat, attendanceTime } from '@/lib/attendance'
import { errorMessage } from '@/lib/format'
import { fetchAttendanceNetwork } from '@/services/attendance'
import type { AttendanceMember, AttendanceNetworkHistory } from '@/types/attendance'

const props = defineProps<{ eventId: number; roundId: number; member?: AttendanceMember; liveStatus?: string; liveRtt?: number | null }>()
defineEmits<{ close: [] }>()

const history = ref<AttendanceNetworkHistory | null>(null)
const loading = ref(false)
const error = ref('')
let request: AbortController | undefined

async function load(before: number | null = null): Promise<void> {
  const { eventId, roundId, member } = props
  if (!member) return
  request?.abort()
  const controller = new AbortController()
  request = controller
  loading.value = true
  error.value = ''
  try {
    const result = await fetchAttendanceNetwork(eventId, roundId, member.roster_id, before, controller.signal)
    if (controller.signal.aborted) return
    history.value = before && history.value
      ? { ...result, items: [...history.value.items, ...result.items] }
      : result
  } catch (err) {
    if (!controller.signal.aborted) error.value = errorMessage(err)
  } finally {
    if (!controller.signal.aborted) loading.value = false
  }
}

watch(() => [props.eventId, props.roundId, props.member?.roster_id], () => {
  request?.abort()
  history.value = null
  void load()
}, { immediate: true })
onBeforeUnmount(() => request?.abort())
</script>

<template>
  <AppModal
    :model-value="Boolean(member)"
    :title="member ? `${member.student_name} · ${attendanceSeat(member)}` : undefined"
    size="lg"
    @update:model-value="!$event && $emit('close')"
  >
    <div v-if="member" class="stack network-modal">
      <section class="card network-summary">
        <dl class="detail-grid">
          <div class="detail-item">
            <dt>พบการเข้าเว็บครั้งแรกในรอบ</dt>
            <dd>{{ attendanceTime(member.first_seen_at) }}</dd>
          </div>
          <div class="detail-item">
            <dt>ติดต่อครั้งล่าสุด</dt>
            <dd>{{ attendanceTime(member.last_seen_at) }}</dd>
          </div>
        </dl>
        <p v-if="liveStatus" class="note live-line">
          การเชื่อมต่อขณะนี้ <strong>{{ liveStatus }}</strong>
          <span v-if="liveRtt != null"> · {{ liveRtt }} ms</span>
        </p>
      </section>

      <section class="card history-card">
        <div class="cardhead history-head">
          <h2>ประวัติการเชื่อมต่อกับเซิร์ฟเวอร์</h2>
          <button
            type="button"
            class="slim"
            :disabled="loading"
            :aria-busy="loading || undefined"
            @click="load()"
          >
            <i v-if="loading" class="bi bi-arrow-repeat animate-spin" aria-hidden="true" />
            รีเฟรช
          </button>
        </div>

        <p v-if="error" role="alert" class="notice errorNotice">{{ error }}</p>
        <p v-if="loading && !history" role="status" class="note loading-note">กำลังโหลดประวัติ…</p>
        <template v-else-if="history?.sample_count">
          <dl class="stats-grid">
            <div class="stat">
              <dt>ตอบกลับ</dt>
              <dd>{{ history.sample_count }} ครั้ง</dd>
            </div>
            <div class="stat">
              <dt>ตอบช้า</dt>
              <dd>{{ history.late_count }} ครั้ง</dd>
            </div>
            <div class="stat">
              <dt>ปิงเฉลี่ย</dt>
              <dd>{{ Math.round(history.avg_rtt_ms ?? 0) }} ms</dd>
            </div>
            <div class="stat">
              <dt>ปิงสูงสุด</dt>
              <dd>{{ history.max_rtt_ms }} ms</dd>
            </div>
          </dl>

          <div class="table-wrap">
            <table class="history-table">
              <thead>
                <tr>
                  <th scope="col">เวลา</th>
                  <th scope="col">ปิง</th>
                  <th scope="col">ความแกว่ง</th>
                  <th scope="col">หน้าเว็บ</th>
                  <th scope="col">ข้อมูลในเครื่อง</th>
                  <th scope="col">การตอบกลับ</th>
                </tr>
              </thead>
              <tbody>
                <tr v-for="sample in history.items" :key="sample.id">
                  <td>{{ attendanceTime(sample.observed_at) }}</td>
                  <td class="numeric">{{ sample.rtt_ms }} ms</td>
                  <td class="numeric">{{ Math.round(sample.jitter_ms) }} ms</td>
                  <td>{{ sample.visibility === 'visible' ? 'กำลังแสดง' : 'อยู่เบื้องหลัง' }}</td>
                  <td>{{ sample.cache_ok ? 'ครบ' : 'ยังไม่ครบ' }}</td>
                  <td :class="{ late: sample.late }">{{ sample.late ? 'ช้า' : 'ตามเวลา' }}</td>
                </tr>
              </tbody>
            </table>
          </div>

          <button
            v-if="history.next_before"
            type="button"
            class="full mt"
            :disabled="loading"
            :aria-busy="loading || undefined"
            @click="load(history.next_before)"
          >
            <i v-if="loading" class="bi bi-arrow-repeat animate-spin" aria-hidden="true" />
            ดูข้อมูลก่อนหน้า
          </button>
        </template>
        <p v-else-if="history && !error" class="empty">ยังไม่มีผลวัดปิงในรอบนี้</p>
      </section>
    </div>
  </AppModal>
</template>

<style scoped>
.network-modal {
  padding-bottom: 4px;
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
.live-line {
  margin: 12px 0 0;
  padding-top: 10px;
  border-top: 1px solid var(--line);
}
.live-line strong {
  color: var(--ink);
}
.history-head {
  flex-wrap: wrap;
  height: auto;
  row-gap: 6px;
  margin-bottom: 4px;
}
.history-head h2 {
  margin: 0;
}
.history-card .notice,
.history-card .loading-note {
  margin: 10px 0 0;
}
.history-card .notice.errorNotice {
  background: #fdecee;
  color: var(--red);
}
.stats-grid {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 1px;
  margin: 10px 0 0;
  border: 1px solid var(--line);
  border-radius: 12px;
  background: var(--line);
  overflow: hidden;
}
.stat {
  background: #fff;
  padding: 10px 12px;
}
.stat dt {
  font-size: 13px;
  color: var(--muted);
}
.stat dd {
  margin: 2px 0 0;
  font-size: 18px;
  font-weight: 700;
  line-height: 1.3;
  color: var(--ink);
  font-variant-numeric: tabular-nums;
}
.table-wrap {
  max-width: 100%;
  max-height: 320px;
  margin-top: 12px;
  overflow: auto;
  overscroll-behavior: contain;
  border: 1px solid var(--line);
  border-radius: 10px;
}
.history-table {
  width: 100%;
  border-collapse: collapse;
  text-align: left;
  font-size: 14px;
}
.history-table thead {
  position: sticky;
  top: 0;
  z-index: 1;
  background: var(--paper);
  color: var(--muted);
}
.history-table th {
  padding: 9px 10px;
  font-size: 13px;
  font-weight: 600;
  white-space: nowrap;
  border-bottom: 1px solid var(--line);
}
.history-table td {
  padding: 9px 10px;
  white-space: nowrap;
  border-bottom: 1px solid var(--line);
  color: var(--ink);
}
.history-table tbody tr:last-child td {
  border-bottom: 0;
}
.history-table td.numeric {
  font-variant-numeric: tabular-nums;
}
.history-table td.late {
  color: var(--amber);
  font-weight: 600;
}
@media (min-width: 600px) {
  .stats-grid {
    grid-template-columns: repeat(4, minmax(0, 1fr));
  }
}
</style>
