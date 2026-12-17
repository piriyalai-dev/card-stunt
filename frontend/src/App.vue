<script setup lang="ts">
import { RouterView, useRoute } from 'vue-router';
import { provideViewerCueLock } from '@/composables/viewerCueLock';

const route = useRoute();
provideViewerCueLock();
</script>

<template>
  <RouterView v-slot="{ Component }">
    <component :is="Component" :key="route.path" />
  </RouterView>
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
