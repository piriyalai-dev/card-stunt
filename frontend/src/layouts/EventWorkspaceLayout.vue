<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { RouterLink, RouterView, useRoute, useRouter } from 'vue-router'
import { provideEventContext } from '@/composables/eventContext'
import { useShellLayout } from '@/composables/useShellLayout'
import {
  EVENT_NAV_ITEMS,
  hasEventNavAccess,
  isEventMoreRoute,
  resolveEventWorkspaceParent,
} from '@/constants/nav'
import { roleLabel } from '@/constants/roles'
import { errorMessage } from '@/lib/format'
import { clearSavedRoute, markRestoredBoot, wasRestoredBoot } from '@/lib/routeMemory'
import * as eventsService from '@/services/events'
import type { ApiError } from '@/services/api'
import { useAuthStore } from '@/stores/auth'
import EventBottomNav from '@/components/EventBottomNav.vue'
import PixelIcon from '@/components/pixel/PixelIcon.vue'
import PixelLogo from '@/components/pixel/PixelLogo.vue'
import type { EventOut } from '@/types/domain'

/**
 * Event Workspace Shell — ported from the approved Pixel reference:
 * desktop sidebar 212px + 66px top bar; mobile 54px top bar + 5-slot bottom nav.
 * Routes/permissions still come from constants/nav; all secondary routes remain
 * reachable through the More sheet.
 */
const route = useRoute()
const router = useRouter()
const authStore = useAuthStore()
const { isLargeFont, isShortLandscape } = useShellLayout()

const event = ref<EventOut | null>(null)
const loading = ref(true)
const error = ref('')

const eventId = computed(() => Number(route.params.eventId))
const workspaceParent = computed(() => resolveEventWorkspaceParent(route.name))
const railMode = computed(() => isShortLandscape.value && !isLargeFont.value)
const flowMode = computed(() => isLargeFont.value)

const PRIMARY_NAV = [
  { name: 'event-overview', label: 'ภาพรวม', icon: 'home' },
  { name: 'event-stunts', label: 'ฉาก', icon: 'image' },
  { name: 'event-roster', label: 'คนและที่นั่ง', icon: 'people' },
  { name: 'event-live', label: 'คิวสด', icon: 'live' },
] as const

let eventRequest = 0

const displayName = computed(() => authStore.displayName || '—')
const roleText = computed(() => roleLabel(authStore.role))
const avatarText = computed(() => (authStore.displayName || 'ผ').trim().charAt(0) || 'ผ')

const primaryNav = computed(() =>
  PRIMARY_NAV.filter((entry) => {
    const item = EVENT_NAV_ITEMS.find((nav) => nav.name === entry.name)
    return !!item && hasEventNavAccess(item, (perm) => authStore.hasPermission(perm))
  }),
)
const canExports = computed(() => {
  const item = EVENT_NAV_ITEMS.find((nav) => nav.name === 'event-exports')
  return !!item && hasEventNavAccess(item, (perm) => authStore.hasPermission(perm))
})
const moreActive = computed(() => isEventMoreRoute(route.name))
const focusFlow = computed(() => route.name === 'event-checkin-round')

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

function openMore() {
  void router.push({ name: 'event-more', params: { eventId: eventId.value } })
}

function openAccount() {
  void router.push({
    name: 'event-more',
    params: { eventId: eventId.value },
    query: { panel: 'account' },
  })
}

watch(
  [event, flowMode, railMode],
  ([ev, isFlow, isRail]) => {
    if (typeof document === 'undefined') return
    document.documentElement.style.scrollPaddingBottom =
      ev && !isFlow && !isRail ? '5.25rem' : ''
  },
  { immediate: true },
)

onBeforeUnmount(() => {
  if (typeof document !== 'undefined') {
    document.documentElement.style.scrollPaddingBottom = ''
  }
})
</script>

<template>
  <div
    class="pixel-shell"
    :class="{ 'is-rail': railMode && event, 'is-flow': flowMode }"
  >
    <aside v-if="event" aria-label="เมนูหลักของงาน">
      <PixelLogo :to="{ name: 'admin-home' }" />
      <div class="sectionLabel">พื้นที่ทำงาน</div>

      <nav class="primary-nav" aria-label="เมนูหลัก">
        <RouterLink
          v-for="item in primaryNav"
          :key="item.name"
          :to="{ name: item.name, params: { eventId: event.id } }"
          class="sideLink"
          :class="{ active: workspaceParent === item.name }"
          :aria-current="workspaceParent === item.name ? 'page' : undefined"
        >
          <PixelIcon :name="item.icon" />
          <span>{{ item.label }}</span>
        </RouterLink>
        <button
          type="button"
          class="sideLink"
          :class="{ active: moreActive }"
          @click="openMore"
        >
          <PixelIcon name="menu" />
          <span>เพิ่มเติม</span>
        </button>
      </nav>

      <div class="sideBottom">
        <RouterLink
          v-if="canExports"
          :to="{ name: 'event-exports', params: { eventId: event.id } }"
          class="sideLink"
          :class="{ active: workspaceParent === 'event-exports' }"
        >
          <PixelIcon name="print" />
          <span>พิมพ์และส่งออก</span>
        </RouterLink>
        <button type="button" class="line sideUser" @click="openAccount">
          <span class="avatar" aria-hidden="true">{{ avatarText }}</span>
          <span>
            <b>{{ displayName }}</b>
            <small>{{ roleText }}</small>
          </span>
        </button>
      </div>
    </aside>

    <div class="shell">
      <header v-if="event" class="top">
        <div class="line grow">
          <PixelLogo class="onlyMobile" compact :to="{ name: 'admin-home' }" />
          <b class="event cut">{{ event.name }}</b>
          <span class="desktop crumb">/</span>
          <span class="desktop small">แสตนแปรอักษร</span>
        </div>
      </header>

      <main>
        <div v-if="loading && event?.id !== eventId" class="pixel-ref" aria-busy="true">
          <div class="card" style="min-height: 180px">
            <p class="note">กำลังโหลดข้อมูลงาน…</p>
          </div>
        </div>

        <div v-else-if="error" class="pixel-ref">
          <div class="card">
            <div class="between">
              <p class="red">{{ error }}</p>
              <div class="row">
                <button type="button" class="primary" @click="reload">ลองใหม่</button>
                <RouterLink :to="{ name: 'admin-home' }" class="sideLink">
                  กลับหน้างานทั้งหมด
                </RouterLink>
              </div>
            </div>
          </div>
        </div>

        <RouterView v-else-if="event?.id === eventId" :key="workspaceParent === route.name ? eventId : route.path" />
      </main>
    </div>

    <EventBottomNav
      v-if="event && !focusFlow"
      :event-id="event.id"
    />
  </div>
</template>

<style scoped>
.primary-nav {
  display: flex;
  flex-direction: column;
}
</style>
