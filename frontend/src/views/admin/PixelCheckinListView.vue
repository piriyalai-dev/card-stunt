<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { RouterLink, useRoute, useRouter } from 'vue-router'
import PixelIcon from '@/components/pixel/PixelIcon.vue'
import CheckinRoundList from '@/components/checkin/CheckinRoundList.vue'
import { listCheckinRounds, type CheckinRoundListItem } from '@/services/checkin'

const route = useRoute()
const router = useRouter()
const eventId = computed(() => Number(route.params.eventId))

const rounds = ref<CheckinRoundListItem[]>([])
const loading = ref(true)
const error = ref('')

async function load() {
  loading.value = true
  error.value = ''
  try {
    rounds.value = await listCheckinRounds(eventId.value)
  } catch (e) {
    const detail = (e as { response?: { data?: { detail?: unknown } } })?.response?.data?.detail
    error.value = typeof detail === 'string' ? detail : 'โหลดรายการรอบไม่สำเร็จ'
    rounds.value = []
  } finally {
    loading.value = false
  }
}

onMounted(async () => {
  const legacy = Number(route.query.round)
  if (Number.isInteger(legacy) && legacy > 0) {
    await router.replace({
      name: 'event-checkin-round',
      params: { eventId: eventId.value, roundId: legacy },
      query: { ...route.query, round: undefined },
    })
    return
  }
  await load()
})
</script>

<template>
  <div class="final-checkin-list">
    <div class="row between title">
      <RouterLink
        :to="{ name: 'event-roster', params: { eventId }, query: { tab: 'checkin' } }"
        class="smallbtn"
        aria-label="กลับหน้าคนและที่นั่ง"
      >
        <PixelIcon name="left" />
      </RouterLink>
      <h1 class="grow">เช็กชื่อ</h1>
    </div>
    <p class="muted intro">เลือกรอบเพื่อเข้าไปเช็กชื่อตามห้อง ตามหลัก และดูสรุปยอด</p>

    <CheckinRoundList
      :event-id="eventId"
      :rounds="rounds"
      :loading="loading"
      :error="error"
      @changed="load"
    />
  </div>
</template>

<style scoped>
.final-checkin-list{max-width:1012px;margin:auto;padding:6px 16px 96px;color:#192332;font:15px/1.5 Arial,"Noto Sans Thai",Tahoma,sans-serif;--m:#606d7c;--l:#e4e7eb}
.final-checkin-list *{box-sizing:border-box}
.row{display:flex;align-items:center;gap:10px}
.between{justify-content:space-between}
.grow{min-width:0;flex:1}
.title{margin-bottom:6px}
.title .smallbtn{margin-left:-8px;min-width:48px;min-height:48px;display:inline-flex;align-items:center;justify-content:center;color:inherit;background:none;border:none;text-decoration:none;cursor:pointer}
.title svg{width:20px;height:20px}
h1{margin:0;font-size:23px;letter-spacing:-.4px}
.muted{color:var(--m);font-size:14px}
.intro{margin:0 0 8px}
@media(min-width:800px){.final-checkin-list{padding-bottom:24px}}
</style>
