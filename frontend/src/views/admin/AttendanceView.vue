<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { RouterLink, useRoute, useRouter } from 'vue-router'
import AppButton from '@/components/ui/AppButton.vue'
import AppCard from '@/components/ui/AppCard.vue'
import PageHeader from '@/components/ui/PageHeader.vue'
import { attendanceTime } from '@/lib/attendance'
import { errorMessage } from '@/lib/format'
import { fetchAttendanceRounds, startAttendanceRound } from '@/services/attendance'
import { useAuthStore } from '@/stores/auth'
import type { AttendanceRounds } from '@/types/attendance'

const route = useRoute()
const router = useRouter()
const auth = useAuthStore()
const eventId = computed(() => Number(route.params.eventId))
const canManage = computed(() => auth.hasPermission('CONTROL_LIVE'))
const before = computed(() => {
  const value = Number(route.query.before)
  return Number.isSafeInteger(value) && value > 0 ? value : null
})
const data = ref<AttendanceRounds | null>(null)
const error = ref('')
const startError = ref('')
const starting = ref(false)
let request: AbortController | undefined
let timer: number | undefined

function roundRoute(roundId: number) {
  return {
    name: 'event-attendance-round',
    params: { eventId: eventId.value, roundId },
    query: before.value === null ? {} : { before: before.value },
  }
}

async function refresh(): Promise<void> {
  request?.abort()
  const controller = new AbortController()
  request = controller
  try {
    const result = await fetchAttendanceRounds(eventId.value, before.value, controller.signal)
    if (controller.signal.aborted) return
    data.value = result
    error.value = ''
  } catch (err) {
    if (!controller.signal.aborted) error.value = errorMessage(err)
  } finally {
    if (request === controller) request = undefined
  }
}

async function startRound(): Promise<void> {
  if (starting.value) return
  starting.value = true
  startError.value = ''
  const id = eventId.value
  try {
    const round = await startAttendanceRound(id)
    if (route.name === 'event-attendance' && eventId.value === id) await router.push(roundRoute(round.id))
  } catch (err) {
    if (route.name === 'event-attendance' && eventId.value === id) {
      startError.value = errorMessage(err)
      void refresh()
    }
  } finally {
    starting.value = false
  }
}

watch([eventId, before], () => {
  data.value = null
  error.value = ''
  void refresh()
}, { immediate: true })
onMounted(() => {
  timer = window.setInterval(() => {
    if (!document.hidden && !starting.value && !request) void refresh()
  }, 5000)
})
onBeforeUnmount(() => {
  request?.abort()
  window.clearInterval(timer)
})
</script>

<template>
  <div class="min-w-0 space-y-5">
    <PageHeader title="เช็กชื่อรายรอบ" description="เลือกรอบเพื่อดูผังแสตน ผลย้อนหลัง และส่งออก Excel">
      <template v-if="canManage && data && data.active_round_id === null" #actions>
        <AppButton size="lg" :loading="starting" @click="startRound">เพิ่มรอบเช็กชื่อ</AppButton>
      </template>
    </PageHeader>

    <div v-if="error || startError" role="alert" class="space-y-2 rounded-control bg-danger-soft p-3 text-sm text-danger">
      <p>{{ startError || error }}</p>
      <AppButton v-if="error && !data" variant="secondary" size="lg" @click="refresh">ลองใหม่</AppButton>
    </div>
    <p v-if="!data && !error" role="status" class="text-sm text-ink-2">กำลังโหลดรอบเช็กชื่อ…</p>

    <template v-if="data">
      <div v-if="before !== null" class="flex flex-wrap gap-2">
        <AppButton variant="secondary" size="lg" :to="{ name: 'event-attendance' }">กลับรายการล่าสุด</AppButton>
        <AppButton
          v-if="data.active_round_id !== null"
          variant="secondary" size="lg" :to="roundRoute(data.active_round_id)"
        >
          ดูรอบที่กำลังเปิด
        </AppButton>
      </div>

      <AppCard v-if="!data.items.length && !error">
        <p class="font-semibold">{{ before === null ? 'ยังไม่มีรอบเช็กชื่อ' : 'ไม่มีรอบเก่ากว่านี้' }}</p>
        <p v-if="before === null && canManage" class="mt-1 text-sm text-ink-2">
          กดเพิ่มรอบเช็กชื่อเพื่อเริ่มนับการเข้าเว็บจากเวลาปัจจุบัน
        </p>
      </AppCard>

      <ul v-else-if="data.items.length" class="divide-y divide-line overflow-hidden rounded-card border border-line bg-surface">
        <li v-for="round in data.items" :key="round.id">
          <RouterLink
            :to="roundRoute(round.id)"
            class="flex min-h-[56px] items-center justify-between gap-3 px-4 py-3 focus-visible:outline focus-visible:-outline-offset-2 focus-visible:outline-selection hover:bg-canvas"
          >
            <span class="min-w-0">
              <span class="block font-semibold text-ink-1">{{ attendanceTime(round.started_at) }}</span>
              <span v-if="round.ended_at" class="block text-sm text-ink-2">สิ้นสุด {{ attendanceTime(round.ended_at) }}</span>
            </span>
            <span class="flex shrink-0 items-center gap-2 text-sm">
              <span v-if="round.ended_at" class="rounded-control bg-canvas px-2 py-1 text-ink-2">สิ้นสุดแล้ว</span>
              <span v-else class="rounded-control bg-ok-soft px-2 py-1 font-semibold text-ok-strong">กำลังเช็กชื่อ</span>
              <i class="bi bi-chevron-right text-ink-2" aria-hidden="true" />
            </span>
          </RouterLink>
        </li>
      </ul>

      <AppButton
        v-if="data.next_before !== null"
        variant="secondary"
        size="lg"
        :to="{ name: 'event-attendance', query: { before: data.next_before } }"
      >
        ดูรอบเก่ากว่า
      </AppButton>
    </template>
  </div>
</template>
