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
  sm: 'sm:w-[min(440px,95vw)] sm:max-w-[440px]',
  md: 'sm:w-[min(560px,95vw)] sm:max-w-[560px]',
  lg: 'sm:w-[min(760px,95vw)] sm:max-w-[760px]',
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
        class="fixed inset-0 z-[60] flex items-end justify-center sm:items-center sm:p-4"
      >
        <button
          type="button"
          class="absolute inset-0 h-full w-full cursor-default bg-[#18233261]"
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
          class="px-modal-panel relative flex max-h-[92dvh] w-full flex-col overflow-hidden rounded-t-[20px] bg-white shadow-[0_18px_50px_rgba(15,25,40,0.24)] outline-none sm:rounded-[18px]"
          :class="maxWidthClass"
        >
          <div class="px-modal-head">
            <div class="min-w-0 flex-1">
              <h2 v-if="props.title" class="px-modal-title">{{ props.title }}</h2>
              <p v-if="props.description" class="px-modal-desc">{{ props.description }}</p>
            </div>
            <button
              type="button"
              aria-label="ปิด"
              class="px-modal-close"
              @click="close"
            >
              <i class="bi bi-x-lg" aria-hidden="true" />
            </button>
          </div>

          <div class="pixel-ref min-h-0 flex-1 overflow-y-auto overscroll-contain pb-4">
            <slot />
          </div>

          <div v-if="$slots.footer" class="pixel-ref px-modal-foot">
            <slot name="footer" />
          </div>
        </div>
      </div>
    </Transition>
  </Teleport>
</template>

<style scoped>
.px-modal-panel {
  padding: 0 16px max(18px, env(safe-area-inset-bottom));
  color: var(--ink, #1a2433);
  font: 16px/1.5 "Noto Sans Thai", Tahoma, system-ui, sans-serif;
}

@media (min-width: 601px) {
  .px-modal-panel {
    padding: 0 20px max(18px, env(safe-area-inset-bottom));
  }
}

.px-modal-head {
  position: sticky;
  top: 0;
  z-index: 3;
  display: flex;
  min-height: 68px;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  padding: 4px 0 8px;
  background: white;
}

.px-modal-title {
  margin: 0;
  flex: 1;
  font-size: 19px;
  line-height: 1.45;
  font-weight: 700;
  overflow-wrap: anywhere;
}

.px-modal-desc {
  margin: 2px 0 0;
  font-size: 14px;
  line-height: 1.45;
  color: #5a6878;
}

.px-modal-close {
  display: inline-flex;
  width: 48px;
  min-height: 48px;
  margin-right: -9px;
  flex: none;
  align-items: center;
  justify-content: center;
  border: 0;
  border-radius: 10px;
  background: none;
  color: #5a6878;
  cursor: pointer;
}

.px-modal-close:hover {
  background: #f0f2f5;
  color: #1a2433;
}

.px-modal-close:focus-visible {
  outline: 3px solid #3b70bd;
  outline-offset: 2px;
}

.px-modal-foot {
  position: sticky;
  bottom: 0;
  z-index: 2;
  padding: 12px 0 0;
  border-top: 1px solid #e3e6eb;
  background: white;
}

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
