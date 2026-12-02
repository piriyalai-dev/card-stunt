<script setup lang="ts">
import { computed, onMounted, ref, watch } from 'vue'
import { RouterLink, RouterView, useRoute, useRouter } from 'vue-router'
import { provideEventContext } from '@/composables/eventContext'
import { EVENT_STATUS } from '@/constants/status'
import { roleLabel } from '@/constants/roles'
import { errorMessage } from '@/lib/format'
import * as eventsService from '@/services/events'
import { useAuthStore } from '@/stores/auth'
import { PIRIVOICE_WEB_ORIGIN } from '@/constants/pirivoice'
import { sendToParent } from '@/services/hostBridge'
import { setAppChoice } from '@/lib/appChoice'
import AppButton from '@/components/ui/AppButton.vue'
import AppDropdown from '@/components/ui/AppDropdown.vue'
import EventBottomNav from '@/components/EventBottomNav.vue'
import type { DropdownItem } from '@/components/ui/types'
import type { EventOut } from '@/types/domain'

/**
 * 🗂 Event Workspace Shell — single-shell ระดับงาน (sibling ของ DashboardLayout ไม่ซ้อนกัน)
 * เดสก์ท็อป = sidebar เดียว (แทน MainLayout ทั้งหมด) · มือถือ = top bar เดียว + bottom nav เดียว
 * และคง `provideEventContext` ให้หน้าลูกใช้ต่อ
 */
const route = useRoute()
const router = useRouter()
const authStore = useAuthStore()

const event = ref<EventOut | null>(null)
const loading = ref(true)
const error = ref('')

const eventId = computed(() => Number(route.params.eventId))

const canManageEvent = computed(() => authStore.hasPermission('MANAGE_EVENTS'))
const statusMeta = computed(() => (event.value ? EVENT_STATUS[event.value.status] : null))
const publicPath = computed(() =>
  event.value && event.value.public_access_enabled && event.value.published_version > 0
    ? `/e/${event.value.slug}`
    : null,
)

const displayName = computed(() => authStore.displayName || '—')
const roleText = computed(() => roleLabel(authStore.role))

// เมนูงาน — แสดงใน sidebar เดสก์ท็อป (มือถือใช้ Bottom Nav 5 แท็บ + ⋮)
interface EventNavItem {
  name: string
  label: string
  icon: string
  permission: string | null
  /** แสดงเฉพาะงานโหมดนี้ (ไม่ระบุ = ทุกโหมด) */
  mode?: 'cheering_stand' | 'card_stunt'
}

const NAV_ITEMS: EventNavItem[] = [
  { name: 'event-overview', label: 'ภาพรวม', icon: 'bi-house-door', permission: null },
  { name: 'event-stands', label: 'ตั้งค่าแสตน', icon: 'bi-grid-3x3-gap', permission: 'MANAGE_STANDS' },
  { name: 'event-palettes', label: 'ชุดสี', icon: 'bi-palette', permission: 'MANAGE_PALETTES', mode: 'card_stunt' },
  { name: 'event-stunts', label: 'ฉาก', icon: 'bi-easel2', permission: 'MANAGE_STUNTS', mode: 'card_stunt' },
  { name: 'event-sections', label: 'ใบเพลง', icon: 'bi-music-note-list', permission: 'MANAGE_SECTIONS', mode: 'cheering_stand' },
  { name: 'event-props', label: 'อุปกรณ์', icon: 'bi-hand-index-thumb', permission: 'MANAGE_PROPS', mode: 'cheering_stand' },
  { name: 'event-actions', label: 'ท่าทาง', icon: 'bi-person-arms-up', permission: 'MANAGE_ACTIONS', mode: 'cheering_stand' },
  { name: 'event-analytics', label: 'วิเคราะห์', icon: 'bi-graph-up-arrow', permission: 'VIEW_STUNTS', mode: 'cheering_stand' },
  { name: 'event-conductor', label: 'คุมแสตน', icon: 'bi-megaphone', permission: 'CONTROL_LIVE', mode: 'cheering_stand' },
  { name: 'event-live', label: 'คิวสด', icon: 'bi-broadcast', permission: 'CONTROL_LIVE', mode: 'card_stunt' },
  { name: 'event-exports', label: 'รายชื่อ & ส่งออก', icon: 'bi-file-earmark-arrow-down', permission: 'EXPORT' },
  { name: 'event-settings', label: 'ตั้งค่างาน', icon: 'bi-gear', permission: 'MANAGE_EVENTS' },
]

const navItems = computed(() =>
  NAV_ITEMS.filter(
    (i) =>
      (!i.permission || authStore.hasPermission(i.permission)) &&
      (!i.mode || event.value?.project_mode === i.mode),
  ),
)

async function reload() {
  if (!Number.isFinite(eventId.value)) {
    error.value = 'รหัสงานไม่ถูกต้อง'
    loading.value = false
    return
  }
  loading.value = true
  error.value = ''
  try {
    event.value = await eventsService.getEvent(eventId.value)
  } catch (e) {
    event.value = null
    error.value = errorMessage(e)
  } finally {
    loading.value = false
  }
}

onMounted(reload)
watch(eventId, reload)

provideEventContext({ event, reload })

function handleLogout() {
  authStore.logout()
}

function switchToStand() {
  setAppChoice('stand', authStore.user?.id)
  void router.push({ name: 'stand-home' })
}

function goBackToPirivoice() {
  if (sendToParent({ type: 'PIXEL_EXIT' })) return
  window.location.href = `${PIRIVOICE_WEB_ORIGIN}/app/home`
}

function openPublic() {
  if (publicPath.value) window.open(publicPath.value, '_blank', 'noopener')
}

const menuItems = computed<DropdownItem[]>(() => {
  const items: DropdownItem[] = []
  // 📄 รายชื่อ & ส่งออก — บนมือถืออยู่ใน ⋮ (แทน Bottom Nav ที่ตัดออก)
  if (authStore.hasPermission('EXPORT')) {
    items.push({
      label: 'รายชื่อ & ส่งออก',
      icon: 'bi-file-earmark-arrow-down',
      to: { name: 'event-exports', params: { eventId: eventId.value } },
    })
  }
  // 🎬 เมนูแสตนเชียร์ — มือถือเข้าถึงผ่าน ⋮ (bottom nav มีแค่ 5 แท็บหลัก)
  if (event.value?.project_mode === 'cheering_stand') {
    const cheeringItems = [
      { label: 'ใบเพลง', icon: 'bi-music-note-list', name: 'event-sections', permission: 'MANAGE_SECTIONS' },
      { label: 'อุปกรณ์', icon: 'bi-hand-index-thumb', name: 'event-props', permission: 'MANAGE_PROPS' },
      { label: 'ท่าทาง', icon: 'bi-person-arms-up', name: 'event-actions', permission: 'MANAGE_ACTIONS' },
      { label: 'วิเคราะห์', icon: 'bi-graph-up-arrow', name: 'event-analytics', permission: 'VIEW_STUNTS' },
      { label: 'คุมแสตน', icon: 'bi-megaphone', name: 'event-conductor', permission: 'CONTROL_LIVE' },
    ]
    for (const item of cheeringItems) {
      if (authStore.hasPermission(item.permission)) {
        items.push({
          label: item.label,
          icon: item.icon,
          to: { name: item.name, params: { eventId: eventId.value } },
        })
      }
    }
  }
  // 👥 ทางลัดไปหน้าจัดที่นั่งแสตน (หน้านี้อยู่นอก event workspace — เลือกงานข้างในเอง)
  if (authStore.hasPermission('VIEW_ROSTERS')) {
    items.push({
      label: 'จัดการที่นั่งแสตน',
      icon: 'bi-person-check',
      onClick: () => void router.push({ name: 'staff-seats' }),
    })
  }
  if (publicPath.value) {
    items.push({ label: 'เปิดหน้าผู้ชม', icon: 'bi-box-arrow-up-right', onClick: openPublic })
  }
  items.push({ label: 'ไประบบแสตน', icon: 'bi-music-note-beamed', onClick: switchToStand })
  items.push({ label: 'กลับ PIRIvoice', icon: 'bi-arrow-left', onClick: goBackToPirivoice })
  items.push({ label: 'ออกจากระบบ', icon: 'bi-box-arrow-right', danger: true, onClick: handleLogout })
  return items
})
</script>

<template>
  <!-- single-shell: ใช้ window scroll ตัวเดียว · sidebar sticky · ไม่มี inner scrollbar ซ้อน -->
  <div
    class="flex min-h-screen bg-canvas font-sans text-ink-1"
    :style="{ '--event-nav-h': '4rem' }"
  >
    <!-- sidebar (desktop) — แทน MainLayout ทั้งหมด: brand / กลับแดชบอร์ด / งาน / เมนู / ผู้ชม / บัญชี -->
    <aside
      v-if="event"
      class="hidden w-64 shrink-0 flex-col border-r border-line bg-surface lg:sticky lg:top-0 lg:flex lg:h-screen"
    >
      <div class="flex h-14 items-center gap-2.5 border-b border-line px-5">
        <div class="grid h-8 w-8 place-items-center rounded-lg bg-brand font-display font-extrabold text-white">P</div>
        <span class="font-display font-bold">Pixel Stand</span>
      </div>

      <div class="border-b border-line px-3 py-3">
        <RouterLink
          :to="{ name: 'admin-home' }"
          class="flex items-center gap-2 rounded-control px-2 py-2 text-sm text-ink-2 hover:bg-brand-tint hover:text-brand"
        >
          <i class="bi bi-arrow-left" aria-hidden="true" /> กลับแดชบอร์ด
        </RouterLink>
        <div class="mt-2 px-2">
          <div class="truncate font-display text-sm font-bold">{{ event.name }}</div>
          <span
            v-if="statusMeta"
            class="mt-1 inline-flex rounded-full border px-2 py-0.5 text-[11px] font-semibold"
            :class="statusMeta.className"
          >
            {{ statusMeta.label }}
          </span>
        </div>
      </div>

      <nav class="flex-1 overflow-y-auto px-3 py-4">
        <div class="px-2 pb-1 text-caption font-semibold text-ink-3">เมนูงาน</div>
        <RouterLink
          v-for="item in navItems"
          :key="item.name"
          :to="{ name: item.name, params: { eventId: event.id } }"
          class="flex items-center gap-2.5 rounded-control px-2 py-2.5 text-sm"
          :class="
            route.name === item.name
              ? 'bg-brand-tint text-brand'
              : 'text-ink-2 hover:bg-brand-tint hover:text-brand'
          "
        >
          <i :class="['bi', item.icon]" aria-hidden="true" />
          {{ item.label }}
        </RouterLink>
      </nav>

      <div v-if="publicPath" class="border-t border-line px-3 py-2">
        <button
          type="button"
          class="flex w-full items-center gap-2.5 rounded-control px-2 py-2.5 text-sm text-ink-2 hover:bg-brand-tint hover:text-brand"
          @click="openPublic"
        >
          <i class="bi bi-box-arrow-up-right" aria-hidden="true" /> เปิดหน้าผู้ชม
        </button>
      </div>

      <div class="border-t border-line px-5 py-4">
        <div class="text-sm font-semibold">{{ displayName }}</div>
        <div class="text-caption text-ink-2">{{ roleText }}</div>
        <button type="button" class="mt-2 block text-sm text-ink-2 hover:text-brand" @click="switchToStand">ไประบบแสตน →</button>
        <button type="button" class="mt-2 block text-sm text-ink-2 hover:text-brand" @click="goBackToPirivoice">← กลับ PIRIvoice</button>
        <button type="button" class="mt-2 block text-sm text-ink-2 hover:text-brand" @click="handleLogout">ออกจากระบบ</button>
      </div>
    </aside>

    <!-- main column -->
    <div class="flex min-w-0 flex-1 flex-col">
      <!-- top bar (mobile เท่านั้น) -->
      <header
        v-if="event"
        class="sticky top-0 z-40 flex h-14 shrink-0 items-center gap-1.5 border-b border-line bg-surface px-3 lg:hidden"
      >
        <RouterLink
          :to="{ name: 'admin-home' }"
          class="flex h-11 w-11 shrink-0 items-center justify-center rounded-control text-ink-2 hover:bg-canvas hover:text-ink-1"
          aria-label="กลับแดชบอร์ด"
        >
          <i class="bi bi-arrow-left text-xl" aria-hidden="true" />
        </RouterLink>
        <div class="flex min-w-0 flex-1 items-center gap-2">
          <span class="truncate font-display text-sm font-bold">{{ event.name }}</span>
          <span
            v-if="statusMeta"
            class="shrink-0 whitespace-nowrap rounded-full border px-2 py-0.5 text-[11px] font-semibold"
            :class="statusMeta.className"
          >
            {{ statusMeta.label }}
          </span>
        </div>
        <RouterLink
          v-if="canManageEvent"
          :to="{ name: 'event-settings', params: { eventId: event.id } }"
          class="flex h-11 w-11 shrink-0 items-center justify-center rounded-control text-ink-2 hover:bg-canvas hover:text-ink-1"
          aria-label="ตั้งค่างาน"
        >
          <i class="bi bi-gear text-xl" aria-hidden="true" />
        </RouterLink>
        <AppDropdown :items="menuItems" label="เมนูเพิ่มเติม" />
      </header>

      <!-- pb = ความสูงแถบล่างที่ fixed + safe-area · เนื้อหาจองพื้นที่ ไม่ถูกทับ -->
      <main class="flex-1 pb-24 lg:pb-8">
        <div class="mx-auto w-full max-w-5xl px-4 py-5 sm:px-6 lg:px-8">
          <div v-if="loading && !event" class="space-y-3">
            <div class="h-8 w-56 rounded-control bg-canvas skeleton-shimmer" />
            <div class="h-40 rounded-card border border-line bg-surface skeleton-shimmer" />
          </div>

          <div
            v-else-if="error"
            class="rounded-card border border-danger/30 bg-danger-soft p-4 text-caption text-danger"
          >
            {{ error }}
            <AppButton variant="secondary" size="sm" class="ml-2" @click="reload">ลองใหม่</AppButton>
          </div>

          <RouterView v-else-if="event" />
        </div>
      </main>
    </div>

    <!-- 📱 Bottom nav (มือถือ) — fixed อยู่ล่าง · <main> จองพื้นที่แล้ว -->
    <EventBottomNav v-if="event" :event-id="event.id" :mode="event.project_mode" />
  </div>
</template>
