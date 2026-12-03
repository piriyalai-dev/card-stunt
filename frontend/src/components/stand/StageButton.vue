<script setup lang="ts">
withDefaults(
  defineProps<{
    variant?: 'solid' | 'outline' | 'ghost'
    size?: 'sm' | 'md' | 'lg'
    type?: 'button' | 'submit' | 'reset'
    disabled?: boolean
  }>(),
  { variant: 'solid', size: 'md', type: 'button', disabled: false },
)

defineEmits<{ (event: 'click', payload: MouseEvent): void }>()
</script>

<template>
  <button
    :type="type"
    :disabled="disabled"
    class="st-btn"
    :class="[`st-btn--${variant}`, size !== 'md' ? `st-btn--${size}` : '']"
    @click="$emit('click', $event)"
  >
    <slot />
  </button>
</template>
