<script setup lang="ts">
import { onBeforeUnmount, onMounted, ref } from 'vue'
import type { StageMenuItem } from './types'

defineProps<{ items: StageMenuItem[]; label?: string }>()

const open = ref(false)
const root = ref<HTMLElement | null>(null)

function onDocumentClick(event: MouseEvent) {
  if (open.value && root.value && !root.value.contains(event.target as Node)) {
    open.value = false
  }
}

function run(item: StageMenuItem) {
  open.value = false
  item.onClick()
}

onMounted(() => document.addEventListener('click', onDocumentClick))
onBeforeUnmount(() => document.removeEventListener('click', onDocumentClick))
</script>

<template>
  <div ref="root" class="st-menu">
    <button
      type="button"
      class="st-btn st-btn--ghost st-btn--sm"
      :aria-label="label || 'เมนู'"
      @click.stop="open = !open"
    >
      <i class="bi bi-three-dots-vertical text-lg" aria-hidden="true" />
    </button>

    <div v-if="open" class="st-menu-pop" @click.stop>
      <button
        v-for="item in items"
        :key="item.label"
        type="button"
        class="st-menu-item"
        :class="{ 'st-menu-item--danger': item.danger }"
        @click="run(item)"
      >
        <i v-if="item.icon" :class="`bi ${item.icon}`" aria-hidden="true" />
        {{ item.label }}
      </button>
    </div>
  </div>
</template>
