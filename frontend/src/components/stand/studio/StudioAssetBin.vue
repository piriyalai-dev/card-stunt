<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import StageButton from '@/components/stand/StageButton.vue'
import {
  MAX_SAVED_PATTERNS,
  type CompilerMoveInput,
  type Hand,
} from '@/lib/stand/timelineCompiler'
import {
  swatch,
  type Dashboard,
  type DashboardZone,
  type SavedPattern,
} from '@/services/stand/rehearsal'

export interface StudioMovePreset {
  hand: Hand
  item: string
  state: string
  action: string
  visible: boolean
  retrigger: boolean
}

type AssetTab = 'equipment' | 'patterns' | 'zones' | 'lyrics'

const HANDS: readonly Hand[] = ['ซ้าย', 'ขวา', 'สองมือ']
const COMMON_ACTIONS: readonly string[] = ['ยก', 'พลิก', 'ลง', 'เก็บ', 'โบก', 'ตบมือ', 'ชู']

const props = withDefaults(
  defineProps<{
    dashboard: Dashboard | null
    lyrics: string[]
    selectedSeatCount: number
    hasSelectedClip: boolean
    readOnly?: boolean
    activePreset?: Partial<StudioMovePreset> | null
    collapsible?: boolean
    patterns?: readonly SavedPattern[]
    patternsLoading?: boolean
    patternsSaving?: boolean
    patternsError?: string
    canMutatePatterns?: boolean
    maxPatterns?: number
  }>(),
  {
    readOnly: false,
    activePreset: null,
    collapsible: true,
    patterns: () => [],
    patternsLoading: false,
    patternsSaving: false,
    patternsError: '',
    canMutatePatterns: true,
    maxPatterns: MAX_SAVED_PATTERNS,
  },
)

const emit = defineEmits<{
  (e: 'select-preset', preset: StudioMovePreset): void
  (e: 'apply-preset-move', move: CompilerMoveInput): void
  (e: 'select-zone-seats', seatKeys: string[], zoneId: number): void
  (e: 'bind-lyric-to-clip', lineNo: number, text: string): void
  (e: 'add-lyric-block', lineNo: number, text: string): void
  (e: 'save-pattern', name: string, category: string): void
  (e: 'apply-pattern', pattern: SavedPattern, mode: 'replace' | 'merge'): void
  (e: 'rename-pattern', patternId: string, name: string): void
  (e: 'delete-pattern', patternId: string): void
  (e: 'reload-patterns'): void
  (e: 'collapse'): void
}>()

const activeTab = ref<AssetTab>('equipment')
const searchQuery = ref('')
const patternSearchQuery = ref('')
const newPatternName = ref('')
const newPatternCategory = ref('')
const renamingPatternId = ref('')
const renamedPatternName = ref('')

const hand = ref<Hand>(props.activePreset?.hand ?? 'ซ้าย')
const selectedItem = ref<string>(props.activePreset?.item ?? '')
const selectedState = ref<string>(props.activePreset?.state ?? '')
const action = ref<string>(props.activePreset?.action ?? 'ยก')
const visible = ref<boolean>(props.activePreset?.visible ?? true)
const retrigger = ref<boolean>(props.activePreset?.retrigger ?? false)

watch(
  () => props.activePreset,
  (next) => {
    if (!next) return
    if (next.hand !== undefined) hand.value = next.hand
    if (next.item !== undefined) selectedItem.value = next.item
    if (next.state !== undefined) selectedState.value = next.state
    if (next.action !== undefined) action.value = next.action
    if (next.visible !== undefined) visible.value = next.visible
    if (next.retrigger !== undefined) retrigger.value = next.retrigger
  },
  { deep: true },
)

interface EquipmentCardEntry {
  name: string
  kind: string
  states: { face: string; color: string }[]
}

const equipmentItems = computed<EquipmentCardEntry[]>(() => {
  const raw = props.dashboard?.equipment?.items ?? {}
  const q = searchQuery.value.trim().toLowerCase()
  const out: EquipmentCardEntry[] = []
  for (const [name, def] of Object.entries(raw)) {
    const states = Object.entries(def.states ?? {}).map(([face, color]) => ({ face, color }))
    if (
      q &&
      !name.toLowerCase().includes(q) &&
      !states.some((s) => s.face.toLowerCase().includes(q))
    ) {
      continue
    }
    out.push({ name, kind: def.kind, states })
  }
  return out
})

const zones = computed<DashboardZone[]>(() => props.dashboard?.zones ?? [])

const filteredLyrics = computed(() => {
  const q = searchQuery.value.trim().toLowerCase()
  return props.lyrics
    .map((text, idx) => ({ lineNo: idx + 1, text }))
    .filter((entry) => !q || entry.text.toLowerCase().includes(q) || String(entry.lineNo) === q)
})

const hasAnyEquipment = computed(
  () => Object.keys(props.dashboard?.equipment?.items ?? {}).length > 0,
)

const filteredPatterns = computed<SavedPattern[]>(() => {
  const q = patternSearchQuery.value.trim().toLowerCase()
  return props.patterns.filter(
    (p) =>
      !q ||
      p.name.toLowerCase().includes(q) ||
      p.category.toLowerCase().includes(q),
  )
})

const isPatternLimitReached = computed(() => props.patterns.length >= props.maxPatterns)
const patternWriteDisabled = computed(
  () => props.readOnly || !props.canMutatePatterns || props.patternsLoading || props.patternsSaving,
)

function patternSeatCount(pattern: SavedPattern): number {
  const seats = new Set<string>([
    ...Object.keys(pattern.moves ?? {}),
    ...Object.keys(pattern.targets ?? {}),
  ])
  return seats.size
}

function patternColorDots(pattern: SavedPattern): string[] {
  const colors = new Set<string>()
  for (const hex of Object.values(pattern.targets ?? {})) {
    if (hex) colors.add(hex)
    if (colors.size >= 5) return [...colors]
  }
  for (const list of Object.values(pattern.moves ?? {})) {
    for (const m of list) {
      if (m.visible !== false && m.appearance) {
        colors.add(m.appearance)
        if (colors.size >= 5) return [...colors]
      }
    }
  }
  return [...colors]
}

function handleSavePattern(): void {
  if (patternWriteDisabled.value || !props.hasSelectedClip || isPatternLimitReached.value) return
  const name = newPatternName.value.trim()
  if (!name) return
  emit('save-pattern', name, newPatternCategory.value.trim())
  newPatternName.value = ''
  newPatternCategory.value = ''
}

function handleApplyPattern(pattern: SavedPattern, mode: 'replace' | 'merge'): void {
  if (props.readOnly || !props.hasSelectedClip) return
  emit('apply-pattern', pattern, mode)
}

function handleDeletePattern(patternId: string): void {
  if (patternWriteDisabled.value) return
  emit('delete-pattern', patternId)
}

function beginPatternRename(pattern: SavedPattern): void {
  renamingPatternId.value = pattern.id
  renamedPatternName.value = pattern.name
}

function handleRenamePattern(pattern: SavedPattern): void {
  const name = renamedPatternName.value.trim()
  if (patternWriteDisabled.value || !name || name === pattern.name) return
  emit('rename-pattern', pattern.id, name)
}

watch(() => props.patterns, (patterns) => {
  const editing = patterns.find(({ id }) => id === renamingPatternId.value)
  if (!editing || editing.name === renamedPatternName.value.trim()) renamingPatternId.value = ''
})

function currentPreset(): StudioMovePreset {
  return {
    hand: hand.value,
    item: selectedItem.value,
    state: selectedItem.value ? selectedState.value : '',
    action: action.value.trim() || 'ยก',
    visible: visible.value,
    retrigger: retrigger.value,
  }
}

function emitPreset(): void {
  emit('select-preset', currentPreset())
}

function chooseHand(nextHand: Hand): void {
  hand.value = nextHand
  emitPreset()
}

function chooseEquipmentState(itemName: string, stateName: string): void {
  selectedItem.value = itemName
  selectedState.value = stateName
  visible.value = true
  emitPreset()
}

function applyEquipmentState(itemName: string, stateName: string): void {
  chooseEquipmentState(itemName, stateName)
  if (props.readOnly || props.selectedSeatCount === 0 || !props.hasSelectedClip) return
  const preset = currentPreset()
  emit('apply-preset-move', {
    action: preset.action,
    hand: preset.hand,
    item: preset.item,
    state: preset.state,
    appearance: '',
    visible: preset.visible,
    retrigger: preset.retrigger,
  })
}

function chooseActionChip(nextAction: string): void {
  action.value = nextAction
  if (nextAction === 'เก็บ' || nextAction === 'ลง') {
    visible.value = false
  } else {
    visible.value = true
  }
  emitPreset()
}

function toggleRetrigger(ev: Event): void {
  const target = ev.target as HTMLInputElement
  retrigger.value = target.checked
  emitPreset()
}

function applyCurrentPresetNow(): void {
  if (props.readOnly || props.selectedSeatCount === 0 || !props.hasSelectedClip) return
  const preset = currentPreset()
  emit('apply-preset-move', {
    action: preset.action,
    hand: preset.hand,
    item: preset.item,
    state: preset.state,
    appearance: '',
    visible: preset.visible,
    retrigger: preset.retrigger,
  })
}

function handleZoneClick(zone: DashboardZone): void {
  const seatKeys = zone.cells.map((c) => `${c.row},${c.col}`)
  emit('select-zone-seats', seatKeys, zone.id)
}

function handleBindLyric(lineNo: number, text: string): void {
  if (props.readOnly || !props.hasSelectedClip) return
  emit('bind-lyric-to-clip', lineNo, text)
}

function handleAddLyricBlock(lineNo: number, text: string): void {
  if (props.readOnly) return
  emit('add-lyric-block', lineNo, text)
}

function openPatternsTab(prefillName = ''): void {
  activeTab.value = 'patterns'
  if (prefillName.trim() && !newPatternName.value.trim()) {
    newPatternName.value = prefillName.trim()
  }
}

defineExpose({ openPatternsTab })
</script>

<template>
  <aside class="sab-root" aria-label="คลังเครื่องมือ Studio">
    <header class="sab-head">
      <div class="sab-head-title">
        <span class="sab-title">คลังเครื่องมือ</span>
        <span v-if="selectedSeatCount > 0" class="sab-seat-pill st-mono">
          {{ selectedSeatCount }} ที่นั่ง
        </span>
      </div>
      <button
        v-if="collapsible"
        type="button"
        class="st-btn st-btn--ghost st-btn--sm"
        title="พับแผงซ้าย ([)"
        aria-label="พับแผงคลังเครื่องมือ"
        @click="emit('collapse')"
      >
        ⟨
      </button>
    </header>

    <nav class="sab-tabs st-tabs" role="tablist" aria-label="หมวดคลังเครื่องมือ">
      <button
        type="button"
        role="tab"
        class="st-tab"
        :class="{ 'st-tab--active': activeTab === 'equipment' }"
        :aria-selected="activeTab === 'equipment'"
        data-testid="asset-tab-equipment"
        @click="activeTab = 'equipment'"
      >
        อุปกรณ์/สี
      </button>
      <button
        type="button"
        role="tab"
        class="st-tab"
        :class="{ 'st-tab--active': activeTab === 'patterns' }"
        :aria-selected="activeTab === 'patterns'"
        data-testid="asset-tab-patterns"
        @click="activeTab = 'patterns'"
      >
        แพทเทิร์น ({{ patterns.length }})
      </button>
      <button
        type="button"
        role="tab"
        class="st-tab"
        :class="{ 'st-tab--active': activeTab === 'zones' }"
        :aria-selected="activeTab === 'zones'"
        data-testid="asset-tab-zones"
        @click="activeTab = 'zones'"
      >
        โซน & ท่า
      </button>
      <button
        type="button"
        role="tab"
        class="st-tab"
        :class="{ 'st-tab--active': activeTab === 'lyrics' }"
        :aria-selected="activeTab === 'lyrics'"
        data-testid="asset-tab-lyrics"
        @click="activeTab = 'lyrics'"
      >
        เนื้อร้อง ({{ lyrics.length }})
      </button>
    </nav>

    <div class="sab-body">
      <!-- ── แท็บ 1: อุปกรณ์ / สี ── -->
      <section v-if="activeTab === 'equipment'" class="sab-section">
        <div class="sab-block">
          <span class="st-label">เลือกมือที่ใช้</span>
          <div class="sab-hand-group" role="group" aria-label="เลือกมือ">
            <button
              v-for="h in HANDS"
              :key="h"
              type="button"
              class="sab-chip"
              :class="{ 'sab-chip--active': hand === h }"
              :data-testid="`asset-hand-${h}`"
              @click="chooseHand(h)"
            >
              {{ h }}
            </button>
          </div>
        </div>

        <input
          v-if="hasAnyEquipment"
          v-model="searchQuery"
          type="search"
          class="st-field sab-search"
          placeholder="ค้นหาชื่ออุปกรณ์หรือสี..."
          aria-label="ค้นหาอุปกรณ์"
        />

        <div v-if="equipmentItems.length > 0" class="sab-list">
          <div v-for="eq in equipmentItems" :key="eq.name" class="sab-eq-card">
            <div class="sab-eq-head">
              <strong class="sab-eq-name">{{ eq.name }}</strong>
              <span class="sab-eq-kind">{{ eq.kind }}</span>
            </div>
            <div class="sab-state-list">
              <div
                v-for="st in eq.states"
                :key="`${eq.name}:${st.face}`"
                class="sab-state-row"
                :class="{
                  'sab-state-row--active': selectedItem === eq.name && selectedState === st.face,
                }"
              >
                <button
                  type="button"
                  class="sab-state-pick"
                  :data-testid="`asset-eq-${eq.name}-${st.face}`"
                  @click="chooseEquipmentState(eq.name, st.face)"
                >
                  <span class="sab-swatch" :style="swatch(st.color)" />
                  <span class="sab-state-label">{{ st.face }}</span>
                  <span class="sab-state-hex st-mono">{{ st.color }}</span>
                </button>
                <button
                  type="button"
                  class="st-btn st-btn--outline st-btn--sm sab-apply-btn"
                  :disabled="readOnly || selectedSeatCount === 0 || !hasSelectedClip"
                  title="ใส่ท่าให้ที่นั่งที่เลือกทันที"
                  :data-testid="`asset-apply-${eq.name}-${st.face}`"
                  @click="applyEquipmentState(eq.name, st.face)"
                >
                  ใส่ท่า
                </button>
              </div>
            </div>
          </div>
        </div>

        <div v-else-if="!hasAnyEquipment" class="sab-empty">
          <p class="sab-empty-title">ยังไม่มีอุปกรณ์ในคลังของผังนี้</p>
          <p class="sab-empty-sub">เพิ่มอุปกรณ์ได้ที่แท็บคลังอุปกรณ์ & จัดของ</p>
        </div>

        <div v-else class="sab-empty">
          <p class="sab-empty-title">ไม่พบอุปกรณ์ที่ตรงกับ "{{ searchQuery }}"</p>
        </div>
      </section>

      <!-- ── แท็บ 2: แพทเทิร์น (Copy-on-Apply) ── -->
      <section v-else-if="activeTab === 'patterns'" class="sab-section" data-testid="asset-patterns-section">
        <div class="sab-pat-form">
          <div class="sab-eq-head">
            <span class="st-label">บันทึกคิวปัจจุบันเป็นแพทเทิร์น</span>
            <span class="sab-eq-kind st-mono" data-testid="patterns-count-badge">
              {{ patterns.length }} / {{ maxPatterns }}
            </span>
          </div>
          <input
            v-model="newPatternName"
            type="text"
            maxlength="120"
            class="st-field sab-search"
            placeholder="ชื่อแพทเทิร์น (เช่น เปิดธงแดง)..."
            :disabled="patternWriteDisabled || isPatternLimitReached"
            data-testid="pattern-name-input"
          />
          <input
            v-model="newPatternCategory"
            type="text"
            maxlength="80"
            class="st-field sab-search"
            placeholder="หมวดหมู่ (ไม่บังคับ)"
            :disabled="patternWriteDisabled || isPatternLimitReached"
            data-testid="pattern-category-input"
          />
          <StageButton
            size="sm"
            :disabled="
              patternWriteDisabled ||
              !hasSelectedClip ||
              isPatternLimitReached ||
              !newPatternName.trim()
            "
            data-testid="pattern-save-btn"
            @click="handleSavePattern"
          >
            {{ patternsSaving ? 'กำลังบันทึก...' : '+ บันทึกเป็นแพทเทิร์น' }}
          </StageButton>
          <p v-if="isPatternLimitReached" class="sab-pat-limit">
            คลังแพทเทิร์นครบเพดาน {{ maxPatterns }} รายการต่อผังแล้ว
          </p>
        </div>

        <div v-if="patternsError" class="sab-pat-err" role="alert" data-testid="patterns-error">
          <span>{{ patternsError }}</span>
          <button
            type="button"
            class="st-btn st-btn--outline st-btn--sm"
            :disabled="patternsSaving"
            data-testid="patterns-reload-btn"
            @click="emit('reload-patterns')"
          >
            ลองโหลดใหม่
          </button>
        </div>

        <input
          v-if="patterns.length > 0"
          v-model="patternSearchQuery"
          type="search"
          class="st-field sab-search"
          placeholder="ค้นหาชื่อหรือหมวดแพทเทิร์น..."
          aria-label="ค้นหาแพทเทิร์น"
          data-testid="pattern-search-input"
        />

        <div v-if="patternsLoading && patterns.length === 0" class="sab-empty" data-testid="patterns-loading">
          <p class="sab-empty-title">กำลังโหลดคลังแพทเทิร์น...</p>
        </div>

        <div
          v-else-if="!patternsLoading && !patternsError && patterns.length === 0"
          class="sab-empty"
          data-testid="patterns-empty"
        >
          <p class="sab-empty-title">ยังไม่มีแพทเทิร์นในผังนี้</p>
          <p class="sab-empty-sub">
            บันทึกคิวที่ใช้บ่อยไว้ด้านบน แล้วกดวางแบบ Copy-on-Apply ลงคิวใดก็ได้
          </p>
        </div>

        <div v-else-if="filteredPatterns.length > 0" class="sab-list">
          <div
            v-for="pat in filteredPatterns"
            :key="pat.id"
            class="sab-eq-card"
            :data-testid="`pattern-card-${pat.id}`"
          >
            <div class="sab-eq-head">
              <strong class="sab-eq-name">{{ pat.name }}</strong>
              <span v-if="pat.category" class="sab-pat-cat">{{ pat.category }}</span>
            </div>
            <div class="sab-pat-meta">
              <div class="sab-pat-dots">
                <span
                  v-for="(hex, idx) in patternColorDots(pat)"
                  :key="`${pat.id}-dot-${idx}`"
                  class="sab-swatch"
                  :style="swatch(hex)"
                />
              </div>
              <span class="sab-eq-kind st-mono">{{ patternSeatCount(pat) }} ที่นั่ง</span>
            </div>
            <div class="sab-lyric-actions">
              <button
                type="button"
                class="st-btn st-btn--outline st-btn--sm"
                :disabled="readOnly || !hasSelectedClip"
                :data-testid="`pattern-apply-replace-${pat.id}`"
                @click="handleApplyPattern(pat, 'replace')"
              >
                ใช้แทนคิวนี้
              </button>
              <button
                type="button"
                class="st-btn st-btn--ghost st-btn--sm"
                :disabled="readOnly || !hasSelectedClip"
                :data-testid="`pattern-apply-merge-${pat.id}`"
                @click="handleApplyPattern(pat, 'merge')"
              >
                แปะทับ
              </button>
              <button
                type="button"
                class="st-btn st-btn--ghost st-btn--sm"
                :disabled="patternWriteDisabled"
                :data-testid="`pattern-rename-${pat.id}`"
                @click="beginPatternRename(pat)"
              >
                แก้ชื่อ
              </button>
              <button
                type="button"
                class="st-btn st-btn--ghost st-btn--sm sab-pat-del"
                :disabled="patternWriteDisabled"
                :data-testid="`pattern-delete-${pat.id}`"
                @click="handleDeletePattern(pat.id)"
              >
                ลบ
              </button>
            </div>
            <form v-if="renamingPatternId === pat.id" class="sab-pat-form" @submit.prevent="handleRenamePattern(pat)">
              <input
                v-model="renamedPatternName"
                type="text"
                maxlength="120"
                aria-label="ชื่อใหม่ของแพทเทิร์น"
                class="st-field"
                :disabled="patternWriteDisabled"
                :data-testid="`pattern-rename-input-${pat.id}`"
              />
              <div class="sab-lyric-actions">
                <StageButton
                  type="submit"
                  size="sm"
                  :disabled="patternWriteDisabled || !renamedPatternName.trim() || renamedPatternName.trim() === pat.name"
                  :data-testid="`pattern-rename-save-${pat.id}`"
                >
                  บันทึกชื่อ
                </StageButton>
                <StageButton size="sm" variant="ghost" @click="renamingPatternId = ''">ยกเลิก</StageButton>
              </div>
            </form>
          </div>
        </div>

        <div v-else-if="patterns.length > 0" class="sab-empty">
          <p class="sab-empty-title">ไม่พบแพทเทิร์นที่ตรงกับ "{{ patternSearchQuery }}"</p>
        </div>
      </section>

      <!-- ── แท็บ 2: โซน & ท่า ── -->
      <section v-else-if="activeTab === 'zones'" class="sab-section">
        <div class="sab-block">
          <span class="st-label">เลือกที่นั่งทั้งโซนบนผัง</span>
          <div v-if="zones.length > 0" class="sab-zone-list">
            <button
              v-for="z in zones"
              :key="z.id"
              type="button"
              class="sab-zone-chip"
              :data-testid="`asset-zone-${z.id}`"
              @click="handleZoneClick(z)"
            >
              <span
                class="sab-zone-dot"
                :style="{ backgroundColor: z.color_hex || 'var(--st-info)' }"
              />
              <span class="sab-zone-name">{{ z.name }}</span>
              <span class="sab-zone-count st-mono">{{ z.cells.length }}</span>
            </button>
          </div>
          <p v-else class="sab-hint">
            ยังไม่มีโซนในผังนี้ — สามารถตั้งโซนได้ที่แท็บภาพรวมแสตน
          </p>
        </div>

        <hr class="st-divider" />

        <div class="sab-block">
          <span class="st-label">คำสั่งท่าที่ใช้บ่อย</span>
          <div class="sab-action-grid">
            <button
              v-for="act in COMMON_ACTIONS"
              :key="act"
              type="button"
              class="sab-chip"
              :class="{ 'sab-chip--active': action === act }"
              :data-testid="`asset-action-${act}`"
              @click="chooseActionChip(act)"
            >
              {{ act }}
            </button>
          </div>
        </div>

        <label class="sab-check">
          <input
            type="checkbox"
            :checked="retrigger"
            :disabled="readOnly"
            data-testid="asset-retrigger-toggle"
            @change="toggleRetrigger"
          />
          <span>สั่งทำท่าซ้ำแม้ถือสีเดิมค้างอยู่</span>
        </label>

        <div class="sab-quick-apply">
          <div class="sab-preset-summary">
            <span>ค่าพร้อมใช้:</span>
            <strong>
              {{ action }} · มือ{{ hand }}
              <template v-if="selectedItem">· {{ selectedItem }} ({{ selectedState || '-' }})</template>
            </strong>
          </div>
          <StageButton
            size="sm"
            :disabled="readOnly || selectedSeatCount === 0 || !hasSelectedClip"
            data-testid="asset-apply-current-preset"
            @click="applyCurrentPresetNow"
          >
            ใส่ท่าให้ที่นั่งที่เลือก ({{ selectedSeatCount }})
          </StageButton>
        </div>
      </section>

      <!-- ── แท็บ 3: เนื้อร้อง ── -->
      <section v-else class="sab-section">
        <input
          v-if="lyrics.length > 0"
          v-model="searchQuery"
          type="search"
          class="st-field sab-search"
          placeholder="ค้นหาบรรทัดเนื้อร้อง..."
          aria-label="ค้นหาเนื้อร้อง"
        />

        <div v-if="filteredLyrics.length > 0" class="sab-lyric-list">
          <div
            v-for="entry in filteredLyrics"
            :key="entry.lineNo"
            class="sab-lyric-row"
            :data-testid="`asset-lyric-${entry.lineNo}`"
          >
            <div class="sab-lyric-main">
              <span class="sab-lyric-num st-mono">{{ entry.lineNo }}</span>
              <span class="sab-lyric-text">{{ entry.text }}</span>
            </div>
            <div class="sab-lyric-actions">
              <button
                type="button"
                class="st-btn st-btn--ghost st-btn--sm"
                :disabled="readOnly || !hasSelectedClip"
                :data-testid="`asset-lyric-bind-${entry.lineNo}`"
                @click="handleBindLyric(entry.lineNo, entry.text)"
              >
                ใช้เป็นสัญญาณของคิวที่เลือก
              </button>
              <button
                type="button"
                class="st-btn st-btn--outline st-btn--sm"
                :disabled="readOnly"
                :data-testid="`asset-lyric-add-${entry.lineNo}`"
                @click="handleAddLyricBlock(entry.lineNo, entry.text)"
              >
                + วางบล็อกคำร้องที่จังหวะปัจจุบัน
              </button>
            </div>
          </div>
        </div>

        <div v-else-if="lyrics.length === 0" class="sab-empty">
          <p class="sab-empty-title">เพลงนี้ยังไม่มีเนื้อร้อง</p>
          <p class="sab-empty-sub">เพิ่มเนื้อร้องได้ที่หน้าใบเพลง (ตั้งค่าจังหวะและเนื้อร้อง)</p>
        </div>

        <div v-else class="sab-empty">
          <p class="sab-empty-title">ไม่พบบรรทัดเนื้อร้องที่ตรงกับคำค้น</p>
        </div>
      </section>
    </div>
  </aside>
</template>

<style scoped>
.sab-root {
  display: flex;
  flex-direction: column;
  height: 100%;
  min-height: 0;
  background: var(--st-panel);
  border-right: 1px solid var(--st-line);
  color: var(--st-text);
}

.sab-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  padding: 8px 10px;
  border-bottom: 1px solid var(--st-line);
}

.sab-head-title {
  display: flex;
  align-items: center;
  gap: 6px;
  min-width: 0;
}

.sab-title {
  font-size: 13px;
  font-weight: 600;
  color: var(--st-text);
}

.sab-seat-pill {
  border-radius: var(--st-r-tag);
  background: color-mix(in srgb, var(--st-accent) 22%, transparent);
  color: var(--st-white);
  padding: 2px 6px;
  font-size: 11px;
}

.sab-tabs {
  padding: 6px 8px;
  border-bottom: 1px solid var(--st-line);
  background: var(--st-panel-2);
}

.sab-body {
  flex: 1;
  min-height: 0;
  overflow-y: auto;
  padding: 10px;
}

.sab-section {
  display: flex;
  flex-direction: column;
  gap: 10px;
}

.sab-block {
  display: flex;
  flex-direction: column;
  gap: 6px;
}

.sab-search {
  font-size: 12px;
  padding: 6px 8px;
}

.sab-hand-group,
.sab-action-grid {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
}

.sab-chip {
  border: 1px solid var(--st-line-strong);
  border-radius: var(--st-r-ctl);
  padding: 5px 10px;
  font-size: 12px;
  color: var(--st-text-2);
  background: var(--st-panel-2);
  transition: background var(--st-fast) var(--st-ease),
    border-color var(--st-fast) var(--st-ease),
    color var(--st-fast) var(--st-ease);
}

.sab-chip:hover {
  background: var(--st-hover);
  color: var(--st-text);
}

.sab-chip--active {
  border-color: var(--st-accent);
  background: color-mix(in srgb, var(--st-accent) 22%, transparent);
  color: var(--st-white);
  font-weight: 600;
}

.sab-list {
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.sab-eq-card {
  border: 1px solid var(--st-line);
  border-radius: var(--st-r-ctl);
  background: var(--st-panel-2);
  padding: 8px;
  display: flex;
  flex-direction: column;
  gap: 6px;
}

.sab-eq-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 6px;
}

.sab-eq-name {
  font-size: 13px;
  color: var(--st-text);
}

.sab-eq-kind {
  font-size: 11px;
  color: var(--st-text-3);
}

.sab-state-list {
  display: flex;
  flex-direction: column;
  gap: 4px;
}

.sab-state-row {
  display: flex;
  align-items: center;
  gap: 6px;
  border: 1px solid transparent;
  border-radius: var(--st-r-tag);
  padding: 3px 4px;
}

.sab-state-row--active {
  border-color: var(--st-accent);
  background: color-mix(in srgb, var(--st-accent) 16%, transparent);
}

.sab-state-pick {
  flex: 1;
  min-width: 0;
  display: flex;
  align-items: center;
  gap: 6px;
  text-align: left;
  padding: 2px;
}

.sab-swatch {
  width: 14px;
  height: 14px;
  border-radius: 3px;
  border: 1px solid var(--st-line-strong);
  flex-shrink: 0;
}

.sab-state-label {
  font-size: 12px;
  color: var(--st-text);
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.sab-state-hex {
  margin-left: auto;
  font-size: 10px;
  color: var(--st-text-3);
}

.sab-apply-btn {
  min-height: 24px;
  padding: 2px 8px;
  font-size: 11px;
  flex-shrink: 0;
}

.sab-zone-list {
  display: flex;
  flex-direction: column;
  gap: 6px;
}

.sab-zone-chip {
  display: flex;
  align-items: center;
  gap: 8px;
  width: 100%;
  border: 1px solid var(--st-line);
  border-radius: var(--st-r-ctl);
  background: var(--st-panel-2);
  padding: 7px 10px;
  font-size: 12px;
  color: var(--st-text);
  text-align: left;
}

.sab-zone-chip:hover {
  border-color: var(--st-line-strong);
  background: var(--st-hover);
}

.sab-zone-dot {
  width: 10px;
  height: 10px;
  border-radius: 999px;
  flex-shrink: 0;
}

.sab-zone-name {
  flex: 1;
  min-width: 0;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.sab-zone-count {
  font-size: 11px;
  color: var(--st-text-3);
}

.sab-check {
  display: flex;
  align-items: center;
  gap: 8px;
  font-size: 12px;
  color: var(--st-text-2);
  cursor: pointer;
}

.sab-quick-apply {
  display: flex;
  flex-direction: column;
  gap: 8px;
  border: 1px solid var(--st-line);
  border-radius: var(--st-r-ctl);
  background: var(--st-panel-2);
  padding: 8px;
}

.sab-preset-summary {
  display: flex;
  flex-direction: column;
  gap: 2px;
  font-size: 12px;
  color: var(--st-text-2);
}

.sab-preset-summary strong {
  color: var(--st-text);
}

.sab-lyric-list {
  display: flex;
  flex-direction: column;
  gap: 6px;
}

.sab-lyric-row {
  border: 1px solid var(--st-line);
  border-radius: var(--st-r-ctl);
  background: var(--st-panel-2);
  padding: 8px;
  display: flex;
  flex-direction: column;
  gap: 6px;
}

.sab-lyric-main {
  display: flex;
  align-items: baseline;
  gap: 6px;
}

.sab-lyric-num {
  font-size: 11px;
  color: var(--st-text-3);
  flex-shrink: 0;
}

.sab-lyric-text {
  font-size: 12px;
  color: var(--st-text);
  line-height: 1.4;
}

.sab-lyric-actions {
  display: flex;
  flex-wrap: wrap;
  gap: 4px;
}

.sab-empty {
  padding: 18px 8px;
  text-align: center;
  color: var(--st-text-2);
}

.sab-empty-title {
  font-size: 13px;
  font-weight: 600;
  color: var(--st-text);
}

.sab-empty-sub,
.sab-hint {
  margin-top: 4px;
  font-size: 12px;
  color: var(--st-text-3);
  line-height: 1.45;
}

.sab-pat-form {
  display: flex;
  flex-direction: column;
  gap: 6px;
  border: 1px solid var(--st-line);
  border-radius: var(--st-r-ctl);
  background: var(--st-panel-2);
  padding: 8px;
}

.sab-pat-limit {
  font-size: 11px;
  color: var(--st-warn);
}

.sab-pat-err {
  display: flex;
  flex-direction: column;
  gap: 6px;
  border: 1px solid var(--st-danger);
  border-radius: var(--st-r-ctl);
  background: color-mix(in srgb, var(--st-danger) 12%, transparent);
  padding: 8px;
  font-size: 12px;
  color: var(--st-danger);
}

.sab-pat-cat {
  font-size: 10px;
  color: var(--st-text-2);
  border: 1px solid var(--st-line-strong);
  border-radius: var(--st-r-tag);
  padding: 1px 5px;
}

.sab-pat-meta {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 6px;
}

.sab-pat-dots {
  display: flex;
  align-items: center;
  gap: 3px;
}

.sab-pat-del {
  margin-left: auto;
  color: var(--st-danger);
}
</style>
