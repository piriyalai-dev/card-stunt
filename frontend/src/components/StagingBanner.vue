<script setup lang="ts">
// ⚠️ แถบเตือน Staging — แสดงเฉพาะหน้าแรก / หน้า Login (ไม่ทั่วทั้งระบบ)
//    เปิดเมื่อ build ด้วย VITE_APP_ENV=staging
// ⚠️ แถบเตือน Staging — ซ่อนเมื่ออยู่ใน iframe (PIRIvoice ตัวแม่แสดงให้แล้ว กันซ้ำ)
const isStaging = import.meta.env.VITE_APP_ENV === 'staging' && window.self === window.top
</script>

<template>
  <div
    v-if="isStaging"
    class="w-full bg-amber-400 px-4 py-2 text-center text-sm font-bold text-stone-900"
  >
    ⚠️ นี่คือระบบทดสอบ (Staging) — ข้อมูลที่นี่ไม่ใช่ข้อมูลจริง
  </div>
</template>
