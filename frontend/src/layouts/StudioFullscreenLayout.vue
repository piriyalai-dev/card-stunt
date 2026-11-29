<script setup lang="ts">
import { RouterView } from 'vue-router'
</script>

<template>
  <!-- 🎨 เต็มหน้าจอสำหรับเครื่องมือวาด (Pixel Studio / แปลงรูป) — ไม่อยู่ใน max-w-5xl shell แล้ว
       ⚠️ Phase 5 จะเปลี่ยน Pixel Studio เป็น `h-[100dvh] overflow-hidden` แบบล็อก · ตอนนี้ `min-h` เผื่อ convert เลื่อนได้ -->
  <div class="min-h-[100dvh] bg-canvas font-sans text-ink-1">
    <RouterView />
  </div>
</template>
