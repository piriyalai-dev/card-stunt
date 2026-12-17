<script setup lang="ts">
import { onBeforeUnmount, watch, ref } from 'vue'
import AppButton from '@/components/ui/AppButton.vue'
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
    <div v-if="member" class="space-y-4">
      <dl class="grid grid-cols-1 gap-3 rounded-control bg-canvas p-3 text-sm sm:grid-cols-2">
        <div>
          <dt class="text-ink-2">พบการเข้าเว็บครั้งแรกในรอบ</dt>
          <dd class="font-medium text-ink-1">{{ attendanceTime(member.first_seen_at) }}</dd>
        </div>
        <div>
          <dt class="text-ink-2">ติดต่อครั้งล่าสุด</dt>
          <dd class="font-medium text-ink-1">{{ attendanceTime(member.last_seen_at) }}</dd>
        </div>
      </dl>
      <p v-if="liveStatus" class="text-sm text-ink-2">
        การเชื่อมต่อขณะนี้ <strong>{{ liveStatus }}</strong>
        <span v-if="liveRtt != null"> · {{ liveRtt }} ms</span>
      </p>
      <div class="flex flex-wrap items-center justify-between gap-2">
        <h3 class="font-semibold text-ink-1">ประวัติการเชื่อมต่อกับเซิร์ฟเวอร์</h3>
        <AppButton variant="secondary" size="lg" :loading="loading" @click="load()">รีเฟรช</AppButton>
      </div>
      <p v-if="error" role="alert" class="text-sm text-danger">{{ error }}</p>
      <p v-if="loading && !history" role="status" class="text-sm text-ink-2">กำลังโหลดประวัติ…</p>
      <template v-else-if="history?.sample_count">
        <dl class="grid grid-cols-2 gap-3 text-sm sm:grid-cols-4">
          <div><dt class="text-ink-2">ตอบกลับ</dt><dd>{{ history.sample_count }} ครั้ง</dd></div>
          <div><dt class="text-ink-2">ตอบช้า</dt><dd>{{ history.late_count }} ครั้ง</dd></div>
          <div><dt class="text-ink-2">ปิงเฉลี่ย</dt><dd>{{ Math.round(history.avg_rtt_ms ?? 0) }} ms</dd></div>
          <div><dt class="text-ink-2">ปิงสูงสุด</dt><dd>{{ history.max_rtt_ms }} ms</dd></div>
        </dl>
        <div class="max-h-80 max-w-full overflow-auto">
          <table class="w-full whitespace-nowrap text-left text-sm">
            <thead class="sticky top-0 bg-canvas text-ink-2">
              <tr>
                <th scope="col" class="p-2">เวลา</th>
                <th scope="col" class="p-2">ปิง</th>
                <th scope="col" class="p-2">ความแกว่ง</th>
                <th scope="col" class="p-2">หน้าเว็บ</th>
                <th scope="col" class="p-2">ข้อมูลในเครื่อง</th>
                <th scope="col" class="p-2">การตอบกลับ</th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="sample in history.items" :key="sample.id" class="border-b border-line">
                <td class="p-2">{{ attendanceTime(sample.observed_at) }}</td>
                <td class="p-2 tabular-nums">{{ sample.rtt_ms }} ms</td>
                <td class="p-2 tabular-nums">{{ Math.round(sample.jitter_ms) }} ms</td>
                <td class="p-2">{{ sample.visibility === 'visible' ? 'กำลังแสดง' : 'อยู่เบื้องหลัง' }}</td>
                <td class="p-2">{{ sample.cache_ok ? 'ครบ' : 'ยังไม่ครบ' }}</td>
                <td class="p-2" :class="{ 'text-warn': sample.late }">{{ sample.late ? 'ช้า' : 'ตามเวลา' }}</td>
              </tr>
            </tbody>
          </table>
        </div>
        <AppButton
          v-if="history.next_before" variant="secondary" size="lg" :loading="loading" @click="load(history.next_before)"
        >
          ดูข้อมูลก่อนหน้า
        </AppButton>
      </template>
      <p v-else-if="history && !error" class="text-sm text-ink-2">ยังไม่มีผลวัดปิงในรอบนี้</p>
    </div>
  </AppModal>
</template>
