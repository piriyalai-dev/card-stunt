<script setup lang="ts">
import { RouterLink } from 'vue-router'
import type { RouteLocationRaw } from 'vue-router'

defineProps<{ to?: RouteLocationRaw; compact?: boolean }>()
</script>

<template>
  <RouterLink v-if="to" :to="to" class="brand" aria-label="Pixel · กลับหน้างานทั้งหมด">
    <svg viewBox="0 0 32 32" aria-hidden="true">
      <path fill="#a51d36" d="M1 1H23V6H29V19H23V24H10V31H1Z" />
      <path fill="white" d="M10 8H20V16H10Z" />
      <path fill="#e47874" d="M24 25H30V31H24Z" />
    </svg>
    <div v-if="!compact">
      <b>Pixel</b>
      <small>PIRIVOICE</small>
    </div>
  </RouterLink>
  <div v-else class="brand">
    <svg viewBox="0 0 32 32" aria-hidden="true">
      <path fill="#a51d36" d="M1 1H23V6H29V19H23V24H10V31H1Z" />
      <path fill="white" d="M10 8H20V16H10Z" />
      <path fill="#e47874" d="M24 25H30V31H24Z" />
    </svg>
    <div v-if="!compact">
      <b>Pixel</b>
      <small>PIRIVOICE</small>
    </div>
  </div>
</template>
