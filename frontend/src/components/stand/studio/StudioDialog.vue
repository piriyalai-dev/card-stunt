<script setup lang="ts">
import { ref, watch } from 'vue'
import StageButton from '@/components/stand/StageButton.vue'

const open = defineModel<boolean>({ required: true })
defineProps<{ title: string; headingId: string }>()
const dialog = ref<HTMLDialogElement | null>(null)

watch(open, (value) => {
  if (value && !dialog.value?.open) dialog.value?.showModal()
  if (!value && dialog.value?.open) dialog.value.close()
}, { flush: 'post' })
</script>

<template>
  <dialog ref="dialog" class="studio-dialog" :aria-labelledby="headingId" @close="open = false" @cancel.prevent="open = false">
    <header class="studio-dialog-heading">
      <h2 :id="headingId" class="text-lg font-semibold">{{ title }}</h2>
      <StageButton variant="ghost" size="sm" autofocus @click="open = false">ปิด</StageButton>
    </header>
    <slot />
  </dialog>
</template>

<style scoped>
.studio-dialog {
  width: min(680px, calc(100% - 24px));
  max-height: min(80vh, 720px);
  padding: 16px;
  border: 1px solid var(--st-line);
  border-radius: var(--st-r-panel);
  background: var(--st-panel);
  color: var(--st-text);
}
.studio-dialog::backdrop { background: rgb(0 0 0 / 52%); }
.studio-dialog-heading { display: flex; justify-content: space-between; align-items: center; margin-bottom: 12px; }
</style>
