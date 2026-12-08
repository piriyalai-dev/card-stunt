<script setup lang="ts">
import { computed } from 'vue'
import LifecycleBadge from './LifecycleBadge.vue'
import StageButton from './StageButton.vue'
import type { StandProject } from '@/types/stand'

const props = defineProps<{ project: StandProject }>()
defineEmits<{ (event: 'open'): void; (event: 'open-songs'): void }>()

const accent = computed(() => props.project.color_hex || 'var(--st-brand)')
const previewTiles = Array.from({ length: 44 }, (_, index) => {
  const row = Math.floor(index / 11)
  const col = index % 11
  const dx = Math.abs(col - 5)
  return (
    (row === 0 && (dx === 2 || dx === 3)) ||
    (row === 1 && dx <= 4) ||
    (row === 2 && dx <= 3) ||
    (row === 3 && dx <= 1)
  )
})
</script>

<template>
  <article class="st-panel spc-card">
    <div class="spc-preview" aria-hidden="true">
      <div class="spc-mini-grid">
        <span
          v-for="(lit, idx) in previewTiles"
          :key="idx"
          class="spc-mini-cell"
          :style="lit ? { background: accent } : undefined"
        />
      </div>
    </div>

    <div class="st-between">
      <div class="st-row" style="min-width: 0">
        <span class="st-dot" :style="{ background: accent }" />
        <h2 class="st-card-title spc-title">{{ project.name }}</h2>
      </div>
      <LifecycleBadge :lifecycle="project.lifecycle" />
    </div>

    <p class="st-card-meta spc-meta">
      {{ project.house_name || 'ยังไม่ระบุคณะสี' }} ·
      {{ project.academic_year ? `ปีการศึกษา ${project.academic_year}` : 'ไม่ระบุปีการศึกษา' }}
    </p>

    <p class="st-card-meta spc-summary">
      <strong class="st-mono">{{ project.song_count }}</strong> เพลง
      <span v-if="project.song_count === 0">· ยังไม่มีเพลงในงานนี้</span>
      <span v-else>· พร้อมเข้าจัดการผังและท่าเชียร์</span>
    </p>

    <hr class="st-divider spc-divider" />

    <div class="st-between">
      <StageButton size="sm" @click="$emit('open')">
        เปิดงาน
      </StageButton>
      <StageButton variant="outline" size="sm" @click="$emit('open-songs')">
        เพลงและท่าเชียร์ →
      </StageButton>
    </div>
  </article>
</template>

<style scoped>
.spc-card {
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.spc-preview {
  padding: 12px;
  border-radius: var(--st-r-ctl);
  background: var(--st-panel-2);
  border: 1px solid var(--st-line);
  margin-bottom: 2px;
}

.spc-mini-grid {
  display: grid;
  grid-template-columns: repeat(11, minmax(0, 1fr));
  gap: 3px;
}

.spc-mini-cell {
  aspect-ratio: 1;
  border-radius: 2px;
  background: color-mix(in srgb, var(--st-line-strong) 42%, var(--st-panel));
}

.spc-title {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.spc-meta {
  margin: 0;
}

.spc-summary {
  margin: 0;
  color: var(--st-text);
}

.spc-divider {
  margin: 4px 0;
}
</style>
