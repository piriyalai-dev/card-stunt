<script setup lang="ts">
import { computed, onBeforeUnmount, ref } from 'vue'
import type { StandLayout } from '@/types/stand'
import {
  colIndices,
  colLabel,
  label,
  rowIndices,
  rowLabel,
  swatch,
  type DashboardZone,
} from '@/services/stand/rehearsal'

const props = withDefaults(
  defineProps<{
    layout: StandLayout
    modelValue: string[]
    mode?: 'multi' | 'single'
    reverse?: boolean
    colors?: Record<string, string>
    issueSeats?: Set<string>
    badges?: Record<string, string>
    zones?: DashboardZone[]
    showShortcuts?: boolean
    allowBlockedSelect?: boolean
    focusSeat?: string
  }>(),
  {
    mode: 'multi',
    reverse: false,
    colors: () => ({}),
    issueSeats: () => new Set<string>(),
    badges: () => ({}),
    zones: () => [],
    showShortcuts: true,
    allowBlockedSelect: false,
    focusSeat: '',
  },
)

const emit = defineEmits<{
  (e: 'update:modelValue', value: string[]): void
  (e: 'update:reverse', value: boolean): void
  (e: 'seat-click', key: string): void
}>()

const rows = computed(() => rowIndices(props.layout))
const cols = computed(() => colIndices(props.layout, props.reverse))
const blocked = computed(
  () => new Set(props.layout.blocked_seats.map((s) => `${s.row},${s.col}`)),
)
const activeKeys = computed(() => {
  const out: string[] = []
  for (const r of rows.value) {
    for (const c of cols.value) {
      const k = `${r},${c}`
      if (!blocked.value.has(k)) out.push(k)
    }
  }
  return out
})
const selectedSet = computed(() => new Set(props.modelValue))

// Drag-select support
const dragging = ref(false)
const dragMode = ref<'add' | 'remove'>('add')

function stopDrag() {
  dragging.value = false
}

if (typeof window !== 'undefined') {
  window.addEventListener('pointerup', stopDrag)
}
onBeforeUnmount(() => {
  if (typeof window !== 'undefined') {
    window.removeEventListener('pointerup', stopDrag)
  }
})

function updateSelection(next: Set<string>) {
  emit('update:modelValue', Array.from(next))
}

function onSeatPointerDown(key: string) {
  if (blocked.value.has(key) && !props.allowBlockedSelect) return
  emit('seat-click', key)
  if (props.mode === 'single') {
    emit('update:modelValue', [key])
    return
  }
  const has = selectedSet.value.has(key)
  dragMode.value = has ? 'remove' : 'add'
  dragging.value = true
  const next = new Set(selectedSet.value)
  if (has) next.delete(key)
  else next.add(key)
  updateSelection(next)
}

function onSeatPointerEnter(key: string) {
  if (!dragging.value || props.mode !== 'multi') return
  if (blocked.value.has(key) && !props.allowBlockedSelect) return
  const next = new Set(selectedSet.value)
  if (dragMode.value === 'add') next.add(key)
  else next.delete(key)
  updateSelection(next)
}

function toggleRow(r: number) {
  if (props.mode !== 'multi') return
  const rowKeys = cols.value
    .map((c) => `${r},${c}`)
    .filter((k) => props.allowBlockedSelect || !blocked.value.has(k))
  const allSelected = rowKeys.length > 0 && rowKeys.every((k) => selectedSet.value.has(k))
  const next = new Set(selectedSet.value)
  for (const k of rowKeys) {
    if (allSelected) next.delete(k)
    else next.add(k)
  }
  updateSelection(next)
}

function toggleCol(c: number) {
  if (props.mode !== 'multi') return
  const colKeys = rows.value
    .map((r) => `${r},${c}`)
    .filter((k) => props.allowBlockedSelect || !blocked.value.has(k))
  const allSelected = colKeys.length > 0 && colKeys.every((k) => selectedSet.value.has(k))
  const next = new Set(selectedSet.value)
  for (const k of colKeys) {
    if (allSelected) next.delete(k)
    else next.add(k)
  }
  updateSelection(next)
}

function selectGroup(side: 'all' | 'left' | 'right') {
  if (props.mode !== 'multi') return
  const g = props.layout
  const picked = activeKeys.value.filter((k) => {
    if (side === 'all') return true
    const c = Number(k.split(',')[1])
    // ฝั่งซ้ายของพี่ = ซ้ายของคนดูที่หันเข้าหาแสตน
    const x = g.col_direction === 'left_to_right' ? c : g.cols - 1 - c
    return side === 'left' ? x < Math.floor(g.cols / 2) : x >= Math.floor(g.cols / 2)
  })
  emit('update:modelValue', picked)
}

function selectZone(zone: DashboardZone) {
  if (props.mode !== 'multi') return
  const picked = zone.cells
    .map((cell) => `${cell.row},${cell.col}`)
    .filter((k) => !blocked.value.has(k))
  emit('update:modelValue', picked)
}

function clearSelection() {
  emit('update:modelValue', [])
}
</script>

<template>
  <div class="rsg-root">
    <div class="rsg-toolbar">
      <div class="rsg-perspective">
        <span class="rsg-pill" :class="{ 'rsg-pill--student': reverse }">
          {{ reverse ? 'มุมเด็ก (นั่งหันออก)' : 'มุมพี่สตาฟ (หันเข้าหาแสตน)' }}
        </span>
        <button
          type="button"
          class="st-btn st-btn--outline st-btn--sm"
          @click="emit('update:reverse', !reverse)"
        >
          <i class="bi bi-arrow-left-right" /> กลับมุมดู
        </button>
      </div>

      <div v-if="showShortcuts && mode === 'multi'" class="rsg-shortcuts">
        <button type="button" class="st-btn st-btn--outline st-btn--sm" @click="selectGroup('all')">
          ทั้งหมด
        </button>
        <button
          type="button"
          class="st-btn st-btn--outline st-btn--sm"
          @click="selectGroup('left')"
        >
          ฝั่งซ้ายของพี่
        </button>
        <button
          type="button"
          class="st-btn st-btn--outline st-btn--sm"
          @click="selectGroup('right')"
        >
          ฝั่งขวาของพี่
        </button>
        <button
          v-for="z in zones"
          :key="z.id"
          type="button"
          class="st-btn st-btn--ghost st-btn--sm"
          @click="selectZone(z)"
        >
          {{ z.name }}
        </button>
        <button
          v-if="modelValue.length"
          type="button"
          class="st-btn st-btn--ghost st-btn--sm"
          @click="clearSelection"
        >
          ล้างที่เลือก ({{ modelValue.length }})
        </button>
      </div>
    </div>

    <p class="rsg-hint">
      {{
        mode === 'multi'
          ? 'คลิกหรือลากคลุมที่นั่ง · คลิกหัวแถว/หัวหลักเพื่อเลือกทั้งแถวหรือหลัก'
          : 'คลิกที่นั่งเพื่อดูรายละเอียด'
      }}
      <span v-if="mode === 'multi' && modelValue.length" class="rsg-count">
        · เลือกแล้ว {{ modelValue.length }} / {{ activeKeys.length }} ที่นั่ง
      </span>
    </p>

    <div class="rsg-scroll">
      <div
        class="rsg-grid"
        :style="{ gridTemplateColumns: `2.4rem repeat(${layout.cols}, minmax(2.6rem, 1fr))` }"
      >
        <div class="rsg-corner" aria-hidden="true" />
        <button
          v-for="c in cols"
          :key="'col-' + c"
          type="button"
          class="rsg-axis"
          :disabled="mode !== 'multi'"
          :title="`เลือกหลัก ${colLabel(layout, c)}`"
          @click="toggleCol(c)"
        >
          {{ colLabel(layout, c) }}
        </button>

        <template v-for="r in rows" :key="'row-' + r">
          <button
            type="button"
            class="rsg-axis"
            :disabled="mode !== 'multi'"
            :title="`เลือกแถว ${rowLabel(layout, r)}`"
            @click="toggleRow(r)"
          >
            {{ rowLabel(layout, r) }}
          </button>

          <button
            v-for="c in cols"
            :key="`${r},${c}`"
            type="button"
            class="rsg-seat"
            :class="{
              'rsg-seat--blocked': blocked.has(`${r},${c}`),
              'rsg-seat--blocked-selectable': blocked.has(`${r},${c}`) && allowBlockedSelect,
              'rsg-seat--selected': selectedSet.has(`${r},${c}`),
              'rsg-seat--issue': issueSeats.has(`${r},${c}`),
              'rsg-seat--focused': focusSeat === `${r},${c}`,
              'rsg-seat--dimmed': Boolean(focusSeat) && focusSeat !== `${r},${c}`,
            }"
            :disabled="blocked.has(`${r},${c}`) && !allowBlockedSelect"
            :aria-pressed="selectedSet.has(`${r},${c}`)"
            :style="swatch(colors[`${r},${c}`], reverse)"
            :title="
              [label(layout, `${r},${c}`), colors[`${r},${c}`], badges[`${r},${c}`]]
                .filter(Boolean)
                .join(' · ')
            "
            @pointerdown.prevent="onSeatPointerDown(`${r},${c}`)"
            @pointerenter="onSeatPointerEnter(`${r},${c}`)"
          >
            <span class="rsg-seat-label">{{ label(layout, `${r},${c}`) }}</span>
            <span v-if="badges[`${r},${c}`]" class="rsg-seat-badge">{{
              badges[`${r},${c}`]
            }}</span>
            <span v-if="issueSeats.has(`${r},${c}`)" class="rsg-issue-dot" aria-label="มีจุดต้องแก้" />
          </button>
        </template>
      </div>
    </div>
  </div>
</template>

<style scoped>
.rsg-root {
  display: grid;
  gap: 8px;
}
.rsg-toolbar {
  display: flex;
  flex-wrap: wrap;
  justify-content: space-between;
  align-items: center;
  gap: 8px;
}
.rsg-perspective,
.rsg-shortcuts {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 6px;
}
.rsg-pill {
  display: inline-flex;
  align-items: center;
  padding: 4px 10px;
  border-radius: 999px;
  font-size: 12px;
  font-weight: 600;
  background: #fee2e2;
  color: #991b1b;
}
.rsg-pill--student {
  background: #dbeafe;
  color: #1e40af;
}
.rsg-hint {
  font-size: 12px;
  color: var(--st-text-2);
  margin: 0;
}
.rsg-count {
  font-weight: 600;
  color: var(--st-text);
}
.rsg-scroll {
  overflow-x: auto;
  padding-bottom: 4px;
}
.rsg-grid {
  display: grid;
  gap: 3px;
  user-select: none;
}
.rsg-corner {
  min-height: 26px;
}
.rsg-axis {
  display: flex;
  align-items: center;
  justify-content: center;
  min-height: 26px;
  font-family: 'JetBrains Mono', monospace;
  font-size: 11px;
  font-weight: 600;
  color: var(--st-text-2);
  background: var(--st-panel-2);
  border: 1px solid var(--st-line);
  border-radius: 4px;
}
.rsg-axis:not(:disabled):hover {
  background: var(--st-hover);
  color: var(--st-text);
}
.rsg-seat {
  position: relative;
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  gap: 1px;
  min-height: 36px;
  padding: 2px;
  border: 1px solid var(--st-line-strong);
  border-radius: 5px;
  background: var(--st-panel);
  transition: transform 80ms ease, box-shadow 80ms ease;
}
.rsg-seat:not(:disabled):hover {
  border-color: var(--st-text-2);
}
.rsg-seat--blocked {
  opacity: 0.25;
  background: var(--st-panel-2);
  cursor: not-allowed;
}
.rsg-seat--blocked-selectable {
  opacity: 0.48;
  cursor: pointer;
  border-style: dashed;
}
.rsg-seat--focused {
  outline: 2px solid var(--st-accent);
  outline-offset: 0;
  z-index: 1;
}
.rsg-seat--dimmed {
  opacity: 0.28;
}
.rsg-seat--selected {
  outline: 2px solid var(--st-accent);
  outline-offset: -1px;
  box-shadow: 0 0 0 2px rgba(185, 28, 28, 0.18);
}
.rsg-seat--issue {
  border-color: var(--st-danger);
}
.rsg-seat-label {
  font-family: 'JetBrains Mono', monospace;
  font-size: 11px;
  font-weight: 600;
  padding: 1px 4px;
  border-radius: 3px;
  background: rgba(255, 255, 255, 0.9);
  color: #1f2328;
  line-height: 1.2;
}
.rsg-seat-badge {
  font-size: 10px;
  max-width: 100%;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  padding: 0 3px;
  border-radius: 3px;
  background: rgba(255, 255, 255, 0.85);
  color: var(--st-text-2);
}
.rsg-issue-dot {
  position: absolute;
  top: 2px;
  right: 2px;
  width: 7px;
  height: 7px;
  border-radius: 50%;
  background: var(--st-danger);
  border: 1px solid #fff;
}
</style>
