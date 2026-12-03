<script setup lang="ts">
import LifecycleBadge from './LifecycleBadge.vue'
import type { StandProject } from '@/types/stand'

defineProps<{ project: StandProject }>()
defineEmits<{ (event: 'open'): void }>()
</script>

<template>
  <button type="button" class="st-card" @click="$emit('open')">
    <div class="st-between">
      <div class="st-row" style="min-width: 0">
        <span
          class="st-dot"
          :style="{ background: project.color_hex || 'var(--st-accent)' }"
        />
        <span class="st-card-title" style="overflow: hidden; text-overflow: ellipsis">
          {{ project.name }}
        </span>
      </div>
      <LifecycleBadge :lifecycle="project.lifecycle" />
    </div>

    <p class="st-card-meta" style="margin-top: 6px">
      {{ project.house_name || 'ยังไม่ระบุคณะสี' }} ·
      {{ project.academic_year || 'ไม่ระบุปีการศึกษา' }}
    </p>

    <div class="st-row" style="margin-top: 12px; gap: 16px">
      <span class="st-card-meta">
        <b class="st-mono">{{ project.song_count }}</b> เพลง
      </span>
      <span class="st-card-meta">
        <b class="st-mono">{{ project.frame_count }}</b> เฟรม
      </span>
    </div>
  </button>
</template>
