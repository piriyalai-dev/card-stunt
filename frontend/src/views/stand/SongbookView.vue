<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import LayoutBar from '@/components/stand/LayoutBar.vue'
import LegacyCueSheetDrawer from '@/components/stand/LegacyCueSheetDrawer.vue'
import StageButton from '@/components/stand/StageButton.vue'
import StageMenu from '@/components/stand/StageMenu.vue'
import StagePanel from '@/components/stand/StagePanel.vue'
import type { StageMenuItem } from '@/components/stand/types'
import { useRehearsalWorkspace } from '@/composables/stand/useRehearsalWorkspace'
import {
  LookaheadMetronome,
  TapTempoTracker,
  describeMeter,
  type MetronomeAudioState,
} from '@/lib/stand/metronome'
import type { CompiledIssue } from '@/lib/stand/timelineCompiler'
import { StandApiError } from '@/services/stand/api'
import {
  buildLyricLineMap,
  deleteSong,
  fetchSong,
  fetchTrashedSongs,
  patchSongMeta,
  publishSong,
  reorderSongs,
  restoreSong,
  setOverviewAccess,
  type DashboardSong,
  type SongKind,
  type SongMetaPatch,
  type SongResponse,
  type SongTrashItem,
} from '@/services/stand/rehearsal'

interface EditableLyricRow {
  uid: number
  origLine: number | null
  text: string
}

const route = useRoute()
const router = useRouter()
const projectId = Number(route.params.projectId)
const ws = useRehearsalWorkspace(projectId)

// Active song selection & detail
const selectedSongId = ref<number>(0)
const songDetail = ref<(SongResponse & { layoutId: number; songId: number }) | null>(null)
const detailLoading = ref(false)
const detailError = ref('')
let songRequest = 0

// Metadata form state
const formShowCode = ref('')
const formTitle = ref('')
const formKind = ref<SongKind>('grid_timeline')
const formSubtitle = ref('')
const formNotes = ref('')
const formBpm = ref(120)
const formMeter = ref('4/4')
const formDefaultBeats = ref(16)
const formCountInBeats = ref(0)

// Lyrics row editor (tracks original 1-based line number for lyric_line_map)
let nextRowUid = 1
const originalLyrics = ref<string[]>([])
const lyricRows = ref<EditableLyricRow[]>([])
const bulkPasteMode = ref(false)
const bulkPasteText = ref('')
const orphanConfirmMsg = ref('')
const orphanRemaps = ref<Record<number, number | undefined>>({})
const lyricMapping = computed(() => buildLyricLineMap(originalLyrics.value.length, lyricRows.value))
const removedLyricLines = computed(() => lyricMapping.value.removedOrigLines)
const hasOrphanRemaps = computed(() => removedLyricLines.value.some((line) => orphanRemaps.value[line]))

// Publish warnings (non-blocking e.g. BAR_ALIGNMENT_WARNING)
const publishWarnings = ref<CompiledIssue[]>([])

const isFormDirty = computed(() => {
  const detail = songDetail.value
  if (!detail || detail.songId !== selectedSongId.value) return false
  return (
    formShowCode.value !== (detail.show_code ?? '') ||
    formTitle.value !== detail.sheet.title ||
    formKind.value !== (detail.kind ?? 'grid_timeline') ||
    formSubtitle.value !== (detail.subtitle ?? '') ||
    formNotes.value !== (detail.notes ?? '') ||
    formBpm.value !== detail.sheet.bpm ||
    formMeter.value !== detail.sheet.meter ||
    formDefaultBeats.value !== (detail.default_beats ?? 16) ||
    formCountInBeats.value !== (detail.count_in_beats ?? 0) ||
    lyricsChanged()
  )
})

const pendingNavConfirm = ref<{
  message: string
  proceed: () => void | Promise<void>
} | null>(null)
let bypassRouteGuardOnce = false

function guardDirtyNavigation(message: string, proceed: () => void | Promise<void>) {
  if (!isFormDirty.value) {
    void proceed()
    return
  }
  pendingNavConfirm.value = { message, proceed }
}

async function confirmDiscardAndProceed() {
  const pending = pendingNavConfirm.value
  pendingNavConfirm.value = null
  if (!pending) return
  bypassRouteGuardOnce = true
  try {
    await pending.proceed()
  } finally {
    bypassRouteGuardOnce = false
  }
}

async function confirmSaveAndProceed() {
  const pending = pendingNavConfirm.value
  if (!pending) return
  await ws.runAction(() => saveMeta())
  if (isFormDirty.value) return
  pendingNavConfirm.value = null
  bypassRouteGuardOnce = true
  try {
    await pending.proceed()
  } finally {
    bypassRouteGuardOnce = false
  }
}

function cancelDirtyNavigation() {
  pendingNavConfirm.value = null
}

const removeRouteGuard = router.beforeEach((to, from) => {
  if (bypassRouteGuardOnce || !isFormDirty.value) return true
  if (to.path === from.path) return true
  pendingNavConfirm.value = {
    message: 'มีการแก้ไขข้อมูลเพลงหรือเนื้อร้องที่ยังไม่บันทึก ต้องการออกจากหน้านี้หรือไม่?',
    proceed: async () => {
      await router.push(to.fullPath)
    },
  }
  return false
})

function onBeforeUnload(event: BeforeUnloadEvent) {
  if (isFormDirty.value) {
    event.preventDefault()
  }
}

// Delete confirmation
const pendingDeleteSong = ref<DashboardSong | null>(null)

// Drag reorder state
const draggingSongId = ref<number | null>(null)

// Legacy Cue Sheet Drawer state
const drawerOpen = ref(false)
const drawerSongId = ref<number>(0)

// Trash drawer state
const trashOpen = ref(false)
const trashLoading = ref(false)
const trashError = ref('')
const trashedSongs = ref<SongTrashItem[]>([])

// Tap Tempo & Web Audio Metronome
const tapTracker = new TapTempoTracker()
const tapCount = ref(0)
const metroPlaying = ref(false)
const metroAudioState = ref<MetronomeAudioState>('running')
const metroBeatLabel = ref('')
let metronome: LookaheadMetronome | null = null

const standardMeters = ['4/4', '3/4', '2/4', '6/8']
const meterOptions = computed(() =>
  standardMeters.includes(formMeter.value)
    ? standardMeters
    : [...standardMeters, formMeter.value],
)

const meterDescription = computed(() => {
  try {
    return describeMeter(formMeter.value, formBpm.value || 120)
  } catch {
    return `${formMeter.value} · ${formBpm.value} BPM`
  }
})

const songsList = computed<DashboardSong[]>(() => ws.dashboard.value?.songs ?? [])
const activeDashSong = computed(
  () => songsList.value.find((s) => s.id === selectedSongId.value) ?? null,
)

const summaryStats = computed(() => {
  const list = songsList.value
  return {
    total: list.length,
    published: list.filter((s) => s.published).length,
    unpublishedChanges: list.filter((s) => s.has_unpublished_changes).length,
  }
})

const kindLabels: Record<SongKind, string> = {
  grid_timeline: 'ไทม์ไลน์สี/คิว',
  choreography: 'ท่าเต้น',
  transition: 'ช่วงเปลี่ยนเพลง',
}

function stopMetronome() {
  metroPlaying.value = false
  metroBeatLabel.value = ''
  if (metronome) {
    metronome.stop()
  }
}

async function toggleMetronome() {
  if (metroPlaying.value) {
    stopMetronome()
    return
  }
  const bpm = Math.max(40, Math.min(240, Math.round(formBpm.value || 120)))
  if (!metronome) {
    metronome = new LookaheadMetronome({
      bpm,
      meter: formMeter.value,
      countInBeats: formCountInBeats.value,
      onTick: (tick) => {
        metroBeatLabel.value = tick.isCountIn
          ? `นับเข้า ${tick.beatIndex}`
          : `บีต ${tick.barBeatIndex + 1}`
      },
      onAudioStateChange: (s) => {
        metroAudioState.value = s
      },
    })
  } else {
    metronome.setTempo(bpm, formMeter.value)
  }
  metroPlaying.value = true
  metroAudioState.value = await metronome.start(formCountInBeats.value)
}

async function unlockMetronomeAudio() {
  if (!metronome) return
  const ok = await metronome.unlockAudio()
  if (ok) metroAudioState.value = 'running'
}

function handleTapTempo() {
  const res = tapTracker.tap()
  tapCount.value = res.tapCount
  if (res.bpm !== null) {
    formBpm.value = res.bpm
    if (metronome && metroPlaying.value) {
      metronome.setTempo(res.bpm, formMeter.value)
    }
  }
}

function resetTapTempo() {
  tapTracker.reset()
  tapCount.value = 0
}

function populateFormFromSong(detail: SongResponse) {
  formShowCode.value = detail.show_code ?? ''
  formTitle.value = detail.sheet.title
  formKind.value = detail.kind ?? 'grid_timeline'
  formSubtitle.value = detail.subtitle ?? ''
  formNotes.value = detail.notes ?? ''
  formBpm.value = detail.sheet.bpm
  formMeter.value = detail.sheet.meter
  formDefaultBeats.value = detail.default_beats ?? 16
  formCountInBeats.value = detail.count_in_beats ?? 0

  originalLyrics.value = [...detail.sheet.lyrics]
  lyricRows.value = detail.sheet.lyrics.map((text, idx) => ({
    uid: nextRowUid++,
    origLine: idx + 1,
    text,
  }))
  bulkPasteMode.value = false
  bulkPasteText.value = detail.sheet.lyrics.join('\n')
}

async function selectSong(id: number, warnings: CompiledIssue[] = []) {
  const request = ++songRequest
  const layoutId = ws.layout.value?.id
  stopMetronome()
  resetTapTempo()
  selectedSongId.value = id
  songDetail.value = null
  detailError.value = ''
  clearOrphanConfirmation()
  publishWarnings.value = []
  detailLoading.value = Boolean(id && layoutId)
  if (!id || !layoutId) return

  try {
    const r = await fetchSong(layoutId, id)
    if (request !== songRequest) return
    songDetail.value = { ...r, layoutId, songId: id }
    populateFormFromSong(r)
    publishWarnings.value = warnings
  } catch (err) {
    if (request !== songRequest) return
    detailError.value = err instanceof Error ? err.message : 'ไม่สามารถโหลดรายละเอียดเพลงได้'
  } finally {
    if (request === songRequest) detailLoading.value = false
  }
}

// ── Lyrics row operations ──────────────────────────────────────
function clearOrphanConfirmation() {
  orphanConfirmMsg.value = ''
  orphanRemaps.value = {}
}

function addLyricRow() {
  lyricRows.value.push({ uid: nextRowUid++, origLine: null, text: '' })
  clearOrphanConfirmation()
}

function moveLyricRow(idx: number, delta: number) {
  const nextIdx = idx + delta
  if (nextIdx < 0 || nextIdx >= lyricRows.value.length) return
  const rows = [...lyricRows.value]
  const [moved] = rows.splice(idx, 1)
  rows.splice(nextIdx, 0, moved!)
  lyricRows.value = rows
  clearOrphanConfirmation()
}

function removeLyricRow(idx: number) {
  lyricRows.value = lyricRows.value.filter((_, i) => i !== idx)
  clearOrphanConfirmation()
}

function applyBulkPaste() {
  const lines = bulkPasteText.value.split('\n')
  lyricRows.value = lines.map((text) => ({ uid: nextRowUid++, origLine: null, text }))
  bulkPasteMode.value = false
}

function lyricsChanged(): boolean {
  if (lyricRows.value.length !== originalLyrics.value.length) return true
  for (let i = 0; i < lyricRows.value.length; i += 1) {
    const row = lyricRows.value[i]!
    if (row.origLine !== i + 1 || row.text !== originalLyrics.value[i]) return true
  }
  return false
}

async function saveMeta(clearOrphanLineRefs = false) {
  const detail = songDetail.value
  if (!detail || detail.layoutId !== ws.layoutId.value || detail.songId !== selectedSongId.value) return
  const request = songRequest
  const title = formTitle.value.trim()
  if (!title) throw new Error('กรุณาระบุชื่อเพลง')

  const payload: SongMetaPatch = {
    version: detail.version,
    title,
    show_code: formShowCode.value.trim() || null,
    kind: formKind.value,
    subtitle: formSubtitle.value.trim() || null,
    notes: formNotes.value.trim() || null,
    bpm: Math.max(40, Math.min(240, Math.round(formBpm.value || 120))),
    meter: formMeter.value,
    default_beats: Math.max(1, Math.min(128, Math.round(formDefaultBeats.value || 16))),
    count_in_beats: Math.max(0, Math.min(64, Math.round(formCountInBeats.value || 0))),
  }

  if (lyricsChanged()) {
    const mapped = lyricMapping.value
    payload.lyrics = mapped.lyrics
    payload.lyric_line_map = { ...mapped.lyricLineMap }
    for (const line of mapped.removedOrigLines) {
      payload.lyric_line_map[line] = orphanRemaps.value[line] ?? null
    }
    if (clearOrphanLineRefs) {
      payload.clear_orphan_line_refs = true
    }
  }

  try {
    await patchSongMeta(detail.layoutId, detail.songId, payload)
    await ws.refreshDashboard()
    if (request === songRequest) await selectSong(detail.songId)
    ws.statusMsg.value = 'บันทึกข้อมูลเพลงและจังหวะแล้ว'
  } catch (err) {
    const isLyricInUse =
      (err instanceof StandApiError && err.code === 'ERR-STAND-LYRIC-LINE-IN-USE') ||
      (err instanceof Error && err.message.includes('ERR-STAND-LYRIC-LINE-IN-USE'))
    if (isLyricInUse && request === songRequest && removedLyricLines.value.length) {
      orphanConfirmMsg.value =
        err instanceof Error
          ? err.message
          : 'บรรทัดคำร้องที่ลบถูกอ้างอิงอยู่ในคิว ต้องการล้างการอ้างอิงเหล่านั้นและบันทึกต่อหรือไม่?'
      return
    }
    throw err
  }
}

async function handlePublishActive() {
  const detail = songDetail.value
  if (!detail || detail.layoutId !== ws.layoutId.value || detail.songId !== selectedSongId.value) return
  const request = songRequest
  const deps = detail.is_timeline_persisted
    ? {
        equipment_version: detail.equipment_version,
        zones_version: detail.zones_version,
        layout_updated_at: detail.layout_updated_at,
      }
    : undefined
  const res = await publishSong(detail.layoutId, detail.songId, detail.version, deps)
  await ws.refreshDashboard()
  if (request === songRequest) await selectSong(detail.songId, res.warnings)
  ws.statusMsg.value = res.warnings?.length
    ? `เผยแพร่แล้ว (มีคำเตือน ${res.warnings.length} รายการ)`
    : 'เผยแพร่เพลงแล้ว'
}

async function handleToggleOverview() {
  if (!ws.layout.value || !activeDashSong.value) return
  await setOverviewAccess(
    ws.layout.value.id,
    activeDashSong.value.id,
    !activeDashSong.value.overview_enabled,
  )
  await ws.refreshDashboard()
}

// ── Setlist reorder (↑/↓ & Drag-and-drop) ──────────────────────
async function reorderByMove(targetId: number, delta: number) {
  if (!ws.layout.value) return
  const ids = songsList.value.map((s) => s.id)
  const prev = [...ids]
  const idx = ids.indexOf(targetId)
  const next = idx + delta
  if (idx < 0 || next < 0 || next >= ids.length) return
  ids.splice(idx, 1)
  ids.splice(next, 0, targetId)
  await reorderSongs(ws.layout.value.id, ids, prev)
  await ws.refreshDashboard()
  ws.statusMsg.value = 'บันทึกลำดับเพลงแล้ว'
}

async function handleDropSong(targetSongId: number) {
  const draggedId = draggingSongId.value
  draggingSongId.value = null
  if (!ws.layout.value || !draggedId || draggedId === targetSongId) return
  const ids = songsList.value.map((s) => s.id)
  const prev = [...ids]
  const fromIdx = ids.indexOf(draggedId)
  const toIdx = ids.indexOf(targetSongId)
  if (fromIdx < 0 || toIdx < 0) return
  ids.splice(fromIdx, 1)
  ids.splice(toIdx, 0, draggedId)
  await reorderSongs(ws.layout.value.id, ids, prev)
  await ws.refreshDashboard()
  ws.statusMsg.value = 'บันทึกลำดับเพลงแล้ว'
}

// ── Soft Delete & Trash Restore ────────────────────────────────
async function confirmDeleteSong() {
  const target = pendingDeleteSong.value
  if (!target || !ws.layout.value) return
  await deleteSong(ws.layout.value.id, target.id, target.version)
  pendingDeleteSong.value = null
  if (selectedSongId.value === target.id) {
    await selectSong(0)
  }
  await ws.refreshDashboard()
  const first = songsList.value[0]
  if (first && !selectedSongId.value) {
    await selectSong(first.id)
  }
  ws.statusMsg.value = `ย้ายเพลง "${target.title}" ลงถังขยะแล้ว`
}

async function loadTrash() {
  if (!ws.layout.value) return
  trashLoading.value = true
  trashError.value = ''
  try {
    trashedSongs.value = await fetchTrashedSongs(ws.layout.value.id)
  } catch (err) {
    trashError.value = err instanceof Error ? err.message : 'ไม่สามารถโหลดถังขยะได้'
  } finally {
    trashLoading.value = false
  }
}

function openTrashDrawer() {
  trashOpen.value = true
  void loadTrash()
}

async function handleRestoreSong(item: SongTrashItem) {
  if (!ws.layout.value) return
  await restoreSong(ws.layout.value.id, item.id, item.version)
  await loadTrash()
  await ws.refreshDashboard()
  ws.statusMsg.value = `กู้คืน "${item.title}" เป็นฉบับร่างแล้ว (ต้องกดเผยแพร่ใหม่เพื่อให้เด็กเห็น)`
}

// ── Studio Navigation & Legacy Drawer Handlers ─────────────────
function openInStudio(songId: number) {
  guardDirtyNavigation(
    'มีการแก้ไขข้อมูลเพลงที่ยังไม่บันทึก ต้องการเปิด Studio โดยไม่บันทึกข้อมูลเพลงในหน้านี้หรือไม่?',
    () => {
      stopMetronome()
      const layoutId = ws.layoutId.value
      void router.push({
        name: 'stand-studio',
        params: { projectId: String(projectId), songId: String(songId) },
        query: layoutId > 0 ? { layout: String(layoutId) } : undefined,
      })
    },
  )
}

function openLegacyDrawer(songId: number) {
  guardDirtyNavigation(
    'มีการแก้ไขข้อมูลเพลงที่ยังไม่บันทึก ต้องการเปิดหน้าแก้ไขคิวเดิมโดยไม่บันทึกข้อมูลเพลงหรือไม่?',
    () => {
      stopMetronome()
      drawerSongId.value = songId
      drawerOpen.value = true
    },
  )
}

const extraMenuItems = computed<StageMenuItem[]>(() => [
  {
    label: 'สร้างเพลงรูปแบบเดิม',
    icon: 'bi-table',
    onClick: () => openLegacyDrawer(0),
  },
])

async function applyLegacyQueryParam() {
  const qLayout = Number(route.query.layout) || 0
  const qLegacySong = Number(route.query.legacySong) || 0
  if (qLayout > 0 && ws.layouts.value.some((l) => l.id === qLayout) && ws.layoutId.value !== qLayout) {
    await ws.selectLayout(qLayout)
  }
  if (qLegacySong > 0) {
    if (songsList.value.some((s) => s.id === qLegacySong)) {
      await selectSong(qLegacySong)
    }
    openLegacyDrawer(qLegacySong)
    const nextQuery = { ...route.query }
    delete nextQuery.legacySong
    delete nextQuery.layout
    await router.replace({ name: 'stand-songs', params: route.params, query: nextQuery })
  }
}

async function handleDrawerSaved(savedId: number) {
  await ws.refreshDashboard()
  await selectSong(savedId)
}

async function handleDrawerPublished(publishedId: number) {
  await ws.refreshDashboard()
  await selectSong(publishedId)
}

watch([formBpm, formMeter], ([bpm, meter]) => {
  if (metronome && metroPlaying.value) {
    metronome.setTempo(bpm || 120, meter)
  }
})

watch(
  () => route.query.legacySong,
  (val) => {
    if (Number(val) > 0 && ws.layout.value) {
      void ws.runAction(applyLegacyQueryParam)
    }
  },
)

onMounted(() => {
  window.addEventListener('beforeunload', onBeforeUnload)
  const preferredLayout = Number(route.query.layout) || 0
  void ws.runAction(async () => {
    await ws.ensureLoaded(false, preferredLayout)
    if (Number(route.query.legacySong) > 0) {
      await applyLegacyQueryParam()
      return
    }
    const first = songsList.value[0]
    if (first && !selectedSongId.value) {
      await selectSong(first.id)
    }
  })
})

onBeforeUnmount(() => {
  removeRouteGuard()
  window.removeEventListener('beforeunload', onBeforeUnload)
  songRequest += 1
  stopMetronome()
  if (metronome) {
    metronome.dispose()
    metronome = null
  }
})
</script>

<template>
  <div class="sb-page">
    <LayoutBar
      :layouts="ws.layouts.value"
      :layout-id="ws.layoutId.value"
      :busy="ws.busy.value"
      :status-msg="ws.statusMsg.value"
      :error-msg="ws.errorMsg.value"
      :can-create-layout="ws.canManageDesign.value"
      @select-layout="
        (id) =>
          guardDirtyNavigation(
            'มีการแก้ไขข้อมูลเพลงที่ยังไม่บันทึก ต้องการสลับผังโดยไม่บันทึกหรือไม่?',
            () =>
              ws.runAction(async () => {
                await selectSong(0)
                await ws.selectLayout(id)
                const first = ws.dashboard.value?.songs[0]
                if (first) await selectSong(first.id)
              }),
          )
      "
      @create-layout="
        (p) =>
          guardDirtyNavigation(
            'มีการแก้ไขข้อมูลเพลงที่ยังไม่บันทึก ต้องการสร้างผังใหม่โดยไม่บันทึกหรือไม่?',
            () =>
              ws.runAction(async () => {
                await selectSong(0)
                await ws.addLayout(p)
              }),
          )
      "
    />

    <template v-if="ws.layout.value && ws.dashboard.value">
      <!-- Top Summary & Actions -->
      <StagePanel>
        <div class="sb-summary-bar">
          <div class="sb-stats">
            <span>ทั้งหมด <strong>{{ summaryStats.total }}</strong> เพลง</span>
            <span>เผยแพร่แล้ว <strong>{{ summaryStats.published }}</strong> เพลง</span>
            <span v-if="summaryStats.unpublishedChanges > 0" class="sb-pill sb-pill--warn">
              มีร่างใหม่ {{ summaryStats.unpublishedChanges }} เพลง
            </span>
          </div>
          <div class="sb-top-actions">
            <StageButton variant="outline" size="sm" @click="openTrashDrawer">
              <i class="bi bi-trash" aria-hidden="true" /> ถังขยะ
            </StageButton>
            <StageButton
              size="sm"
              :disabled="!ws.canEditRehearsal.value"
              @click="openInStudio(0)"
            >
              + เพิ่มเพลง
            </StageButton>
            <StageMenu
              v-if="ws.canEditRehearsal.value"
              label="ตัวเลือกเพิ่มเติม"
              :items="extraMenuItems"
            />
          </div>
        </div>
      </StagePanel>

      <!-- Unsaved Song Guard Banner -->
      <div v-if="pendingNavConfirm" class="sb-confirm-bar" role="alertdialog" aria-label="ยืนยันการละทิ้งการแก้ไขเพลง">
        <span>{{ pendingNavConfirm.message }}</span>
        <div class="sb-btn-group">
          <StageButton variant="outline" size="sm" @click="cancelDirtyNavigation">
            อยู่หน้านี้ต่อ
          </StageButton>
          <StageButton variant="outline" size="sm" :disabled="ws.busy.value" @click="confirmDiscardAndProceed">
            ละทิ้งการแก้ไข
          </StageButton>
          <StageButton size="sm" :disabled="ws.busy.value" @click="confirmSaveAndProceed">
            บันทึกก่อน
          </StageButton>
        </div>
      </div>

      <!-- Delete Confirmation Banner -->
      <div v-if="pendingDeleteSong" class="sb-confirm-bar">
        <span>
          ยืนยันย้ายเพลง <strong>{{ pendingDeleteSong.title }}</strong> ลงถังขยะ?
          <template v-if="pendingDeleteSong.published">
            (ฉบับเผยแพร่จะถูกล้างทันที และต้องเผยแพร่ใหม่หลังกู้คืน)
          </template>
        </span>
        <div class="sb-btn-group">
          <StageButton variant="outline" size="sm" @click="pendingDeleteSong = null">
            ยกเลิก
          </StageButton>
          <StageButton size="sm" :disabled="ws.busy.value" @click="ws.runAction(confirmDeleteSong)">
            ยืนยันลบลงถังขยะ
          </StageButton>
        </div>
      </div>

      <!-- Main 2-Column Split: Setlist | Metadata + Tempo + Lyrics -->
      <div class="sb-split">
        <!-- Left: Clean Setlist -->
        <StagePanel title="ลำดับเพลง (Setlist)" meta="ลากวางหรือใช้ปุ่ม ↑/↓ เพื่อจัดลำดับการแสดง">
          <div v-if="songsList.length" class="sb-setlist">
            <div
              v-for="(s, idx) in songsList"
              :key="s.id"
              class="sb-song-row"
              :class="{ 'sb-song-row--active': s.id === selectedSongId }"
              :draggable="ws.canEditRehearsal.value"
              @dragstart="draggingSongId = s.id"
              @dragover.prevent
              @drop.prevent="ws.runAction(() => handleDropSong(s.id))"
              @click="
                guardDirtyNavigation(
                  'มีการแก้ไขข้อมูลเพลงที่ยังไม่บันทึก ต้องการสลับไปเพลงอื่นโดยไม่บันทึกหรือไม่?',
                  () => selectSong(s.id),
                )
              "
            >
              <div class="sb-song-main">
                <div class="sb-song-head">
                  <span class="sb-code">{{ s.show_code || (s.order_index ?? idx) + 1 }}</span>
                  <strong class="sb-song-title">{{ s.title }}</strong>
                </div>
                <div class="sb-song-meta">
                  <span>{{ kindLabels[s.kind ?? 'grid_timeline'] }}</span>
                  <span class="sb-mono">{{ s.bpm ?? 120 }} BPM · {{ s.meter ?? '4/4' }}</span>
                  <span v-if="(s.count_in_beats ?? 0) > 0" class="sb-mono">
                    นับเข้า {{ s.count_in_beats }}
                  </span>
                  <span
                    class="sb-pill"
                    :class="
                      s.published
                        ? s.has_unpublished_changes
                          ? 'sb-pill--warn'
                          : 'sb-pill--pub'
                        : 'sb-pill--draft'
                    "
                  >
                    {{
                      s.published
                        ? s.has_unpublished_changes
                          ? 'มีร่างใหม่'
                          : 'เผยแพร่แล้ว'
                        : 'ร่าง'
                    }}
                  </span>
                  <span v-if="!s.is_timeline_persisted" class="sb-pill sb-pill--mode">
                    เพลงรูปแบบเดิม
                  </span>
                </div>
              </div>

              <div class="sb-song-controls" @click.stop>
                <button
                  type="button"
                  class="st-btn st-btn--ghost st-btn--sm"
                  :disabled="!ws.canEditRehearsal.value || idx === 0 || ws.busy.value"
                  aria-label="เลื่อนขึ้น"
                  @click="ws.runAction(() => reorderByMove(s.id, -1))"
                >
                  ↑
                </button>
                <button
                  type="button"
                  class="st-btn st-btn--ghost st-btn--sm"
                  :disabled="!ws.canEditRehearsal.value || idx === songsList.length - 1 || ws.busy.value"
                  aria-label="เลื่อนลง"
                  @click="ws.runAction(() => reorderByMove(s.id, 1))"
                >
                  ↓
                </button>
                <StageButton
                  v-if="!s.is_timeline_persisted"
                  variant="outline"
                  size="sm"
                  @click="openLegacyDrawer(s.id)"
                >
                  เปิดตารางคิวเดิม
                </StageButton>
                <StageButton
                  size="sm"
                  @click="openInStudio(s.id)"
                >
                  ออกแบบท่าเชียร์
                </StageButton>
                <button
                  v-if="ws.canEditRehearsal.value"
                  type="button"
                  class="st-btn st-btn--ghost st-btn--sm"
                  aria-label="ลบลงถังขยะ"
                  @click="pendingDeleteSong = s"
                >
                  <i class="bi bi-trash" aria-hidden="true" />
                </button>
              </div>
            </div>
          </div>
          <p v-else class="sb-empty">
            ยังไม่มีเพลงในผังนี้ กด "+ เพิ่มเพลง" เพื่อเริ่มต้นออกแบบท่าเชียร์
          </p>
        </StagePanel>

        <!-- Right: Song Metadata, Tempo/Metronome & Lyrics -->
        <div class="sb-detail-col">
          <StagePanel v-if="detailLoading" title="ข้อมูลเพลง">
            <p class="sb-empty">กำลังโหลดข้อมูลเพลง…</p>
          </StagePanel>

          <StagePanel v-else-if="detailError" title="ข้อมูลเพลง">
            <div class="st-error">{{ detailError }}</div>
          </StagePanel>

          <StagePanel v-else-if="!songDetail || !activeDashSong" title="ข้อมูลเพลง">
            <p class="sb-empty">เลือกเพลงจากรายการทางซ้ายเพื่อตั้งค่าหัวเพลง จังหวะ และเนื้อร้อง</p>
          </StagePanel>

          <template v-else>
            <StagePanel
              title="ตั้งค่าเพลงและจังหวะ"
              meta="ตั้งค่าชื่อเพลง สัดส่วนจังหวะ จังหวะนับเข้า และเนื้อร้องที่ใช้ร่วมกับ Studio"
            >
              <template #actions>
                <div class="sb-btn-group">
                  <StageButton
                    v-if="!songDetail.is_timeline_persisted"
                    variant="outline"
                    size="sm"
                    @click="openLegacyDrawer(activeDashSong.id)"
                  >
                    เปิดตารางคิวเดิม
                  </StageButton>
                  <StageButton
                    variant="outline"
                    size="sm"
                    @click="openInStudio(activeDashSong.id)"
                  >
                    ออกแบบท่าเชียร์
                  </StageButton>
                  <StageButton
                    size="sm"
                    :disabled="!ws.canEditRehearsal.value || ws.busy.value"
                    @click="ws.runAction(() => saveMeta(false))"
                  >
                    บันทึกข้อมูลเพลง
                  </StageButton>
                </div>
              </template>

              <div v-if="songDetail.timeline_upgrade_blocker" class="sb-confirm-bar" style="margin-bottom: 10px">
                <span>
                  <strong>เพลงนี้ยังคงใช้ตารางคิวเดิม:</strong>
                  {{ songDetail.timeline_upgrade_blocker.message }}
                </span>
                <StageButton
                  variant="outline"
                  size="sm"
                  @click="openLegacyDrawer(activeDashSong.id)"
                >
                  เปิดตารางคิวเดิม
                </StageButton>
              </div>

              <div class="sb-grid">
                <label class="sb-field sb-w-sm">
                  <span>รหัสลำดับโชว์</span>
                  <input
                    v-model="formShowCode"
                    type="text"
                    placeholder="เช่น 01, 14-15"
                    :disabled="!ws.canEditRehearsal.value"
                  />
                </label>
                <label class="sb-field sb-grow">
                  <span>ชื่อเพลง</span>
                  <input
                    v-model="formTitle"
                    type="text"
                    placeholder="ชื่อเพลง"
                    :disabled="!ws.canEditRehearsal.value"
                  />
                </label>
                <label class="sb-field">
                  <span>ประเภทเพลง</span>
                  <select v-model="formKind" :disabled="!ws.canEditRehearsal.value">
                    <option value="grid_timeline">ไทม์ไลน์สี/คิว</option>
                    <option value="choreography">ท่าเต้น</option>
                    <option value="transition">ช่วงเปลี่ยนเพลง</option>
                  </select>
                </label>
              </div>

              <div class="sb-grid" style="margin-top: 8px">
                <label class="sb-field sb-grow">
                  <span>คำอธิบายสั้น</span>
                  <input
                    v-model="formSubtitle"
                    type="text"
                    placeholder="เช่น ท่อนเปิดงาน / จบช่วงพัก"
                    :disabled="!ws.canEditRehearsal.value"
                  />
                </label>
                <label class="sb-field sb-w-sm">
                  <span>บีตเริ่มต้น/คิว</span>
                  <input
                    v-model.number="formDefaultBeats"
                    type="number"
                    min="1"
                    max="128"
                    :disabled="!ws.canEditRehearsal.value"
                  />
                </label>
              </div>

              <label class="sb-field" style="margin-top: 8px">
                <span>โน้ตสำหรับทีมซ้อม</span>
                <textarea
                  v-model="formNotes"
                  rows="2"
                  placeholder="บันทึกข้อควรระวังหรือสัญญาณกลอง..."
                  :disabled="!ws.canEditRehearsal.value"
                />
              </label>

              <!-- Tempo, Meter, Count-in, Tap Tempo & Metronome -->
              <div class="sb-tempo-box">
                <div class="sb-grid">
                  <label class="sb-field sb-w-sm">
                    <span>BPM (40–240)</span>
                    <input
                      v-model.number="formBpm"
                      type="number"
                      min="40"
                      max="240"
                      :disabled="!ws.canEditRehearsal.value"
                    />
                  </label>
                  <label class="sb-field sb-w-sm">
                    <span>สัดส่วนจังหวะ</span>
                    <select v-model="formMeter" :disabled="!ws.canEditRehearsal.value">
                      <option v-for="m in meterOptions" :key="m" :value="m">{{ m }}</option>
                    </select>
                  </label>
                  <label class="sb-field sb-w-sm">
                    <span>จังหวะนับเข้าก่อนเริ่ม</span>
                    <input
                      v-model.number="formCountInBeats"
                      type="number"
                      min="0"
                      max="64"
                      :disabled="!ws.canEditRehearsal.value"
                    />
                  </label>
                </div>

                <p class="sb-meter-hint">
                  {{ meterDescription }} · จังหวะนับเข้าก่อนบีต 0 ไม่เลื่อนเวลาคลิปบนไทม์ไลน์
                </p>

                <div class="sb-tempo-tools">
                  <StageButton
                    variant="outline"
                    size="sm"
                    :disabled="!ws.canEditRehearsal.value"
                    @click="handleTapTempo"
                  >
                    เคาะจังหวะ (Tap Tempo)
                    <template v-if="tapCount > 0"> · {{ tapCount }} ครั้ง</template>
                  </StageButton>
                  <StageButton v-if="tapCount > 0" variant="ghost" size="sm" @click="resetTapTempo">
                    ล้างการเคาะ
                  </StageButton>
                  <StageButton variant="outline" size="sm" @click="toggleMetronome">
                    {{ metroPlaying ? '⏹ หยุดเมโทรนอม' : '🎵 ทดลองฟังเมโทรนอม' }}
                  </StageButton>
                  <span v-if="metroBeatLabel" class="sb-mono sb-beat-pill">{{ metroBeatLabel }}</span>
                  <StageButton
                    v-if="metroPlaying && metroAudioState === 'suspended'"
                    variant="outline"
                    size="sm"
                    @click="unlockMetronomeAudio"
                  >
                    🔇 แตะเพื่อเปิดเสียงเคาะจังหวะ
                  </StageButton>
                </div>
              </div>
            </StagePanel>

            <!-- Lyrics Editor with lyric_line_map -->
            <StagePanel
              title="บรรณาธิการเนื้อร้อง"
              meta="สลับ แก้ไข หรือเพิ่มบรรทัดพร้อมอัปเดตตัวชี้คิวอัตโนมัติ"
            >
              <template #actions>
                <div class="sb-btn-group">
                  <StageButton
                    v-if="originalLyrics.length === 0"
                    variant="ghost"
                    size="sm"
                    :disabled="!ws.canEditRehearsal.value"
                    @click="bulkPasteMode = !bulkPasteMode"
                  >
                    {{ bulkPasteMode ? 'กลับมุมมองแถว' : 'วางข้อความหลายบรรทัด' }}
                  </StageButton>
                  <StageButton
                    variant="outline"
                    size="sm"
                    :disabled="!ws.canEditRehearsal.value"
                    @click="addLyricRow"
                  >
                    + เพิ่มบรรทัด
                  </StageButton>
                </div>
              </template>

              <div v-if="orphanConfirmMsg" class="sb-confirm-bar">
                <div class="st-stack">
                  <span>{{ orphanConfirmMsg }}</span>
                  <template v-if="lyricRows.length">
                    <label v-for="line in removedLyricLines" :key="line" class="sb-field">
                      <span>บรรทัดเดิม {{ line }}: {{ originalLyrics[line - 1] }}</span>
                      <select
                        v-model.number="orphanRemaps[line]"
                        :aria-label="`บรรทัดปลายทางสำหรับบรรทัดเดิม ${line}`"
                        :disabled="!ws.canEditRehearsal.value || ws.busy.value"
                      >
                        <option :value="undefined">เลือกบรรทัดปลายทาง</option>
                        <option v-for="(row, index) in lyricRows" :key="row.uid" :value="index + 1">
                          {{ index + 1 }}. {{ row.text }}
                        </option>
                      </select>
                    </label>
                  </template>
                </div>
                <div class="sb-btn-group">
                  <StageButton variant="outline" size="sm" @click="clearOrphanConfirmation">
                    ยกเลิก
                  </StageButton>
                  <StageButton
                    v-if="hasOrphanRemaps"
                    size="sm"
                    :disabled="!ws.canEditRehearsal.value || ws.busy.value"
                    @click="ws.runAction(() => saveMeta())"
                  >
                    บันทึกและย้ายการอ้างอิง
                  </StageButton>
                  <StageButton
                    size="sm"
                    :disabled="!ws.canEditRehearsal.value || ws.busy.value"
                    @click="ws.runAction(() => saveMeta(true))"
                  >
                    {{ hasOrphanRemaps ? 'บันทึกและล้างการอ้างอิงที่ไม่ได้ย้าย' : 'ยืนยันบันทึกและล้างการอ้างอิงบรรทัดที่ลบ' }}
                  </StageButton>
                </div>
              </div>

              <div v-if="bulkPasteMode" class="sb-bulk">
                <textarea
                  v-model="bulkPasteText"
                  rows="5"
                  placeholder="วางเนื้อเพลง 1 วรรคต่อ 1 บรรทัด"
                />
                <StageButton size="sm" @click="applyBulkPaste">นำเข้าเป็นรายการแถว</StageButton>
              </div>

              <div v-else-if="lyricRows.length" class="sb-lyrics-list">
                <div v-for="(row, idx) in lyricRows" :key="row.uid" class="sb-lyric-row">
                  <span class="sb-mono sb-lyric-no">{{ idx + 1 }}</span>
                  <input
                    v-model="row.text"
                    type="text"
                    class="sb-lyric-input"
                    :disabled="!ws.canEditRehearsal.value"
                  />
                  <button
                    type="button"
                    class="st-btn st-btn--ghost st-btn--sm"
                    :disabled="!ws.canEditRehearsal.value || idx === 0"
                    :aria-label="`เลื่อนบรรทัด ${idx + 1} ขึ้น`"
                    @click="moveLyricRow(idx, -1)"
                  >
                    ↑
                  </button>
                  <button
                    type="button"
                    class="st-btn st-btn--ghost st-btn--sm"
                    :disabled="!ws.canEditRehearsal.value || idx === lyricRows.length - 1"
                    :aria-label="`เลื่อนบรรทัด ${idx + 1} ลง`"
                    @click="moveLyricRow(idx, 1)"
                  >
                    ↓
                  </button>
                  <button
                    type="button"
                    class="st-btn st-btn--ghost st-btn--sm"
                    :disabled="!ws.canEditRehearsal.value"
                    :aria-label="`ลบบรรทัด ${idx + 1}`"
                    @click="removeLyricRow(idx)"
                  >
                    ×
                  </button>
                </div>
              </div>
              <p v-else class="sb-empty">ยังไม่มีเนื้อร้อง กด "+ เพิ่มบรรทัด" เพื่อเพิ่ม</p>
            </StagePanel>

            <!-- Publish & Overview Control -->
            <StagePanel title="การเผยแพร่และการดูภาพรวม">
              <div class="sb-pub-bar">
                <div class="sb-pub-status">
                  <span
                    class="sb-pill"
                    :class="activeDashSong.published ? 'sb-pill--pub' : 'sb-pill--draft'"
                  >
                    {{ activeDashSong.published ? 'เผยแพร่แล้ว' : 'ยังไม่เผยแพร่' }}
                  </span>
                  <span v-if="activeDashSong.has_unpublished_changes" class="sb-pill sb-pill--warn">
                    มีฉบับร่างใหม่กว่าที่เด็กเห็น
                  </span>
                </div>
                <StageButton
                  :disabled="!ws.canEditRehearsal.value || ws.busy.value"
                  @click="ws.runAction(handlePublishActive)"
                >
                  เผยแพร่เพลงนี้
                </StageButton>
              </div>

              <label v-if="activeDashSong.published" class="sb-overview-toggle">
                <input
                  type="checkbox"
                  :checked="activeDashSong.overview_enabled"
                  :disabled="!ws.canEditRehearsal.value || ws.busy.value"
                  @change="ws.runAction(handleToggleOverview)"
                />
                เด็กดูภาพรวมทั้งแสตนของเพลงนี้ได้
              </label>

              <div v-if="publishWarnings.length" class="sb-warnings">
                <strong>คำเตือนหลังเผยแพร่ (ไม่บล็อกการเผยแพร่):</strong>
                <ul>
                  <li v-for="(w, i) in publishWarnings" :key="i">{{ w.message }}</li>
                </ul>
              </div>
            </StagePanel>
          </template>
        </div>
      </div>

      <!-- Legacy Cue Sheet Drawer (Continuity Bridge) -->
      <LegacyCueSheetDrawer
        :open="drawerOpen"
        :layout="ws.layout.value"
        :dashboard="ws.dashboard.value"
        :song-id="drawerSongId"
        :can-edit="ws.canEditRehearsal.value"
        @close="drawerOpen = false"
        @saved="handleDrawerSaved"
        @published="handleDrawerPublished"
      />

      <!-- Trash Drawer -->
      <div v-if="trashOpen" class="sb-modal-bg" role="dialog" aria-modal="true" aria-label="ถังขยะเพลง">
        <div class="sb-modal">
          <header class="sb-modal-head">
            <h3>ถังขยะเพลง (กู้คืนฉบับร่าง)</h3>
            <button
              type="button"
              class="st-btn st-btn--ghost st-btn--sm"
              aria-label="ปิดถังขยะ"
              @click="trashOpen = false"
            >
              ×
            </button>
          </header>
          <div class="sb-modal-body">
            <p v-if="trashLoading" class="sb-empty">กำลังโหลดรายการถังขยะ…</p>
            <div v-else-if="trashError" class="st-error">{{ trashError }}</div>
            <div v-else-if="trashedSongs.length" class="sb-trash-list">
              <div v-for="item in trashedSongs" :key="item.id" class="sb-trash-row">
                <div>
                  <span v-if="item.show_code" class="sb-code">{{ item.show_code }}</span>
                  <strong>{{ item.title }}</strong>
                  <div class="sb-trash-date">ลบเมื่อ {{ item.deleted_at }}</div>
                </div>
                <StageButton
                  size="sm"
                  variant="outline"
                  :disabled="!ws.canEditRehearsal.value || ws.busy.value"
                  @click="ws.runAction(() => handleRestoreSong(item))"
                >
                  กู้คืน
                </StageButton>
              </div>
            </div>
            <p v-else class="sb-empty">ถังขยะว่างเปล่า</p>
          </div>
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
.sb-summary-bar,
.sb-pub-bar {
  display: flex;
  flex-wrap: wrap;
  justify-content: space-between;
  align-items: center;
  gap: 10px;
}
.sb-stats,
.sb-top-actions,
.sb-btn-group,
.sb-pub-status {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 8px;
  font-size: 13px;
}
.sb-confirm-bar {
  display: flex;
  flex-wrap: wrap;
  justify-content: space-between;
  align-items: center;
  gap: 10px;
  padding: 10px 12px;
  border-radius: 8px;
  background: #fef3c7;
  color: #92400e;
  font-size: 13px;
}
.sb-split {
  display: grid;
  grid-template-columns: minmax(320px, 1fr) minmax(360px, 1.3fr);
  gap: 14px;
  align-items: start;
}
@media (max-width: 960px) {
  .sb-split {
    grid-template-columns: 1fr;
  }
}
.sb-detail-col {
  display: grid;
  gap: 14px;
}
.sb-setlist {
  display: grid;
  gap: 8px;
}
.sb-song-row {
  display: flex;
  flex-wrap: wrap;
  justify-content: space-between;
  align-items: center;
  gap: 8px;
  padding: 10px;
  border: 1px solid var(--st-line);
  border-radius: 8px;
  background: var(--st-panel);
  cursor: pointer;
}
.sb-song-row--active {
  border-color: var(--st-accent);
  background: #fef2f2;
}
.sb-song-main {
  display: grid;
  gap: 4px;
  min-width: 0;
}
.sb-song-head {
  display: flex;
  align-items: center;
  gap: 6px;
}
.sb-song-title {
  font-size: 14px;
}
.sb-code {
  display: inline-flex;
  align-items: center;
  padding: 1px 6px;
  border-radius: 4px;
  background: var(--st-panel-2);
  font-family: 'JetBrains Mono', monospace;
  font-size: 11px;
  font-weight: 700;
}
.sb-song-meta {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 6px;
  font-size: 11px;
  color: var(--st-text-2);
}
.sb-song-controls {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 4px;
}
.sb-pill {
  padding: 2px 7px;
  border-radius: 999px;
  font-size: 11px;
  font-weight: 600;
}
.sb-pill--pub {
  background: #dcfce7;
  color: #166534;
}
.sb-pill--draft {
  background: var(--st-panel-2);
  color: var(--st-text-2);
}
.sb-pill--warn {
  background: #fef3c7;
  color: #92400e;
}
.sb-pill--mode {
  background: #eff6ff;
  color: #1d4ed8;
}
.sb-grid {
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
.sb-w-sm {
  width: 130px;
}
.sb-tempo-box {
  margin-top: 12px;
  padding-top: 12px;
  border-top: 1px solid var(--st-line);
  display: grid;
  gap: 8px;
}
.sb-meter-hint {
  margin: 0;
  font-size: 12px;
  color: var(--st-text-2);
}
.sb-tempo-tools {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 8px;
}
.sb-mono {
  font-family: 'JetBrains Mono', monospace;
  font-variant-numeric: tabular-nums;
}
.sb-beat-pill {
  padding: 2px 8px;
  border-radius: 999px;
  background: var(--st-panel-2);
  font-size: 12px;
  font-weight: 700;
}
.sb-lyrics-list {
  display: grid;
  gap: 6px;
}
.sb-lyric-row {
  display: flex;
  align-items: center;
  gap: 6px;
}
.sb-lyric-no {
  width: 24px;
  text-align: right;
  font-size: 12px;
  color: var(--st-text-2);
}
.sb-lyric-input {
  flex: 1;
  padding: 6px 8px;
  font-size: 13px;
}
.sb-bulk {
  display: grid;
  gap: 8px;
}
.sb-bulk textarea {
  padding: 8px;
  font-size: 13px;
}
.sb-overview-toggle {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  margin-top: 10px;
  font-size: 13px;
  cursor: pointer;
}
.sb-warnings {
  margin-top: 10px;
  padding: 8px 10px;
  border-radius: 8px;
  background: #fef3c7;
  color: #92400e;
  font-size: 12px;
}
.sb-warnings ul {
  margin: 4px 0 0;
  padding-left: 18px;
}
.sb-empty {
  margin: 4px 0;
  font-size: 12px;
  color: var(--st-text-3);
}
.sb-modal-bg {
  position: fixed;
  inset: 0;
  z-index: 65;
  background: rgba(15, 23, 42, 0.5);
  display: flex;
  justify-content: flex-end;
}
.sb-modal {
  width: min(460px, 100vw);
  height: 100%;
  background: var(--st-bg);
  display: flex;
  flex-direction: column;
  box-shadow: -6px 0 24px rgba(0, 0, 0, 0.25);
}
.sb-modal-head {
  display: flex;
  justify-content: space-between;
  align-items: center;
  padding: 12px 16px;
  background: var(--st-panel);
  border-bottom: 1px solid var(--st-line);
}
.sb-modal-head h3 {
  margin: 0;
  font-size: 15px;
}
.sb-modal-body {
  flex: 1;
  overflow-y: auto;
  padding: 14px 16px;
}
.sb-trash-list {
  display: grid;
  gap: 8px;
}
.sb-trash-row {
  display: flex;
  justify-content: space-between;
  align-items: center;
  gap: 10px;
  padding: 10px;
  border: 1px solid var(--st-line);
  border-radius: 8px;
  background: var(--st-panel);
}
.sb-trash-date {
  font-size: 11px;
  color: var(--st-text-3);
  margin-top: 2px;
}
</style>
