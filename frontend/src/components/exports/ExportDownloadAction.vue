<script setup lang="ts">
import AppButton from '@/components/ui/AppButton.vue'

export type DownloadState =
  | { status: 'preparing' }
  | { status: 'handed-off' }
  | { status: 'failed'; error: string }

defineProps<{
  state?: DownloadState
  variant: 'text' | 'secondary'
}>()
defineEmits<{ download: [] }>()
</script>

<template>
  <div class="flex min-w-0 flex-col items-end">
    <AppButton :variant="variant" size="sm" :loading="state?.status === 'preparing'" @click="$emit('download')">
      {{ state?.status === 'preparing' ? 'กำลังเปิดดาวน์โหลด…' : state?.status === 'failed' ? 'ดาวน์โหลดอีกครั้ง' : 'ดาวน์โหลด' }}
    </AppButton>
    <p v-if="state?.status === 'handed-off'" role="status" class="mt-1 max-w-40 text-right text-[11px] text-ink-2">
      ดูความคืบหน้าหรือกดโหลดต่อในรายการดาวน์โหลดของเบราว์เซอร์
    </p>
    <p v-if="state?.status === 'failed'" role="alert" class="mt-1 max-w-40 text-right text-[11px] text-danger">
      {{ state.error }}
    </p>
  </div>
</template>
