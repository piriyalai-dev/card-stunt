<script setup lang="ts">
/**
 * Own open help cases for the student (Reference `student()` own-cases list).
 * The cancel action keeps the existing CAS/revision contract.
 */
import { computed, ref } from 'vue'
import PixelIcon from '@/components/pixel/PixelIcon.vue'
import { transitionFieldIssue } from '@/services/publicApi'
import type { HelpCase, HelpCaseCategory } from '@/types/public'

const props = defineProps<{
  slug: string
  cases: HelpCase[]
}>()

const emit = defineEmits<{ changed: []; notify: [message: string] }>()

const CATEGORY_LABEL: Record<HelpCaseCategory, string> = {
  lost: 'สมุดหาย',
  torn: 'สมุดฉีก',
  no_page: 'หาหน้าไม่เจอ',
  mismatch: 'โพยไม่ขึ้นหรือไม่ตรง',
  other: 'อื่น ๆ',
  no_access: 'เข้าเว็บไม่ได้',
}

const STATUS_LABEL: Record<HelpCase['status'], string> = {
  waiting: 'รอดำเนินการ',
  claimed: 'สตาฟกำลังช่วย',
  resolved: 'ปิดแล้ว',
  cancelled: 'ยกเลิกแล้ว',
}

const cancelBusy = ref<string | null>(null)
const message = ref('')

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
    emit('notify', message.value)
  } finally {
    cancelBusy.value = null
  }
}
</script>

<template>
  <div v-if="openCases.length" class="ownCases">
    <div v-for="c in openCases" :key="c.case" class="item ownCase">
      <PixelIcon name="flag" />
      <span class="grow">
        <b>{{ CATEGORY_LABEL[c.category] }}</b>
        <small>{{ STATUS_LABEL[c.status] }} · ครั้งที่ {{ c.revision }}</small>
      </span>
      <button
        v-if="c.status === 'waiting'"
        type="button"
        class="link cancelBtn"
        :disabled="cancelBusy === c.case"
        @click="cancel(c)"
      >
        {{ cancelBusy === c.case ? 'กำลังส่ง…' : 'ยกเลิก' }}
      </button>
    </div>
    <p v-if="message" class="small caseMessage" role="status">{{ message }}</p>
  </div>
</template>

<style scoped>
.ownCases {
  width: 100%;
}
.ownCase {
  gap: 10px;
}
.cancelBtn {
  flex: none;
  padding: 0 4px;
}
.caseMessage {
  margin-top: 6px;
  font-weight: 600;
}
</style>
