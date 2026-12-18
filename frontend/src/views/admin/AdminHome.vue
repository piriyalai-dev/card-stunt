<script setup lang="ts">
import { computed, onMounted, reactive, ref } from 'vue'
import { useRouter } from 'vue-router'
import AppCredits from '@/components/AppCredits.vue'
import PixelIcon from '@/components/pixel/PixelIcon.vue'
import PixelTitle from '@/components/pixel/PixelTitle.vue'
import StagingBanner from '@/components/StagingBanner.vue'
import { EVENT_STATUS } from '@/constants/status'
import { errorMessage, formatDate, formatNumber } from '@/lib/format'
import * as eventsService from '@/services/events'
import { useAuthStore } from '@/stores/auth'
import type { EventCreate, EventOut, EventStatus } from '@/types/domain'

const authStore = useAuthStore()
const router = useRouter()

const events = ref<EventOut[]>([])
const loading = ref(true)
const error = ref('')
const filter = ref<'all' | EventStatus>('all')
const search = ref('')

const canManage = computed(() => authStore.hasPermission('MANAGE_EVENTS'))

const statusOptions = (Object.keys(EVENT_STATUS) as EventStatus[]).map((key) => ({
  key,
  ...EVENT_STATUS[key],
}))

const filtered = computed(() => {
  const q = search.value.trim().toLowerCase()
  return events.value
    .filter((e) => filter.value === 'all' || e.status === filter.value)
    .filter((e) => !q || e.name.toLowerCase().includes(q) || e.slug.toLowerCase().includes(q))
})

const counts = computed(() => ({
  total: events.value.length,
  active: events.value.filter((e) => e.status === 'active').length,
  published: events.value.filter((e) => e.published_version > 0).length,
}))

async function load() {
  loading.value = true
  error.value = ''
  try {
    events.value = await eventsService.listEvents()
  } catch (e) {
    error.value = errorMessage(e)
  } finally {
    loading.value = false
  }
}

onMounted(() => {
  load()
})

// ── สร้างงานใหม่ ──────────────────────────────────────────────────
const showCreate = ref(false)
const saving = ref(false)
const formError = ref('')
const form = reactive<EventCreate>({
  name: '',
  slug: '',
  description: '',
  event_date: '',
})

function openCreate() {
  form.name = ''
  form.slug = ''
  form.description = ''
  form.event_date = ''
  formError.value = ''
  showCreate.value = true
}

async function submitCreate() {
  if (!form.name.trim()) {
    formError.value = 'ต้องใส่ชื่องาน'
    return
  }
  saving.value = true
  formError.value = ''
  try {
    const created = await eventsService.createEvent({
      name: form.name.trim(),
      slug: form.slug?.trim() || null,
      description: form.description?.trim() || null,
      event_date: form.event_date || null,
    })
    showCreate.value = false
    await router.push({ name: 'event-overview', params: { eventId: created.id } })
  } catch (e) {
    formError.value = errorMessage(e)
  } finally {
    saving.value = false
  }
}

function openEvent(event: EventOut) {
  router.push({ name: 'event-overview', params: { eventId: event.id } })
}
</script>

<template>
  <!--
    🔻 ดันเครดิตท้ายหน้าให้ติดขอบล่างเสมอ แม้ตอนยังไม่มีงาน (empty state)
    `6rem` = top bar 56px + `py-5` ของ DashboardLayout (40px) · `lg:` ไม่มี top bar ⇒ 2.5rem
    ⚠️ ค่าพวกนี้ต้องขยับตามถ้า DashboardLayout เปลี่ยนความสูง top bar / padding
  -->
  <div class="pixel-ref adminHome flex min-h-[calc(100dvh-6rem)] flex-col lg:min-h-[calc(100dvh-2.5rem)]">
    <StagingBanner />

    <!-- Header: ชื่อหน้า + CTA -->
    <PixelTitle title="งานทั้งหมด">
      <template v-if="canManage" #actions>
        <button type="button" class="primary slim" @click="openCreate">
          <PixelIcon name="plus" />สร้างงานใหม่
        </button>
      </template>
    </PixelTitle>

    <p class="small adminGreeting">
      สวัสดี {{ authStore.displayName }}
      <span v-if="!loading && events.length > 0">
        · {{ formatNumber(counts.total) }} งาน · ใช้งาน {{ formatNumber(counts.active) }} · เผยแพร่ {{ formatNumber(counts.published) }}
      </span>
    </p>

    <!-- ค้นหา + ฟิลเตอร์สถานะ -->
    <div class="adminFilters">
      <label class="search adminSearch">
        <PixelIcon name="search" />
        <input
          v-model="search"
          type="search"
          placeholder="ค้นหาชื่องาน…"
        />
      </label>
      <div class="tabs adminTabs no-scrollbar">
        <button
          type="button"
          :aria-pressed="filter === 'all'"
          :class="{ selected: filter === 'all' }"
          @click="filter = 'all'"
        >
          ทั้งหมด <span>{{ events.length }}</span>
        </button>
        <button
          v-for="opt in statusOptions"
          :key="opt.key"
          type="button"
          :aria-pressed="filter === opt.key"
          :class="{ selected: filter === opt.key }"
          @click="filter = opt.key"
        >
          {{ opt.label }} <span>{{ events.filter((e) => e.status === opt.key).length }}</span>
        </button>
      </div>
    </div>

    <p v-if="error" class="notice errorNotice">
      {{ error }}
    </p>

    <!-- ฟอร์มสร้างงาน -->
    <section v-if="showCreate" class="card createCard">
      <h2>สร้างงานใหม่</h2>
      <form class="createForm" @submit.prevent="submitCreate">
        <div class="formField formField--full">
          <label class="fieldLabel" for="event-name">ชื่องาน</label>
          <input id="event-name" v-model="form.name" placeholder="เช่น กีฬาสี 69" required />
        </div>
        <div class="formField">
          <label class="fieldLabel" for="event-slug">slug (ไม่บังคับ)</label>
          <input id="event-slug" v-model="form.slug" placeholder="สร้างจากชื่องานถ้าเว้นว่าง" />
        </div>
        <div class="formField">
          <label class="fieldLabel" for="event-date">วันที่จัดงาน</label>
          <input id="event-date" v-model="form.event_date" type="date" />
        </div>
        <div class="formField formField--full">
          <label class="fieldLabel" for="event-desc">รายละเอียด</label>
          <textarea id="event-desc" v-model="form.description" rows="2"></textarea>
        </div>
        <p v-if="formError" class="formError formField--full">{{ formError }}</p>
        <div class="row formActions formField--full">
          <button type="submit" class="primary" :disabled="saving" :aria-busy="saving || undefined">
            <i v-if="saving" class="bi bi-arrow-repeat animate-spin" aria-hidden="true" />
            สร้างงาน
          </button>
          <button type="button" @click="showCreate = false">ยกเลิก</button>
        </div>
      </form>
    </section>

    <!-- รายการงาน -->
    <div v-if="loading" class="eventGrid">
      <div v-for="n in 2" :key="n" class="card skeletonCard skeleton-shimmer" aria-hidden="true" />
    </div>

    <div v-else-if="filtered.length === 0" class="card">
      <div class="empty">
        <p class="emptyTitle">
          {{ events.length === 0 ? 'ยังไม่มีงาน' : search.trim() ? 'ไม่พบงานที่ค้นหา' : 'ไม่มีงานในสถานะนี้' }}
        </p>
        <p class="small">
          {{ events.length === 0 ? 'สร้างงานแรก แล้วตั้งค่าแสตน/ชุดสี/ฉากได้เลย' : 'ลองล้างคำค้นหาหรือเลือกฟิลเตอร์อื่น' }}
        </p>
        <button v-if="canManage && events.length === 0" type="button" class="primary slim mt" @click="openCreate">
          สร้างงานแรก
        </button>
      </div>
    </div>

    <div v-else class="eventGrid">
      <button
        v-for="event in filtered"
        :key="event.id"
        type="button"
        class="eventCard"
        @click="openEvent(event)"
      >
        <span class="grow eventMain">
          <span class="between eventTop">
            <b class="eventName">{{ event.name }}</b>
            <span
              class="pill eventStatus"
              :class="{ yes: event.status === 'active', warn: event.status === 'archived' }"
            >
              {{ EVENT_STATUS[event.status].label }}
            </span>
          </span>
          <span class="eventMeta">
            <PixelIcon name="clock" />
            <span>{{ formatDate(event.event_date) }}</span>
          </span>
          <span class="eventState">
            <span v-if="event.published_version > 0" class="pill yes">เผยแพร่แล้ว</span>
            <span v-else class="pill">ยังไม่เผยแพร่</span>
          </span>
        </span>
        <span class="chev"><PixelIcon name="right" /></span>
      </button>
    </div>

    <!-- เครดิตท้ายหน้าแบบมินิมอล — `mt-auto` ดันลงขอบล่างเมื่อเนื้อหาสั้น -->
    <div class="mt-auto pt-8 pb-5">
      <AppCredits />
    </div>
  </div>
</template>

<style scoped>
.adminHome > .title {
  margin-bottom: 6px;
}
.adminGreeting {
  margin: 0 0 14px;
  overflow-wrap: anywhere;
}
.adminFilters {
  display: flex;
  flex-wrap: wrap;
  align-items: flex-end;
  gap: 8px 14px;
  margin-bottom: 16px;
}
.adminSearch {
  flex: 1 1 220px;
  min-width: 0;
  max-width: 320px;
}
.adminSearch input {
  flex: 1;
  min-width: 0;
}
.adminHome .adminTabs {
  flex: 1 1 320px;
  min-width: 0;
  margin: 0;
  overflow-x: auto;
}
.adminHome .adminTabs button {
  flex: none;
  white-space: nowrap;
}
.adminHome .notice.errorNotice {
  background: #fdecee;
  color: #a51d36;
  margin: 10px 0 14px;
}
.createCard {
  margin-bottom: 16px;
}
.createForm {
  display: grid;
  grid-template-columns: 1fr;
  gap: 12px;
}
@media (min-width: 640px) {
  .createForm {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }
}
.formField {
  min-width: 0;
}
.formField--full {
  grid-column: 1 / -1;
}
.fieldLabel {
  display: block;
  margin-bottom: 4px;
  font-size: 13px;
  font-weight: 600;
  color: var(--muted);
}
.createForm textarea {
  width: 100%;
  min-height: 76px;
  padding: 10px 14px;
  border-radius: 10px;
  border: 1px solid #d8dde4;
  background: white;
  resize: vertical;
}
.formError {
  color: #a51d36;
  font-size: 14px;
}
.formActions {
  gap: 8px;
}
.eventGrid {
  display: grid;
  grid-template-columns: 1fr;
  gap: 12px;
}
@media (min-width: 720px) {
  .eventGrid {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }
}
.skeletonCard {
  min-height: 128px;
}
.eventCard {
  display: flex;
  align-items: center;
  justify-content: flex-start;
  gap: 12px;
  width: 100%;
  min-height: 0;
  padding: 16px 18px;
  border: 1px solid var(--line);
  border-radius: 16px;
  background: white;
  box-shadow: 0 2px 3px #13244102;
  text-align: left;
  font-weight: 400;
}
@media (max-width: 960px) {
  .eventCard {
    border-radius: 14px;
    padding: 14px;
  }
}
@media (hover: hover) {
  .eventCard:hover {
    background: white;
    border-color: #c7ced8;
  }
}
.eventMain {
  display: flex;
  flex-direction: column;
  align-items: stretch;
  gap: 8px;
}
.eventCard .eventTop {
  align-items: flex-start;
  gap: 10px;
}
.eventStatus {
  flex: none;
}
.eventName {
  font-size: 17px;
  line-height: 1.4;
  font-weight: 700;
  color: var(--ink);
  overflow-wrap: anywhere;
}
.eventMeta {
  display: flex;
  align-items: center;
  gap: 6px;
  font-size: 14px;
  color: var(--muted);
}
.eventMeta svg {
  width: 16px;
  height: 16px;
}
.eventState {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 6px;
}
.eventCard .chev {
  margin-left: auto;
}
.emptyTitle {
  margin-bottom: 4px;
  font-size: 16px;
  font-weight: 700;
  color: var(--ink);
}
@media (max-width: 640px) {
  .adminSearch {
    flex-basis: 100%;
    max-width: none;
  }
}
</style>
