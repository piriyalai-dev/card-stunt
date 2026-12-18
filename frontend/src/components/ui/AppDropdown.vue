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
      class="px-drop-trigger flex h-12 w-12 shrink-0 items-center justify-center rounded-[10px] text-[#5a6878] transition-colors hover:bg-[#f0f2f5] hover:text-[#1a2433] focus-visible:outline focus-visible:outline-[3px] focus-visible:outline-offset-2 focus-visible:outline-[#3b70bd]"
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
        class="px-drop-menu absolute right-0 top-full z-50 mt-1.5 w-60 overflow-hidden rounded-[12px] border border-[#e3e6eb] bg-white py-1.5 shadow-[0_12px_32px_rgba(15,25,40,0.16)]"
      >
        <RouterLink
          v-for="item in props.items.filter((i) => i.to !== undefined)"
          :key="item.label"
          :to="item.to!"
          role="menuitem"
          class="px-drop-item flex min-h-[48px] items-center gap-2.5 px-3.5 py-2.5 text-[15px] hover:bg-[#f0f2f5]"
          :class="item.danger ? 'text-[#a51d36]' : 'text-[#1a2433]'"
          @click="close"
        >
          <i v-if="item.icon" :class="['bi', item.icon]" aria-hidden="true" />
          <span class="min-w-0 break-words">{{ item.label }}</span>
        </RouterLink>
        <button
          v-for="item in props.items.filter((i) => i.to === undefined)"
          :key="item.label"
          type="button"
          role="menuitem"
          class="px-drop-item flex min-h-[48px] w-full items-center gap-2.5 px-3.5 py-2.5 text-left text-[15px] hover:bg-[#f0f2f5]"
          :class="item.danger ? 'text-[#a51d36]' : 'text-[#1a2433]'"
          @click="pick(item)"
        >
          <i v-if="item.icon" :class="['bi', item.icon]" aria-hidden="true" />
          <span class="min-w-0 break-words">{{ item.label }}</span>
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
