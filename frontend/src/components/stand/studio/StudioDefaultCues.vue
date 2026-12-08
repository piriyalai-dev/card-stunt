<script setup lang="ts">
import { computed, type Directive } from 'vue'
import StageButton from '@/components/stand/StageButton.vue'
import { findSliceIndexAtBeat, type BaseClipRange } from '@/lib/stand/studioOps'
import type { DefaultTimingEdit } from '@/lib/stand/studioTimingPreflight'
import type { CompiledTimeline, LyricTimelineBlock, OverlayTrack } from '@/lib/stand/timelineCompiler'
import { colIndices, rowIndices } from '@/services/stand/rehearsal'
import type { StandLayout } from '@/types/stand'

const props = defineProps<{
  ranges: readonly BaseClipRange[]
  selectedId: string
  layout: StandLayout
  compiled: CompiledTimeline | null
  lyricBlocks?: readonly LyricTimelineBlock[]
  overlayTracks?: readonly OverlayTrack[]
  reverse: boolean
  readOnly: boolean
}>()
defineEmits<{ select: [clipId: string]; timing: [edit: DefaultTimingEdit] }>()

const rows = computed(() => rowIndices(props.layout))
const cols = computed(() => colIndices(props.layout, props.reverse))
const selectedIndex = computed(() => props.ranges.findIndex((range) => range.clip.id === props.selectedId))
const cueThumbEntries = computed(() =>
  props.ranges.map((range) => {
    const hasLyric = (props.lyricBlocks ?? []).some(
      (b) => b.start_beat < range.endBeat && b.start_beat + b.duration_beats > range.startBeat,
    )
    const hasOverlay = (props.overlayTracks ?? []).some((t) =>
      t.clips.some((c) => c.start_beat < range.endBeat && c.start_beat + c.duration_beats > range.startBeat),
    )
    return {
      range,
      hasComplex: hasLyric || hasOverlay,
      frame: props.compiled?.frames[findSliceIndexAtBeat(props.compiled, range.startBeat)],
    }
  }),
)

function drawCue(canvas: HTMLCanvasElement, frame: Record<string, string> | undefined) {
  const context = canvas.getContext('2d')
  if (!context) return
  context.clearRect(0, 0, canvas.width, canvas.height)
  if (!frame) return
  rows.value.forEach((row, y) => cols.value.forEach((col, x) => {
    const color = frame[`${row},${col}`]
    if (!color) return
    const hands = color.split(' / ')
    if (props.reverse) hands.reverse()
    context.fillStyle = hands[0]!
    context.fillRect(x * 3, y * 3, hands.length > 1 ? 1 : 2, 2)
    if (hands[1]) {
      context.fillStyle = hands[1]
      context.fillRect(x * 3 + 1, y * 3, 1, 2)
    }
  }))
}

const vCueArt: Directive<HTMLCanvasElement, { frame: Record<string, string> | undefined; reverse: boolean }> = {
  mounted(canvas, binding) { drawCue(canvas, binding.value.frame) },
  updated(canvas, binding) {
    if (binding.oldValue?.frame !== binding.value.frame || binding.oldValue?.reverse !== binding.value.reverse) {
      drawCue(canvas, binding.value.frame)
    }
  },
}
</script>

<template>
  <nav class="default-cues" aria-label="ท่าเชียร์" data-testid="studio-default-cues">
    <div class="default-cues-heading">
      <h2 class="font-semibold">ท่าเชียร์</h2>
      <StageButton size="sm" :disabled="readOnly" data-testid="default-cue-add" @click="$emit('timing', { kind: 'add', afterId: selectedId || null })">
        + เพิ่มท่าเชียร์
      </StageButton>
    </div>
    <ol class="default-cues-list">
      <li
        v-for="(entry, index) in cueThumbEntries"
        :key="entry.range.clip.id"
        v-memo="[entry.range.clip.id === selectedId, index, entry.range.clip.signal, entry.range.clip.duration_beats, entry.frame, entry.hasComplex, reverse]"
        class="min-w-0"
      >
        <button
          type="button"
          class="default-cue"
          :aria-current="entry.range.clip.id === selectedId ? 'true' : undefined"
          :data-testid="`default-cue-${entry.range.clip.id}`"
          @click="$emit('select', entry.range.clip.id)"
        >
          <canvas
            v-cue-art="{ frame: entry.frame, reverse }"
            class="default-cue-art"
            :width="layout.cols * 3"
            :height="layout.rows * 3"
            aria-hidden="true"
          />
          <strong>{{ String(index + 1).padStart(2, '0') }} {{ entry.range.clip.signal || `ท่าที่ ${index + 1}` }}</strong>
          <div class="default-cue-meta">
            <span>{{ entry.range.clip.duration_beats }} จังหวะ</span>
            <span v-if="entry.hasComplex" class="default-cue-tag">ไทม์ไลน์</span>
          </div>
        </button>
      </li>
    </ol>
    <div v-if="selectedIndex >= 0" class="default-cue-actions" role="group" aria-label="จัดลำดับท่าเชียร์">
      <StageButton size="sm" variant="outline" :disabled="readOnly || selectedIndex === 0" @click="$emit('timing', { kind: 'reorder', clipId: selectedId, index: selectedIndex - 1 })">← ก่อน</StageButton>
      <StageButton size="sm" variant="outline" :disabled="readOnly || selectedIndex >= ranges.length - 1" @click="$emit('timing', { kind: 'reorder', clipId: selectedId, index: selectedIndex + 1 })">หลัง →</StageButton>
      <StageButton size="sm" variant="ghost" :disabled="readOnly" @click="$emit('timing', { kind: 'delete', clipId: selectedId })">ลบท่า</StageButton>
    </div>
  </nav>
</template>

<style scoped>
.default-cues {
  display: flex;
  flex-direction: column;
  gap: 10px;
  min-height: 0;
  min-width: 0;
  padding: 12px;
  background: var(--st-panel);
  border-inline-end: 1px solid var(--st-line);
}
.default-cues-list {
  display: flex;
  flex-direction: column;
  gap: 8px;
  overflow: auto;
  padding: 3px;
}
.default-cues-heading, .default-cue-actions { display: flex; gap: 5px; align-items: center; flex-wrap: wrap; }
.default-cues-heading { justify-content: space-between; }
.default-cue-art { width: 100%; image-rendering: pixelated; background: var(--st-panel-2); }
.default-cue {
  display: grid;
  gap: 4px;
  width: 100%;
  padding: 8px;
  text-align: start;
  border: 1px solid var(--st-line);
  border-radius: var(--st-r-panel);
  background: var(--st-bg);
}
.default-cue[aria-current='true'] {
  border-color: var(--st-brand);
  background: var(--st-brand-soft);
}
.default-cue-meta {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 4px;
}
.default-cue-tag {
  font-size: 11px;
  padding: 1px 6px;
  border-radius: 4px;
  background: var(--st-selection-soft);
  color: var(--st-selection);
  font-weight: 600;
}
.default-cue span { color: var(--st-text-2); }
.default-cue strong { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
@media (max-height: 800px), (max-width: 900px) {
  .default-cues { border-inline-end: 0; border-top: 1px solid var(--st-line); }
  .default-cues-list { flex-direction: row; }
  .default-cues-list > li { flex: 0 0 144px; }
}
</style>
