<script setup lang="ts">
defineProps<{ eventName: string; sides: readonly ('A' | 'B')[] }>()
</script>

<template>
  <p v-if="sides.length" class="notice" role="status">
    กิจกรรม {{ eventName }} ยังไม่มีชุดสีสำหรับ {{ sides.map((side) => `ด้าน ${side}`).join(' และ ') }}
    กรุณาแจ้งผู้ดูแลกิจกรรมให้กำหนดชุดสีด้านที่ระบุ
  </p>
</template>

<style scoped>
/* Reference `.pixel-ref .notice` amber tone — kept local so the notice also
   renders correctly when mounted outside a `.pixel-ref` root. */
.notice {
  background: #fff5e4;
  color: #814902;
  padding: 12px 14px;
  border-radius: 10px;
  font-size: 14px;
  line-height: 1.5;
  margin: 10px 0;
  overflow-wrap: anywhere;
}
</style>
