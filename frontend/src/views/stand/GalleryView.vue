<script setup lang="ts">
import { computed, onMounted, ref, watch } from 'vue'
import { RouterLink, useRoute } from 'vue-router'
import LayoutBar from '@/components/stand/LayoutBar.vue'
import RehearsalSeatGrid from '@/components/stand/RehearsalSeatGrid.vue'
import StageButton from '@/components/stand/StageButton.vue'
import StagePanel from '@/components/stand/StagePanel.vue'
import StageTabs, { type StageTabItem } from '@/components/stand/StageTabs.vue'
import { useRehearsalWorkspace } from '@/composables/stand/useRehearsalWorkspace'
import { buildSnapshotLayout, formatMsMmSs } from '@/lib/stand/liveHelpers'
import {
  describe,
  fetchPublishedRelease,
  fetchRowSheet,
  fetchSeatPreview,
  fetchSong,
  highlightLyricParts,
  label,
  swatch,
  type PublishedReleaseSnapshot,
  type RowSheetCue,
  type RowSheetResponse,
  type RowSheetSong,
  type Sheet,
  type StudentReviewSheet,
} from '@/services/stand/rehearsal'
import { getErrorStatus } from '@/services/stand/reviewCache'
import type { StandLayout } from '@/types/stand'

type PrintMode = 'seat' | 'row' | 'conductor'
type SheetSource = 'published' | 'draft'

const route = useRoute()
const projectId = Number(route.params.projectId)
const ws = useRehearsalWorkspace(projectId)

const printMode = ref<PrintMode>('seat')
const source = ref<SheetSource>('published')

const modeTabs: StageTabItem[] = [
  { key: 'seat', label: 'สำหรับนักเรียน · รายที่นั่งมุมน้อง', icon: 'bi-person-square' },
  { key: 'row', label: 'สำหรับพี่สตาฟ · ใบเช็กแถวพี่สตาฟ', icon: 'bi-list-check' },
  {
    key: 'conductor',
    label: 'สำหรับผู้คุมจังหวะ · ใบคิวพี่กลองและต้นเสียงทั้งโชว์',
    icon: 'bi-music-note-beamed',
  },
]

// ── Mode 1: Seat Preview ───────────────────────────────────────
const songId = ref(0)
const sheet = ref<Sheet | null>(null)
const frames = ref<Record<string, string>[]>([])
const snapshotMetaLayout = ref<StandLayout | null>(null)
const cueIndex = ref(0)
const selected = ref<string[]>([])
const reverse = ref(false)
const songLoading = ref(false)
const songUnpublished = ref(false)
const songError = ref('')

const preview = ref<StudentReviewSheet | null>(null)
const previewLoading = ref(false)
const previewError = ref('')

// ── Modes 2 & 3: Row-Sheet & Conductor Setlist ─────────────────
const rowSheet = ref<RowSheetResponse | null>(null)
const rowSheetLoadedKey = ref('')
const rowSheetLoading = ref(false)
const rowSheetError = ref('')
const filterRowIndex = ref<string>('all')
const filterSongId = ref<number>(0)
const pageBreakPerRow = ref(false)
const onlyDrumCues = ref(false)

let songLoadGen = 0
let seatPreviewGen = 0
let rowSheetGen = 0

const previewSeat = computed(() => selected.value[0] || '')
const selectedSongMeta = computed(
  () => ws.dashboard.value?.songs.find((s) => s.id === songId.value) ?? null,
)
const isLegacyPublishedWithoutReleaseId = computed(
  () =>
    source.value === 'published' &&
    songUnpublished.value &&
    Boolean(selectedSongMeta.value?.published && !selectedSongMeta.value?.release_id),
)
const displayGridLayout = computed<StandLayout | null>(
  () => snapshotMetaLayout.value ?? ws.layout.value,
)
const gridColors = computed(() => {
  if (!sheet.value) return {}
  return {
    ...sheet.value.cues[cueIndex.value]?.targets,
    ...frames.value[cueIndex.value],
  }
})

const filteredRows = computed(() => {
  const rows = rowSheet.value?.rows ?? []
  if (filterRowIndex.value === 'all') return rows
  const targetIdx = Number(filterRowIndex.value)
  return rows.filter((r) => r.row_index === targetIdx)
})

const filteredRowSheetSongs = computed<RowSheetSong[]>(() => {
  const songs = rowSheet.value?.songs ?? []
  if (!filterSongId.value) return songs
  return songs.filter((s) => s.song_id === filterSongId.value)
})

const conductorTotals = computed(() => {
  const songs = filteredRowSheetSongs.value
  let totalCues = 0
  let totalMs = 0
  for (const s of songs) {
    totalCues += s.cues.length
    for (const c of s.cues) {
      totalMs += c.duration_ms
    }
  }
  return { songCount: songs.length, totalCues, totalMs }
})

function songDurationMs(s: RowSheetSong): number {
  return s.cues.reduce((acc, c) => acc + c.duration_ms, 0)
}

function visibleConductorCues(s: RowSheetSong): RowSheetCue[] {
  if (!onlyDrumCues.value) return s.cues
  return s.cues.filter((c) => c.kind === 'กลอง' || c.kind === 'กลองเปลี่ยนเพลง')
}

function formatGeneratedAt(raw: string): string {
  const dt = new Date(raw)
  if (Number.isNaN(dt.getTime())) return raw
  return dt.toLocaleString('th-TH', {
    timeZone: 'Asia/Bangkok',
    dateStyle: 'short',
    timeStyle: 'short',
  })
}

function kindClass(kind: string): string {
  if (kind === 'กลองเปลี่ยนเพลง') return 'gv-kind--transition'
  if (kind === 'กลอง') return 'gv-kind--drum'
  if (kind === 'คำร้อง') return 'gv-kind--lyric'
  return 'gv-kind--count'
}

function clearSeatModeData(): void {
  songLoadGen += 1
  seatPreviewGen += 1
  sheet.value = null
  frames.value = []
  preview.value = null
  previewLoading.value = false
  previewError.value = ''
  songLoading.value = false
  songError.value = ''
  songUnpublished.value = false
  cueIndex.value = 0
  snapshotMetaLayout.value = null
}

async function loadSongForSeatMode(id: number): Promise<void> {
  clearSeatModeData()
  const gen = songLoadGen
  songId.value = id

  const lid = ws.layout.value?.id
  if (!id || !lid) return

  songLoading.value = true
  try {
    if (source.value === 'published') {
      const snap: PublishedReleaseSnapshot = await fetchPublishedRelease(lid, id)
      if (gen !== songLoadGen || ws.layout.value?.id !== lid) return
      sheet.value = snap.sheet
      frames.value = snap.frames
      snapshotMetaLayout.value = buildSnapshotLayout(snap, ws.layout.value)
    } else {
      const r = await fetchSong(lid, id)
      if (gen !== songLoadGen || ws.layout.value?.id !== lid) return
      sheet.value = r.sheet
      frames.value = r.frames
    }
  } catch (err) {
    if (gen !== songLoadGen) return
    sheet.value = null
    frames.value = []
    if (source.value === 'published' && getErrorStatus(err) === 404) {
      songUnpublished.value = true
    } else {
      songError.value = (err as Error).message || 'ไม่สามารถโหลดข้อมูลเพลงได้'
    }
  } finally {
    if (gen === songLoadGen) {
      songLoading.value = false
    }
  }
}

async function loadSeatPreview(): Promise<void> {
  const gen = ++seatPreviewGen
  const seat = previewSeat.value
  const sid = songId.value
  const lid = ws.layout.value?.id
  const src = source.value

  preview.value = null
  previewError.value = ''
  if (!seat || !sid || !lid || !sheet.value || songUnpublished.value) {
    previewLoading.value = false
    return
  }

  previewLoading.value = true
  try {
    const result = await fetchSeatPreview(lid, sid, seat, src)
    if (
      gen !== seatPreviewGen ||
      previewSeat.value !== seat ||
      songId.value !== sid ||
      ws.layout.value?.id !== lid ||
      source.value !== src
    ) {
      return
    }
    preview.value = result
  } catch (err) {
    if (gen !== seatPreviewGen) return
    if (src === 'published' && getErrorStatus(err) === 404) {
      songUnpublished.value = true
    } else {
      previewError.value = (err as Error).message || 'ไม่สามารถโหลดใบคิวรายที่นั่งได้'
    }
  } finally {
    if (gen === seatPreviewGen) {
      previewLoading.value = false
    }
  }
}

async function loadRowSheet(force = false): Promise<void> {
  const lid = ws.layout.value?.id
  const src = source.value
  if (!lid) {
    rowSheet.value = null
    rowSheetLoadedKey.value = ''
    return
  }
  const cacheKey = `${lid}:${src}`
  if (!force && rowSheetLoadedKey.value === cacheKey && rowSheet.value && !rowSheetError.value) {
    return
  }

  const gen = ++rowSheetGen
  rowSheetLoading.value = true
  rowSheetError.value = ''
  try {
    const data = await fetchRowSheet(lid, src)
    if (gen !== rowSheetGen || ws.layout.value?.id !== lid || source.value !== src) return
    rowSheet.value = data
    rowSheetLoadedKey.value = cacheKey
  } catch (err) {
    if (gen !== rowSheetGen) return
    rowSheet.value = null
    rowSheetLoadedKey.value = ''
    rowSheetError.value = (err as Error).message || 'ไม่สามารถโหลดข้อมูลใบพิมพ์ได้'
  } finally {
    if (gen === rowSheetGen) {
      rowSheetLoading.value = false
    }
  }
}

function pickInitialSong(): number {
  const songs = ws.dashboard.value?.songs ?? []
  if (!songs.length) return 0
  if (source.value === 'published') {
    return songs.find((s) => s.published)?.id ?? songs[0]!.id
  }
  return songs[0]!.id
}

function switchSource(nextSource: SheetSource): void {
  if (source.value === nextSource) return
  source.value = nextSource
}

function printSheet(): void {
  window.print()
}

onMounted(() =>
  void ws.runAction(async () => {
    await ws.ensureLoaded()
    const initialSong = pickInitialSong()
    if (initialSong) {
      await loadSongForSeatMode(initialSong)
    }
  }),
)

watch([printMode, previewSeat, sheet], () => {
  if (printMode.value === 'seat') {
    void loadSeatPreview()
  }
})

watch(source, () => {
  rowSheetLoadedKey.value = ''
  rowSheet.value = null
  rowSheetError.value = ''
  clearSeatModeData()
  if (printMode.value === 'seat') {
    void loadSongForSeatMode(songId.value)
  } else {
    void loadRowSheet(true)
  }
})

watch(printMode, (mode) => {
  if (mode === 'row' || mode === 'conductor') {
    void loadRowSheet()
  } else if (songId.value && !sheet.value && !songLoading.value && !songUnpublished.value) {
    void loadSongForSeatMode(songId.value)
  }
})
</script>

<template>
  <div class="gv-page">
    <div class="gv-no-print">
      <LayoutBar
        :layouts="ws.layouts.value"
        :layout-id="ws.layoutId.value"
        :busy="ws.busy.value"
        :status-msg="ws.statusMsg.value"
        :error-msg="ws.errorMsg.value"
        :can-create-layout="ws.canManageDesign.value"
        @select-layout="
          (id) =>
            ws.runAction(async () => {
              clearSeatModeData()
              await ws.selectLayout(id)
              selected = []
              preview = null
              rowSheet = null
              rowSheetError = ''
              rowSheetLoadedKey = ''
              filterRowIndex = 'all'
              filterSongId = 0
              const nextSong = pickInitialSong()
              await loadSongForSeatMode(nextSong)
              if (printMode !== 'seat') {
                await loadRowSheet(true)
              }
            })
        "
        @create-layout="(p) => ws.runAction(() => ws.addLayout(p).then(() => {}))"
      />
    </div>

    <template v-if="ws.layout.value && ws.dashboard.value">
      <!-- Top Mode Tabs + Published/Draft Source Selector -->
      <div class="gv-toolbar gv-no-print">
        <StageTabs v-model="printMode" :items="modeTabs" />

        <div class="gv-source-bar" role="group" aria-label="แหล่งข้อมูลใบพิมพ์">
          <span class="gv-source-label">แหล่งข้อมูล:</span>
          <button
            type="button"
            class="gv-source-btn"
            :class="{ 'gv-source-btn--active': source === 'published' }"
            data-testid="gallery-source-published"
            @click="switchSource('published')"
          >
            ฉบับเผยแพร่ (Published)
          </button>
          <button
            type="button"
            class="gv-source-btn"
            :class="{ 'gv-source-btn--active gv-source-btn--draft': source === 'draft' }"
            data-testid="gallery-source-draft"
            @click="switchSource('draft')"
          >
            ฉบับร่าง (Draft)
          </button>
        </div>
      </div>

      <!-- MODE 1: รายที่นั่งมุมน้อง -->
      <template v-if="printMode === 'seat'">
        <StagePanel
          class="gv-no-print"
          title="ตรวจและพิมพ์ใบเพลงรายที่นั่งมุมน้อง"
          meta="เลือกเพลง แล้วคลิกที่นั่งบนผังเพื่อดูใบเดียวกับที่นักเรียนจะได้รับ (ค่าเริ่มต้นอิงฉบับเผยแพร่)"
        >
          <div class="gv-controls">
            <label class="gv-field">
              <span>เพลง</span>
              <select
                aria-label="เลือกเพลงตรวจรายที่นั่ง"
                :value="songId"
                @change="void loadSongForSeatMode(Number(($event.target as HTMLSelectElement).value))"
              >
                <option :value="0">-- เลือกเพลง --</option>
                <option v-for="s in ws.dashboard.value.songs" :key="s.id" :value="s.id">
                  {{ s.show_code ? `[${s.show_code}] ` : '' }}{{ s.title
                  }}{{ s.published ? '' : ' (ยังไม่เผยแพร่)' }}
                </option>
              </select>
            </label>
            <label v-if="sheet && sheet.cues.length" class="gv-field">
              <span>ดูภาพผังของคิว</span>
              <select v-model="cueIndex">
                <option v-for="(c, i) in sheet.cues" :key="i" :value="i">
                  คิว {{ i + 1 }} · {{ c.signal }}
                </option>
              </select>
            </label>
          </div>

          <p v-if="songLoading" class="gv-muted">กำลังโหลดผังและคิวเพลง…</p>
          <div v-else-if="songError" class="st-error">{{ songError }}</div>
          <div v-else-if="isLegacyPublishedWithoutReleaseId" class="gv-empty-box">
            <p>
              เพลงนี้เผยแพร่ไว้ก่อนระบบ Release ID (pre-031) จึงยังไม่มีใบเพลงรายที่นั่งแบบเผยแพร่แยกตามรุ่น
              — คุณยังพิมพ์ฉบับเผยแพร่ใน <strong>ใบเช็กแถวพี่สตาฟ</strong> หรือ
              <strong>ใบคิวพี่กลองและต้นเสียงทั้งโชว์</strong> ได้ หรือดูฉบับร่าง (Draft)
            </p>
            <div class="st-row" style="justify-content: center; flex-wrap: wrap">
              <StageButton variant="outline" size="sm" @click="printMode = 'row'">
                ดูใบเช็กแถวพี่สตาฟ (เผยแพร่)
              </StageButton>
              <StageButton variant="outline" size="sm" @click="printMode = 'conductor'">
                ดูใบคิวพี่กลองทั้งโชว์ (เผยแพร่)
              </StageButton>
              <StageButton variant="ghost" size="sm" @click="switchSource('draft')">
                สลับดูฉบับร่าง (Draft)
              </StageButton>
            </div>
          </div>
          <div v-else-if="songUnpublished" class="gv-empty-box">
            <p>
              เพลงนี้ยังไม่ถูกเผยแพร่ — เลือกเพลงที่เผยแพร่แล้ว หรือสลับไปโหมด
              <strong>ฉบับร่าง (Draft)</strong>
            </p>
            <StageButton variant="outline" size="sm" @click="switchSource('draft')">
              สลับดูฉบับร่าง (Draft)
            </StageButton>
          </div>

          <RehearsalSeatGrid
            v-else-if="displayGridLayout"
            v-model="selected"
            v-model:reverse="reverse"
            mode="single"
            :show-shortcuts="false"
            :layout="displayGridLayout"
            :colors="gridColors"
          />
        </StagePanel>

        <div v-if="previewLoading" class="st-panel gv-muted">กำลังโหลดใบคิวรายที่นั่ง…</div>
        <div v-else-if="previewError" class="st-error">{{ previewError }}</div>

        <StagePanel v-else-if="preview && previewSeat" class="gv-printable">
          <template #actions>
            <StageButton class="gv-no-print" variant="outline" size="sm" @click="printSheet">
              <i class="bi bi-printer" /> พิมพ์ใบเพลงที่นั่งนี้ (A4)
            </StageButton>
          </template>

          <div
            v-if="source === 'draft'"
            class="gv-draft-banner"
            data-testid="gallery-draft-banner"
          >
            DRAFT — ยังไม่เผยแพร่ (ใช้สำหรับตรวจทานก่อนปล่อยให้นักเรียนเท่านั้น)
          </div>

          <div class="gv-header">
            <div>
              <h2 class="gv-title">
                ที่นั่ง {{ label(displayGridLayout ?? ws.layout.value, previewSeat) }} ·
                {{ preview.title }}
              </h2>
              <p class="gv-sub">
                {{ preview.bpm }} BPM · จังหวะ {{ preview.meter }}
                <template v-if="preview.count_in_beats">
                  · นับเข้า {{ preview.count_in_beats }} บีต
                </template>
                · {{ source === 'published' ? 'ฉบับเผยแพร่' : 'ฉบับร่าง (Draft)' }}
              </p>
            </div>
            <div v-if="preview.equipment?.length" class="gv-gear">
              <strong>อุปกรณ์ประจำที่นั่ง:</strong>
              <span v-for="(g, idx) in preview.equipment" :key="idx" class="gv-gear-chip">
                มือ{{ g.hand }} · {{ g.item }}
              </span>
            </div>
          </div>

          <table class="gv-table">
            <thead>
              <tr>
                <th>#</th>
                <th>สัญญาณ / คำร้อง</th>
                <th>สิ่งที่ต้องทำ</th>
                <th>จังหวะ</th>
                <th>ค้างถึง</th>
              </tr>
            </thead>
            <tbody>
              <tr
                v-for="(c, i) in preview.cues"
                :key="i"
                :class="{ 'gv-row-move': c.moves.length > 0 }"
              >
                <td class="gv-mono">{{ i + 1 }}</td>
                <td>
                  <div class="gv-sig">
                    <span class="gv-kind" :class="kindClass(c.kind)">{{ c.kind }}</span>
                    <strong>{{ c.signal }}</strong>
                  </div>
                  <div v-if="c.line && preview.lyrics[c.line - 1]" class="gv-lyric">
                    <template
                      v-for="(seg, si) in highlightLyricParts(
                        preview.lyrics[c.line - 1]!,
                        c.highlight,
                      )"
                      :key="si"
                    >
                      <mark v-if="seg.highlighted">{{ seg.text }}</mark>
                      <span v-else>{{ seg.text }}</span>
                    </template>
                  </div>
                </td>
                <td>
                  <template v-if="c.moves.length">
                    <strong>{{ c.moves.map(describe).join(' / ') }}</strong>
                  </template>
                  <span v-else class="gv-hold">
                    ค้างท่าเดิม
                    <template v-if="c.held.length">({{ c.held.map(describe).join(' / ') }})</template>
                  </span>
                </td>
                <td class="gv-mono">{{ c.beats }}</td>
                <td class="gv-until">{{ c.until ? `คิว ${c.until}` : 'จบเพลง' }}</td>
              </tr>
            </tbody>
          </table>
        </StagePanel>
      </template>

      <!-- MODE 2: ใบเช็กแถวพี่สตาฟ -->
      <template v-else-if="printMode === 'row'">
        <StagePanel
          class="gv-no-print"
          title="ใบเช็กแถวพี่สตาฟ (A4)"
          meta="ตารางรายชื่อ จัดอุปกรณ์ และสรุปสีประจำแถวรายคิวสำหรับสตาฟคุมแถว"
        >
          <div class="gv-controls">
            <label class="gv-field">
              <span>เลือกแถว</span>
              <select v-model="filterRowIndex" aria-label="กรองแถวสำหรับพิมพ์">
                <option value="all">ทุกแถว</option>
                <option
                  v-for="r in rowSheet?.rows ?? []"
                  :key="r.row_index"
                  :value="String(r.row_index)"
                >
                  แถว {{ r.row_label }} ({{ r.seats.length }} ที่นั่ง)
                </option>
              </select>
            </label>

            <label class="gv-field">
              <span>เลือกเพลง</span>
              <select v-model.number="filterSongId" aria-label="กรองเพลงสำหรับใบเช็กแถว">
                <option :value="0">ทุกเพลง</option>
                <option
                  v-for="s in rowSheet?.songs ?? []"
                  :key="s.song_id"
                  :value="s.song_id"
                >
                  {{ s.show_code ? `[${s.show_code}] ` : '' }}{{ s.title }}
                </option>
              </select>
            </label>

            <label class="gv-check">
              <input v-model="pageBreakPerRow" type="checkbox" />
              <span>ขึ้นหน้าใหม่ทุกแถว (A4)</span>
            </label>

            <StageButton
              variant="outline"
              size="sm"
              :disabled="rowSheetLoading || !rowSheet"
              @click="printSheet"
            >
              <i class="bi bi-printer" /> พิมพ์ใบเช็กแถว (A4)
            </StageButton>
          </div>
        </StagePanel>

        <div v-if="rowSheetLoading" class="st-panel gv-muted">กำลังโหลดข้อมูลใบเช็กแถว…</div>
        <div v-else-if="rowSheetError" class="st-panel gv-error-box">
          <div class="st-error">{{ rowSheetError }}</div>
          <p v-if="source === 'draft'" class="gv-sub">
            หากมีเพลงฉบับร่างที่คิวยังไม่สมบูรณ์ กรุณาตรวจและบันทึกแก้ไขในหน้าเพลงและท่าเชียร์ก่อนพิมพ์ฉบับร่าง
          </p>
          <div class="st-row" style="flex-wrap: wrap">
            <StageButton variant="outline" size="sm" @click="void loadRowSheet(true)">
              ลองใหม่
            </StageButton>
            <RouterLink
              v-if="source === 'draft'"
              :to="{ path: `/stand/${projectId}/songs` }"
              class="st-btn st-btn--outline st-btn--sm"
            >
              ไปแก้ไขเพลงฉบับร่าง
            </RouterLink>
            <StageButton
              v-if="source === 'draft'"
              variant="ghost"
              size="sm"
              @click="switchSource('published')"
            >
              ดูฉบับเผยแพร่ (Published)
            </StageButton>
          </div>
        </div>
        <div v-else-if="rowSheet && !filteredRows.length" class="st-panel gv-empty-box">
          ไม่มีแถวที่นั่งในผังนี้
        </div>

        <StagePanel v-else-if="rowSheet" class="gv-printable">
          <div
            v-if="source === 'draft'"
            class="gv-draft-banner"
            data-testid="gallery-draft-banner"
          >
            DRAFT — ยังไม่เผยแพร่ (ใช้สำหรับตรวจทานก่อนปล่อยให้นักเรียนเท่านั้น)
          </div>

          <div class="gv-header">
            <div>
              <h2 class="gv-title">ใบเช็กแถวพี่สตาฟ · {{ ws.layout.value.name }}</h2>
              <p class="gv-sub">
                แหล่งข้อมูลคิวสี: {{ source === 'published' ? 'ฉบับเผยแพร่ (Published)' : 'ฉบับร่าง (Draft)' }}
                · รายชื่อและอุปกรณ์ประจำมืออ่านจากข้อมูลล่าสุดในผัง · สร้างเมื่อ
                {{ formatGeneratedAt(rowSheet.generated_at) }}
              </p>
            </div>
          </div>

          <section
            v-for="row in filteredRows"
            :key="row.row_index"
            class="gv-row-block"
            :class="{ 'gv-row-break': pageBreakPerRow }"
          >
            <h3 class="gv-row-heading">
              <span>แถว {{ row.row_label }}</span>
              <span class="gv-sub">{{ row.seats.length }} ที่นั่ง</span>
            </h3>

            <!-- Part A: Roster & Packing -->
            <table class="gv-table gv-table--compact">
              <thead>
                <tr>
                  <th>ที่นั่ง</th>
                  <th>ชื่อเล่น / ชื่อ-สกุล</th>
                  <th>รหัส</th>
                  <th>อุปกรณ์ประจำมือ</th>
                  <th class="gv-check-col">เช็ก</th>
                </tr>
              </thead>
              <tbody>
                <tr v-for="seat in row.seats" :key="seat.seat_key">
                  <td class="gv-mono"><strong>{{ seat.seat_label }}</strong></td>
                  <td>
                    <template v-if="seat.member">
                      <strong>{{ seat.member.nickname || seat.member.fullname }}</strong>
                      <span
                        v-if="seat.member.nickname && seat.member.nickname !== seat.member.fullname"
                        class="gv-sub"
                      >
                        ({{ seat.member.fullname }})
                      </span>
                    </template>
                    <span v-else class="gv-hold">— ยังไม่จัดคน —</span>
                  </td>
                  <td class="gv-mono">{{ seat.member?.student_code || '—' }}</td>
                  <td>
                    <template v-if="seat.equipment.length">
                      <span
                        v-for="(eq, ei) in seat.equipment"
                        :key="ei"
                        class="gv-gear-chip"
                      >
                        มือ{{ eq.hand }} · {{ eq.item }}
                      </span>
                    </template>
                    <span v-else class="gv-hold">มือเปล่า</span>
                  </td>
                  <td class="gv-check-col">☐</td>
                </tr>
              </tbody>
            </table>

            <!-- Part B: Row Cue Color Summary per Song -->
            <div v-if="filteredRowSheetSongs.length" class="gv-row-songs">
              <div
                v-for="s in filteredRowSheetSongs"
                :key="`${row.row_index}-${s.song_id}`"
                class="gv-row-song-card"
              >
                <div class="gv-row-song-title">
                  <strong>
                    {{ s.show_code ? `[${s.show_code}] ` : '' }}{{ s.title }}
                  </strong>
                  <span class="gv-mono gv-sub">
                    {{ s.bpm }} BPM · {{ s.meter }} · {{ s.cues.length }} คิว
                  </span>
                </div>
                <table class="gv-table gv-table--compact">
                  <thead>
                    <tr>
                      <th>#</th>
                      <th>เวลา</th>
                      <th>บีต</th>
                      <th>สัญญาณ</th>
                      <th>สีที่ปรากฏในแถว {{ row.row_label }}</th>
                    </tr>
                  </thead>
                  <tbody>
                    <tr v-for="c in s.cues" :key="c.index">
                      <td class="gv-mono">{{ c.index + 1 }}</td>
                      <td class="gv-mono">{{ formatMsMmSs(c.start_ms) }}</td>
                      <td class="gv-mono">{{ c.beats }}</td>
                      <td>
                        <span class="gv-kind" :class="kindClass(c.kind)">{{ c.kind }}</span>
                        {{ c.signal }}
                      </td>
                      <td>
                        <div class="gv-swatch-list">
                          <span
                            v-for="(col, ci) in c.row_summary[String(row.row_index)] ?? []"
                            :key="ci"
                            class="gv-color-swatch"
                            :title="col"
                            :style="swatch(col)"
                          />
                          <span
                            v-if="!(c.row_summary[String(row.row_index)]?.length)"
                            class="gv-hold"
                          >
                            —
                          </span>
                        </div>
                      </td>
                    </tr>
                  </tbody>
                </table>
              </div>
            </div>
            <p v-else class="gv-hold">
              ยังไม่มีเพลงในแหล่งข้อมูล {{ source === 'published' ? 'ฉบับเผยแพร่' : 'ฉบับร่าง' }}
            </p>
          </section>
        </StagePanel>
      </template>

      <!-- MODE 3: ใบคิวพี่กลองและต้นเสียงทั้งโชว์ -->
      <template v-else>
        <StagePanel
          class="gv-no-print"
          title="ใบคิวพี่กลองและต้นเสียงทั้งโชว์ (A4)"
          meta="สรุปลำดับเพลง, BPM, จังหวะนับเข้า (count-in), คำไฮไลต์สัญญาณ และคิวกลองทั้งโชว์"
        >
          <div class="gv-controls">
            <label class="gv-field">
              <span>เลือกเพลง</span>
              <select v-model.number="filterSongId" aria-label="กรองเพลงสำหรับใบคิวพี่กลอง">
                <option :value="0">ทุกเพลงทั้งโชว์</option>
                <option
                  v-for="s in rowSheet?.songs ?? []"
                  :key="s.song_id"
                  :value="s.song_id"
                >
                  {{ s.show_code ? `[${s.show_code}] ` : '' }}{{ s.title }}
                </option>
              </select>
            </label>

            <label class="gv-check">
              <input v-model="onlyDrumCues" type="checkbox" />
              <span>เฉพาะคิวกลองและเปลี่ยนเพลง</span>
            </label>

            <StageButton
              variant="outline"
              size="sm"
              :disabled="rowSheetLoading || !rowSheet"
              @click="printSheet"
            >
              <i class="bi bi-printer" /> พิมพ์ใบคิวพี่กลอง (A4)
            </StageButton>
          </div>
        </StagePanel>

        <div v-if="rowSheetLoading" class="st-panel gv-muted">กำลังโหลดใบคิวทั้งโชว์…</div>
        <div v-else-if="rowSheetError" class="st-panel gv-error-box">
          <div class="st-error">{{ rowSheetError }}</div>
          <StageButton variant="outline" size="sm" @click="void loadRowSheet(true)">
            ลองใหม่
          </StageButton>
        </div>
        <div
          v-else-if="rowSheet && !filteredRowSheetSongs.length"
          class="st-panel gv-empty-box"
        >
          <p>
            ยังไม่มีเพลงในแหล่งข้อมูล
            <strong>{{ source === 'published' ? 'ฉบับเผยแพร่ (Published)' : 'ฉบับร่าง (Draft)' }}</strong>
          </p>
          <StageButton
            v-if="source === 'published'"
            variant="outline"
            size="sm"
            @click="switchSource('draft')"
          >
            สลับดูฉบับร่าง (Draft)
          </StageButton>
        </div>

        <StagePanel v-else-if="rowSheet" class="gv-printable">
          <div
            v-if="source === 'draft'"
            class="gv-draft-banner"
            data-testid="gallery-draft-banner"
          >
            DRAFT — ยังไม่เผยแพร่ (ใช้สำหรับตรวจทานก่อนปล่อยให้นักเรียนเท่านั้น)
          </div>

          <div class="gv-header">
            <div>
              <h2 class="gv-title">ใบคิวพี่กลองและต้นเสียงทั้งโชว์ · {{ ws.layout.value.name }}</h2>
              <p class="gv-sub">
                {{ conductorTotals.songCount }} เพลง · {{ conductorTotals.totalCues }} คิว ·
                เวลารวม {{ formatMsMmSs(conductorTotals.totalMs) }} ·
                {{ source === 'published' ? 'ฉบับเผยแพร่ (Published)' : 'ฉบับร่าง (Draft)' }} ·
                สร้างเมื่อ {{ formatGeneratedAt(rowSheet.generated_at) }}
              </p>
            </div>
          </div>

          <section
            v-for="(s, si) in filteredRowSheetSongs"
            :key="s.song_id"
            class="gv-song-block"
          >
            <div class="gv-row-heading">
              <span>
                <span class="gv-mono">{{ si + 1 }}.</span>
                <span v-if="s.show_code" class="gv-mono"> [{{ s.show_code }}]</span>
                {{ s.title }}
              </span>
              <span class="gv-mono gv-sub">
                {{ s.bpm }} BPM · {{ s.meter }} · นับเข้า {{ s.count_in_beats }} บีต ·
                รวม {{ formatMsMmSs(songDurationMs(s)) }}
              </span>
            </div>

            <table class="gv-table gv-table--compact">
              <thead>
                <tr>
                  <th>#</th>
                  <th>เวลาเริ่ม</th>
                  <th>บีต</th>
                  <th>ชนิดสัญญาณ</th>
                  <th>สัญญาณ / คำไฮไลต์</th>
                  <th>ความยาว</th>
                </tr>
              </thead>
              <tbody>
                <tr
                  v-for="c in visibleConductorCues(s)"
                  :key="c.index"
                  :class="{
                    'gv-row-move': c.kind === 'กลอง' || c.kind === 'กลองเปลี่ยนเพลง',
                  }"
                >
                  <td class="gv-mono">{{ c.index + 1 }}</td>
                  <td class="gv-mono">{{ formatMsMmSs(c.start_ms) }}</td>
                  <td class="gv-mono">{{ c.beats }}</td>
                  <td>
                    <span class="gv-kind" :class="kindClass(c.kind)">{{ c.kind }}</span>
                  </td>
                  <td>
                    <div class="gv-sig">
                      <strong>
                        <template
                          v-for="(seg, hi) in highlightLyricParts(c.signal, c.highlight)"
                          :key="hi"
                        >
                          <mark v-if="seg.highlighted">{{ seg.text }}</mark>
                          <span v-else>{{ seg.text }}</span>
                        </template>
                      </strong>
                    </div>
                    <div v-if="c.line || c.highlight" class="gv-sub">
                      <span v-if="c.line">บรรทัด {{ c.line }}</span>
                      <span v-if="c.line && c.highlight"> · </span>
                      <span v-if="c.highlight">ไฮไลต์: {{ c.highlight }}</span>
                    </div>
                  </td>
                  <td class="gv-mono">{{ (c.duration_ms / 1000).toFixed(1) }}s</td>
                </tr>
              </tbody>
            </table>
          </section>
        </StagePanel>
      </template>
    </template>
  </div>
</template>

<style scoped>
.gv-page {
  display: grid;
  gap: 14px;
}
.gv-toolbar {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
}
.gv-source-bar {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  padding: 4px 8px;
  border: 1px solid var(--st-line);
  border-radius: var(--st-r-ctl);
  background: var(--st-panel);
}
.gv-source-label {
  font-size: 12px;
  color: var(--st-text-2);
}
.gv-source-btn {
  padding: 4px 10px;
  border-radius: var(--st-r-tag);
  font-size: 12px;
  color: var(--st-text-2);
}
.gv-source-btn--active {
  background: var(--st-accent);
  color: var(--st-accent-ink);
  font-weight: 600;
}
.gv-source-btn--draft {
  background: var(--st-warn);
  color: #ffffff;
}
.gv-controls {
  display: flex;
  flex-wrap: wrap;
  align-items: flex-end;
  gap: 10px;
  margin-bottom: 12px;
}
.gv-field {
  display: grid;
  gap: 4px;
  font-size: 12px;
  color: var(--st-text-2);
}
.gv-field select {
  padding: 6px 10px;
  min-width: 200px;
}
.gv-check {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  font-size: 13px;
  color: var(--st-text-2);
  padding-bottom: 6px;
}
.gv-muted {
  font-size: 13px;
  color: var(--st-text-2);
}
.gv-empty-box,
.gv-error-box {
  display: grid;
  gap: 10px;
  justify-items: start;
  padding: 14px;
  font-size: 13px;
  color: var(--st-text-2);
}
.gv-draft-banner {
  margin-bottom: 12px;
  padding: 8px 12px;
  border-radius: var(--st-r-ctl);
  border: 2px solid var(--st-warn);
  background: #fef3c7;
  color: #92400e;
  font-size: 13px;
  font-weight: 700;
  text-align: center;
  print-color-adjust: exact;
  -webkit-print-color-adjust: exact;
}
.gv-header {
  display: flex;
  flex-wrap: wrap;
  justify-content: space-between;
  align-items: flex-start;
  gap: 10px;
  margin-bottom: 12px;
}
.gv-title {
  font-size: 18px;
  font-weight: 700;
  margin: 0;
}
.gv-sub {
  font-size: 12px;
  color: var(--st-text-2);
  margin: 2px 0 0;
}
.gv-gear {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 6px;
  font-size: 12px;
}
.gv-gear-chip {
  display: inline-block;
  padding: 2px 8px;
  margin: 1px 4px 1px 0;
  border-radius: 999px;
  background: var(--st-panel-2);
  border: 1px solid var(--st-line);
  font-size: 11px;
}
.gv-row-block,
.gv-song-block {
  margin-bottom: 18px;
  break-inside: avoid;
}
.gv-row-heading {
  display: flex;
  flex-wrap: wrap;
  justify-content: space-between;
  align-items: center;
  gap: 8px;
  font-size: 14px;
  font-weight: 700;
  margin: 0 0 8px;
  padding: 6px 10px;
  background: var(--st-panel-2);
  border: 1px solid var(--st-line);
  border-radius: var(--st-r-tag);
}
.gv-row-songs {
  margin-top: 10px;
  display: grid;
  gap: 10px;
}
.gv-row-song-card {
  border: 1px solid var(--st-line);
  border-radius: var(--st-r-ctl);
  padding: 8px;
}
.gv-row-song-title {
  display: flex;
  flex-wrap: wrap;
  justify-content: space-between;
  align-items: center;
  gap: 6px;
  font-size: 13px;
  margin-bottom: 6px;
}
.gv-table {
  width: 100%;
  border-collapse: collapse;
  font-size: 13px;
}
.gv-table--compact {
  font-size: 12px;
}
.gv-table thead {
  display: table-header-group;
}
.gv-table tr {
  break-inside: avoid;
}
.gv-table th,
.gv-table td {
  padding: 7px 8px;
  border-bottom: 1px solid var(--st-line);
  text-align: left;
  vertical-align: top;
}
.gv-table--compact th,
.gv-table--compact td {
  padding: 5px 6px;
}
.gv-table th {
  font-size: 11px;
  color: var(--st-text-2);
  background: var(--st-panel-2);
}
.gv-check-col {
  width: 44px;
  text-align: center !important;
}
.gv-row-move {
  background: #fffbeb;
  print-color-adjust: exact;
  -webkit-print-color-adjust: exact;
}
.gv-mono {
  font-family: 'JetBrains Mono', monospace;
  font-variant-numeric: tabular-nums;
}
.gv-sig {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 6px;
}
.gv-sig mark,
.gv-lyric mark {
  background: #fde047;
  color: #1f2328;
  padding: 0 2px;
  border-radius: 2px;
  print-color-adjust: exact;
  -webkit-print-color-adjust: exact;
}
.gv-kind {
  font-size: 11px;
  padding: 1px 6px;
  border-radius: 4px;
  background: var(--st-panel-2);
  border: 1px solid var(--st-line);
  white-space: nowrap;
}
.gv-kind--count {
  background: #e0e7ff;
  color: #3730a3;
}
.gv-kind--lyric {
  background: #dcfce7;
  color: #166534;
}
.gv-kind--drum {
  background: #fef3c7;
  color: #92400e;
}
.gv-kind--transition {
  background: #fee2e2;
  color: #991b1b;
}
.gv-lyric {
  font-size: 12px;
  color: var(--st-text-2);
  margin-top: 2px;
}
.gv-hold {
  color: var(--st-text-2);
  font-size: 12px;
}
.gv-until {
  font-size: 12px;
  color: var(--st-text-2);
  white-space: nowrap;
}
.gv-swatch-list {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 4px;
}
.gv-color-swatch {
  display: inline-block;
  width: 16px;
  height: 16px;
  border-radius: 3px;
  border: 1px solid rgba(0, 0, 0, 0.25);
  print-color-adjust: exact;
  -webkit-print-color-adjust: exact;
}
@page {
  size: A4 portrait;
  margin: 12mm;
}
@media print {
  .gv-no-print,
  :global(.st-sidebar),
  :global(.st-header),
  :global(.st-mobile-top),
  :global(.st-bottom-nav) {
    display: none !important;
  }
  .gv-printable {
    border: 0 !important;
    box-shadow: none !important;
    padding: 0 !important;
  }
  .gv-row-break {
    break-after: page;
  }
}
</style>
