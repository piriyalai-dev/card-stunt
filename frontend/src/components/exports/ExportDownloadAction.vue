<script setup lang="ts">
import { computed } from 'vue'
import AppButton from '@/components/ui/AppButton.vue'

export type DownloadState =
  | { status: 'downloading'; received: number; total?: number }
  | { status: 'done' }
  | { status: 'failed'; error: string }

const props = defineProps<{
  state?: DownloadState
  variant: 'text' | 'secondary'
}>()
defineEmits<{ download: [] }>()

const progress = computed(() => props.state?.status === 'downloading' ? props.state : undefined)
const percentage = computed(() => {
  if (!progress.value?.total) return undefined
  return Math.min(100, Math.floor(100 * progress.value.received / progress.value.total))
})

const byteNumber = new Intl.NumberFormat('th-TH', { maximumFractionDigits: 1 })
function formatBytes(bytes: number): string {
  if (bytes >= 1_000_000) return `${byteNumber.format(bytes / 1_000_000)} MB`
  if (bytes >= 1_000) return `${byteNumber.format(bytes / 1_000)} KB`
  return `${byteNumber.format(bytes)} B`
}
</script>

<template>
  <div class="flex min-w-0 flex-col items-end">
    <AppButton :variant="variant" size="sm" :loading="!!progress" @click="$emit('download')">
      {{ progress ? 'กำลังดาวน์โหลด…' : state?.status === 'failed' ? 'ดาวน์โหลดอีกครั้ง' : 'ดาวน์โหลด' }}
    </AppButton>
    <template v-if="progress">
      <progress
        class="h-1.5 w-28 max-w-full accent-brand"
        :value="percentage"
        max="100"
        aria-label="ความคืบหน้าการดาวน์โหลดไฟล์"
      />
      <p class="mt-1 text-right text-[11px] tabular-nums text-ink-2" aria-hidden="true">
        <template v-if="percentage !== undefined">{{ percentage }}% · </template>
        {{ progress.received ? formatBytes(progress.received) : 'กำลังรอข้อมูล' }}
      </p>
    </template>
    <p v-if="state?.status === 'done'" role="status" class="mt-1 text-right text-[11px] text-ok-strong">
      รับไฟล์ครบแล้ว
    </p>
    <p v-if="state?.status === 'failed'" role="alert" class="mt-1 max-w-40 text-right text-[11px] text-danger">
      {{ state.error }}
    </p>
  </div>
</template>
