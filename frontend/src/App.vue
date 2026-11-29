<script setup lang="ts">
import { RouterView, useRoute } from 'vue-router';
import InstallPrompt from '@/components/InstallPrompt.vue';

const route = useRoute();

// ⚠️ แถบเตือน Staging — แสดงเมื่อ build ด้วย VITE_APP_ENV=staging (กันนักเรียนหลงเข้ามา)
const isStaging = import.meta.env.VITE_APP_ENV === 'staging';
</script>

<template>
  <!-- ⚠️ แถบเตือน: ระบบทดสอบ (Staging) -->
  <div
    v-if="isStaging"
    class="sticky top-0 z-50 bg-amber-400 px-4 py-2 text-center text-sm font-bold text-stone-900"
  >
    ⚠️ นี่คือระบบทดสอบ (Staging) — ข้อมูลที่นี่ไม่ใช่ข้อมูลจริง
  </div>

  <RouterView v-slot="{ Component }">
    <!-- Login: standalone — render ตรง ไม่ซ้อน transition (MainLayout มีของตัวเอง)
         หน้าอื่น: อยู่ใน MainLayout แล้ว จะ animate ข้างในเอง -->
    <component :is="Component" :key="route.path" />
  </RouterView>

  <!-- PWA: ชวนติดตั้ง + แจ้งเวอร์ชันใหม่ (ครอบทุกหน้า — admin + viewer) -->
  <InstallPrompt />
</template>

<style>
/* Global Styles can go here */
body {
  /* #FAFAF9 = stone-50 โทนกระดาษเดียวกับ Landing (แทน #FAFAFC แบบเดิม) */
  @apply bg-[#FAFAF9] text-stone-900;
  margin: 0;
  /* ฟอนต์หลัก Noto Sans Thai (ไทย) — fallback sans-serif เสมอ (ตรงกับ tailwind.config + main.css) */
  font-family: 'Noto Sans Thai', Tahoma, Arial, system-ui, -apple-system, sans-serif;
}
</style>
