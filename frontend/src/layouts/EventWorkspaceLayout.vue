<script setup lang="ts">
import { computed, onMounted, ref, watch } from 'vue'
import { RouterLink, RouterView, useRoute, useRouter } from 'vue-router'
import { provideEventContext } from '@/composables/eventContext'
import { EVENT_STATUS } from '@/constants/status'
import { roleLabel } from '@/constants/roles'
import { errorMessage } from '@/lib/format'
import { clearSavedRoute, markRestoredBoot, wasRestoredBoot } from '@/lib/routeMemory'
import * as eventsService from '@/services/events'
import type { ApiError } from '@/services/api'
import { useAuthStore } from '@/stores/auth'
import { exitToHost } from '@/services/hostBridge'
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
const workspaceParent = computed(() => {
  if (route.name === 'event-stunt-upload' || route.name === 'event-stunt-convert') return 'event-stunts'
  if (route.name === 'event-roster-assign') return 'event-roster'
  if (route.name === 'event-attendance-round') return 'event-attendance'
  return route.name
})
let eventRequest = 0

const statusMeta = computed(() => (event.value ? EVENT_STATUS[event.value.status] : null))
const publicPath = computed(() =>
  event.value && event.value.public_access_enabled && event.value.published_version > 0
    ? `/e/${event.value.slug}`
    : null,
)

const displayName = computed(() => authStore.displayName || '—')
const roleText = computed(() => roleLabel(authStore.role))

// เมนูงาน — แสดงใน sidebar เดสก์ท็อป (มือถือใช้ Bottom Nav 5 แท็บ + เมนู ⋮)
interface EventNavItem {
  name: string
  label: string
  icon: string
  permission: string | null
  /** ผ่านถ้ามีสิทธิ์ใดก็ได้ในรายการ (ใช้กับ readiness ที่รับ CONTROL_LIVE หรือ VIEW_ROSTERS) */
  permissionAny?: string[]
}

interface EventNavGroup {
  label: string
  items: EventNavItem[]
}

const NAV_GROUPS: EventNavGroup[] = [
  {
    label: '',
    items: [
      { name: 'event-overview', label: 'ภาพรวมกิจกรรม', icon: 'bi-house-door', permission: null },
    ],
  },
  {
    label: 'เตรียมผังและสี',
    items: [
      { name: 'event-stands', label: 'ผังแสตนและเพลท 5×5', icon: 'bi-grid-3x3-gap', permission: 'MANAGE_STANDS' },
      { name: 'event-palettes', label: 'ชุดสีแผ่นป้าย Side A / B', icon: 'bi-palette', permission: 'MANAGE_PALETTES' },
      { name: 'event-roster', label: 'จัดที่นั่งและห้องเรียน', icon: 'bi-person-check', permission: 'VIEW_ROSTERS' },
    ],
  },
  {
    label: 'ออกแบบและควบคุมโชว์',
    items: [
      { name: 'event-stunts', label: 'ฉากแปรอักษร', icon: 'bi-easel2', permission: 'MANAGE_STUNTS' },
      { name: 'event-live', label: 'ควบคุมคิวสด', icon: 'bi-broadcast', permission: 'CONTROL_LIVE' },
      {
        name: 'event-readiness',
        label: 'ตรวจความพร้อมนักเรียน',
        icon: 'bi-clipboard2-pulse',
        permission: null,
        permissionAny: ['CONTROL_LIVE', 'VIEW_ROSTERS'],
      },
      {
        name: 'event-attendance',
        label: 'เช็กชื่อนักเรียน',
        icon: 'bi-clipboard-check',
        permission: null,
        permissionAny: ['CONTROL_LIVE', 'VIEW_ROSTERS'],
      },
      { name: 'event-seat-viewer', label: 'ตรวจป้ายรายที่นั่ง', icon: 'bi-eye', permission: 'VIEW_STUNTS' },
      { name: 'event-stadium', label: 'มุมมองสนาม 3D', icon: 'bi-badge-3d', permission: 'VIEW_STUNTS' },
    ],
  },
  {
    label: 'เอกสารและตั้งค่า',
    items: [
      { name: 'event-exports', label: 'ส่งออกเอกสาร', icon: 'bi-file-earmark-arrow-down', permission: 'EXPORT' },
      { name: 'event-settings', label: 'ตั้งค่ากิจกรรม', icon: 'bi-gear', permission: 'MANAGE_EVENTS' },
    ],
  },
]

const navGroups = computed(() =>
  NAV_GROUPS.map((group) => ({
    label: group.label,
    items: group.items.filter(
      (item) =>
        (!item.permission || authStore.hasPermission(item.permission))
        && (!item.permissionAny?.length
          || item.permissionAny.some((permission) => authStore.hasPermission(permission))),
    ),
  })).filter((group) => group.items.length > 0),
)

async function reload() {
  const request = ++eventRequest
  const id = eventId.value
  if (!Number.isFinite(eventId.value)) {
    clearSavedRoute()
    error.value = 'รหัสงานไม่ถูกต้อง'
    loading.value = false
    if (wasRestoredBoot()) {
      markRestoredBoot(false)
      void router.replace({ name: 'admin-home' })
    }
    return
  }
  loading.value = true
  error.value = ''
  try {
    const loaded = await eventsService.getEvent(id)
    if (request !== eventRequest) return
    event.value = loaded
    markRestoredBoot(false)
  } catch (e) {
    if (request !== eventRequest) return
    event.value = null
    const status = (e as ApiError).status
    if (status === 403 || status === 404) {
      clearSavedRoute()
      if (wasRestoredBoot()) {
        markRestoredBoot(false)
        void router.replace({ name: 'admin-home' })
        return
      }
    }
    error.value = errorMessage(e)
  } finally {
    if (request === eventRequest) loading.value = false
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
  exitToHost()
}

function openPublic() {
  if (publicPath.value) window.open(publicPath.value, '_blank', 'noopener')
}

const menuItems = computed<DropdownItem[]>(() => {
  const items: DropdownItem[] = []
  // เมนูรองของงานที่ไม่ได้วางใน Bottom Nav 5 แท็บ (กรองตามสิทธิ์ RBAC)
  if (authStore.hasPermission('MANAGE_STANDS')) {
    items.push({
      label: 'ตั้งค่าแสตน',
      icon: 'bi-grid-3x3-gap',
      to: { name: 'event-stands', params: { eventId: eventId.value } },
    })
  }
  if (authStore.hasPermission('MANAGE_PALETTES')) {
    items.push({
      label: 'ชุดสี',
      icon: 'bi-palette',
      to: { name: 'event-palettes', params: { eventId: eventId.value } },
    })
  }
  if (authStore.hasPermission('CONTROL_LIVE') || authStore.hasPermission('VIEW_ROSTERS')) {
    items.push({
      label: 'ตรวจความพร้อมนักเรียน',
      icon: 'bi-clipboard2-pulse',
      to: { name: 'event-readiness', params: { eventId: eventId.value } },
    })
    items.push({
      label: 'เช็กชื่อนักเรียน',
      icon: 'bi-clipboard-check',
      to: { name: 'event-attendance', params: { eventId: eventId.value } },
    })
  }
  if (authStore.hasPermission('VIEW_STUNTS')) {
    items.push({
      label: 'พรีวิว 3D',
      icon: 'bi-badge-3d',
      to: { name: 'event-stadium', params: { eventId: eventId.value } },
    })
  }
  if (authStore.hasPermission('EXPORT')) {
    items.push({
      label: 'ส่งออกไฟล์',
      icon: 'bi-file-earmark-arrow-down',
      to: { name: 'event-exports', params: { eventId: eventId.value } },
    })
  }
  if (authStore.hasPermission('MANAGE_EVENTS')) {
    items.push({
      label: 'ตั้งค่างาน',
      icon: 'bi-gear',
      to: { name: 'event-settings', params: { eventId: eventId.value } },
    })
  }
  if (publicPath.value) {
    items.push({ label: 'เปิดหน้าผู้ชม', icon: 'bi-box-arrow-up-right', onClick: openPublic })
  }
  items.push({ label: 'สลับไประบบแสตนเชียร์', icon: 'bi-music-note-beamed', onClick: switchToStand })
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
      class="hidden w-56 shrink-0 flex-col border-r border-line bg-surface lg:sticky lg:top-0 lg:flex lg:h-screen"
    >
      <div class="flex h-14 items-center gap-2.5 border-b border-line px-4">
        <div class="grid h-8 w-8 place-items-center rounded-control bg-brand font-display font-extrabold text-white">P</div>
        <div class="min-w-0 leading-tight">
          <div class="font-display text-sm font-bold text-ink-1">PIRIvoice</div>
          <div class="text-[11px] text-ink-2">ระบบแปรอักษรแผ่นป้าย</div>
        </div>
      </div>

      <div class="border-b border-line px-3 py-3">
        <RouterLink
          :to="{ name: 'admin-home' }"
          class="flex items-center gap-2 rounded-control px-2 py-2 text-sm text-ink-2 hover:bg-brand-tint hover:text-brand"
        >
          <i class="bi bi-arrow-left" aria-hidden="true" /> กลับงานทั้งหมด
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
        <template v-for="(group, gIdx) in navGroups" :key="group.label || `root-${gIdx}`">
          <div
            v-if="group.label"
            class="px-2 pb-1 pt-3 text-caption font-semibold text-ink-3 first:pt-0"
          >
            {{ group.label }}
          </div>
          <RouterLink
            v-for="item in group.items"
            :key="item.name"
            :to="{ name: item.name, params: { eventId: event.id } }"
            class="flex items-center gap-2.5 rounded-control px-2 py-2.5 text-sm"
            :class="
              workspaceParent === item.name
                ? 'bg-brand-tint text-brand font-semibold'
                : 'text-ink-2 hover:bg-brand-tint hover:text-brand'
            "
          >
            <i :class="['bi', item.icon]" aria-hidden="true" />
            {{ item.label }}
          </RouterLink>
        </template>
      </nav>

      <div class="border-t border-line px-4 py-3.5">
        <div class="px-1">
          <div class="truncate text-sm font-semibold text-ink-1">{{ displayName }}</div>
          <div class="text-caption text-ink-2">{{ roleText }}</div>
        </div>
        <div class="mt-2.5 space-y-0.5 border-t border-line pt-2.5">
          <button
            type="button"
            class="flex w-full items-center gap-2 rounded-control px-2 py-1.5 text-left text-sm text-ink-2 transition-colors hover:bg-canvas hover:text-brand"
            @click="switchToStand"
          >
            <i class="bi bi-music-note-beamed text-base" aria-hidden="true" />
            <span>สลับไประบบแสตนเชียร์</span>
          </button>
          <button
            type="button"
            class="flex w-full items-center gap-2 rounded-control px-2 py-1.5 text-left text-sm text-ink-2 transition-colors hover:bg-canvas hover:text-brand"
            @click="goBackToPirivoice"
          >
            <i class="bi bi-arrow-left text-base" aria-hidden="true" />
            <span>กลับสู่ PIRIvoice</span>
          </button>
          <button
            type="button"
            class="flex w-full items-center gap-2 rounded-control px-2 py-1.5 text-left text-sm text-ink-2 transition-colors hover:bg-danger-soft hover:text-danger"
            @click="handleLogout"
          >
            <i class="bi bi-box-arrow-right text-base" aria-hidden="true" />
            <span>ออกจากระบบ</span>
          </button>
        </div>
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
          aria-label="กลับหน้างานทั้งหมด"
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
        <AppDropdown :items="menuItems" label="เมนูเพิ่มเติม" />
      </header>

      <!-- pb = ความสูงแถบล่างที่ fixed + safe-area · เนื้อหาจองพื้นที่ ไม่ถูกทับ -->
      <main class="flex-1 pb-24 lg:pb-8">
        <div class="mx-auto w-full max-w-5xl px-4 py-5 sm:px-6 lg:px-8">
          <div v-if="loading && event?.id !== eventId" class="space-y-3">
            <div class="h-8 w-56 rounded-control bg-canvas skeleton-shimmer" />
            <div class="h-40 rounded-card border border-line bg-surface skeleton-shimmer" />
          </div>

          <div
            v-else-if="error"
            class="flex flex-wrap items-center gap-2 rounded-card border border-danger/30 bg-danger-soft p-4 text-caption text-danger"
          >
            <span class="min-w-0 flex-1">{{ error }}</span>
            <AppButton variant="secondary" size="sm" @click="reload">ลองใหม่</AppButton>
            <AppButton variant="secondary" size="sm" :to="{ name: 'admin-home' }">กลับหน้างานทั้งหมด</AppButton>
          </div>

          <RouterView v-else-if="event?.id === eventId" :key="workspaceParent === route.name ? eventId : route.path" />
        </div>
      </main>
    </div>

    <!-- 📱 Bottom nav (มือถือ) — fixed อยู่ล่าง · <main> จองพื้นที่แล้ว -->
    <EventBottomNav v-if="event" :event-id="event.id" />
  </div>
</template>
