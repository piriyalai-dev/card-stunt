<script setup lang="ts">
import { computed, onMounted, ref, watch } from 'vue'
import { useRoute } from 'vue-router'
import LayoutBar from '@/components/stand/LayoutBar.vue'
import RehearsalSeatGrid from '@/components/stand/RehearsalSeatGrid.vue'
import StageButton from '@/components/stand/StageButton.vue'
import StagePanel from '@/components/stand/StagePanel.vue'
import { useRehearsalWorkspace } from '@/composables/stand/useRehearsalWorkspace'
import {
  blankCue,
  blankSheet,
  describe,
  extractIssueSeats,
  fetchSong,
  label,
  publishSong,
  reorderSongs,
  saveSong,
  setOverviewAccess,
  type Cue,
  type Hand,
  type Move,
  type Sheet,
} from '@/services/stand/rehearsal'

const route = useRoute()
const projectId = Number(route.params.projectId)
const ws = useRehearsalWorkspace(projectId)

const songId = ref(0)
const songVersion = ref(0)
const creationKey = ref(crypto.randomUUID())
const sheet = ref<Sheet>(blankSheet())
const cueIndex = ref(0)
const frames = ref<Record<string, string>[]>([])
const issues = ref<string[]>([])
const suggestions = ref<Record<string, Move[]>[]>([])

// Undo/Redo stack (snapshots of sheet)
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

// Ambiguous target match chooser
const ambiguousSeats = ref<{ seat: string; options: Move[] }[]>([])

const hands: Hand[] = ['ซ้าย', 'ขวา', 'สองมือ']
const cue = computed<Cue | undefined>(() => sheet.value.cues[cueIndex.value])
const activeSongMeta = computed(() =>
  ws.dashboard.value?.songs.find((s) => s.id === songId.value),
)
const issueSeatsForCue = computed(() => extractIssueSeats(issues.value, cueIndex.value + 1))

const gridColors = computed<Record<string, string>>(() => {
  if (!cue.value) return {}
  if (colorLayer.value === 'target') return cue.value.targets
  // Merge resolved frame with target fallback so staff see both
  return { ...cue.value.targets, ...frames.value[cueIndex.value] }
})

const itemNames = computed(() => Object.keys(ws.dashboard.value?.equipment.items ?? {}))
const itemStates = computed(() =>
  Object.keys(ws.dashboard.value?.equipment.items[item.value]?.states ?? {}),
)

watch(item, () => {
  state.value = itemStates.value[0] || ''
})

function pushUndo() {
  history.value.push(JSON.stringify(sheet.value))
  if (history.value.length > 40) history.value.shift()
  redoStack.value = []
}

function undo() {
  const prev = history.value.pop()
  if (!prev) return
  redoStack.value.push(JSON.stringify(sheet.value))
  sheet.value = JSON.parse(prev)
  cueIndex.value = Math.min(cueIndex.value, Math.max(0, sheet.value.cues.length - 1))
}

function redo() {
  const next = redoStack.value.pop()
  if (!next) return
  history.value.push(JSON.stringify(sheet.value))
  sheet.value = JSON.parse(next)
  cueIndex.value = Math.min(cueIndex.value, Math.max(0, sheet.value.cues.length - 1))
}

function resetDraft() {
  creationKey.value = crypto.randomUUID()
  songId.value = 0
  songVersion.value = 0
  sheet.value = blankSheet()
  cueIndex.value = 0
  frames.value = []
  issues.value = []
  suggestions.value = []
  history.value = []
  redoStack.value = []
  ambiguousSeats.value = []
}

async function loadSong(id: number) {
  if (!ws.layout.value) return
  if (!id) {
    resetDraft()
    return
  }
  const r = await fetchSong(ws.layout.value.id, id)
  songId.value = id
  songVersion.value = r.version
  sheet.value = r.sheet
  cueIndex.value = 0
  frames.value = r.frames
  issues.value = r.issues
  suggestions.value = r.suggestions ?? []
  history.value = []
  redoStack.value = []
  ambiguousSeats.value = []
}

onMounted(() =>
  void ws.runAction(async () => {
    await ws.ensureLoaded()
    const firstSong = ws.dashboard.value?.songs[0]
    if (firstSong && !songId.value) {
      await loadSong(firstSong.id)
    }
  }),
)

async function handleSave() {
  if (!ws.layout.value) return
  const r = await saveSong(ws.layout.value.id, songId.value, {
    sheet: sheet.value,
    version: songVersion.value,
    creation_key: creationKey.value,
  })
  songId.value = r.id
  songVersion.value = r.version
  issues.value = r.issues
  frames.value = r.frames
  suggestions.value = r.suggestions ?? []
  await ws.refreshDashboard()
  ws.statusMsg.value = r.issues.length
    ? `บันทึกร่างแล้ว (ยังต้องตรวจ ${r.issues.length} จุดก่อนเผยแพร่)`
    : 'บันทึกใบเพลงแล้ว พร้อมเผยแพร่'
}

async function handlePublish() {
  if (!ws.layout.value) return
  await handleSave()
  await publishSong(ws.layout.value.id, songId.value, songVersion.value)
  await ws.refreshDashboard()
  ws.statusMsg.value = 'เผยแพร่แล้ว'
}

async function handleToggleOverview() {
  if (!ws.layout.value || !activeSongMeta.value) return
  await setOverviewAccess(
    ws.layout.value.id,
    activeSongMeta.value.id,
    !activeSongMeta.value.overview_enabled,
  )
  await ws.refreshDashboard()
}

async function handleMoveSong(offset: number) {
  if (!ws.layout.value || !ws.dashboard.value || !songId.value) return
  const ids = ws.dashboard.value.songs.map((s) => s.id)
  const prev = [...ids]
  const idx = ids.indexOf(songId.value)
  const next = idx + offset
  if (idx < 0 || next < 0 || next >= ids.length) return
  ids.splice(idx, 1)
  ids.splice(next, 0, songId.value)
  await reorderSongs(ws.layout.value.id, ids, prev)
  await ws.refreshDashboard()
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
    throw new Error('กรุณาเลือกคิว ที่นั่ง และระบุคำสั่งท่า')
  }
  if (item.value && !state.value) {
    throw new Error('กรุณาเลือกหน้า/สถานะของอุปกรณ์')
  }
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
  ws.statusMsg.value = `ใส่ท่าให้ ${selected.value.length} ที่นั่งแล้ว`
}

function clearMovesOnSelected() {
  if (!cue.value || !selected.value.length) return
  pushUndo()
  for (const k of selected.value) {
    delete cue.value.moves[k]
  }
  ws.statusMsg.value = `ตั้ง ${selected.value.length} ที่นั่งเป็นค้างท่าเดิมแล้ว`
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
  if (!cue.value || !ws.dashboard.value) return
  const targets = selected.value.length ? selected.value : Object.keys(cue.value.targets)
  if (!targets.length) {
    ws.statusMsg.value = 'ยังไม่มีสีเป้าหมายในคิวนี้'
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
    for (const holding of ws.dashboard.value.equipment.seats[k] || []) {
      const def = ws.dashboard.value.equipment.items[holding.item]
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
      autoMatched++
    } else if (options.length > 1) {
      amb.push({ seat: k, options })
    } else {
      impossible++
    }
  }
  ambiguousSeats.value = amb
  const parts = []
  if (autoMatched) parts.push(`จับคู่อัตโนมัติ ${autoMatched} ที่นั่ง`)
  if (amb.length) parts.push(`มีหลายวิธีเลือกได้อีก ${amb.length} ที่นั่ง`)
  if (impossible) parts.push(`ทำไม่ได้ด้วยอุปกรณ์ที่มี ${impossible} ที่นั่ง`)
  ws.statusMsg.value = parts.join(' · ') || 'ไม่พบที่นั่งที่มีสีเป้าหมาย'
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
  <div class="sb-page">
    <LayoutBar
      :layouts="ws.layouts.value"
      :layout-id="ws.layoutId.value"
      :busy="ws.busy.value"
      :status-msg="ws.statusMsg.value"
      :error-msg="ws.errorMsg.value"
      @select-layout="
        (id) =>
          ws.runAction(async () => {
            await ws.selectLayout(id)
            resetDraft()
          })
      "
      @create-layout="(p) => ws.runAction(() => ws.addLayout(p).then(() => {}))"
    />

    <template v-if="ws.layout.value && ws.dashboard.value">
      <!-- Song Selector & Publish Bar -->
      <StagePanel>
        <div class="sb-topbar">
          <div class="sb-song-pick">
            <label class="sb-inline">
              <span>เลือกเพลง</span>
              <select
                :value="songId"
                @change="ws.runAction(() => loadSong(Number(($event.target as HTMLSelectElement).value)))"
              >
                <option :value="0">+ สร้างเพลงใหม่</option>
                <option v-for="s in ws.dashboard.value.songs" :key="s.id" :value="s.id">
                  {{ s.title }}
                  {{ s.published ? (s.has_unpublished_changes ? '(มีร่างใหม่)' : '(เผยแพร่แล้ว)') : '(ร่าง)' }}
                </option>
              </select>
            </label>
            <div v-if="songId" class="sb-order-btns">
              <StageButton variant="outline" size="sm" @click="ws.runAction(() => handleMoveSong(-1))">
                ↑ เลื่อนขึ้น
              </StageButton>
              <StageButton variant="outline" size="sm" @click="ws.runAction(() => handleMoveSong(1))">
                ↓ เลื่อนลง
              </StageButton>
            </div>
          </div>

          <div class="sb-actions">
            <StageButton variant="ghost" size="sm" :disabled="!history.length" @click="undo">
              ↩ ย้อนกลับ
            </StageButton>
            <StageButton variant="ghost" size="sm" :disabled="!redoStack.length" @click="redo">
              ↪ ทำซ้ำ
            </StageButton>
            <StageButton variant="outline" :disabled="ws.busy.value" @click="ws.runAction(handleSave)">
              บันทึกและตรวจร่าง
            </StageButton>
            <StageButton :disabled="ws.busy.value" @click="ws.runAction(handlePublish)">
              บันทึกและเผยแพร่
            </StageButton>
          </div>
        </div>

        <div v-if="activeSongMeta" class="sb-meta-strip">
          <span
            class="sb-badge"
            :class="activeSongMeta.published ? 'sb-badge--pub' : 'sb-badge--draft'"
          >
            {{ activeSongMeta.published ? 'เผยแพร่แล้ว' : 'ยังไม่เผยแพร่' }}
          </span>
          <span v-if="activeSongMeta.has_unpublished_changes" class="sb-badge sb-badge--warn">
            มีฉบับร่างใหม่กว่าที่เด็กเห็น
          </span>
          <label v-if="activeSongMeta.published" class="sb-overview-toggle">
            <input
              type="checkbox"
              :checked="activeSongMeta.overview_enabled"
              :disabled="ws.busy.value"
              @change="ws.runAction(handleToggleOverview)"
            />
            เด็กดูภาพรวมทั้งแสตนของเพลงนี้ได้
          </label>
        </div>

        <div v-if="issues.length" class="sb-issues">
          <strong>ต้องแก้ก่อนเผยแพร่ ({{ issues.length }} จุด)</strong>
          <ul>
            <li v-for="(iss, idx) in issues.slice(0, 12)" :key="idx">
              <button type="button" class="sb-issue-link" @click="jumpToIssue(iss)">
                {{ iss }}
              </button>
            </li>
          </ul>
        </div>
      </StagePanel>

      <!-- Split-View Editor -->
      <div class="sb-split">
        <!-- Left: Lyrics + Cue List + Cue Meta -->
        <div class="sb-col">
          <StagePanel title="ข้อมูลใบเพลงและเนื้อร้อง">
            <div class="sb-row">
              <label class="sb-field sb-grow">
                <span>ชื่อเพลง</span>
                <input v-model="sheet.title" type="text" placeholder="เช่น ขึ้นมือ G" />
              </label>
              <label class="sb-field sb-short">
                <span>BPM</span>
                <input v-model.number="sheet.bpm" type="number" min="40" max="240" />
              </label>
              <label class="sb-field sb-short">
                <span>จังหวะ</span>
                <input v-model="sheet.meter" type="text" placeholder="4/4" />
              </label>
            </div>
            <label class="sb-field" style="margin-top: 8px">
              <span>เนื้อเพลง / กลอนแปด (หนึ่งวรรคต่อหนึ่งบรรทัด)</span>
              <textarea
                rows="5"
                :value="sheet.lyrics.join('\n')"
                placeholder="พิมพ์กลอนแปดหรือเนื้อเพลง..."
                @input="sheet.lyrics = ($event.target as HTMLTextAreaElement).value.split('\n')"
              />
            </label>
          </StagePanel>

          <StagePanel title="ลำดับคิวในเพลง">
            <template #actions>
              <StageButton size="sm" @click="addCue(null)">เพิ่มคิว</StageButton>
            </template>

            <div v-if="sheet.cues.length" class="sb-cuelist">
              <button
                v-for="(c, i) in sheet.cues"
                :key="i"
                type="button"
                class="sb-cueitem"
                :class="{
                  'sb-cueitem--active': i === cueIndex,
                  'sb-cueitem--unconfirmed': c.movement_confirmed === false,
                }"
                @click="cueIndex = i"
              >
                <span class="sb-cueno">{{ i + 1 }}</span>
                <span class="sb-cuekind">{{ c.kind }}</span>
                <span class="sb-cuesig">{{ c.signal || '(ยังไม่ตั้งสัญญาณ)' }}</span>
                <span class="sb-cuebeats">{{ c.beats }} บีต</span>
              </button>
            </div>
            <p v-else class="sb-empty">ยังไม่มีคิว กด "เพิ่มคิว" เพื่อเริ่มออกแบบ</p>

            <div v-if="cue" class="sb-cueform">
              <div class="sb-row">
                <label class="sb-field">
                  <span>ชนิดคิว</span>
                  <select v-model="cue.kind">
                    <option v-for="v in ['คำร้อง', 'นับ', 'กลอง', 'กลองเปลี่ยนเพลง']" :key="v">
                      {{ v }}
                    </option>
                  </select>
                </label>
                <label class="sb-field sb-grow">
                  <span>สัญญาณเริ่ม</span>
                  <input v-model="cue.signal" type="text" placeholder="เช่น 12345678 ฝั่งซ้าย" />
                </label>
                <label class="sb-field sb-short">
                  <span>จำนวนจังหวะ</span>
                  <input v-model.number="cue.beats" type="number" min="1" max="128" />
                </label>
              </div>
              <div class="sb-row">
                <label class="sb-field sb-grow">
                  <span>ผูกวรรคเนื้อร้อง</span>
                  <select v-model="cue.line">
                    <option :value="null">กลองหรือนับ (ไม่มีวรรค)</option>
                    <option v-for="(line, i) in sheet.lyrics" :key="i" :value="i + 1">
                      วรรค {{ i + 1 }}: {{ line }}
                    </option>
                  </select>
                </label>
                <label class="sb-field">
                  <span>คำที่ให้สัญญาณ</span>
                  <input v-model="cue.highlight" type="text" placeholder="คำที่ไฮไลต์" />
                </label>
              </div>
              <div class="sb-cue-tools">
                <label class="sb-check">
                  <input v-model="cue.movement_confirmed" type="checkbox" />
                  ตรวจท่าคิวนี้แล้ว
                </label>
                <div class="sb-mini-btns">
                  <StageButton variant="outline" size="sm" @click="moveCue(-1)">↑</StageButton>
                  <StageButton variant="outline" size="sm" @click="moveCue(1)">↓</StageButton>
                  <StageButton variant="outline" size="sm" @click="duplicateCue">คัดลอกคิว</StageButton>
                  <StageButton variant="ghost" size="sm" @click="removeCue">ลบคิว</StageButton>
                </div>
              </div>
            </div>
          </StagePanel>
        </div>

        <!-- Right: Seat Grid + Move & Target Controls -->
        <div class="sb-col">
          <StagePanel title="ผังแสตนของคิวที่เลือก">
            <template #actions>
              <div class="sb-layer-switch">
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
              :layout="ws.layout.value"
              :colors="gridColors"
              :issue-seats="issueSeatsForCue"
              :zones="ws.dashboard.value.zones ?? []"
            />
          </StagePanel>

          <StagePanel
            v-if="cue"
            title="สั่งท่า / วาดภาพเป้าหมายให้ที่นั่งที่เลือก"
            :meta="
              selected[0]
                ? `ตัวอย่าง ${label(ws.layout.value, selected[0])}: ${seatMovesText(cue, selected[0])}`
                : 'เลือกที่นั่งบนผังก่อนใส่ท่าหรือระบายสี'
            "
          >
            <div class="sb-row">
              <label class="sb-field">
                <span>มือของเด็ก</span>
                <select v-model="hand">
                  <option v-for="h in hands" :key="h" :value="h">มือ{{ h }}</option>
                </select>
              </label>
              <label class="sb-field">
                <span>อุปกรณ์</span>
                <select v-model="item">
                  <option value="">มือเปล่า</option>
                  <option v-for="n in itemNames" :key="n" :value="n">{{ n }}</option>
                </select>
              </label>
              <label v-if="item" class="sb-field">
                <span>หน้า / สถานะ</span>
                <select v-model="state">
                  <option v-for="s in itemStates" :key="s" :value="s">{{ s }}</option>
                </select>
              </label>
              <label v-else class="sb-field">
                <span>สีที่เห็น (ถ้ามี)</span>
                <input v-model="appearance" type="text" placeholder="#000000" />
              </label>
              <label class="sb-field sb-grow">
                <span>คำสั่งท่า (ภาษาที่เรียกตอนซ้อม)</span>
                <input v-model="action" type="text" placeholder="เช่น ยก, พลิก, ชี้ออกซ้าย, ก้ม" />
              </label>
            </div>

            <div class="sb-move-bar">
              <label class="sb-check">
                <input v-model="visible" type="checkbox" />
                แสดงมือหรืออุปกรณ์หลังทำท่า
              </label>
              <div class="sb-mini-btns">
                <StageButton :disabled="!selected.length" @click="ws.runAction(async () => applyMove())">
                  ใส่ท่าให้ที่เลือก
                </StageButton>
                <StageButton
                  variant="outline"
                  :disabled="!selected.length"
                  @click="clearMovesOnSelected"
                >
                  ค้างท่าเดิม
                </StageButton>
              </div>
            </div>

            <hr class="sb-hr" />

            <div class="sb-target-bar">
              <label class="sb-inline">
                <span>สีเป้าหมาย</span>
                <input v-model="targetColor" type="color" class="sb-color" />
              </label>
              <StageButton variant="outline" size="sm" :disabled="!selected.length" @click="paintTargetColor">
                วาดสีลงที่เลือก
              </StageButton>
              <StageButton variant="ghost" size="sm" :disabled="!selected.length" @click="clearTargetColor">
                ล้างสีเป้าหมาย
              </StageButton>
              <StageButton variant="outline" size="sm" @click="matchTargets">
                จับคู่สีกับอุปกรณ์
              </StageButton>
            </div>

            <div v-if="ambiguousSeats.length" class="sb-ambiguous">
              <strong>เลือกวิธีขึ้นสีสำหรับที่นั่งที่ทำได้หลายแบบ:</strong>
              <div v-for="entry in ambiguousSeats.slice(0, 8)" :key="entry.seat" class="sb-amb-row">
                <span class="sb-amb-seat">{{ label(ws.layout.value, entry.seat) }}</span>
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
    </template>
  </div>
</template>

<style scoped>
.sb-page {
  display: grid;
  gap: 14px;
}
.sb-topbar {
  display: flex;
  flex-wrap: wrap;
  justify-content: space-between;
  align-items: center;
  gap: 10px;
}
.sb-song-pick,
.sb-actions,
.sb-order-btns,
.sb-mini-btns,
.sb-layer-switch {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 6px;
}
.sb-inline {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  font-size: 13px;
  font-weight: 600;
}
.sb-inline select {
  padding: 6px 10px;
  min-width: 200px;
}
.sb-meta-strip {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 10px;
  margin-top: 10px;
  padding-top: 10px;
  border-top: 1px solid var(--st-line);
  font-size: 12px;
}
.sb-badge {
  padding: 2px 8px;
  border-radius: 999px;
  font-weight: 600;
}
.sb-badge--pub {
  background: #dcfce7;
  color: #166534;
}
.sb-badge--draft {
  background: var(--st-panel-2);
  color: var(--st-text-2);
}
.sb-badge--warn {
  background: #fef3c7;
  color: #92400e;
}
.sb-overview-toggle {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  font-weight: 500;
  cursor: pointer;
}
.sb-issues {
  margin-top: 10px;
  padding: 10px;
  border-radius: var(--st-r-ctl);
  background: #fef2f2;
  border: 1px solid #fecaca;
  font-size: 12px;
  color: #991b1b;
}
.sb-issues ul {
  margin: 6px 0 0;
  padding-left: 18px;
}
.sb-issue-link {
  text-decoration: underline;
  text-align: left;
  font-size: 12px;
  color: #991b1b;
}
.sb-split {
  display: grid;
  grid-template-columns: minmax(320px, 1fr) minmax(380px, 1.35fr);
  gap: 14px;
  align-items: start;
}
@media (max-width: 960px) {
  .sb-split {
    grid-template-columns: 1fr;
  }
}
.sb-col {
  display: grid;
  gap: 14px;
}
.sb-row {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
}
.sb-field {
  display: grid;
  gap: 4px;
  font-size: 12px;
  color: var(--st-text-2);
}
.sb-field input,
.sb-field select,
.sb-field textarea {
  padding: 6px 8px;
  font-size: 13px;
}
.sb-grow {
  flex: 1 1 180px;
}
.sb-short {
  width: 86px;
}
.sb-cuelist {
  display: grid;
  gap: 4px;
  max-height: 220px;
  overflow-y: auto;
  margin-bottom: 12px;
}
.sb-cueitem {
  display: grid;
  grid-template-columns: 28px auto 1fr auto;
  align-items: center;
  gap: 8px;
  padding: 6px 8px;
  border: 1px solid var(--st-line);
  border-radius: var(--st-r-ctl);
  background: var(--st-panel);
  text-align: left;
  font-size: 12px;
}
.sb-cueitem--active {
  border-color: var(--st-accent);
  background: #fef2f2;
}
.sb-cueitem--unconfirmed {
  border-left: 3px solid var(--st-warn);
}
.sb-cueno {
  font-family: 'JetBrains Mono', monospace;
  font-weight: 700;
  color: var(--st-text-2);
}
.sb-cuekind {
  padding: 1px 6px;
  border-radius: 4px;
  background: var(--st-panel-2);
  font-size: 11px;
}
.sb-cuesig {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  font-weight: 500;
}
.sb-cuebeats {
  font-family: 'JetBrains Mono', monospace;
  color: var(--st-text-3);
}
.sb-cueform {
  display: grid;
  gap: 10px;
  padding-top: 10px;
  border-top: 1px solid var(--st-line);
}
.sb-cue-tools,
.sb-move-bar,
.sb-target-bar {
  display: flex;
  flex-wrap: wrap;
  justify-content: space-between;
  align-items: center;
  gap: 8px;
  margin-top: 8px;
}
.sb-check {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  font-size: 13px;
}
.sb-hr {
  border: 0;
  border-top: 1px solid var(--st-line);
  margin: 12px 0;
}
.sb-color {
  width: 34px;
  height: 30px;
  padding: 2px;
}
.sb-ambiguous {
  margin-top: 10px;
  padding: 10px;
  border-radius: var(--st-r-ctl);
  background: #fffbeb;
  border: 1px solid #fde68a;
  display: grid;
  gap: 6px;
  font-size: 12px;
}
.sb-amb-row {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 6px;
}
.sb-amb-seat {
  font-family: 'JetBrains Mono', monospace;
  font-weight: 700;
  min-width: 36px;
}
.sb-empty {
  font-size: 12px;
  color: var(--st-text-3);
}
</style>
