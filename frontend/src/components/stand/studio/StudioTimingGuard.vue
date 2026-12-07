<script setup lang="ts">
import StageButton from '@/components/stand/StageButton.vue'
import StudioDialog from '@/components/stand/studio/StudioDialog.vue'
import type { DefaultTimingPlan, TimingChoice } from '@/lib/stand/studioTimingPreflight'

const open = defineModel<boolean>({ required: true })
defineProps<{ plan: DefaultTimingPlan | null; readOnly: boolean }>()
defineEmits<{ choose: [choice: TimingChoice]; advanced: [] }>()
const labels: Record<TimingChoice, string> = {
  normal: 'ปรับเฉพาะท่าเชียร์หลัก',
  ripple: 'ปรับคำร้องและท่าเสริมที่ล็อกให้ตามท่าหลัก',
  rolling: 'แบ่งจังหวะใหม่กับท่าถัดไป',
}
</script>

<template>
  <StudioDialog v-model="open" title="ตรวจผลก่อนปรับจังหวะ" heading-id="studio-timing-heading">
    <p class="mb-3">เลือกวิธีปรับจังหวะของเพลง แล้วตรวจผลต่อคำร้อง ท่าเสริม และท่อนเพลง</p>
    <ul v-if="plan" class="space-y-3">
      <li v-for="option in plan.options" :key="option.choice" class="timing-option">
        <strong>{{ labels[option.choice] }}</strong>
        <p>เพลงยาว {{ option.total }} จังหวะ</p>
        <p v-if="option.choice === 'normal'">คำร้อง ท่าเสริม และท่อนเพลงอยู่ที่จังหวะเดิม</p>
        <p v-else-if="option.mainDurations">
          ท่านี้ {{ option.mainDurations.left }} จังหวะ · ท่าถัดไป {{ option.mainDurations.right }} จังหวะ · ความยาวเพลงเท่าเดิม
        </p>
        <ul v-if="option.effects.length" class="my-2 list-disc ps-5 text-sm">
          <li v-for="(effect, index) in option.effects" :key="index">{{ effect }}</li>
        </ul>
        <p v-else>ช่วงคำร้อง ท่าเสริม และท่อนเพลงคงเดิม</p>
        <StageButton size="sm" variant="outline" :disabled="readOnly" :data-testid="`studio-timing-${option.choice}`" @click="$emit('choose', option.choice)">
          ใช้วิธีนี้<span class="sr-only"> {{ labels[option.choice] }}</span>
        </StageButton>
      </li>
    </ul>
    <StageButton class="mt-3" size="sm" variant="ghost" data-testid="studio-timing-advanced" @click="$emit('advanced')">
      ยกเลิกการปรับและเปิดไทม์ไลน์
    </StageButton>
  </StudioDialog>
</template>

<style scoped>
.timing-option { border: 1px solid var(--st-line); border-radius: var(--st-r-panel); padding: 10px; }
.timing-option > button { margin-top: 8px; }
</style>
