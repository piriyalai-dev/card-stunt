<script setup lang="ts">
import { computed } from 'vue'
import { RouterLink, useRoute } from 'vue-router'
import {
  getEventBottomNavItems,
  isEventMoreRoute,
  resolveEventWorkspaceParent,
} from '@/constants/nav'
import { useAuthStore } from '@/stores/auth'

/**
 * 📱 Bottom Navigation / Compact Rail ของงาน — มือถือและจอ landscape เตี้ย (ซ่อนบน `lg`)
 *
 * - แหล่งข้อมูลเดียวกับ sidebar เดสก์ท็อป (`@/constants/nav`)
 * - 5 ช่อง: ภาพรวม / ฉาก / ที่นั่ง (aria-label "คนและที่นั่ง") / คิวสด / เพิ่มเติม
 * - `flowMode` (อักษร 200%): เข้าสู่ flow ปกติและ wrap แถว ไม่บังเนื้อหา
 * - `railMode` (จอเตี้ยแนวนอน เช่น 844×390): ย้ายเป็นแถบซ้ายกว้าง 82px
 */
const props = withDefaults(
  defineProps<{
    eventId: number
    moreOpen?: boolean
    flowMode?: boolean
    railMode?: boolean
  }>(),
  { moreOpen: false, flowMode: false, railMode: false },
)

const emit = defineEmits<{ 'open-more': [] }>()

const route = useRoute()
const authStore = useAuthStore()

const items = computed(() => getEventBottomNavItems((perm) => authStore.hasPermission(perm)))
const activeParent = computed(() => resolveEventWorkspaceParent(route.name))
const moreActive = computed(() => isEventMoreRoute(route.name))

const navClass = computed(() => {
  if (props.flowMode) {
    return 'border-t border-line bg-surface pb-safe lg:hidden'
  }
  if (props.railMode) {
    return 'fixed inset-y-0 left-0 z-40 flex w-[82px] flex-col justify-start gap-1 overflow-y-auto border-r border-line bg-surface px-1 py-2 lg:hidden'
  }
  return 'fixed inset-x-0 bottom-0 z-40 border-t border-line bg-surface pb-safe lg:hidden'
})

const listClass = computed(() => {
  if (props.flowMode) {
    return 'flex flex-wrap items-stretch'
  }
  if (props.railMode) {
    return 'flex flex-col gap-1'
  }
  return 'grid'
})

const listStyle = computed(() =>
  !props.flowMode && !props.railMode
    ? { gridTemplateColumns: `repeat(${items.value.length + 1}, minmax(0, 1fr))` }
    : undefined,
)

const itemBaseClass = computed(() => {
  if (props.flowMode) {
    return 'flex min-h-[56px] min-w-[48px] basis-[30%] flex-1 flex-col items-center justify-center gap-1 px-1.5 py-2 text-center'
  }
  if (props.railMode) {
    return 'flex min-h-[52px] min-w-[48px] flex-col items-center justify-center gap-1 rounded-control px-1 py-1.5 text-center'
  }
  return 'flex min-h-[56px] min-w-[48px] flex-col items-center justify-center gap-1 px-0.5 py-1.5 text-center'
})
</script>

<template>
  <nav :class="navClass" aria-label="เมนูงาน">
    <div :class="listClass" :style="listStyle">
      <RouterLink
        v-for="item in items"
        :key="item.name"
        :to="{ name: item.name, params: { eventId: props.eventId } }"
        :aria-label="item.accessibleLabel"
        :class="[
          itemBaseClass,
          activeParent === item.name ? 'font-semibold text-brand' : 'font-medium text-ink-2',
          props.railMode && activeParent === item.name ? 'bg-brand-tint' : '',
        ]"
        :aria-current="activeParent === item.name ? 'page' : undefined"
      >
        <i :class="['bi', item.icon, 'text-[20px] leading-none']" aria-hidden="true" />
        <span class="max-w-full truncate text-[12px] leading-tight">{{ item.mobileLabel }}</span>
      </RouterLink>

      <button
        type="button"
        aria-haspopup="dialog"
        :aria-expanded="props.moreOpen"
        :aria-current="moreActive && !props.moreOpen ? 'page' : undefined"
        :class="[
          itemBaseClass,
          moreActive || props.moreOpen ? 'font-semibold text-brand' : 'font-medium text-ink-2',
          props.railMode && (moreActive || props.moreOpen) ? 'bg-brand-tint' : '',
        ]"
        @click="emit('open-more')"
      >
        <i class="bi bi-grid text-[20px] leading-none" aria-hidden="true" />
        <span class="max-w-full truncate text-[12px] leading-tight">เพิ่มเติม</span>
      </button>
    </div>
  </nav>
</template>
