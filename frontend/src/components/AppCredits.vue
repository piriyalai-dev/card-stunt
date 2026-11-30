<script setup lang="ts">
import { computed } from 'vue'

/**
 * 💳 เครดิตท้ายหน้าแบบมินิมอล — บรรทัดเดียว ไม่มีโลโก้/wordmark/การ์ด
 *
 * - ใช้เฉพาะ design token (`line` / `ink-*` / `brand`) ⇒ ห้ามใช้ hex หรือ neutral-400
 *   (ink-3 = #6B6F76 ยังผ่าน AA 5.05:1 · neutral-400 บนขาวได้แค่ ~2.5:1)
 * - ชื่อผู้พัฒนาแยกด้วย `font-medium` เท่านั้น — ไม่เข้มสี ไม่ตัวหนา
 * - ⚠️ เป็น **เนื้อหา** อย่างเดียว ไม่มี `<footer>` เอง — หน้าเจ้าบ้านใส่ shell ของตัวเอง
 *   (แดชบอร์ด = `mt-auto` ดันล่างสุด · นักเรียน = ท้าย scroll ของหน้าแรก)
 */
withDefaults(defineProps<{ showContact?: boolean }>(), { showContact: true })

const year = computed(() => new Date().getFullYear())
</script>

<template>
  <div class="w-full select-none bg-transparent px-4 py-4 text-center">
    <!-- แถวลิงก์ — แสดงเฉพาะจุดที่มีลิงก์เดิมอยู่แล้ว -->
    <div
      v-if="showContact"
      class="mb-1.5 flex flex-wrap items-center justify-center gap-x-2.5 gap-y-1 text-[11px] text-ink-3"
    >
      <a
        href="mailto:singto1597@gmail.com"
        class="transition-colors hover:text-ink-2 focus-visible:ring-2 focus-visible:ring-brand focus-visible:outline-none"
      >ติดต่อผู้ดูแล</a>
    </div>

    <!-- ลิขสิทธิ์ + ผู้พัฒนา — บรรทัดเดียวบน sm+, สองบรรทัดชิดกันบนมือถือ -->
    <div
      class="flex flex-col items-center justify-center gap-x-1.5 gap-y-0.5 text-[11px] leading-normal text-ink-3 sm:flex-row"
    >
      <span class="whitespace-nowrap">© {{ year }} Pixel Stand</span>
      <span class="hidden text-line sm:inline" aria-hidden="true">·</span>
      <span class="whitespace-nowrap">
        พัฒนาโดย
        <a
          href="https://www.singto1597.xyz/"
          target="_blank"
          rel="noopener noreferrer"
          class="font-medium text-ink-3 underline-offset-2 transition-colors hover:text-ink-2 hover:underline focus-visible:ring-2 focus-visible:ring-brand focus-visible:outline-none"
        >นายพัฒนพล สุธรรม</a>
      </span>
    </div>
  </div>
</template>
