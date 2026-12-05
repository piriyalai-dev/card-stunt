<script setup lang="ts">
import { computed, onBeforeUnmount, ref, watch } from 'vue'
import RehearsalSeatGrid from '@/components/stand/RehearsalSeatGrid.vue'
import StageButton from '@/components/stand/StageButton.vue'
import StagePanel from '@/components/stand/StagePanel.vue'
import type { TimelineUpgradeBlocker } from '@/lib/stand/timelineCompiler'
import {
  blankCue,
  blankSheet,
  describe,
  extractIssueSeats,
  fetchSong,
  label,
  publishSong,
  saveSong,
  type Cue,
  type Dashboard,
  type Hand,
  type Move,
  type Sheet,
} from '@/services/stand/rehearsal'
import type { StandLayout } from '@/types/stand'

const props = defineProps<{
  open: boolean
  layout: StandLayout
  dashboard: Dashboard
  songId: number
  canEdit: boolean
}>()

const emit = defineEmits<{
  (e: 'close'): void
  (e: 'saved', songId: number): void
  (e: 'published', songId: number): void
}>()

const currentSongId = ref(0)
const songVersion = ref(0)
const creationKey = ref(crypto.randomUUID())
const sheet = ref<Sheet>(blankSheet())
const cueIndex = ref(0)
const frames = ref<Record<string, string>[]>([])
const issues = ref<string[]>([])
const isTimelinePersisted = ref(false)
const upgradeBlocker = ref<TimelineUpgradeBlocker | null>(null)

const loading = ref(false)
const busy = ref(false)
const statusMsg = ref('')
const errorMsg = ref('')
const dirty = ref(false)
const confirmClose = ref(false)

// Undo/Redo stack (40 snapshots)
const history = ref<string[]>([])
const redoStack = ref<string[]>([])

const selected = ref<string[]>([])
const reverse = ref(false)
const colorLayer = ref<'resolved' | 'target'>('resolved')

// Move editor controls
const hand = ref<Hand>('ซ้าย')
const item = ref('')
const state = ref('')
const action = ref('ยก')
const appearance = ref('')
const visible = ref(true)
const targetColor = ref('#00ff00')
const ambiguousSeats = ref<{ seat: string; options: Move[] }[]>([])

const hands: Hand[] = ['ซ้าย', 'ขวา', 'สองมือ']
const cue = computed<Cue | undefined>(() => sheet.value.cues[cueIndex.value])
const issueSeatsForCue = computed(() => extractIssueSeats(issues.value, cueIndex.value + 1))

const gridColors = computed<Record<string, string>>(() => {
  if (!cue.value) return {}
  if (colorLayer.value === 'target') return cue.value.targets
  return { ...cue.value.targets, ...frames.value[cueIndex.value] }
})

const itemNames = computed(() => Object.keys(props.dashboard.equipment.items))
const itemStates = computed(() =>
  Object.keys(props.dashboard.equipment.items[item.value]?.states ?? {}),
)

const writeDisabled = computed(
  () => !props.canEdit || isTimelinePersisted.value || busy.value || loading.value,
)

watch(item, () => {
  state.value = itemStates.value[0] || ''
})

function pushUndo() {
  history.value.push(JSON.stringify(sheet.value))
  if (history.value.length > 40) history.value.shift()
  redoStack.value = []
  dirty.value = true
}

function undo() {
  const prev = history.value.pop()
  if (!prev) return
  redoStack.value.push(JSON.stringify(sheet.value))
  sheet.value = JSON.parse(prev) as Sheet
  cueIndex.value = Math.min(cueIndex.value, Math.max(0, sheet.value.cues.length - 1))
  dirty.value = true
}

function redo() {
  const next = redoStack.value.pop()
  if (!next) return
  history.value.push(JSON.stringify(sheet.value))
  sheet.value = JSON.parse(next) as Sheet
  cueIndex.value = Math.min(cueIndex.value, Math.max(0, sheet.value.cues.length - 1))
  dirty.value = true
}

function resetDraft() {
  creationKey.value = crypto.randomUUID()
  currentSongId.value = 0
  songVersion.value = 0
  sheet.value = blankSheet()
  cueIndex.value = 0
  frames.value = []
  issues.value = []
  isTimelinePersisted.value = false
  upgradeBlocker.value = null
  history.value = []
  redoStack.value = []
  selected.value = []
  ambiguousSeats.value = []
  statusMsg.value = ''
  errorMsg.value = ''
  dirty.value = false
  confirmClose.value = false
}

async function loadDrawerSong(id: number) {
  resetDraft()
  if (!id) return
  loading.value = true
  try {
    const r = await fetchSong(props.layout.id, id)
    currentSongId.value = id
    songVersion.value = r.version
    sheet.value = r.sheet
    cueIndex.value = 0
    frames.value = r.frames
    issues.value = r.issues
    isTimelinePersisted.value = Boolean(r.is_timeline_persisted)
    upgradeBlocker.value = r.timeline_upgrade_blocker ?? null
  } catch (err) {
    errorMsg.value = err instanceof Error ? err.message : 'ไม่สามารถโหลดใบเพลงได้'
  } finally {
    loading.value = false
  }
}

watch(
  () => [props.open, props.songId] as const,
  ([isOpen, id]) => {
    if (isOpen) {
      void loadDrawerSong(id)
    }
  },
  { immediate: true },
)

function requestClose() {
  if (dirty.value && !confirmClose.value) {
    confirmClose.value = true
    return
  }
  confirmClose.value = false
  emit('close')
}

function onKeyDown(e: KeyboardEvent) {
  if (props.open && e.key === 'Escape') {
    e.preventDefault()
    requestClose()
  }
}

if (typeof window !== 'undefined') {
  window.addEventListener('keydown', onKeyDown)
}
onBeforeUnmount(() => {
  if (typeof window !== 'undefined') {
    window.removeEventListener('keydown', onKeyDown)
  }
})

async function runDrawerAction(fn: () => Promise<void>) {
  if (busy.value) return
  busy.value = true
  errorMsg.value = ''
  statusMsg.value = ''
  try {
    await fn()
  } catch (err) {
    errorMsg.value = err instanceof Error ? err.message : 'เกิดข้อผิดพลาด'
  } finally {
    busy.value = false
  }
}

async function saveDraftInternal(): Promise<number> {
  if (isTimelinePersisted.value) {
    throw new Error('เพลงนี้อัปเกรดเป็น Studio v1 แล้ว กรุณาแก้ไขใน Studio (Phase 3)')
  }
  const r = await saveSong(props.layout.id, currentSongId.value, {
    sheet: sheet.value,
    version: songVersion.value,
    creation_key: creationKey.value,
  })
  currentSongId.value = r.id
  songVersion.value = r.version
  issues.value = r.issues
  frames.value = r.frames
  dirty.value = false
  confirmClose.value = false
  emit('saved', r.id)
  statusMsg.value = r.issues.length
    ? `บันทึกร่างแล้ว (ยังต้องตรวจ ${r.issues.length} จุดก่อนเผยแพร่)`
    : 'บันทึกใบเพลงแล้ว พร้อมเผยแพร่'
  return r.id
}

async function handleSave() {
  await runDrawerAction(async () => {
    await saveDraftInternal()
  })
}

async function handlePublish() {
  await runDrawerAction(async () => {
    const savedId = await saveDraftInternal()
    await publishSong(props.layout.id, savedId, songVersion.value)
    emit('published', savedId)
    statusMsg.value = 'เผยแพร่แล้ว'
  })
}

function addCue(lineNo: number | null = null) {
  pushUndo()
  const c = blankCue()
  c.line = lineNo
  if (lineNo && sheet.value.lyrics[lineNo - 1]) {
    c.kind = 'คำร้อง'
    c.signal = sheet.value.lyrics[lineNo - 1]!.slice(0, 40)
  }
  sheet.value.cues.push(c)
  cueIndex.value = sheet.value.cues.length - 1
}

function duplicateCue() {
  if (!cue.value) return
  pushUndo()
  const copy: Cue = JSON.parse(JSON.stringify(cue.value))
  sheet.value.cues.splice(cueIndex.value + 1, 0, copy)
  cueIndex.value += 1
}

function moveCue(offset: number) {
  const next = cueIndex.value + offset
  if (next < 0 || next >= sheet.value.cues.length) return
  pushUndo()
  const [c] = sheet.value.cues.splice(cueIndex.value, 1)
  sheet.value.cues.splice(next, 0, c!)
  cueIndex.value = next
}

function removeCue() {
  if (!cue.value) return
  pushUndo()
  sheet.value.cues.splice(cueIndex.value, 1)
  cueIndex.value = Math.max(0, cueIndex.value - 1)
}

function applyMove() {
  if (!cue.value || !selected.value.length || !action.value.trim()) {
    errorMsg.value = 'กรุณาเลือกคิว ที่นั่ง และระบุคำสั่งท่า'
    return
  }
  if (item.value && !state.value) {
    errorMsg.value = 'กรุณาเลือกหน้า/สถานะของอุปกรณ์'
    return
  }
  errorMsg.value = ''
  pushUndo()
  for (const k of selected.value) {
    const moves = cue.value.moves[k] || []
    cue.value.moves[k] = [
      ...moves.filter(
        (m) => hand.value !== 'สองมือ' && m.hand !== 'สองมือ' && m.hand !== hand.value,
      ),
      {
        action: action.value.trim(),
        hand: hand.value,
        item: item.value,
        state: item.value ? state.value : '',
        appearance: item.value ? '' : appearance.value.trim(),
        visible: visible.value,
      },
    ]
  }
  statusMsg.value = `ใส่ท่าให้ ${selected.value.length} ที่นั่งแล้ว`
}

function clearMovesOnSelected() {
  if (!cue.value || !selected.value.length) return
  pushUndo()
  for (const k of selected.value) {
    delete cue.value.moves[k]
  }
  statusMsg.value = `ตั้ง ${selected.value.length} ที่นั่งเป็นค้างท่าเดิมแล้ว`
}

function paintTargetColor() {
  if (!cue.value || !selected.value.length) return
  pushUndo()
  for (const k of selected.value) {
    cue.value.targets[k] = targetColor.value
  }
  colorLayer.value = 'target'
}

function clearTargetColor() {
  if (!cue.value || !selected.value.length) return
  pushUndo()
  for (const k of selected.value) {
    delete cue.value.targets[k]
  }
}

function matchTargets() {
  if (!cue.value) return
  const targets = selected.value.length ? selected.value : Object.keys(cue.value.targets)
  if (!targets.length) {
    statusMsg.value = 'ยังไม่มีสีเป้าหมายในคิวนี้'
    return
  }
  pushUndo()
  let autoMatched = 0
  let impossible = 0
  const amb: { seat: string; options: Move[] }[] = []

  for (const k of targets) {
    const target = cue.value.targets[k]
    if (!target) continue
    const options: Move[] = []
    for (const holding of props.dashboard.equipment.seats[k] || []) {
      const def = props.dashboard.equipment.items[holding.item]
      if (!def) continue
      for (const [face, col] of Object.entries(def.states)) {
        if (col === target) {
          options.push({
            hand: holding.hand,
            item: holding.item,
            state: face,
            action: 'แสดง',
            visible: true,
          })
        }
      }
    }
    if (options.length === 1) {
      cue.value.moves[k] = [options[0]!]
      autoMatched += 1
    } else if (options.length > 1) {
      amb.push({ seat: k, options })
    } else {
      impossible += 1
    }
  }
  ambiguousSeats.value = amb
  const parts: string[] = []
  if (autoMatched) parts.push(`จับคู่อัตโนมัติ ${autoMatched} ที่นั่ง`)
  if (amb.length) parts.push(`มีหลายวิธีเลือกได้อีก ${amb.length} ที่นั่ง`)
  if (impossible) parts.push(`ทำไม่ได้ด้วยอุปกรณ์ที่มี ${impossible} ที่นั่ง`)
  statusMsg.value = parts.join(' · ') || 'ไม่พบที่นั่งที่มีสีเป้าหมาย'
}

function pickAmbiguousOption(seatKey: string, opt: Move) {
  if (!cue.value) return
  pushUndo()
  cue.value.moves[seatKey] = [opt]
  ambiguousSeats.value = ambiguousSeats.value.filter((a) => a.seat !== seatKey)
}

function jumpToIssue(text: string) {
  const mCue = text.match(/^คิว (\d+)/)
  if (mCue) {
    const idx = Number(mCue[1]) - 1
    if (idx >= 0 && idx < sheet.value.cues.length) cueIndex.value = idx
  }
  const mSeat = text.match(/ที่นั่ง (\d+,\d+)/)
  if (mSeat) {
    selected.value = [mSeat[1]!]
  }
}

function seatMovesText(c: Cue, k: string): string {
  return c.moves[k]?.map(describe).join(' / ') || 'ค้างท่าเดิม'
}
</script>

<template>
  <div v-if="open" class="lcd-backdrop" role="dialog" aria-modal="true" aria-label="ตัวแก้คิว Legacy">
    <div class="lcd-drawer">
      <header class="lcd-head">
        <div>
          <h2 class="lcd-title">
            {{ currentSongId ? `แก้คิว (Legacy): ${sheet.title || 'ใบเพลง'}` : 'สร้างเพลงใหม่ (Legacy)' }}
          </h2>
          <p class="lcd-sub">ตัวแก้คิวรุ่นเดิม (Continuity Bridge) สำหรับเพลงที่ยังไม่แปลงเป็น Studio v1</p>
        </div>
        <div class="lcd-head-actions">
          <StageButton variant="ghost" size="sm" :disabled="!history.length || writeDisabled" @click="undo">
            ↩ ย้อนกลับ
          </StageButton>
          <StageButton variant="ghost" size="sm" :disabled="!redoStack.length || writeDisabled" @click="redo">
            ↪ ทำซ้ำ
          </StageButton>
          <StageButton variant="outline" :disabled="writeDisabled" @click="handleSave">
            บันทึกและตรวจร่าง
          </StageButton>
          <StageButton :disabled="writeDisabled" @click="handlePublish">
            บันทึกและเผยแพร่
          </StageButton>
          <button type="button" class="st-btn st-btn--ghost st-btn--sm" aria-label="ปิดหน้าต่าง" @click="requestClose">
            ×
          </button>
        </div>
      </header>

      <div v-if="confirmClose" class="lcd-banner lcd-banner--warn">
        <span>มีการแก้ไขที่ยังไม่บันทึก ต้องการปิดหน้าต่างโดยไม่บันทึกหรือไม่?</span>
        <div class="lcd-mini-btns">
          <StageButton size="sm" variant="outline" @click="confirmClose = false">แก้ไขต่อ</StageButton>
          <StageButton size="sm" @click="emit('close')">ปิดโดยไม่บันทึก</StageButton>
        </div>
      </div>

      <div v-if="isTimelinePersisted" class="lcd-banner lcd-banner--err">
        เพลงนี้อัปเกรดเป็น <strong>Studio v1</strong> แล้ว — ปิดการบันทึกผ่านตัวแก้คิว Legacy เพื่อป้องกันข้อมูลทับซ้อน (พร้อมใช้งานใน Studio Phase 3)
      </div>

      <div v-if="upgradeBlocker" class="lcd-banner lcd-banner--warn">
        <strong>เพลงนี้ยังไม่เข้า Studio v1 อัตโนมัติ ({{ upgradeBlocker.code }}):</strong>
        {{ upgradeBlocker.message }} — คุณยังสามารถแก้ไขและเผยแพร่ผ่านหน้าต่าง Legacy นี้ได้ตามปกติ
      </div>

      <div v-if="statusMsg" class="lcd-banner lcd-banner--ok">{{ statusMsg }}</div>
      <div v-if="errorMsg" class="st-error">{{ errorMsg }}</div>

      <div v-if="loading" class="lcd-loading">กำลังโหลดข้อมูลคิวเพลง…</div>

      <div v-else class="lcd-body">
        <div v-if="issues.length" class="lcd-issues">
          <strong>ต้องแก้ก่อนเผยแพร่ ({{ issues.length }} จุด)</strong>
          <ul>
            <li v-for="(iss, idx) in issues.slice(0, 12)" :key="idx">
              <button type="button" class="lcd-issue-link" @click="jumpToIssue(iss)">
                {{ iss }}
              </button>
            </li>
          </ul>
        </div>

        <div class="lcd-split">
          <div class="lcd-col">
            <StagePanel title="ข้อมูลใบเพลงและเนื้อร้อง">
              <div class="lcd-row">
                <label class="lcd-field lcd-grow">
                  <span>ชื่อเพลง</span>
                  <input
                    v-model="sheet.title"
                    type="text"
                    placeholder="เช่น ขึ้นมือ G"
                    :disabled="writeDisabled"
                    @input="dirty = true"
                  />
                </label>
                <label class="lcd-field lcd-short">
                  <span>BPM</span>
                  <input
                    v-model.number="sheet.bpm"
                    type="number"
                    min="40"
                    max="240"
                    :disabled="writeDisabled"
                    @input="dirty = true"
                  />
                </label>
                <label class="lcd-field lcd-short">
                  <span>จังหวะ</span>
                  <input
                    v-model="sheet.meter"
                    type="text"
                    placeholder="4/4"
                    :disabled="writeDisabled"
                    @input="dirty = true"
                  />
                </label>
              </div>
              <label class="lcd-field" style="margin-top: 8px">
                <span>เนื้อเพลง / กลอนแปด (หนึ่งวรรคต่อหนึ่งบรรทัด)</span>
                <textarea
                  rows="4"
                  :value="sheet.lyrics.join('\n')"
                  :disabled="writeDisabled"
                  placeholder="พิมพ์กลอนแปดหรือเนื้อเพลง..."
                  @input="
                    (ev) => {
                      sheet.lyrics = (ev.target as HTMLTextAreaElement).value.split('\n')
                      dirty = true
                    }
                  "
                />
              </label>
            </StagePanel>

            <StagePanel title="ลำดับคิวในเพลง">
              <template #actions>
                <StageButton size="sm" :disabled="writeDisabled" @click="addCue(null)">
                  เพิ่มคิว
                </StageButton>
              </template>

              <div v-if="sheet.cues.length" class="lcd-cuelist">
                <button
                  v-for="(c, i) in sheet.cues"
                  :key="i"
                  type="button"
                  class="lcd-cueitem"
                  :class="{
                    'lcd-cueitem--active': i === cueIndex,
                    'lcd-cueitem--unconfirmed': c.movement_confirmed === false,
                  }"
                  @click="cueIndex = i"
                >
                  <span class="lcd-cueno">{{ i + 1 }}</span>
                  <span class="lcd-cuekind">{{ c.kind }}</span>
                  <span class="lcd-cuesig">{{ c.signal || '(ยังไม่ตั้งสัญญาณ)' }}</span>
                  <span class="lcd-cuebeats">{{ c.beats }} บีต</span>
                </button>
              </div>
              <p v-else class="lcd-empty">ยังไม่มีคิว กด "เพิ่มคิว" เพื่อเริ่มออกแบบ</p>

              <div v-if="cue" class="lcd-cueform">
                <div class="lcd-row">
                  <label class="lcd-field">
                    <span>ชนิดคิว</span>
                    <select v-model="cue.kind" :disabled="writeDisabled" @change="dirty = true">
                      <option v-for="v in ['คำร้อง', 'นับ', 'กลอง', 'กลองเปลี่ยนเพลง']" :key="v">
                        {{ v }}
                      </option>
                    </select>
                  </label>
                  <label class="lcd-field lcd-grow">
                    <span>สัญญาณเริ่ม</span>
                    <input
                      v-model="cue.signal"
                      type="text"
                      placeholder="เช่น 12345678 ฝั่งซ้าย"
                      :disabled="writeDisabled"
                      @input="dirty = true"
                    />
                  </label>
                  <label class="lcd-field lcd-short">
                    <span>จำนวนจังหวะ</span>
                    <input
                      v-model.number="cue.beats"
                      type="number"
                      min="1"
                      max="128"
                      :disabled="writeDisabled"
                      @input="dirty = true"
                    />
                  </label>
                </div>
                <div class="lcd-row">
                  <label class="lcd-field lcd-grow">
                    <span>ผูกวรรคเนื้อร้อง</span>
                    <select v-model="cue.line" :disabled="writeDisabled" @change="dirty = true">
                      <option :value="null">กลองหรือนับ (ไม่มีวรรค)</option>
                      <option v-for="(line, i) in sheet.lyrics" :key="i" :value="i + 1">
                        วรรค {{ i + 1 }}: {{ line }}
                      </option>
                    </select>
                  </label>
                  <label class="lcd-field">
                    <span>คำที่ให้สัญญาณ</span>
                    <input
                      v-model="cue.highlight"
                      type="text"
                      placeholder="คำที่ไฮไลต์"
                      :disabled="writeDisabled"
                      @input="dirty = true"
                    />
                  </label>
                </div>
                <div class="lcd-cue-tools">
                  <label class="lcd-check">
                    <input
                      v-model="cue.movement_confirmed"
                      type="checkbox"
                      :disabled="writeDisabled"
                      @change="dirty = true"
                    />
                    ตรวจท่าคิวนี้แล้ว
                  </label>
                  <div class="lcd-mini-btns">
                    <StageButton variant="outline" size="sm" :disabled="writeDisabled" @click="moveCue(-1)">
                      ↑
                    </StageButton>
                    <StageButton variant="outline" size="sm" :disabled="writeDisabled" @click="moveCue(1)">
                      ↓
                    </StageButton>
                    <StageButton variant="outline" size="sm" :disabled="writeDisabled" @click="duplicateCue">
                      คัดลอกคิว
                    </StageButton>
                    <StageButton variant="ghost" size="sm" :disabled="writeDisabled" @click="removeCue">
                      ลบคิว
                    </StageButton>
                  </div>
                </div>
              </div>
            </StagePanel>
          </div>

          <div class="lcd-col">
            <StagePanel title="ผังแสตนของคิวที่เลือก">
              <template #actions>
                <div class="lcd-mini-btns">
                  <button
                    type="button"
                    class="st-btn st-btn--sm"
                    :class="colorLayer === 'resolved' ? 'st-btn--solid' : 'st-btn--outline'"
                    @click="colorLayer = 'resolved'"
                  >
                    ภาพจริงจากท่า
                  </button>
                  <button
                    type="button"
                    class="st-btn st-btn--sm"
                    :class="colorLayer === 'target' ? 'st-btn--solid' : 'st-btn--outline'"
                    @click="colorLayer = 'target'"
                  >
                    สีเป้าหมาย
                  </button>
                </div>
              </template>

              <RehearsalSeatGrid
                v-model="selected"
                v-model:reverse="reverse"
                :layout="layout"
                :colors="gridColors"
                :issue-seats="issueSeatsForCue"
                :zones="dashboard.zones ?? []"
              />
            </StagePanel>

            <StagePanel
              v-if="cue"
              title="สั่งท่า / วาดภาพเป้าหมายให้ที่นั่งที่เลือก"
              :meta="
                selected[0]
                  ? `ตัวอย่าง ${label(layout, selected[0])}: ${seatMovesText(cue, selected[0])}`
                  : 'เลือกที่นั่งบนผังก่อนใส่ท่าหรือระบายสี'
              "
            >
              <div class="lcd-row">
                <label class="lcd-field">
                  <span>มือของเด็ก</span>
                  <select v-model="hand" :disabled="writeDisabled">
                    <option v-for="h in hands" :key="h" :value="h">มือ{{ h }}</option>
                  </select>
                </label>
                <label class="lcd-field">
                  <span>อุปกรณ์</span>
                  <select v-model="item" :disabled="writeDisabled">
                    <option value="">มือเปล่า</option>
                    <option v-for="n in itemNames" :key="n" :value="n">{{ n }}</option>
                  </select>
                </label>
                <label v-if="item" class="lcd-field">
                  <span>หน้า / สถานะ</span>
                  <select v-model="state" :disabled="writeDisabled">
                    <option v-for="s in itemStates" :key="s" :value="s">{{ s }}</option>
                  </select>
                </label>
                <label v-else class="lcd-field">
                  <span>สีที่เห็น (ถ้ามี)</span>
                  <input v-model="appearance" type="text" placeholder="#000000" :disabled="writeDisabled" />
                </label>
                <label class="lcd-field lcd-grow">
                  <span>คำสั่งท่า (ภาษาที่เรียกตอนซ้อม)</span>
                  <input
                    v-model="action"
                    type="text"
                    placeholder="เช่น ยก, พลิก, ชี้ออกซ้าย, ก้ม"
                    :disabled="writeDisabled"
                  />
                </label>
              </div>

              <div class="lcd-move-bar">
                <label class="lcd-check">
                  <input v-model="visible" type="checkbox" :disabled="writeDisabled" />
                  แสดงมือหรืออุปกรณ์หลังทำท่า
                </label>
                <div class="lcd-mini-btns">
                  <StageButton :disabled="writeDisabled || !selected.length" @click="applyMove">
                    ใส่ท่าให้ที่เลือก
                  </StageButton>
                  <StageButton
                    variant="outline"
                    :disabled="writeDisabled || !selected.length"
                    @click="clearMovesOnSelected"
                  >
                    ค้างท่าเดิม
                  </StageButton>
                </div>
              </div>

              <hr class="lcd-hr" />

              <div class="lcd-target-bar">
                <label class="lcd-inline">
                  <span>สีเป้าหมาย</span>
                  <input v-model="targetColor" type="color" class="lcd-color" :disabled="writeDisabled" />
                </label>
                <StageButton
                  variant="outline"
                  size="sm"
                  :disabled="writeDisabled || !selected.length"
                  @click="paintTargetColor"
                >
                  วาดสีลงที่เลือก
                </StageButton>
                <StageButton
                  variant="ghost"
                  size="sm"
                  :disabled="writeDisabled || !selected.length"
                  @click="clearTargetColor"
                >
                  ล้างสีเป้าหมาย
                </StageButton>
                <StageButton variant="outline" size="sm" :disabled="writeDisabled" @click="matchTargets">
                  จับคู่สีกับอุปกรณ์
                </StageButton>
              </div>

              <div v-if="ambiguousSeats.length" class="lcd-ambiguous">
                <strong>เลือกวิธีขึ้นสีสำหรับที่นั่งที่ทำได้หลายแบบ:</strong>
                <div v-for="entry in ambiguousSeats.slice(0, 8)" :key="entry.seat" class="lcd-amb-row">
                  <span class="lcd-amb-seat">{{ label(layout, entry.seat) }}</span>
                  <button
                    v-for="(opt, idx) in entry.options"
                    :key="idx"
                    type="button"
                    class="st-btn st-btn--outline st-btn--sm"
                    @click="pickAmbiguousOption(entry.seat, opt)"
                  >
                    มือ{{ opt.hand }} · {{ opt.item }} ({{ opt.state }})
                  </button>
                </div>
              </div>
            </StagePanel>
          </div>
        </div>
      </div>
    </div>
  </div>
</template>

<style scoped>
.lcd-backdrop {
  position: fixed;
  inset: 0;
  z-index: 60;
  background: rgba(15, 23, 42, 0.55);
  display: flex;
  justify-content: flex-end;
}
.lcd-drawer {
  width: min(1220px, 100vw);
  height: 100%;
  background: var(--st-bg);
  display: flex;
  flex-direction: column;
  overflow: hidden;
  box-shadow: -8px 0 32px rgba(0, 0, 0, 0.25);
}
.lcd-head {
  display: flex;
  flex-wrap: wrap;
  justify-content: space-between;
  align-items: center;
  gap: 10px;
  padding: 12px 16px;
  background: var(--st-panel);
  border-bottom: 1px solid var(--st-line);
}
.lcd-title {
  margin: 0;
  font-size: 16px;
  font-weight: 700;
}
.lcd-sub {
  margin: 2px 0 0;
  font-size: 12px;
  color: var(--st-text-2);
}
.lcd-head-actions,
.lcd-mini-btns {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 6px;
}
.lcd-banner {
  display: flex;
  flex-wrap: wrap;
  justify-content: space-between;
  align-items: center;
  gap: 8px;
  padding: 8px 16px;
  font-size: 13px;
}
.lcd-banner--warn {
  background: #fef3c7;
  color: #92400e;
}
.lcd-banner--err {
  background: #fef2f2;
  color: #991b1b;
}
.lcd-banner--ok {
  background: #dcfce7;
  color: #166534;
}
.lcd-loading {
  padding: 24px;
  font-size: 14px;
  color: var(--st-text-2);
}
.lcd-body {
  flex: 1;
  overflow-y: auto;
  padding: 14px 16px 24px;
  display: grid;
  gap: 12px;
  align-content: start;
}
.lcd-issues {
  padding: 10px;
  border-radius: var(--st-r-ctl);
  background: #fef2f2;
  border: 1px solid #fecaca;
  font-size: 12px;
  color: #991b1b;
}
.lcd-issues ul {
  margin: 6px 0 0;
  padding-left: 18px;
}
.lcd-issue-link {
  text-decoration: underline;
  text-align: left;
  font-size: 12px;
  color: #991b1b;
}
.lcd-split {
  display: grid;
  grid-template-columns: minmax(320px, 1fr) minmax(380px, 1.35fr);
  gap: 14px;
  align-items: start;
}
@media (max-width: 960px) {
  .lcd-split {
    grid-template-columns: 1fr;
  }
}
.lcd-col {
  display: grid;
  gap: 14px;
}
.lcd-row {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
}
.lcd-field {
  display: grid;
  gap: 4px;
  font-size: 12px;
  color: var(--st-text-2);
}
.lcd-field input[type='text'],
.lcd-field input[type='number'],
.lcd-field select,
.lcd-field textarea {
  padding: 6px 8px;
  font-size: 13px;
}
.lcd-grow {
  flex: 1 1 180px;
}
.lcd-short {
  width: 86px;
}
.lcd-cuelist {
  display: grid;
  gap: 4px;
  max-height: 220px;
  overflow-y: auto;
}
.lcd-cueitem {
  display: grid;
  grid-template-columns: 28px auto 1fr auto;
  align-items: center;
  gap: 8px;
  padding: 6px 8px;
  border: 1px solid var(--st-line);
  border-radius: 6px;
  background: var(--st-panel);
  text-align: left;
  font-size: 12px;
}
.lcd-cueitem--active {
  border-color: var(--st-accent);
  background: #fef2f2;
}
.lcd-cueitem--unconfirmed {
  border-left: 3px solid #f59e0b;
}
.lcd-cueno {
  font-family: 'JetBrains Mono', monospace;
  font-weight: 700;
}
.lcd-cuekind {
  font-size: 11px;
  padding: 1px 6px;
  border-radius: 999px;
  background: var(--st-panel-2);
}
.lcd-cuesig {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.lcd-cuebeats {
  font-family: 'JetBrains Mono', monospace;
  color: var(--st-text-2);
}
.lcd-cueform {
  margin-top: 10px;
  padding-top: 10px;
  border-top: 1px solid var(--st-line);
  display: grid;
  gap: 8px;
}
.lcd-cue-tools,
.lcd-move-bar,
.lcd-target-bar {
  display: flex;
  flex-wrap: wrap;
  justify-content: space-between;
  align-items: center;
  gap: 8px;
  margin-top: 8px;
}
.lcd-check,
.lcd-inline {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  font-size: 12px;
}
.lcd-hr {
  border: none;
  border-top: 1px solid var(--st-line);
  margin: 10px 0;
}
.lcd-color {
  width: 34px;
  height: 30px;
  padding: 2px;
}
.lcd-ambiguous {
  margin-top: 10px;
  padding: 8px;
  border-radius: 6px;
  background: var(--st-panel-2);
  display: grid;
  gap: 6px;
  font-size: 12px;
}
.lcd-amb-row {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 6px;
}
.lcd-amb-seat {
  font-family: 'JetBrains Mono', monospace;
  font-weight: 700;
}
.lcd-empty {
  font-size: 12px;
  color: var(--st-text-3);
  margin: 4px 0;
}
</style>
