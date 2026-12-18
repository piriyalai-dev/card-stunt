<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { absoluteApiUrl } from '@/services/publicApi'

/**
 * Full-bleed 165:45 scene image. Never crops the real 165×45 art; falls back
 * to the reference art URL and finally a neutral code placeholder.
 */
const props = defineProps<{
  previewUrl?: string | null
  fallbackUrl?: string | null
  code?: string | null
  alt?: string
}>()

const triedFallback = ref(false)
const failed = ref(false)

watch([() => props.previewUrl, () => props.fallbackUrl], () => {
  triedFallback.value = false
  failed.value = false
})

const src = computed<string | null>(() => {
  const primary = absoluteApiUrl(props.previewUrl)
  const backup = absoluteApiUrl(props.fallbackUrl)
  if (!triedFallback.value && primary) return primary
  return backup
})

function onError(): void {
  if (!triedFallback.value && props.previewUrl && props.fallbackUrl) {
    triedFallback.value = true
    return
  }
  failed.value = true
}
</script>

<template>
  <div class="art px-art">
    <img
      v-if="src && !failed"
      :src="src"
      :alt="alt || `ภาพฉาก ${props.code ?? ''}`"
      @error="onError"
    />
    <span v-else class="px-art-fallback">{{ props.code || '—' }}</span>
  </div>
</template>
