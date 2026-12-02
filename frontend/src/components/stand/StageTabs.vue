<script setup lang="ts">
export interface StageTabItem {
  key: string
  label: string
  icon?: string
}

defineProps<{ modelValue: string; items: StageTabItem[] }>()
defineEmits<{ (event: 'update:modelValue', value: string): void }>()
</script>

<template>
  <nav class="st-tabs" aria-label="แท็บ">
    <button
      v-for="item in items"
      :key="item.key"
      type="button"
      class="st-tab"
      :class="{ 'st-tab--active': item.key === modelValue }"
      @click="$emit('update:modelValue', item.key)"
    >
      <i v-if="item.icon" :class="`bi ${item.icon}`" aria-hidden="true" />
      {{ item.label }}
    </button>
  </nav>
</template>
