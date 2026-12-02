<script setup lang="ts">
import { computed } from 'vue'
import { RouterLink, useRoute } from 'vue-router'
import { useAuthStore } from '@/stores/auth'

/**
 * 📱 Bottom Navigation ของงาน — มือถือเท่านั้น (ซ่อนบน `lg`)
 * แทนแถบแท็บแนวนอนเดิมที่โดนตัดขอบ · แสดงครบทุกเมนูโดยไม่ต้องปัดซ้ายขวา
 *
 * 📐 ทำแบบ PIRIvoice `MainLayout` — แถบ **fixed** อยู่ล่างตลอด และ scroll container
 *    จองพื้นที่ด้วย `padding-bottom: calc(var(--event-nav-h) + env(safe-area-inset-bottom) + 1rem)`
 *    (ตั้ง `--event-nav-h` ที่ `EventWorkspaceLayout`) ⇒ ไม่ทับเนื้อหา และแถบไม่หาย
 *    ระหว่างเลื่อน
 */
const props = defineProps<{ eventId: number; mode?: 'card_stunt' | 'cheering_stand' }>()

const route = useRoute()
const authStore = useAuthStore()

// 5 แท็บหลัก — "รายชื่อ & ส่งออก" ย้ายไปเมนู ⋮ (top bar) แล้ว
// โหมดแสตนเชียร์ใช้ชุดเมนูของตัวเอง (palettes/live queue เป็นของแปรอักษร)
const items = computed(() => {
  const base =
    props.mode === 'cheering_stand'
      ? [
          { name: 'event-overview', label: 'ภาพรวม', icon: 'bi-house-door', permission: null as string | null },
          { name: 'event-stands', label: 'แสตน', icon: 'bi-grid-3x3-gap', permission: 'MANAGE_STANDS' as string | null },
          { name: 'event-sections', label: 'ใบเพลง', icon: 'bi-music-note-list', permission: 'MANAGE_SECTIONS' as string | null },
          { name: 'event-props', label: 'อุปกรณ์', icon: 'bi-hand-index-thumb', permission: 'MANAGE_PROPS' as string | null },
          { name: 'event-conductor', label: 'คุมแสตน', icon: 'bi-megaphone', permission: 'CONTROL_LIVE' as string | null },
        ]
      : [
          { name: 'event-overview', label: 'ภาพรวม', icon: 'bi-house-door', permission: null as string | null },
          { name: 'event-stands', label: 'แสตน', icon: 'bi-grid-3x3-gap', permission: 'MANAGE_STANDS' as string | null },
          { name: 'event-palettes', label: 'ชุดสี', icon: 'bi-palette', permission: 'MANAGE_PALETTES' as string | null },
          { name: 'event-stunts', label: 'ฉาก', icon: 'bi-easel2', permission: 'MANAGE_STUNTS' as string | null },
          { name: 'event-live', label: 'คิวสด', icon: 'bi-broadcast', permission: 'CONTROL_LIVE' as string | null },
        ]
  return base.filter((i) => !i.permission || authStore.hasPermission(i.permission))
})
</script>

<template>
  <nav
    class="fixed inset-x-0 bottom-0 z-40 border-t border-line bg-surface pb-safe lg:hidden"
    aria-label="เมนูงาน"
  >
    <div
      class="grid"
      :style="{ gridTemplateColumns: `repeat(${items.length}, minmax(0, 1fr))` }"
    >
      <RouterLink
        v-for="item in items"
        :key="item.name"
        :to="{ name: item.name, params: { eventId: props.eventId } }"
        class="flex min-h-[52px] flex-col items-center justify-center gap-1 px-1 py-1.5"
        :class="route.name === item.name ? 'text-brand' : 'text-ink-2'"
        :aria-current="route.name === item.name ? 'page' : undefined"
      >
        <i :class="['bi', item.icon, 'text-[20px] leading-none']" aria-hidden="true" />
        <span class="text-[11px] font-medium leading-none">{{ item.label }}</span>
      </RouterLink>
    </div>
  </nav>
</template>
