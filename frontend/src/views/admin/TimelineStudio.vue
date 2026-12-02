<script setup lang="ts">
import { computed, nextTick, onBeforeUnmount, onMounted, reactive, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import AppButton from '@/components/ui/AppButton.vue'
import { labelStyleOf, seatLabels } from '@/lib/geometry'
import { errorMessage } from '@/lib/format'
import { createMetronome } from '@/lib/metronome'
import { beatGridLines, beatsPerBar, clampBpm, snapToNearest, tapTempo } from '@/lib/timing'
import { rippleShift } from '@/lib/timeline'
import { computePeaks } from '@/lib/waveform'
import * as actionsService from '@/services/actions'
import * as propsService from '@/services/props'
import * as sectionsService from '@/services/sections'
import * as standsService from '@/services/stands'
import * as timelineService from '@/services/timeline'
import type {
  Action,
  ActionClip,
  ActionTrack,
  ClipTargetType,
  Frame,
  LyricClip,
  Prop,
  SectionOut,
  StandOut,
} from '@/types/domain'

/**
 * 🎬 Timeline Studio — หน้าเพลง cheering
 * Phase 2.1: แคนวาสที่นั่ง + playhead ตามบีต
 * Phase 2.2: แทร็กท่าทาง (global/zone) ซ้อนหลายแทร็ก + แทร็กคำร้อง/จังหวะ/คิวกลอง
 */
const route = useRoute()
const router = useRouter()
const sectionId = computed(() => Number(route.params.sectionId))

const section = ref<SectionOut | null>(null)
const stand = ref<StandOut | null>(null)
const propList = ref<Prop[]>([])
const actionList = ref<Action[]>([])
const frames = ref<Frame[]>([])
const tracks = ref<Array<{ track: ActionTrack; clips: ActionClip[] }>>([])
const lyrics = ref<LyricClip[]>([])
const loading = ref(true)
const error = ref('')
const saving = ref(false)

const selectedPropId = ref<number | null>(null)
const currentIndex = ref(0)
const elapsedMs = ref(0)
const playing = ref(false)
let timer: number | null = null

// ── metronome + tap-to-mark (Phase 2.3) ────────────────────────────
const metronome = createMetronome()
const metronomeOn = ref(false)
const tapMarkers = ref<number[]>([])
const tapBpm = ref<number | null>(null)
let tapTimes: number[] = []
let lastTapAt = 0

// ── power editing (Phase 2.4) ──────────────────────────────────────
const rippleOn = ref(false)
const onionOn = ref(false)
// มือถือ: โฟกัสทีละเลน (CapCut-style) — แสตน หรือ ไทม์ไลน์
const mobileTab = ref<'stage' | 'timeline'>('stage')
interface GridOp {
  frameId: number
  before: Array<number | null> | null
  after: Array<number | null> | null
}
const undoStack = ref<GridOp[]>([])
const redoStack = ref<GridOp[]>([])

// ── audio (Phase 2.5) ──────────────────────────────────────────────
const API_BASE = (import.meta.env.VITE_API_BASE_URL || 'http://localhost:8000').replace(/\/+$/, '')
const audioUrl = ref<string | null>(null)
const waveformPeaks = ref<number[]>([])
const waveCanvas = ref<HTMLCanvasElement | null>(null)
const audioInput = ref<HTMLInputElement | null>(null)
let audioEl: HTMLAudioElement | null = null

const size = computed(() => (stand.value ? stand.value.rows * stand.value.cols : 0))
const currentFrame = computed<Frame | null>(() => frames.value[currentIndex.value] ?? null)
const labelSpec = computed(() => (stand.value ? labelStyleOf(stand.value) : null))
const zoneNames = computed(() => (stand.value?.zones ?? []).map((z) => z.name))

function propColor(id: number | null | undefined): string {
  if (id == null) return ''
  return propList.value.find((p) => p.id === id)?.color_hex || '#9ca3af'
}

function seatLabel(r: number, c: number): string {
  if (!labelSpec.value) return `${r},${c}`
  const l = seatLabels(r, c, labelSpec.value)
  return `${l.row}${l.col}`
}

/** ทุกที่นั่งของแสตน — ใช้เลือก target แบบรายที่นั่ง */
const seatCells = computed(() => {
  if (!stand.value) return [] as { row: number; col: number; label: string }[]
  const out: { row: number; col: number; label: string }[] = []
  for (let r = 0; r < stand.value.rows; r += 1) {
    for (let c = 0; c < stand.value.cols; c += 1) {
      out.push({ row: r, col: c, label: seatLabel(r, c) })
    }
  }
  return out
})

function frameDurationMs(f: Frame | null): number {
  if (!section.value || !f) return 0
  const beats = f.beats || section.value.default_beats
  return Math.round((beats * 60000) / section.value.bpm)
}

const totalMs = computed(() => frames.value.reduce((s, f) => s + frameDurationMs(f), 0))

// เวลารวมจากต้นเพลงจนถึงตำแหน่ง playhead ปัจจุบัน
const globalElapsedMs = computed(
  () =>
    frames.value.slice(0, currentIndex.value).reduce((s, f) => s + frameDurationMs(f), 0) +
    elapsedMs.value,
)

const bpb = computed(() => beatsPerBar(section.value?.time_signature || '4/4'))
const beatLines = computed(() => beatGridLines(scaleMs.value, section.value?.bpm || 0, bpb.value))
// กันเส้นแน่นเกิน: ถ้ามากเกิน 240 เส้นให้เหลือเฉพาะเส้นห้อง (bar)
const visibleBeatLines = computed(() =>
  beatLines.value.length > 240 ? beatLines.value.filter((l) => l.isBar) : beatLines.value,
)

function toggleMetronome() {
  if (!section.value) return
  if (metronomeOn.value) {
    metronome.stop()
    metronomeOn.value = false
  } else {
    metronome.start(section.value.bpm, bpb.value)
    metronomeOn.value = true
  }
}

function onTap() {
  const now = performance.now()
  if (now - lastTapAt > 2000) tapTimes = []
  lastTapAt = now
  tapTimes.push(now)
  tapMarkers.value.push(Math.round(globalElapsedMs.value))
  if (tapTimes.length >= 2) tapBpm.value = clampBpm(tapTempo(tapTimes) ?? section.value?.bpm ?? 180)
}

async function applyTapBpm() {
  if (!section.value || !tapBpm.value) return
  try {
    section.value = await sectionsService.updateSection(section.value.id, { bpm: tapBpm.value })
    tapBpm.value = null
    tapTimes = []
  } catch (e) {
    error.value = errorMessage(e)
  }
}

function snapStart(ms: number): number {
  return snapToNearest(ms, tapMarkers.value, 150)
}

// แถบเวลาใช้ความยาวสูงสุดของ (เฟรม / คลิป / คำร้อง) เพื่อไม่ให้ตัดของที่เกิน
const scaleMs = computed(() => {
  let m = totalMs.value
  for (const { clips } of tracks.value) for (const c of clips) m = Math.max(m, c.start_ms + c.duration_ms)
  for (const l of lyrics.value) m = Math.max(m, l.start_ms + l.duration_ms)
  return Math.max(m, 1)
})

function pct(ms: number): number {
  return (ms / scaleMs.value) * 100
}

function fmtTime(ms: number): string {
  const s = Math.floor(ms / 1000)
  const m = Math.floor(s / 60)
  return `${m}:${String(s % 60).padStart(2, '0')}`
}

function currentSeatIndex(r: number, c: number): number {
  return r * (stand.value?.cols ?? 0) + c
}

function gridAt(index: number): number | null {
  const g = currentFrame.value?.grid_data
  return g && index < g.length ? (g[index] ?? null) : null
}

const prevFrame = computed<Frame | null>(() =>
  currentIndex.value > 0 ? (frames.value[currentIndex.value - 1] ?? null) : null,
)

function gridAtPrev(index: number): number | null {
  const g = prevFrame.value?.grid_data
  return g && index < g.length ? (g[index] ?? null) : null
}

/** ค่า onion skin ที่จะโชว์ใต้ช่อง (เฉพาะตอนช่องว่าง + เฟรมก่อนมีค่า) */
function onionAt(index: number): number | null {
  if (!onionOn.value) return null
  if (gridAt(index) != null) return null
  return gridAtPrev(index)
}

async function applyGrid(frameId: number, grid: Array<number | null> | null) {
  const arr = grid ?? Array.from({ length: size.value }, () => null)
  try {
    const updated = await timelineService.updateFrame(frameId, { grid_data: arr })
    const i = frames.value.findIndex((x) => x.id === frameId)
    if (i >= 0) frames.value[i] = updated
    const cur = currentFrame.value
    if (cur && cur.id === frameId) cur.grid_data = arr
  } catch (e) {
    error.value = errorMessage(e)
  }
}

async function undo() {
  const op = undoStack.value.pop()
  if (!op) return
  redoStack.value.push(op)
  await applyGrid(op.frameId, op.before)
}

async function redo() {
  const op = redoStack.value.pop()
  if (!op) return
  undoStack.value.push(op)
  await applyGrid(op.frameId, op.after)
}

// frames with cumulative start (สำหรับแถบเฟรม)
const frameSegments = computed(() => {
  let t = 0
  return frames.value.map((f, i) => {
    const dur = frameDurationMs(f)
    const seg = { i, start: t, dur, name: f.name || `เฟรม ${i + 1}` }
    t += dur
    return seg
  })
})

async function load() {
  loading.value = true
  error.value = ''
  try {
    section.value = await sectionsService.getSection(sectionId.value)
    const evId = section.value.event_id
    const [sd, pr, ac, fr, tr, ly] = await Promise.all([
      standsService.getStand(section.value.stand_id),
      propsService.listProps(evId),
      actionsService.listActions(evId),
      timelineService.listFrames(section.value.id),
      timelineService.listTracks(section.value.id),
      timelineService.listLyrics(section.value.id),
    ])
    stand.value = sd
    propList.value = pr
    actionList.value = ac
    frames.value = fr
    lyrics.value = ly
    const withClips = await Promise.all(
      tr.map(async (track) => ({ track, clips: await timelineService.listClips(track.id) })),
    )
    tracks.value = withClips
    selectedPropId.value = pr[0]?.id ?? null
    currentIndex.value = Math.min(currentIndex.value, Math.max(0, fr.length - 1))
    await loadAudio()
  } catch (e) {
    error.value = errorMessage(e)
  } finally {
    loading.value = false
  }
}

onMounted(load)
onMounted(() => window.addEventListener('keydown', onKey))

// ── audio load + waveform ──────────────────────────────────────────
function waveAudioCleanup() {
  if (audioEl) {
    audioEl.pause()
    audioEl = null
  }
}

async function loadAudio() {
  waveAudioCleanup()
  const sec = section.value
  if (!sec?.audio_path) {
    audioUrl.value = null
    waveformPeaks.value = []
    return
  }
  try {
    const { audio_url } = await sectionsService.getAudioUrl(sec.id)
    if (!audio_url) {
      audioUrl.value = null
      waveformPeaks.value = []
      return
    }
    const abs = `${API_BASE}${audio_url}`
    audioUrl.value = abs
    audioEl = new Audio(abs)
    audioEl.preload = 'auto'
    const res = await fetch(abs)
    const buf = await res.arrayBuffer()
    const Ctor = window.AudioContext ?? (window as unknown as { webkitAudioContext?: typeof AudioContext }).webkitAudioContext
    if (Ctor) {
      const ac = new Ctor()
      try {
        const decoded = await ac.decodeAudioData(buf.slice(0))
        waveformPeaks.value = computePeaks(decoded.getChannelData(0), 600)
      } finally {
        void ac.close()
      }
    }
  } catch {
    waveformPeaks.value = []
  }
}

function drawWave() {
  const el = waveCanvas.value
  if (!el) return
  const dpr = window.devicePixelRatio || 1
  const w = el.clientWidth || 600
  const h = 48
  el.width = Math.round(w * dpr)
  el.height = Math.round(h * dpr)
  el.style.height = `${h}px`
  const ctx = el.getContext('2d')
  if (!ctx) return
  ctx.setTransform(dpr, 0, 0, dpr, 0, 0)
  ctx.clearRect(0, 0, w, h)
  const p = waveformPeaks.value
  if (!p.length) return
  const barW = w / p.length
  ctx.fillStyle = '#94a3b8'
  for (let i = 0; i < p.length; i += 1) {
    const bh = Math.max(1, (p[i] ?? 0) * h)
    ctx.fillRect(i * barW, (h - bh) / 2, Math.max(1, barW - 0.5), bh)
  }
}

watch([waveformPeaks, loading], () => {
  void nextTick().then(drawWave)
})

function pickAudio() {
  audioInput.value?.click()
}

async function onAudioChange(e: Event) {
  const input = e.target as HTMLInputElement
  const f = input.files?.[0]
  if (!f || !section.value) return
  try {
    section.value = await sectionsService.uploadAudio(section.value.id, f)
    await loadAudio()
  } catch (err) {
    error.value = errorMessage(err)
  } finally {
    input.value = ''
  }
}

async function paintSeat(r: number, c: number) {
  const f = currentFrame.value
  if (!f || !stand.value) return
  const idx = currentSeatIndex(r, c)
  const before = f.grid_data ? [...f.grid_data] : null
  const grid: Array<number | null> = before
    ? [...before]
    : Array.from({ length: size.value }, () => null)
  const prev = grid[idx] ?? null
  grid[idx] = prev === selectedPropId.value ? null : selectedPropId.value
  f.grid_data = grid
  undoStack.value.push({ frameId: f.id, before, after: [...grid] })
  if (undoStack.value.length > 60) undoStack.value.shift()
  redoStack.value = []
  saving.value = true
  try {
    const updated = await timelineService.updateFrame(f.id, { grid_data: grid })
    const i = frames.value.findIndex((x) => x.id === f.id)
    if (i >= 0) frames.value[i] = updated
  } catch (e) {
    error.value = errorMessage(e)
    await load()
  } finally {
    saving.value = false
  }
}

async function addFrame() {
  if (!section.value) return
  try {
    const empty = Array.from({ length: size.value }, () => null)
    const f = await timelineService.createFrame(section.value.id, {
      name: `เฟรม ${frames.value.length + 1}`,
      order_index: frames.value.length,
      grid_data: empty,
    })
    frames.value.push(f)
    currentIndex.value = frames.value.length - 1
  } catch (e) {
    error.value = errorMessage(e)
  }
}

async function deleteFrame(f: Frame) {
  if (!window.confirm('ลบเฟรมนี้?')) return
  try {
    await timelineService.deleteFrame(f.id)
    frames.value = frames.value.filter((x) => x.id !== f.id)
    currentIndex.value = Math.min(currentIndex.value, Math.max(0, frames.value.length - 1))
  } catch (e) {
    error.value = errorMessage(e)
  }
}

async function moveFrame(index: number, dir: -1 | 1) {
  if (!section.value) return
  const target = index + dir
  if (target < 0 || target >= frames.value.length) return
  const ids = frames.value.map((f) => f.id)
  const [moved] = ids.splice(index, 1)
  if (moved == null) return
  ids.splice(target, 0, moved)
  const currentId = frames.value[currentIndex.value]?.id
  try {
    await timelineService.reorderFrames(section.value.id, ids)
    const byId = new Map(frames.value.map((f) => [f.id, f]))
    frames.value = ids.map((id) => byId.get(id)!)
    const newIdx = currentId != null ? frames.value.findIndex((f) => f.id === currentId) : -1
    currentIndex.value = newIdx >= 0 ? newIdx : Math.min(target, frames.value.length - 1)
  } catch (e) {
    error.value = errorMessage(e)
    await load()
  }
}

async function rippleAfter(fromMs: number, delta: number) {
  for (const row of tracks.value) {
    const shifted = rippleShift(row.clips, fromMs, delta)
    for (let k = 0; k < shifted.length; k += 1) {
      const next = shifted[k]!
      const prev = row.clips[k]!
      if (next.start_ms !== prev.start_ms) {
        await timelineService.updateClip(next.id, { start_ms: next.start_ms })
      }
    }
    row.clips = shifted
  }
  const shiftedLyrics = rippleShift(lyrics.value, fromMs, delta)
  for (let k = 0; k < shiftedLyrics.length; k += 1) {
    const next = shiftedLyrics[k]!
    const prev = lyrics.value[k]!
    if (next.start_ms !== prev.start_ms) {
      await timelineService.updateLyric(next.id, { start_ms: next.start_ms })
    }
  }
  lyrics.value = shiftedLyrics
}

async function setBeats(f: Frame, value: number) {
  const i = frames.value.findIndex((x) => x.id === f.id)
  if (i < 0) return
  const startBefore = frames.value.slice(0, i).reduce((s, x) => s + frameDurationMs(x), 0)
  const oldDur = frameDurationMs(f)
  try {
    const updated = await timelineService.updateFrame(f.id, { beats: value || null })
    frames.value[i] = updated
    if (rippleOn.value) {
      const delta = frameDurationMs(updated) - oldDur
      if (delta !== 0) await rippleAfter(startBefore + oldDur, delta)
    }
  } catch (e) {
    error.value = errorMessage(e)
  }
}

async function cloneFrame(f: Frame) {
  if (!section.value) return
  try {
    const created = await timelineService.createFrame(section.value.id, {
      name: `${f.name || 'เฟรม'} (สำเนา)`,
      beats: f.beats,
      order_index: frames.value.length,
      grid_data: f.grid_data ? [...f.grid_data] : null,
      grid_l: f.grid_l ? [...f.grid_l] : null,
      grid_r: f.grid_r ? [...f.grid_r] : null,
    })
    frames.value.push(created)
    currentIndex.value = frames.value.length - 1
  } catch (e) {
    error.value = errorMessage(e)
  }
}

// Loop group — ทำซ้ำชุดเฟรมที่เลือก (ท้ายไทม์ไลน์)
const loopForm = reactive({ from: 1, len: 2, times: 2 })
async function applyLoop() {
  if (!section.value) return
  const startIdx = Math.max(0, loopForm.from - 1)
  const slice = frames.value.slice(startIdx, startIdx + Math.max(1, loopForm.len))
  if (!slice.length) return
  try {
    for (let t = 0; t < Math.max(1, loopForm.times); t += 1) {
      for (const f of slice) {
        const created = await timelineService.createFrame(section.value.id, {
          name: f.name,
          beats: f.beats,
          order_index: frames.value.length,
          grid_data: f.grid_data ? [...f.grid_data] : null,
          grid_l: f.grid_l ? [...f.grid_l] : null,
          grid_r: f.grid_r ? [...f.grid_r] : null,
        })
        frames.value.push(created)
      }
    }
  } catch (e) {
    error.value = errorMessage(e)
  }
}

function onKey(e: KeyboardEvent) {
  const el = e.target as HTMLElement | null
  if (el && ['INPUT', 'TEXTAREA', 'SELECT'].includes(el.tagName)) return
  if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 'z') {
    e.preventDefault()
    if (e.shiftKey) void redo()
    else void undo()
  }
}

// ── action tracks ──────────────────────────────────────────────────
async function addTrack() {
  if (!section.value) return
  try {
    const t = await timelineService.createTrack(section.value.id, { name: `แทร็กท่า ${tracks.value.length + 1}` })
    tracks.value.push({ track: t, clips: [] })
  } catch (e) {
    error.value = errorMessage(e)
  }
}

async function deleteTrack(trackId: number) {
  if (!window.confirm('ลบแทร็กนี้และคลิปทั้งหมด?')) return
  try {
    await timelineService.deleteTrack(trackId)
    tracks.value = tracks.value.filter((x) => x.track.id !== trackId)
  } catch (e) {
    error.value = errorMessage(e)
  }
}

const addingTrackId = ref<number | null>(null)
const clipForm = reactive<{
  actionId: number | null
  targetType: ClipTargetType
  zone: string
  seats: Array<{ row: number; col: number }>
  start: number
  duration: number
}>({
  actionId: null,
  targetType: 'global',
  zone: '',
  seats: [],
  start: 0,
  duration: 2000,
})

function toggleSeat(r: number, c: number) {
  const i = clipForm.seats.findIndex((s) => s.row === r && s.col === c)
  if (i >= 0) clipForm.seats.splice(i, 1)
  else clipForm.seats.push({ row: r, col: c })
}

function seatSelected(r: number, c: number): boolean {
  return clipForm.seats.some((s) => s.row === r && s.col === c)
}

function openAddClip(trackId: number) {
  addingTrackId.value = trackId
  clipForm.actionId = actionList.value[0]?.id ?? null
  clipForm.targetType = 'global'
  clipForm.zone = zoneNames.value[0] ?? ''
  clipForm.seats = []
  clipForm.start = snapStart(Math.round(globalElapsedMs.value))
  clipForm.duration = frameDurationMs(currentFrame.value) || 2000
}

async function submitClip(trackId: number) {
  if (!clipForm.actionId) return
  if (clipForm.targetType === 'zone' && !clipForm.zone) {
    error.value = 'ต้องเลือกโซนสำหรับ target แบบ zone'
    return
  }
  if (clipForm.targetType === 'individual' && clipForm.seats.length === 0) {
    error.value = 'ต้องเลือกอย่างน้อย 1 ที่นั่งสำหรับ target รายที่นั่ง'
    return
  }
  const target =
    clipForm.targetType === 'zone'
      ? { zone: clipForm.zone }
      : clipForm.targetType === 'individual'
        ? { seats: clipForm.seats.map((s) => ({ row: s.row, col: s.col })) }
        : {}
  try {
    const clip = await timelineService.createClip(trackId, {
      action_id: clipForm.actionId,
      target_type: clipForm.targetType,
      target,
      start_ms: Math.max(0, clipForm.start),
      duration_ms: Math.max(1, clipForm.duration),
    })
    const row = tracks.value.find((x) => x.track.id === trackId)
    if (row) row.clips.push(clip)
    addingTrackId.value = null
  } catch (e) {
    error.value = errorMessage(e)
  }
}

async function deleteClip(trackId: number, clipId: number) {
  try {
    await timelineService.deleteClip(clipId)
    const row = tracks.value.find((x) => x.track.id === trackId)
    if (row) row.clips = row.clips.filter((c) => c.id !== clipId)
  } catch (e) {
    error.value = errorMessage(e)
  }
}

function actionName(id: number): string {
  return actionList.value.find((a) => a.id === id)?.name ?? `#${id}`
}

function clipTargetLabel(c: ActionClip): string {
  if (c.target_type === 'zone') return `โซน: ${String((c.target as { zone?: string }).zone ?? '')}`
  if (c.target_type === 'individual') return 'รายที่นั่ง'
  return 'ทั้งแสตน'
}

// ── lyrics ─────────────────────────────────────────────────────────
const showLyricForm = ref(false)
const lyricForm = reactive<{ text: string; kind: 'lyric' | 'count' | 'drum_cue'; start: number; duration: number }>({
  text: '',
  kind: 'lyric',
  start: 0,
  duration: 2000,
})

function openLyricForm() {
  lyricForm.text = ''
  lyricForm.kind = 'lyric'
  lyricForm.start = snapStart(Math.round(globalElapsedMs.value))
  lyricForm.duration = frameDurationMs(currentFrame.value) || 2000
  showLyricForm.value = true
}

async function addLyric() {
  if (!section.value || !lyricForm.text.trim()) return
  try {
    const ly = await timelineService.createLyric(section.value.id, {
      text: lyricForm.text.trim(),
      kind: lyricForm.kind,
      start_ms: Math.max(0, lyricForm.start),
      duration_ms: Math.max(0, lyricForm.duration),
    })
    lyrics.value.push(ly)
    showLyricForm.value = false
  } catch (e) {
    error.value = errorMessage(e)
  }
}

async function deleteLyric(id: number) {
  try {
    await timelineService.deleteLyric(id)
    lyrics.value = lyrics.value.filter((l) => l.id !== id)
  } catch (e) {
    error.value = errorMessage(e)
  }
}

const LYRIC_KIND_LABEL: Record<LyricClip['kind'], string> = {
  lyric: 'คำร้อง',
  count: 'จังหวะนับ',
  drum_cue: 'คิวกลอง',
}

// ── playhead ───────────────────────────────────────────────────────
function stop() {
  playing.value = false
  if (timer) window.clearInterval(timer)
  timer = null
  if (audioEl && !audioEl.paused) audioEl.pause()
}

function framesIndexForGlobalMs(gms: number): { index: number; elapsed: number } {
  let acc = 0
  for (let i = 0; i < frames.value.length; i += 1) {
    const d = frameDurationMs(frames.value[i]!)
    if (gms < acc + d || i === frames.value.length - 1) {
      return { index: i, elapsed: Math.max(0, gms - acc) }
    }
    acc += d
  }
  return { index: 0, elapsed: 0 }
}

function play() {
  if (!frames.value.length) return
  if (playing.value) {
    stop()
    return
  }
  playing.value = true
  if (audioEl) {
    audioEl.currentTime = globalElapsedMs.value / 1000
    void audioEl.play().catch(() => {})
  }
  let last = performance.now()
  timer = window.setInterval(() => {
    // audio-master: ถ้ามีไฟล์เสียง ให้เดินตามนาฬิกาเสียง
    if (audioEl && !audioEl.paused) {
      const pos = framesIndexForGlobalMs(audioEl.currentTime * 1000)
      currentIndex.value = pos.index
      elapsedMs.value = pos.elapsed
      if (audioEl.ended) stop()
      return
    }
    const now = performance.now()
    const dt = now - last
    last = now
    elapsedMs.value += dt
    const dur = frameDurationMs(currentFrame.value)
    if (elapsedMs.value >= dur) {
      elapsedMs.value -= dur
      if (currentIndex.value < frames.value.length - 1) currentIndex.value += 1
      else {
        currentIndex.value = 0
        elapsedMs.value = 0
        stop()
      }
    }
  }, 50)
}
function goTo(i: number) {
  stop()
  currentIndex.value = Math.max(0, Math.min(frames.value.length - 1, i))
  elapsedMs.value = 0
}
watch(currentIndex, () => {
  if (!playing.value) elapsedMs.value = 0
})

onBeforeUnmount(() => {
  stop()
  metronome.stop()
  waveAudioCleanup()
  window.removeEventListener('keydown', onKey)
})

const progressPct = computed(() => {
  const dur = frameDurationMs(currentFrame.value)
  return dur ? Math.min(100, (elapsedMs.value / dur) * 100) : 0
})
</script>

<template>
  <div class="flex h-[100dvh] flex-col overflow-hidden">
    <header class="flex h-14 shrink-0 items-center gap-3 border-b border-line bg-surface px-4">
      <AppButton size="sm" variant="secondary" @click="router.push({ name: 'event-sections', params: { eventId: section?.event_id } })">
        <i class="bi bi-arrow-left" aria-hidden="true" /> กลับ
      </AppButton>
      <div class="min-w-0 flex-1">
        <div class="truncate font-display text-title-m font-bold">
          {{ section ? `${section.code} · ${section.title}` : 'Timeline Studio' }}
        </div>
        <div class="truncate text-caption text-ink-3">
          {{ section?.bpm }} BPM · {{ section?.slot_mode === 'dual' ? '2 มือ' : '1 ตำแหน่ง' }}
          <span v-if="saving" class="ml-2 text-warn">กำลังบันทึก…</span>
        </div>
      </div>
      <input ref="audioInput" type="file" accept="audio/*" class="hidden" @change="onAudioChange" />
      <AppButton size="sm" variant="secondary" @click="pickAudio">
        <i class="bi bi-music-note-list" aria-hidden="true" />
        {{ section?.audio_path ? 'เปลี่ยนเสียง' : 'อัปโหลดเสียง' }}
      </AppButton>
      <AppButton size="sm" @click="addFrame"><i class="bi bi-plus-lg" aria-hidden="true" /> เพิ่มเฟรม</AppButton>
    </header>

    <p v-if="error" class="bg-danger-soft px-4 py-2 text-caption text-danger">{{ error }}</p>

    <div v-if="loading" class="grid flex-1 place-items-center text-ink-3">กำลังโหลด…</div>

    <div v-else class="flex min-h-0 flex-1 flex-col lg:flex-row">
      <!-- มือถือ: สลับโฟกัสแสตน / ไทม์ไลน์ -->
      <div class="flex shrink-0 border-b border-line lg:hidden">
        <button
          type="button"
          class="flex-1 border-b-2 py-2.5 text-sm font-semibold"
          :class="mobileTab === 'stage' ? 'border-brand text-brand' : 'border-transparent text-ink-2'"
          @click="mobileTab = 'stage'"
        >
          <i class="bi bi-grid-3x3-gap" aria-hidden="true" /> แสตน
        </button>
        <button
          type="button"
          class="flex-1 border-b-2 py-2.5 text-sm font-semibold"
          :class="mobileTab === 'timeline' ? 'border-brand text-brand' : 'border-transparent text-ink-2'"
          @click="mobileTab = 'timeline'"
        >
          <i class="bi bi-film" aria-hidden="true" /> ไทม์ไลน์
        </button>
      </div>

      <!-- ซ้าย: แคนวาสที่นั่ง + palette -->
      <section
        class="min-h-0 flex-1 flex-col border-b border-line lg:border-b-0 lg:border-r"
        :class="mobileTab === 'stage' ? 'flex' : 'hidden lg:flex'"
      >
        <div class="min-h-0 flex-1 overflow-auto p-4">
          <div v-if="!stand" class="text-ink-3">ไม่พบแสตน</div>
          <div
            v-else
            class="mx-auto grid gap-0.5"
            :style="{ gridTemplateColumns: `repeat(${stand.cols}, minmax(0, 1fr))`, maxWidth: '640px' }"
          >
            <template v-for="r in stand.rows" :key="r">
              <button
                v-for="c in stand.cols"
                :key="`${r}-${c}`"
                type="button"
                class="relative aspect-square rounded-[3px] border border-line text-[9px] transition-colors"
                :style="gridAt(currentSeatIndex(r - 1, c - 1)) != null ? { backgroundColor: propColor(gridAt(currentSeatIndex(r - 1, c - 1))) } : {}"
                :title="seatLabel(r - 1, c - 1)"
                @click="paintSeat(r - 1, c - 1)"
              >
                <span
                  v-if="onionAt(currentSeatIndex(r - 1, c - 1)) != null"
                  class="pointer-events-none absolute inset-0 rounded-[3px] opacity-30"
                  :style="{ backgroundColor: propColor(onionAt(currentSeatIndex(r - 1, c - 1))) }"
                />
                <span v-if="gridAt(currentSeatIndex(r - 1, c - 1)) == null" class="relative text-ink-3">{{ seatLabel(r - 1, c - 1) }}</span>
              </button>
            </template>
          </div>
          <p class="mt-3 text-center text-caption text-ink-3">คลิกช่องเพื่อลงอุปกรณ์ที่เลือก · คลิกซ้ำเพื่อลบ</p>
        </div>

        <div class="shrink-0 border-t border-line p-3">
          <div class="mb-1 text-caption font-semibold text-ink-2">อุปกรณ์</div>
          <div class="flex flex-wrap gap-2">
            <button
              v-for="p in propList"
              :key="p.id"
              type="button"
              class="flex items-center gap-1.5 rounded-control border px-2 py-1 text-caption"
              :class="selectedPropId === p.id ? 'border-brand bg-brand-tint text-brand' : 'border-line text-ink-2'"
              @click="selectedPropId = p.id"
            >
              <span class="h-4 w-4 rounded-full border border-line" :style="p.color_hex ? { backgroundColor: p.color_hex } : {}" />
              {{ p.name }}
            </button>
            <button
              type="button"
              class="rounded-control border px-2 py-1 text-caption"
              :class="selectedPropId === null ? 'border-brand bg-brand-tint text-brand' : 'border-line text-ink-2'"
              @click="selectedPropId = null"
            >
              ลบ (ว่าง)
            </button>
          </div>
        </div>
      </section>

      <!-- ขวา: ไทม์ไลน์ -->
      <section
        class="min-h-0 flex-1 flex-col lg:flex-none lg:w-[440px]"
        :class="mobileTab === 'timeline' ? 'flex' : 'hidden lg:flex'"
      >
        <div class="shrink-0 border-b border-line p-3">
          <div class="flex items-center gap-2">
            <AppButton size="sm" variant="secondary" @click="goTo(currentIndex - 1)"><i class="bi bi-skip-backward" /></AppButton>
            <AppButton size="sm" @click="play">{{ playing ? 'หยุด' : 'เล่น' }}</AppButton>
            <AppButton size="sm" variant="secondary" @click="goTo(currentIndex + 1)"><i class="bi bi-skip-forward" /></AppButton>
            <span class="ml-auto text-caption tabular-nums text-ink-2">
              เฟรม {{ frames.length ? currentIndex + 1 : 0 }}/{{ frames.length }} · {{ fmtTime(totalMs) }}
            </span>
          </div>
          <div class="mt-2 flex flex-wrap items-center gap-2">
            <AppButton size="sm" :variant="metronomeOn ? 'primary' : 'secondary'" @click="toggleMetronome">
              <i class="bi bi-music-note-beamed" aria-hidden="true" /> เมโทรนอม
            </AppButton>
            <AppButton size="sm" variant="secondary" @click="onTap">เคาะจังหวะ</AppButton>
            <span v-if="tapBpm" class="text-caption text-ink-2">≈ {{ tapBpm }} BPM</span>
            <AppButton v-if="tapBpm" size="sm" @click="applyTapBpm">ใช้ BPM นี้</AppButton>
          </div>
          <div class="mt-2 flex flex-wrap items-center gap-2">
            <AppButton size="sm" :variant="rippleOn ? 'primary' : 'secondary'" title="ดันคลิป/คำร้องตามเมื่อยืดหรือหดเฟรม" @click="rippleOn = !rippleOn">
              <i class="bi bi-arrows-move" aria-hidden="true" /> Ripple
            </AppButton>
            <AppButton size="sm" :variant="onionOn ? 'primary' : 'secondary'" title="โชว์เงาเฟรมก่อนหน้าใต้ช่องว่าง" @click="onionOn = !onionOn">
              <i class="bi bi-layers" aria-hidden="true" /> Onion
            </AppButton>
            <AppButton size="sm" variant="secondary" :disabled="!undoStack.length" title="ย้อนกลับ (Ctrl+Z)" @click="undo">
              <i class="bi bi-arrow-counterclockwise" aria-hidden="true" />
            </AppButton>
            <AppButton size="sm" variant="secondary" :disabled="!redoStack.length" title="ทำซ้ำ (Ctrl+Shift+Z)" @click="redo">
              <i class="bi bi-arrow-clockwise" aria-hidden="true" />
            </AppButton>
          </div>
          <div class="mt-2 h-1.5 overflow-hidden rounded-full bg-canvas">
            <div class="h-full bg-brand transition-[width]" :style="{ width: `${progressPct}%` }" />
          </div>
        </div>

        <div v-if="audioUrl" class="shrink-0 border-b border-line px-3 py-2">
          <div class="mb-1 truncate text-caption text-ink-3">เสียง: {{ section?.audio_path }}</div>
          <canvas ref="waveCanvas" class="block w-full rounded bg-canvas" />
        </div>

        <div class="min-h-0 flex-1 overflow-auto p-2">
          <!-- เฟรม -->
          <div class="mb-1 flex items-center justify-between px-1">
            <span class="text-caption font-semibold text-ink-2">เฟรมสี/อุปกรณ์</span>
          </div>
          <p v-if="frames.length === 0" class="p-3 text-center text-caption text-ink-3">ยังไม่มีเฟรม — กด "เพิ่มเฟรม"</p>
          <button
            v-for="(f, i) in frames"
            :key="f.id"
            type="button"
            class="mb-1 flex w-full items-center gap-2 rounded-control border px-2 py-2 text-left"
            :class="i === currentIndex ? 'border-brand bg-brand-tint' : 'border-line hover:bg-canvas'"
            @click="goTo(i)"
          >
            <span class="w-6 shrink-0 text-center text-caption font-bold tabular-nums">{{ i + 1 }}</span>
            <span class="min-w-0 flex-1 truncate text-sm">{{ f.name || f.code || `เฟรม ${i + 1}` }}</span>
            <input
              :value="f.beats ?? section?.default_beats"
              type="number"
              min="1"
              max="128"
              class="field !w-14 !py-0.5 text-caption tabular-nums"
              title="บีตของเฟรมนี้"
              @click.stop
              @change="setBeats(f, Number(($event.target as HTMLInputElement).value))"
            />
            <button
              type="button"
              class="text-ink-3 hover:text-brand disabled:opacity-30"
              title="เลื่อนขึ้น"
              :disabled="i === 0"
              @click.stop="moveFrame(i, -1)"
            >
              <i class="bi bi-chevron-up" aria-hidden="true" />
            </button>
            <button
              type="button"
              class="text-ink-3 hover:text-brand disabled:opacity-30"
              title="เลื่อนลง"
              :disabled="i === frames.length - 1"
              @click.stop="moveFrame(i, 1)"
            >
              <i class="bi bi-chevron-down" aria-hidden="true" />
            </button>
            <button type="button" class="text-ink-3 hover:text-brand" title="ทำสำเนาเฟรม" @click.stop="cloneFrame(f)">
              <i class="bi bi-copy" aria-hidden="true" />
            </button>
            <button type="button" class="text-ink-3 hover:text-danger" @click.stop="deleteFrame(f)">
              <i class="bi bi-trash" aria-hidden="true" />
            </button>
          </button>

          <!-- Loop group — ทำซ้ำชุดเฟรม -->
          <div v-if="frames.length" class="mt-2 flex flex-wrap items-end gap-2 rounded-control border border-line p-2 text-caption">
            <label class="flex items-center gap-1">
              วนซ้ำตั้งแต่เฟรม
              <input v-model.number="loopForm.from" type="number" min="1" :max="frames.length" class="field !w-14 !py-0.5" />
            </label>
            <label class="flex items-center gap-1">
              จำนวน
              <input v-model.number="loopForm.len" type="number" min="1" class="field !w-12 !py-0.5" />
            </label>
            <label class="flex items-center gap-1">
              รอบ
              <input v-model.number="loopForm.times" type="number" min="1" class="field !w-12 !py-0.5" />
            </label>
            <AppButton size="sm" variant="secondary" @click="applyLoop">ทำซ้ำ</AppButton>
          </div>

          <!-- แถบสเกลร่วม (เฟรม) -->
          <div v-if="frames.length" class="relative mt-3 h-5 rounded bg-canvas">
            <!-- beat grid: เส้นบีต (เน้น bar) + tap markers -->
            <div
              v-for="(b, bi) in visibleBeatLines"
              :key="`b${bi}`"
              class="pointer-events-none absolute inset-y-0 w-px"
              :class="b.isBar ? 'bg-ink-3/40' : 'bg-line'"
              :style="{ left: `${pct(b.ms)}%` }"
            />
            <div
              v-for="(m, mi) in tapMarkers"
              :key="`m${mi}`"
              class="pointer-events-none absolute inset-y-0 w-0.5 bg-warn"
              :style="{ left: `${pct(m)}%` }"
              :title="`marker ${fmtTime(m)}`"
            />
            <div
              v-for="seg in frameSegments"
              :key="seg.i"
              class="absolute inset-y-0 overflow-hidden border-r border-surface text-center text-[9px] leading-5 text-ink-3"
              :style="{ left: `${pct(seg.start)}%`, width: `${pct(seg.dur)}%` }"
              :title="seg.name"
            >
              {{ seg.i + 1 }}
            </div>
          </div>

          <!-- คำร้อง / จังหวะ / คิวกลอง -->
          <div class="mt-4 flex items-center justify-between px-1">
            <span class="text-caption font-semibold text-ink-2">คำร้อง / จังหวะ / คิวกลอง</span>
            <button type="button" class="text-caption text-brand" @click="openLyricForm">
              <i class="bi bi-plus-lg" aria-hidden="true" /> เพิ่ม
            </button>
          </div>
          <div class="relative mt-1 min-h-[28px] rounded bg-canvas">
            <div
              v-for="l in lyrics"
              :key="l.id"
              class="group absolute inset-y-0 overflow-hidden rounded bg-brand-tint px-1 text-[10px] leading-7 text-brand"
              :style="{ left: `${pct(l.start_ms)}%`, width: `${Math.max(pct(l.duration_ms), 4)}%` }"
              :title="`${LYRIC_KIND_LABEL[l.kind]}: ${l.text}`"
            >
              <span class="pointer-events-none">{{ l.text }}</span>
              <button type="button" class="absolute right-0 top-0 hidden px-1 text-danger group-hover:block" @click="deleteLyric(l.id)">✕</button>
            </div>
          </div>
          <p v-if="lyrics.length === 0" class="mt-1 px-1 text-caption text-ink-3">ยังไม่มีคำร้อง/จังหวะ</p>

          <form v-if="showLyricForm" class="mt-2 grid grid-cols-2 gap-2 rounded-control border border-line p-2" @submit.prevent="addLyric">
            <input v-model="lyricForm.text" class="field col-span-2" placeholder="ข้อความ (เช่น พวกเรา / 1234 / รัวกลอง)" />
            <select v-model="lyricForm.kind" class="field">
              <option value="lyric">คำร้อง</option>
              <option value="count">จังหวะนับ</option>
              <option value="drum_cue">คิวกลอง</option>
            </select>
            <div class="flex gap-1">
              <input v-model.number="lyricForm.start" type="number" min="0" class="field !py-1" title="start ms" />
              <input v-model.number="lyricForm.duration" type="number" min="0" class="field !py-1" title="duration ms" />
            </div>
            <div class="col-span-2 flex gap-2">
              <AppButton size="sm" type="submit">เพิ่ม</AppButton>
              <AppButton size="sm" variant="secondary" @click="showLyricForm = false">ยกเลิก</AppButton>
            </div>
          </form>

          <!-- แทร็กท่าทาง -->
          <div class="mt-4 flex items-center justify-between px-1">
            <span class="text-caption font-semibold text-ink-2">แทร็กท่าทาง</span>
            <button type="button" class="text-caption text-brand" @click="addTrack">
              <i class="bi bi-plus-lg" aria-hidden="true" /> เพิ่มแทร็ก
            </button>
          </div>
          <p v-if="tracks.length === 0" class="mt-1 px-1 text-caption text-ink-3">ยังไม่มีแทร็ก — เพิ่มแทร็กเพื่อวางท่า</p>

          <div v-for="row in tracks" :key="row.track.id" class="mt-2">
            <div class="mb-1 flex items-center gap-2">
              <span class="text-caption font-semibold text-ink-1">{{ row.track.name }}</span>
              <button type="button" class="text-caption text-brand" @click="openAddClip(row.track.id)">
                <i class="bi bi-plus-lg" aria-hidden="true" /> คลิป
              </button>
              <button type="button" class="ml-auto text-caption text-ink-3 hover:text-danger" @click="deleteTrack(row.track.id)">
                ลบแทร็ก
              </button>
            </div>
            <div class="relative min-h-[30px] rounded bg-canvas">
              <div
                v-for="c in row.clips"
                :key="c.id"
                class="group absolute inset-y-0 overflow-hidden rounded bg-ok-tint px-1 text-[10px] leading-[30px] text-ok-strong"
                :style="{ left: `${pct(c.start_ms)}%`, width: `${Math.max(pct(c.duration_ms), 4)}%` }"
                :title="`${actionName(c.action_id)} · ${clipTargetLabel(c)} · ${fmtTime(c.start_ms)}+${Math.round(c.duration_ms / 1000)}s`"
              >
                <span class="pointer-events-none truncate">{{ actionName(c.action_id) }}</span>
                <button type="button" class="absolute right-0 top-0 hidden px-1 text-danger group-hover:block" @click="deleteClip(row.track.id, c.id)">✕</button>
              </div>
            </div>

            <form
              v-if="addingTrackId === row.track.id"
              class="mt-1 grid grid-cols-2 gap-2 rounded-control border border-line p-2"
              @submit.prevent="submitClip(row.track.id)"
            >
              <select v-model="clipForm.actionId" class="field col-span-2">
                <option :value="null" disabled>เลือกท่า…</option>
                <option v-for="a in actionList" :key="a.id" :value="a.id">{{ a.name }}</option>
              </select>
              <select v-model="clipForm.targetType" class="field">
                <option value="global">ทั้งแสตน</option>
                <option value="zone">โซน</option>
                <option value="individual">รายที่นั่ง</option>
              </select>
              <select v-if="clipForm.targetType === 'zone'" v-model="clipForm.zone" class="field">
                <option v-for="z in zoneNames" :key="z" :value="z">{{ z }}</option>
              </select>
              <div v-else-if="clipForm.targetType !== 'individual'" class="text-caption text-ink-3 self-center">
                {{ zoneNames.length ? 'หรือเลือกโซนได้' : 'ยังไม่มีโซนในแสตน' }}
              </div>
              <div v-if="clipForm.targetType === 'individual'" class="col-span-2">
                <div class="mb-1 flex items-center justify-between text-caption text-ink-2">
                  <span>เลือกที่นั่ง ({{ clipForm.seats.length }})</span>
                  <button type="button" class="text-ink-3 hover:text-danger" @click="clipForm.seats = []">
                    ล้าง
                  </button>
                </div>
                <div
                  class="grid max-h-40 gap-1 overflow-auto rounded-control border border-line p-1"
                  :style="{ gridTemplateColumns: `repeat(${stand?.cols ?? 1}, minmax(0, 1fr))` }"
                >
                  <button
                    v-for="seat in seatCells"
                    :key="`${seat.row}:${seat.col}`"
                    type="button"
                    class="rounded border px-0.5 py-0.5 text-[10px] leading-none"
                    :class="
                      seatSelected(seat.row, seat.col)
                        ? 'border-brand bg-brand text-white'
                        : 'border-line text-ink-2 hover:bg-canvas'
                    "
                    :title="`แถว ${seat.row + 1} หลัก ${seat.col + 1}`"
                    @click="toggleSeat(seat.row, seat.col)"
                  >
                    {{ seat.label }}
                  </button>
                </div>
              </div>
              <div class="flex gap-1">
                <input v-model.number="clipForm.start" type="number" min="0" class="field !py-1" title="start ms" />
                <input v-model.number="clipForm.duration" type="number" min="1" class="field !py-1" title="duration ms" />
              </div>
              <div class="col-span-2 flex gap-2">
                <AppButton size="sm" type="submit">วางคลิป</AppButton>
                <AppButton size="sm" variant="secondary" @click="addingTrackId = null">ยกเลิก</AppButton>
              </div>
            </form>
          </div>
        </div>
      </section>
    </div>
  </div>
</template>
