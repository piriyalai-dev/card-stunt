<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { RouterLink, useRoute, useRouter } from 'vue-router'
import PixelIcon from '@/components/pixel/PixelIcon.vue'
import PixelTitle from '@/components/pixel/PixelTitle.vue'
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
  <div class="pixel-ref attendance-page">
    <PixelTitle title="เช็กชื่อรายรอบ">
      <template v-if="canManage && data && data.active_round_id === null" #actions>
        <button type="button" class="primary" :disabled="starting" @click="startRound">
          {{ starting ? 'กำลังเริ่ม…' : 'เพิ่มรอบเช็กชื่อ' }}
        </button>
      </template>
    </PixelTitle>

    <p class="note attendance-lead">
      เลือกรอบเพื่อดูผังแสตน ผลย้อนหลัง และส่งออก Excel · ข้อมูลของแต่ละรอบถูกบันทึก ณ เวลาที่เปิดรอบ
    </p>

    <div v-if="error || startError" role="alert" class="notice error-notice">
      <p>{{ startError || error }}</p>
      <button v-if="error && !data" type="button" class="mt" @click="refresh">ลองใหม่</button>
    </div>

    <section v-if="!data && !error" class="card" role="status">
      <p class="note">กำลังโหลดรอบเช็กชื่อ…</p>
    </section>

    <template v-if="data">
      <div v-if="before !== null" class="row back-row">
        <RouterLink :to="{ name: 'event-attendance' }" class="text back-link">
          <PixelIcon name="left" />กลับรายการล่าสุด
        </RouterLink>
        <RouterLink
          v-if="data.active_round_id !== null"
          :to="roundRoute(data.active_round_id)"
          class="text"
        >
          ดูรอบที่กำลังเปิด<PixelIcon name="right" />
        </RouterLink>
      </div>

      <section v-if="!data.items.length && !error" class="card empty-card">
        <div class="cardhead">
          <h2>{{ before === null ? 'ยังไม่มีรอบเช็กชื่อ' : 'ไม่มีรอบเก่ากว่านี้' }}</h2>
          <span v-if="before === null" class="pill">ยังไม่เริ่ม</span>
        </div>
        <p v-if="before === null && canManage" class="note">
          กดเพิ่มรอบเช็กชื่อเพื่อเริ่มนับการเข้าเว็บจากเวลาปัจจุบัน
        </p>
        <p v-else-if="before === null" class="note">
          ยังไม่มีผู้ดูแลเริ่มรอบเช็กชื่อสำหรับงานนี้
        </p>
        <p v-else class="note">รอบที่แสดงอยู่เป็นรอบเก่าสุดที่มีในระบบแล้ว</p>
      </section>

      <section v-else-if="data.items.length" class="card rounds-card" aria-label="รายการรอบเช็กชื่อ">
        <div class="cardhead">
          <h2>ประวัติรอบเช็กชื่อ</h2>
          <span class="small">{{ data.items.length }} รอบ</span>
        </div>
        <div class="round-list">
          <RouterLink
            v-for="round in data.items"
            :key="round.id"
            :to="roundRoute(round.id)"
            class="item round-row"
          >
            <span class="round-date">
              <PixelIcon name="clock" />
            </span>
            <span class="grow">
              <b>{{ attendanceTime(round.started_at) }}</b>
              <small v-if="round.ended_at">สิ้นสุด {{ attendanceTime(round.ended_at) }}</small>
              <small v-else>กำลังเปิดรับการเข้าเว็บจากอุปกรณ์</small>
            </span>
            <span v-if="round.ended_at" class="pill">สิ้นสุดแล้ว</span>
            <span v-else class="pill yes">กำลังเช็กชื่อ</span>
            <span class="chev"><PixelIcon name="right" /></span>
          </RouterLink>
        </div>
      </section>

      <RouterLink
        v-if="data.next_before !== null"
        :to="{ name: 'event-attendance', query: { before: data.next_before } }"
        class="text more-link"
      >
        ดูรอบเก่ากว่า<PixelIcon name="right" />
      </RouterLink>
    </template>
  </div>
</template>

<style scoped>
.attendance-page {
  display: grid;
  gap: 2px;
}
.attendance-lead {
  margin: 0 0 12px;
}
.error-notice {
  display: grid;
  gap: 4px;
  justify-items: start;
  background: #fff0f2;
  color: var(--red);
}
.error-notice p {
  margin: 0;
}
.back-row {
  gap: 16px;
  margin-bottom: 12px;
}
.back-row .text,
.more-link {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  text-decoration: none;
  min-height: 44px;
}
.rounds-card {
  padding-inline: var(--pad);
}
.round-list {
  display: grid;
}
.round-row {
  text-decoration: none;
  color: inherit;
  gap: 12px;
  min-height: 68px;
  padding: 10px 4px;
  margin-inline: -4px;
  border-radius: 10px;
}
.round-row:hover {
  background: #f7f8fa;
}
.round-date {
  width: 44px;
  height: 44px;
  border-radius: 10px;
  background: var(--paper);
  display: grid;
  place-items: center;
  color: #526071;
  flex: none;
}
.round-row b {
  font-size: 15px;
  line-height: 1.4;
}
.round-row small {
  font-size: 13px;
}
.more-link {
  justify-self: start;
  text-decoration: none;
  margin-top: 10px;
}
@media (max-width: 600px) {
  .round-row .pill {
    font-size: 12px;
    padding: 3px 6px;
  }
  .round-row .chev {
    display: none;
  }
}
@media (max-width: 359px) {
  .round-row {
    gap: 8px;
  }
  .round-date {
    width: 38px;
    height: 38px;
  }
}
</style>
