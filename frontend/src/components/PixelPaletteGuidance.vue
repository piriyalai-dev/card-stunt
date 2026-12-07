<script setup lang="ts">
defineProps<{ eventName: string; sides: readonly ('A' | 'B')[] }>()
</script>

<template>
  <p v-if="sides.length" class="rounded-control border border-warn/30 bg-warn-soft px-3 py-2 text-sm text-warn" role="status">
    กิจกรรม {{ eventName }} ยังไม่มีชุดสีสำหรับ {{ sides.map((side) => `ด้าน ${side}`).join(' และ ') }}
    กรุณาแจ้งผู้ดูแลกิจกรรมให้กำหนดชุดสีด้านที่ระบุ
  </p>
</template>
