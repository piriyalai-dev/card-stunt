<script setup lang="ts">
/**
 * 🔒 ลายน้ำไดนามิก (Phase 5.1) — รหัสที่นั่ง · รหัส/ชื่อนักเรียน · เวลาปัจจุบัน
 *
 * - ครอบทั้งหน้าจอผู้ชม (fixed, pointer-events-none) ⇒ ถ่ายภาพหน้าจอออกไปก็ยังเห็นว่าเป็นของใคร
 * - อัปเดตเวลาทุก 30 วิ (ตั้งใจให้ screenshot เก่าใช้ซ้ำไม่ได้)
 */
import { computed, onBeforeUnmount, onMounted, ref } from 'vue'

const props = defineProps<{ text: string; enabled?: boolean }>()

const now = ref(new Date())
let timer: number | null = null

onMounted(() => {
  timer = window.setInterval(() => (now.value = new Date()), 30_000)
})
onBeforeUnmount(() => {
  if (timer) window.clearInterval(timer)
})

const stamp = computed(() =>
  now.value.toLocaleString('th-TH', {
    day: '2-digit',
    month: '2-digit',
    hour: '2-digit',
    minute: '2-digit',
  }),
)
const label = computed(() => (props.text ? `${props.text} · ${stamp.value}` : stamp.value))
const tiles = Array.from({ length: 24 }, (_, i) => i)
</script>

<template>
  <div
    v-if="enabled !== false"
    class="pointer-events-none fixed inset-0 z-[60] select-none overflow-hidden opacity-[0.07]"
    aria-hidden="true"
  >
    <div class="grid h-full w-full grid-cols-3 grid-rows-8">
      <span v-for="i in tiles" :key="i" class="flex items-center justify-center">
        <span class="rotate-[-28deg] whitespace-nowrap text-[10px] font-semibold text-ink-1">
          {{ label }}
        </span>
      </span>
    </div>
  </div>
</template>
