<script setup lang="ts">
import { computed, nextTick, onBeforeUnmount, ref, watch } from 'vue'

/**
 * 🪟 โมดัลมาตรฐาน — รองรับทั้งเดสก์ท็อป (กึ่งกลางจอ) และมือถือ (แผ่นเลื่อนจากขอบล่าง)
 *
 * - `<Teleport to="body">` + `z-[60]` (อยู่เหนือ bottom nav `z-40`)
 * - ปิดด้วย Escape / คลิกฉากหลัง (`closeOnBackdrop`) + กักโฟกัส + คืนโฟกัสเมื่อปิด
 */
const props = withDefaults(
  defineProps<{
    modelValue: boolean
    title?: string
    description?: string
    size?: 'sm' | 'md' | 'lg'
    closeOnBackdrop?: boolean
  }>(),
  { size: 'md', closeOnBackdrop: true },
)

const emit = defineEmits<{ 'update:modelValue': [value: boolean] }>()

const panel = ref<HTMLElement | null>(null)
let lastFocused: HTMLElement | null = null

const SIZE_CLASS: Record<'sm' | 'md' | 'lg', string> = {
  sm: 'sm:max-w-sm',
  md: 'sm:max-w-lg',
  lg: 'sm:max-w-2xl',
}

const maxWidthClass = computed(() => SIZE_CLASS[props.size])

const FOCUSABLE =
  'a[href],button:not([disabled]),input:not([disabled]),select:not([disabled]),textarea:not([disabled]),[tabindex]:not([tabindex="-1"])'

function close(): void {
  emit('update:modelValue', false)
}

function onBackdropClick(): void {
  if (props.closeOnBackdrop) close()
}

function onKeydown(event: KeyboardEvent): void {
  if (event.key === 'Escape') {
    event.preventDefault()
    close()
    return
  }
  if (event.key !== 'Tab') return

  const root = panel.value
  if (!root) return
  const items = Array.from(root.querySelectorAll<HTMLElement>(FOCUSABLE)).filter(
    (el) => el.offsetParent !== null,
  )
  const first = items[0]
  const last = items[items.length - 1]
  if (!first || !last) return

  const active = document.activeElement
  if (event.shiftKey && (active === first || !root.contains(active))) {
    event.preventDefault()
    last.focus()
  } else if (!event.shiftKey && active === last) {
    event.preventDefault()
    first.focus()
  }
}

watch(
  () => props.modelValue,
  async (open) => {
    if (open) {
      lastFocused = document.activeElement as HTMLElement | null
      document.addEventListener('keydown', onKeydown)
      document.body.style.overflow = 'hidden'
      await nextTick()
      const root = panel.value
      const target = root?.querySelector<HTMLElement>(FOCUSABLE) ?? root
      target?.focus()
    } else {
      document.removeEventListener('keydown', onKeydown)
      document.body.style.overflow = ''
      lastFocused?.focus()
      lastFocused = null
    }
  },
)

onBeforeUnmount(() => {
  document.removeEventListener('keydown', onKeydown)
  document.body.style.overflow = ''
})
</script>

<template>
  <Teleport to="body">
    <Transition name="app-modal">
      <div
        v-if="props.modelValue"
        class="fixed inset-0 z-[60] flex items-end justify-center p-0 sm:items-center sm:p-4"
      >
        <button
          type="button"
          class="absolute inset-0 h-full w-full cursor-default bg-ink-1/40"
          aria-label="ปิดหน้าต่าง"
          tabindex="-1"
          @click="onBackdropClick"
        />

        <div
          ref="panel"
          role="dialog"
          aria-modal="true"
          :aria-label="props.title"
          tabindex="-1"
          class="relative flex max-h-[90dvh] w-full flex-col overflow-hidden rounded-t-sheet border border-line bg-surface shadow-sheet outline-none sm:rounded-card"
          :class="maxWidthClass"
        >
          <div class="flex shrink-0 items-start gap-3 border-b border-line bg-surface px-4 py-3 sm:px-5 sm:py-4">
            <div class="min-w-0 flex-1">
              <h2 v-if="props.title" class="line-clamp-2 break-words font-display text-title-m font-bold text-ink-1">
                {{ props.title }}
              </h2>
              <p v-if="props.description" class="mt-0.5 text-caption text-ink-2">
                {{ props.description }}
              </p>
            </div>
            <button
              type="button"
              aria-label="ปิด"
              class="-mr-1 -mt-1 flex h-12 w-12 shrink-0 items-center justify-center rounded-control text-ink-2 transition-colors hover:bg-canvas hover:text-ink-1"
              @click="close"
            >
              <i class="bi bi-x-lg text-lg" aria-hidden="true" />
            </button>
          </div>

          <div class="min-h-0 flex-1 overflow-y-auto overscroll-contain px-4 py-4 sm:px-5">
            <slot />
          </div>

          <div
            v-if="$slots.footer"
            class="shrink-0 border-t border-line bg-canvas px-4 py-3 pb-safe sm:px-5"
          >
            <slot name="footer" />
          </div>
        </div>
      </div>
    </Transition>
  </Teleport>
</template>

<style scoped>
.app-modal-enter-active,
.app-modal-leave-active {
  transition: opacity 0.18s ease;
}
.app-modal-enter-from,
.app-modal-leave-to {
  opacity: 0;
}

@media (prefers-reduced-motion: reduce) {
  .app-modal-enter-active,
  .app-modal-leave-active {
    transition: none !important;
  }
}
</style>
