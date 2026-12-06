<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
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
    onionColors?: Record<string, string>
    issueSeats?: Set<string>
    badges?: Record<string, string>
    zones?: DashboardZone[]
    showZoneOverlay?: boolean
    showShortcuts?: boolean
    allowBlockedSelect?: boolean
    focusSeat?: string
  }>(),
  {
    mode: 'multi',
    reverse: false,
    colors: () => ({}),
    onionColors: () => ({}),
    issueSeats: () => new Set<string>(),
    badges: () => ({}),
    zones: () => [],
    showZoneOverlay: false,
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
const seatCells = computed(() => {
  const out: Array<{
    key: string
    r: number
    c: number
    gridRow: number
    gridCol: number
    seatLabel: string
  }> = []
  const rowList = rows.value
  const colList = cols.value
  for (let ri = 0; ri < rowList.length; ri += 1) {
    const r = rowList[ri]!
    for (let ci = 0; ci < colList.length; ci += 1) {
      const c = colList[ci]!
      const key = `${r},${c}`
      out.push({
        key,
        r,
        c,
        gridRow: ri + 2,
        gridCol: ci + 2,
        seatLabel: label(props.layout, key),
      })
    }
  }
  return out
})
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
const hasOnion = computed(() => Object.keys(props.onionColors).length > 0)

const DEFAULT_ZONE_OVERLAY_COLOR = '#60a5fa'
const HEX_COLOR_RE = /^#[a-f0-9]{3,8}$/i

const seatZoneOverlay = computed(() => {
  const colors = new Map<string, string>()
  const names = new Map<string, string>()
  for (const zone of props.zones) {
    const color =
      zone.color_hex && HEX_COLOR_RE.test(zone.color_hex.trim())
        ? zone.color_hex.trim()
        : DEFAULT_ZONE_OVERLAY_COLOR
    for (const cell of zone.cells) {
      const key = `${cell.row},${cell.col}`
      if (!colors.has(key)) {
        colors.set(key, color)
        names.set(key, zone.name)
      }
    }
  }
  return { colors, names }
})

// Drag-select support
const dragging = ref(false)
const dragMode = ref<'add' | 'remove'>('add')

const SWATCH_STYLE_CACHE = new Map<string, Record<string, string>>()

function cachedSwatch(color: string | undefined, reverse: boolean): Record<string, string> {
  if (!color) return {}
  const cacheKey = `${reverse ? '1' : '0'}:${color}`
  let hit = SWATCH_STYLE_CACHE.get(cacheKey)
  if (!hit) {
    hit = swatch(color, reverse)
    if (SWATCH_STYLE_CACHE.size < 512) {
      SWATCH_STYLE_CACHE.set(cacheKey, hit)
    }
  }
  return hit
}

function seatTitle(
  seatLabel: string,
  zoneName: string,
  color: string,
  badge: string | undefined,
): string {
  let out = seatLabel
  if (zoneName) out += ` · ${zoneName}`
  if (color) out += ` · ${color}`
  if (badge) out += ` · ${badge}`
  return out
}

const gridEl = ref<HTMLElement | null>(null)
const seatElByKey = new Map<string, HTMLButtonElement>()
const seatLabelByKey = new Map<string, string>()
const appliedColorByKey = new Map<string, string>()
let appliedReverse = false

const hasImageByKey = new Set<string>()
let pendingTitleTimer: ReturnType<typeof setTimeout> | null = null

function scheduleTitleSync(): void {
  if (pendingTitleTimer !== null) return
  pendingTitleTimer = setTimeout(() => {
    pendingTitleTimer = null
    syncSeatTitles()
  }, 0)
}

function applyColorToButton(
  key: string,
  btn: HTMLButtonElement,
  color: string,
  reverse: boolean,
  updateTitle: boolean,
  showZone: boolean,
  zoneNames: Map<string, string>,
  badges: Record<string, string>,
): void {
  const st = btn.style
  if (!color) {
    st.backgroundColor = ''
    if (hasImageByKey.delete(key)) st.backgroundImage = ''
  } else {
    const sw = cachedSwatch(color, reverse)
    const bgImg = sw.backgroundImage ?? ''
    if (bgImg) {
      st.backgroundColor = ''
      st.backgroundImage = bgImg
      hasImageByKey.add(key)
    } else {
      if (hasImageByKey.delete(key)) st.backgroundImage = ''
      st.backgroundColor = sw.backgroundColor ?? ''
    }
  }
  if (updateTitle) {
    const nextTitle = seatTitle(
      seatLabelByKey.get(key) ?? '',
      showZone ? (zoneNames.get(key) ?? '') : '',
      color,
      badges[key],
    )
    if (btn.title !== nextTitle) btn.title = nextTitle
  }
}

function rebuildSeatElMap(): void {
  seatElByKey.clear()
  seatLabelByKey.clear()
  appliedColorByKey.clear()
  for (const cell of seatCells.value) {
    seatLabelByKey.set(cell.key, cell.seatLabel)
  }
  const root = gridEl.value
  if (!root) return
  const buttons = root.querySelectorAll<HTMLButtonElement>('button.rsg-seat[data-seat-key]')
  for (let i = 0; i < buttons.length; i += 1) {
    const btn = buttons[i]!
    const key = btn.dataset.seatKey
    if (key) seatElByKey.set(key, btn)
  }
  for (const key of hasImageByKey) {
    if (!seatElByKey.has(key)) hasImageByKey.delete(key)
  }
  syncSeatColors(true)
}

function syncSeatTitles(): void {
  const nextColors = props.colors
  const showZone = props.showZoneOverlay
  const zoneNames = seatZoneOverlay.value.names
  const badges = props.badges
  for (const [key, btn] of seatElByKey) {
    const nextTitle = seatTitle(
      seatLabelByKey.get(key) ?? '',
      showZone ? (zoneNames.get(key) ?? '') : '',
      nextColors[key] ?? '',
      badges[key],
    )
    if (btn.title !== nextTitle) btn.title = nextTitle
  }
}

function syncSeatColors(forceAll = false): void {
  const nextColors = props.colors
  const rev = props.reverse
  const showZone = props.showZoneOverlay
  const zoneNames = seatZoneOverlay.value.names
  const badges = props.badges
  const revChanged = rev !== appliedReverse
  const syncTitleNow = forceAll || seatElByKey.size <= 200
  if (forceAll || revChanged) {
    appliedReverse = rev
    appliedColorByKey.clear()
    for (const [key, btn] of seatElByKey) {
      const c = nextColors[key] ?? ''
      applyColorToButton(key, btn, c, rev, syncTitleNow, showZone, zoneNames, badges)
      if (c) appliedColorByKey.set(key, c)
    }
    if (!syncTitleNow) scheduleTitleSync()
    return
  }

  let mutated = false
  // Clear or update previously colored seats
  for (const [key, prev] of appliedColorByKey) {
    const next = nextColors[key] ?? ''
    if (next === prev) continue
    mutated = true
    const btn = seatElByKey.get(key)
    if (btn) applyColorToButton(key, btn, next, rev, syncTitleNow, showZone, zoneNames, badges)
    if (next) appliedColorByKey.set(key, next)
    else appliedColorByKey.delete(key)
  }

  // Apply newly colored seats
  for (const key in nextColors) {
    const next = nextColors[key] ?? ''
    if (!next) continue
    if (appliedColorByKey.get(key) === next) continue
    mutated = true
    const btn = seatElByKey.get(key)
    if (btn) applyColorToButton(key, btn, next, rev, syncTitleNow, showZone, zoneNames, badges)
    appliedColorByKey.set(key, next)
  }

  if (mutated && !syncTitleNow) scheduleTitleSync()
}

onMounted(() => {
  rebuildSeatElMap()
})

watch(
  seatCells,
  () => {
    rebuildSeatElMap()
  },
  { flush: 'post' },
)

watch(
  [() => props.colors, () => props.reverse],
  () => {
    syncSeatColors(false)
  },
  { flush: 'post' },
)

watch(
  [() => props.showZoneOverlay, seatZoneOverlay, () => props.badges],
  () => {
    syncSeatTitles()
  },
  { flush: 'post' },
)

function stopDrag() {
  dragging.value = false
}

if (typeof window !== 'undefined') {
  window.addEventListener('pointerup', stopDrag)
}
onBeforeUnmount(() => {
  if (pendingTitleTimer !== null) {
    clearTimeout(pendingTitleTimer)
    pendingTitleTimer = null
  }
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
        ref="gridEl"
        v-memo="[
          seatCells,
          selectedSet,
          blocked,
          issueSeats,
          badges,
          focusSeat,
          reverse,
          mode,
          allowBlockedSelect,
          showZoneOverlay,
          seatZoneOverlay,
          hasOnion ? colors : null,
          hasOnion ? onionColors : null,
        ]"
        class="rsg-grid"
        :style="{ gridTemplateColumns: `2.4rem repeat(${layout.cols}, minmax(2.6rem, 1fr))` }"
      >
        <div class="rsg-corner" style="grid-column: 1; grid-row: 1" aria-hidden="true" />
        <button
          v-for="(c, ci) in cols"
          :key="'col-' + c"
          type="button"
          class="rsg-axis"
          :style="{ gridColumn: ci + 2, gridRow: 1 }"
          :disabled="mode !== 'multi'"
          :title="`เลือกหลัก ${colLabel(layout, c)}`"
          @click="toggleCol(c)"
        >
          {{ colLabel(layout, c) }}
        </button>

        <button
          v-for="(r, ri) in rows"
          :key="'row-' + r"
          type="button"
          class="rsg-axis"
          :style="{ gridColumn: 1, gridRow: ri + 2 }"
          :disabled="mode !== 'multi'"
          :title="`เลือกแถว ${rowLabel(layout, r)}`"
          @click="toggleRow(r)"
        >
          {{ rowLabel(layout, r) }}
        </button>

        <button
          v-for="cell in seatCells"
          :key="cell.key"
          v-memo="[
            cell.gridCol,
            cell.gridRow,
            cell.seatLabel,
            hasOnion ? (colors[cell.key] ? '' : (onionColors[cell.key] ?? '')) : '',
            selectedSet.has(cell.key),
            issueSeats.has(cell.key),
            badges[cell.key] ?? '',
            focusSeat === cell.key,
            Boolean(focusSeat),
            reverse,
            blocked.has(cell.key),
            allowBlockedSelect,
            showZoneOverlay ? (seatZoneOverlay.colors.get(cell.key) ?? '') : '',
            showZoneOverlay ? (seatZoneOverlay.names.get(cell.key) ?? '') : '',
          ]"
          type="button"
          class="rsg-seat"
          :data-seat-key="cell.key"
          :class="{
            'rsg-seat--blocked': blocked.has(cell.key),
            'rsg-seat--blocked-selectable': blocked.has(cell.key) && allowBlockedSelect,
            'rsg-seat--selected': selectedSet.has(cell.key),
            'rsg-seat--issue': issueSeats.has(cell.key),
            'rsg-seat--focused': focusSeat === cell.key,
            'rsg-seat--dimmed': Boolean(focusSeat) && focusSeat !== cell.key,
          }"
          :disabled="blocked.has(cell.key) && !allowBlockedSelect"
          :aria-pressed="selectedSet.has(cell.key)"
          :style="{ gridColumn: cell.gridCol, gridRow: cell.gridRow }"
          @pointerdown.prevent="onSeatPointerDown(cell.key)"
          @pointerenter="onSeatPointerEnter(cell.key)"
        >
          <span
            v-if="hasOnion && onionColors[cell.key] && !colors[cell.key]"
            class="rsg-onion"
            :style="cachedSwatch(onionColors[cell.key], reverse)"
            aria-hidden="true"
          />
          <span
            v-if="showZoneOverlay && seatZoneOverlay.colors.has(cell.key)"
            class="rsg-zone-frame"
            :style="{ borderColor: seatZoneOverlay.colors.get(cell.key) }"
            aria-hidden="true"
          />
          <span class="rsg-seat-label">{{ cell.seatLabel }}</span>
          <span v-if="badges[cell.key]" class="rsg-seat-badge">{{ badges[cell.key] }}</span>
          <span v-if="issueSeats.has(cell.key)" class="rsg-issue-dot" aria-label="มีจุดต้องแก้" />
        </button>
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
  contain: layout style;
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
  height: 38px;
  padding: 2px;
  border: 1px solid var(--st-line-strong);
  border-radius: 5px;
  background-color: var(--st-panel);
  contain: strict;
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
  outline-offset: -2px;
  z-index: 1;
}
.rsg-seat--dimmed {
  opacity: 0.28;
}
.rsg-seat--selected {
  outline: 2px solid var(--st-accent);
  outline-offset: -1px;
  box-shadow: 0 0 0 2px color-mix(in srgb, var(--st-accent) 24%, transparent);
}
.rsg-seat--issue {
  border-color: var(--st-danger);
}
.rsg-onion {
  position: absolute;
  inset: 0;
  border-radius: inherit;
  opacity: 0.18;
  pointer-events: none;
}
.rsg-zone-frame {
  position: absolute;
  inset: 1px;
  border: 2px solid;
  border-radius: 3px;
  opacity: 0.85;
  pointer-events: none;
}
.rsg-seat-label {
  position: relative;
  z-index: 1;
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
  position: relative;
  z-index: 1;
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
  z-index: 2;
  top: 2px;
  right: 2px;
  width: 7px;
  height: 7px;
  border-radius: 50%;
  background: var(--st-danger);
  border: 1px solid #fff;
}

/* 🎬 คอนทราสต์สำหรับโทนมืด Stand Studio & Live Conductor (ADR-015) */
:global(.stand-studio-dark) .rsg-pill {
  background: rgba(248, 113, 113, 0.18);
  color: #fecaca;
  border: 1px solid rgba(248, 113, 113, 0.35);
}
:global(.stand-studio-dark) .rsg-pill--student {
  background: rgba(96, 165, 250, 0.18);
  color: #bfdbfe;
  border: 1px solid rgba(96, 165, 250, 0.35);
}
:global(.stand-studio-dark) .rsg-seat--selected {
  box-shadow: 0 0 0 2px color-mix(in srgb, var(--st-accent) 45%, transparent);
}
:global(.stand-studio-dark) .rsg-seat-label {
  background: rgba(9, 9, 11, 0.78);
  color: #f4f4f5;
}
:global(.stand-studio-dark) .rsg-seat-badge {
  background: rgba(9, 9, 11, 0.82);
  color: #d4d4d8;
}
:global(.stand-studio-dark) .rsg-issue-dot {
  border-color: var(--st-bg);
}
</style>
