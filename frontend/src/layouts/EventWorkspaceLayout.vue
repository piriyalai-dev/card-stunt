<script setup lang="ts">
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { RouterLink, RouterView, useRoute, useRouter } from 'vue-router'
import { provideEventContext } from '@/composables/eventContext'
import { useShellLayout } from '@/composables/useShellLayout'
import {
  EVENT_NAV_ITEMS,
  getEventSidebarGroups,
  hasEventNavAccess,
  resolveEventWorkspaceParent,
} from '@/constants/nav'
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
import EventMoreSheet from '@/components/EventMoreSheet.vue'
import type { DropdownItem } from '@/components/ui/types'
import type { EventOut } from '@/types/domain'

/**
 * 🗂 Event Workspace Shell — single-shell ระดับงาน (sibling ของ DashboardLayout ไม่ซ้อนกัน)
 * เดสก์ท็อป = sidebar เดียว · มือถือ = top bar เดียว + bottom nav 5 ช่อง + แผง "เพิ่มเติม"
 * รายการเมนูและสิทธิ์มาจากแหล่งข้อมูลเดียว (`@/constants/nav`)
 */
const route = useRoute()
const router = useRouter()
const authStore = useAuthStore()
const { isLargeFont, isShortLandscape } = useShellLayout()

const event = ref<EventOut | null>(null)
const loading = ref(true)
const error = ref('')
const moreOpen = ref(false)
let moreOpenedPath = ''
let moreNavigating = false

const eventId = computed(() => Number(route.params.eventId))
const workspaceParent = computed(() => resolveEventWorkspaceParent(route.name))
const railMode = computed(() => isShortLandscape.value && !isLargeFont.value)
const flowMode = computed(() => isLargeFont.value)

let eventRequest = 0

const statusMeta = computed(() => (event.value ? EVENT_STATUS[event.value.status] : null))
const publicPath = computed(() =>
  event.value && event.value.public_access_enabled && event.value.published_version > 0
    ? `/e/${event.value.slug}`
    : null,
)

const displayName = computed(() => authStore.displayName || '—')
const roleText = computed(() => roleLabel(authStore.role))

const navGroups = computed(() =>
  getEventSidebarGroups((permission) => authStore.hasPermission(permission)),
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

function openMore() {
  moreNavigating = false
  moreOpenedPath = route.path
  moreOpen.value = true
  if (!route.hash) {
    void router.push({ path: route.path, query: route.query, hash: '#more' })
  }
}

function onMoreNavigate() {
  moreNavigating = true
  moreOpen.value = false
}

function onMoreVisibilityChange(nextOpen: boolean) {
  moreOpen.value = nextOpen
  if (!nextOpen && !moreNavigating) {
    const openedPath = moreOpenedPath
    void nextTick(() => {
      if (!moreNavigating && route.path === openedPath && route.hash === '#more') {
        void router.replace({ path: route.path, query: route.query, hash: '' })
      }
    })
  }
}

watch(
  () => route.fullPath,
  () => {
    moreNavigating = false
    if (moreOpen.value && route.hash !== '#more') {
      moreOpen.value = false
    }
  },
)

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

// เมนู ⋮ บนหัวมือถือ — สร้างจาก EVENT_NAV_ITEMS เดียวกันเพื่อไม่ให้สิทธิ์ต่างจาก sidebar/เพิ่มเติม
const menuItems = computed<DropdownItem[]>(() => {
  const secondary: DropdownItem[] = EVENT_NAV_ITEMS.filter(
    (item) =>
      item.moreSection !== undefined
      && hasEventNavAccess(item, (permission) => authStore.hasPermission(permission)),
  ).map((item) => ({
    label: item.desktopLabel,
    icon: item.icon,
    to: { name: item.name, params: { eventId: eventId.value } },
  }))
  if (publicPath.value) {
    secondary.push({ label: 'เปิดหน้าผู้ชม', icon: 'bi-box-arrow-up-right', onClick: openPublic })
  }
  secondary.push({ label: 'สลับไประบบแสตนเชียร์', icon: 'bi-music-note-beamed', onClick: switchToStand })
  secondary.push({ label: 'กลับ PIRIvoice', icon: 'bi-arrow-left', onClick: goBackToPirivoice })
  secondary.push({ label: 'ออกจากระบบ', icon: 'bi-box-arrow-right', danger: true, onClick: handleLogout })
  return secondary
})
</script>

<template>
  <!-- single-shell: ใช้ window scroll ตัวเดียว · sidebar sticky · ไม่มี inner scrollbar ซ้อน -->
  <div
    class="flex min-h-screen min-w-0 flex-col bg-canvas font-sans text-ink-1 lg:flex-row"
    :class="railMode && event ? 'pl-[82px]' : ''"
    :style="{ '--event-nav-h': '4rem' }"
  >
    <!-- sidebar (desktop) -->
    <aside
      v-if="event"
      class="hidden w-[212px] shrink-0 flex-col border-r border-line bg-surface lg:sticky lg:top-0 lg:flex lg:h-screen"
    >
      <div class="flex h-14 items-center gap-2.5 border-b border-line px-4">
        <div class="grid h-8 w-8 shrink-0 place-items-center rounded-control bg-brand font-display font-extrabold text-white">P</div>
        <div class="min-w-0 leading-tight">
          <div class="font-display text-sm font-bold text-ink-1">PIRIvoice</div>
          <div class="text-[11px] text-ink-2">ระบบแปรอักษรแผ่นป้าย</div>
        </div>
      </div>

      <div class="border-b border-line px-3 py-3">
        <RouterLink
          :to="{ name: 'admin-home' }"
          class="flex min-h-[48px] items-center gap-2 rounded-control px-2 py-2 text-sm text-ink-2 hover:bg-brand-tint hover:text-brand"
        >
          <i class="bi bi-arrow-left shrink-0" aria-hidden="true" />
          <span class="min-w-0 break-words">กลับงานทั้งหมด</span>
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

      <nav class="flex-1 overflow-y-auto px-3 py-4" aria-label="เมนูหลักของงาน">
        <template v-for="(group, gIdx) in navGroups" :key="group.key || `root-${gIdx}`">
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
            class="flex min-h-[48px] items-center gap-2.5 rounded-control px-2 py-2 text-sm"
            :class="
              workspaceParent === item.name
                ? 'bg-brand-tint font-semibold text-brand'
                : 'text-ink-2 hover:bg-brand-tint hover:text-brand'
            "
            :aria-current="workspaceParent === item.name ? 'page' : undefined"
          >
            <i :class="['bi', item.icon, 'shrink-0']" aria-hidden="true" />
            <span class="min-w-0 break-words">{{ item.desktopLabel }}</span>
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
            class="flex min-h-[48px] w-full items-center gap-2 rounded-control px-2 py-1.5 text-left text-sm text-ink-2 transition-colors hover:bg-canvas hover:text-brand"
            @click="switchToStand"
          >
            <i class="bi bi-music-note-beamed shrink-0 text-base" aria-hidden="true" />
            <span class="min-w-0 break-words">สลับไประบบแสตนเชียร์</span>
          </button>
          <button
            type="button"
            class="flex min-h-[48px] w-full items-center gap-2 rounded-control px-2 py-1.5 text-left text-sm text-ink-2 transition-colors hover:bg-canvas hover:text-brand"
            @click="goBackToPirivoice"
          >
            <i class="bi bi-arrow-left shrink-0 text-base" aria-hidden="true" />
            <span class="min-w-0 break-words">กลับสู่ PIRIvoice</span>
          </button>
          <button
            type="button"
            class="flex min-h-[48px] w-full items-center gap-2 rounded-control px-2 py-1.5 text-left text-sm text-ink-2 transition-colors hover:bg-danger-soft hover:text-danger"
            @click="handleLogout"
          >
            <i class="bi bi-box-arrow-right shrink-0 text-base" aria-hidden="true" />
            <span class="min-w-0 break-words">ออกจากระบบ</span>
          </button>
        </div>
      </div>
    </aside>

    <!-- main column -->
    <div class="flex min-w-0 flex-1 flex-col">
      <!-- top bar (mobile / short landscape เท่านั้น) -->
      <header
        v-if="event"
        class="sticky top-0 z-40 flex shrink-0 items-center gap-1.5 border-b border-line bg-surface px-2 lg:hidden"
        :class="[
          railMode ? 'min-h-[49px]' : 'min-h-[54px]',
          flowMode ? 'flex-wrap py-1' : '',
        ]"
      >
        <RouterLink
          :to="{ name: 'admin-home' }"
          class="flex h-12 w-12 shrink-0 items-center justify-center rounded-control text-ink-2 hover:bg-canvas hover:text-ink-1"
          aria-label="กลับหน้างานทั้งหมด"
        >
          <i class="bi bi-arrow-left text-xl" aria-hidden="true" />
        </RouterLink>
        <div class="flex min-w-0 flex-1 flex-wrap items-center gap-x-2 gap-y-1">
          <span class="min-w-0 truncate font-display text-sm font-bold">{{ event.name }}</span>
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

      <!-- จองพื้นที่ล่างเมื่อมี fixed bottom nav · ลดเหลือปกติเมื่ออยู่ใน rail/flow mode -->
      <main
        class="min-w-0 flex-1 lg:pb-8"
        :class="
          !event || flowMode || railMode
            ? 'pb-6'
            : 'pb-[calc(4.75rem+env(safe-area-inset-bottom,0px))]'
        "
      >
        <div class="mx-auto w-full max-w-6xl min-w-0 px-4 py-4 sm:px-6 sm:py-5 lg:px-8">
          <div v-if="loading && event?.id !== eventId" class="space-y-3">
            <div class="h-8 w-56 rounded-control bg-canvas skeleton-shimmer" />
            <div class="h-40 rounded-card border border-line bg-surface skeleton-shimmer" />
          </div>

          <div
            v-else-if="error"
            class="flex flex-wrap items-center gap-2 rounded-card border border-danger/30 bg-danger-soft p-4 text-caption text-danger"
          >
            <span class="min-w-0 flex-1">{{ error }}</span>
            <AppButton variant="secondary" size="md" class="min-h-[48px]" @click="reload">ลองใหม่</AppButton>
            <AppButton variant="secondary" size="md" class="min-h-[48px]" :to="{ name: 'admin-home' }">กลับหน้างานทั้งหมด</AppButton>
          </div>

          <RouterView v-else-if="event?.id === eventId" :key="workspaceParent === route.name ? eventId : route.path" />
        </div>
      </main>
    </div>

    <!-- 📱 Bottom nav / compact rail (มือถือและจอเตี้ยแนวนอน) -->
    <EventBottomNav
      v-if="event"
      :event-id="event.id"
      :more-open="moreOpen"
      :flow-mode="flowMode"
      :rail-mode="railMode"
      @open-more="openMore"
    />

    <!-- 📋 แผงเพิ่มเติม (มือถือ) -->
    <EventMoreSheet
      v-if="event"
      :model-value="moreOpen"
      :event-id="event.id"
      :event-name="event.name"
      :public-path="publicPath"
      :active-route-name="route.name"
      @update:model-value="onMoreVisibilityChange"
      @navigate="onMoreNavigate"
      @open-public="openPublic"
      @switch-stand="switchToStand"
      @go-pirivoice="goBackToPirivoice"
      @logout="handleLogout"
    />
  </div>
</template>
