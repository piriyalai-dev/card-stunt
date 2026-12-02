<script setup lang="ts">
const props = defineProps<{ lifecycle: string }>()

const labels: Record<string, string> = {
  preparation: 'เตรียมงาน',
  rehearsal: 'ซ้อม',
  lockdown: 'ล็อก',
  showcase: 'หลังจบงาน',
}
</script>

<template>
  <span class="st-badge" :class="`st-badge--${props.lifecycle}`">
    {{ labels[props.lifecycle] ?? props.lifecycle }}
  </span>
</template>
