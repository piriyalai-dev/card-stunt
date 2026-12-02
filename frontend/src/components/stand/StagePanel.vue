<script setup lang="ts">
defineProps<{ title?: string; meta?: string }>()
</script>

<template>
  <section class="st-panel">
    <div v-if="title || $slots.actions" class="st-between" style="margin-bottom: 10px">
      <div>
        <h2 v-if="title" class="st-panel-title">{{ title }}</h2>
        <p v-if="meta" class="st-panel-meta">{{ meta }}</p>
      </div>
      <slot name="actions" />
    </div>
    <slot />
  </section>
</template>
