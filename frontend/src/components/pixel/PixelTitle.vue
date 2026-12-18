<script setup lang="ts">
defineProps<{ title: string }>()
</script>

<template>
  <div class="title">
    <div class="row">
      <h1>{{ title }}</h1>
      <slot name="badge" />
    </div>
    <div class="actions">
      <slot name="actions" />
    </div>
  </div>
</template>
