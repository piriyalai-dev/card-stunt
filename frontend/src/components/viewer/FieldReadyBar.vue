<script setup lang="ts">
/**
 * Pilot field ready control (student). Explicit actions only — never toggles from cache.
 */
defineProps<{
  ordinal: number | null
  ready: boolean
  busy: boolean
  message: string
}>()

const emit = defineEmits<{ confirm: []; withdraw: [] }>()
</script>

<template>
  <div class="mx-auto w-full max-w-2xl px-4 py-2">
    <div class="rounded-card border border-line bg-surface p-4">
      <div class="flex flex-wrap items-center justify-between gap-2">
        <div class="min-w-0">
          <p class="text-caption font-semibold text-ink-2">
            คิว {{ ordinal ?? '—' }}
          </p>
          <p class="font-semibold text-ink-1">
            {{ ready ? 'ยืนยันแล้ว' : 'ยังไม่ยืนยัน' }}
          </p>
        </div>
        <div class="flex shrink-0 items-center gap-2">
          <button
            v-if="!ready"
            type="button"
            class="h-12 rounded-control bg-brand px-5 text-sm font-bold text-white disabled:opacity-60"
            :disabled="busy"
            @click="emit('confirm')"
          >
            {{ busy ? 'กำลังส่ง…' : 'เปิดแล้ว พร้อม' }}
          </button>
          <button
            v-else
            type="button"
            class="h-12 rounded-control border border-line px-5 text-sm font-semibold text-ink-2 hover:border-brand disabled:opacity-60"
            :disabled="busy"
            @click="emit('withdraw')"
          >
            {{ busy ? 'กำลังส่ง…' : 'ถอนความพร้อม' }}
          </button>
        </div>
      </div>
      <p
        v-if="message"
        class="mt-2 text-caption font-semibold"
        :class="ready ? 'text-ok-strong' : 'text-ink-2'"
      >
        {{ message }}
      </p>
    </div>
  </div>
</template>
