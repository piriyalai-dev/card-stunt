<script setup lang="ts">
/**
 * Student readiness action (Reference `student()` foot control).
 *
 * Explicit actions only — never toggles from cache. The surrounding foot/group
 * layout (reference `.foot .group`) comes from the caller; this component owns
 * only the primary action so the ready button and help button split the row.
 */
withDefaults(
  defineProps<{
    ordinal: number | null
    ready: boolean
    busy: boolean
    message: string
    closed?: boolean
    collecting?: boolean
    followLive?: boolean
    offline?: boolean
  }>(),
  { closed: false, collecting: true, followLive: true, offline: false },
)

const emit = defineEmits<{ confirm: []; withdraw: []; resume: [] }>()
</script>

<template>
  <div v-if="closed" class="kDone" role="status">พักรอบ</div>
  <button
    v-else-if="followLive === false"
    type="button"
    class="primary resumeBtn"
    :disabled="busy || offline"
    @click="emit('resume')"
  >
    กลับคิวสด{{ ordinal !== null ? ` ${ordinal}` : '' }}
  </button>
  <div v-else-if="ready" class="kDone" role="status">
    ✓ พร้อมคิว {{ ordinal ?? '—' }} แล้ว
  </div>
  <button
    v-else
    type="button"
    class="primary readyBtn"
    :disabled="busy || offline || !collecting"
    @click="emit('confirm')"
  >
    {{ busy ? 'กำลังส่ง…' : offline ? 'ออฟไลน์' : !collecting ? 'ปิดรับการยืนยัน' : 'เปิดแล้ว พร้อม' }}
  </button>
</template>
