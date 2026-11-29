<script setup lang="ts">
import { computed, onMounted, ref, watch } from 'vue'
import { RouterLink, RouterView, useRoute, useRouter } from 'vue-router'
import { provideEventContext } from '@/composables/eventContext'
import { EVENT_STATUS } from '@/constants/status'
import { errorMessage } from '@/lib/format'
import * as eventsService from '@/services/events'
import { useAuthStore } from '@/stores/auth'
import { PIRIVOICE_WEB_ORIGIN } from '@/constants/pirivoice'
import { sendToParent } from '@/services/hostBridge'
import AppButton from '@/components/ui/AppButton.vue'
import AppDropdown from '@/components/ui/AppDropdown.vue'
import EventBottomNav from '@/components/EventBottomNav.vue'
import EventSidebar from '@/components/EventSidebar.vue'
import type { DropdownItem } from '@/components/ui/types'
import type { EventOut } from '@/types/domain'

/**
 * 🗂 Event Workspace Shell — ห่อทุกหน้าภายในงาน
 * แทนแถบแท็บแนวนอนเดิมด้วย Bottom Nav (มือถือ) + Sidebar ซ้าย (เดสก์ท็อป)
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

function goBackToPirivoice() {
  if (sendToParent({ type: 'PIXEL_EXIT' })) return
  window.location.href = `${PIRIVOICE_WEB_ORIGIN}/app/home`
}

const menuItems = computed<DropdownItem[]>(() => {
  const items: DropdownItem[] = []
  // 👥 ทางลัดไปหน้าจัดนักเรียน/ที่นั่ง (หน้านี้อยู่นอก event workspace — เลือกงานข้างในเอง)
  if (authStore.hasPermission('VIEW_ROSTERS')) {
    items.push({
      label: 'จัดการนักเรียน / ที่นั่ง',
      icon: 'bi-person-check',
      onClick: () => void router.push({ name: 'staff-seats' }),
    })
  }
  if (publicPath.value) {
    items.push({
      label: 'เปิดหน้าผู้ชม',
      icon: 'bi-box-arrow-up-right',
      onClick: () => window.open(publicPath.value!, '_blank', 'noopener'),
    })
  }
  items.push({ label: 'กลับ PIRIvoice', icon: 'bi-arrow-left', onClick: goBackToPirivoice })
  items.push({ label: 'ออกจากระบบ', icon: 'bi-box-arrow-right', danger: true, onClick: handleLogout })
  return items
})
</script>

<template>
  <div
    class="flex h-[100dvh] overflow-hidden overscroll-none bg-canvas font-sans text-ink-1"
    :style="{ '--event-nav-h': '4rem' }"
  >
    <EventSidebar v-if="event" :event-id="event.id" />

    <div class="flex min-w-0 flex-1 flex-col overflow-hidden">
      <header
        v-if="event"
        class="flex h-14 shrink-0 items-center gap-1.5 border-b border-line bg-surface px-3"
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

      <!-- overscroll-contain: กัน scroll ทะลุไปทั้งหน้า (mobile)
           pb = ความสูงแถบล่างที่ fixed + safe-area + 1rem ⇒ แถบจองพื้นที่ เนื้อหาไม่ถูกทับ -->
      <main
        class="min-h-0 flex-1 overflow-y-auto overscroll-contain pb-[calc(var(--event-nav-h)+env(safe-area-inset-bottom,0px)+1rem)] lg:pb-8"
      >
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

    <!-- 📱 Bottom nav แบบ PIRIvoice MainLayout: fixed อยู่ล่างตลอด · <main> จองพื้นที่ให้แล้ว -->
    <EventBottomNav v-if="event" :event-id="event.id" />
  </div>
</template>
