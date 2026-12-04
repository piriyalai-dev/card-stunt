<script setup lang="ts">
import { computed, ref, watch } from 'vue'

const props = defineProps<{
  modelValue: number
  min?: number
  max?: number
  /** จาง/หลบระหว่าง gesture (กันแย่งนิ้วจาก canvas) */
  dimmed?: boolean
}>()

const emit = defineEmits<{ 'update:modelValue': [value: number] }>()

const min = computed(() => props.min ?? 1)
const max = computed(() => props.max ?? 8)
const track = ref<HTMLDivElement | null>(null)
const dragging = ref(false)
/** ผู้ใช้กดแถบเล็กๆ เพื่อเปิดกลับมาระหว่าง gesture */
const opened = ref(false)

const peek = computed(() => (props.dimmed ?? false) && !opened.value)

watch(
  () => props.dimmed,
  () => {
    opened.value = false
  },
)

const ratio = computed(() => {
  const span = Math.max(1, max.value - min.value)
  return (props.modelValue - min.value) / span
})
const knobBottom = computed(() => `${8 + ratio.value * 120}px`)

function setValue(value: number): void {
  const next = Math.min(max.value, Math.max(min.value, Math.round(value)))
  if (next !== props.modelValue) emit('update:modelValue', next)
}

function valueFromY(clientY: number): number {
  const el = track.value
  if (!el) return props.modelValue
  const rect = el.getBoundingClientRect()
  const t = 1 - (clientY - rect.top) / rect.height
  return min.value + Math.min(1, Math.max(0, t)) * (max.value - min.value)
}

function onPointerDown(event: PointerEvent): void {
  event.preventDefault()
  event.stopPropagation()
  const el = event.currentTarget as HTMLElement
  el.setPointerCapture(event.pointerId)
  dragging.value = true
  setValue(valueFromY(event.clientY))
  el.focus()
}

function onPointerMove(event: PointerEvent): void {
  if (!dragging.value) return
  event.preventDefault()
  setValue(valueFromY(event.clientY))
}

function onPointerUp(event: PointerEvent): void {
  if (!dragging.value) return
  dragging.value = false
  const el = event.currentTarget as HTMLElement
  if (el.hasPointerCapture(event.pointerId)) el.releasePointerCapture(event.pointerId)
}

function onKeyDown(event: KeyboardEvent): void {
  const step = event.shiftKey ? 2 : 1
  if (event.key === 'ArrowUp' || event.key === 'ArrowRight') {
    event.preventDefault()
    setValue(props.modelValue + step)
  } else if (event.key === 'ArrowDown' || event.key === 'ArrowLeft') {
    event.preventDefault()
    setValue(props.modelValue - step)
  } else if (event.key === 'Home') {
    event.preventDefault()
    setValue(min.value)
  } else if (event.key === 'End') {
    event.preventDefault()
    setValue(max.value)
  }
}
</script>

<template>
  <div class="pointer-events-none absolute left-1 top-1/2 z-20 -translate-y-1/2">
    <div
      class="transition-transform duration-200 ease-out"
      :style="{ transform: peek ? 'translateX(calc(-100% + 14px))' : 'translateX(0)' }"
    >
      <div
        ref="track"
        role="slider"
        tabindex="0"
        :aria-valuemin="min"
        :aria-valuemax="max"
        :aria-valuenow="modelValue"
        aria-label="ขนาดพู่กัน"
        class="relative flex h-[160px] w-11 touch-none cursor-pointer items-center justify-center rounded-full border border-line bg-surface/95 shadow-sm outline-none focus-visible:ring-2 focus-visible:ring-brand/40"
        :class="peek ? 'pointer-events-none opacity-90' : 'pointer-events-auto opacity-95'"
        @pointerdown="onPointerDown"
        @pointermove="onPointerMove"
        @pointerup="onPointerUp"
        @pointercancel="onPointerUp"
        @keydown="onKeyDown"
      >
        <span class="absolute bottom-3 top-3 left-1/2 w-px -translate-x-1/2 bg-line" aria-hidden="true" />
        <span class="absolute bottom-1 left-1/2 -translate-x-1/2 text-[9px] text-ink-3">1</span>
        <span class="absolute top-1 left-1/2 -translate-x-1/2 text-[9px] text-ink-3">8</span>
        <span
          class="absolute left-1/2 h-6 w-6 -translate-x-1/2 rounded-full border-2 border-brand bg-surface shadow"
          :style="{ bottom: knobBottom }"
          aria-hidden="true"
        />
        <span
          class="absolute -top-5 left-1/2 -translate-x-1/2 rounded-full bg-ink-1 px-1.5 text-[10px] font-bold tabular-nums text-white"
        >
          {{ modelValue }}
        </span>
        <!-- ระหว่าง gesture แถบหลบออก เหลือแถบเล็กๆ นี้ไว้กดเปิดกลับ -->
        <button
          v-if="peek"
          type="button"
          class="pointer-events-auto absolute -right-px top-1/2 h-16 w-3.5 -translate-y-1/2 rounded-r-full bg-brand/80 shadow-sm"
          aria-label="เปิดแถบขนาดพู่กัน"
          @pointerdown.stop.prevent="opened = true"
        />
      </div>
    </div>
  </div>
</template>
