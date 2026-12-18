<script setup lang="ts">
import { nextTick, onMounted, ref, useId, watch } from 'vue'
import PixelIcon from './PixelIcon.vue'

/**
 * Reference-faithful dialog/bottom-sheet wrapper.
 * Uses the native <dialog> element for focus trapping/inert background, then
 * restores focus to the trigger element on close.
 */
const props = withDefaults(
  defineProps<{
    modelValue: boolean
    title: string
    description?: string
    full?: boolean
    showBack?: boolean
    testId?: string
  }>(),
  { full: false, showBack: false },
)
const emit = defineEmits<{
  'update:modelValue': [value: boolean]
  back: []
}>()

const dialog = ref<HTMLDialogElement | null>(null)
const heading = ref<HTMLElement | null>(null)
const titleId = useId()
const isOpen = ref(false)
let trigger: HTMLElement | null = null
let suppressClose = false

function focusInitial(): void {
  nextTick(() => {
    if (!dialog.value?.open) return
    const target = dialog.value.querySelector<HTMLElement>('[data-autofocus]') ?? heading.value
    target?.focus({ preventScroll: true })
  })
}

function openDialog(): void {
  if (!dialog.value || dialog.value.open) return
  trigger = (document.activeElement as HTMLElement | null) ?? null
  isOpen.value = true
  if (typeof dialog.value.showModal === 'function') dialog.value.showModal()
  else dialog.value.setAttribute('open', '')
  focusInitial()
}

function closeDialog(): void {
  if (dialog.value?.open) {
    suppressClose = true
    if (typeof dialog.value.close === 'function') dialog.value.close()
    else dialog.value.removeAttribute('open')
    suppressClose = false
  }
  isOpen.value = false
  trigger?.focus({ preventScroll: true })
  trigger = null
}

function requestClose(): void {
  emit('update:modelValue', false)
}

watch(
  () => props.modelValue,
  (open) => {
    if (open) openDialog()
    else closeDialog()
  },
)

onMounted(() => {
  if (props.modelValue) openDialog()
})

function onCancel(event: Event): void {
  event.preventDefault()
  requestClose()
}

function onBackdrop(event: MouseEvent): void {
  if (event.target !== dialog.value) return
  const rect = dialog.value?.getBoundingClientRect()
  if (!rect) return
  const { clientX, clientY } = event
  if (clientX < rect.left || clientX > rect.right || clientY < rect.top || clientY > rect.bottom) {
    requestClose()
  }
}

function onNativeClose(): void {
  if (suppressClose) return
  if (props.modelValue) requestClose()
}
</script>

<template>
  <dialog
    ref="dialog"
    class="px-dialog"
    role="dialog"
    aria-modal="true"
    :class="full ? 'fullread' : ''"
    :data-testid="testId"
    :aria-labelledby="titleId"
    @cancel="onCancel"
    @click="onBackdrop"
    @close="onNativeClose"
  >
    <div class="sheetHead line">
      <button
        v-if="showBack"
        type="button"
        class="icon"
        aria-label="ย้อนกลับ"
        @click="emit('back')"
      >
        <PixelIcon name="left" />
      </button>
      <div class="grow">
        <h2 :id="titleId" ref="heading" tabindex="-1">{{ title }}</h2>
        <small v-if="description">{{ description }}</small>
      </div>
      <button type="button" class="icon" aria-label="ปิด" data-autofocus @click="requestClose">
        <PixelIcon name="x" />
      </button>
    </div>
    <template v-if="isOpen">
      <slot />
    </template>
  </dialog>
</template>
