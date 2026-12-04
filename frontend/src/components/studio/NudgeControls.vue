<script setup lang="ts">
defineEmits<{ move: [dx: number, dy: number]; despeckle: [] }>()
</script>

<template>
  <section>
    <div class="mb-1.5 text-[11px] font-semibold text-ink-2">เลื่อนเนื้อหาทั้งแผ่น</div>
    <p class="mb-2 text-[11px] text-ink-3">
      เลื่อนพิกเซลของภาพ ไม่ใช่มุมมอง · ใช้สองนิ้วเพื่อเลื่อนกล้อง · กด Undo เพื่อย้อน
    </p>
    <div class="grid grid-cols-4 gap-1">
      <button
        type="button"
        class="flex h-11 items-center justify-center rounded-[10px] bg-canvas text-ink-2 hover:bg-line"
        aria-label="เลื่อนขึ้น"
        @click="$emit('move', 0, -1)"
      >
        <i class="bi bi-arrow-up" aria-hidden="true" />
      </button>
      <button
        type="button"
        class="flex h-11 items-center justify-center rounded-[10px] bg-canvas text-ink-2 hover:bg-line"
        aria-label="เลื่อนลง"
        @click="$emit('move', 0, 1)"
      >
        <i class="bi bi-arrow-down" aria-hidden="true" />
      </button>
      <button
        type="button"
        class="flex h-11 items-center justify-center rounded-[10px] bg-canvas text-ink-2 hover:bg-line"
        aria-label="เลื่อนซ้าย"
        @click="$emit('move', -1, 0)"
      >
        <i class="bi bi-arrow-left" aria-hidden="true" />
      </button>
      <button
        type="button"
        class="flex h-11 items-center justify-center rounded-[10px] bg-canvas text-ink-2 hover:bg-line"
        aria-label="เลื่อนขวา"
        @click="$emit('move', 1, 0)"
      >
        <i class="bi bi-arrow-right" aria-hidden="true" />
      </button>
    </div>
    <button
      type="button"
      class="mt-1.5 flex w-full items-center gap-2.5 rounded-[10px] px-3 py-2.5 text-left text-sm text-ink-1 hover:bg-canvas"
      @click="$emit('despeckle')"
    >
      <i class="bi bi-magic" aria-hidden="true" />
      ลบจุดเดี่ยว
    </button>
  </section>
</template>
