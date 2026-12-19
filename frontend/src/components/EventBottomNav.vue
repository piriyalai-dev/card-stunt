<script setup lang="ts">
import { computed } from 'vue'
import { RouterLink, useRoute, useRouter } from 'vue-router'
import PixelIcon from '@/components/pixel/PixelIcon.vue'
import {
  getEventBottomNavItems,
  isEventMoreRoute,
  resolveEventWorkspaceParent,
} from '@/constants/nav'
import { useAuthStore } from '@/stores/auth'

/**
 * Reference mobile/tablet bottom navigation (5 slots).
 * Brand/account and secondary routes live in the More sheet.
 */
const props = withDefaults(
  defineProps<{
    eventId: number
    moreOpen?: boolean
  }>(),
  { moreOpen: false },
)

const route = useRoute()
const router = useRouter()
function openMore() {
  void router.push({ name: 'event-more', params: { eventId: props.eventId } })
}
const authStore = useAuthStore()

const ICONS: Record<string, string> = {
  'event-overview': 'home',
  'event-stunts': 'image',
  'event-roster': 'people',
  'event-live': 'live',
}

const items = computed(() =>
  getEventBottomNavItems((perm) => authStore.hasPermission(perm)).map((item) => ({
    ...item,
    refIcon: ICONS[item.name] ?? 'grid',
  })),
)
const activeParent = computed(() => resolveEventWorkspaceParent(route.name))
const moreActive = computed(() => isEventMoreRoute(route.name) || route.name === 'event-more')
</script>

<template>
  <nav class="mobileNav" aria-label="เมนูงาน">
    <RouterLink
      v-for="item in items"
      :key="item.name"
      :to="{ name: item.name, params: { eventId: props.eventId } }"
      :aria-label="item.accessibleLabel || item.mobileLabel"
      :class="{ active: activeParent === item.name }"
      :aria-current="activeParent === item.name ? 'page' : undefined"
    >
      <PixelIcon :name="item.refIcon" />
      <span>{{ item.mobileLabel }}</span>
    </RouterLink>

    <button
      type="button"
      :aria-current="moreActive ? 'page' : undefined"
      :class="{ active: moreActive }"
      @click="openMore"
    >
      <PixelIcon name="menu" />
      <span>เพิ่มเติม</span>
    </button>
  </nav>
</template>
