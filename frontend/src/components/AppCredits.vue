<script setup lang="ts">
import { computed } from 'vue'

/**
 * 🏛️ บล็อกเครดิตท้ายหน้า — ย่อเวอร์ชันของ footer หน้า Landing (PIRIvoice)
 *
 * - Landing มี footer เต็มรูปแบบ (โลโก้ + wordmark + ลิงก์ + ผู้พัฒนา) หน้านี้พามาใช้
 *   ในแอปแบบย่อ โดยเปลี่ยน wordmark เป็น **Pixel Stand** และเหลือลิงก์ที่เข้ากับระบบนี้
 * - ใช้เฉพาะ design token (`line` / `ink-*` / `brand`) ⇒ ห้ามใช้ hex ในไฟล์นี้
 *   (ด่าน lint:colors / lint:palette)
 * - ⚠️ เป็น **เนื้อหา** อย่างเดียว ไม่มี `<footer>` เอง — หน้าเจ้าบ้านใส่ shell ของตัวเอง
 *   (แดชบอร์ด = ขอบในคอลัมน์เนื้อหา · นักเรียน = ท้าย scroll ของหน้าแรก) เพื่อไม่บังคับ
 *   ระยะขอบของสองหน้าที่ layout ต่างกันให้เหมือนกัน
 */
withDefaults(defineProps<{ showContact?: boolean }>(), { showContact: true })

const year = computed(() => new Date().getFullYear())
</script>

<template>
  <div class="flex flex-col items-center gap-4 text-center">
    <!-- โลโก้โรงเรียน + สภา + wordmark (แบบย่อของ footer Landing) -->
    <div class="flex flex-col items-center gap-3">
      <div class="flex items-center gap-3">
        <img
          src="/logos/school-logo.png"
          alt="ตราโรงเรียนพิริยาลัยจังหวัดแพร่"
          class="h-9 w-auto object-contain opacity-70 grayscale transition-all hover:opacity-100 hover:grayscale-0"
        />
        <span class="h-6 w-px bg-line" aria-hidden="true" />
        <img
          src="/logos/council-logo.png"
          alt="ตราสภานักเรียน"
          class="h-9 w-auto object-contain opacity-70 grayscale transition-all hover:opacity-100 hover:grayscale-0"
        />
      </div>
      <div>
        <p class="text-[15px] font-bold text-ink-1">
          Pixel <span class="text-ink-3">Stand</span>
        </p>
        <p class="mt-0.5 text-[11px] font-semibold uppercase tracking-widest text-ink-3">
          Student Council
        </p>
      </div>
    </div>

    <p class="text-[13px] font-medium text-ink-2">
      ระบบแปรอักษรกีฬาสี · โรงเรียนพิริยาลัยจังหวัดแพร่
    </p>

    <!-- ลิงก์เสริม — ติดต่อผู้ดูแล (เหมือน Landing ที่มีช่องทางติดต่อสภานักเรียน) -->
    <div
      v-if="showContact"
      class="flex flex-wrap items-center justify-center gap-x-4 gap-y-1 text-[12.5px] font-semibold text-ink-3"
    >
      <a
        href="mailto:contact@piriyalai.ac.th"
        class="inline-flex min-h-11 items-center rounded-md px-1 transition-colors hover:text-brand focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-brand"
      >
        <i class="bi bi-envelope mr-1.5" aria-hidden="true"></i>ติดต่อผู้ดูแล
      </a>
    </div>

    <!-- ลิขสิทธิ์ + ผู้พัฒนา (ปี ค.ศ. — ตรงกับ footer เดิมของหน้า Login) -->
    <div
      class="flex flex-col items-center gap-1.5 text-[11.5px] font-medium text-ink-3 sm:flex-row sm:gap-2"
    >
      <span>© {{ year }} Pixel Stand · สงวนลิขสิทธิ์</span>
      <span class="hidden text-line sm:inline" aria-hidden="true">•</span>
      <a
        href="https://www.singto1597.xyz/"
        target="_blank"
        rel="noopener noreferrer"
        class="inline-flex min-h-11 items-center gap-1 rounded-md px-1 transition-colors hover:text-brand focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-brand"
      >
        <i class="bi bi-code-square" aria-hidden="true"></i>
        พัฒนาโดย <span class="font-bold">นายพัฒนพล สุธรรม</span>
      </a>
    </div>
  </div>
</template>
