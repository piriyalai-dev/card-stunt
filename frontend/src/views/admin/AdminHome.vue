<script setup lang="ts">
import { computed, onMounted, reactive, ref } from 'vue'
import { RouterLink, useRouter } from 'vue-router'
import AppCredits from '@/components/AppCredits.vue'
import AppButton from '@/components/ui/AppButton.vue'
import AppCard from '@/components/ui/AppCard.vue'
import AppChip from '@/components/ui/AppChip.vue'
import AppEmptyState from '@/components/ui/AppEmptyState.vue'
import StagingBanner from '@/components/StagingBanner.vue'
import { EVENT_STATUS } from '@/constants/status'
import { errorMessage, formatDate, formatNumber } from '@/lib/format'
import * as eventsService from '@/services/events'
import * as housesService from '@/services/houses'
import { useAuthStore } from '@/stores/auth'
import type { EventCreate, EventOut, EventStatus, House } from '@/types/domain'

const authStore = useAuthStore()
const router = useRouter()

const events = ref<EventOut[]>([])
const loading = ref(true)
const error = ref('')
const filter = ref<'all' | EventStatus>('all')

const canManage = computed(() => authStore.hasPermission('MANAGE_EVENTS'))
const canViewRosters = computed(() => authStore.hasPermission('VIEW_ROSTERS'))

const statusOptions = (Object.keys(EVENT_STATUS) as EventStatus[]).map((key) => ({
  key,
  ...EVENT_STATUS[key],
}))

const filtered = computed(() =>
  filter.value === 'all' ? events.value : events.value.filter((e) => e.status === filter.value),
)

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

const houses = ref<House[]>([])

async function loadHouses() {
  if (!canManage.value) return
  try {
    houses.value = await housesService.listHouses()
  } catch {
    houses.value = []
  }
}

onMounted(() => {
  load()
  loadHouses()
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
  project_mode: 'card_stunt',
  house_id: null,
})

function openCreate() {
  form.name = ''
  form.slug = ''
  form.description = ''
  form.event_date = ''
  form.project_mode = 'card_stunt'
  form.house_id = null
  formError.value = ''
  showCreate.value = true
  loadHouses()
}

async function submitCreate() {
  if (!form.name.trim()) {
    formError.value = 'ต้องใส่ชื่องาน'
    return
  }
  if (form.project_mode === 'cheering_stand' && !form.house_id) {
    formError.value = 'โหมดแสตนเชียร์ต้องเลือกคณะสี'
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
      project_mode: form.project_mode,
      house_id: form.project_mode === 'cheering_stand' ? form.house_id : null,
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
  <div class="flex min-h-[calc(100dvh-6rem)] flex-col lg:min-h-[calc(100dvh-2.5rem)]">
    <StagingBanner />

    <!-- Header: ชื่อหน้า + CTA บรรทัดเดียวกัน -->
    <div class="mb-5 flex items-center justify-between gap-3">
      <div class="min-w-0">
        <h2 class="text-title-l font-bold text-ink-1">แดชบอร์ด</h2>
        <p class="mt-0.5 truncate text-sm text-ink-2">สวัสดี {{ authStore.displayName }}</p>
      </div>
      <AppButton v-if="canManage" @click="openCreate">
        <template #icon><i class="bi bi-plus-lg" aria-hidden="true" /></template>
        สร้างงานใหม่
      </AppButton>
    </div>

    <!-- ทางลัด: จัดนักเรียน / ที่นั่งแสตน (หน้าที่ใช้บ่อยที่สุดช่วงเตรียมงาน) -->
    <RouterLink
      v-if="canViewRosters"
      :to="{ name: 'staff-seats' }"
      class="mb-4 flex items-center gap-3 rounded-card border border-line bg-surface p-3 transition-colors hover:border-brand/40 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-brand"
    >
      <span class="grid h-10 w-10 shrink-0 place-items-center rounded-control bg-brand-tint text-brand">
        <i class="bi bi-person-check text-xl" aria-hidden="true" />
      </span>
      <span class="min-w-0 flex-1">
        <span class="block font-semibold text-ink-1">จัดการนักเรียน / ที่นั่งแสตน</span>
        <span class="block truncate text-caption text-ink-2">เลือกงาน → เลือกแสตน → ค้นชื่อนักเรียนแล้ววางลงที่นั่ง</span>
      </span>
      <i class="bi bi-chevron-right shrink-0 text-ink-3" aria-hidden="true" />
    </RouterLink>

    <!-- สรุปเร็ว (compact strip) -->
    <div class="mb-4 grid grid-cols-3 gap-2">
      <AppCard class="!px-3 !py-3">
        <div class="text-xl font-bold tabular-nums">{{ formatNumber(counts.total) }}</div>
        <div class="mt-0.5 text-caption text-ink-2">งานทั้งหมด</div>
      </AppCard>
      <AppCard class="!px-3 !py-3">
        <div class="text-xl font-bold tabular-nums text-ok-strong">{{ formatNumber(counts.active) }}</div>
        <div class="mt-0.5 text-caption text-ink-2">กำลังใช้งาน</div>
      </AppCard>
      <AppCard class="!px-3 !py-3">
        <div class="text-xl font-bold tabular-nums">{{ formatNumber(counts.published) }}</div>
        <div class="mt-0.5 text-caption text-ink-2">เคยเผยแพร่</div>
      </AppCard>
    </div>

    <!-- ฟิลเตอร์สถานะ (เลื่อนได้ + fade ขวา) -->
    <div class="relative -mx-4 mb-4 px-4">
      <div class="no-scrollbar flex gap-2 overflow-x-auto py-1">
        <AppChip label="ทั้งหมด" :active="filter === 'all'" :count="events.length" @click="filter = 'all'" />
        <AppChip
          v-for="opt in statusOptions"
          :key="opt.key"
          :label="opt.label"
          :active="filter === opt.key"
          :count="events.filter((e) => e.status === opt.key).length"
          @click="filter = opt.key"
        />
      </div>
      <div
        aria-hidden="true"
        class="pointer-events-none absolute inset-y-0 right-0 w-8 bg-gradient-to-l from-canvas to-transparent"
      />
    </div>

    <p v-if="error" class="mb-4 rounded-control border border-danger/30 bg-danger-soft px-3 py-2 text-caption text-danger">
      {{ error }}
    </p>

    <!-- ฟอร์มสร้างงาน -->
    <AppCard v-if="showCreate" class="mb-5" :padded="true">
      <h3 class="mb-3 font-display text-title-m font-bold">สร้างงานใหม่</h3>
      <form class="grid gap-3 sm:grid-cols-2" @submit.prevent="submitCreate">
        <div class="sm:col-span-2">
          <label class="mb-1 block text-caption font-semibold text-ink-2" for="event-name">ชื่องาน</label>
          <input id="event-name" v-model="form.name" class="field" placeholder="เช่น กีฬาสี 69" required />
        </div>
        <div class="sm:col-span-2">
          <label class="mb-1 block text-caption font-semibold text-ink-2" for="event-mode">ประเภทงาน</label>
          <select id="event-mode" v-model="form.project_mode" class="field">
            <option value="card_stunt">แปรอักษร (Card Stunt)</option>
            <option value="cheering_stand">แสตนเชียร์ (Cheering Stand)</option>
          </select>
        </div>
        <div v-if="form.project_mode === 'cheering_stand'" class="sm:col-span-2">
          <label class="mb-1 block text-caption font-semibold text-ink-2" for="event-house">คณะสี</label>
          <select id="event-house" v-model="form.house_id" class="field">
            <option :value="null" disabled>เลือกคณะสี…</option>
            <option v-for="h in houses" :key="h.id" :value="h.id">{{ h.name }}</option>
          </select>
          <p v-if="houses.length === 0" class="mt-1 text-caption text-ink-3">
            ยังไม่มีคณะสี — สร้างคณะสีก่อนที่หน้า "จัดการคณะสี"
          </p>
        </div>
        <div>
          <label class="mb-1 block text-caption font-semibold text-ink-2" for="event-slug">slug (ไม่บังคับ)</label>
          <input id="event-slug" v-model="form.slug" class="field" placeholder="สร้างจากชื่องานถ้าเว้นว่าง" />
        </div>
        <div>
          <label class="mb-1 block text-caption font-semibold text-ink-2" for="event-date">วันที่จัดงาน</label>
          <input id="event-date" v-model="form.event_date" type="date" class="field" />
        </div>
        <div class="sm:col-span-2">
          <label class="mb-1 block text-caption font-semibold text-ink-2" for="event-desc">รายละเอียด</label>
          <textarea id="event-desc" v-model="form.description" class="field" rows="2" />
        </div>
        <p v-if="formError" class="sm:col-span-2 text-caption text-danger">{{ formError }}</p>
        <div class="flex gap-2 sm:col-span-2">
          <AppButton type="submit" :loading="saving">สร้างงาน</AppButton>
          <AppButton variant="secondary" @click="showCreate = false">ยกเลิก</AppButton>
        </div>
      </form>
    </AppCard>

    <!-- รายการงาน -->
    <div v-if="loading" class="grid gap-3 sm:grid-cols-2">
      <div v-for="n in 2" :key="n" class="h-32 rounded-card border border-line bg-surface skeleton-shimmer" />
    </div>

    <AppEmptyState
      v-else-if="filtered.length === 0"
      icon="bi-calendar2-week"
      :title="events.length === 0 ? 'ยังไม่มีงาน' : 'ไม่มีงานในสถานะนี้'"
      :description="events.length === 0 ? 'สร้างงานแรก แล้วตั้งค่าแสตน/ชุดสี/ฉากได้เลย' : 'ลองเลือกฟิลเตอร์อื่น'"
    >
      <AppButton v-if="canManage && events.length === 0" size="sm" @click="openCreate">สร้างงานแรก</AppButton>
    </AppEmptyState>

    <div v-else class="grid gap-3 sm:grid-cols-2">
      <button
        v-for="event in filtered"
        :key="event.id"
        type="button"
        class="flex items-center gap-3 rounded-card border border-line bg-surface p-4 text-left transition-colors hover:border-brand/40 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-brand"
        @click="openEvent(event)"
      >
        <div class="min-w-0 flex-1">
          <div class="flex items-start justify-between gap-2">
            <h3 class="truncate font-display text-title-m font-bold">{{ event.name }}</h3>
            <span
              class="shrink-0 whitespace-nowrap rounded-full border px-2 py-0.5 text-[11px] font-semibold"
              :class="EVENT_STATUS[event.status].className"
            >
              {{ EVENT_STATUS[event.status].label }}
            </span>
          </div>
          <p class="mt-0.5 truncate text-caption text-ink-3">
            /e/{{ event.slug }} · {{ formatDate(event.event_date) }}
          </p>
          <div class="mt-3 flex items-center gap-4 text-caption text-ink-2">
            <span><b class="tabular-nums">{{ event.version }}</b> เวอร์ชัน</span>
            <span v-if="event.published_version > 0" class="text-ok-strong">
              เผยแพร่ v.{{ event.published_version }}
            </span>
            <span v-else>ยังไม่เผยแพร่</span>
          </div>
        </div>
        <i class="bi bi-chevron-right shrink-0 text-xl text-ink-3" aria-hidden="true" />
      </button>
    </div>

    <!-- เครดิตท้ายหน้าแบบมินิมอล — `mt-auto` ดันลงขอบล่างเมื่อเนื้อหาสั้น -->
    <div class="mt-auto pt-8 pb-5">
      <AppCredits />
    </div>
  </div>
</template>
