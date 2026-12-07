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
    compact?: boolean
    zoom?: number
    targetBrush?: boolean
    stageWidth?: number
    stageHeight?: number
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
    compact: false,
    zoom: 1,
    targetBrush: false,
    stageWidth: 0,
    stageHeight: 0,
  },
)

const emit = defineEmits<{
  (e: 'update:modelValue', value: string[]): void
  (e: 'update:reverse', value: boolean): void
  (e: 'seat-click', key: string): void
  (e: 'brush-start', key: string): void
  (e: 'brush-seat', key: string): void
  (e: 'brush-finish', commit: boolean): void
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
const compactCellPx = computed(() => {
  if (!props.compact) return 0
  if (props.stageWidth > 0 && props.stageHeight > 0) {
    const byW = (props.stageWidth - 54 - props.layout.cols * 2) / props.layout.cols
    const byH = (props.stageHeight - 105 - props.layout.rows * 2) / props.layout.rows
    return Math.max(4, Math.min(byW, byH)) * props.zoom
  }
  return 20 * props.zoom
})
const gridStyle = computed(() =>
  props.compact
    ? {
        '--rsg-cols': String(props.layout.cols),
        '--rsg-rows': String(props.layout.rows),
        '--rsg-cell': `${compactCellPx.value.toFixed(2)}px`,
      }
    : { gridTemplateColumns: `2.4rem repeat(${props.layout.cols}, minmax(2.6rem, 1fr))` },
)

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
let dragStart: { key: string; selection: Set<string> } | null = null
let keyboardAnchor = ''
let brushing = false

interface CompactSeatVisual {
  bgColor: string
  bgImage: string
  whiteEdge: '' | 'all' | 'l' | 'r'
}

const SWATCH_STYLE_CACHE = new Map<string, Record<string, string>>()
const COMPACT_VISUAL_CACHE = new Map<string, CompactSeatVisual>()
const WHITE_CELL_RE = /^#(?:fff|ffffff|f8fafc)$/i

function compactVisual(color: string, reverse: boolean): CompactSeatVisual {
  const key = `${reverse ? '1' : '0'}:${color}`
  const cached = COMPACT_VISUAL_CACHE.get(key)
  if (cached !== undefined) return cached

  let visual: CompactSeatVisual
  const slashIdx = color.indexOf(' / ')
  if (slashIdx < 0) {
    visual = {
      bgColor: color,
      bgImage: '',
      whiteEdge: WHITE_CELL_RE.test(color) ? 'all' : '',
    }
  } else {
    const first = color.slice(0, slashIdx)
    const second = color.slice(slashIdx + 3)
    const left = reverse ? second : first
    const right = reverse ? first : second
    const leftWhite = WHITE_CELL_RE.test(left)
    const rightWhite = WHITE_CELL_RE.test(right)
    if (left === right) {
      visual = {
        bgColor: left,
        bgImage: '',
        whiteEdge: leftWhite ? 'all' : '',
      }
    } else {
      const style = cachedSwatch(color, reverse)
      visual = {
        bgColor: style.backgroundColor ?? '',
        bgImage: style.backgroundImage ?? '',
        whiteEdge: leftWhite && rightWhite ? 'all' : leftWhite ? 'l' : rightWhite ? 'r' : '',
      }
    }
  }
  if (COMPACT_VISUAL_CACHE.size < 512) COMPACT_VISUAL_CACHE.set(key, visual)
  return visual
}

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
const whiteEdgeByKey = new Map<string, string>()

function setWhiteEdge(key: string, btn: HTMLButtonElement, nextEdge: string): void {
  const prevEdge = whiteEdgeByKey.get(key) ?? ''
  if (prevEdge === nextEdge) return
  if (nextEdge) {
    btn.dataset.white = nextEdge
    whiteEdgeByKey.set(key, nextEdge)
  } else {
    delete btn.dataset.white
    whiteEdgeByKey.delete(key)
  }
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
    if (props.compact) setWhiteEdge(key, btn, '')
  } else if (props.compact) {
    const vis = compactVisual(color, reverse)
    if (vis.bgImage) {
      st.backgroundColor = ''
      st.backgroundImage = vis.bgImage
      hasImageByKey.add(key)
    } else {
      if (hasImageByKey.delete(key)) st.backgroundImage = ''
      st.backgroundColor = vis.bgColor
    }
    setWhiteEdge(key, btn, vis.whiteEdge)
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
  whiteEdgeByKey.clear()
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
  if (seatElByKey.size > 200) return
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

function syncSingleSeatTitle(target: EventTarget | null): void {
  if (seatElByKey.size <= 200 || !(target instanceof Element)) return
  const btn = target.closest<HTMLButtonElement>('button.rsg-seat[data-seat-key]')
  const key = btn?.dataset.seatKey
  if (!btn || !key) return
  const nextTitle = seatTitle(
    seatLabelByKey.get(key) ?? '',
    props.showZoneOverlay ? (seatZoneOverlay.value.names.get(key) ?? '') : '',
    props.colors[key] ?? '',
    props.badges[key],
  )
  if (btn.title !== nextTitle) btn.title = nextTitle
}

function syncSeatColors(forceAll = false): void {
  const nextColors = props.colors
  const rev = props.reverse
  const showZone = props.showZoneOverlay
  const zoneNames = seatZoneOverlay.value.names
  const badges = props.badges
  const revChanged = rev !== appliedReverse
  const syncTitleNow = seatElByKey.size <= 200
  if (forceAll || revChanged) {
    appliedReverse = rev
    appliedColorByKey.clear()
    for (const [key, btn] of seatElByKey) {
      const c = nextColors[key] ?? ''
      applyColorToButton(key, btn, c, rev, syncTitleNow, showZone, zoneNames, badges)
      if (c) appliedColorByKey.set(key, c)
    }
    return
  }

  // Clear or update previously colored seats
  for (const [key, prev] of appliedColorByKey) {
    const next = nextColors[key] ?? ''
    if (next === prev) continue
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
    const btn = seatElByKey.get(key)
    if (btn) applyColorToButton(key, btn, next, rev, syncTitleNow, showZone, zoneNames, badges)
    appliedColorByKey.set(key, next)
  }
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
  if (brushing) {
    brushing = false
    emit('brush-finish', true)
  }
  dragging.value = false
  dragStart = null
}

function cancelDrag() {
  if (brushing) {
    brushing = false
    emit('brush-finish', false)
  }
  if (dragStart) updateSelection(dragStart.selection)
  stopDrag()
}

function cancelDragOnEscape(event: KeyboardEvent) {
  if (event.key === 'Escape' && (dragging.value || brushing)) cancelDrag()
}

if (typeof window !== 'undefined') {
  window.addEventListener('pointerup', stopDrag)
  window.addEventListener('pointercancel', cancelDrag)
  window.addEventListener('keydown', cancelDragOnEscape)
}
onBeforeUnmount(() => {
  if (brushing) cancelDrag()
  if (typeof window !== 'undefined') {
    window.removeEventListener('pointerup', stopDrag)
    window.removeEventListener('pointercancel', cancelDrag)
    window.removeEventListener('keydown', cancelDragOnEscape)
  }
})

function updateSelection(next: Set<string>) {
  emit('update:modelValue', Array.from(next))
}

function onSeatPointerDown(key: string) {
  if (blocked.value.has(key) && !props.allowBlockedSelect) return
  if (props.targetBrush) {
    brushing = true
    emit('brush-start', key)
    return
  }
  emit('seat-click', key)
  if (props.mode === 'single') {
    emit('update:modelValue', [key])
    return
  }
  const has = selectedSet.value.has(key)
  dragMode.value = has ? 'remove' : 'add'
  dragging.value = true
  dragStart = { key, selection: new Set(selectedSet.value) }
  const next = new Set(selectedSet.value)
  if (has) next.delete(key)
  else next.add(key)
  updateSelection(next)
}

function onSeatPointerEnter(key: string) {
  if (brushing) {
    if (!blocked.value.has(key)) emit('brush-seat', key)
    return
  }
  if (!dragging.value || props.mode !== 'multi') return
  if (props.compact && dragStart) {
    selectRectangle(dragStart.key, key, dragStart.selection, dragMode.value)
    return
  }
  if (blocked.value.has(key) && !props.allowBlockedSelect) return
  const next = new Set(selectedSet.value)
  if (dragMode.value === 'add') next.add(key)
  else next.delete(key)
  updateSelection(next)
}

function selectRectangle(from: string, to: string, selection: Set<string>, operation: 'add' | 'remove') {
  const [fromRow = 0, fromCol = 0] = from.split(',').map(Number)
  const [toRow = 0, toCol = 0] = to.split(',').map(Number)
  const next = new Set(selection)
  for (let row = Math.min(fromRow, toRow); row <= Math.max(fromRow, toRow); row += 1) {
    for (let col = Math.min(fromCol, toCol); col <= Math.max(fromCol, toCol); col += 1) {
      const key = `${row},${col}`
      if (blocked.value.has(key) && !props.allowBlockedSelect) continue
      if (operation === 'add') next.add(key)
      else next.delete(key)
    }
  }
  updateSelection(next)
}

function onSeatKeyboardClick(key: string, event: MouseEvent) {
  if (event.detail !== 0) return
  if (props.compact && props.mode === 'multi' && event.shiftKey && keyboardAnchor) {
    selectRectangle(keyboardAnchor, key, selectedSet.value, 'add')
    return
  }
  keyboardAnchor = key
  onSeatPointerDown(key)
  stopDrag()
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
  <div class="rsg-root" :class="{ 'rsg-root--compact': compact }">
    <div class="rsg-toolbar">
      <div v-if="!compact" class="rsg-perspective">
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
          ? targetBrush ? 'คลิกหรือลากเพื่อระบายสีเป้าหมาย · กด Esc เพื่อยกเลิก' : 'คลิกหรือลากคลุมที่นั่ง · คลิกหัวแถว/หัวหลักเพื่อเลือกทั้งแถวหรือหลัก'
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
          gridStyle,
        ]"
        class="rsg-grid"
        :style="gridStyle"
        @pointerover="syncSingleSeatTitle($event.target)"
        @focusin="syncSingleSeatTitle($event.target)"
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
          :aria-label="compact ? `${cell.seatLabel}${issueSeats.has(cell.key) ? ' มีจุดต้องแก้' : ''}` : undefined"
          :aria-pressed="selectedSet.has(cell.key)"
          :style="{ gridColumn: cell.gridCol, gridRow: cell.gridRow }"
          @pointerdown.left.prevent="onSeatPointerDown(cell.key)"
          @pointerenter="onSeatPointerEnter(cell.key)"
          @click="onSeatKeyboardClick(cell.key, $event)"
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
.rsg-root--compact .rsg-grid {
  grid-template-columns: 26px repeat(var(--rsg-cols), var(--rsg-cell, 20px));
  grid-template-rows: 18px repeat(var(--rsg-rows), var(--rsg-cell, 20px));
  gap: 2px;
  width: max-content;
  margin-inline: auto;
}
.rsg-root--compact .rsg-seat {
  height: var(--rsg-cell, 20px);
  padding: 0;
  border: 0;
  border-radius: 0;
  background-color: var(--st-line);
}
.rsg-root--compact .rsg-axis { font-size: 9px; min-height: 0; line-height: 1; }
.rsg-root--compact .rsg-corner { min-height: 18px; }
.rsg-root--compact .rsg-seat-label { display: none; font-size: 8px; padding: 0; }
.rsg-root--compact .rsg-seat:is(:hover, :focus-visible) .rsg-seat-label { display: block; }
.rsg-root--compact .rsg-seat[data-white='all']:not(.rsg-seat--issue) { box-shadow: inset 0 0 0 1px var(--st-white-cell-line); }
.rsg-root--compact .rsg-seat[data-white='l']:not(.rsg-seat--issue) {
  box-shadow: inset 1px 0 0 var(--st-white-cell-line), inset 0 1px 0 var(--st-white-cell-line), inset 0 -1px 0 var(--st-white-cell-line);
}
.rsg-root--compact .rsg-seat[data-white='r']:not(.rsg-seat--issue) {
  box-shadow: inset -1px 0 0 var(--st-white-cell-line), inset 0 1px 0 var(--st-white-cell-line), inset 0 -1px 0 var(--st-white-cell-line);
}
.rsg-root--compact .rsg-seat--issue { box-shadow: inset 0 0 0 2px var(--st-danger); }
.rsg-root--compact .rsg-seat--selected,
.rsg-root--compact .rsg-seat:focus-visible {
  outline: 2px solid var(--st-selection);
  outline-offset: -2px;
}
.rsg-root--compact .rsg-seat--blocked {
  background-image: repeating-linear-gradient(135deg, var(--st-line) 0 2px, transparent 2px 5px);
  opacity: 0.9;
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
