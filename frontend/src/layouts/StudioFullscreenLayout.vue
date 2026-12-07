<script setup lang="ts">
import { RouterView } from 'vue-router'
</script>

<template>
  <!-- Pixel Studio and the stadium preview own the full viewport. -->
  <div class="min-h-[100dvh] bg-canvas font-sans text-ink-1">
    <RouterView :key="$route.path" />
  </div>
</template>
