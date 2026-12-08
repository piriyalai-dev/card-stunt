import { computed, getCurrentInstance, markRaw, onBeforeUnmount, ref, shallowRef, watch, type ComputedRef, type Ref } from 'vue'
import type { StandLayout } from '@/types/stand'
import {
  MAX_SAVED_PATTERNS,
  beatToMs,
  compileTimeline,
  isMoveCompatible,
  resolveOverlayTargetSeats,
  TimelineCompilerError,
  type BaseStateClip,
  type CompiledCue,
  type CompiledIssue,
  type CompiledTimeline,
  type CompilerEquipment,
  type CompilerMoveInput,
  type Hand,
  type ItemKind,
  type LyricTimelineBlock,
  type OverlayClip,
  type OverlayTrack,
  type SignalKind,
  type SongSectionMarker,
  type TargetSelector,
  type TimelineSourceDoc,
  type TimelineUpgradeBlocker,
  type WaveSpec,
  type ZoneCellInput,
} from '@/lib/stand/timelineCompiler'
import {
  LookaheadMetronome,
  type AudioContextLike,
  type MetronomeAudioState,
} from '@/lib/stand/metronome'
import {
  addBaseClip,
  addLyricBlock,
  applyMoveToBaseClip,
  canMergeBaseClips,
  clearMovesOnBaseClip,
  clearTargetsOnBaseClip,
  computeBaseClipRanges,
  createInitialStudioDoc,
  deleteBaseClip,
  deleteLyricBlock,
  duplicateBaseClip,
  findBaseClipAtBeat,
  findSliceIndexAtBeat,
  matchTargetsOnBaseClip,
  mergeBaseClips,
  moveLyricBlock,
  paintTargetsOnBaseClip,
  reorderBaseClip,
  splitBaseClipAtBeat,
  trimBaseClip,
  trimLyricBlock,
  updateBaseClipMeta,
  updateLyricBlock,
  type BaseClipRange,
  type StudioOpResult,
  type TargetMatchResult,
} from '@/lib/stand/studioOps'
import {
  addOverlayClip,
  addOverlayTrack,
  addSectionMarker,
  applyPatternToBaseClip,
  applyRippleToSyncedTracks,
  bakeWaveOverlayClip,
  createPatternFromBaseClip,
  deleteOverlayClip,
  deleteOverlayTrack,
  deleteSectionMarker,
  moveOverlayClip,
  moveSectionMarker,
  reorderOverlayTrack,
  rippleAddBaseClip,
  rippleDeleteBaseClip,
  rippleTrimBaseClip,
  rollingTrimBaseClips,
  setLyricSyncLocked,
  splitOverlayClipAtBeat,
  trimOverlayClip,
  trimOverlayClipLeft,
  trimSectionMarker,
  updateOverlayClip,
  updateOverlayTrack,
  updateSectionMarker,
  type AddOverlayClipInput,
  type BakeWaveResult,
  type OverlayClipMutationResult,
} from '@/lib/stand/studioAdvancedOps'
import { StandApiError } from '@/services/stand/api'
import { preflightDefaultTiming, type DefaultTimingEdit, type DefaultTimingPlan, type TimingChoice } from '@/lib/stand/studioTimingPreflight'
import { getLayout } from '@/services/stand/layouts'
import {
  fetchDashboard,
  fetchPatterns,
  fetchSong,
  publishSong,
  savePatterns,
  saveSong,
  type Dashboard,
  type Kit,
  type SavedPattern,
  type SongResponse,
} from '@/services/stand/rehearsal'
import {
  classifyStudioDraft,
  clearStudioDraft,
  readStudioDraft,
  writeStudioDraft,
  type StudioRecoveryDraft,
} from '@/services/stand/studioDraftCache'

export const MAX_UNDO_STEPS = 50
export const DEFAULT_AUTOSAVE_DEBOUNCE_MS = 1_500

export type StudioSaveStatus = 'saved' | 'dirty' | 'saving' | 'conflict'
export type StudioColorLayer = 'resolved' | 'target'
export type StudioEditorMode = 'timeline' | 'quick-table'
export type StudioEditMode = 'normal' | 'ripple' | 'rolling'

export interface CreateWaveClipPayload {
  trackId: string | null
  newTrackName?: string
  clip: AddOverlayClipInput
}

export interface ReviewedRevisions {
  equipmentVersion: number
  zonesVersion: number
  layoutUpdatedAt: string
}

export interface StudioRecoveryState {
  draft: StudioRecoveryDraft
  status: 'recoverable' | 'recoverable_with_drift' | 'stale_song_version'
  driftDetails: string[]
}

export interface UseStudioEditorOptions {
  projectId: () => number
  userId: () => number | null
  canEdit: () => boolean
  autosaveDebounceMs?: number
  createAudioContext?: () => AudioContextLike | null
  now?: () => number
  idFactory?: () => string
  storage?: Storage | null
}

interface StudioSnapshot {
  title: string
  bpm: number
  meter: string
  countInBeats: number
  lyrics: string[]
  doc: TimelineSourceDoc
}

const VALID_ITEM_KINDS = new Set<ItemKind>(['หน้าเดียว', 'สองหน้า', 'เปิดปิด'])
const VALID_HANDS = new Set<Hand>(['ซ้าย', 'ขวา', 'สองมือ'])

function defaultIdFactory(): string {
  if (typeof crypto !== 'undefined' && typeof crypto.randomUUID === 'function') {
    return crypto.randomUUID()
  }
  return `st-${Date.now()}-${Math.random().toString(36).slice(2, 10)}`
}

function cloneDoc(doc: TimelineSourceDoc): TimelineSourceDoc {
  return JSON.parse(JSON.stringify(doc)) as TimelineSourceDoc
}

function toCompilerEquipment(kit: Kit | null | undefined): Partial<CompilerEquipment> | null {
  if (!kit) return null
  const items: CompilerEquipment['items'] = {}
  for (const [name, item] of Object.entries(kit.items ?? {})) {
    const kind: ItemKind = VALID_ITEM_KINDS.has(item.kind as ItemKind)
      ? (item.kind as ItemKind)
      : 'หน้าเดียว'
    items[name] = {
      kind,
      states: { ...item.states },
    }
  }
  const seats: CompilerEquipment['seats'] = {}
  for (const [seatKey, holdings] of Object.entries(kit.seats ?? {})) {
    seats[seatKey] = holdings
      .filter((h) => VALID_HANDS.has(h.hand as Hand))
      .map((h) => ({ item: h.item, hand: h.hand as Hand }))
  }
  return { items, seats }
}

function toZonesById(dashboard: Dashboard | null): Record<number, ZoneCellInput[]> {
  const out: Record<number, ZoneCellInput[]> = {}
  for (const z of dashboard?.zones ?? []) {
    out[z.id] = z.cells.map((c) => ({ row: c.row, col: c.col }))
  }
  return out
}

function clampBpm(value: number): number {
  const n = Math.round(Number.isFinite(value) ? value : 120)
  return Math.max(40, Math.min(240, n))
}

function clampCountIn(value: number): number {
  const n = Math.trunc(Number.isFinite(value) ? value : 0)
  return Math.max(0, Math.min(64, n))
}

function canonicalBlockedSeats(layout: StandLayout): string {
  return [...(layout.blocked_seats ?? [])]
    .map((b) => `${Math.trunc(b.row)},${Math.trunc(b.col)}`)
    .sort()
    .join('|')
}

function isSameLayoutGeometry(a: StandLayout, b: StandLayout): boolean {
  return (
    a.rows === b.rows &&
    a.cols === b.cols &&
    a.row_direction === b.row_direction &&
    a.col_direction === b.col_direction &&
    a.row_label_style === b.row_label_style &&
    a.col_label_style === b.col_label_style &&
    a.row_label_prefix === b.row_label_prefix &&
    a.col_label_prefix === b.col_label_prefix &&
    canonicalBlockedSeats(a) === canonicalBlockedSeats(b)
  )
}

export interface UseStudioEditorReturn {
  // Context & Layer 1 (documentState)
  layout: Ref<StandLayout | null>
  dashboard: Ref<Dashboard | null>
  songId: Ref<number>
  songVersion: Ref<number>
  creationKey: Ref<string>
  isTimelinePersisted: Ref<boolean>
  upgradeBlocker: Ref<TimelineUpgradeBlocker | null>
  isBlockedLegacy: ComputedRef<boolean>
  title: Ref<string>
  showCode: Ref<string | null>
  bpm: Ref<number>
  meter: Ref<string>
  countInBeats: Ref<number>
  defaultBeats: Ref<number>
  lyrics: Ref<string[]>
  doc: Ref<TimelineSourceDoc>
  reviewedRevisions: Ref<ReviewedRevisions | null>
  hasPublishedRelease: Ref<boolean>
  publishedReleaseId: Ref<string | null>
  hasUnpublishedChanges: Ref<boolean>

  // Layer 2 (compiledTimeline)
  compiled: ComputedRef<CompiledTimeline | null>
  compileFatalError: ComputedRef<string>
  clipRanges: ComputedRef<BaseClipRange[]>
  totalBeats: ComputedRef<number>
  totalMs: ComputedRef<number>
  activeSliceIndex: ComputedRef<number>
  activeCue: ComputedRef<CompiledCue | null>
  activeBaseClipRange: ComputedRef<BaseClipRange | null>
  currentFrameColors: ComputedRef<Record<string, string>>
  compatibleMoveSeats: (move: CompilerMoveInput, seats: readonly string[]) => string[]
  previewDefaultTiming: (edit: DefaultTimingEdit) => DefaultTimingPlan
  applyDefaultTiming: (plan: DefaultTimingPlan, choice: TimingChoice) => boolean
  previousFrameColors: ComputedRef<Record<string, string>>
  activeIssueSeats: ComputedRef<Set<string>>
  errorIssues: ComputedRef<CompiledIssue[]>
  warningIssues: ComputedRef<CompiledIssue[]>
  canPublish: ComputedRef<boolean>

  // Layer 3 (previewState & editorState)
  loading: Ref<boolean>
  ready: Ref<boolean>
  publishing: Ref<boolean>
  readOnly: ComputedRef<boolean>
  playheadBeat: Ref<number>
  isPlaying: Ref<boolean>
  metronomeEnabled: Ref<boolean>
  metronomeAudioState: Ref<MetronomeAudioState>
  selectedClipId: Ref<string>
  selectedLyricBlockId: Ref<string>
  selectedOverlayTrackId: Ref<string>
  selectedOverlayClipId: Ref<string>
  selectedSectionId: Ref<string>
  selectedOverlayTrack: ComputedRef<OverlayTrack | null>
  selectedOverlayClip: ComputedRef<OverlayClip | null>
  selectedSection: ComputedRef<SongSectionMarker | null>
  selectedSeats: Ref<Set<string>>
  colorLayer: Ref<StudioColorLayer>
  reverse: Ref<boolean>
  onionSkin: Ref<boolean>
  showZoneOverlay: Ref<boolean>
  editorMode: Ref<StudioEditorMode>
  editMode: Ref<StudioEditMode>
  savedPatterns: Ref<SavedPattern[]>
  patternsVersion: Ref<number>
  patternsLoading: Ref<boolean>
  patternsSaving: Ref<boolean>
  patternsError: Ref<string>
  canMutatePatterns: ComputedRef<boolean>
  saveStatus: Ref<StudioSaveStatus>
  dirty: Ref<boolean>
  errorMsg: Ref<string>
  statusMsg: Ref<string>
  publishWarnings: Ref<CompiledIssue[]>
  dependencyDriftNotice: Ref<string>
  recoveryState: Ref<StudioRecoveryState | null>

  // Undo/Redo & Drag Transaction Coalescing
  canUndo: ComputedRef<boolean>
  canRedo: ComputedRef<boolean>
  undoCount: ComputedRef<number>
  redoCount: ComputedRef<number>
  inTransaction: Ref<boolean>
  applyMutation: (mutator: () => boolean | void) => boolean
  beginTransaction: () => void
  commitTransaction: () => boolean
  cancelTransaction: () => boolean
  undo: () => boolean
  redo: () => boolean

  // Document & NLE Operations
  setTitle: (next: string) => boolean
  setBpm: (next: number) => boolean
  setMeter: (next: string) => boolean
  setCountInBeats: (next: number) => boolean
  setLyrics: (lines: string[]) => boolean
  addClip: (
    opts?: Partial<{
      duration_beats: number
      signal: string
      kind: SignalKind
      line: number | null
      highlight: string
      movement_confirmed: boolean
      insertAfterId: string | null
    }>,
  ) => string | null
  updateClipMeta: (
    clipId: string,
    patch: Partial<
      Pick<
        BaseStateClip,
        'duration_beats' | 'signal' | 'kind' | 'line' | 'highlight' | 'movement_confirmed'
      >
    >,
  ) => boolean
  trimClip: (clipId: string, nextDurationBeats: number) => boolean
  reorderClip: (clipId: string, targetIndex: number) => boolean
  deleteClip: (clipId: string) => boolean
  splitClipAtBeat: (clipId: string, splitBeat: number) => StudioOpResult
  duplicateClip: (clipId: string) => StudioOpResult
  canMergeWithNext: (clipId: string) => { ok: true } | { ok: false; reason: string }
  mergeWithNextClip: (clipId: string) => StudioOpResult
  applyMoveToClip: (clipId: string, seats: Iterable<string>, move: CompilerMoveInput) => boolean
  clearMovesInClip: (clipId: string, seats: Iterable<string>) => boolean
  paintTargetsInClip: (clipId: string, seats: Iterable<string>, colorHex: string) => boolean
  clearTargetsInClip: (clipId: string, seats: Iterable<string>) => boolean
  matchTargetsInClip: (clipId: string, seats?: Iterable<string>) => TargetMatchResult | null
  addLyric: (
    opts?: Partial<{
      start_beat: number
      duration_beats: number
      kind: SignalKind
      line_no: number | null
      text: string
      highlight: string
    }>,
  ) => string | null
  updateLyric: (
    blockId: string,
    patch: Partial<
      Pick<LyricTimelineBlock, 'start_beat' | 'duration_beats' | 'kind' | 'line_no' | 'text' | 'highlight'>
    >,
  ) => boolean
  moveLyric: (blockId: string, nextStartBeat: number) => boolean
  trimLyric: (blockId: string, nextDurationBeats: number) => boolean
  deleteLyric: (blockId: string) => boolean
  setEditMode: (mode: StudioEditMode) => void
  rollingTrimClips: (leftClipId: string, deltaBeats: number) => boolean
  toggleLyricSyncLock: () => boolean

  // Overlay Tracks, Overlay Clips, Wave & Bake Wave (Phase 4)
  addOverlayTrackAction: (
    opts?: Partial<{
      name: string
      default_target: TargetSelector
      muted: boolean
      sync_locked: boolean
    }>,
  ) => StudioOpResult
  updateOverlayTrackAction: (
    trackId: string,
    patch: Partial<Pick<OverlayTrack, 'name' | 'default_target' | 'muted' | 'sync_locked'>>,
  ) => StudioOpResult
  reorderOverlayTrackAction: (trackId: string, targetIndex: number) => boolean
  deleteOverlayTrackAction: (trackId: string) => boolean
  toggleOverlayTrackMute: (trackId: string) => boolean
  toggleOverlayTrackSyncLock: (trackId: string) => boolean
  addOverlayClipAction: (trackId: string, input: AddOverlayClipInput) => OverlayClipMutationResult
  updateOverlayClipAction: (
    trackId: string,
    clipId: string,
    patch: Partial<{
      start_beat: number
      duration_beats: number
      label: string
      target: TargetSelector
      move: CompilerMoveInput
      wave: WaveSpec | null
      is_continuation: boolean
    }>,
  ) => OverlayClipMutationResult
  moveOverlayClipAction: (trackId: string, clipId: string, nextStartBeat: number) => boolean
  trimOverlayClipAction: (trackId: string, clipId: string, nextDurationBeats: number) => boolean
  trimOverlayClipLeftAction: (trackId: string, clipId: string, nextStartBeat: number) => boolean
  deleteOverlayClipAction: (trackId: string, clipId: string) => boolean
  splitOverlayClipAction: (trackId: string, clipId: string, splitBeat: number) => StudioOpResult
  bakeWaveClipAction: (trackId: string, clipId: string) => BakeWaveResult
  createWaveClipAction: (payload: CreateWaveClipPayload) => StudioOpResult

  // Section Markers (Phase 4)
  addSectionAction: (input?: Partial<Omit<SongSectionMarker, 'id'>>) => StudioOpResult
  updateSectionAction: (
    sectionId: string,
    patch: Partial<Omit<SongSectionMarker, 'id'>>,
  ) => boolean
  moveSectionAction: (sectionId: string, nextStartBeat: number) => boolean
  trimSectionAction: (sectionId: string, nextDurationBeats: number) => boolean
  deleteSectionAction: (sectionId: string) => boolean

  // Saved Patterns Copy-on-Apply + OCC (Phase 4)
  loadPatterns: (targetLayoutId?: number) => Promise<boolean>
  savePatternFromClip: (clipId: string, name: string, category?: string) => Promise<boolean>
  renameSavedPattern: (patternId: string, name: string, category?: string) => Promise<boolean>
  deleteSavedPattern: (patternId: string) => Promise<boolean>
  applyPatternToClip: (
    clipId: string,
    pattern: SavedPattern,
    mode?: 'replace' | 'merge',
  ) => StudioOpResult

  // Selection & Playback
  selectClip: (clipId: string, seekToStart?: boolean) => void
  selectLyricBlock: (blockId: string, seekToStart?: boolean) => void
  selectOverlayClip: (trackId: string, clipId: string, seekToStart?: boolean) => void
  selectSection: (sectionId: string, seekToStart?: boolean) => void
  clearSecondarySelections: () => void
  setSelectedSeats: (seats: Iterable<string>) => void
  clearSelectedSeats: () => void
  jumpToIssue: (issue: CompiledIssue) => void
  play: () => void
  pause: () => void
  togglePlay: () => void
  seekBeat: (beat: number) => void
  stepCue: (delta: -1 | 1) => void
  setMetronomeEnabled: (enabled: boolean) => void
  toggleMetronome: () => void
  unlockMetronomeAudio: () => Promise<boolean>

  // Lifecycle, Crash-Recovery, Save & Publish
  loadExistingSong: (
    targetLayout: StandLayout,
    targetDashboard: Dashboard,
    targetSongId: number,
  ) => Promise<void>
  initNewSong: (targetLayout: StandLayout, targetDashboard: Dashboard) => void
  applyRecoveryDraft: () => boolean
  discardRecoveryDraft: () => void
  flushAutosave: () => void
  saveDraft: () => Promise<boolean>
  publishDraft: () => Promise<boolean>
  dispose: () => void
}

export function useStudioEditor(options: UseStudioEditorOptions): UseStudioEditorReturn {
  const autosaveDebounceMs = options.autosaveDebounceMs ?? DEFAULT_AUTOSAVE_DEBOUNCE_MS
  const nowFn = options.now ?? (() => Date.now())
  const idFactory = options.idFactory ?? defaultIdFactory
  const storageOpt = options.storage

  // ── Layer 1: Document State ────────────────────────────────────────────────
  const layout = ref<StandLayout | null>(null)
  const dashboard = shallowRef<Dashboard | null>(null)
  const songId = ref(0)
  const songVersion = ref(0)
  const creationKey = ref(idFactory())
  const isTimelinePersisted = ref(false)
  const upgradeBlocker = ref<TimelineUpgradeBlocker | null>(null)
  const loadedWithoutTimeline = ref(false)
  const title = ref('เพลงใหม่')
  const showCode = ref<string | null>(null)
  const bpm = ref(120)
  const meter = ref('4/4')
  const countInBeats = ref(0)
  const defaultBeats = ref(8)
  const lyrics = ref<string[]>([])
  const doc = shallowRef<TimelineSourceDoc>(createInitialStudioDoc(8, idFactory))
  const reviewedRevisions = ref<ReviewedRevisions | null>(null)
  const hasPublishedRelease = ref(false)
  const publishedReleaseId = ref<string | null>(null)
  const hasUnpublishedChanges = ref(false)

  const isBlockedLegacy = computed(
    () =>
      upgradeBlocker.value !== null ||
      (songId.value > 0 && !isTimelinePersisted.value && loadedWithoutTimeline.value),
  )

  // ── Layer 3: Preview & Editor State ────────────────────────────────────────
  const loading = ref(false)
  const ready = ref(false)
  const publishing = ref(false)
  let ownerUserId: number | null = null
  const canWrite = computed(
    () =>
      ready.value &&
      ownerUserId !== null &&
      ownerUserId === options.userId() &&
      options.canEdit() &&
      !isBlockedLegacy.value,
  )
  const readOnly = computed(
    () => !canWrite.value || saveStatus.value === 'saving' || publishing.value,
  )
  const playheadBeat = ref(0)
  const isPlaying = ref(false)
  const metronomeEnabled = ref(false)
  const metronomeAudioState = ref<MetronomeAudioState>('unsupported')
  const selectedClipId = ref(doc.value.main_clips[0]?.id ?? '')
  const selectedLyricBlockId = ref('')
  const selectedOverlayTrackId = ref('')
  const selectedOverlayClipId = ref('')
  const selectedSectionId = ref('')
  const selectedOverlayTrack = computed<OverlayTrack | null>(
    () => doc.value.overlay_tracks.find((t) => t.id === selectedOverlayTrackId.value) ?? null,
  )
  const selectedOverlayClip = computed<OverlayClip | null>(
    () => selectedOverlayTrack.value?.clips.find((c) => c.id === selectedOverlayClipId.value) ?? null,
  )
  const selectedSection = computed<SongSectionMarker | null>(
    () => doc.value.sections.find((s) => s.id === selectedSectionId.value) ?? null,
  )
  const selectedSeats = ref<Set<string>>(new Set())
  const colorLayer = ref<StudioColorLayer>('resolved')
  const reverse = ref(false)
  const onionSkin = ref(false)
  const showZoneOverlay = ref(false)
  const editorMode = ref<StudioEditorMode>('timeline')
  const editMode = ref<StudioEditMode>('normal')
  const savedPatterns = ref<SavedPattern[]>([])
  const patternsVersion = ref(1)
  const patternsReady = ref(false)
  const patternsLoading = ref(false)
  const patternsSaving = ref(false)
  const patternsError = ref('')
  const canMutatePatterns = computed(
    () => !readOnly.value && patternsReady.value && !patternsLoading.value && !patternsSaving.value,
  )
  const saveStatus = ref<StudioSaveStatus>('saved')
  const dirty = ref(false)
  const errorMsg = ref('')
  const statusMsg = ref('')
  const publishWarnings = ref<CompiledIssue[]>([])
  const dependencyDriftNotice = ref('')
  const recoveryState = ref<StudioRecoveryState | null>(null)

  // ── Layer 2: Pure Compiled Timeline (does NOT depend on playheadBeat) ──────
  const compilerKit = computed(() => toCompilerEquipment(dashboard.value?.equipment))
  const compilerZones = computed(() => toZonesById(dashboard.value))

  const compileResult = computed<{ compiled: CompiledTimeline | null; fatalError: string }>(() => {
    const activeLayout = layout.value
    if (!activeLayout || isBlockedLegacy.value) {
      return { compiled: null, fatalError: '' }
    }
    try {
      const result = compileTimeline(doc.value, {
        bpm: bpm.value,
        meter: meter.value,
        count_in_beats: countInBeats.value,
        lyrics: lyrics.value,
        layout: {
          rows: activeLayout.rows,
          cols: activeLayout.cols,
          row_direction: activeLayout.row_direction,
          col_direction: activeLayout.col_direction,
          blocked_seats: activeLayout.blocked_seats ?? [],
        },
        zones_by_id: compilerZones.value,
        kit: compilerKit.value,
      })
      return { compiled: markRaw(result), fatalError: '' }
    } catch (err) {
      if (err instanceof TimelineCompilerError) {
        return { compiled: null, fatalError: err.message }
      }
      return {
        compiled: null,
        fatalError: err instanceof Error ? err.message : 'ไม่สามารถคอมไพล์ไทม์ไลน์ได้',
      }
    }
  })

  const compiled = computed(() => compileResult.value.compiled)
  const compileFatalError = computed(() => compileResult.value.fatalError)
  const clipRanges = computed(() => computeBaseClipRanges(doc.value.main_clips))
  const totalBeats = computed(
    () =>
      compiled.value?.total_beats ??
      clipRanges.value.reduce((acc, r) => acc + r.clip.duration_beats, 0),
  )
  const totalMs = computed(() => compiled.value?.total_ms ?? beatToMs(totalBeats.value, bpm.value))

  const activeSliceIndex = computed(() =>
    findSliceIndexAtBeat(compiled.value, Math.floor(playheadBeat.value)),
  )
  const activeCue = computed<CompiledCue | null>(() => {
    const idx = activeSliceIndex.value
    if (idx < 0 || !compiled.value) return null
    return compiled.value.cues[idx] ?? null
  })
  const activeBaseClipRange = computed(() =>
    findBaseClipAtBeat(doc.value.main_clips, Math.floor(playheadBeat.value)),
  )

  const EMPTY_COLORS: Record<string, string> = Object.freeze({})
  const EMPTY_SEAT_SET: Set<string> = new Set()

  const currentFrameColors = computed<Record<string, string>>(() => {
    const idx = activeSliceIndex.value
    if (colorLayer.value === 'target') {
      if (activeCue.value) return activeCue.value.targets
      const selected = doc.value.main_clips.find((c) => c.id === selectedClipId.value)
      return selected?.targets ?? EMPTY_COLORS
    }
    if (idx < 0 || !compiled.value) return EMPTY_COLORS
    return compiled.value.frames[idx] ?? EMPTY_COLORS
  })

  const previousFrameColors = computed<Record<string, string>>(() => {
    if (!onionSkin.value) return EMPTY_COLORS
    const idx = activeSliceIndex.value
    if (idx <= 0 || !compiled.value) return EMPTY_COLORS
    if (colorLayer.value === 'target') {
      return compiled.value.cues[idx - 1]?.targets ?? EMPTY_COLORS
    }
    return compiled.value.frames[idx - 1] ?? EMPTY_COLORS
  })

  const activeIssueSeats = computed<Set<string>>(() => {
    const c = compiled.value
    if (!c || c.issues.length === 0) return EMPTY_SEAT_SET
    const idx = activeSliceIndex.value
    const cue = activeCue.value
    let seats: Set<string> | null = null
    for (const issue of c.issues) {
      if (!issue.seat) continue
      if (issue.slice_index !== null && issue.slice_index === idx) {
        if (!seats) seats = new Set<string>()
        seats.add(issue.seat)
      } else if (
        cue &&
        issue.beat !== null &&
        issue.beat >= cue.start_beat &&
        issue.beat < cue.start_beat + cue.duration_beats
      ) {
        if (!seats) seats = new Set<string>()
        seats.add(issue.seat)
      }
    }
    return seats ?? EMPTY_SEAT_SET
  })

  const errorIssues = computed(() =>
    (compiled.value?.issues ?? []).filter((i) => i.severity === 'error'),
  )
  const warningIssues = computed(() =>
    (compiled.value?.issues ?? []).filter((i) => i.severity === 'warning'),
  )

  const canPublish = computed(
    () =>
      !readOnly.value &&
      !patternsSaving.value &&
      !inTransaction.value &&
      saveStatus.value !== 'conflict' &&
      (songId.value === 0 || reviewedRevisions.value !== null) &&
      !compileFatalError.value &&
      Boolean(compiled.value) &&
      !compiled.value?.has_errors &&
      (compiled.value?.cues.length ?? 0) > 0,
  )

  // ── Undo/Redo (50 Steps) & Drag Transaction Coalescing ─────────────────────
  const undoStack = shallowRef<StudioSnapshot[]>([])
  const redoStack = shallowRef<StudioSnapshot[]>([])
  const inTransaction = ref(false)
  let transactionBeforeSnapshot: StudioSnapshot | null = null
  let transactionStartDoc: TimelineSourceDoc | null = null
  let transactionBeforeDirty = false
  let autosaveTimer: ReturnType<typeof setTimeout> | null = null
  let loadSeq = 0
  let patternsLoadSeq = 0
  let patternsSaveSeq = 0

  const canUndo = computed(() => undoStack.value.length > 0 && !readOnly.value)
  const canRedo = computed(() => redoStack.value.length > 0 && !readOnly.value)
  const undoCount = computed(() => undoStack.value.length)
  const redoCount = computed(() => redoStack.value.length)

  function captureSnapshot(): StudioSnapshot {
    return {
      title: title.value,
      bpm: bpm.value,
      meter: meter.value,
      countInBeats: countInBeats.value,
      lyrics: [...lyrics.value],
      doc: doc.value,
    }
  }

  function arraySameOrJsonEqual<T>(a: readonly T[], b: readonly T[]): boolean {
    if (a === b) return true
    if (a.length !== b.length) return false
    for (let i = 0; i < a.length; i += 1) {
      if (a[i] === b[i]) continue
      if (JSON.stringify(a[i]) !== JSON.stringify(b[i])) return false
    }
    return true
  }

  function docsEqual(a: TimelineSourceDoc, b: TimelineSourceDoc): boolean {
    if (a === b) return true
    if (
      a.schema_version !== b.schema_version ||
      a.ticks_per_beat !== b.ticks_per_beat ||
      a.lyric_sync_locked !== b.lyric_sync_locked ||
      a.main_clips.length !== b.main_clips.length
    ) {
      return false
    }
    for (let i = 0; i < a.main_clips.length; i += 1) {
      const ca = a.main_clips[i]!
      const cb = b.main_clips[i]!
      if (ca === cb) continue
      if (
        ca.id !== cb.id ||
        ca.duration_beats !== cb.duration_beats ||
        ca.signal !== cb.signal ||
        ca.kind !== cb.kind ||
        ca.line !== cb.line ||
        ca.highlight !== cb.highlight ||
        ca.movement_confirmed !== cb.movement_confirmed
      ) {
        return false
      }
      if (ca.moves !== cb.moves && JSON.stringify(ca.moves) !== JSON.stringify(cb.moves)) {
        return false
      }
      if (ca.targets !== cb.targets && JSON.stringify(ca.targets) !== JSON.stringify(cb.targets)) {
        return false
      }
    }
    return (
      arraySameOrJsonEqual(a.lyric_blocks, b.lyric_blocks) &&
      arraySameOrJsonEqual(a.overlay_tracks, b.overlay_tracks) &&
      arraySameOrJsonEqual(a.sections, b.sections)
    )
  }

  function snapshotsEqual(a: StudioSnapshot, b: StudioSnapshot): boolean {
    if (
      a.title !== b.title ||
      a.bpm !== b.bpm ||
      a.meter !== b.meter ||
      a.countInBeats !== b.countInBeats ||
      a.lyrics.length !== b.lyrics.length
    ) {
      return false
    }
    for (let i = 0; i < a.lyrics.length; i += 1) {
      if (a.lyrics[i] !== b.lyrics[i]) return false
    }
    return docsEqual(a.doc, b.doc)
  }

  function restoreSnapshot(snap: StudioSnapshot): void {
    title.value = snap.title
    bpm.value = snap.bpm
    meter.value = snap.meter
    countInBeats.value = snap.countInBeats
    lyrics.value = [...snap.lyrics]
    doc.value = cloneDoc(snap.doc)
    reconcileSelection()
  }

  function reconcileSelection(): void {
    if (
      selectedClipId.value &&
      !doc.value.main_clips.some((c) => c.id === selectedClipId.value)
    ) {
      selectedClipId.value = doc.value.main_clips[0]?.id ?? ''
    }
    if (
      selectedLyricBlockId.value &&
      !doc.value.lyric_blocks.some((b) => b.id === selectedLyricBlockId.value)
    ) {
      selectedLyricBlockId.value = ''
    }
    if (selectedOverlayTrackId.value || selectedOverlayClipId.value) {
      const tr = doc.value.overlay_tracks.find((t) => t.id === selectedOverlayTrackId.value)
      const hasClip = tr?.clips.some((c) => c.id === selectedOverlayClipId.value) ?? false
      if (!tr || !hasClip) {
        selectedOverlayTrackId.value = ''
        selectedOverlayClipId.value = ''
      }
    }
    if (
      selectedSectionId.value &&
      !doc.value.sections.some((s) => s.id === selectedSectionId.value)
    ) {
      selectedSectionId.value = ''
    }
  }

  function cancelAutosaveTimer(): void {
    if (autosaveTimer !== null) {
      clearTimeout(autosaveTimer)
      autosaveTimer = null
    }
  }

  function flushAutosave(): void {
    cancelAutosaveTimer()
    const activeLayout = layout.value
    const uid = ownerUserId
    if (!canWrite.value || !activeLayout || uid === null || !dirty.value) return
    const baseEquipmentVersion =
      reviewedRevisions.value?.equipmentVersion ?? dashboard.value?.equipment_version ?? 0
    const baseZonesVersion =
      reviewedRevisions.value?.zonesVersion ?? dashboard.value?.zones_version ?? 0
    writeStudioDraft(
      {
        userId: uid,
        projectId: options.projectId(),
        layoutId: activeLayout.id,
        songId: songId.value,
        baseSongVersion: songVersion.value,
        baseEquipmentVersion,
        baseZonesVersion,
        title: title.value,
        bpm: bpm.value,
        meter: meter.value,
        countInBeats: countInBeats.value,
        lyrics: [...lyrics.value],
        timeline: cloneDoc(transactionStartDoc ?? doc.value),
      },
      nowFn(),
      storageOpt,
    )
  }

  function scheduleAutosave(): void {
    cancelAutosaveTimer()
    if (!canWrite.value || !layout.value || !dirty.value) return
    autosaveTimer = setTimeout(() => {
      flushAutosave()
    }, autosaveDebounceMs)
  }

  function markDirty(): void {
    dirty.value = true
    if (saveStatus.value !== 'conflict') {
      saveStatus.value = 'dirty'
    }
    statusMsg.value = ''
    scheduleAutosave()
  }

  function pushUndo(beforeSnapshot: StudioSnapshot): void {
    const next = [...undoStack.value, beforeSnapshot]
    undoStack.value = next.length > MAX_UNDO_STEPS ? next.slice(next.length - MAX_UNDO_STEPS) : next
    redoStack.value = []
  }

  function applyMutation(mutator: () => boolean | void): boolean {
    if (readOnly.value) return false
    errorMsg.value = ''
    const before = inTransaction.value ? null : captureSnapshot()
    const result = mutator()
    if (result === false) return false

    if (inTransaction.value) {
      return true
    }

    const after = captureSnapshot()
    if (snapshotsEqual(before!, after)) return false
    pushUndo(before!)
    markDirty()
    return true
  }

  function beginTransaction(): void {
    if (readOnly.value || inTransaction.value) return
    transactionBeforeSnapshot = captureSnapshot()
    transactionStartDoc = doc.value
    transactionBeforeDirty = dirty.value
    inTransaction.value = true
  }

  function commitTransaction(): boolean {
    if (!inTransaction.value) return false
    const before = transactionBeforeSnapshot
    inTransaction.value = false
    transactionBeforeSnapshot = null
    transactionStartDoc = null
    if (!before) return false
    const after = captureSnapshot()
    if (snapshotsEqual(before, after)) return false
    pushUndo(before)
    markDirty()
    return true
  }

  function cancelTransaction(): boolean {
    if (!inTransaction.value) return false
    const before = transactionBeforeSnapshot
    const prevDirty = transactionBeforeDirty
    inTransaction.value = false
    transactionBeforeSnapshot = null
    transactionStartDoc = null
    if (before) {
      restoreSnapshot(before)
    }
    dirty.value = prevDirty
    if (saveStatus.value !== 'conflict') {
      saveStatus.value = prevDirty ? 'dirty' : 'saved'
    }
    return true
  }

  function undo(): boolean {
    if (inTransaction.value) {
      return cancelTransaction()
    }
    if (readOnly.value || undoStack.value.length === 0) return false
    const current = captureSnapshot()
    const nextUndo = [...undoStack.value]
    const previous = nextUndo.pop()!
    undoStack.value = nextUndo
    redoStack.value = [...redoStack.value, current]
    restoreSnapshot(previous)
    markDirty()
    return true
  }

  function redo(): boolean {
    if (inTransaction.value || readOnly.value || redoStack.value.length === 0) return false
    const current = captureSnapshot()
    const nextRedo = [...redoStack.value]
    const restored = nextRedo.pop()!
    redoStack.value = nextRedo
    const nextUndo = [...undoStack.value, current]
    undoStack.value =
      nextUndo.length > MAX_UNDO_STEPS ? nextUndo.slice(nextUndo.length - MAX_UNDO_STEPS) : nextUndo
    restoreSnapshot(restored)
    markDirty()
    return true
  }

  // ── Document & NLE Operations ──────────────────────────────────────────────
  function setTitle(next: string): boolean {
    return applyMutation(() => {
      title.value = next
    })
  }

  function setBpm(next: number): boolean {
    return applyMutation(() => {
      bpm.value = clampBpm(next)
    })
  }

  function setMeter(next: string): boolean {
    return applyMutation(() => {
      meter.value = next
    })
  }

  function setCountInBeats(next: number): boolean {
    return applyMutation(() => {
      countInBeats.value = clampCountIn(next)
    })
  }

  function setLyrics(lines: string[]): boolean {
    return applyMutation(() => {
      lyrics.value = [...lines]
    })
  }

  function addClip(
    opts: Partial<{
      duration_beats: number
      signal: string
      kind: SignalKind
      line: number | null
      highlight: string
      movement_confirmed: boolean
      insertAfterId: string | null
    }> = {},
  ): string | null {
    let createdId: string | null = null
    const applied = applyMutation(() => {
      const mergedOpts = { duration_beats: defaultBeats.value, ...opts }
      const res =
        editMode.value === 'ripple'
          ? rippleAddBaseClip(doc.value, mergedOpts, idFactory)
          : addBaseClip(doc.value, mergedOpts, idFactory)
      doc.value = res.doc
      createdId = res.clipId
    })
    if (applied && createdId) {
      selectedClipId.value = createdId
      clearSecondarySelections()
      return createdId
    }
    return null
  }

  function updateClipMeta(
    clipId: string,
    patch: Partial<
      Pick<
        BaseStateClip,
        'duration_beats' | 'signal' | 'kind' | 'line' | 'highlight' | 'movement_confirmed'
      >
    >,
  ): boolean {
    const applied = applyMutation(() => {
      if (editMode.value === 'ripple' && patch.duration_beats !== undefined) {
        const { duration_beats, ...rest } = patch
        let nextDoc = rippleTrimBaseClip(doc.value, clipId, duration_beats)
        if (Object.keys(rest).length > 0) {
          nextDoc = updateBaseClipMeta(nextDoc, clipId, rest)
        }
        doc.value = nextDoc
      } else {
        doc.value = updateBaseClipMeta(doc.value, clipId, patch)
      }
    })
    if (applied && editMode.value === 'ripple' && patch.duration_beats !== undefined) {
      reconcileSelection()
    }
    return applied
  }

  function trimClip(clipId: string, nextDurationBeats: number): boolean {
    const applied = applyMutation(() => {
      const source = transactionStartDoc ?? doc.value
      doc.value =
        editMode.value === 'ripple'
          ? rippleTrimBaseClip(source, clipId, nextDurationBeats)
          : trimBaseClip(source, clipId, nextDurationBeats)
    })
    if (applied) reconcileSelection()
    return applied
  }

  function reorderClip(clipId: string, targetIndex: number): boolean {
    return applyMutation(() => {
      doc.value = reorderBaseClip(doc.value, clipId, targetIndex, compilerKit.value)
    })
  }

  function deleteClip(clipId: string): boolean {
    const applied = applyMutation(() => {
      doc.value =
        editMode.value === 'ripple'
          ? rippleDeleteBaseClip(doc.value, clipId)
          : deleteBaseClip(doc.value, clipId)
    })
    if (applied) reconcileSelection()
    return applied
  }

  function previewDefaultTiming(edit: DefaultTimingEdit): DefaultTimingPlan {
    return preflightDefaultTiming(doc.value, edit, compilerKit.value, idFactory)
  }

  function applyDefaultTiming(plan: DefaultTimingPlan, choice: TimingChoice): boolean {
    if (plan.source !== doc.value || inTransaction.value) return false
    const result = plan.options.find((option) => option.choice === choice)
    if (!result || result.doc === doc.value) return false
    const applied = applyMutation(() => { doc.value = result.doc })
    if (applied) {
      if (plan.createdId) selectClip(plan.createdId, true)
      else reconcileSelection()
    }
    return applied
  }

  function splitClipAtBeat(clipId: string, splitBeat: number): StudioOpResult {
    if (readOnly.value) {
      return { ok: false, reason: 'โหมดอ่านอย่างเดียว ไม่สามารถแก้ไขได้' }
    }
    const res = splitBaseClipAtBeat(doc.value, clipId, splitBeat, idFactory)
    if (!res.ok) {
      errorMsg.value = res.reason
      return res
    }
    applyMutation(() => {
      doc.value = res.doc
    })
    selectedClipId.value = res.affectedId
    clearSecondarySelections()
    return res
  }

  function duplicateClip(clipId: string): StudioOpResult {
    if (readOnly.value) {
      return { ok: false, reason: 'โหมดอ่านอย่างเดียว ไม่สามารถแก้ไขได้' }
    }
    const res = duplicateBaseClip(doc.value, clipId, compilerKit.value, idFactory)
    if (!res.ok) {
      errorMsg.value = res.reason
      return res
    }
    if (editMode.value === 'ripple') {
      const source = computeBaseClipRanges(doc.value.main_clips).find(({ clip }) => clip.id === clipId)
      if (source) {
        res.doc = applyRippleToSyncedTracks(res.doc, source.endBeat, source.endBeat, source.clip.duration_beats)
      }
    }
    applyMutation(() => {
      doc.value = res.doc
    })
    selectedClipId.value = res.affectedId
    clearSecondarySelections()
    return res
  }

  function canMergeWithNext(clipId: string): { ok: true } | { ok: false; reason: string } {
    const idx = doc.value.main_clips.findIndex((c) => c.id === clipId)
    if (idx < 0 || idx + 1 >= doc.value.main_clips.length) {
      return { ok: false, reason: 'ไม่มีคิวถัดไปให้รวมกับคิวนี้' }
    }
    return canMergeBaseClips(doc.value.main_clips[idx]!, doc.value.main_clips[idx + 1]!)
  }

  function mergeWithNextClip(clipId: string): StudioOpResult {
    if (readOnly.value) {
      return { ok: false, reason: 'โหมดอ่านอย่างเดียว ไม่สามารถแก้ไขได้' }
    }
    const res = mergeBaseClips(doc.value, clipId)
    if (!res.ok) {
      errorMsg.value = res.reason
      return res
    }
    applyMutation(() => {
      doc.value = res.doc
    })
    selectedClipId.value = res.affectedId
    clearSecondarySelections()
    return res
  }

  function applyMoveToClip(
    clipId: string,
    seats: Iterable<string>,
    move: CompilerMoveInput,
  ): boolean {
    const seatList = [...seats]
    return applyMutation(() => {
      doc.value = applyMoveToBaseClip(doc.value, clipId, seatList, move)
    })
  }

  function clearMovesInClip(clipId: string, seats: Iterable<string>): boolean {
    const seatList = [...seats]
    return applyMutation(() => {
      doc.value = clearMovesOnBaseClip(doc.value, clipId, seatList)
    })
  }

  function paintTargetsInClip(
    clipId: string,
    seats: Iterable<string>,
    colorHex: string,
  ): boolean {
    const seatList = [...seats]
    return applyMutation(() => {
      doc.value = paintTargetsOnBaseClip(doc.value, clipId, seatList, colorHex)
    })
  }

  function clearTargetsInClip(clipId: string, seats: Iterable<string>): boolean {
    const seatList = [...seats]
    return applyMutation(() => {
      doc.value = clearTargetsOnBaseClip(doc.value, clipId, seatList)
    })
  }

  function matchTargetsInClip(
    clipId: string,
    seats?: Iterable<string>,
  ): TargetMatchResult | null {
    if (readOnly.value) return null
    const seatList = seats ? [...seats] : []
    const res = matchTargetsOnBaseClip(doc.value, clipId, seatList, compilerKit.value ?? {})
    applyMutation(() => {
      doc.value = res.doc
    })
    return res
  }

  function addLyric(
    opts: Partial<{
      start_beat: number
      duration_beats: number
      kind: SignalKind
      line_no: number | null
      text: string
      highlight: string
    }> = {},
  ): string | null {
    let createdId: string | null = null
    const applied = applyMutation(() => {
      const startBeat =
        opts.start_beat !== undefined ? opts.start_beat : Math.max(0, Math.floor(playheadBeat.value))
      const res = addLyricBlock(
        doc.value,
        { duration_beats: defaultBeats.value, ...opts, start_beat: startBeat },
        idFactory,
      )
      doc.value = res.doc
      createdId = res.blockId
    })
    if (applied && createdId) {
      selectLyricBlock(createdId, false)
      return createdId
    }
    return null
  }

  function updateLyric(
    blockId: string,
    patch: Partial<
      Pick<
        LyricTimelineBlock,
        'start_beat' | 'duration_beats' | 'kind' | 'line_no' | 'text' | 'highlight'
      >
    >,
  ): boolean {
    return applyMutation(() => {
      doc.value = updateLyricBlock(doc.value, blockId, patch)
    })
  }

  function moveLyric(blockId: string, nextStartBeat: number): boolean {
    return applyMutation(() => {
      doc.value = moveLyricBlock(doc.value, blockId, nextStartBeat)
    })
  }

  function trimLyric(blockId: string, nextDurationBeats: number): boolean {
    return applyMutation(() => {
      doc.value = trimLyricBlock(doc.value, blockId, nextDurationBeats)
    })
  }

  function deleteLyric(blockId: string): boolean {
    const applied = applyMutation(() => {
      doc.value = deleteLyricBlock(doc.value, blockId)
    })
    if (applied) reconcileSelection()
    return applied
  }

  function setEditMode(mode: StudioEditMode): void {
    editMode.value = mode
  }

  function rollingTrimClips(leftClipId: string, deltaBeats: number): boolean {
    return applyMutation(() => {
      doc.value = rollingTrimBaseClips(transactionStartDoc ?? doc.value, leftClipId, deltaBeats)
    })
  }

  function toggleLyricSyncLock(): boolean {
    return applyMutation(() => {
      doc.value = setLyricSyncLocked(doc.value, !doc.value.lyric_sync_locked)
    })
  }

  // ── Phase 4: Overlay Tracks, Overlay Clips, Wave & Bake Wave ───────────────
  function addOverlayTrackAction(
    opts: Partial<{
      name: string
      default_target: TargetSelector
      muted: boolean
      sync_locked: boolean
    }> = {},
  ): StudioOpResult {
    if (readOnly.value) {
      return { ok: false, reason: 'โหมดอ่านอย่างเดียว ไม่สามารถแก้ไขได้' }
    }
    const res = addOverlayTrack(doc.value, opts, idFactory)
    if (!res.ok) {
      errorMsg.value = res.reason
      return res
    }
    applyMutation(() => {
      doc.value = res.doc
    })
    return res
  }

  function updateOverlayTrackAction(
    trackId: string,
    patch: Partial<Pick<OverlayTrack, 'name' | 'default_target' | 'muted' | 'sync_locked'>>,
  ): StudioOpResult {
    if (readOnly.value) {
      return { ok: false, reason: 'โหมดอ่านอย่างเดียว ไม่สามารถแก้ไขได้' }
    }
    const res = updateOverlayTrack(doc.value, trackId, patch)
    if (!res.ok) {
      errorMsg.value = res.reason
      return res
    }
    applyMutation(() => {
      doc.value = res.doc
    })
    return res
  }

  function reorderOverlayTrackAction(trackId: string, targetIndex: number): boolean {
    return applyMutation(() => {
      doc.value = reorderOverlayTrack(doc.value, trackId, targetIndex)
    })
  }

  function deleteOverlayTrackAction(trackId: string): boolean {
    const applied = applyMutation(() => {
      doc.value = deleteOverlayTrack(doc.value, trackId)
    })
    if (applied) reconcileSelection()
    return applied
  }

  function toggleOverlayTrackMute(trackId: string): boolean {
    const track = doc.value.overlay_tracks.find((t) => t.id === trackId)
    if (!track) return false
    return updateOverlayTrackAction(trackId, { muted: !track.muted }).ok
  }

  function toggleOverlayTrackSyncLock(trackId: string): boolean {
    const track = doc.value.overlay_tracks.find((t) => t.id === trackId)
    if (!track) return false
    return updateOverlayTrackAction(trackId, { sync_locked: !track.sync_locked }).ok
  }

  function addOverlayClipAction(
    trackId: string,
    input: AddOverlayClipInput,
  ): OverlayClipMutationResult {
    if (readOnly.value) {
      return { ok: false, reason: 'โหมดอ่านอย่างเดียว ไม่สามารถแก้ไขได้' }
    }
    const res = addOverlayClip(doc.value, trackId, input, idFactory)
    if (!res.ok) {
      errorMsg.value = res.reason
      return res
    }
    applyMutation(() => {
      doc.value = res.doc
    })
    selectOverlayClip(trackId, res.affectedId, false)
    return res
  }

  function updateOverlayClipAction(
    trackId: string,
    clipId: string,
    patch: Partial<{
      start_beat: number
      duration_beats: number
      label: string
      target: TargetSelector
      move: CompilerMoveInput
      wave: WaveSpec | null
      is_continuation: boolean
    }>,
  ): OverlayClipMutationResult {
    if (readOnly.value) {
      return { ok: false, reason: 'โหมดอ่านอย่างเดียว ไม่สามารถแก้ไขได้' }
    }
    const res = updateOverlayClip(doc.value, trackId, clipId, patch)
    if (!res.ok) {
      errorMsg.value = res.reason
      return res
    }
    applyMutation(() => {
      doc.value = res.doc
    })
    return res
  }

  function moveOverlayClipAction(trackId: string, clipId: string, nextStartBeat: number): boolean {
    return applyMutation(() => {
      doc.value = moveOverlayClip(transactionStartDoc ?? doc.value, trackId, clipId, nextStartBeat)
    })
  }

  function trimOverlayClipAction(
    trackId: string,
    clipId: string,
    nextDurationBeats: number,
  ): boolean {
    return applyMutation(() => {
      doc.value = trimOverlayClip(transactionStartDoc ?? doc.value, trackId, clipId, nextDurationBeats)
    })
  }

  function trimOverlayClipLeftAction(
    trackId: string,
    clipId: string,
    nextStartBeat: number,
  ): boolean {
    return applyMutation(() => {
      doc.value = trimOverlayClipLeft(transactionStartDoc ?? doc.value, trackId, clipId, nextStartBeat)
    })
  }

  function deleteOverlayClipAction(trackId: string, clipId: string): boolean {
    const applied = applyMutation(() => {
      doc.value = deleteOverlayClip(doc.value, trackId, clipId)
    })
    if (applied) reconcileSelection()
    return applied
  }

  function splitOverlayClipAction(
    trackId: string,
    clipId: string,
    splitBeat: number,
  ): StudioOpResult {
    if (readOnly.value) {
      return { ok: false, reason: 'โหมดอ่านอย่างเดียว ไม่สามารถแก้ไขได้' }
    }
    const res = splitOverlayClipAtBeat(doc.value, trackId, clipId, splitBeat, idFactory)
    if (!res.ok) {
      errorMsg.value = res.reason
      return res
    }
    applyMutation(() => {
      doc.value = res.doc
    })
    selectOverlayClip(trackId, res.affectedId, false)
    return res
  }

  function bakeWaveClipAction(trackId: string, clipId: string): BakeWaveResult {
    if (readOnly.value) {
      return { ok: false, reason: 'โหมดอ่านอย่างเดียว ไม่สามารถแก้ไขได้' }
    }
    const activeLayout = layout.value
    if (!activeLayout) {
      return { ok: false, reason: 'ยังไม่ได้โหลดผังที่นั่ง' }
    }
    const res = bakeWaveOverlayClip(
      doc.value,
      trackId,
      clipId,
      {
        layout: {
          rows: activeLayout.rows,
          cols: activeLayout.cols,
          row_direction: activeLayout.row_direction,
          col_direction: activeLayout.col_direction,
          blocked_seats: activeLayout.blocked_seats ?? [],
        },
        zonesById: compilerZones.value,
      },
      idFactory,
    )
    if (!res.ok) {
      errorMsg.value = res.reason
      return res
    }
    applyMutation(() => {
      doc.value = res.doc
    })
    if (res.affectedTrackIds[0] && res.createdClipIds[0]) {
      selectOverlayClip(res.affectedTrackIds[0], res.createdClipIds[0], false)
    } else {
      reconcileSelection()
    }
    statusMsg.value = `แตกเวฟเป็น ${res.createdClipIds.length} คลิป ลง ${res.affectedTrackIds.length} แทร็กแล้ว`
    return res
  }

  function createWaveClipAction(payload: CreateWaveClipPayload): StudioOpResult {
    if (readOnly.value) {
      return { ok: false, reason: 'โหมดอ่านอย่างเดียว ไม่สามารถแก้ไขได้' }
    }
    let workingDoc = doc.value
    let targetTrackId = payload.trackId

    if (!targetTrackId) {
      const trackRes = addOverlayTrack(
        workingDoc,
        {
          name: payload.newTrackName?.trim() || undefined,
          default_target: payload.clip.target,
        },
        idFactory,
      )
      if (!trackRes.ok) {
        errorMsg.value = trackRes.reason
        return trackRes
      }
      workingDoc = trackRes.doc
      targetTrackId = trackRes.affectedId
    }

    const clipRes = addOverlayClip(workingDoc, targetTrackId, payload.clip, idFactory)
    if (!clipRes.ok) {
      errorMsg.value = clipRes.reason
      return clipRes
    }

    // Single Undo step even when creating a new track + wave clip together
    applyMutation(() => {
      doc.value = clipRes.doc
    })
    selectOverlayClip(targetTrackId, clipRes.affectedId, true)
    return { ok: true, doc: clipRes.doc, affectedId: clipRes.affectedId }
  }

  // ── Phase 4: Section Markers ───────────────────────────────────────────────
  function addSectionAction(input: Partial<Omit<SongSectionMarker, 'id'>> = {}): StudioOpResult {
    if (readOnly.value) {
      return { ok: false, reason: 'โหมดอ่านอย่างเดียว ไม่สามารถแก้ไขได้' }
    }
    const startBeat =
      input.start_beat !== undefined ? input.start_beat : Math.max(0, Math.floor(playheadBeat.value))
    const res = addSectionMarker(doc.value, { ...input, start_beat: startBeat }, idFactory)
    if (!res.ok) {
      errorMsg.value = res.reason
      return res
    }
    applyMutation(() => {
      doc.value = res.doc
    })
    selectSection(res.affectedId, false)
    return res
  }

  function updateSectionAction(
    sectionId: string,
    patch: Partial<Omit<SongSectionMarker, 'id'>>,
  ): boolean {
    return applyMutation(() => {
      doc.value = updateSectionMarker(doc.value, sectionId, patch)
    })
  }

  function moveSectionAction(sectionId: string, nextStartBeat: number): boolean {
    return applyMutation(() => {
      doc.value = moveSectionMarker(doc.value, sectionId, nextStartBeat)
    })
  }

  function trimSectionAction(sectionId: string, nextDurationBeats: number): boolean {
    return applyMutation(() => {
      doc.value = trimSectionMarker(doc.value, sectionId, nextDurationBeats)
    })
  }

  function deleteSectionAction(sectionId: string): boolean {
    const applied = applyMutation(() => {
      doc.value = deleteSectionMarker(doc.value, sectionId)
    })
    if (applied) reconcileSelection()
    return applied
  }

  // ── Phase 4: Saved Patterns Copy-on-Apply & OCC ────────────────────────────
  function currentActiveSeatSet(): Set<string> | undefined {
    const activeLayout = layout.value
    if (!activeLayout) return undefined
    return new Set(
      resolveOverlayTargetSeats(
        { type: 'global', zone_id: null, seats: [] },
        {
          rows: activeLayout.rows,
          cols: activeLayout.cols,
          row_direction: activeLayout.row_direction,
          col_direction: activeLayout.col_direction,
          blocked_seats: activeLayout.blocked_seats ?? [],
        },
      ),
    )
  }

  function compatibleMoveSeats(move: CompilerMoveInput, seats: readonly string[]): string[] {
    const active = currentActiveSeatSet()
    return seats.filter((seat) => active?.has(seat) && isMoveCompatible(move, compilerKit.value, seat))
  }

  async function loadPatterns(
    targetLayoutId?: number,
    opts?: { preserveError?: boolean },
  ): Promise<boolean> {
    const lid = targetLayoutId ?? layout.value?.id ?? 0
    if (lid <= 0 || lid !== layout.value?.id || (patternsSaving.value && !opts?.preserveError)) return false
    const seq = loadSeq
    const pSeq = ++patternsLoadSeq
    const uid = ownerUserId
    patternsReady.value = false
    patternsLoading.value = true
    if (!opts?.preserveError) {
      patternsError.value = ''
    }
    try {
      const res = await fetchPatterns(lid)
      if (seq !== loadSeq || pSeq !== patternsLoadSeq || uid !== options.userId()) return false
      savedPatterns.value = res.patterns
      patternsVersion.value = res.patterns_version
      patternsReady.value = true
      return true
    } catch (err) {
      if (seq !== loadSeq || pSeq !== patternsLoadSeq || uid !== options.userId()) return false
      if (!opts?.preserveError) {
        patternsError.value =
          err instanceof Error ? err.message : 'ไม่สามารถโหลดคลังแพทเทิร์นของผังนี้ได้'
      }
      return false
    } finally {
      if (seq === loadSeq && pSeq === patternsLoadSeq) {
        patternsLoading.value = false
      }
    }
  }

  async function persistPatterns(nextPatterns: SavedPattern[]): Promise<boolean> {
    const activeLayout = layout.value
    if (!canMutatePatterns.value || !activeLayout) return false
    if (nextPatterns.length > MAX_SAVED_PATTERNS) {
      patternsError.value = `คลังแพทเทิร์นเกินเพดาน ${MAX_SAVED_PATTERNS} รายการต่อผัง`
      return false
    }

    const seq = loadSeq
    const sSeq = ++patternsSaveSeq
    const uid = ownerUserId
    patternsSaving.value = true
    patternsError.value = ''

    try {
      const res = await savePatterns(activeLayout.id, patternsVersion.value, nextPatterns)
      if (seq !== loadSeq || sSeq !== patternsSaveSeq || uid !== options.userId()) return false
      savedPatterns.value = res.patterns
      patternsVersion.value = res.patterns_version

      // Backend save_patterns updates stand.layouts.updated_at; sync reviewedRevisions.layoutUpdatedAt
      // ONLY if layout geometry/direction/labels/blocked_seats are unchanged (ADR-019 Finding #8).
      try {
        const freshLayout = await getLayout(activeLayout.id)
        if (seq !== loadSeq || sSeq !== patternsSaveSeq || uid !== options.userId()) return false
        if (layout.value && isSameLayoutGeometry(layout.value, freshLayout)) {
          layout.value = freshLayout
          if (reviewedRevisions.value !== null) {
            reviewedRevisions.value = {
              ...reviewedRevisions.value,
              layoutUpdatedAt: freshLayout.updated_at,
            }
          }
        } else {
          reviewedRevisions.value = null
          dependencyDriftNotice.value =
            'ผังแสตนมีการเปลี่ยนแปลงจากเครื่องอื่นระหว่างบันทึกแพทเทิร์น กรุณาโหลดพรีวิวล่าสุดก่อนเผยแพร่'
        }
      } catch {
        if (seq !== loadSeq || sSeq !== patternsSaveSeq || uid !== options.userId()) return false
        reviewedRevisions.value = null
        dependencyDriftNotice.value = 'ไม่สามารถตรวจข้อมูลผังหลังบันทึกแพทเทิร์น กรุณาโหลดพรีวิวล่าสุดก่อนเผยแพร่'
      }

      return true
    } catch (err) {
      if (seq !== loadSeq || sSeq !== patternsSaveSeq || uid !== options.userId()) return false
      if (err instanceof StandApiError && err.status === 409 && err.code === 'ERR-STAND-VERSION-CONFLICT') {
        patternsError.value =
          err.message || 'คลังแพทเทิร์นถูกแก้ไขจากที่อื่น กรุณาตรวจสอบรายการล่าสุดแล้วลองใหม่'
        await loadPatterns(activeLayout.id, { preserveError: true })
      } else {
        patternsError.value =
          err instanceof Error ? err.message : 'ไม่สามารถบันทึกคลังแพทเทิร์นได้'
      }
      return false
    } finally {
      if (seq === loadSeq && sSeq === patternsSaveSeq) {
        patternsSaving.value = false
      }
    }
  }

  async function savePatternFromClip(
    clipId: string,
    name: string,
    category = '',
  ): Promise<boolean> {
    if (!canMutatePatterns.value) return false
    if (savedPatterns.value.length >= MAX_SAVED_PATTERNS) {
      patternsError.value = `คลังแพทเทิร์นครบเพดาน ${MAX_SAVED_PATTERNS} รายการต่อผังแล้ว`
      return false
    }
    const created = createPatternFromBaseClip(
      doc.value,
      clipId,
      {
        name,
        category,
        kit: compilerKit.value,
        validSeats: currentActiveSeatSet(),
      },
      idFactory,
      new Date(nowFn()).toISOString(),
    )
    if (!created.ok) {
      patternsError.value = created.reason
      return false
    }
    return persistPatterns([...savedPatterns.value, created.pattern])
  }

  async function renameSavedPattern(
    patternId: string,
    name: string,
    category?: string,
  ): Promise<boolean> {
    if (!canMutatePatterns.value) return false
    const trimmed = name.trim().slice(0, 120)
    if (!trimmed) {
      patternsError.value = 'กรุณากรอกชื่อแพทเทิร์น'
      return false
    }
    const idx = savedPatterns.value.findIndex((p) => p.id === patternId)
    if (idx < 0) return false
    const next = savedPatterns.value.map((p, i) =>
      i === idx
        ? {
            ...p,
            name: trimmed,
            category: category !== undefined ? category.trim().slice(0, 80) : p.category,
          }
        : p,
    )
    return persistPatterns(next)
  }

  async function deleteSavedPattern(patternId: string): Promise<boolean> {
    if (!savedPatterns.value.some((p) => p.id === patternId)) return false
    return persistPatterns(savedPatterns.value.filter((p) => p.id !== patternId))
  }

  function applyPatternToClip(
    clipId: string,
    pattern: SavedPattern,
    mode: 'replace' | 'merge' = 'replace',
  ): StudioOpResult {
    if (readOnly.value) {
      return { ok: false, reason: 'โหมดอ่านอย่างเดียว ไม่สามารถแก้ไขได้' }
    }
    const res = applyPatternToBaseClip(doc.value, clipId, pattern, {
      mode,
      validSeats: currentActiveSeatSet(),
    })
    if (!res.ok) {
      errorMsg.value = res.reason
      return res
    }
    applyMutation(() => {
      doc.value = res.doc
    })
    statusMsg.value = `วางแพทเทิร์น "${pattern.name}" ลงคิวแล้ว`
    return res
  }

  // ── Selection & 60fps Playback + Metronome ─────────────────────────────────
  const metronome = new LookaheadMetronome({
    bpm: bpm.value,
    meter: meter.value,
    countInBeats: countInBeats.value,
    createAudioContext: options.createAudioContext,
    onAudioStateChange: (state) => {
      metronomeAudioState.value = state
    },
  })

  let rafId: number | null = null
  let playStartBeat = 0
  let playStartMs = 0

  function stopRaf(): void {
    if (rafId !== null && typeof cancelAnimationFrame === 'function') {
      cancelAnimationFrame(rafId)
    }
    rafId = null
  }

  function pause(): void {
    isPlaying.value = false
    stopRaf()
    metronome.stop()
  }

  function tickPlayback(): void {
    if (!isPlaying.value) return
    const elapsedMs = Math.max(0, nowFn() - playStartMs)
    const nextBeat = playStartBeat + (elapsedMs * bpm.value) / 60_000
    const endBeat = totalBeats.value
    if (nextBeat >= endBeat) {
      playheadBeat.value = endBeat
      pause()
      return
    }
    playheadBeat.value = nextBeat
    if (typeof requestAnimationFrame === 'function') {
      rafId = requestAnimationFrame(tickPlayback)
    }
  }

  function syncMetronomeToTimeline(beat: number): void {
    if (!metronomeEnabled.value) return
    metronome.setTempo(bpm.value, meter.value)
    void metronome.start({
      countInBeats: countInBeats.value,
      startBeat: beat,
    })
  }

  function play(): void {
    if (isPlaying.value) return
    const endBeat = totalBeats.value
    if (endBeat <= 0) return
    if (playheadBeat.value >= endBeat - 0.001) {
      playheadBeat.value = countInBeats.value > 0 ? -countInBeats.value : 0
    }
    playStartBeat = playheadBeat.value
    playStartMs = nowFn()
    isPlaying.value = true

    syncMetronomeToTimeline(playStartBeat)
    if (typeof requestAnimationFrame === 'function') {
      rafId = requestAnimationFrame(tickPlayback)
    }
  }

  function togglePlay(): void {
    if (isPlaying.value) {
      pause()
    } else {
      play()
    }
  }

  function seekBeat(beat: number): void {
    const minBeat = -countInBeats.value
    const maxBeat = totalBeats.value
    const clamped = Math.max(minBeat, Math.min(maxBeat, beat))
    playheadBeat.value = clamped
    if (isPlaying.value) {
      playStartBeat = clamped
      playStartMs = nowFn()
      syncMetronomeToTimeline(clamped)
    }
  }

  function stepCue(delta: -1 | 1): void {
    const cues = compiled.value?.cues ?? []
    if (cues.length > 0) {
      const currentIdx = Math.max(0, activeSliceIndex.value)
      const nextIdx = Math.max(0, Math.min(cues.length - 1, currentIdx + delta))
      const targetBeat = cues[nextIdx]!.start_beat
      seekBeat(targetBeat)
      const baseClip = findBaseClipAtBeat(doc.value.main_clips, targetBeat)
      if (baseClip) {
        selectedClipId.value = baseClip.clip.id
        clearSecondarySelections()
      }
      return
    }
    const ranges = clipRanges.value
    if (ranges.length === 0) return
    const curRange = findBaseClipAtBeat(doc.value.main_clips, Math.floor(playheadBeat.value))
    const curIdx = curRange ? curRange.index : 0
    const nextIdx = Math.max(0, Math.min(ranges.length - 1, curIdx + delta))
    const target = ranges[nextIdx]!
    seekBeat(target.startBeat)
    selectedClipId.value = target.clip.id
    clearSecondarySelections()
  }

  function setMetronomeEnabled(enabled: boolean): void {
    metronomeEnabled.value = enabled
    if (!isPlaying.value) return
    if (enabled) {
      const elapsedMs = Math.max(0, nowFn() - playStartMs)
      const liveBeat = Math.min(totalBeats.value, playStartBeat + (elapsedMs * bpm.value) / 60_000)
      syncMetronomeToTimeline(liveBeat)
    } else {
      metronome.stop()
    }
  }

  function toggleMetronome(): void {
    setMetronomeEnabled(!metronomeEnabled.value)
  }

  async function unlockMetronomeAudio(): Promise<boolean> {
    const ok = await metronome.unlockAudio()
    metronomeAudioState.value = metronome.currentAudioState
    return ok
  }

  watch([bpm, meter], ([nextBpm, nextMeter]) => {
    metronome.setTempo(nextBpm, nextMeter)
    if (isPlaying.value) {
      playStartBeat = playheadBeat.value
      playStartMs = nowFn()
      syncMetronomeToTimeline(playheadBeat.value)
    }
  })

  function clearSecondarySelections(): void {
    selectedLyricBlockId.value = ''
    selectedOverlayTrackId.value = ''
    selectedOverlayClipId.value = ''
    selectedSectionId.value = ''
  }

  function selectClip(clipId: string, seekToStart = false): void {
    selectedClipId.value = clipId
    clearSecondarySelections()
    if (seekToStart) {
      const range = clipRanges.value.find((r) => r.clip.id === clipId)
      if (range) seekBeat(range.startBeat)
    }
  }

  function selectLyricBlock(blockId: string, seekToStart = false): void {
    selectedLyricBlockId.value = blockId
    selectedOverlayTrackId.value = ''
    selectedOverlayClipId.value = ''
    selectedSectionId.value = ''
    if (seekToStart) {
      const block = doc.value.lyric_blocks.find((b) => b.id === blockId)
      if (block) seekBeat(block.start_beat)
    }
  }

  function selectOverlayClip(trackId: string, clipId: string, seekToStart = false): void {
    selectedOverlayTrackId.value = trackId
    selectedOverlayClipId.value = clipId
    selectedLyricBlockId.value = ''
    selectedSectionId.value = ''
    if (seekToStart) {
      const track = doc.value.overlay_tracks.find((t) => t.id === trackId)
      const clip = track?.clips.find((c) => c.id === clipId)
      if (clip) seekBeat(clip.start_beat)
    }
  }

  function selectSection(sectionId: string, seekToStart = false): void {
    selectedSectionId.value = sectionId
    selectedLyricBlockId.value = ''
    selectedOverlayTrackId.value = ''
    selectedOverlayClipId.value = ''
    if (seekToStart) {
      const sec = doc.value.sections.find((s) => s.id === sectionId)
      if (sec) seekBeat(sec.start_beat)
    }
  }

  function setSelectedSeats(seats: Iterable<string>): void {
    selectedSeats.value = new Set(seats)
  }

  function clearSelectedSeats(): void {
    selectedSeats.value = new Set()
  }

  function jumpToIssue(issue: CompiledIssue): void {
    let targetBeat: number | null = issue.beat
    if (targetBeat === null && issue.slice_index !== null && compiled.value?.cues[issue.slice_index]) {
      targetBeat = compiled.value.cues[issue.slice_index]!.start_beat
    }
    if (targetBeat !== null) {
      seekBeat(targetBeat)
    }

    let selectedOverlay = false
    if (issue.track_ids.length > 0) {
      for (const tid of issue.track_ids) {
        const track = doc.value.overlay_tracks.find((t) => t.id === tid)
        if (!track || track.clips.length === 0) continue
        const matchingClip =
          targetBeat !== null
            ? track.clips.find(
                (c) => targetBeat! >= c.start_beat && targetBeat! < c.start_beat + c.duration_beats,
              ) ??
              track.clips.find((c) => c.start_beat === targetBeat) ??
              track.clips[0]
            : track.clips[0]
        if (matchingClip) {
          selectOverlayClip(track.id, matchingClip.id, false)
          selectedOverlay = true
          break
        }
      }
    }

    if (!selectedOverlay && targetBeat !== null) {
      const found = findBaseClipAtBeat(doc.value.main_clips, targetBeat)
      if (found) {
        selectedClipId.value = found.clip.id
        clearSecondarySelections()
      }
    }
    if (issue.seat) {
      selectedSeats.value = new Set([issue.seat])
    }
  }

  // ── Crash-Recovery Detection & Apply ───────────────────────────────────────
  function inspectRecoveryDraft(
    targetLayoutId: number,
    targetSongId: number,
    serverVersion: number,
    serverEquipmentVersion: number,
    serverZonesVersion: number,
  ): void {
    recoveryState.value = null
    const uid = ownerUserId
    if (uid === null || !canWrite.value) return
    const draft = readStudioDraft(uid, targetSongId, nowFn(), storageOpt)
    if (!draft) return
    const status = classifyStudioDraft(draft, {
      layoutId: targetLayoutId,
      version: serverVersion,
      equipmentVersion: serverEquipmentVersion,
      zonesVersion: serverZonesVersion,
    })
    if (status === 'mismatch_layout') return
    const driftDetails: string[] = []
    if (draft.baseEquipmentVersion !== serverEquipmentVersion) {
      driftDetails.push(
        `อุปกรณ์เปลี่ยนจาก v${draft.baseEquipmentVersion} เป็น v${serverEquipmentVersion}`,
      )
    }
    if (draft.baseZonesVersion !== serverZonesVersion) {
      driftDetails.push(`โซนเปลี่ยนจาก v${draft.baseZonesVersion} เป็น v${serverZonesVersion}`)
    }
    if (status === 'stale_song_version') {
      driftDetails.push(
        `เพลงบนเซิร์ฟเวอร์ถูกบันทึกเป็น v${serverVersion} แล้ว (ร่างนี้อ้างอิง v${draft.baseSongVersion})`,
      )
    }
    recoveryState.value = { draft, status, driftDetails }
  }

  function applyRecoveryDraft(): boolean {
    const rec = recoveryState.value
    if (!rec || readOnly.value || rec.status === 'stale_song_version') return false
    const before = captureSnapshot()
    title.value = rec.draft.title
    bpm.value = clampBpm(rec.draft.bpm)
    meter.value = rec.draft.meter || '4/4'
    countInBeats.value = clampCountIn(rec.draft.countInBeats)
    lyrics.value = [...rec.draft.lyrics]
    doc.value = cloneDoc(rec.draft.timeline)
    reconcileSelection()
    pushUndo(before)
    markDirty()

    if (rec.status === 'recoverable_with_drift') {
      dependencyDriftNotice.value =
        rec.driftDetails.length > 0
          ? `กู้คืนฉบับร่างแล้ว แต่พบการเปลี่ยนแปลงข้อมูลประกอบ (${rec.driftDetails.join(' · ')}) กรุณาตรวจพรีวิวและรายการตรวจสอบก่อนบันทึก`
          : 'กู้คืนฉบับร่างแล้ว แต่พบการเปลี่ยนแปลงอุปกรณ์หรือโซน กรุณาตรวจพรีวิวก่อนบันทึก'
    } else {
      statusMsg.value = 'กู้คืนฉบับร่างจากเครื่องแล้ว'
    }

    recoveryState.value = null
    return true
  }

  function discardRecoveryDraft(): void {
    const uid = ownerUserId
    if (uid !== null && uid === options.userId()) {
      clearStudioDraft(uid, songId.value, storageOpt)
    }
    recoveryState.value = null
  }

  // ── Load, Save & Publish OCC Lifecycle ─────────────────────────────────────
  function normalizeRevision(value: string): string {
    return value.replace(/\+00:00$/, 'Z').replace(/\.(\d+)Z$/, (_, fraction: string) => {
      const digits = fraction.replace(/0+$/, '')
      return digits ? `.${digits}Z` : 'Z'
    })
  }

  function setReviewedRevisions(
    r: SongResponse,
    targetLayout: StandLayout,
    targetDashboard: Dashboard,
  ): void {
    reviewedRevisions.value = null
    const { equipment_version, zones_version, layout_updated_at } = r
    if (
      equipment_version === undefined ||
      equipment_version !== targetDashboard.equipment_version ||
      zones_version === undefined ||
      zones_version !== targetDashboard.zones_version ||
      !layout_updated_at ||
      normalizeRevision(layout_updated_at) !== normalizeRevision(targetLayout.updated_at)
    ) {
      dependencyDriftNotice.value =
        'ข้อมูลประกอบยังไม่ตรงกับพรีวิว กรุณาโหลดฉบับล่าสุดและตรวจทานก่อนเผยแพร่'
      return
    }
    reviewedRevisions.value = {
      equipmentVersion: equipment_version,
      zonesVersion: zones_version,
      layoutUpdatedAt: layout_updated_at,
    }
  }

  function applyServerSong(
    r: SongResponse,
    targetLayout: StandLayout,
    targetDashboard: Dashboard,
    fallbackSongId: number,
  ): void {
    if (r.is_timeline_persisted && !r.timeline) {
      throw new Error('ไม่สามารถโหลดข้อมูลไทม์ไลน์เพลงได้')
    }
    const resolvedId = r.id ?? fallbackSongId
    layout.value = targetLayout
    dashboard.value = targetDashboard
    songId.value = resolvedId
    songVersion.value = r.version
    isTimelinePersisted.value = Boolean(r.is_timeline_persisted)
    upgradeBlocker.value = r.timeline_upgrade_blocker ?? null
    title.value = r.sheet.title
    showCode.value = r.show_code ?? null
    bpm.value = clampBpm(r.sheet.bpm || 120)
    meter.value = r.sheet.meter || '4/4'
    countInBeats.value = clampCountIn(r.count_in_beats ?? 0)
    defaultBeats.value = Math.max(1, Math.min(128, Math.trunc(r.default_beats ?? 8)))
    lyrics.value = [...(r.sheet.lyrics ?? [])]

    setReviewedRevisions(r, targetLayout, targetDashboard)

    const dashSong = targetDashboard.songs.find((s) => s.id === resolvedId)
    hasPublishedRelease.value = Boolean(dashSong?.published)
    publishedReleaseId.value = dashSong?.release_id ?? null
    hasUnpublishedChanges.value = Boolean(dashSong?.has_unpublished_changes)

    if (r.timeline_upgrade_blocker || (!r.is_timeline_persisted && !r.timeline)) {
      loadedWithoutTimeline.value = true
      doc.value = createInitialStudioDoc(defaultBeats.value, idFactory)
      selectedClipId.value = ''
    } else if (r.timeline) {
      loadedWithoutTimeline.value = false
      doc.value = cloneDoc(r.timeline)
      selectedClipId.value = doc.value.main_clips[0]?.id ?? ''
    } else {
      loadedWithoutTimeline.value = false
      doc.value = createInitialStudioDoc(defaultBeats.value, idFactory)
      selectedClipId.value = doc.value.main_clips[0]?.id ?? ''
    }

    clearSecondarySelections()
    selectedSeats.value = new Set()
    undoStack.value = []
    redoStack.value = []
    inTransaction.value = false
    transactionBeforeSnapshot = null
    transactionStartDoc = null
    dirty.value = false
    saveStatus.value = 'saved'
    playheadBeat.value = 0
  }

  async function loadExistingSong(
    targetLayout: StandLayout,
    targetDashboard: Dashboard,
    targetSongId: number,
  ): Promise<void> {
    flushAutosave()
    const seq = ++loadSeq
    patternsLoadSeq += 1
    patternsSaveSeq += 1
    ownerUserId = options.userId()
    ready.value = false
    pause()
    loading.value = true
    errorMsg.value = ''
    statusMsg.value = ''
    publishWarnings.value = []
    dependencyDriftNotice.value = ''
    recoveryState.value = null
    savedPatterns.value = []
    patternsVersion.value = 1
    patternsReady.value = false
    patternsLoading.value = false
    patternsSaving.value = false
    patternsError.value = ''
    try {
      const r = await fetchSong(targetLayout.id, targetSongId)
      if (seq !== loadSeq) return
      applyServerSong(r, targetLayout, targetDashboard, targetSongId)
      ready.value = true
      inspectRecoveryDraft(
        targetLayout.id,
        songId.value,
        songVersion.value,
        r.equipment_version ?? targetDashboard.equipment_version ?? 0,
        r.zones_version ?? targetDashboard.zones_version ?? 0,
      )
    } catch (err) {
      if (seq !== loadSeq) return
      errorMsg.value =
        err instanceof Error ? err.message : 'ไม่สามารถโหลดข้อมูลเพลงเข้าสู่ Studio ได้'
    } finally {
      if (seq === loadSeq) {
        loading.value = false
      }
    }
  }

  function initNewSong(targetLayout: StandLayout, targetDashboard: Dashboard): void {
    loadSeq += 1
    patternsLoadSeq += 1
    patternsSaveSeq += 1
    ownerUserId = options.userId()
    pause()
    cancelAutosaveTimer()
    loading.value = false
    errorMsg.value = ''
    statusMsg.value = ''
    publishWarnings.value = []
    dependencyDriftNotice.value = ''
    recoveryState.value = null
    savedPatterns.value = []
    patternsVersion.value = 1
    patternsReady.value = false
    patternsLoading.value = false
    patternsSaving.value = false
    patternsError.value = ''

    layout.value = targetLayout
    dashboard.value = targetDashboard
    songId.value = 0
    songVersion.value = 0
    creationKey.value = idFactory()
    isTimelinePersisted.value = false
    upgradeBlocker.value = null
    loadedWithoutTimeline.value = false
    title.value = 'เพลงใหม่'
    showCode.value = null
    bpm.value = 120
    meter.value = '4/4'
    countInBeats.value = 0
    defaultBeats.value = 8
    lyrics.value = []
    doc.value = createInitialStudioDoc(8, idFactory)
    reviewedRevisions.value = null
    hasPublishedRelease.value = false
    publishedReleaseId.value = null
    hasUnpublishedChanges.value = false

    selectedClipId.value = doc.value.main_clips[0]?.id ?? ''
    clearSecondarySelections()
    selectedSeats.value = new Set()
    undoStack.value = []
    redoStack.value = []
    inTransaction.value = false
    transactionBeforeSnapshot = null
    transactionStartDoc = null
    dirty.value = false
    saveStatus.value = 'saved'
    playheadBeat.value = 0

    ready.value = true
    inspectRecoveryDraft(
      targetLayout.id,
      0,
      0,
      targetDashboard.equipment_version ?? 0,
      targetDashboard.zones_version ?? 0,
    )
  }

  async function refreshPublishPreview(activeLayoutId: number, activeSongId: number): Promise<void> {
    const seq = loadSeq
    reviewedRevisions.value = null
    const [freshLayout, freshDashboard] = await Promise.all([
      getLayout(activeLayoutId),
      fetchDashboard(activeLayoutId),
    ])
    if (seq !== loadSeq) return
    const freshSong = await fetchSong(activeLayoutId, activeSongId)
    if (seq !== loadSeq) return
    applyServerSong(freshSong, freshLayout, freshDashboard, activeSongId)
  }

  async function saveDraft(): Promise<boolean> {
    if (readOnly.value) return false
    return persistDraft()
  }

  async function persistDraft(): Promise<boolean> {
    const activeLayout = layout.value
    if (!canWrite.value || !activeLayout || inTransaction.value || saveStatus.value === 'saving') {
      return false
    }
    if (!title.value.trim()) {
      errorMsg.value = 'กรุณากรอกชื่อเพลงก่อนบันทึก'
      return false
    }
    if (doc.value.main_clips.length === 0) {
      errorMsg.value = 'ต้องมีอย่างน้อย 1 คิวบนไทม์ไลน์หลัก'
      return false
    }
    if (doc.value.main_clips.some((c) => !c.signal.trim())) {
      errorMsg.value = 'กรุณากรอกสัญญาณเริ่มให้ครบทุกคิว'
      return false
    }

    errorMsg.value = ''
    statusMsg.value = ''
    const prevSongId = songId.value
    const seq = loadSeq
    const uid = ownerUserId
    const wasDirty = dirty.value
    saveStatus.value = 'saving'

    try {
      const res = await saveSong(activeLayout.id, prevSongId, {
        version: songVersion.value,
        creation_key: prevSongId === 0 ? creationKey.value : undefined,
        sheet: {
          title: title.value.trim(),
          bpm: bpm.value,
          meter: meter.value,
          lyrics: [...lyrics.value],
          cues: [],
        },
        timeline: doc.value,
        count_in_beats: countInBeats.value,
      })
      if (seq !== loadSeq) return false

      songId.value = res.id
      songVersion.value = res.version
      isTimelinePersisted.value = true
      dirty.value = false
      hasUnpublishedChanges.value = true
      statusMsg.value = 'บันทึกร่างแล้ว'
      cancelAutosaveTimer()

      if (uid !== null) {
        clearStudioDraft(uid, res.id, storageOpt)
        if (prevSongId === 0) {
          clearStudioDraft(uid, 0, storageOpt)
        }
      }
      recoveryState.value = null

      if (prevSongId === 0 && dashboard.value) {
        try {
          const fresh = await fetchSong(activeLayout.id, res.id)
          if (seq !== loadSeq) return false
          if (fresh.version === res.version) {
            setReviewedRevisions(fresh, activeLayout, dashboard.value)
          } else {
            dependencyDriftNotice.value = 'เพลงถูกแก้ไขหลังสร้าง กรุณาโหลดและตรวจทานฉบับล่าสุด'
          }
        } catch {
          if (seq !== loadSeq) return false
          dependencyDriftNotice.value = 'ไม่สามารถตรวจข้อมูลสำหรับเผยแพร่ กรุณาโหลดฉบับล่าสุด'
        }
      }
      saveStatus.value = 'saved'
      return true
    } catch (err) {
      if (seq !== loadSeq) return false
      if (wasDirty) {
        flushAutosave()
      }
      if (err instanceof StandApiError) {
        if (err.status === 409 && err.code === 'ERR-STAND-VERSION-CONFLICT') {
          saveStatus.value = 'conflict'
          errorMsg.value =
            err.message || 'เพลงถูกแก้ไขจากที่อื่น กรุณาโหลดฉบับล่าสุดก่อนบันทึกใหม่'
        } else if (err.status === 503 && err.code === 'ERR-STAND-V1-WRITES-DISABLED') {
          saveStatus.value = wasDirty ? 'dirty' : 'saved'
          errorMsg.value =
            err.message ||
            'ระบบยังไม่เปิดบันทึกไทม์ไลน์ Studio (ฉบับร่างในเครื่องยังคงปลอดภัย)'
        } else {
          saveStatus.value = wasDirty ? 'dirty' : 'saved'
          errorMsg.value = err.message || 'ไม่สามารถบันทึกร่างได้'
        }
      } else {
        saveStatus.value = wasDirty ? 'dirty' : 'saved'
        errorMsg.value = err instanceof Error ? err.message : 'ไม่สามารถบันทึกร่างได้'
      }
      return false
    }
  }

  async function publishDraft(): Promise<boolean> {
    const activeLayout = layout.value
    if (!activeLayout || !canPublish.value) return false

    const seq = loadSeq
    errorMsg.value = ''
    statusMsg.value = ''
    publishWarnings.value = []
    dependencyDriftNotice.value = ''
    publishing.value = true
    try {
      if (dirty.value || !isTimelinePersisted.value || songId.value === 0) {
        const saved = await persistDraft()
        if (!saved || seq !== loadSeq) return false
      }

      const reviewed = reviewedRevisions.value
      if (!reviewed) return false
      const res = await publishSong(activeLayout.id, songId.value, songVersion.value, {
        equipment_version: reviewed.equipmentVersion,
        zones_version: reviewed.zonesVersion,
        layout_updated_at: reviewed.layoutUpdatedAt,
      })
      if (seq !== loadSeq) return false
      publishWarnings.value = res.warnings ?? []
      hasPublishedRelease.value = Boolean(res.published)
      publishedReleaseId.value = res.release_id ?? null
      hasUnpublishedChanges.value = false
      statusMsg.value =
        publishWarnings.value.length > 0
          ? 'เผยแพร่แล้ว (มีคำเตือนที่ควรตรวจสอบ)'
          : 'เผยแพร่แล้ว'
      return true
    } catch (err) {
      if (seq !== loadSeq) return false
      if (err instanceof StandApiError && err.status === 409 && err.code === 'ERR-STAND-VERSION-CONFLICT') {
        try {
          await refreshPublishPreview(activeLayout.id, songId.value)
          if (seq !== loadSeq) return false
          if (reviewedRevisions.value) {
            dependencyDriftNotice.value =
              `${err.message} — โหลดพรีวิวล่าสุดแล้ว กรุณาตรวจทานก่อนกดเผยแพร่อีกครั้ง`
          }
        } catch {
          if (seq !== loadSeq) return false
          dependencyDriftNotice.value = 'ไม่สามารถโหลดพรีวิวล่าสุด กรุณาลองโหลดใหม่ก่อนเผยแพร่'
        }
      } else {
        errorMsg.value = err instanceof Error ? err.message : 'ไม่สามารถเผยแพร่ได้'
      }
      return false
    } finally {
      if (seq === loadSeq) publishing.value = false
    }
  }

  const stopWatchingUser = watch(options.userId, () => {
    loadSeq += 1
    patternsLoadSeq += 1
    patternsSaveSeq += 1
    ownerUserId = null
    ready.value = false
    loading.value = false
    publishing.value = false
    pause()
    cancelAutosaveTimer()
    layout.value = null
    dashboard.value = null
    doc.value = createInitialStudioDoc(8, idFactory)
    songId.value = 0
    songVersion.value = 0
    title.value = ''
    showCode.value = null
    lyrics.value = []
    recoveryState.value = null
    reviewedRevisions.value = null
    upgradeBlocker.value = null
    loadedWithoutTimeline.value = false
    hasPublishedRelease.value = false
    publishedReleaseId.value = null
    hasUnpublishedChanges.value = false
    clearSecondarySelections()
    savedPatterns.value = []
    patternsVersion.value = 1
    patternsReady.value = false
    patternsLoading.value = false
    patternsSaving.value = false
    patternsError.value = ''
    undoStack.value = []
    redoStack.value = []
    inTransaction.value = false
    transactionBeforeSnapshot = null
    transactionStartDoc = null
    dirty.value = false
    saveStatus.value = 'saved'
    errorMsg.value = ''
    statusMsg.value = ''
    publishWarnings.value = []
    dependencyDriftNotice.value = ''
  }, { flush: 'sync' })

  function dispose(): void {
    stopWatchingUser()
    loadSeq += 1
    patternsLoadSeq += 1
    patternsSaveSeq += 1
    ready.value = false
    pause()
    cancelAutosaveTimer()
    metronome.dispose()
  }

  if (getCurrentInstance()) {
    onBeforeUnmount(() => {
      dispose()
    })
  }

  return {
    // Layer 1
    layout,
    dashboard,
    songId,
    songVersion,
    creationKey,
    isTimelinePersisted,
    upgradeBlocker,
    isBlockedLegacy,
    title,
    showCode,
    bpm,
    meter,
    countInBeats,
    defaultBeats,
    lyrics,
    doc,
    reviewedRevisions,
    hasPublishedRelease,
    publishedReleaseId,
    hasUnpublishedChanges,

    // Layer 2
    compiled,
    compileFatalError,
    clipRanges,
    totalBeats,
    totalMs,
    activeSliceIndex,
    activeCue,
    activeBaseClipRange,
    currentFrameColors,
    compatibleMoveSeats,
    previewDefaultTiming,
    applyDefaultTiming,
    previousFrameColors,
    activeIssueSeats,
    errorIssues,
    warningIssues,
    canPublish,

    // Layer 3
    loading,
    ready,
    publishing,
    readOnly,
    playheadBeat,
    isPlaying,
    metronomeEnabled,
    metronomeAudioState,
    selectedClipId,
    selectedLyricBlockId,
    selectedOverlayTrackId,
    selectedOverlayClipId,
    selectedSectionId,
    selectedOverlayTrack,
    selectedOverlayClip,
    selectedSection,
    selectedSeats,
    colorLayer,
    reverse,
    onionSkin,
    showZoneOverlay,
    editorMode,
    editMode,
    savedPatterns,
    patternsVersion,
    patternsLoading,
    patternsSaving,
    patternsError,
    canMutatePatterns,
    saveStatus,
    dirty,
    errorMsg,
    statusMsg,
    publishWarnings,
    dependencyDriftNotice,
    recoveryState,

    // Undo/Redo & Drag Transaction
    canUndo,
    canRedo,
    undoCount,
    redoCount,
    inTransaction,
    applyMutation,
    beginTransaction,
    commitTransaction,
    cancelTransaction,
    undo,
    redo,

    // Document & NLE Operations
    setTitle,
    setBpm,
    setMeter,
    setCountInBeats,
    setLyrics,
    addClip,
    updateClipMeta,
    trimClip,
    reorderClip,
    deleteClip,
    splitClipAtBeat,
    duplicateClip,
    canMergeWithNext,
    mergeWithNextClip,
    applyMoveToClip,
    clearMovesInClip,
    paintTargetsInClip,
    clearTargetsInClip,
    matchTargetsInClip,
    addLyric,
    updateLyric,
    moveLyric,
    trimLyric,
    deleteLyric,
    setEditMode,
    rollingTrimClips,
    toggleLyricSyncLock,

    // Phase 4: Overlay Tracks, Clips, Wave & Bake Wave
    addOverlayTrackAction,
    updateOverlayTrackAction,
    reorderOverlayTrackAction,
    deleteOverlayTrackAction,
    toggleOverlayTrackMute,
    toggleOverlayTrackSyncLock,
    addOverlayClipAction,
    updateOverlayClipAction,
    moveOverlayClipAction,
    trimOverlayClipAction,
    trimOverlayClipLeftAction,
    deleteOverlayClipAction,
    splitOverlayClipAction,
    bakeWaveClipAction,
    createWaveClipAction,

    // Phase 4: Section Markers
    addSectionAction,
    updateSectionAction,
    moveSectionAction,
    trimSectionAction,
    deleteSectionAction,

    // Phase 4: Saved Patterns Copy-on-Apply & OCC
    loadPatterns,
    savePatternFromClip,
    renameSavedPattern,
    deleteSavedPattern,
    applyPatternToClip,

    // Selection & Playback
    selectClip,
    selectLyricBlock,
    selectOverlayClip,
    selectSection,
    clearSecondarySelections,
    setSelectedSeats,
    clearSelectedSeats,
    jumpToIssue,
    play,
    pause,
    togglePlay,
    seekBeat,
    stepCue,
    setMetronomeEnabled,
    toggleMetronome,
    unlockMetronomeAudio,

    // Lifecycle, Recovery, Save & Publish
    loadExistingSong,
    initNewSong,
    applyRecoveryDraft,
    discardRecoveryDraft,
    flushAutosave,
    saveDraft,
    publishDraft,
    dispose,
  }
}
