<script setup lang="ts">
import { computed } from 'vue'
import StudioDialog from '@/components/stand/studio/StudioDialog.vue'
import type { CompiledIssue, CompiledTimeline } from '@/lib/stand/timelineCompiler'
import { label } from '@/services/stand/rehearsal'
import type { StandLayout } from '@/types/stand'

const open = defineModel<boolean>({ required: true })
const props = defineProps<{ compiled: CompiledTimeline | null; fatalError: string; layout: StandLayout }>()
const emit = defineEmits<{ select: [issue: CompiledIssue, seats: string[]]; equipment: [] }>()

const issueLabels: Record<string, string> = {
  EQUIPMENT_MISMATCH: 'อุปกรณ์ไม่ตรงกับท่าที่กำหนด',
  TARGET_MISMATCH: 'สีที่แสดงต่างจากภาพที่ต้องการ',
  MOVEMENT_UNCONFIRMED: 'ท่าที่ยังไม่ได้ตรวจ',
  HAND_DUPLICATE: 'มีคำสั่งใช้มือซ้ำในท่าเดียวกัน',
}

const groups = computed(() => {
  if (!open.value) return []
  const grouped = new Map<string, { issue: CompiledIssue; entries: CompiledIssue[]; seats: Set<string> }>()
  for (const issue of props.compiled?.issues ?? []) {
    const key = JSON.stringify([issue.severity, issue.code, issue.beat, issue.slice_index, [...issue.track_ids].sort()])
    let group = grouped.get(key)
    if (!group) {
      group = { issue, entries: [], seats: new Set() }
      grouped.set(key, group)
    }
    group.entries.push(issue)
    if (issue.seat) group.seats.add(issue.seat)
  }
  return [...grouped.entries()]
})

function selectGroup(issue: CompiledIssue, seats: Set<string>) {
  open.value = false
  emit('select', issue, [...seats])
}
</script>

<template>
  <StudioDialog v-model="open" title="ดูและแก้ไขปัญหา" heading-id="studio-issues-heading">
    <p v-if="fatalError" class="text-danger" role="alert">{{ fatalError }}</p>
    <p v-if="compiled?.truncated_issues_count" role="status" class="mb-3 text-sm">
      แสดงได้สูงสุด 200 รายการ ยังมีอีก {{ compiled.truncated_issues_count }} รายการ การเลือกจะครอบคลุมเฉพาะที่นั่งในรายการที่แสดง
    </p>
    <ul class="space-y-3">
      <li v-for="[key, group] in groups" :key="key" class="rounded-lg border border-line p-3">
        <p class="font-semibold">{{ issueLabels[group.issue.code] ?? group.issue.code }}</p>
        <p class="text-sm">
          {{ group.issue.severity === 'error' ? 'ต้องแก้ก่อนเผยแพร่' : 'คำเตือน' }} · {{ group.entries.length }} รายการ
          <span v-if="group.issue.beat !== null"> · จังหวะ {{ group.issue.beat + 1 }}</span>
          <span v-if="group.seats.size"> · {{ group.seats.size }} ที่นั่งที่รายงาน</span>
        </p>
        <button v-if="group.seats.size" type="button" class="mt-1 rounded-md px-2 py-1 font-medium text-selection" @click="selectGroup(group.issue, group.seats)">
          เลือก {{ group.seats.size }} ที่นั่งที่รายงาน
        </button>
        <details class="mt-2 text-sm">
          <summary class="cursor-pointer">รายละเอียด</summary>
          <ul class="list-disc ps-5">
            <li v-for="(entry, index) in group.entries" :key="index">
              {{ entry.seat ? `${label(layout, entry.seat)} · ` : '' }}{{ entry.message }}
            </li>
          </ul>
        </details>
      </li>
    </ul>
    <button type="button" class="mt-3 rounded-md border border-line px-3 py-2 font-medium" @click="open = false; emit('equipment')">
      ไปหน้าจัดการอุปกรณ์ประจำที่นั่ง
    </button>
  </StudioDialog>
</template>
