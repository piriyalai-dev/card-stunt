<script setup lang="ts">
/**
 * Pilot field help cases (student). Explicit actions only — never from cache.
 * `no_access` (เข้าเว็บไม่ได้) is proxy-only and intentionally absent here.
 */
import { computed, ref } from 'vue'
import { createFieldIssue, transitionFieldIssue } from '@/services/publicApi'
import type { HelpCase, HelpCaseCategory } from '@/types/public'

const props = defineProps<{
  slug: string
  cases: HelpCase[]
  helpEnabled: boolean
  disabled?: boolean
}>()

const emit = defineEmits<{ changed: [] }>()

const CATEGORIES: Array<{ value: HelpCaseCategory; label: string; icon: string }> = [
  { value: 'lost', label: 'สมุดหาย', icon: 'bi-journal-x' },
  { value: 'torn', label: 'สมุดฉีก', icon: 'bi-journal-richtext' },
  { value: 'no_page', label: 'หาหน้าไม่เจอ', icon: 'bi-search' },
  { value: 'mismatch', label: 'โพยไม่ขึ้น / ไม่ตรง', icon: 'bi-exclamation-triangle' },
  { value: 'other', label: 'อื่น ๆ', icon: 'bi-three-dots' },
]

const STATUS_LABEL: Record<HelpCase['status'], string> = {
  waiting: 'รอดำเนินการ',
  claimed: 'สตาฟกำลังช่วย',
  resolved: 'ปิดแล้ว',
  cancelled: 'ยกเลิกแล้ว',
}

const CATEGORY_LABEL = Object.fromEntries(CATEGORIES.map((c) => [c.value, c.label])) as Record<
  HelpCaseCategory,
  string
>

const open = ref(false)
const busy = ref(false)
const message = ref('')
const cancelBusy = ref<string | null>(null)

const openCases = computed(() =>
  props.cases.filter((c) => c.status === 'waiting' || c.status === 'claimed'),
)

function newRequestId(): string {
  if (typeof crypto !== 'undefined' && typeof crypto.randomUUID === 'function') {
    return crypto.randomUUID()
  }
  return 'xxxxxxxx-xxxx-4xxx-yxxx-xxxxxxxxxxxx'.replace(/[xy]/g, (c) => {
    const r = (Math.random() * 16) | 0
    return (c === 'x' ? r : (r & 0x3) | 0x8).toString(16)
  })
}

async function request(category: HelpCaseCategory): Promise<void> {
  if (busy.value || props.disabled) return
  busy.value = true
  message.value = ''
  try {
    const result = await createFieldIssue(props.slug, {
      category,
      request_id: newRequestId(),
    })
    if (result.ok) {
      message.value = `ส่งเรื่องแล้ว · ${CATEGORY_LABEL[category]}`
      open.value = false
      emit('changed')
    } else if (result.status === 409) {
      message.value = 'ส่งเรื่องนี้ไว้แล้ว กำลังตรวจข้อมูลล่าสุด'
      emit('changed')
    } else {
      message.value = result.message
    }
  } finally {
    busy.value = false
  }
}

async function cancel(c: HelpCase): Promise<void> {
  if (cancelBusy.value) return
  cancelBusy.value = c.case
  message.value = ''
  try {
    const result = await transitionFieldIssue(props.slug, c.case, {
      action: 'cancel',
      expected_revision: c.revision,
      request_id: newRequestId(),
    })
    if (result.ok) {
      message.value = 'ยกเลิกเรื่องแล้ว'
      emit('changed')
    } else if (result.status === 409) {
      message.value = 'สถานะเปลี่ยนไป กำลังตรวจล่าสุด'
      emit('changed')
    } else {
      message.value = result.message
    }
  } finally {
    cancelBusy.value = null
  }
}
</script>

<template>
  <div class="mx-auto w-full max-w-2xl px-4 py-2">
    <div class="rounded-card border border-line bg-surface p-4">
      <div class="flex flex-wrap items-center justify-between gap-2">
        <div class="min-w-0">
          <p class="text-caption font-semibold text-ink-2">มีปัญหากับโพย / สมุด?</p>
          <p class="font-semibold text-ink-1">ขอสตาฟช่วยเหลือ</p>
        </div>
        <button
          type="button"
          class="h-12 rounded-control bg-brand px-5 text-sm font-bold text-white disabled:opacity-60"
          :disabled="disabled || !helpEnabled || busy"
          @click="open = !open"
        >
          <i class="bi bi-headset" aria-hidden="true" /> {{ busy ? 'กำลังส่ง…' : 'ขอความช่วยเหลือ' }}
        </button>
      </div>

      <div v-if="open" class="mt-3 grid grid-cols-2 gap-2 sm:grid-cols-3">
        <button
          v-for="c in CATEGORIES"
          :key="c.value"
          type="button"
          class="rounded-control border border-line px-3 py-2 text-left text-caption font-semibold text-ink-2 hover:border-brand disabled:opacity-60"
          :disabled="busy"
          @click="request(c.value)"
        >
          <i :class="c.icon" class="mr-1" aria-hidden="true" /> {{ c.label }}
        </button>
      </div>

      <p v-if="message" class="mt-2 text-caption font-semibold text-ink-2">{{ message }}</p>

      <div v-if="openCases.length" class="mt-3 space-y-2">
        <div
          v-for="c in openCases"
          :key="c.case"
          class="flex items-center justify-between gap-2 rounded-control border border-line px-3 py-2"
        >
          <div class="min-w-0">
            <p class="text-caption font-semibold text-ink-1">{{ CATEGORY_LABEL[c.category] }}</p>
            <p class="text-caption text-ink-3">{{ STATUS_LABEL[c.status] }} · ครั้งที่ {{ c.revision }}</p>
          </div>
          <button
            v-if="c.status === 'waiting'"
            type="button"
            class="shrink-0 text-caption font-semibold text-ink-2 hover:text-danger disabled:opacity-60"
            :disabled="cancelBusy === c.case"
            @click="cancel(c)"
          >
            {{ cancelBusy === c.case ? 'กำลังส่ง…' : 'ยกเลิก' }}
          </button>
        </div>
      </div>
    </div>
  </div>
</template>
