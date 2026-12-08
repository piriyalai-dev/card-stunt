<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { RouterLink, useRoute, useRouter } from 'vue-router'
import LayoutBar from '@/components/stand/LayoutBar.vue'
import LifecycleBadge from '@/components/stand/LifecycleBadge.vue'
import RehearsalSeatGrid from '@/components/stand/RehearsalSeatGrid.vue'
import StageButton from '@/components/stand/StageButton.vue'
import StagePanel from '@/components/stand/StagePanel.vue'
import { useRehearsalWorkspace } from '@/composables/stand/useRehearsalWorkspace'
import {
  LookaheadMetronome,
  type MetronomeAudioState,
} from '@/lib/stand/metronome'
import { beatToMs } from '@/lib/stand/timelineCompiler'
import { createZone, deleteZone, setBlockedSeats, updateZone } from '@/services/stand/layouts'
import {
  describe as describeMove,
  fetchPublishedRelease,
  fetchSong,
  label,
  saveEquipment,
  type DashboardZone,
  type Hand,
  type Kit,
  type PublishedReleaseSnapshot,
  type SongResponse,
} from '@/services/stand/rehearsal'
import { getErrorStatus } from '@/services/stand/reviewCache'

type StandMode = 'overview' | 'preview' | 'equipment' | 'zones'
type RehearsalSource = 'draft' | 'published'

const route = useRoute()
const router = useRouter()
const projectId = Number(route.params.projectId)
const ws = useRehearsalWorkspace(projectId)

function parseModeQuery(raw: unknown): StandMode {
  if (raw === 'preview' || raw === 'equipment' || raw === 'zones' || raw === 'overview') return raw
  return 'overview'
}

const mode = ref<StandMode>(parseModeQuery(route.query.mode))

const selected = ref<string[]>([])
const reverse = ref(false)
const inspectedSeat = ref('')

// ── Readiness metrics (4 cards) ────────────────────────────────
const totalSeatCount = computed(() => {
  const l = ws.layout.value
  return l ? l.rows * l.cols : 0
})
const blockedSeatCount = computed(() => ws.layout.value?.blocked_seats.length ?? 0)
const activeSeatCount = computed(() => Math.max(0, totalSeatCount.value - blockedSeatCount.value))

const songStats = computed(() => {
  const list = ws.dashboard.value?.songs ?? []
  const published = list.filter((s) => s.published).length
  const unpublishedChanges = list.filter((s) => s.has_unpublished_changes).length
  return { total: list.length, published, unpublishedChanges }
})

const rosterStats = computed(() => {
  const count = ws.dashboard.value?.roster.length ?? 0
  const pct = activeSeatCount.value > 0 ? Math.round((count / activeSeatCount.value) * 100) : 0
  return { count, pct }
})

const equipmentStats = computed(() => {
  const eq = ws.dashboard.value?.equipment
  const itemTypes = Object.keys(eq?.items ?? {}).length
  const equippedSeats = Object.values(eq?.seats ?? {}).filter((list) => list.length > 0).length
  return { itemTypes, equippedSeats }
})

const zonesList = computed<DashboardZone[]>(() => ws.dashboard.value?.zones ?? [])

const checklistItems = computed(() => {
  const layoutDone = Boolean(ws.layout.value && activeSeatCount.value > 0)
  const equipDone = activeSeatCount.value > 0 && equipmentStats.value.equippedSeats >= activeSeatCount.value
  const rosterDone = activeSeatCount.value > 0 && rosterStats.value.count >= activeSeatCount.value
  const songsDone = songStats.value.total > 0 && songStats.value.published === songStats.value.total && songStats.value.unpublishedChanges === 0
  return [
    {
      key: 'layout',
      title: 'กำหนดผังแสตนและโซน',
      detail: ws.layout.value
        ? `${ws.layout.value.name} (${ws.layout.value.rows}×${ws.layout.value.cols}) · ${zonesList.value.length} โซน`
        : 'ยังไม่มีผังแสตน',
      done: layoutDone,
      cta: 'ดูผัง ›',
      to: { name: 'stand-stand', params: { projectId }, query: { mode: 'zones' } },
    },
    {
      key: 'equipment',
      title: 'จัดอุปกรณ์ประจำที่นั่ง',
      detail:
        equipmentStats.value.itemTypes === 0
          ? 'ยังไม่ได้สร้างชนิดอุปกรณ์'
          : `คลัง ${equipmentStats.value.itemTypes} ชนิด · แจกแล้ว ${equipmentStats.value.equippedSeats}/${activeSeatCount.value} ที่นั่ง`,
      done: equipDone,
      cta: 'จัดการ ›',
      to: { name: 'stand-analytics', params: { projectId } },
    },
    {
      key: 'roster',
      title: 'จัดรายชื่อนักเรียนและป้าย QR',
      detail: `จัดแล้ว ${rosterStats.value.count} จาก ${activeSeatCount.value} ที่นั่งที่ใช้งาน`,
      done: rosterDone,
      cta: 'จัดที่นั่ง ›',
      to: { name: 'stand-badges', params: { projectId } },
    },
    {
      key: 'songs',
      title: 'ออกแบบและเผยแพร่เพลงเชียร์',
      detail:
        songStats.value.total === 0
          ? 'ยังไม่มีเพลงในงานนี้'
          : `${songStats.value.published} จาก ${songStats.value.total} เพลงพร้อมแสดง`,
      done: songsDone,
      cta: 'เพลงและท่า ›',
      to: { name: 'stand-songs', params: { projectId } },
    },
  ]
})

const completedChecklistCount = computed(() => checklistItems.value.filter((item) => item.done).length)

const nextStepRecommendation = computed(() => {
  if (equipmentStats.value.itemTypes === 0 || equipmentStats.value.equippedSeats < activeSeatCount.value) {
    return {
      eyebrow: 'ขั้นตอนถัดไปที่แนะนำ',
      title: 'ตั้งค่าและแจกอุปกรณ์ประจำที่นั่ง',
      detail: `แจกอุปกรณ์แล้ว ${equipmentStats.value.equippedSeats} จาก ${activeSeatCount.value} ที่นั่งที่ใช้งาน`,
      cta: 'ไปจัดการอุปกรณ์ →',
      to: { name: 'stand-analytics', params: { projectId } },
    }
  }
  if (rosterStats.value.count < activeSeatCount.value) {
    return {
      eyebrow: 'ขั้นตอนถัดไปที่แนะนำ',
      title: 'จัดรายชื่อนักเรียนลงที่นั่ง',
      detail: `จัดที่นั่งแล้ว ${rosterStats.value.count} จาก ${activeSeatCount.value} ที่นั่งที่ใช้งาน`,
      cta: 'ไปจัดรายชื่อ →',
      to: { name: 'stand-badges', params: { projectId } },
    }
  }
  if (songStats.value.total === 0) {
    return {
      eyebrow: 'ขั้นตอนถัดไปที่แนะนำ',
      title: 'เพิ่มเพลงแรกและออกแบบท่าเชียร์',
      detail: 'ผังและอุปกรณ์พร้อมแล้ว เริ่มสร้างเพลงและออกแบบท่าใน Studio ได้ทันที',
      cta: 'ไปหน้าเพลงและท่าเชียร์ →',
      to: { name: 'stand-songs', params: { projectId } },
    }
  }
  if (songStats.value.published < songStats.value.total || songStats.value.unpublishedChanges > 0) {
    return {
      eyebrow: 'ขั้นตอนถัดไปที่แนะนำ',
      title: 'ตรวจสอบและเผยแพร่เพลงสำหรับซ้อม',
      detail: `มีเพลงที่รอเผยแพร่หรืออัปเดต ${Math.max(songStats.value.total - songStats.value.published, songStats.value.unpublishedChanges)} เพลง`,
      cta: 'ไปหน้าตรวจสอบและซ้อม →',
      to: { name: 'stand-stand', params: { projectId }, query: { mode: 'preview' } },
    }
  }
  return {
    eyebrow: 'สถานะงาน',
    title: 'พร้อมตรวจสอบ ซ้อม และพิมพ์เอกสาร',
    detail: `เผยแพร่ครบทั้ง ${songStats.value.total} เพลงแล้ว สามารถซ้อมหรือพิมพ์ใบคิวได้ทันที`,
    cta: 'ไปหน้าตรวจสอบและซ้อม →',
    to: { name: 'stand-stand', params: { projectId }, query: { mode: 'preview' } },
  }
})

const latestSongSummary = computed(() => ws.dashboard.value?.songs[0] ?? null)

// ── Mode 1: Preview playback + Metronome + Seat search ─────────
const previewSongId = ref<number>(0)
const previewSource = ref<RehearsalSource>('draft')
const previewSong = ref<SongResponse | null>(null)
const previewLoading = ref(false)
const previewError = ref('')
const previewUnpublished = ref(false)
const previewCueIdx = ref(0)
const playing = ref(false)
const metronomeEnabled = ref(false)
const metronomeAudioState = ref<MetronomeAudioState>('running')
const seatSearch = ref('')

let playTimer: ReturnType<typeof setTimeout> | null = null
let metronome: LookaheadMetronome | null = null

const currentCue = computed(() => previewSong.value?.sheet.cues[previewCueIdx.value] ?? null)
const nextCue = computed(() => previewSong.value?.sheet.cues[previewCueIdx.value + 1] ?? null)
const currentFrameColors = computed<Record<string, string>>(
  () => previewSong.value?.frames[previewCueIdx.value] ?? {},
)

function stopPlayback() {
  playing.value = false
  if (playTimer !== null) {
    clearTimeout(playTimer)
    playTimer = null
  }
  if (metronome) {
    metronome.stop()
  }
}

function scheduleNextCue() {
  if (!playing.value || !previewSong.value) return
  const cues = previewSong.value.sheet.cues
  const cue = cues[previewCueIdx.value]
  if (!cue) {
    stopPlayback()
    return
  }
  const bpm = previewSong.value.sheet.bpm || 120
  const durationMs = Math.max(200, beatToMs(cue.beats || 4, bpm))
  playTimer = setTimeout(() => {
    if (!playing.value || !previewSong.value) return
    if (previewCueIdx.value + 1 < previewSong.value.sheet.cues.length) {
      previewCueIdx.value += 1
      scheduleNextCue()
    } else {
      stopPlayback()
    }
  }, durationMs)
}

async function togglePlayback() {
  if (playing.value) {
    stopPlayback()
    return
  }
  if (!previewSong.value || !previewSong.value.sheet.cues.length) return
  if (previewCueIdx.value >= previewSong.value.sheet.cues.length - 1) {
    previewCueIdx.value = 0
  }
  playing.value = true
  if (metronomeEnabled.value) {
    if (!metronome) {
      metronome = new LookaheadMetronome({
        bpm: previewSong.value.sheet.bpm || 120,
        meter: previewSong.value.sheet.meter || '4/4',
        onAudioStateChange: (s) => {
          metronomeAudioState.value = s
        },
      })
    } else {
      metronome.setTempo(previewSong.value.sheet.bpm || 120, previewSong.value.sheet.meter || '4/4')
    }
    metronomeAudioState.value = await metronome.start(0)
  }
  scheduleNextCue()
}

async function unlockMetronomeAudio() {
  if (!metronome) return
  const ok = await metronome.unlockAudio()
  if (ok) metronomeAudioState.value = 'running'
}

function stepCue(delta: number) {
  const total = previewSong.value?.sheet.cues.length ?? 0
  if (!total) return
  stopPlayback()
  previewCueIdx.value = Math.max(0, Math.min(total - 1, previewCueIdx.value + delta))
}

async function loadPreviewSong(songId: number, sourceOverride?: RehearsalSource) {
  stopPlayback()
  previewSongId.value = songId
  if (sourceOverride) previewSource.value = sourceOverride
  previewCueIdx.value = 0
  previewError.value = ''
  previewUnpublished.value = false
  if (!songId || !ws.layout.value) {
    previewSong.value = null
    return
  }
  previewLoading.value = true
  try {
    if (previewSource.value === 'published') {
      const snap: PublishedReleaseSnapshot = await fetchPublishedRelease(ws.layout.value.id, songId)
      previewSong.value = {
        id: songId,
        version: 0,
        issues: [],
        frames: snap.frames,
        sheet: snap.sheet,
      }
    } else {
      previewSong.value = await fetchSong(ws.layout.value.id, songId)
    }
  } catch (err) {
    previewSong.value = null
    if (previewSource.value === 'published' && getErrorStatus(err) === 404) {
      previewUnpublished.value = true
    } else {
      previewError.value = err instanceof Error ? err.message : 'ไม่สามารถโหลดข้อมูลเพลงได้'
    }
  } finally {
    previewLoading.value = false
  }
}

function setPreviewSource(next: RehearsalSource) {
  if (previewSource.value === next) return
  previewSource.value = next
  if (previewSongId.value) {
    void loadPreviewSong(previewSongId.value, next)
  }
}

const focusSeatKey = computed(() => {
  const q = seatSearch.value.trim().toLowerCase()
  const l = ws.layout.value
  if (!q || !l) return ''
  // Match roster by nickname / fullname / student_code
  for (const r of ws.dashboard.value?.roster ?? []) {
    const key = `${r.row_index},${r.col_index}`
    const lbl = label(l, key).toLowerCase()
    if (
      r.fullname.toLowerCase().includes(q) ||
      (r.nickname && r.nickname.toLowerCase().includes(q)) ||
      (r.student_code && r.student_code.toLowerCase().includes(q)) ||
      lbl === q
    ) {
      return key
    }
  }
  // Match seat label directly (e.g. A1) or row,col
  for (let r = 0; r < l.rows; r += 1) {
    for (let c = 0; c < l.cols; c += 1) {
      const key = `${r},${c}`
      if (key === q || label(l, key).toLowerCase() === q) return key
    }
  }
  return ''
})

// ── Mode 2: Equipment paint ────────────────────────────────────
const activeHand = ref<Hand>('ซ้าย')
const activeItem = ref('')
const hands: Hand[] = ['ซ้าย', 'ขวา', 'สองมือ']
const itemNames = computed(() => Object.keys(ws.dashboard.value?.equipment.items ?? {}))

async function handleDistribute(remove: boolean) {
  if (!ws.canEditRehearsal.value) throw new Error('ไม่มีสิทธิ์แก้ไขอปุกรณ์ในสถานะงานนี้')
  if (!selected.value.length) throw new Error('กรุณาเลือกที่นั่งบนผังก่อน')
  if (!activeItem.value) throw new Error('กรุณาเลือกอุปกรณ์ที่ต้องการแจกหรือถอน')
  if (!ws.layout.value || !ws.dashboard.value) return
  const next: Kit = JSON.parse(JSON.stringify(ws.dashboard.value.equipment))
  for (const key of selected.value) {
    const list = (next.seats[key] ?? []).filter(
      (h) => h.item !== activeItem.value || h.hand !== activeHand.value,
    )
    if (!remove) list.push({ item: activeItem.value, hand: activeHand.value })
    if (list.length) next.seats[key] = list
    else delete next.seats[key]
  }
  const eqVersion = ws.dashboard.value.equipment_version ?? ws.dashboard.value.version
  await saveEquipment(ws.layout.value.id, eqVersion, next)
  await ws.refreshDashboard()
  ws.statusMsg.value = remove
    ? `ถอน "${activeItem.value}" (มือ${activeHand.value}) จาก ${selected.value.length} ที่นั่งแล้ว`
    : `แจก "${activeItem.value}" (มือ${activeHand.value}) ให้ ${selected.value.length} ที่นั่งแล้ว`
}

// ── Mode 3: Zones & Blocked seats ──────────────────────────────
const editingZoneId = ref<number | null>(null)
const zoneName = ref('')
const zoneColor = ref('#2563eb')

function startEditZone(z: DashboardZone) {
  editingZoneId.value = z.id
  zoneName.value = z.name
  zoneColor.value = z.color_hex || '#2563eb'
  selected.value = z.cells.map((c) => `${c.row},${c.col}`)
}

function resetZoneForm() {
  editingZoneId.value = null
  zoneName.value = ''
  zoneColor.value = '#2563eb'
}

async function handleSaveZone() {
  if (!ws.canManageDesign.value) throw new Error('เฉพาะหัวหน้าหรือนักออกแบบที่จัดการโซนได้')
  const name = zoneName.value.trim()
  if (!name) throw new Error('กรุณาใส่ชื่อโซน')
  if (!ws.layout.value) return
  const blockedSet = new Set(ws.layout.value.blocked_seats.map((b) => `${b.row},${b.col}`))
  const cells = selected.value
    .filter((k) => !blockedSet.has(k))
    .map((k) => {
      const [r, c] = k.split(',').map(Number)
      return { row: r!, col: c! }
    })
  if (editingZoneId.value !== null) {
    await updateZone(editingZoneId.value, { name, cells, color_hex: zoneColor.value })
    ws.statusMsg.value = `อัปเดตโซน "${name}" (${cells.length} ที่นั่ง) แล้ว`
  } else {
    await createZone(ws.layout.value.id, { name, cells, color_hex: zoneColor.value })
    ws.statusMsg.value = `สร้างโซน "${name}" (${cells.length} ที่นั่ง) แล้ว`
  }
  resetZoneForm()
  await ws.refreshDashboard()
}

async function handleDeleteZone(z: DashboardZone) {
  if (!ws.canManageDesign.value) throw new Error('เฉพาะหัวหน้าหรือนักออกแบบที่ลบโซนได้')
  await deleteZone(z.id)
  if (editingZoneId.value === z.id) resetZoneForm()
  await ws.refreshDashboard()
  ws.statusMsg.value = `ลบโซน "${z.name}" แล้ว`
}

async function handleBlockedSeats(block: boolean) {
  if (!ws.canManageDesign.value) throw new Error('เฉพาะหัวหน้าหรือนักออกแบบที่ตั้งที่นั่งปิดกั้นได้')
  if (!ws.layout.value) return
  if (!selected.value.length) throw new Error('กรุณาเลือกที่นั่งบนผังก่อน')
  const nextSet = new Set(ws.layout.value.blocked_seats.map((b) => `${b.row},${b.col}`))
  for (const key of selected.value) {
    if (block) nextSet.add(key)
    else nextSet.delete(key)
  }
  const nextSeats = Array.from(nextSet).map((k) => {
    const [r, c] = k.split(',').map(Number)
    return { row: r!, col: c! }
  })
  const updated = await setBlockedSeats(ws.layout.value.id, nextSeats)
  ws.replaceLayout(updated)
  await ws.refreshDashboard()
  selected.value = []
  ws.statusMsg.value = block ? 'ปิดกั้นที่นั่งที่เลือกแล้ว' : 'ปลดบล็อกที่นั่งที่เลือกแล้ว'
}

// ── Shared grid overlays & inspector ───────────────────────────
const gridColors = computed<Record<string, string>>(() => {
  if (mode.value === 'preview') return currentFrameColors.value
  if (mode.value === 'zones') {
    const out: Record<string, string> = {}
    for (const z of zonesList.value) {
      if (!z.color_hex) continue
      for (const cell of z.cells) {
        out[`${cell.row},${cell.col}`] = z.color_hex
      }
    }
    return out
  }
  return {}
})

const seatBadges = computed<Record<string, string>>(() => {
  const out: Record<string, string> = {}
  if (mode.value === 'equipment') {
    const seats = ws.dashboard.value?.equipment.seats ?? {}
    for (const [k, holdings] of Object.entries(seats)) {
      if (holdings.length) out[k] = `${holdings.length} ชิ้น`
    }
    return out
  }
  if (mode.value === 'preview') {
    for (const r of ws.dashboard.value?.roster ?? []) {
      out[`${r.row_index},${r.col_index}`] = r.nickname || r.fullname.split(' ')[0] || ''
    }
    return out
  }
  if (mode.value === 'zones') {
    for (const z of zonesList.value) {
      for (const cell of z.cells) {
        out[`${cell.row},${cell.col}`] = z.name
      }
    }
  }
  return out
})

const inspectedKey = computed(() => focusSeatKey.value || inspectedSeat.value || selected.value[0] || '')

const inspectedDetails = computed(() => {
  const key = inspectedKey.value
  if (!key || !ws.dashboard.value) return null
  const holdings = ws.dashboard.value.equipment.seats[key] ?? []
  const rosterMatch = ws.dashboard.value.roster.find((r) => `${r.row_index},${r.col_index}` === key)
  const cueMoves = currentCue.value?.moves[key] ?? []
  return {
    key,
    student: rosterMatch
      ? rosterMatch.nickname
        ? `${rosterMatch.nickname} (${rosterMatch.fullname})`
        : rosterMatch.fullname
      : null,
    holdings,
    cueMoves,
  }
})

// ── Lifecycle & reactive watchers ──────────────────────────────
watch(
  () => route.query.mode,
  (raw) => {
    const next = parseModeQuery(raw)
    if (mode.value !== next) mode.value = next
  },
)

watch(mode, (nextMode) => {
  stopPlayback()
  selected.value = []
  if (nextMode !== 'preview') seatSearch.value = ''
  const targetQuery = nextMode === 'overview' ? undefined : nextMode
  const currentQuery = typeof route.query.mode === 'string' ? route.query.mode : undefined
  if (currentQuery !== targetQuery) {
    const nextQuery = { ...route.query }
    if (targetQuery) nextQuery.mode = targetQuery
    else delete nextQuery.mode
    void router.replace({ query: nextQuery })
  }
})

watch(
  () => ws.dashboard.value?.songs,
  (songs) => {
    if (!songs || songs.length === 0) {
      previewSongId.value = 0
      previewSong.value = null
      return
    }
    if (!songs.some((s) => s.id === previewSongId.value)) {
      void loadPreviewSong(songs[0]!.id)
    }
  },
  { immediate: true },
)

watch(
  itemNames,
  (names) => {
    if (!activeItem.value && names.length > 0) {
      activeItem.value = names[0]!
    } else if (activeItem.value && !names.includes(activeItem.value)) {
      activeItem.value = names[0] ?? ''
    }
  },
  { immediate: true },
)

watch(metronomeEnabled, (enabled) => {
  if (!enabled && metronome) {
    metronome.stop()
  }
})

onMounted(() => {
  const preferredLayout = Number(route.query.layout) || 0
  void ws.runAction(() => ws.ensureLoaded(false, preferredLayout))
})

onBeforeUnmount(() => {
  stopPlayback()
  if (metronome) {
    metronome.dispose()
    metronome = null
  }
})
</script>

<template>
  <div class="sv-page">
    <LayoutBar
      :layouts="ws.layouts.value"
      :layout-id="ws.layoutId.value"
      :busy="ws.busy.value"
      :status-msg="ws.statusMsg.value"
      :error-msg="ws.errorMsg.value"
      :can-create-layout="ws.canManageDesign.value"
      @select-layout="
        (id) => {
          stopPlayback()
          void ws.runAction(() => ws.selectLayout(id))
        }
      "
      @create-layout="(p) => ws.runAction(() => ws.addLayout(p).then(() => {}))"
    />

    <template v-if="ws.layout.value && ws.dashboard.value">
      <!-- Overview Mode: Actionable Dashboard & Preparation Checklist -->
      <template v-if="mode === 'overview'">
        <header class="sv-page-head">
          <div>
            <p class="sv-breadcrumb">งานของฉัน / {{ ws.project.value?.name || 'งานแสตน' }}</p>
            <h1 class="st-title">ภาพรวมงาน</h1>
            <p class="st-subtitle">สรุปความพร้อมและขั้นตอนถัดไปสำหรับการเตรียมแสตนเชียร์</p>
          </div>
          <div class="sv-head-actions">
            <LifecycleBadge v-if="ws.project.value" :lifecycle="ws.project.value.lifecycle" />
            <RouterLink
              :to="{ name: 'stand-settings', params: { projectId } }"
              class="st-btn st-btn--outline st-btn--sm"
            >
              ตั้งค่างาน
            </RouterLink>
          </div>
        </header>

        <!-- Recommended Next Step Banner -->
        <section class="sv-next-banner" aria-label="ขั้นตอนถัดไปที่แนะนำ">
          <div>
            <p class="sv-next-eyebrow">{{ nextStepRecommendation.eyebrow }}</p>
            <h2 class="sv-next-title">{{ nextStepRecommendation.title }}</h2>
            <p class="sv-next-detail">{{ nextStepRecommendation.detail }}</p>
          </div>
          <RouterLink :to="nextStepRecommendation.to" class="st-btn st-btn--solid">
            {{ nextStepRecommendation.cta }}
          </RouterLink>
        </section>

        <!-- 4 Readiness Metric Cards -->
        <section class="sv-cards" aria-label="สรุปความพร้อมโชว์">
          <div class="sv-card">
            <div class="sv-card-label">ผังแสตนที่ใช้งาน</div>
            <div class="sv-card-value">
              {{ activeSeatCount }}
              <span class="sv-card-sub">ที่นั่ง</span>
            </div>
            <div class="sv-card-meta">
              {{ ws.layout.value.rows }} แถว × {{ ws.layout.value.cols }} หลัก
              <template v-if="blockedSeatCount > 0"> · ปิดกั้น {{ blockedSeatCount }} ที่นั่ง</template>
            </div>
          </div>

          <div class="sv-card">
            <div class="sv-card-label">นักเรียนที่จัดที่นั่งแล้ว</div>
            <div class="sv-card-value">
              {{ rosterStats.count }} <span class="sv-card-sub">/ {{ activeSeatCount }} ที่นั่ง</span>
            </div>
            <div class="sv-card-meta">
              <span v-if="rosterStats.count === 0">ยังไม่ได้จัดรายชื่อ</span>
              <span v-else>{{ rosterStats.pct }}% ของที่นั่งใช้งาน</span>
            </div>
          </div>

          <div class="sv-card">
            <div class="sv-card-label">จัดอุปกรณ์ประจำที่นั่ง</div>
            <div class="sv-card-value">
              {{ equipmentStats.equippedSeats }}
              <span class="sv-card-sub">/ {{ activeSeatCount }} ที่นั่ง</span>
            </div>
            <div class="sv-card-meta">
              <span v-if="equipmentStats.equippedSeats >= activeSeatCount && activeSeatCount > 0" class="sv-ok-text">
                ✓ แจกครบทุกที่นั่ง ({{ equipmentStats.itemTypes }} ชนิด)
              </span>
              <span v-else>คลังมี {{ equipmentStats.itemTypes }} ชนิดอุปกรณ์</span>
            </div>
          </div>

          <div class="sv-card">
            <div class="sv-card-label">เพลงพร้อมแสดง</div>
            <div class="sv-card-value">
              {{ songStats.published }} <span class="sv-card-sub">/ {{ songStats.total }} เพลง</span>
            </div>
            <div class="sv-card-meta">
              <span v-if="songStats.unpublishedChanges > 0" class="sv-warn-pill">
                {{ songStats.unpublishedChanges }} เพลงมีร่างใหม่
              </span>
              <span v-else-if="songStats.total === 0">ยังไม่มีเพลง</span>
              <span v-else>เผยแพร่ครบตามร่างล่าสุด</span>
            </div>
          </div>
        </section>

        <!-- 2-Column Checklist + Latest Song Card -->
        <div class="sv-overview-cols">
          <StagePanel title="รายการเตรียมความพร้อม">
            <template #actions>
              <span class="sv-card-meta">
                เสร็จแล้ว {{ completedChecklistCount }} จาก {{ checklistItems.length }} รายการ
              </span>
            </template>
            <div class="sv-checklist">
              <div v-for="item in checklistItems" :key="item.key" class="sv-task-row">
                <span class="sv-check-circle" :class="{ 'sv-check-circle--done': item.done }">
                  {{ item.done ? '✓' : '' }}
                </span>
                <div class="sv-task-body">
                  <strong>{{ item.title }}</strong>
                  <p class="sv-card-meta">{{ item.detail }}</p>
                </div>
                <RouterLink :to="item.to" class="st-btn st-btn--ghost st-btn--sm">
                  {{ item.cta }}
                </RouterLink>
              </div>
            </div>
          </StagePanel>

          <StagePanel title="เพลงและการแสดงล่าสุด">
            <template #actions>
              <RouterLink
                :to="{ name: 'stand-songs', params: { projectId } }"
                class="st-btn st-btn--ghost st-btn--sm"
              >
                ดูเพลงทั้งหมด →
              </RouterLink>
            </template>

            <div v-if="latestSongSummary" class="sv-latest-song">
              <div class="sv-latest-head">
                <div>
                  <strong class="sv-latest-name">
                    {{ latestSongSummary.show_code ? `[${latestSongSummary.show_code}] ` : '' }}{{ latestSongSummary.title }}
                  </strong>
                  <p class="sv-card-meta">
                    {{ latestSongSummary.bpm ?? 120 }} BPM · {{ latestSongSummary.meter ?? '4/4' }} ·
                    {{ latestSongSummary.published ? (latestSongSummary.has_unpublished_changes ? 'มีร่างใหม่รอเผยแพร่' : 'เผยแพร่แล้ว') : 'ฉบับร่าง' }}
                  </p>
                </div>
              </div>
              <div class="sv-latest-actions">
                <RouterLink
                  :to="{ name: 'stand-studio', params: { projectId, songId: latestSongSummary.id }, query: { layout: String(ws.layout.value.id) } }"
                  class="st-btn st-btn--solid st-btn--sm"
                >
                  ออกแบบต่อ →
                </RouterLink>
                <RouterLink
                  :to="{ name: 'stand-stand', params: { projectId }, query: { mode: 'preview' } }"
                  class="st-btn st-btn--outline st-btn--sm"
                >
                  ตรวจสอบและซ้อม
                </RouterLink>
                <RouterLink
                  v-if="ws.canRunLive.value"
                  :to="{
                    name: 'stand-live',
                    params: { projectId },
                    query: ws.layoutId.value ? { layoutId: String(ws.layoutId.value) } : undefined,
                  }"
                  class="st-btn st-btn--outline st-btn--sm"
                >
                  <i class="bi bi-broadcast" aria-hidden="true" /> คุมซ้อมสด
                </RouterLink>
              </div>
            </div>

            <div v-else class="sv-empty-box">
              ยังไม่มีเพลงในผังนี้ — เริ่มสร้างเพลงแรกเพื่อออกแบบท่าเชียร์
              <div style="margin-top: 10px">
                <RouterLink
                  :to="{ name: 'stand-songs', params: { projectId } }"
                  class="st-btn st-btn--solid st-btn--sm"
                >
                  + เพิ่มเพลงแรก
                </RouterLink>
              </div>
            </div>
          </StagePanel>
        </div>

        <StagePanel
          title="ผังแสตนและอุปกรณ์"
          meta="ดูตำแหน่งที่นั่ง โซน และที่นั่งปิดกั้นได้ในพื้นที่เฉพาะโดยไม่รบกวนหน้าภาพรวม"
        >
          <template #actions>
            <RouterLink
              :to="{ name: 'stand-stand', params: { projectId }, query: { mode: 'zones' } }"
              class="st-btn st-btn--outline st-btn--sm"
            >
              ดูผังแสตน →
            </RouterLink>
          </template>
          <p class="sv-card-meta">
            {{ ws.layout.value.name }} ({{ ws.layout.value.rows }}×{{ ws.layout.value.cols }}) ·
            {{ activeSeatCount }} ที่นั่งใช้งาน · {{ zonesList.length }} โซน
          </p>
        </StagePanel>
      </template>

      <!-- Separated Operational Workspace (Preview / Equipment / Zones) -->
      <template v-else>
        <header class="sv-page-head">
          <div>
            <p class="sv-breadcrumb">
              <RouterLink :to="{ name: 'stand-stand', params: { projectId } }">ภาพรวมงาน</RouterLink>
              /
              {{ mode === 'preview' ? 'ตรวจสอบและซ้อม' : mode === 'equipment' ? 'จัดอุปกรณ์ประจำที่นั่ง' : 'ผังแสตน' }}
            </p>
            <h1 class="st-title">
              {{ mode === 'preview' ? 'ตรวจสอบและซ้อม' : mode === 'equipment' ? 'จัดอุปกรณ์ประจำที่นั่ง' : 'ผังแสตนและโซน' }}
            </h1>
          </div>
          <div class="sv-head-actions">
            <RouterLink
              v-if="mode === 'preview' && previewSongId"
              :to="{ name: 'stand-studio', params: { projectId, songId: previewSongId }, query: { layout: String(ws.layout.value.id) } }"
              class="st-btn st-btn--outline st-btn--sm"
            >
              แก้ไขใน Studio →
            </RouterLink>
            <RouterLink
              v-else-if="mode === 'equipment'"
              :to="{ name: 'stand-analytics', params: { projectId } }"
              class="st-btn st-btn--outline st-btn--sm"
            >
              จัดการชนิดอุปกรณ์ &amp; ใบจัดของ →
            </RouterLink>
          </div>
        </header>

      <!-- Mode 1: Rehearsal Preview -->
      <StagePanel
        v-if="mode === 'preview'"
        title="ตรวจสอบและซ้อมตามจังหวะ"
        meta="เลือกแหล่งข้อมูลและเพลง กดเล่นเพื่อดูสีอุปกรณ์บนผังตามจังหวะจริง หรือค้นหาที่นั่งเฉพาะคน"
      >
        <template #actions>
          <div class="sv-source-switch" role="group" aria-label="แหล่งข้อมูลซ้อม">
            <button
              type="button"
              class="sv-source-btn"
              :class="{ 'sv-source-btn--on': previewSource === 'published' }"
              @click="setPreviewSource('published')"
            >
              ฉบับเผยแพร่ (ทางการ)
            </button>
            <button
              type="button"
              class="sv-source-btn"
              :class="{ 'sv-source-btn--on': previewSource === 'draft' }"
              @click="setPreviewSource('draft')"
            >
              ฉบับร่าง (ตรวจสอบ)
            </button>
          </div>
        </template>

        <div v-if="!ws.dashboard.value.songs.length" class="sv-empty-box">
          ยังไม่มีเพลงในผังนี้ — สร้างเพลงได้ที่หน้า
          <RouterLink :to="{ name: 'stand-songs', params: { projectId } }">เพลงและท่าเชียร์</RouterLink>
        </div>

        <template v-else>
          <div class="sv-controls">
            <label class="sv-field">
              <span>เลือกเพลง</span>
              <select
                :value="previewSongId"
                @change="loadPreviewSong(Number(($event.target as HTMLSelectElement).value))"
              >
                <option v-for="s in ws.dashboard.value.songs" :key="s.id" :value="s.id">
                  {{ s.show_code ? `[${s.show_code}] ` : '' }}{{ s.title }}
                </option>
              </select>
            </label>

            <div class="sv-transport">
              <StageButton
                variant="outline"
                size="sm"
                :disabled="!previewSong?.sheet.cues.length || previewCueIdx === 0"
                @click="stepCue(-1)"
              >
                ⏮
              </StageButton>
              <StageButton
                size="sm"
                :disabled="!previewSong?.sheet.cues.length"
                @click="togglePlayback"
              >
                {{ playing ? '⏸ หยุด' : '▶ เล่น' }}
              </StageButton>
              <StageButton
                variant="outline"
                size="sm"
                :disabled="
                  !previewSong?.sheet.cues.length ||
                  previewCueIdx >= (previewSong?.sheet.cues.length ?? 1) - 1
                "
                @click="stepCue(1)"
              >
                ⏭
              </StageButton>
            </div>

            <label class="sv-check">
              <input v-model="metronomeEnabled" type="checkbox" />
              <span>เสียงเมโทรนอม</span>
            </label>

            <StageButton
              v-if="metronomeEnabled && metronomeAudioState === 'suspended'"
              variant="outline"
              size="sm"
              @click="unlockMetronomeAudio"
            >
              🔇 แตะเพื่อเปิดเสียงเคาะจังหวะ
            </StageButton>

            <label class="sv-field sv-search">
              <span>ค้นหาที่นั่ง / ชื่อ</span>
              <div class="sv-search-row">
                <input
                  v-model="seatSearch"
                  type="text"
                  placeholder="เช่น A1, ชื่อเล่น, รหัส"
                />
                <button
                  v-if="seatSearch"
                  type="button"
                  class="st-btn st-btn--ghost st-btn--sm"
                  @click="seatSearch = ''"
                >
                  ล้าง
                </button>
              </div>
            </label>
          </div>

          <div v-if="previewLoading" class="sv-meta-bar">กำลังโหลดคิวเพลง…</div>
          <div v-else-if="previewUnpublished" class="sv-empty-box" style="margin-top: 10px">
            เพลงนี้ยังไม่มีฉบับเผยแพร่ — สลับไปดู
            <button type="button" class="st-btn st-btn--outline st-btn--sm" @click="setPreviewSource('draft')">
              ฉบับร่าง (ตรวจสอบ)
            </button>
            หรือเผยแพร่จาก Studio ก่อน
          </div>
          <div v-else-if="previewError" class="st-error" style="margin-top: 10px">{{ previewError }}</div>
          <div v-else-if="previewSong && !previewSong.sheet.cues.length" class="sv-empty-box" style="margin-top: 10px">
            เพลงนี้ยังไม่มีคิว
          </div>
          <div v-else-if="previewSong && currentCue" class="sv-cue-cards">
            <div class="sv-cue-box sv-cue-box--now">
              <small>ท่าปัจจุบัน · คิว {{ previewCueIdx + 1 }} / {{ previewSong.sheet.cues.length }}</small>
              <strong>{{ currentCue.signal }}</strong>
              <span class="sv-mono sv-card-meta">
                {{ previewSong.sheet.bpm }} BPM · {{ previewSong.sheet.meter }} · {{ currentCue.beats }} จังหวะ
              </span>
            </div>
            <div class="sv-cue-box">
              <small>ท่าถัดไป</small>
              <strong>{{ nextCue ? nextCue.signal : 'จบเพลง' }}</strong>
              <span class="sv-mono sv-card-meta">
                {{ nextCue ? `${nextCue.beats} จังหวะ` : 'ครบทุกคิวแล้ว' }}
              </span>
            </div>
          </div>
        </template>
      </StagePanel>

      <!-- Mode 2: Equipment Paint -->
      <StagePanel
        v-else-if="mode === 'equipment'"
        title="จัดอุปกรณ์ประจำที่นั่ง"
        meta="เลือกมือและอุปกรณ์ แล้วคลิก/ลากคลุมที่นั่งบนผังด้านล่าง"
      >
        <div v-if="!ws.canEditRehearsal.value" class="sv-readonly-note">
          สถานะงานปัจจุบันไม่อนุญาตให้แก้ไขอุปกรณ์ (สิทธิ์อ่านอย่างเดียว)
        </div>

        <div v-if="!itemNames.length" class="sv-empty-box">
          ยังไม่มีชนิดอุปกรณ์ในผังนี้ — เพิ่มชนิดอุปกรณ์ได้ที่แท็บ
          <RouterLink :to="{ name: 'stand-analytics', params: { projectId } }">
            คลังอุปกรณ์ &amp; จัดของ
          </RouterLink>
        </div>

        <div v-else class="sv-controls">
          <label class="sv-field">
            <span>มือของเด็ก</span>
            <select v-model="activeHand" :disabled="!ws.canEditRehearsal.value">
              <option v-for="h in hands" :key="h" :value="h">มือ{{ h }}</option>
            </select>
          </label>
          <label class="sv-field">
            <span>อุปกรณ์</span>
            <select v-model="activeItem" :disabled="!ws.canEditRehearsal.value">
              <option value="">-- เลือกอุปกรณ์ --</option>
              <option v-for="n in itemNames" :key="n" :value="n">{{ n }}</option>
            </select>
          </label>
          <StageButton
            :disabled="!ws.canEditRehearsal.value || ws.busy.value || !selected.length || !activeItem"
            @click="ws.runAction(() => handleDistribute(false))"
          >
            แจกให้ที่เลือก ({{ selected.length }})
          </StageButton>
          <StageButton
            variant="outline"
            :disabled="!ws.canEditRehearsal.value || ws.busy.value || !selected.length || !activeItem"
            @click="ws.runAction(() => handleDistribute(true))"
          >
            ถอนจากที่เลือก
          </StageButton>
          <RouterLink
            :to="{ name: 'stand-analytics', params: { projectId } }"
            class="st-btn st-btn--ghost st-btn--sm"
          >
            จัดการคลังชนิดอุปกรณ์ →
          </RouterLink>
        </div>
      </StagePanel>

      <!-- Mode 3: Zones & Blocked Seats -->
      <StagePanel
        v-else
        title="ผังแสตน โซน & ที่นั่งปิดกั้น"
        meta="เลือกที่นั่งบนผังเพื่อบันทึกเป็นโซน หรือสลับปิดกั้น/ปลดบล็อกที่นั่ง"
      >
        <div v-if="!ws.canManageDesign.value" class="sv-readonly-note">
          เฉพาะหัวหน้าหรือนักออกแบบที่แก้ไขโซนและที่นั่งปิดกั้นได้ในสถานะงานนี้
        </div>

        <div class="sv-controls">
          <label class="sv-field">
            <span>ชื่อโซน</span>
            <input
              v-model="zoneName"
              type="text"
              placeholder="เช่น โซนหน้า, ปีกซ้าย"
              :disabled="!ws.canManageDesign.value"
            />
          </label>
          <label class="sv-field">
            <span>สีโซน</span>
            <input
              v-model="zoneColor"
              type="color"
              class="sv-color"
              :disabled="!ws.canManageDesign.value"
            />
          </label>
          <StageButton
            :disabled="!ws.canManageDesign.value || ws.busy.value || !zoneName.trim()"
            @click="ws.runAction(handleSaveZone)"
          >
            {{ editingZoneId !== null ? 'บันทึกการแก้โซน' : `สร้างโซน (${selected.length})` }}
          </StageButton>
          <StageButton
            v-if="editingZoneId !== null"
            variant="ghost"
            size="sm"
            @click="resetZoneForm"
          >
            ยกเลิกแก้
          </StageButton>

          <div class="sv-divider-v" aria-hidden="true" />

          <StageButton
            variant="outline"
            :disabled="!ws.canManageDesign.value || ws.busy.value || !selected.length"
            @click="ws.runAction(() => handleBlockedSeats(true))"
          >
            ปิดกั้นที่นั่งที่เลือก ({{ selected.length }})
          </StageButton>
          <StageButton
            variant="outline"
            :disabled="!ws.canManageDesign.value || ws.busy.value || !selected.length"
            @click="ws.runAction(() => handleBlockedSeats(false))"
          >
            ปลดบล็อกที่นั่งที่เลือก
          </StageButton>
        </div>

        <div v-if="zonesList.length" class="sv-chips">
          <div
            v-for="z in zonesList"
            :key="z.id"
            class="sv-chip"
            :class="{ 'sv-chip--active': editingZoneId === z.id }"
            @click="startEditZone(z)"
          >
            <span
              class="sv-swatch"
              :style="{ backgroundColor: z.color_hex || 'var(--st-accent)' }"
            />
            <strong>{{ z.name }}</strong>
            <span class="sv-chip-kind">{{ z.cells.length }} ที่นั่ง</span>
            <button
              v-if="ws.canManageDesign.value"
              type="button"
              class="sv-chip-del"
              :aria-label="`ลบโซน ${z.name}`"
              @click.stop="ws.runAction(() => handleDeleteZone(z))"
            >
              ×
            </button>
          </div>
        </div>
        <p v-else class="sv-empty">ยังไม่มีโซนในผังนี้</p>
      </StagePanel>

      <!-- Main Shared Seat Grid -->
      <StagePanel title="ผังที่นั่งแสตนเชียร์">
        <RehearsalSeatGrid
          v-model="selected"
          v-model:reverse="reverse"
          :layout="ws.layout.value"
          :mode="mode === 'preview' ? 'single' : 'multi'"
          :colors="gridColors"
          :badges="seatBadges"
          :zones="zonesList"
          :allow-blocked-select="mode === 'zones'"
          :focus-seat="mode === 'preview' ? focusSeatKey : ''"
          @seat-click="(k) => (inspectedSeat = k)"
        />

        <div v-if="inspectedDetails" class="sv-inspector">
          <span class="sv-insp-title">
            ที่นั่ง {{ label(ws.layout.value, inspectedDetails.key) }}
          </span>
          <span v-if="inspectedDetails.student" class="sv-insp-badge">
            {{ inspectedDetails.student }}
          </span>
          <template v-if="inspectedDetails.holdings.length">
            <span
              v-for="(h, i) in inspectedDetails.holdings"
              :key="`h-${i}`"
              class="sv-insp-badge"
            >
              มือ{{ h.hand }} · {{ h.item }}
            </span>
          </template>
          <span v-else class="sv-empty-inline">มือเปล่า</span>
          <template v-if="mode === 'preview' && inspectedDetails.cueMoves.length">
            <span
              v-for="(m, i) in inspectedDetails.cueMoves"
              :key="`m-${i}`"
              class="sv-insp-move"
            >
              {{ describeMove(m) }}
            </span>
          </template>
        </div>
      </StagePanel>
      </template>
    </template>
  </div>
</template>

<style scoped>
.sv-page {
  display: grid;
  gap: 14px;
}
.sv-page-head {
  display: flex;
  flex-wrap: wrap;
  align-items: flex-start;
  justify-content: space-between;
  gap: 12px;
}
.sv-breadcrumb {
  font-size: 12px;
  color: var(--st-text-3);
  margin-bottom: 2px;
}
.sv-head-actions {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 8px;
}
.sv-next-banner {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  padding: 16px;
  border: 1px solid var(--st-line);
  border-radius: var(--st-r-panel);
  background: var(--st-panel);
}
.sv-next-eyebrow {
  font-size: 12px;
  font-weight: 600;
  color: var(--st-text-3);
}
.sv-next-title {
  font-size: 17px;
  font-weight: 650;
  margin-top: 2px;
}
.sv-next-detail {
  font-size: 13px;
  color: var(--st-text-2);
  margin-top: 2px;
}
.sv-overview-cols {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(300px, 1fr));
  gap: 14px;
}
.sv-checklist {
  display: grid;
}
.sv-task-row {
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 10px 0;
  border-bottom: 1px solid var(--st-line);
}
.sv-task-row:last-child {
  border-bottom: 0;
}
.sv-check-circle {
  width: 24px;
  height: 24px;
  display: grid;
  place-items: center;
  border: 1px solid var(--st-line-strong);
  border-radius: 50%;
  flex-shrink: 0;
  font-size: 12px;
  font-weight: 700;
}
.sv-check-circle--done {
  background: var(--st-ok-soft);
  color: var(--st-ok);
  border-color: color-mix(in srgb, var(--st-ok) 35%, var(--st-line));
}
.sv-task-body {
  flex: 1;
  min-width: 0;
}
.sv-ok-text {
  color: var(--st-ok);
  font-weight: 600;
}
.sv-latest-song {
  display: grid;
  gap: 12px;
}
.sv-latest-name {
  font-size: 15px;
}
.sv-latest-actions {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
}
.sv-source-switch {
  display: inline-flex;
  border: 1px solid var(--st-line);
  border-radius: var(--st-r-ctl);
  overflow: hidden;
  background: var(--st-panel-2);
}
.sv-source-btn {
  padding: 5px 10px;
  font-size: 12px;
  color: var(--st-text-2);
}
.sv-source-btn--on {
  background: var(--st-brand);
  color: var(--st-brand-ink);
  font-weight: 600;
}
.sv-cue-cards {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(220px, 1fr));
  gap: 10px;
  margin-top: 10px;
}
.sv-cue-box {
  display: grid;
  gap: 4px;
  padding: 10px 12px;
  border: 1px solid var(--st-line);
  border-radius: var(--st-r-ctl);
  background: var(--st-panel-2);
}
.sv-cue-box--now {
  border-color: var(--st-brand);
  background: var(--st-brand-soft);
}
.sv-cards {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(210px, 1fr));
  gap: 10px;
}
.sv-card {
  display: grid;
  gap: 6px;
  padding: 12px 14px;
  border: 1px solid var(--st-line);
  border-radius: 10px;
  background: var(--st-panel);
}
.sv-card-label {
  font-size: 12px;
  font-weight: 600;
  color: var(--st-text-2);
}
.sv-card-row {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 8px;
}
.sv-card-value {
  font-size: 22px;
  font-weight: 700;
  font-variant-numeric: tabular-nums;
  line-height: 1.1;
}
.sv-card-sub {
  font-size: 13px;
  font-weight: 500;
  color: var(--st-text-2);
}
.sv-card-meta {
  font-size: 12px;
  color: var(--st-text-3);
}
.sv-warn-pill {
  display: inline-flex;
  align-items: center;
  padding: 2px 8px;
  border-radius: 999px;
  background: var(--st-warn-soft);
  color: var(--st-warn);
  font-weight: 600;
}
.sv-controls {
  display: flex;
  flex-wrap: wrap;
  align-items: flex-end;
  gap: 10px;
}
.sv-transport {
  display: inline-flex;
  align-items: center;
  gap: 6px;
}
.sv-field {
  display: grid;
  gap: 4px;
  font-size: 12px;
  color: var(--st-text-2);
}
.sv-field input[type='text'],
.sv-field select {
  padding: 6px 10px;
  min-width: 150px;
  font-size: 13px;
}
.sv-search-row {
  display: inline-flex;
  align-items: center;
  gap: 6px;
}
.sv-check {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  font-size: 13px;
  padding: 6px 0;
}
.sv-color {
  width: 36px;
  height: 32px;
  padding: 2px;
}
.sv-divider-v {
  width: 1px;
  height: 28px;
  background: var(--st-line);
}
.sv-meta-bar {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 10px;
  margin-top: 10px;
  padding: 8px 10px;
  border-radius: 8px;
  background: var(--st-panel-2);
  font-size: 13px;
}
.sv-mono {
  font-family: 'JetBrains Mono', monospace;
  font-variant-numeric: tabular-nums;
}
.sv-readonly-note {
  margin-bottom: 10px;
  padding: 8px 10px;
  border-radius: 8px;
  background: var(--st-panel-2);
  font-size: 12px;
  color: var(--st-text-2);
}
.sv-empty-box {
  padding: 10px 12px;
  border-radius: 8px;
  background: var(--st-panel-2);
  font-size: 13px;
  color: var(--st-text-2);
}
.sv-chips {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  margin-top: 12px;
}
.sv-chip {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  padding: 5px 10px;
  border: 1px solid var(--st-line-strong);
  border-radius: 999px;
  font-size: 12px;
  cursor: pointer;
  background: var(--st-panel-2);
}
.sv-chip--active {
  border-color: var(--st-brand);
  background: var(--st-brand-soft);
}
.sv-chip-kind {
  color: var(--st-text-2);
  font-size: 11px;
}
.sv-swatch {
  width: 12px;
  height: 12px;
  border-radius: 50%;
  border: 1px solid rgba(0, 0, 0, 0.2);
}
.sv-chip-del {
  font-size: 14px;
  line-height: 1;
  color: var(--st-text-3);
  padding: 0 2px;
}
.sv-chip-del:hover {
  color: var(--st-danger);
}
.sv-inspector {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 6px;
  margin-top: 12px;
  padding-top: 10px;
  border-top: 1px solid var(--st-line);
  font-size: 13px;
}
.sv-insp-title {
  font-weight: 600;
}
.sv-insp-badge {
  padding: 2px 8px;
  border-radius: 999px;
  background: var(--st-panel-2);
  border: 1px solid var(--st-line);
  font-size: 12px;
}
.sv-insp-move {
  padding: 2px 8px;
  border-radius: 999px;
  background: var(--st-selection-soft);
  color: var(--st-selection);
  font-size: 12px;
  font-weight: 600;
}
.sv-empty {
  font-size: 12px;
  color: var(--st-text-3);
  margin: 8px 0 0;
}
.sv-empty-inline {
  font-size: 12px;
  color: var(--st-text-3);
}
</style>
