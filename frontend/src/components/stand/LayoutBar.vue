<script setup lang="ts">
import { ref } from 'vue'
import type { StandLayout } from '@/types/stand'
import StageButton from '@/components/stand/StageButton.vue'
import StagePanel from '@/components/stand/StagePanel.vue'

withDefaults(
  defineProps<{
    layouts: StandLayout[]
    layoutId: number
    busy: boolean
    statusMsg: string
    errorMsg: string
    canCreateLayout?: boolean
  }>(),
  { canCreateLayout: true },
)

const emit = defineEmits<{
  (e: 'select-layout', id: number): void
  (e: 'create-layout', payload: { name: string; rows: number; cols: number }): void
}>()

const form = ref({ name: 'แสตนหลัก', rows: 10, cols: 15 })

function submitCreate() {
  emit('create-layout', { ...form.value })
}
</script>

<template>
  <div class="lb-wrap">
    <div v-if="statusMsg" role="status" class="lb-banner lb-banner--ok">{{ statusMsg }}</div>
    <div v-if="errorMsg" role="alert" class="lb-banner lb-banner--err">{{ errorMsg }}</div>

    <div v-if="layouts.length" class="lb-bar">
      <div class="lb-left">
        <label class="lb-label">
          <span>ผังแสตน</span>
          <select
            :value="layoutId"
            :disabled="busy"
            class="lb-select"
            @change="emit('select-layout', Number(($event.target as HTMLSelectElement).value))"
          >
            <option v-for="l in layouts" :key="l.id" :value="l.id">
              {{ l.name }} ({{ l.rows }}×{{ l.cols }})
            </option>
          </select>
        </label>
      </div>
      <slot name="actions" />
    </div>

    <StagePanel
      v-else-if="canCreateLayout"
      title="สร้างผังแสตนแรก"
      meta="ตั้งจำนวนแถวและหลักก่อนเริ่มกำหนดอุปกรณ์และใบเพลง"
    >
      <div class="lb-form">
        <label class="lb-field">
          <span>ชื่อผัง</span>
          <input v-model="form.name" type="text" />
        </label>
        <label class="lb-field">
          <span>แถว (Y)</span>
          <input v-model.number="form.rows" type="number" min="1" max="100" />
        </label>
        <label class="lb-field">
          <span>หลัก (X)</span>
          <input v-model.number="form.cols" type="number" min="1" max="100" />
        </label>
        <StageButton :disabled="busy" @click="submitCreate">สร้างผัง</StageButton>
      </div>
    </StagePanel>

    <StagePanel v-else title="ยังไม่มีผังแสตนในงานนี้" meta="ติดต่อหัวหน้างานหรือนักออกแบบเพื่อสร้างผังแสตน" />
  </div>
</template>

<style scoped>
.lb-wrap {
  display: grid;
  gap: 10px;
}
.lb-banner {
  padding: 8px 12px;
  border-radius: var(--st-r-ctl);
  font-size: 13px;
  font-weight: 500;
}
.lb-banner--ok {
  background: var(--st-ok-soft);
  color: var(--st-ok);
  border: 1px solid color-mix(in srgb, var(--st-ok) 35%, var(--st-line));
}
.lb-banner--err {
  background: var(--st-danger-soft);
  color: var(--st-danger);
  border: 1px solid color-mix(in srgb, var(--st-danger) 35%, var(--st-line));
}
.lb-bar {
  display: flex;
  flex-wrap: wrap;
  justify-content: space-between;
  align-items: center;
  gap: 8px;
}
.lb-label {
  display: inline-flex;
  align-items: center;
  gap: 8px;
  font-size: 13px;
  font-weight: 600;
  color: var(--st-text-2);
}
.lb-select {
  padding: 6px 10px;
  font-size: 13px;
  font-weight: 500;
}
.lb-form {
  display: flex;
  flex-wrap: wrap;
  align-items: flex-end;
  gap: 10px;
}
.lb-field {
  display: grid;
  gap: 4px;
  font-size: 12px;
  color: var(--st-text-2);
}
.lb-field input {
  padding: 6px 10px;
  min-width: 110px;
}
</style>
