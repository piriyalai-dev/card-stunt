<script setup lang="ts">
import { computed, nextTick, onBeforeUnmount, onMounted, ref, shallowRef, watch } from 'vue'
import { onBeforeRouteLeave, onBeforeRouteUpdate, useRoute, useRouter } from 'vue-router'
import RehearsalSeatGrid from '@/components/stand/RehearsalSeatGrid.vue'
import StageButton from '@/components/stand/StageButton.vue'
import StudioAssetBin, { type StudioMovePreset } from '@/components/stand/studio/StudioAssetBin.vue'
import StudioDefaultCues from '@/components/stand/studio/StudioDefaultCues.vue'
import StudioDialog from '@/components/stand/studio/StudioDialog.vue'
import StudioInspector from '@/components/stand/studio/StudioInspector.vue'
import StudioIssuesDrawer from '@/components/stand/studio/StudioIssuesDrawer.vue'
import StudioTimeline from '@/components/stand/studio/StudioTimeline.vue'
import StudioTimingGuard from '@/components/stand/studio/StudioTimingGuard.vue'
import StudioWaveModal from '@/components/stand/studio/StudioWaveModal.vue'
import { useRehearsalWorkspace } from '@/composables/stand/useRehearsalWorkspace'
import { useStudioEditor, type CreateWaveClipPayload } from '@/composables/stand/useStudioEditor'
import { describeMeter } from '@/lib/stand/metronome'
import type { AmbiguousSeatMatch, BaseClipRange } from '@/lib/stand/studioOps'
import type { DefaultTimingEdit, DefaultTimingPlan, TimingChoice } from '@/lib/stand/studioTimingPreflight'
import {
  beatToMs,
  type BaseStateClip,
  type CompiledIssue,
  type CompiledTimeline,
  type CompilerMove,
  type CompilerMoveInput,
  type LyricTimelineBlock,
  type TargetSelector,
} from '@/lib/stand/timelineCompiler'
import { fetchDashboard, type DashboardZone, type SavedPattern } from '@/services/stand/rehearsal'
import { useAuthStore } from '@/stores/auth'

const MIN_TIMELINE_HEIGHT = 180
const MAX_TIMELINE_HEIGHT = 520
const DEFAULT_TIMELINE_HEIGHT = 272
const STANDARD_METERS = ['4/4', '3/4', '2/4', '6/8']

const route = useRoute()
const router = useRouter()
const auth = useAuthStore()

const projectId = computed(() => Number(route.params.projectId) || 0)
const routeSongId = computed(() => Number(route.params.songId))
const queryLayoutId = computed(() => Number(route.query.layout) || 0)

const ws = useRehearsalWorkspace(projectId.value)

const editor = useStudioEditor({
  projectId: () => projectId.value,
  userId: () => auth.user?.id ?? null,
  canEdit: () => ws.canEditRehearsal.value,
})

// Temporary implementation build. Keep this scoped to the Studio view until sign-off.
const cleanWorkspace = import.meta.env.VITE_STAND_CLEAN_WORKSPACE === 'true'
type WorkspaceMode = 'default' | 'advanced'
const workspaceMode = ref<WorkspaceMode>(cleanWorkspace ? 'default' : 'advanced')
const defaultWorkspace = computed(() => cleanWorkspace && workspaceMode.value === 'default')
const cuePanelCompiled = computed<CompiledTimeline | null>((previous) => defaultWorkspace.value ? editor.compiled.value : previous ?? null)
const cuePanelRanges = computed<readonly BaseClipRange[]>((previous) => defaultWorkspace.value ? editor.clipRanges.value : previous ?? [])
const cuePanelSelectedId = computed<string>((previous) => defaultWorkspace.value ? editor.selectedClipId.value : previous ?? '')
const cuePanelReverse = computed<boolean>((previous) => defaultWorkspace.value ? editor.reverse.value : previous ?? false)
const themeOverride = ref<'light' | 'charcoal' | null>(null)
const charcoal = computed(() => !cleanWorkspace || (themeOverride.value ?? (defaultWorkspace.value ? 'light' : 'charcoal')) === 'charcoal')
const monitorZoom = ref(1)
const cleanPreview = ref(false)
const issuesOpen = ref(false)
const noSeats: string[] = []
const noIssues = new Set<string>()
const noColors: Record<string, string> = {}
const brushEnabled = ref(false)
const brushColor = ref('#2563eb')
let brushStroke: { clipId: string; color: string; seats: Set<string> } | null = null
const pendingTiming = shallowRef<DefaultTimingPlan | null>(null)
const timingOpen = computed({
  get: () => pendingTiming.value !== null,
  set: (value: boolean) => { if (!value) pendingTiming.value = null },
})
const timelineDock = ref<HTMLElement | null>(null)
const stageCanvasEl = ref<HTMLElement | null>(null)
const stageSize = ref<{ width: number; height: number }>({ width: 0, height: 0 })
const quickPatternId = ref('')
const displayOptsOpen = ref(false)
const SWATCH_HANDS: ReadonlyArray<{ label: string; value: 'ซ้าย' | 'ขวา' | 'สองมือ' }> = [
  { label: 'ซ้าย', value: 'ซ้าย' },
  { label: 'ขวา', value: 'ขวา' },
  { label: 'ทั้งสอง', value: 'สองมือ' },
]

const equipmentSwatches = computed(() => {
  const items = editor.dashboard.value?.equipment?.items ?? {}
  const list: Array<{ item: string; face: string; hex: string }> = []
  for (const [itemName, def] of Object.entries(items)) {
    for (const [faceName, hex] of Object.entries(def.states ?? {})) {
      list.push({ item: itemName, face: faceName, hex })
    }
  }
  return list
})

function selectDefaultSwatch(item: string, face: string): void {
  const curHand = activePreset.value?.hand ?? 'ซ้าย'
  activePreset.value = {
    hand: curHand,
    item,
    state: face,
    action: 'ยก',
    visible: true,
    retrigger: activePreset.value?.retrigger ?? false,
  }
}

function selectDefaultLower(): void {
  const curHand = activePreset.value?.hand ?? 'ซ้าย'
  activePreset.value = {
    hand: curHand,
    item: '',
    state: '',
    action: 'เก็บ',
    visible: false,
    retrigger: false,
  }
}

function selectDefaultHand(hand: 'ซ้าย' | 'ขวา' | 'สองมือ'): void {
  activePreset.value = {
    hand,
    item: activePreset.value?.item ?? '',
    state: activePreset.value?.state ?? '',
    action: activePreset.value?.action ?? 'ยก',
    visible: activePreset.value?.visible ?? true,
    retrigger: activePreset.value?.retrigger ?? false,
  }
}
const publishReview = ref(false)

function measureStageCanvas(): void {
  const el = stageCanvasEl.value
  if (!el) return
  const width = el.clientWidth
  const height = el.clientHeight
  if (width !== stageSize.value.width || height !== stageSize.value.height) {
    stageSize.value = { width, height }
  }
}

watch(
  stageCanvasEl,
  (el, _prev, onCleanup) => {
    if (!el || !cleanWorkspace) return
    measureStageCanvas()
    if (typeof ResizeObserver === 'undefined') return
    const observer = new ResizeObserver(() => measureStageCanvas())
    observer.observe(el)
    onCleanup(() => observer.disconnect())
  },
  { flush: 'post' },
)

function switchWorkspace(mode: WorkspaceMode): boolean {
  if (!cleanWorkspace || editor.inTransaction.value) return false
  workspaceMode.value = mode
  void nextTick(measureStageCanvas)
  return true
}

const targetBrush = computed(() => cleanWorkspace && brushEnabled.value && !cleanPreview.value && !editor.readOnly.value && Boolean(selectedClip.value))

function toggleBrush(): void {
  brushEnabled.value = !brushEnabled.value
  if (brushEnabled.value) editor.colorLayer.value = 'target'
}

function startBrush(seat: string): void {
  const clip = selectedClip.value
  if (!targetBrush.value || !clip || editor.inTransaction.value) return
  editor.beginTransaction()
  brushStroke = { clipId: clip.id, color: brushColor.value, seats: new Set([seat]) }
}

function finishBrush(commit: boolean): void {
  const stroke = brushStroke
  brushStroke = null
  if (!stroke || !editor.inTransaction.value) return
  if (commit) {
    editor.paintTargetsInClip(stroke.clipId, stroke.seats, stroke.color)
    editor.commitTransaction()
  } else {
    editor.cancelTransaction()
  }
}

function requestTimingEdit(edit: DefaultTimingEdit): void {
  if (!defaultWorkspace.value || editor.readOnly.value || editor.inTransaction.value) return
  const plan = editor.previewDefaultTiming(edit)
  if (plan.requiresReview) pendingTiming.value = plan
  else editor.applyDefaultTiming(plan, 'normal')
}

function chooseTiming(choice: TimingChoice): void {
  const plan = pendingTiming.value
  if (plan) editor.applyDefaultTiming(plan, choice)
  pendingTiming.value = null
}

async function openTimingInAdvanced(): Promise<void> {
  const plan = pendingTiming.value
  if (!plan || !switchWorkspace('advanced')) return
  pendingTiming.value = null
  editor.editorMode.value = 'timeline'
  if (plan.cueId) editor.selectClip(plan.cueId)
  editor.seekBeat(plan.boundary)
  await nextTick()
  const clip = plan.cueId && timelineDock.value?.querySelector<HTMLElement>(`[data-testid="timeline-clip-${CSS.escape(plan.cueId)}"]`)
  if (clip) clip.focus()
}

function handleInspectorClipMeta(id: string, patch: Parameters<typeof editor.updateClipMeta>[1]): void {
  if (defaultWorkspace.value && patch.duration_beats !== undefined) {
    requestTimingEdit({ kind: 'trim', clipId: id, duration: patch.duration_beats })
    return
  }
  if (defaultWorkspace.value && patch.line != null && selectedClip.value?.id === id) {
    const text = editor.lyrics.value[patch.line - 1]
    if (text !== undefined) {
      editor.updateClipMeta(id, { line: patch.line, kind: 'คำร้อง', signal: text.slice(0, 40) })
      return
    }
  }
  editor.updateClipMeta(id, patch)
}

function applyQuickPattern(): void {
  const pattern = editor.savedPatterns.value.find((candidate) => candidate.id === quickPatternId.value)
  if (pattern) handleApplyPattern(pattern, 'merge')
}

// Boot & Layout resolution state
const bootLoading = ref(true)
const bootError = ref('')
let bootSeq = 0

// Panel visibility & layout geometry
const leftPanelOpen = ref(true)
const rightPanelOpen = ref(true)
const timelineHeight = ref(DEFAULT_TIMELINE_HEIGHT)
const waveModalOpen = ref(false)
const assetBinRef = ref<InstanceType<typeof StudioAssetBin> | null>(null)

// Shared preset & target auto-match feedback between AssetBin & Inspector
const activePreset = ref<Partial<StudioMovePreset> | null>(null)
const ambiguousSeats = ref<AmbiguousSeatMatch[]>([])
const matchSummary = ref('')

// Dirty leave guard confirmation modal
const pendingLeaveRoute = ref<string | null>(null)
const allowLeaveOnce = ref(false)

const accentStyle = computed<Record<string, string>>(() => {
  const hex = ws.project.value?.color_hex?.trim()
  const style: Record<string, string> = {}
  if (hex) style['--st-accent'] = hex
  return style
})

const EMPTY_ZONES: DashboardZone[] = []
const selectedSeatsArray = computed<string[]>(() => [...editor.selectedSeats.value])
const dashboardZones = computed<DashboardZone[]>(() => editor.dashboard.value?.zones ?? EMPTY_ZONES)
function handleReverseUpdate(value: boolean): void {
  editor.reverse.value = value
}

const selectedClipIndex = computed(() =>
  editor.doc.value.main_clips.findIndex((c) => c.id === editor.selectedClipId.value),
)

const selectedClip = computed<BaseStateClip | null>(() => {
  const idx = selectedClipIndex.value
  return idx >= 0 ? (editor.doc.value.main_clips[idx] ?? null) : null
})

const selectedLyricBlock = computed<LyricTimelineBlock | null>(
  () => editor.doc.value.lyric_blocks.find((b) => b.id === editor.selectedLyricBlockId.value) ?? null,
)

const meterOptions = computed(() =>
  STANDARD_METERS.includes(editor.meter.value)
    ? STANDARD_METERS
    : [...STANDARD_METERS, editor.meter.value],
)

const meterDescription = computed(() => {
  try {
    return describeMeter(editor.meter.value, editor.bpm.value || 120)
  } catch {
    return `${editor.meter.value} · ${editor.bpm.value} BPM`
  }
})

const formattedTimecode = computed(() => {
  const currentBeat = editor.playheadBeat.value
  const safeMs =
    currentBeat < 0 ? 0 : beatToMs(Math.max(0, currentBeat), editor.bpm.value || 120)
  const totalSec = Math.floor(safeMs / 1000)
  const mins = Math.floor(totalSec / 60)
  const secs = totalSec % 60
  const beatText =
    currentBeat < 0
      ? `นับเข้า ${Math.ceil(currentBeat)}`
      : `บีต ${currentBeat.toFixed(1).replace(/\.0$/, '')} / ${editor.totalBeats.value}`
  return `${String(mins).padStart(2, '0')}:${String(secs).padStart(2, '0')} · ${beatText}`
})

const statusPill = computed<{ tone: 'saved' | 'dirty' | 'saving' | 'conflict' | 'readonly'; label: string }>(() => {
  if (editor.isBlockedLegacy.value) {
    return { tone: 'readonly', label: 'Legacy (อ่านอย่างเดียว)' }
  }
  if (editor.saveStatus.value === 'saving') {
    return { tone: 'saving', label: 'กำลังบันทึก...' }
  }
  if (editor.publishing.value) {
    return { tone: 'saving', label: 'กำลังเผยแพร่...' }
  }
  if (editor.readOnly.value) {
    return { tone: 'readonly', label: 'อ่านอย่างเดียว' }
  }
  if (editor.saveStatus.value === 'conflict') {
    return { tone: 'conflict', label: 'ข้อมูลชนกัน' }
  }
  if (editor.dirty.value || editor.saveStatus.value === 'dirty') {
    return { tone: 'dirty', label: 'ยังไม่บันทึก' }
  }
  if (editor.songId.value > 0) {
    return { tone: 'saved', label: `บันทึกแล้ว v${editor.songVersion.value}` }
  }
  return { tone: 'dirty', label: 'เพลงใหม่' }
})

const isHydratedLegacyBannerVisible = computed(
  () =>
    !bootLoading.value &&
    !editor.loading.value &&
    !editor.isBlockedLegacy.value &&
    !editor.isTimelinePersisted.value &&
    editor.songId.value > 0,
)

const showConflictOrDriftBanner = computed(
  () => Boolean(editor.dependencyDriftNotice.value) || editor.saveStatus.value === 'conflict',
)

const loadError = computed(() => bootError.value || (!editor.ready.value ? editor.errorMsg.value : ''))

const generalErrorText = computed(() => {
  if (loadError.value || !editor.errorMsg.value) return ''
  if (showConflictOrDriftBanner.value && editor.errorMsg.value === editor.dependencyDriftNotice.value) {
    return ''
  }
  if (editor.saveStatus.value === 'conflict') return ''
  return editor.errorMsg.value
})

async function bootStudio(targetSongId = routeSongId.value): Promise<void> {
  const seq = ++bootSeq
  bootLoading.value = true
  bootError.value = ''
  ambiguousSeats.value = []
  matchSummary.value = ''
  pendingTiming.value = null
  issuesOpen.value = false
  publishReview.value = false
  quickPatternId.value = ''
  finishBrush(false)

  try {
    await ws.ensureLoaded(true)
    if (seq !== bootSeq) return

    if (ws.layouts.value.length === 0) {
      bootError.value = 'ยังไม่มีผังที่นั่งในโปรเจกต์นี้ กรุณาสร้างผังที่นั่งก่อนเข้าใช้งาน Studio'
      return
    }

    const qLayout = queryLayoutId.value
    if (!Number.isSafeInteger(targetSongId) || targetSongId < 0) {
      bootError.value = 'รหัสเพลงไม่ถูกต้อง'
      return
    }

    if (qLayout > 0 && ws.layouts.value.some((l) => l.id === qLayout)) {
      if (ws.layoutId.value !== qLayout || !ws.dashboard.value) {
        await ws.selectLayout(qLayout)
        if (seq !== bootSeq) return
      }
    }

    // For direct deep-link / F5 without ?layout= or mismatched layout, scan project layouts to locate songId
    if (targetSongId > 0) {
      const hasInCurrent = ws.dashboard.value?.songs.some((s) => s.id === targetSongId) ?? false
      if (!hasInCurrent) {
        let foundLayoutId = 0
        for (const candidate of ws.layouts.value) {
          if (candidate.id === ws.layoutId.value) continue
          const dash = await fetchDashboard(candidate.id)
          if (seq !== bootSeq) return
          if (dash.songs.some((s) => s.id === targetSongId)) {
            foundLayoutId = candidate.id
            ws.layoutId.value = candidate.id
            ws.dashboard.value = dash
            break
          }
        }
        if (!foundLayoutId) {
          bootError.value = 'ไม่พบเพลงนี้ในโปรเจกต์ หรือเพลงอาจถูกย้ายลงถังขยะแล้ว'
          return
        }
      }
    }

    const activeLayout = ws.layout.value
    const activeDashboard = ws.dashboard.value
    if (!activeLayout || !activeDashboard) {
      bootError.value = 'ไม่สามารถโหลดข้อมูลผังแสตนได้'
      return
    }

    if (targetSongId === 0) {
      editor.initNewSong(activeLayout, activeDashboard)
    } else {
      await editor.loadExistingSong(activeLayout, activeDashboard, targetSongId)
    }
    if (seq === bootSeq) {
      void editor.loadPatterns(activeLayout.id)
    }
  } catch (err) {
    if (seq !== bootSeq) return
    bootError.value = err instanceof Error ? err.message : 'ไม่สามารถเปิด Stand Studio ได้'
  } finally {
    if (seq === bootSeq) {
      bootLoading.value = false
    }
  }
}

function goBackToSongbook(): void {
  void router.push({
    name: 'stand-songs',
    params: { projectId: String(projectId.value) },
  })
}

function openInLegacyDrawer(): void {
  const targetId = editor.songId.value || routeSongId.value
  const query: Record<string, string> = {}
  if (targetId > 0) query.legacySong = String(targetId)
  if (ws.layoutId.value > 0) query.layout = String(ws.layoutId.value)
  void router.push({
    name: 'stand-songs',
    params: { projectId: String(projectId.value) },
    query,
  })
}

async function openCreatedSong(): Promise<void> {
  if (routeSongId.value !== 0 || !editor.ready.value || editor.songId.value <= 0) return
  await router.replace({
    name: 'stand-studio',
    params: { projectId: String(projectId.value), songId: String(editor.songId.value) },
    query: ws.layoutId.value ? { layout: String(ws.layoutId.value) } : undefined,
  })
}

async function handleSave(): Promise<void> {
  if (bootLoading.value || loadError.value) return
  if (await editor.saveDraft()) await openCreatedSong()
}

async function handlePublish(): Promise<void> {
  if (await editor.publishDraft()) await openCreatedSong()
}

function requestPublish(): void {
  if (cleanWorkspace && editor.canPublish.value) publishReview.value = true
  else void handlePublish()
}

function confirmPublish(): void {
  publishReview.value = false
  if (editor.canPublish.value) void handlePublish()
}

async function handleReloadFromServer(): Promise<void> {
  if (bootLoading.value || editor.loading.value || editor.publishing.value || editor.saveStatus.value === 'saving') return
  await bootStudio(editor.songId.value || routeSongId.value)
}

// ── AssetBin & Inspector event handlers ──────────────────────────────────────
function handleSelectPreset(preset: StudioMovePreset): void {
  activePreset.value = { ...preset }
}

function handleApplyPresetMove(move: CompilerMoveInput): void {
  const clip = selectedClip.value
  if (!clip || editor.selectedSeats.value.size === 0) return
  editor.applyMoveToClip(clip.id, editor.selectedSeats.value, move)
  ambiguousSeats.value = []
}

function handleSelectZoneSeats(seatKeys: string[]): void {
  editor.setSelectedSeats(seatKeys)
}

function handleBindLyricToClip(lineNo: number, text: string): void {
  const clip = selectedClip.value
  if (!clip) return
  const patch: Partial<Pick<BaseStateClip, 'line' | 'signal' | 'kind'>> = {
    line: lineNo,
  }
  if (!clip.signal.trim() || clip.signal.trim() === 'คิว 1' || clip.signal.trim().startsWith('คิว ')) {
    patch.signal = text.slice(0, 40)
    patch.kind = 'คำร้อง'
  }
  editor.updateClipMeta(clip.id, patch)
}

function handleAddLyricFromAssetBin(lineNo: number, text: string): void {
  editor.addLyric({
    line_no: lineNo,
    text,
    kind: 'คำร้อง',
    start_beat: Math.max(0, Math.floor(editor.playheadBeat.value)),
  })
}

function handleApplyMove(clipId: string, seats: string[], move: CompilerMoveInput): void {
  editor.applyMoveToClip(clipId, seats, move)
  ambiguousSeats.value = []
}

function handleMatchTargets(clipId: string, seats: string[]): void {
  const res = editor.matchTargetsInClip(clipId, seats)
  if (!res) return
  ambiguousSeats.value = res.ambiguous
  const parts: string[] = []
  if (res.autoMatched > 0) parts.push(`จับคู่สำเร็จ ${res.autoMatched} ที่นั่ง`)
  if (res.ambiguous.length > 0) parts.push(`ต้องเลือกเอง ${res.ambiguous.length} ที่นั่ง`)
  if (res.impossible > 0) parts.push(`ไม่พบสีที่ตรงกัน ${res.impossible} ที่นั่ง`)
  matchSummary.value = parts.length > 0 ? parts.join(' · ') : 'ไม่มีสีเป้าหมายในที่นั่งที่เลือก'
}

function handleResolveAmbiguous(clipId: string, seat: string, option: CompilerMove): void {
  editor.applyMoveToClip(clipId, [seat], option)
  ambiguousSeats.value = ambiguousSeats.value.filter((entry) => entry.seat !== seat)
}

function handleJumpToIssue(issue: CompiledIssue): void {
  editor.jumpToIssue(issue)
}

// ── Phase 4: Patterns, Wave Modal, Overlay & Sections handlers ───────────────
function handleSavePattern(name: string, category: string): void {
  const clip = selectedClip.value
  if (!clip) return
  void editor.savePatternFromClip(clip.id, name, category)
}

function handleApplyPattern(pattern: SavedPattern, mode: 'replace' | 'merge'): void {
  const clip = selectedClip.value
  if (!clip) return
  editor.applyPatternToClip(clip.id, pattern, mode)
}

function handleReloadPatterns(): void {
  const layoutId = editor.layout.value?.id
  if (!layoutId) return
  void editor.loadPatterns(layoutId)
}

async function handleFocusSavePattern(clipId: string): Promise<void> {
  const clip = editor.doc.value.main_clips.find((c) => c.id === clipId)
  leftPanelOpen.value = true
  await nextTick()
  assetBinRef.value?.openPatternsTab(clip?.signal ?? '')
}

function openWaveModal(): void {
  if (editor.readOnly.value) return
  waveModalOpen.value = true
}

function handleCreateWave(payload: CreateWaveClipPayload): void {
  const res = editor.createWaveClipAction(payload)
  if (res.ok) {
    waveModalOpen.value = false
  }
}

function handleTimelineAddOverlayClip(trackId: string, startBeat: number): void {
  const track = editor.doc.value.overlay_tracks.find((t) => t.id === trackId)
  const target: TargetSelector =
    editor.selectedSeats.value.size > 0
      ? { type: 'seats', zone_id: null, seats: [...editor.selectedSeats.value] }
      : track?.default_target
        ? {
            type: track.default_target.type,
            zone_id: track.default_target.zone_id,
            seats: [...track.default_target.seats],
          }
        : { type: 'global', zone_id: null, seats: [] }

  const preset = activePreset.value
  const move: CompilerMoveInput = {
    action: preset?.action?.trim() || 'ยก',
    hand: preset?.hand ?? 'ขวา',
    item: preset?.item ?? '',
    state: preset?.item ? (preset.state ?? '') : '',
    appearance: '',
    visible: preset?.visible ?? true,
    retrigger: preset?.retrigger ?? false,
  }

  editor.addOverlayClipAction(trackId, {
    start_beat: startBeat,
    duration_beats: 4,
    label: 'คลิปเสริม',
    target,
    move,
  })
}

function handleInspectorSplitOverlayClip(trackId: string, clipId: string): void {
  const track = editor.doc.value.overlay_tracks.find((t) => t.id === trackId)
  const clip = track?.clips.find((c) => c.id === clipId)
  if (!clip) return
  const playhead = Math.floor(editor.playheadBeat.value)
  const minSplit = clip.start_beat + 1
  const maxSplit = clip.start_beat + clip.duration_beats - 1
  const splitBeat =
    playhead >= minSplit && playhead <= maxSplit
      ? playhead
      : clip.start_beat + Math.floor(clip.duration_beats / 2)
  editor.splitOverlayClipAction(trackId, clipId, splitBeat)
}

// ── Timeline event handlers ──────────────────────────────────────────────────
function handleTimelineResize(deltaY: number): void {
  timelineHeight.value = Math.max(
    MIN_TIMELINE_HEIGHT,
    Math.min(MAX_TIMELINE_HEIGHT, Math.round(timelineHeight.value + deltaY)),
  )
}

function handleMergeRejected(payload: { clipId: string; reason: string }): void {
  editor.errorMsg.value = payload.reason
}

function handleTimelineAddLyric(startBeat: number): void {
  const firstLine = editor.lyrics.value[0] ?? ''
  editor.addLyric({
    start_beat: startBeat,
    line_no: firstLine ? 1 : null,
    text: firstLine,
    kind: 'คำร้อง',
  })
}

// ── Title & Tempo header inputs ──────────────────────────────────────────────
function onTitleInput(ev: Event): void {
  const target = ev.target as HTMLInputElement
  editor.setTitle(target.value)
}

function onBpmChange(ev: Event): void {
  const target = ev.target as HTMLInputElement
  const parsed = Number(target.value)
  if (Number.isFinite(parsed) && parsed > 0) {
    editor.setBpm(parsed)
  }
}

function onMeterChange(ev: Event): void {
  const target = ev.target as HTMLSelectElement
  editor.setMeter(target.value)
}

function onCountInChange(ev: Event): void {
  const target = ev.target as HTMLInputElement
  const parsed = Number(target.value)
  if (Number.isFinite(parsed)) {
    editor.setCountInBeats(parsed)
  }
}

// ── Dirty Leave Guards & Keyboard Shortcuts ──────────────────────────────────
function guardNavigation(to: { fullPath: string }): boolean {
  if (editor.saveStatus.value === 'saving' || editor.publishing.value) return false
  if (!editor.dirty.value || allowLeaveOnce.value) {
    allowLeaveOnce.value = false
    return true
  }
  pendingLeaveRoute.value = to.fullPath
  return false
}

onBeforeRouteLeave(guardNavigation)
onBeforeRouteUpdate(guardNavigation)

function cancelLeave(): void {
  pendingLeaveRoute.value = null
}

function confirmLeaveWithoutSaving(): void {
  const target = pendingLeaveRoute.value
  pendingLeaveRoute.value = null
  if (!target) return
  editor.flushAutosave()
  allowLeaveOnce.value = true
  void router.push(target)
}

function onBeforeUnload(ev: BeforeUnloadEvent): void {
  if (!editor.dirty.value && editor.saveStatus.value !== 'saving' && !editor.publishing.value) return
  editor.flushAutosave()
  ev.preventDefault()
  ev.returnValue = ''
}

function isEditableTarget(target: EventTarget | null): boolean {
  if (!(target instanceof HTMLElement)) return false
  const tag = target.tagName
  if (tag === 'INPUT' || tag === 'TEXTAREA' || tag === 'SELECT') return true
  return target.isContentEditable
}

function onKeyDown(ev: KeyboardEvent): void {
  if (ev.defaultPrevented || timingOpen.value || issuesOpen.value || publishReview.value) return
  const mod = ev.metaKey || ev.ctrlKey
  const key = ev.key

  // Save shortcut works even while focused inside an input
  if (mod && key.toLowerCase() === 's') {
    ev.preventDefault()
    if (!editor.readOnly.value) {
      void handleSave()
    }
    return
  }

  if (key === 'Escape') {
    if (waveModalOpen.value) {
      waveModalOpen.value = false
      return
    }
    if (editor.inTransaction.value) {
      editor.cancelTransaction()
      return
    }
    if (pendingLeaveRoute.value) {
      cancelLeave()
      return
    }
    if (typeof window !== 'undefined' && window.innerWidth < 1024) {
      leftPanelOpen.value = false
      rightPanelOpen.value = false
    }
    return
  }

  if (isEditableTarget(ev.target)) return

  if (mod && key.toLowerCase() === 'z') {
    ev.preventDefault()
    if (ev.shiftKey) {
      editor.redo()
    } else {
      editor.undo()
    }
    return
  }

  if (mod && key.toLowerCase() === 'y') {
    ev.preventDefault()
    editor.redo()
    return
  }

  if (key === ' ') {
    if (ev.target instanceof HTMLElement && ev.target.closest('button, a, summary, [role="button"]')) return
    ev.preventDefault()
    editor.togglePlay()
    return
  }

  if (key === '[') {
    ev.preventDefault()
    leftPanelOpen.value = !leftPanelOpen.value
    return
  }

  if (key === ']') {
    ev.preventDefault()
    rightPanelOpen.value = !rightPanelOpen.value
    return
  }

  const lower = key.toLowerCase()
  if (lower === 'j') {
    ev.preventDefault()
    editor.stepCue(-1)
  } else if (lower === 'k') {
    ev.preventDefault()
    editor.pause()
  } else if (lower === 'l') {
    ev.preventDefault()
    editor.play()
  }
}

watch(selectedClip, () => {
  ambiguousSeats.value = []
  matchSummary.value = ''
})

watch([projectId, routeSongId], () => void bootStudio())

watch(() => auth.user?.id, () => {
  bootSeq += 1
  bootLoading.value = false
  waveModalOpen.value = false
  pendingTiming.value = null
  issuesOpen.value = false
  publishReview.value = false
  pendingLeaveRoute.value = null
  allowLeaveOnce.value = false
  activePreset.value = null
  bootError.value = 'เซสชันเปลี่ยนแล้ว กรุณาโหลด Studio ใหม่'
}, { flush: 'sync' })

function onWindowResize(): void {
  if (cleanWorkspace && window.innerHeight <= 800 && timelineHeight.value > 224) {
    timelineHeight.value = 224
  }
}

onMounted(() => {
  if (cleanWorkspace && window.innerHeight <= 800) timelineHeight.value = 224
  if (typeof window !== 'undefined' && window.innerWidth < 1024) {
    leftPanelOpen.value = false
    rightPanelOpen.value = false
  }
  window.addEventListener('resize', onWindowResize)
  window.addEventListener('beforeunload', onBeforeUnload)
  window.addEventListener('keydown', onKeyDown)
  void bootStudio()
})

onBeforeUnmount(() => {
  bootSeq += 1
  window.removeEventListener('resize', onWindowResize)
  window.removeEventListener('beforeunload', onBeforeUnload)
  window.removeEventListener('keydown', onKeyDown)
})
</script>

<template>
  <div class="stand-root stv-outer">
    <div class="stv-screen" :class="{ 'stand-studio-dark': charcoal, 'stv-clean': cleanWorkspace }" :style="accentStyle">
      <!-- 48px Studio Header -->
      <header class="stv-header">
        <div class="stv-header-left">
          <button
            type="button"
            class="st-btn st-btn--ghost st-btn--sm"
            data-testid="studio-back-btn"
            @click="goBackToSongbook"
          >
            ← ใบเพลง
          </button>

          <button
            v-show="!defaultWorkspace"
            type="button"
            class="st-btn st-btn--ghost st-btn--sm stv-panel-toggle"
            :class="{ 'stv-panel-toggle--on': leftPanelOpen }"
            aria-label="สลับคลังอุปกรณ์ (ซ้าย)"
            title="พับ/กางคลังอุปกรณ์ ([)"
            data-testid="toggle-left-panel"
            @click="leftPanelOpen = !leftPanelOpen"
          >
            [
          </button>

          <span v-if="editor.showCode.value" class="stv-code">{{ editor.showCode.value }}</span>

          <input
            v-if="!editor.readOnly.value && !bootLoading && !loadError"
            :value="editor.title.value"
            type="text"
            class="stv-title-input"
            aria-label="ชื่อเพลง"
            placeholder="ชื่อเพลง..."
            data-testid="studio-title-input"
            @input="onTitleInput"
          />
          <h1 v-else class="stv-title-readonly">
            {{ editor.title.value || 'Stand Studio' }}
          </h1>

          <span
            class="stv-status-pill"
            :class="`stv-status-pill--${statusPill.tone}`"
            data-testid="studio-save-status"
          >
            {{ statusPill.label }}
          </span>
        </div>

        <div class="stv-header-right">
          <div v-if="cleanWorkspace" class="stv-seg" role="group" aria-label="โหมด Studio">
            <button
              v-for="mode in (['default', 'advanced'] as const)"
              :key="mode"
              type="button"
              class="stv-seg-btn"
              :class="{ 'stv-seg-btn--on': workspaceMode === mode }"
              :aria-pressed="workspaceMode === mode"
              :aria-disabled="editor.inTransaction.value"
              :aria-describedby="editor.inTransaction.value ? 'studio-mode-switch-blocked' : undefined"
              :data-testid="`studio-workspace-${mode}`"
              @click="switchWorkspace(mode)"
            >
              {{ mode === 'default' ? 'ทั่วไป' : 'ไทม์ไลน์' }}
            </button>
          </div>
          <button v-if="cleanWorkspace" type="button" class="stv-chip" @click="themeOverride = charcoal ? 'light' : 'charcoal'">
            {{ charcoal ? 'ใช้โทนสว่าง' : 'ใช้โทนมืด' }}
          </button>
          <button
            type="button"
            class="st-btn st-btn--ghost st-btn--sm"
            :disabled="!editor.canUndo.value || editor.readOnly.value"
            title="ย้อนกลับ (Ctrl/Cmd+Z)"
            data-testid="studio-undo-btn"
            @click="editor.undo()"
          >
            ↶ ย้อนกลับ<span v-if="editor.undoCount.value > 0" class="stv-count">({{ editor.undoCount.value }})</span>
          </button>
          <button
            type="button"
            class="st-btn st-btn--ghost st-btn--sm"
            :disabled="!editor.canRedo.value || editor.readOnly.value"
            title="ทำซ้ำ (Ctrl/Cmd+Shift+Z)"
            data-testid="studio-redo-btn"
            @click="editor.redo()"
          >
            ↷ ทำซ้ำ
          </button>

          <StageButton
            variant="outline"
            size="sm"
            :disabled="editor.readOnly.value || editor.saveStatus.value === 'saving' || bootLoading || Boolean(loadError)"
            data-testid="studio-save-btn"
            @click="handleSave"
          >
            บันทึก
          </StageButton>

          <StageButton
            size="sm"
            :disabled="!editor.canPublish.value || editor.publishing.value || bootLoading || Boolean(loadError)"
            data-testid="studio-publish-btn"
            @click="requestPublish"
          >
            {{ editor.publishing.value ? 'กำลังเผยแพร่...' : cleanWorkspace ? 'ตรวจและเผยแพร่' : 'เผยแพร่' }}
          </StageButton>

          <button
            type="button"
            class="st-btn st-btn--ghost st-btn--sm stv-panel-toggle"
            :class="{ 'stv-panel-toggle--on': rightPanelOpen }"
            aria-label="สลับแผงตรวจสอบ (ขวา)"
            title="พับ/กางแผงตรวจสอบ (])"
            data-testid="toggle-right-panel"
            @click="rightPanelOpen = !rightPanelOpen"
          >
            ]
          </button>
        </div>
      </header>

      <!-- Contextual Banners -->
      <div class="stv-banners">
        <p v-if="cleanWorkspace && editor.inTransaction.value" id="studio-mode-switch-blocked" class="stv-banner stv-banner--info" role="status">
          ปล่อยเมาส์เพื่อจบการลาก หรือกด Esc เพื่อยกเลิก ก่อนสลับโหมด
        </p>
        <!-- 1. Oversized / Non-Convertible Legacy Banner -->
        <div
          v-if="editor.isBlockedLegacy.value"
          class="stv-banner stv-banner--danger"
          role="alert"
          data-testid="oversized-legacy-banner"
        >
          <div class="stv-banner-body">
            <strong>ไม่สามารถแปลงเพลงนี้เป็น Studio v1 ได้อัตโนมัติ (โหมดอ่านอย่างเดียว)</strong>
            <span>
              {{
                editor.upgradeBlocker.value?.message ||
                'เพลงนี้มีจำนวนคิวหรือโครงสร้างเกินขีดจำกัดของ Studio v1 กรุณาแก้ไขต่อผ่าน Legacy Cue Sheet Drawer'
              }}
            </span>
          </div>
          <div class="stv-banner-actions">
            <StageButton
              size="sm"
              data-testid="goto-legacy-drawer-btn"
              @click="openInLegacyDrawer"
            >
              กลับไปแก้ใน Legacy Drawer
            </StageButton>
          </div>
        </div>

        <!-- 2. Hydrated Legacy Info Banner -->
        <div
          v-else-if="isHydratedLegacyBannerVisible"
          class="stv-banner stv-banner--info"
          data-testid="hydrated-legacy-banner"
        >
          <div class="stv-banner-body">
            <strong>กำลังพรีวิวเพลงรูปแบบ Legacy ใน Studio</strong>
            <span>
              การกด "บันทึก" จะอัปเกรดเพลงนี้เป็น Studio v1 ถาวร (ฉบับเผยแพร่ที่นักเรียนเห็นจะยังไม่เปลี่ยนจนกว่าจะกด "เผยแพร่")
            </span>
          </div>
          <div class="stv-banner-actions">
            <StageButton variant="outline" size="sm" @click="openInLegacyDrawer">
              เปิดใน Legacy Drawer
            </StageButton>
          </div>
        </div>

        <!-- 3. Crash-Recovery Banner -->
        <div
          v-if="editor.recoveryState.value"
          class="stv-banner"
          :class="
            editor.recoveryState.value.status === 'recoverable'
              ? 'stv-banner--info'
              : 'stv-banner--warn'
          "
          role="status"
          data-testid="crash-recovery-banner"
        >
          <div class="stv-banner-body">
            <strong v-if="editor.recoveryState.value.status === 'recoverable_with_drift'">
              พบฉบับร่างค้างในเครื่อง (อุปกรณ์หรือโซนบนเซิร์ฟเวอร์มีการเปลี่ยนแปลงหลังบันทึกร่างนี้)
            </strong>
            <strong v-else-if="editor.recoveryState.value.status === 'stale_song_version'">
              พบฉบับร่างค้างในเครื่องจากเวอร์ชันเก่ากว่าเซิร์ฟเวอร์
            </strong>
            <strong v-else>พบฉบับร่างที่ยังไม่ได้บันทึกบนเครื่องนี้</strong>
            <span v-if="editor.recoveryState.value.driftDetails.length">
              {{ editor.recoveryState.value.driftDetails.join(' · ') }} — กรุณาตรวจทานพรีวิวใหม่ก่อนเผยแพร่
            </span>
            <span v-else>
              ต้องการกู้คืนฉบับร่างเดิมกลับมาทำต่อ หรือทิ้งร่างนี้แล้วใช้ฉบับล่าสุดจากเซิร์ฟเวอร์?
            </span>
          </div>
          <div class="stv-banner-actions">
            <StageButton
              v-if="editor.recoveryState.value.status !== 'stale_song_version'"
              size="sm"
              data-testid="apply-recovery-btn"
              @click="editor.applyRecoveryDraft()"
            >
              กู้คืนร่าง
            </StageButton>
            <StageButton
              variant="outline"
              size="sm"
              data-testid="discard-recovery-btn"
              @click="editor.discardRecoveryDraft()"
            >
              {{
                editor.recoveryState.value.status === 'stale_song_version'
                  ? 'ทิ้งร่างเก่า'
                  : 'ทิ้งร่างนี้'
              }}
            </StageButton>
          </div>
        </div>

        <!-- 4. Dependency Drift / OCC Conflict Banner -->
        <div
          v-if="showConflictOrDriftBanner"
          class="stv-banner stv-banner--warn"
          role="alert"
          data-testid="conflict-drift-banner"
        >
          <div class="stv-banner-body">
            <strong>
              {{
                editor.saveStatus.value === 'conflict'
                  ? 'เวอร์ชันเพลงบนเซิร์ฟเวอร์ถูกแก้ไขจากที่อื่น'
                  : 'อุปกรณ์ โซน หรือผังแสตนมีการเปลี่ยนแปลงระหว่างแก้ไข'
              }}
            </strong>
            <span>{{ editor.dependencyDriftNotice.value || editor.errorMsg.value }}</span>
          </div>
          <div class="stv-banner-actions">
            <StageButton
              v-if="editor.saveStatus.value === 'conflict' || !editor.reviewedRevisions.value"
              size="sm"
              data-testid="reload-server-btn"
              @click="handleReloadFromServer"
            >
              โหลดฉบับล่าสุดจากเซิร์ฟเวอร์
            </StageButton>
            <StageButton
              v-else
              variant="outline"
              size="sm"
              @click="editor.dependencyDriftNotice.value = ''"
            >
              รับทราบ
            </StageButton>
          </div>
        </div>

        <!-- 5. General Error Banner -->
        <div
          v-if="generalErrorText"
          class="stv-banner stv-banner--danger"
          role="alert"
          data-testid="studio-error-banner"
        >
          <div class="stv-banner-body">
            <span>{{ generalErrorText }}</span>
          </div>
          <div class="stv-banner-actions">
            <button
              type="button"
              class="st-btn st-btn--ghost st-btn--sm"
              aria-label="ปิดข้อความแจ้งเตือน"
              @click="editor.errorMsg.value = ''"
            >
              ×
            </button>
          </div>
        </div>

        <!-- 6. Non-blocking Publish Warnings -->
        <div
          v-if="editor.publishWarnings.value.length > 0"
          class="stv-banner stv-banner--warn"
          data-testid="publish-warnings-banner"
        >
          <div class="stv-banner-body">
            <strong>เผยแพร่สำเร็จพร้อมคำเตือน ({{ editor.publishWarnings.value.length }} รายการ):</strong>
            <span>{{ editor.publishWarnings.value.map((w) => w.message).join(' · ') }}</span>
          </div>
          <div class="stv-banner-actions">
            <button
              type="button"
              class="st-btn st-btn--ghost st-btn--sm"
              @click="editor.publishWarnings.value = []"
            >
              ปิด
            </button>
          </div>
        </div>
      </div>

      <!-- Loading / Boot Error States -->
      <div v-if="bootLoading || editor.loading.value" class="stv-state-screen">
        <p>กำลังโหลด Stand Studio…</p>
      </div>

      <div v-else-if="loadError" class="stv-state-screen">
        <p class="stv-state-error">{{ loadError }}</p>
        <div class="stv-banner-actions">
          <StageButton variant="outline" size="sm" @click="goBackToSongbook">
            ← กลับไปหน้าใบเพลง
          </StageButton>
          <StageButton size="sm" @click="bootStudio()">ลองโหลดใหม่</StageButton>
        </div>
      </div>

      <!-- Main 4-Panel Studio Workspace -->
      <div v-else-if="editor.ready.value && editor.layout.value" class="stv-workspace" :class="{ 'stv-workspace--default': defaultWorkspace }">
        <StudioDefaultCues
          v-if="cleanWorkspace"
          v-show="defaultWorkspace"
          :ranges="cuePanelRanges"
          :selected-id="cuePanelSelectedId"
          :layout="editor.layout.value"
          :compiled="cuePanelCompiled"
          :lyric-blocks="editor.doc.value.lyric_blocks"
          :overlay-tracks="editor.doc.value.overlay_tracks"
          :reverse="cuePanelReverse"
          :read-only="editor.readOnly.value"
          @select="(id) => editor.selectClip(id, true)"
          @timing="requestTimingEdit"
        />
        <div class="stv-main-row">
          <!-- Left Dock: StudioAssetBin -->
          <div
            v-if="leftPanelOpen"
            v-show="!defaultWorkspace"
            class="stv-side stv-side--left"
            data-testid="studio-left-panel"
          >
            <StudioAssetBin
              ref="assetBinRef"
              :dashboard="editor.dashboard.value"
              :lyrics="editor.lyrics.value"
              :selected-seat-count="editor.selectedSeats.value.size"
              :has-selected-clip="Boolean(selectedClip)"
              :read-only="editor.readOnly.value"
              :active-preset="activePreset"
              :patterns="editor.savedPatterns.value"
              :patterns-loading="editor.patternsLoading.value"
              :patterns-saving="editor.patternsSaving.value"
              :patterns-error="editor.patternsError.value"
              :can-mutate-patterns="editor.canMutatePatterns.value"
              @select-preset="handleSelectPreset"
              @apply-preset-move="handleApplyPresetMove"
              @select-zone-seats="handleSelectZoneSeats"
              @bind-lyric-to-clip="handleBindLyricToClip"
              @add-lyric-block="handleAddLyricFromAssetBin"
              @save-pattern="handleSavePattern"
              @apply-pattern="handleApplyPattern"
              @rename-pattern="(id, name) => void editor.renameSavedPattern(id, name)"
              @delete-pattern="(id) => void editor.deleteSavedPattern(id)"
              @reload-patterns="handleReloadPatterns"
              @collapse="leftPanelOpen = false"
            />
          </div>

          <!-- Center: Program Monitor -->
          <main class="stv-monitor" data-testid="studio-program-monitor">
            <!-- Monitor Top Toolbar -->
            <div class="stv-monitor-bar">
              <div class="stv-monitor-group">
                <div class="stv-seg" role="group" aria-label="โหมดสีพรีวิว">
                  <button
                    type="button"
                    class="stv-seg-btn"
                    :class="{ 'stv-seg-btn--on': editor.colorLayer.value === 'resolved' }"
                    @click="editor.colorLayer.value = 'resolved'"
                  >
                    ภาพที่แสดงได้จริง
                  </button>
                  <button
                    type="button"
                    class="stv-seg-btn"
                    :class="{ 'stv-seg-btn--on': editor.colorLayer.value === 'target' }"
                    @click="editor.colorLayer.value = 'target'"
                  >
                    ภาพที่ต้องการ
                  </button>
                </div>

                <template v-if="!defaultWorkspace || displayOptsOpen">
                  <button
                    type="button"
                    class="stv-chip"
                    :class="{ 'stv-chip--on': editor.onionSkin.value }"
                    @click="editor.onionSkin.value = !editor.onionSkin.value"
                  >
                    👁 เงาเฟรมก่อน
                  </button>
                  <button
                    type="button"
                    class="stv-chip"
                    :class="{ 'stv-chip--on': editor.showZoneOverlay.value }"
                    @click="editor.showZoneOverlay.value = !editor.showZoneOverlay.value"
                  >
                    🗺️ กรอบโซน
                  </button>
                </template>
                <button
                  v-if="defaultWorkspace"
                  type="button"
                  class="stv-chip"
                  @click="displayOptsOpen = !displayOptsOpen"
                >
                  {{ displayOptsOpen ? 'ซ่อนตัวช่วย ▴' : 'ตัวช่วยมุมมอง ▾' }}
                </button>
                <button
                  type="button"
                  class="stv-chip"
                  :class="{ 'stv-chip--on': editor.reverse.value }"
                  @click="editor.reverse.value = !editor.reverse.value"
                >
                  {{ editor.reverse.value ? 'มุมมองนักเรียน' : 'มุมมองผู้ชม' }}
                </button>
              </div>

              <div class="stv-monitor-group">
                <span v-if="editor.statusMsg.value" class="stv-toast">{{ editor.statusMsg.value }}</span>
                <span v-if="editor.selectedSeats.value.size > 0" class="stv-seat-count">
                  เลือก {{ editor.selectedSeats.value.size }} ที่นั่ง
                </span>
                <button
                  v-if="editor.selectedSeats.value.size > 0"
                  type="button"
                  class="st-btn st-btn--ghost st-btn--sm"
                  @click="editor.clearSelectedSeats()"
                >
                  ล้างที่นั่ง
                </button>
              </div>
            </div>

            <!-- Stage Grid Canvas -->
            <div ref="stageCanvasEl" class="stv-stage-canvas" :class="{ 'stv-stage-canvas--fit': cleanWorkspace }" data-testid="studio-stage-canvas">
              <div class="stv-stage-inner">
                <RehearsalSeatGrid
                  :layout="editor.layout.value"
                  :model-value="cleanPreview ? noSeats : selectedSeatsArray"
                  :reverse="editor.reverse.value"
                  :colors="cleanPreview ? editor.compiled.value?.frames[editor.activeSliceIndex.value] ?? noColors : editor.currentFrameColors.value"
                  :onion-colors="cleanPreview ? noColors : editor.previousFrameColors.value"
                  :issue-seats="cleanPreview ? noIssues : editor.activeIssueSeats.value"
                  :zones="dashboardZones"
                  :show-zone-overlay="!cleanPreview && editor.showZoneOverlay.value"
                  :show-shortcuts="!cleanPreview"
                  :compact="cleanWorkspace"
                  :zoom="monitorZoom"
                  :target-brush="targetBrush"
                  :stage-width="stageSize.width"
                  :stage-height="stageSize.height"
                  @update:model-value="(seats) => { if (!cleanPreview) editor.setSelectedSeats(seats) }"
                  @update:reverse="handleReverseUpdate"
                  @brush-start="startBrush"
                  @brush-seat="(seat) => brushStroke?.seats.add(seat)"
                  @brush-finish="finishBrush"
                />
                <div v-if="cleanWorkspace" class="stv-stand-front">
                  {{ editor.reverse.value ? 'ด้านหน้าแสตน (มุมมองจากบนแสตน · นักเรียน)' : 'ด้านหน้าแสตน · ผู้ชม' }}
                </div>
              </div>
            </div>

            <div v-if="cleanWorkspace" class="stv-monitor-bar">
              <label class="stv-monitor-group">
                ขนาดผัง
                <select v-model.number="monitorZoom" class="stv-sel" aria-label="ขนาดผัง">
                  <option :value="1">พอดีแสตน</option>
                  <option :value="1.5">150%</option>
                  <option :value="2">200%</option>
                </select>
              </label>
              <button type="button" class="stv-chip" :aria-pressed="cleanPreview" @click="cleanPreview = !cleanPreview">ภาพสำหรับผู้ชม</button>
              <button
                v-if="selectedClip && !editor.readOnly.value && !cleanPreview && (!defaultWorkspace || editor.colorLayer.value === 'target')"
                type="button"
                class="stv-chip"
                :aria-pressed="targetBrush"
                @click="toggleBrush"
              >
                ระบายสีที่ต้องการ
              </button>
              <input v-if="targetBrush" v-model="brushColor" type="color" aria-label="สีสำหรับระบาย" class="h-7 w-9 rounded border border-line" />
              <button
                v-if="editor.compiled.value?.issues.length || editor.compileFatalError.value"
                type="button"
                class="stv-chip stv-chip--danger"
                @click="issuesOpen = true"
              >
                ดูและแก้ไขปัญหา · {{ editor.errorIssues.value.length }} ข้อผิดพลาด · {{ editor.warningIssues.value.length }} คำเตือน
              </button>
            </div>

            <!-- Default Mode: Equipment & Color Quick Palette Bar -->
            <div v-if="defaultWorkspace && !cleanPreview" class="stv-palette-bar" data-testid="studio-default-palette">
              <template v-if="editor.colorLayer.value === 'resolved'">
                <div class="stv-monitor-group">
                  <span class="stv-palette-label">มือ:</span>
                  <button
                    v-for="h in SWATCH_HANDS"
                    :key="h.value"
                    type="button"
                    class="stv-chip"
                    :class="{ 'stv-chip--on': (activePreset?.hand ?? 'ซ้าย') === h.value }"
                    :disabled="editor.readOnly.value"
                    @click="selectDefaultHand(h.value)"
                  >
                    {{ h.label }}
                  </button>
                </div>
                <div class="stv-monitor-group">
                  <button
                    v-for="sw in equipmentSwatches"
                    :key="`${sw.item}::${sw.face}`"
                    type="button"
                    class="stv-swatch-btn"
                    :class="{ 'stv-swatch-btn--on': activePreset?.visible !== false && activePreset?.item === sw.item && activePreset?.state === sw.face }"
                    :disabled="editor.readOnly.value"
                    @click="selectDefaultSwatch(sw.item, sw.face)"
                  >
                    <span
                      class="stv-swatch-dot"
                      :class="{ 'stv-swatch-dot--white': sw.hex.toUpperCase() === '#FFFFFF' }"
                      :style="{ backgroundColor: sw.hex }"
                    />
                    <span>{{ sw.item }} · {{ sw.face }}</span>
                  </button>
                  <button
                    type="button"
                    class="stv-swatch-btn"
                    :class="{ 'stv-swatch-btn--on': activePreset?.visible === false }"
                    :disabled="editor.readOnly.value"
                    @click="selectDefaultLower"
                  >
                    <span class="stv-swatch-dot stv-swatch-dot--empty" />
                    <span>ลดป้าย / เก็บท่า</span>
                  </button>
                </div>
              </template>
              <template v-else>
                <div class="stv-monitor-group">
                  <span class="stv-palette-label">ภาพที่ต้องการ (สีร่าง):</span>
                  <input v-model="brushColor" type="color" aria-label="เลือกสีที่ต้องการ" class="h-7 w-9 rounded border border-line" :disabled="editor.readOnly.value" />
                  <StageButton
                    v-if="selectedClip"
                    size="sm"
                    variant="outline"
                    :disabled="editor.readOnly.value || editor.selectedSeats.value.size === 0"
                    @click="editor.paintTargetsInClip(selectedClip.id, editor.selectedSeats.value, brushColor)"
                  >
                    ระบายสีที่เลือก ({{ editor.selectedSeats.value.size }})
                  </StageButton>
                </div>
                <StageButton
                  v-if="selectedClip"
                  size="sm"
                  :disabled="editor.readOnly.value"
                  @click="handleMatchTargets(selectedClip.id, selectedSeatsArray)"
                >
                  จับคู่สีกับอุปกรณ์จริงอัตโนมัติ
                </StageButton>
              </template>
            </div>

            <!-- Transport Bar -->
            <div class="stv-transport" data-testid="studio-transport-bar">
              <div class="stv-transport-controls">
                <button
                  type="button"
                  class="st-btn st-btn--outline st-btn--sm"
                  aria-label="คิวก่อนหน้า"
                  title="คิวก่อนหน้า (J)"
                  @click="editor.stepCue(-1)"
                >
                  ⏮
                </button>
                <button
                  type="button"
                  class="st-btn st-btn--solid st-btn--sm"
                  title="เล่น/หยุด (Space)"
                  data-testid="studio-play-btn"
                  @click="editor.togglePlay()"
                >
                  {{ editor.isPlaying.value ? '⏸ หยุด' : '▶ เล่น' }}
                </button>
                <button
                  type="button"
                  class="st-btn st-btn--outline st-btn--sm"
                  aria-label="คิวถัดไป"
                  title="คิวถัดไป"
                  @click="editor.stepCue(1)"
                >
                  ⏭
                </button>
                <span class="stv-timecode" data-testid="studio-timecode">
                  {{ formattedTimecode }}
                </span>
              </div>

              <div class="stv-transport-tempo">
                <label class="stv-tempo-field" :title="meterDescription">
                  <span>BPM</span>
                  <input
                    :value="editor.bpm.value"
                    type="number"
                    min="40"
                    max="240"
                    class="stv-num"
                    :disabled="editor.readOnly.value"
                    aria-label="ความเร็ว BPM"
                    @change="onBpmChange"
                  />
                </label>

                <label class="stv-tempo-field" :title="meterDescription">
                  <span>จังหวะ</span>
                  <select
                    :value="editor.meter.value"
                    class="stv-sel"
                    :disabled="editor.readOnly.value"
                    aria-label="สัดส่วนจังหวะ"
                    @change="onMeterChange"
                  >
                    <option v-for="m in meterOptions" :key="m" :value="m">{{ m }}</option>
                  </select>
                </label>

                <label class="stv-tempo-field" title="จังหวะนับเข้าก่อนบีต 0">
                  <span>นับเข้า</span>
                  <input
                    :value="editor.countInBeats.value"
                    type="number"
                    min="0"
                    max="64"
                    class="stv-num stv-num--xs"
                    :disabled="editor.readOnly.value"
                    aria-label="จังหวะนับเข้า"
                    @change="onCountInChange"
                  />
                </label>

                <button
                  type="button"
                  class="stv-chip"
                  :class="{ 'stv-chip--on': editor.metronomeEnabled.value }"
                  data-testid="studio-metronome-btn"
                  @click="editor.toggleMetronome()"
                >
                  🎵 เมโทรนอม
                </button>

                <button
                  v-if="editor.metronomeAudioState.value === 'suspended'"
                  type="button"
                  class="st-btn st-btn--outline st-btn--sm"
                  data-testid="studio-unlock-audio-btn"
                  @click="editor.unlockMetronomeAudio()"
                >
                  🔇 แตะเพื่อเปิดเสียงเคาะจังหวะ
                </button>
              </div>
            </div>
          </main>

          <!-- Right Dock: StudioInspector -->
          <div
            v-if="rightPanelOpen"
            class="stv-side stv-side--right"
            data-testid="studio-right-panel"
          >
            <div v-if="defaultWorkspace && editor.savedPatterns.value.length && selectedClip" class="stv-monitor-bar">
              <label class="stv-monitor-group">
                ท่าที่บันทึกไว้
                <select v-model="quickPatternId" class="stv-sel" aria-label="ท่าที่บันทึกไว้">
                  <option value="">เลือกท่า</option>
                  <option v-for="pattern in editor.savedPatterns.value" :key="pattern.id" :value="pattern.id">{{ pattern.name }}</option>
                </select>
              </label>
              <StageButton size="sm" variant="outline" :disabled="!quickPatternId || editor.readOnly.value" @click="applyQuickPattern">ใช้ท่า</StageButton>
            </div>
            <StudioInspector
              :layout="editor.layout.value"
              :dashboard="editor.dashboard.value"
              :lyrics="editor.lyrics.value"
              :selected-clip="selectedClip"
              :selected-clip-index="selectedClipIndex"
              :selected-lyric-block="defaultWorkspace ? null : selectedLyricBlock"
              :selected-overlay-track="defaultWorkspace ? null : editor.selectedOverlayTrack.value"
              :selected-overlay-clip="defaultWorkspace ? null : editor.selectedOverlayClip.value"
              :selected-section="defaultWorkspace ? null : editor.selectedSection.value"
              :overlay-tracks="editor.doc.value.overlay_tracks"
              :selected-seats="editor.selectedSeats.value"
              :compiled="editor.compiled.value"
              :compile-fatal-error="editor.compileFatalError.value"
              :read-only="editor.readOnly.value"
              :active-preset="activePreset"
              :ambiguous-seats="ambiguousSeats"
              :match-summary="matchSummary"
              :use-issues-drawer="cleanWorkspace"
              :compatible-move-seats="cleanWorkspace ? editor.compatibleMoveSeats : undefined"
              :simple="defaultWorkspace"
              :bpm="editor.bpm.value"
              @update-clip-meta="handleInspectorClipMeta"
              @apply-move="handleApplyMove"
              @clear-moves="(id, seats) => editor.clearMovesInClip(id, seats)"
              @paint-targets="(id, seats, hex) => editor.paintTargetsInClip(id, seats, hex)"
              @clear-targets="(id, seats) => editor.clearTargetsInClip(id, seats)"
              @match-targets="handleMatchTargets"
              @resolve-ambiguous="handleResolveAmbiguous"
              @update-lyric="(id, patch) => editor.updateLyric(id, patch)"
              @delete-lyric="(id) => editor.deleteLyric(id)"
              @clear-lyric-selection="editor.selectLyricBlock('')"
              @update-overlay-track="(trackId, patch) => editor.updateOverlayTrackAction(trackId, patch)"
              @update-overlay-clip="(trackId, clipId, patch) => editor.updateOverlayClipAction(trackId, clipId, patch)"
              @split-overlay-clip="handleInspectorSplitOverlayClip"
              @bake-wave-clip="(trackId, clipId) => editor.bakeWaveClipAction(trackId, clipId)"
              @delete-overlay-clip="(trackId, clipId) => editor.deleteOverlayClipAction(trackId, clipId)"
              @clear-overlay-selection="editor.clearSecondarySelections()"
              @update-section="(sectionId, patch) => editor.updateSectionAction(sectionId, patch)"
              @delete-section="(sectionId) => editor.deleteSectionAction(sectionId)"
              @clear-section-selection="editor.clearSecondarySelections()"
              @save-clip-as-pattern="handleFocusSavePattern"
              @clear-selected-seats="editor.clearSelectedSeats()"
              @jump-to-issue="handleJumpToIssue"
              @collapse="rightPanelOpen = false"
            />
          </div>
        </div>

        <StudioIssuesDrawer
          v-if="cleanWorkspace"
          v-model="issuesOpen"
          :compiled="editor.compiled.value"
          :fatal-error="editor.compileFatalError.value"
          :layout="editor.layout.value"
          @select="(issue, seats) => { handleJumpToIssue(issue); editor.setSelectedSeats(seats) }"
          @equipment="router.push({ name: 'stand-stand', params: { projectId }, query: { mode: 'equipment', layout: editor.layout.value?.id } })"
        />
        <StudioTimingGuard v-if="cleanWorkspace" v-model="timingOpen" :plan="pendingTiming" :read-only="editor.readOnly.value" @choose="chooseTiming" @advanced="openTimingInAdvanced" />
        <StudioDialog v-if="cleanWorkspace" v-model="publishReview" title="ตรวจและเผยแพร่เพลง" heading-id="studio-publish-heading">
          <p class="mb-2 font-semibold">{{ editor.title.value }}</p>
          <p>{{ editor.clipRanges.value.length }} ท่าเชียร์ · {{ editor.totalBeats.value }} จังหวะ</p>
          <p v-if="editor.publishedReleaseId.value" class="mt-2 break-all text-sm">
            ฉบับที่นักเรียนใช้อยู่ <span class="st-mono">{{ editor.publishedReleaseId.value }}</span>
          </p>
          <p class="my-3">{{ editor.dirty.value ? 'ระบบจะบันทึกฉบับร่างนี้และเผยแพร่ให้ผู้ใช้ที่เข้าถึงงานได้' : 'ยืนยันให้นักเรียนและทีมงานใช้ฉบับที่ตรวจแล้วนี้' }}</p>
          <div v-if="editor.warningIssues.value.length" class="stv-banner stv-banner--warn">
            <div class="stv-banner-body">
              <strong>{{ editor.warningIssues.value.length }} คำเตือนที่ยังเผยแพร่ได้</strong>
              <ul class="list-disc ps-5">
                <li v-for="(warning, index) in editor.warningIssues.value" :key="index">{{ warning.message }}</li>
              </ul>
            </div>
          </div>
          <StageButton class="mt-3" :disabled="!editor.canPublish.value" data-testid="studio-confirm-publish" @click="confirmPublish">ยืนยันเผยแพร่</StageButton>
        </StudioDialog>

        <!-- Bottom Dock: Resizable StudioTimeline -->
        <section
          v-show="!defaultWorkspace"
          ref="timelineDock"
          class="stv-timeline-dock"
          :style="{ height: `${timelineHeight}px` }"
          data-testid="studio-bottom-panel"
        >
          <StudioTimeline
            :doc="editor.doc.value"
            :clip-ranges="editor.clipRanges.value"
            :compiled="editor.compiled.value"
            :bpm="editor.bpm.value"
            :meter="editor.meter.value"
            :count-in-beats="editor.countInBeats.value"
            :total-beats="editor.totalBeats.value"
            :total-ms="editor.totalMs.value"
            :playhead-beat="editor.playheadBeat.value"
            :selected-clip-id="editor.selectedClipId.value"
            :selected-lyric-block-id="editor.selectedLyricBlockId.value"
            :selected-overlay-track-id="editor.selectedOverlayTrackId.value"
            :selected-overlay-clip-id="editor.selectedOverlayClipId.value"
            :selected-section-id="editor.selectedSectionId.value"
            :editor-mode="editor.editorMode.value"
            :edit-mode="editor.editMode.value"
            :zones="editor.dashboard.value?.zones ?? []"
            :read-only="editor.readOnly.value"
            :clean-workspace="cleanWorkspace"
            @update:editor-mode="(m) => (editor.editorMode.value = m)"
            @update:edit-mode="(m) => editor.setEditMode(m)"
            @select-clip="(id, seek) => editor.selectClip(id, seek)"
            @select-lyric-block="(id, seek) => editor.selectLyricBlock(id, seek)"
            @select-overlay-clip="(trackId, clipId, seek) => editor.selectOverlayClip(trackId, clipId, seek)"
            @select-section="(sectionId, seek) => editor.selectSection(sectionId, seek)"
            @seek-beat="(b) => editor.seekBeat(b)"
            @add-clip="editor.addClip()"
            @duplicate-clip="(id) => editor.duplicateClip(id)"
            @split-clip="(id, beat) => editor.splitClipAtBeat(id, beat)"
            @merge-next-clip="(id) => editor.mergeWithNextClip(id)"
            @merge-rejected="handleMergeRejected"
            @delete-clip="(id) => editor.deleteClip(id)"
            @reorder-clip="(id, targetIdx) => editor.reorderClip(id, targetIdx)"
            @trim-clip="(id, beats) => editor.trimClip(id, beats)"
            @rolling-trim="(leftClipId, delta) => editor.rollingTrimClips(leftClipId, delta)"
            @update-clip-meta="(id, patch) => editor.updateClipMeta(id, patch)"
            @add-lyric-block="handleTimelineAddLyric"
            @move-lyric="(id, beat) => editor.moveLyric(id, beat)"
            @trim-lyric="(id, beats) => editor.trimLyric(id, beats)"
            @toggle-lyric-sync-lock="editor.toggleLyricSyncLock()"
            @open-wave-modal="openWaveModal"
            @add-overlay-track="editor.addOverlayTrackAction()"
            @reorder-overlay-track="(trackId, targetIndex) => editor.reorderOverlayTrackAction(trackId, targetIndex)"
            @toggle-overlay-mute="(trackId) => editor.toggleOverlayTrackMute(trackId)"
            @toggle-overlay-sync-lock="(trackId) => editor.toggleOverlayTrackSyncLock(trackId)"
            @delete-overlay-track="(trackId) => editor.deleteOverlayTrackAction(trackId)"
            @add-overlay-clip="handleTimelineAddOverlayClip"
            @move-overlay-clip="(trackId, clipId, beat) => editor.moveOverlayClipAction(trackId, clipId, beat)"
            @trim-overlay-clip="(trackId, clipId, beats) => editor.trimOverlayClipAction(trackId, clipId, beats)"
            @trim-overlay-clip-left="(trackId, clipId, startBeat) => editor.trimOverlayClipLeftAction(trackId, clipId, startBeat)"
            @split-overlay-clip="(trackId, clipId, beat) => editor.splitOverlayClipAction(trackId, clipId, beat)"
            @delete-overlay-clip="(trackId, clipId) => editor.deleteOverlayClipAction(trackId, clipId)"
            @add-section="(startBeat) => editor.addSectionAction({ start_beat: startBeat })"
            @move-section="(id, beat) => editor.moveSectionAction(id, beat)"
            @trim-section="(id, beats) => editor.trimSectionAction(id, beats)"
            @delete-section="(id) => editor.deleteSectionAction(id)"
            @begin-transaction="editor.beginTransaction()"
            @commit-transaction="editor.commitTransaction()"
            @cancel-transaction="editor.cancelTransaction()"
            @resize-height="handleTimelineResize"
          />
        </section>
      </div>

      <!-- Phase 4 Wave Generator Modal -->
      <StudioWaveModal
        :open="waveModalOpen"
        :layout="editor.layout.value"
        :dashboard="editor.dashboard.value"
        :overlay-tracks="editor.doc.value.overlay_tracks"
        :selected-seats="editor.selectedSeats.value"
        :playhead-beat="editor.playheadBeat.value"
        :total-beats="editor.totalBeats.value"
        :active-preset="activePreset"
        :read-only="editor.readOnly.value"
        @close="waveModalOpen = false"
        @create-wave="handleCreateWave"
      />

      <!-- Dirty Route Leave Confirmation Modal -->
      <div
        v-if="pendingLeaveRoute"
        class="stv-modal-bg"
        role="dialog"
        aria-modal="true"
        aria-label="ยืนยันการออกจาก Studio"
        data-testid="dirty-leave-modal"
      >
        <div class="stv-modal">
          <h3>มีการแก้ไขที่ยังไม่ได้บันทึก</h3>
          <p>
            หากออกจากหน้านี้ตอนนี้ การเปลี่ยนแปลงจะยังไม่ถูกบันทึกลงเซิร์ฟเวอร์
            (ระบบจะเก็บฉบับร่างสำรองไว้บนเครื่องนี้ให้ชั่วคราว)
          </p>
          <div class="stv-modal-actions">
            <StageButton variant="outline" size="sm" @click="cancelLeave">
              อยู่ต่อ
            </StageButton>
            <StageButton
              size="sm"
              data-testid="confirm-leave-btn"
              @click="confirmLeaveWithoutSaving"
            >
              ออกโดยไม่บันทึก
            </StageButton>
          </div>
        </div>
      </div>
    </div>
  </div>
</template>

<style scoped>
.stv-outer {
  height: 100vh;
  width: 100%;
  overflow: hidden;
}

.stv-screen {
  display: flex;
  flex-direction: column;
  height: 100%;
  width: 100%;
  background: var(--st-bg);
  color: var(--st-text);
  overflow: hidden;
}

/* 48px Studio Header */
.stv-header {
  height: 48px;
  flex-shrink: 0;
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
  padding: 0 12px;
  background: var(--st-panel);
  border-bottom: 1px solid var(--st-line);
}

.stv-header-left,
.stv-header-right {
  display: flex;
  align-items: center;
  gap: 6px;
  min-width: 0;
}

.stv-panel-toggle {
  font-family: 'JetBrains Mono', monospace;
  font-weight: 700;
  min-width: 28px;
}

.stv-panel-toggle--on {
  background: var(--st-panel-2);
  border-color: var(--st-line-strong);
}

.stv-code {
  padding: 2px 6px;
  border-radius: 4px;
  background: var(--st-panel-2);
  border: 1px solid var(--st-line);
  font-family: 'JetBrains Mono', monospace;
  font-size: 11px;
  font-weight: 700;
  color: var(--st-text-2);
  flex-shrink: 0;
}

.stv-title-input {
  width: clamp(140px, 24vw, 280px);
  padding: 4px 8px;
  border: 1px solid transparent;
  border-radius: 6px;
  background: transparent;
  color: var(--st-text);
  font-size: 14px;
  font-weight: 600;
}

.stv-title-input:hover,
.stv-title-input:focus {
  background: var(--st-panel-2);
  border-color: var(--st-line-strong);
  outline: none;
}

.stv-title-readonly {
  margin: 0;
  font-size: 14px;
  font-weight: 600;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}

.stv-status-pill {
  padding: 2px 8px;
  border-radius: 999px;
  font-size: 11px;
  font-weight: 600;
  white-space: nowrap;
  flex-shrink: 0;
}

.stv-status-pill--saved {
  background: color-mix(in srgb, var(--st-ok) 18%, var(--st-panel-2));
  color: var(--st-ok);
}

.stv-status-pill--dirty {
  background: color-mix(in srgb, var(--st-warn) 18%, var(--st-panel-2));
  color: var(--st-warn);
}

.stv-status-pill--saving {
  background: color-mix(in srgb, var(--st-info) 18%, var(--st-panel-2));
  color: var(--st-info);
}

.stv-status-pill--conflict {
  background: color-mix(in srgb, var(--st-danger) 20%, var(--st-panel-2));
  color: var(--st-danger);
}

.stv-status-pill--readonly {
  background: var(--st-panel-2);
  color: var(--st-text-2);
  border: 1px solid var(--st-line);
}

.stv-count {
  margin-left: 3px;
  font-family: 'JetBrains Mono', monospace;
  font-size: 11px;
  font-variant-numeric: tabular-nums;
  opacity: 0.8;
}

/* Contextual Banners */
.stv-banners {
  display: flex;
  flex-direction: column;
  flex-shrink: 0;
}

.stv-banner {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
  padding: 8px 14px;
  border-bottom: 1px solid var(--st-line);
  font-size: 12px;
}

.stv-banner-body {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 6px 10px;
  min-width: 0;
}

.stv-banner-actions {
  display: flex;
  align-items: center;
  gap: 6px;
  flex-shrink: 0;
}

.stv-banner--danger {
  background: color-mix(in srgb, var(--st-danger) 16%, var(--st-panel));
  color: var(--st-text);
  border-left: 3px solid var(--st-danger);
}

.stv-banner--warn {
  background: color-mix(in srgb, var(--st-warn) 15%, var(--st-panel));
  color: var(--st-text);
  border-left: 3px solid var(--st-warn);
}

.stv-banner--info {
  background: color-mix(in srgb, var(--st-info) 15%, var(--st-panel));
  color: var(--st-text);
  border-left: 3px solid var(--st-info);
}

/* Loading / Error Screen */
.stv-state-screen {
  flex: 1;
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  gap: 12px;
  padding: 24px;
  color: var(--st-text-2);
  font-size: 14px;
}

.stv-state-error {
  margin: 0;
  color: var(--st-danger);
  font-weight: 600;
}

/* Main 4-Panel Workspace */
.stv-workspace {
  flex: 1;
  min-height: 0;
  display: flex;
  flex-direction: column;
  overflow: hidden;
}

.stv-main-row {
  flex: 1;
  min-height: 0;
  display: flex;
  position: relative;
  overflow: hidden;
}

.stv-workspace--default {
  display: grid;
  grid-template-columns: 208px minmax(0, 1fr);
  grid-template-areas: 'cues monitor';
}
.stv-workspace--default > .stv-main-row { grid-area: monitor; }
.stv-workspace--default > .default-cues { grid-area: cues; }
@media (max-height: 800px), (max-width: 900px) {
  .stv-workspace--default {
    grid-template-columns: minmax(0, 1fr);
    grid-template-rows: minmax(0, 1fr) auto;
    grid-template-areas: 'monitor' 'cues';
  }
}

.stv-side {
  flex-shrink: 0;
  height: 100%;
  min-height: 0;
  display: flex;
  flex-direction: column;
  background: var(--st-panel);
  overflow: hidden;
  contain: layout style;
}

.stv-side--left {
  width: 268px;
  border-right: 1px solid var(--st-line);
}

.stv-side--right {
  width: 320px;
  border-left: 1px solid var(--st-line);
}

@media (max-width: 1023px) {
  .stv-side {
    position: absolute;
    top: 0;
    bottom: 0;
    z-index: 30;
    width: min(320px, 88vw);
    box-shadow: 0 10px 30px rgba(0, 0, 0, 0.6);
  }
  .stv-side--left {
    left: 0;
  }
  .stv-side--right {
    right: 0;
  }
}

/* Program Monitor */
.stv-monitor {
  flex: 1;
  min-width: 0;
  min-height: 0;
  display: flex;
  flex-direction: column;
  background: var(--st-bg);
  overflow: hidden;
  contain: layout style;
}

.stv-monitor-bar {
  flex-shrink: 0;
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  padding: 6px 12px;
  background: var(--st-panel);
  border-bottom: 1px solid var(--st-line);
}

.stv-monitor-group {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 6px;
}

.stv-seg {
  display: inline-flex;
  border: 1px solid var(--st-line);
  border-radius: 6px;
  overflow: hidden;
  background: var(--st-panel-2);
}

.stv-seg-btn {
  border: 0;
  background: transparent;
  color: var(--st-text-2);
  padding: 4px 8px;
  font-size: 12px;
  cursor: pointer;
}

.stv-seg-btn--on {
  background: color-mix(in srgb, var(--st-accent) 22%, var(--st-panel-2));
  color: var(--st-text);
  font-weight: 600;
}

.stv-chip {
  padding: 4px 8px;
  border-radius: 6px;
  border: 1px solid var(--st-line);
  background: var(--st-panel-2);
  color: var(--st-text-2);
  font-size: 12px;
  cursor: pointer;
}

.stv-chip--on {
  border-color: var(--st-accent);
  background: color-mix(in srgb, var(--st-accent) 20%, var(--st-panel-2));
  color: var(--st-text);
  font-weight: 600;
}

.stv-toast {
  font-size: 12px;
  color: var(--st-ok);
  font-weight: 600;
}
.stv-stand-front {
  text-align: center;
  color: var(--st-text-2);
  font-size: 11px;
  padding-top: 6px;
  margin-top: 6px;
  border-top: 1px solid var(--st-line);
}
.stv-palette-bar {
  flex-shrink: 0;
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  padding: 6px 12px;
  background: var(--st-panel);
  border-top: 1px solid var(--st-line);
}
.stv-palette-label {
  font-size: 12px;
  font-weight: 600;
  color: var(--st-text-2);
}
.stv-swatch-btn {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  padding: 4px 9px;
  border: 1px solid var(--st-line);
  border-radius: 6px;
  background: var(--st-panel-2);
  color: var(--st-text);
  font-size: 12px;
}
.stv-swatch-btn--on {
  border-color: var(--st-brand);
  background: var(--st-brand-soft);
  font-weight: 600;
}
.stv-swatch-dot {
  width: 14px;
  height: 14px;
  border-radius: 4px;
  flex-shrink: 0;
}
.stv-swatch-dot--white {
  box-shadow: inset 0 0 0 1px var(--st-white-cell-line);
}
.stv-swatch-dot--empty {
  background: var(--st-panel);
  border: 1px dashed var(--st-line-strong);
}
.stv-chip--danger {
  border-color: var(--st-danger);
  color: var(--st-danger);
}

.stv-seat-count {
  padding: 2px 8px;
  border-radius: 999px;
  background: color-mix(in srgb, var(--st-info) 18%, var(--st-panel-2));
  color: var(--st-info);
  font-size: 11px;
  font-weight: 600;
}

.stv-stage-canvas {
  flex: 1;
  min-height: 0;
  overflow: auto;
  display: flex;
  align-items: center;
  justify-content: center;
  padding: 12px;
  contain: layout style;
}

.stv-stage-inner {
  width: 100%;
  max-width: 960px;
}
.stv-stage-canvas--fit {
  display: block;
}
.stv-stage-canvas--fit .stv-stage-inner {
  min-height: 100%;
  max-width: none;
  display: grid;
  align-items: center;
}
.stv-clean .stv-side--left { width: 240px; }
.stv-clean .stv-timeline-dock { max-height: min(54%, 520px); }
.stv-clean .stv-monitor { border-inline: 1px solid var(--st-line); }
.stv-clean .stv-header { min-height: 48px; height: auto; flex-wrap: wrap; padding-block: 4px; }

/* Transport Bar */
.stv-transport {
  flex-shrink: 0;
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  padding: 6px 12px;
  background: var(--st-panel);
  border-top: 1px solid var(--st-line);
}

.stv-transport-controls,
.stv-transport-tempo {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 6px;
}

.stv-timecode {
  min-width: 15ch;
  text-align: center;
  padding: 3px 8px;
  border-radius: 6px;
  background: var(--st-panel-2);
  border: 1px solid var(--st-line);
  font-family: 'JetBrains Mono', monospace;
  font-variant-numeric: tabular-nums;
  font-size: 12px;
  color: var(--st-text);
}

.stv-tempo-field {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  font-size: 11px;
  color: var(--st-text-2);
}

.stv-num,
.stv-sel {
  padding: 3px 6px;
  border-radius: 5px;
  border: 1px solid var(--st-line);
  background: var(--st-panel-2);
  color: var(--st-text);
  font-family: 'JetBrains Mono', monospace;
  font-variant-numeric: tabular-nums;
  font-size: 12px;
}

.stv-num {
  width: 58px;
}

.stv-num--xs {
  width: 46px;
}

/* Bottom Timeline Dock */
.stv-timeline-dock {
  flex-shrink: 0;
  min-height: 180px;
  max-height: 520px;
  border-top: 1px solid var(--st-line);
  background: var(--st-panel);
  overflow: hidden;
  display: flex;
  flex-direction: column;
}

/* Dirty Leave Modal */
.stv-modal-bg {
  position: fixed;
  inset: 0;
  z-index: 70;
  background: rgba(0, 0, 0, 0.72);
  display: flex;
  align-items: center;
  justify-content: center;
  padding: 16px;
}

.stv-modal {
  width: min(420px, 100%);
  padding: 18px;
  border-radius: 10px;
  background: var(--st-panel);
  border: 1px solid var(--st-line-strong);
  display: grid;
  gap: 10px;
}

.stv-modal h3 {
  margin: 0;
  font-size: 15px;
  color: var(--st-text);
}

.stv-modal p {
  margin: 0;
  font-size: 13px;
  color: var(--st-text-2);
  line-height: 1.5;
}

.stv-modal-actions {
  display: flex;
  justify-content: flex-end;
  gap: 8px;
  margin-top: 4px;
}
</style>
