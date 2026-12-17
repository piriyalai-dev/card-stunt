<script setup lang="ts">
import { onBeforeUnmount, onMounted, ref } from 'vue'
import { RouterLink } from 'vue-router'
import type { DropdownItem } from '@/components/ui/types'

/**
 * ▾ เมนูเลื่อนลงขนาดเล็ก — สำหรับปุ่ม `⋮` / โปรไฟล์ในหัวแถบ
 *
 * ใช้กับรายการ "เลือก action" ที่ไม่ใช่ฟอร์ม (เช่น กลับ PIRIvoice / ออกจากระบบ / หน้าระบบ)
 * ปิดเองเมื่อกดข้างนอก หรือกด Escape
 */
const props = defineProps<{
  items: DropdownItem[]
  /** aria-label ของปุ่มเปิดเมนู */
  label: string
}>()

const open = ref(false)
const root = ref<HTMLElement | null>(null)

function close(): void {
  open.value = false
}
function toggle(): void {
  open.value = !open.value
}
function pick(item: DropdownItem): void {
  if (item.onClick) item.onClick()
  close()
}

function onDocPointerDown(event: PointerEvent): void {
  if (root.value && !root.value.contains(event.target as Node)) close()
}
function onKeydown(event: KeyboardEvent): void {
  if (event.key === 'Escape') close()
}

onMounted(() => {
  document.addEventListener('pointerdown', onDocPointerDown)
  document.addEventListener('keydown', onKeydown)
})
onBeforeUnmount(() => {
  document.removeEventListener('pointerdown', onDocPointerDown)
  document.removeEventListener('keydown', onKeydown)
})
</script>

<template>
  <div ref="root" class="relative">
    <button
      type="button"
      class="flex h-12 w-12 shrink-0 items-center justify-center rounded-control text-ink-2 transition-colors hover:bg-canvas hover:text-ink-1"
      :aria-label="props.label"
      aria-haspopup="menu"
      :aria-expanded="open"
      @click="toggle"
    >
      <slot name="trigger"><i class="bi bi-three-dots-vertical text-xl" aria-hidden="true" /></slot>
    </button>

    <Transition name="dropdown">
      <div
        v-if="open"
        role="menu"
        class="absolute right-0 top-full z-50 mt-1 w-60 overflow-hidden rounded-control border border-line bg-surface py-1 shadow-sheet"
      >
        <RouterLink
          v-for="item in props.items.filter((i) => i.to !== undefined)"
          :key="item.label"
          :to="item.to!"
          role="menuitem"
          class="flex min-h-[48px] items-center gap-2.5 px-3 py-2.5 text-sm hover:bg-canvas"
          :class="item.danger ? 'text-danger' : 'text-ink-1'"
          @click="close"
        >
          <i v-if="item.icon" :class="['bi', item.icon]" aria-hidden="true" />
          <span class="min-w-0 truncate">{{ item.label }}</span>
        </RouterLink>
        <button
          v-for="item in props.items.filter((i) => i.to === undefined)"
          :key="item.label"
          type="button"
          role="menuitem"
          class="flex min-h-[48px] w-full items-center gap-2.5 px-3 py-2.5 text-left text-sm hover:bg-canvas"
          :class="item.danger ? 'text-danger' : 'text-ink-1'"
          @click="pick(item)"
        >
          <i v-if="item.icon" :class="['bi', item.icon]" aria-hidden="true" />
          <span class="min-w-0 truncate">{{ item.label }}</span>
        </button>
      </div>
    </Transition>
  </div>
</template>

<style scoped>
.dropdown-enter-active,
.dropdown-leave-active {
  transition: opacity 0.12s ease, transform 0.12s ease;
}
.dropdown-enter-from,
.dropdown-leave-to {
  opacity: 0;
  transform: translateY(-4px);
}
</style>
