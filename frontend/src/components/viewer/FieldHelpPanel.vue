<script setup lang="ts">
/**
 * Student field help request (Reference `helpPanel()`).
 * Explicit actions only — never from cache.
 * `no_access` (เข้าเว็บไม่ได้) is proxy-only and intentionally absent here.
 * Own open cases are rendered separately by FieldCaseList under the student foot.
 */
import { ref } from 'vue'
import PixelIcon from '@/components/pixel/PixelIcon.vue'
import PixelSheet from '@/components/pixel/PixelSheet.vue'
import { createFieldIssue } from '@/services/publicApi'
import type { HelpCaseCategory } from '@/types/public'

const props = withDefaults(
  defineProps<{
    slug: string
    helpEnabled: boolean
    disabled?: boolean
    seatLabel?: string
    viewCode?: string
    liveCode?: string
  }>(),
  { disabled: false, seatLabel: '', viewCode: '', liveCode: '' },
)

const emit = defineEmits<{ changed: []; notify: [message: string] }>()

/** Same order/labels as the approved Reference help sheet (5 reasons; no proxy-only). */
const CATEGORIES: Array<{ value: HelpCaseCategory; label: string }> = [
  { value: 'no_page', label: 'หาหน้าไม่เจอ' },
  { value: 'torn', label: 'สมุดฉีก' },
  { value: 'lost', label: 'สมุดหาย' },
  { value: 'mismatch', label: 'โพยไม่ขึ้นหรือไม่ตรง' },
  { value: 'other', label: 'อื่น ๆ' },
]

const CATEGORY_LABEL = Object.fromEntries(CATEGORIES.map((c) => [c.value, c.label])) as Record<
  HelpCaseCategory,
  string
>

const open = ref(false)
const busy = ref(false)
const message = ref('')

function newRequestId(): string {
  if (typeof crypto !== 'undefined' && typeof crypto.randomUUID === 'function') {
    return crypto.randomUUID()
  }
  return 'xxxxxxxx-xxxx-4xxx-yxxx-xxxxxxxxxxxx'.replace(/[xy]/g, (c) => {
    const r = (Math.random() * 16) | 0
    return (c === 'x' ? r : (r & 0x3) | 0x8).toString(16)
  })
}

function showHelp(): void {
  if (props.disabled || !props.helpEnabled || busy.value) return
  message.value = ''
  open.value = true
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
      emit('notify', message.value)
      emit('changed')
    } else if (result.status === 409) {
      message.value = result.message || 'ยังส่งเรื่องไม่ได้ในขณะนี้'
      emit('notify', message.value)
      emit('changed')
    } else {
      message.value = result.message
      emit('notify', result.message)
    }
  } finally {
    busy.value = false
  }
}
</script>

<template>
  <button
    type="button"
    class="helpBtn"
    :disabled="disabled || !helpEnabled || busy"
    @click="showHelp"
  >
    <PixelIcon name="flag" />
    {{ busy ? 'กำลังส่ง…' : 'ขอสตาฟช่วย' }}
  </button>
  <PixelSheet v-model="open" title="ขอให้สตาฟช่วย" class="helpSheet">
    <p v-if="!helpEnabled" class="note">
      ยังส่งไม่ถึงสตาฟ · ยกมือเรียกสตาฟประจำแถว บอกตำแหน่ง {{ seatLabel }}
    </p>
    <template v-else>
      <p class="note">
        แตะเหตุผลเพื่อส่ง · {{ seatLabel }}<template v-if="viewCode"> · ดู {{ viewCode }}</template><template v-if="liveCode"> · สด {{ liveCode }}</template>
      </p>
      <button
        v-for="c in CATEGORIES"
        :key="c.value"
        type="button"
        class="item"
        :disabled="busy"
        @click="request(c.value)"
      >
        <span class="grow"><b>{{ c.label }}</b></span>
        <span class="chev"><PixelIcon name="right" /></span>
      </button>
    </template>
    <p v-if="message" class="small helpMessage" role="status">{{ message }}</p>
  </PixelSheet>
</template>

<style scoped>
.helpSheet {
  flex: none;
  text-align: left;
}
.helpMessage {
  margin-top: 10px;
  font-weight: 600;
}
</style>
