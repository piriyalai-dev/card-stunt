<script setup lang="ts">
import { computed } from 'vue'
import { RouterLink, useRoute } from 'vue-router'
import { useAuthStore } from '@/stores/auth'

/**
 * 🧭 Sidebar ซ้ายของงาน — เดสก์ท็อปเท่านั้น (`lg`)
 * เมนูทั้ง 6 หน้า + ตั้งค่างาน (แทน Bottom Nav ของมือถือ)
 */
const props = defineProps<{ eventId: number }>()

const route = useRoute()
const authStore = useAuthStore()

const ITEMS = [
  { name: 'event-overview', label: 'ภาพรวม', icon: 'bi-house-door', permission: null },
  { name: 'event-stands', label: 'ตั้งค่าแสตน', icon: 'bi-grid-3x3-gap', permission: 'MANAGE_STANDS' },
  { name: 'event-palettes', label: 'ชุดสี', icon: 'bi-palette', permission: 'MANAGE_PALETTES' },
  { name: 'event-stunts', label: 'ฉาก', icon: 'bi-easel2', permission: 'MANAGE_STUNTS' },
  { name: 'event-live', label: 'คิวสด', icon: 'bi-broadcast', permission: 'CONTROL_LIVE' },
  { name: 'event-exports', label: 'รายชื่อ & ส่งออก', icon: 'bi-file-earmark-arrow-down', permission: 'EXPORT' },
  { name: 'event-settings', label: 'ตั้งค่างาน', icon: 'bi-gear', permission: 'MANAGE_EVENTS' },
] as const

const items = computed(() =>
  ITEMS.filter((i) => !i.permission || authStore.hasPermission(i.permission)),
)
</script>

<template>
  <aside class="hidden w-60 shrink-0 flex-col border-r border-line bg-surface lg:flex">
    <nav class="flex-1 overflow-y-auto px-3 py-4">
      <div class="px-2 pb-1 text-caption font-semibold text-ink-3">เมนูงาน</div>
      <RouterLink
        v-for="item in items"
        :key="item.name"
        :to="{ name: item.name, params: { eventId: props.eventId } }"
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
  </aside>
</template>
