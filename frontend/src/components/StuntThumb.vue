<script setup lang="ts">
/**
 * 🖼️ พรีวิวภาพพิกเซลของฉาก — ใช้ซ้ำทั้งหน้า StuntManager และ LiveControl
 *
 * - แสดงภาพพิกเซลจริงจาก `previewUrl` (Signed PNG, pixelated + object-contain ไม่ตัดขอบแสตนแนวกว้าง)
 * - หากไม่มีภาพพิกเซลหรือโหลดไม่ได้ จะลอง `fallbackUrl` (thumbnail อ้างอิง) แล้วค่อยตกกลับเป็นรหัสฉาก
 */
import { computed, ref, watch } from 'vue'
import { absoluteApiUrl } from '@/services/publicApi'

const props = defineProps<{
  code: string
  previewUrl?: string | null
  fallbackUrl?: string | null
  alt?: string
  muted?: boolean
}>()

const tryFallback = ref(false)
const errored = ref(false)

watch([() => props.previewUrl, () => props.fallbackUrl], () => {
  tryFallback.value = false
  errored.value = false
})

const activeSrc = computed<string | null>(() => {
  const primary = props.previewUrl ? absoluteApiUrl(props.previewUrl) : null
  const backup = props.fallbackUrl ? absoluteApiUrl(props.fallbackUrl) : null
  if (!tryFallback.value && primary) return primary
  return backup
})

function onError(): void {
  if (!tryFallback.value && props.previewUrl && props.fallbackUrl) {
    tryFallback.value = true
    return
  }
  errored.value = true
}
</script>

<template>
  <div class="grid place-items-center overflow-hidden rounded-control border border-line bg-surface">
    <img
      v-if="activeSrc && !errored"
      :src="activeSrc"
      :alt="alt || `พรีวิวฉาก ${code}`"
      loading="lazy"
      class="h-full w-full object-contain [image-rendering:pixelated]"
      @error="onError"
    />
    <span
      v-else
      class="truncate px-1 font-mono font-bold"
      :class="muted ? 'text-ink-3' : 'text-ink-2'"
    >
      {{ code }}
    </span>
  </div>
</template>
