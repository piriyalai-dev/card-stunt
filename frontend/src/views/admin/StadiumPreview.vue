<script setup lang="ts">
/**
 * 🏟️ พรีวิว 3D ของงาน — full-screen iframe + แผงควบคุม
 *
 * พฤติกรรมหลัก:
 * - เริ่มต้นตามคิวสด (event.live_stunt_id) และติดตามการเปลี่ยนฉากเมื่อมีสิทธิ์ CONTROL_LIVE
 * - เลือกฉากด้านเดียวกับที่กำลังดู → สลับภาพทันที (ไม่หมุนป้าย)
 * - เปลี่ยนไปอีกด้าน → ส่ง angle 0/180 ให้ viewer lerp หมุนป้าย (อนิเมชัน)
 * - ข้อมูลทั้งหมดมาจาก DB (stunt grid + palette) ไม่มีการอัปโหลด JSON
 */
import { computed, onBeforeUnmount, onMounted, reactive, ref, watch } from 'vue'
import { RouterLink, useRoute, useRouter } from 'vue-router'
import AppSheet from '@/components/ui/AppSheet.vue'
import IconButton from '@/components/ui/IconButton.vue'
import StadiumControls from '@/components/stadium/StadiumControls.vue'
import { useAuthStore } from '@/stores/auth'
import { errorMessage } from '@/lib/format'
import {
  angleForSide,
  architectureOf,
  boardToSeatLabel,
  buildAtlas,
  extractSeatPlate,
  gridSizeOf,
  paletteForSide,
  resolveInitialStunt,
  sideLabel,
  sideOfAngle,
  stadiumVisual,
  stuntDisplayName,
  validateArchitecture,
  validateGridForArch,
  viewerUrl,
} from '@/lib/stadium'
import * as eventsService from '@/services/events'
import * as palettesService from '@/services/palettes'
import * as standsService from '@/services/stands'
import * as stuntsService from '@/services/stunts'
import * as liveService from '@/services/live'
import { StadiumBridge } from '@/services/stadiumBridge'
import type {
  EventOut,
  PaletteOut,
  StandOut,
  StuntGrid,
  StuntOut,
} from '@/types/domain'
import type {
  StadiumArchitecture,
  StadiumPixels,
  StadiumPresetKey,
  StadiumSide,
  StadiumVisualState,
} from '@/types/stadium'
import type { PlateCell } from '@/lib/stadium'

type SideStatus = 'idle' | 'loading' | 'ready' | 'empty' | 'error'

const buildId = __BUILD_ID__

const route = useRoute()
const router = useRouter()
const auth = useAuthStore()

const eventId = computed(() => Number(route.params.eventId))

const loading = ref(true)
const loadError = ref('')
const event = ref<EventOut | null>(null)
const stunts = ref<StuntOut[]>([])
const stands = ref<StandOut[]>([])
const palettes = ref<PaletteOut[]>([])

const standId = ref<number | null>(null)
const selectedStuntId = ref<number | null>(null)
const viewSide = ref<StadiumSide>('A')
const preset = ref<StadiumPresetKey>('piriyalai')
const visual = reactive<StadiumVisualState>(stadiumVisual())

const sideStatus = reactive<Record<StadiumSide, SideStatus>>({ A: 'idle', B: 'idle' })
const sideErrors = reactive<Record<StadiumSide, string>>({ A: '', B: '' })
const sideWarnings = reactive<Record<StadiumSide, string[]>>({ A: [], B: [] })

const followingLive = ref(true)
const liveStuntId = ref<number | null>(null)

const sceneReady = ref(false)
const viewerError = ref<{ code: string; message: string } | null>(null)
const boardInfo = ref<{ row: string; col: string } | null>(null)
const boardPlate = ref<PlateCell[][] | null>(null)
const controlsOpen = ref(false)
const sidebarOpen = ref(true)
const isFullscreen = ref(false)
const frameKey = ref(0)

const iframeEl = ref<HTMLIFrameElement | null>(null)

/** grid cache — เก็บนอก reactive เพราะ payload ใหญ่ */
const gridCache = new Map<number, StuntGrid>()
/** pixels ล่าสุดต่อด้าน (JSON grid + palette) — plain object ไม่ให้ Vue proxy array ใหญ่ */
const pixelsBySide: Record<StadiumSide, StadiumPixels | null> = { A: null, B: null }
const sideToken: Record<StadiumSide, number> = { A: 0, B: 0 }

let bridge: StadiumBridge | null = null
let viewerSceneReady = false
let liveTimer: number | null = null
let boardTimer: number | null = null

// ── Derived state ─────────────────────────────────────────────────────────
const stand = computed(() => stands.value.find((s) => s.id === standId.value) ?? null)
const architecture = computed<StadiumArchitecture | null>(() =>
  stand.value ? architectureOf(stand.value) : null,
)
const architectureErrors = computed(() =>
  architecture.value ? validateArchitecture(architecture.value) : [],
)
const filteredStunts = computed(() =>
  stunts.value.filter((s) => s.stand_id === standId.value),
)
const viewerMountable = computed(
  () =>
    !loading.value &&
    !loadError.value &&
    Boolean(architecture.value) &&
    architectureErrors.value.length === 0,
)
const viewerSrc = viewerUrl(buildId)
const canFollowLive = computed(() => auth.hasPermission('CONTROL_LIVE'))
const liveStunt = computed(() => {
  if (liveStuntId.value === null) return null
  return stunts.value.find((s) => s.id === liveStuntId.value) ?? null
})
const liveStuntName = computed(() =>
  liveStunt.value ? stuntDisplayName(liveStunt.value) : null,
)
const warnings = computed(() => [...sideWarnings.A, ...sideWarnings.B])
const plateCols = computed(() => architecture.value?.subCols ?? 5)
const flatPlate = computed(() => boardPlate.value?.flat() ?? [])

// ── Iframe bridge ─────────────────────────────────────────────────────────
function buildInitPayload() {
  const arch = architecture.value
  if (!arch) return null
  return {
    architecture: arch,
    visual: { ...visual, viewerName: auth.displayName || undefined },
    cameraPreset: preset.value,
    atlases: {
      A: pixelsBySide.A ?? undefined,
      B: pixelsBySide.B ?? undefined,
    },
  }
}

function handleViewerReady() {
  viewerSceneReady = false
  viewerError.value = null
  const payload = buildInitPayload()
  if (payload) bridge?.sendInit(payload)
}

function sendBothAtlases() {
  if (!bridge || !viewerSceneReady) return
  bridge.sendPixels('A', pixelsBySide.A)
  bridge.sendPixels('B', pixelsBySide.B)
}

function handleSceneReady() {
  viewerSceneReady = true
  sceneReady.value = true
  sendBothAtlases()
}

function handleViewerError(payload: { code: string; message: string }) {
  viewerSceneReady = false
  sceneReady.value = false
  viewerError.value = payload
}

function clearBoardInfo() {
  boardInfo.value = null
  boardPlate.value = null
  if (boardTimer) {
    window.clearTimeout(boardTimer)
    boardTimer = null
  }
  if (visual.highlightBoard) {
    visual.highlightBoard = null
    if (bridge?.isViewerReady) bridge.sendConfig({ highlightBoard: null })
  }
}

function handleBoardClick(info: {
  row: number
  col: number
  side?: StadiumSide
  rowLabel?: string
  colLabel?: string
}) {
  const currentStand = stand.value
  if (!currentStand) return
  if (!Number.isInteger(info.row) || !Number.isInteger(info.col)) return

  const label =
    info.rowLabel && info.colLabel
      ? { row: info.rowLabel, col: info.colLabel }
      : boardToSeatLabel(info.row, info.col, currentStand)
  boardInfo.value = label
  boardPlate.value = null

  // ตรวจป้าย 5×5 ของด้านที่คลิก — เฉพาะเมื่อด้านนั้นคือด้านของฉากที่โหลดอยู่
  const selected = stunts.value.find((s) => s.id === selectedStuntId.value)
  const arch = architecture.value
  const grid = selected ? gridCache.get(selected.id) : undefined
  if (selected && arch && grid && (info.side ?? selected.side) === selected.side) {
    const palette = event.value
      ? paletteForSide(event.value, palettes.value, selected.side)
      : null
    boardPlate.value = extractSeatPlate(
      grid.grid_data,
      grid.grid_width,
      grid.grid_height,
      arch,
      info.row,
      info.col,
      palette,
    )
  }

  visual.highlightBoard = { col: info.col, row: info.row }
  if (bridge?.isViewerReady) {
    bridge.sendConfig({ highlightBoard: { col: info.col, row: info.row } })
  }
  if (boardTimer) window.clearTimeout(boardTimer)
  boardTimer = window.setTimeout(clearBoardInfo, 8000)
}

// ── Atlas loading ─────────────────────────────────────────────────────────
function queueOrSendPixels(side: StadiumSide) {
  if (!bridge || !viewerSceneReady) return
  bridge.sendPixels(side, pixelsBySide[side])
}

async function loadSide(stunt: StuntOut): Promise<void> {
  const arch = architecture.value
  if (!arch) return

  const side = stunt.side
  const token = sideToken[side] + 1
  sideToken[side] = token
  sideStatus[side] = 'loading'
  sideErrors[side] = ''
  sideWarnings[side] = []

  try {
    let grid = gridCache.get(stunt.id)
    if (!grid) {
      grid = await stuntsService.getGrid(stunt.id)
      gridCache.set(stunt.id, grid)
    }
    if (sideToken[side] !== token) return

    const mismatch = validateGridForArch(grid, arch)
    if (mismatch) {
      sideStatus[side] = 'error'
      sideErrors[side] = mismatch
      pixelsBySide[side] = null
      queueOrSendPixels(side)
      return
    }

    const palette = event.value
      ? paletteForSide(event.value, palettes.value, side)
      : null
    const { width, height } = gridSizeOf(arch)
    // สร้าง atlas เพียงเพื่อตรวจสีที่หาย/เพี้ยน — ตัวที่จะส่งให้ viewer คือ JSON grid
    const result = buildAtlas(grid.grid_data, width, height, palette)
    if (sideToken[side] !== token) return

    pixelsBySide[side] = {
      grid_width: grid.grid_width,
      grid_height: grid.grid_height,
      grid_data: grid.grid_data,
      palette: palette
        ? palette.colors.map((color) => ({ id: color.id, hex: color.hex }))
        : [],
    }
    sideStatus[side] = grid.grid_data.some((v) => v !== null) ? 'ready' : 'empty'
    sideWarnings[side] = result.warnings.map((warning) => `${sideLabel(side)}: ${warning}`)
    queueOrSendPixels(side)
  } catch (error) {
    if (sideToken[side] !== token) return
    sideStatus[side] = 'error'
    sideErrors[side] = errorMessage(error)
    pixelsBySide[side] = null
    queueOrSendPixels(side)
  }
}

async function selectStunt(stunt: StuntOut): Promise<void> {
  clearBoardInfo()
  if (stunt.stand_id !== standId.value) {
    standId.value = stunt.stand_id
    resetViewerForStand()
  }

  selectedStuntId.value = stunt.id

  if (stunt.side !== viewSide.value) {
    // เปลี่ยนด้าน → ล้างภาพด้านปลายทางก่อน แล้วให้ viewer หมุนป้าย
    pixelsBySide[stunt.side] = null
    queueOrSendPixels(stunt.side)

    viewSide.value = stunt.side
    visual.mode = 'angle'
    visual.angleDeg = angleForSide(stunt.side)
    if (bridge?.isViewerReady) {
      bridge.sendConfig({ mode: 'angle', angleDeg: visual.angleDeg })
    }
  }

  await loadSide(stunt)
}

// ── Live following ────────────────────────────────────────────────────────
function stopLivePolling() {
  if (liveTimer) {
    window.clearInterval(liveTimer)
    liveTimer = null
  }
}

async function pollLive() {
  if (!followingLive.value || !canFollowLive.value) return
  try {
    const state = await liveService.getLive(eventId.value)
    liveStuntId.value = state.current_stunt_id
    if (!followingLive.value) return
    if (state.current_stunt_id === null) return
    if (state.current_stunt_id === selectedStuntId.value) return
    const stunt = stunts.value.find((s) => s.id === state.current_stunt_id)
    if (stunt) await selectStunt(stunt)
  } catch {
    // เงียบ ๆ — รอบหน้าลองใหม่ (เหมือนหน้า live อื่น)
  }
}

function startLivePolling() {
  stopLivePolling()
  if (!followingLive.value || !canFollowLive.value) return
  void pollLive()
  liveTimer = window.setInterval(() => void pollLive(), 5000)
}

async function toggleFollowLive() {
  if (!canFollowLive.value) return
  followingLive.value = !followingLive.value
  if (!followingLive.value) {
    stopLivePolling()
    return
  }
  if (liveStunt.value) await selectStunt(liveStunt.value)
  startLivePolling()
}

// ── Stand / viewer lifecycle ──────────────────────────────────────────────
function resetViewerForStand() {
  sceneReady.value = false
  viewerSceneReady = false
  viewerError.value = null
  pixelsBySide.A = null
  pixelsBySide.B = null
  sideStatus.A = 'idle'
  sideStatus.B = 'idle'
  sideErrors.A = ''
  sideErrors.B = ''
  sideWarnings.A = []
  sideWarnings.B = []
  boardInfo.value = null
  boardPlate.value = null
  frameKey.value += 1
  bridge?.reset()
}

function reloadViewer() {
  viewerError.value = null
  sceneReady.value = false
  viewerSceneReady = false
  frameKey.value += 1
  bridge?.reset()
}

async function changeStand(id: number) {
  if (id === standId.value) return
  standId.value = id
  resetViewerForStand()

  const candidates = stunts.value.filter((s) => s.stand_id === id)
  const next =
    candidates.find((s) => s.id === liveStuntId.value) ?? candidates[0] ?? null

  if (!next) {
    selectedStuntId.value = null
    viewSide.value = 'A'
    visual.mode = 'angle'
    visual.angleDeg = 0
    return
  }
  await selectStunt(next)
}

// ── Control handlers ──────────────────────────────────────────────────────
async function onStuntSelect(id: number | null) {
  if (id === null) {
    selectedStuntId.value = null
    return
  }
  const stunt = stunts.value.find((s) => s.id === id)
  if (!stunt) return
  followingLive.value = false
  stopLivePolling()
  void router.replace({ query: { ...route.query, stunt: String(id) } })
  await selectStunt(stunt)
}

function onViewSide(side: StadiumSide) {
  if (viewSide.value === side) return
  clearBoardInfo()
  viewSide.value = side
  visual.mode = 'angle'
  visual.angleDeg = angleForSide(side)
  if (bridge?.isViewerReady) {
    bridge.sendConfig({ mode: 'angle', angleDeg: visual.angleDeg })
  }
}

function onPatch(patch: Partial<StadiumVisualState>) {
  Object.assign(visual, patch)
  if (typeof patch.angleDeg === 'number') {
    viewSide.value = sideOfAngle(patch.angleDeg)
  }
  if (bridge?.isViewerReady) bridge.sendConfig(patch)
}

watch(() => auth.displayName, (name) => onPatch({ viewerName: name || '' }))

function onCamera(next: StadiumPresetKey) {
  preset.value = next
  if (bridge?.isViewerReady) bridge.sendCamera(next)
}

function toggleFullscreen() {
  if (document.fullscreenElement) {
    void document.exitFullscreen().catch(() => {})
  } else {
    void document.documentElement.requestFullscreen?.().catch(() => {})
  }
}

function onFullscreenChange() {
  isFullscreen.value = Boolean(document.fullscreenElement)
}

// ── Initial load ──────────────────────────────────────────────────────────
function parsePositiveId(value: unknown): number | null {
  const n = Number(value)
  return Number.isInteger(n) && n > 0 ? n : null
}

async function loadEvent() {
  loading.value = true
  loadError.value = ''
  try {
    const id = eventId.value
    if (!Number.isInteger(id) || id <= 0) throw new Error('ไม่พบงานที่ต้องการพรีวิว')

    const [eventData, stuntList, standList, paletteList] = await Promise.all([
      eventsService.getEvent(id),
      stuntsService.listStunts(id),
      standsService.listStands(id),
      palettesService.listPalettes(id),
    ])

    event.value = eventData
    stunts.value = stuntList
    stands.value = standList
    palettes.value = paletteList
    liveStuntId.value = eventData.live_stunt_id

    if (standList.length === 0) {
      standId.value = null
      selectedStuntId.value = null
      return
    }

    const deepStuntId = parsePositiveId(route.query.stunt)
    const deepStunt =
      deepStuntId !== null ? stuntList.find((s) => s.id === deepStuntId) ?? null : null
    followingLive.value = deepStunt === null

    const initial = deepStunt ?? resolveInitialStunt(eventData, stuntList)
    if (initial && standList.some((s) => s.id === initial.stand_id)) {
      standId.value = initial.stand_id
      await selectStunt(initial)
    } else {
      standId.value = standList[0]!.id
      selectedStuntId.value = null
      viewSide.value = 'A'
      visual.mode = 'angle'
      visual.angleDeg = 0
    }

    if (followingLive.value && canFollowLive.value) startLivePolling()
  } catch (error) {
    loadError.value = errorMessage(error)
  } finally {
    loading.value = false
  }
}

onMounted(() => {
  bridge = new StadiumBridge({
    getIframe: () => iframeEl.value,
    onViewerReady: handleViewerReady,
    onSceneReady: handleSceneReady,
    onBoardClick: handleBoardClick,
    onError: handleViewerError,
  })
  document.addEventListener('fullscreenchange', onFullscreenChange)
  void loadEvent()
})

onBeforeUnmount(() => {
  stopLivePolling()
  bridge?.dispose()
  bridge = null
  document.removeEventListener('fullscreenchange', onFullscreenChange)
  if (boardTimer) window.clearTimeout(boardTimer)
})
</script>

<template>
  <div class="stadium-page flex h-[100dvh] flex-col overflow-hidden font-sans">
    <!-- Header -->
    <header class="pixel-ref stadium-topbar">
      <IconButton
        icon="bi-arrow-left"
        label="กลับภาพรวมงาน"
        size="lg"
        class="icon top-icon"
        :to="{ name: 'event-overview', params: { eventId } }"
      />
      <div class="top-title">
        <h1 class="cut">พรีวิว 3D</h1>
        <p class="cut top-sub">
          {{ event?.name ?? (loading ? 'กำลังโหลดงาน…' : '—') }}
        </p>
      </div>

      <span v-if="followingLive" class="liveTag top-status">
        <i class="bi bi-broadcast" aria-hidden="true" /> ตามคิวสด
      </span>
      <span v-else class="pill top-status">เลือกเอง</span>

      <div class="top-actions">
        <IconButton
          :icon="sidebarOpen ? 'bi-layout-sidebar-inset-reverse' : 'bi-layout-sidebar-reverse'"
          :label="sidebarOpen ? 'ซ่อนแผงควบคุม' : 'แสดงแผงควบคุม'"
          :aria-pressed="sidebarOpen"
          aria-controls="stadium-sidebar"
          size="lg"
          class="icon top-icon hidden lg:inline-flex"
          @click="sidebarOpen = !sidebarOpen"
        />
        <IconButton
          :icon="isFullscreen ? 'bi-fullscreen-exit' : 'bi-fullscreen'"
          :label="isFullscreen ? 'ออกจากเต็มจอ' : 'เต็มจอ'"
          size="lg"
          class="icon top-icon"
          @click="toggleFullscreen"
        />
        <IconButton
          icon="bi-sliders"
          label="ตัวเลือกการแสดงผล"
          size="lg"
          class="icon top-icon lg:hidden"
          @click="controlsOpen = true"
        />
      </div>
    </header>

    <div class="flex min-h-0 flex-1">
      <!-- Viewer -->
      <div class="relative min-w-0 flex-1 overflow-hidden bg-[#0b1220]">
        <iframe
          v-if="viewerMountable"
          ref="iframeEl"
          :key="`${frameKey}-${standId}`"
          :src="viewerSrc"
          class="h-full w-full border-0"
          title="พรีวิว 3D"
          allow="fullscreen"
        />

        <!-- Loading -->
        <div
          v-if="loading"
          class="absolute inset-0 grid place-items-center bg-[#0b1220] text-white"
        >
          <div class="text-center">
            <div class="mx-auto mb-3 h-8 w-8 animate-spin rounded-full border-2 border-white/30 border-t-white" />
            <p class="text-caption text-white/80">กำลังโหลดข้อมูลงาน…</p>
          </div>
        </div>

        <!-- Load error -->
        <div
          v-else-if="loadError"
          class="absolute inset-0 grid place-items-center p-6"
        >
          <div class="stadium-card error-card">
            <p class="card-title">โหลดงานไม่สำเร็จ</p>
            <p class="card-text">{{ loadError }}</p>
            <button
              type="button"
              class="ref-btn primary card-action"
              @click="loadEvent"
            >
              ลองใหม่
            </button>
          </div>
        </div>

        <!-- No stands -->
        <div
          v-else-if="stands.length === 0"
          class="absolute inset-0 grid place-items-center p-6"
        >
          <div class="stadium-card center-card">
            <i class="bi bi-grid-3x3-gap card-icon" aria-hidden="true" />
            <p class="card-title">งานนี้ยังไม่มีแสตน</p>
            <p class="card-text">
              สร้างแสตนก่อน แล้วกลับมาพรีวิว 3D อีกครั้ง
            </p>
            <RouterLink
              v-if="auth.hasPermission('MANAGE_STANDS')"
              :to="{ name: 'event-stands', params: { eventId } }"
              class="ref-btn primary card-action"
            >
              ไปตั้งค่าแสตน
            </RouterLink>
          </div>
        </div>

        <!-- Architecture error -->
        <div
          v-else-if="architectureErrors.length > 0"
          class="absolute inset-0 grid place-items-center p-6"
        >
          <div class="stadium-card error-card">
            <p class="card-title">แสตนนี้ยังแสดงผล 3D ไม่ได้</p>
            <ul class="card-list">
              <li v-for="message in architectureErrors" :key="message">{{ message }}</li>
            </ul>
          </div>
        </div>

        <!-- Viewer loading / WebGL error -->
        <div
          v-if="viewerMountable && !sceneReady && !viewerError"
          class="pointer-events-none absolute inset-0 grid place-items-center bg-black/25 text-white"
        >
          <div class="text-center">
            <div class="mx-auto mb-3 h-8 w-8 animate-spin rounded-full border-2 border-white/30 border-t-white" />
            <p class="text-caption text-white/80">กำลังสร้างฉาก 3D…</p>
          </div>
        </div>

        <div
          v-if="viewerError"
          class="absolute inset-0 grid place-items-center bg-black/75 p-6 text-center text-white"
        >
          <div class="max-w-md">
            <i class="bi bi-exclamation-triangle text-3xl text-amber-300" aria-hidden="true" />
            <p class="mt-2 font-display text-title-m font-bold">แสดงภาพ 3D ไม่ได้</p>
            <p class="mt-1 text-caption text-white/80">{{ viewerError.message }}</p>
            <p class="mt-1 text-[11px] text-white/50">{{ viewerError.code }}</p>
            <button
              type="button"
              class="ref-btn card-action"
              @click="reloadViewer"
            >
              โหลด viewer ใหม่
            </button>
          </div>
        </div>

        <!-- Board click inspector -->
        <Transition name="toast">
          <div
            v-if="boardInfo"
            class="board-card"
            aria-live="polite"
          >
            <div class="board-head">
              <div class="min-w-0">
                <p class="board-title">
                  หลัก {{ boardInfo.col }} · แถว {{ boardInfo.row }}
                </p>
                <p class="board-sub">
                  ป้าย {{ architecture?.subCols ?? 5 }}×{{ architecture?.subRows ?? 5 }}
                </p>
              </div>
              <button
                type="button"
                class="board-close"
                aria-label="ปิดรายละเอียดป้าย"
                @click="clearBoardInfo"
              >
                <i class="bi bi-x-lg text-sm" aria-hidden="true" />
              </button>
            </div>
            <div
              v-if="boardPlate"
              class="board-plate"
              :style="{ gridTemplateColumns: `repeat(${plateCols}, 14px)` }"
            >
              <span
                v-for="(cell, index) in flatPlate"
                :key="`${index}-${cell.hex}`"
                class="board-cell"
                :style="{ background: cell.hex }"
                :title="cell.hex"
              />
            </div>
            <p v-else class="board-sub board-empty">
              ด้านนี้ยังไม่มีฉากที่โหลดไว้
            </p>
          </div>
        </Transition>
      </div>

      <!-- Desktop controls -->
      <aside
        id="stadium-sidebar"
        class="stadium-sidebar hidden w-80 shrink-0 overflow-y-auto"
        :class="{ 'lg:block': sidebarOpen }"
      >
        <StadiumControls
          :stands="stands"
          :stand-id="standId"
          :stunts="filteredStunts"
          :selected-stunt-id="selectedStuntId"
          :view-side="viewSide"
          :visual="visual"
          :preset="preset"
          :architecture="architecture"
          :side-status="sideStatus"
          :side-errors="sideErrors"
          :warnings="warnings"
          :following-live="followingLive"
          :can-follow-live="canFollowLive"
          :live-stunt-name="liveStuntName"
          :loading="loading"
          @update:stand-id="changeStand"
          @update:stunt-id="onStuntSelect"
          @update:view-side="onViewSide"
          @patch="onPatch"
          @camera="onCamera"
          @toggle-live="toggleFollowLive"
          @reload="reloadViewer"
        />
      </aside>
    </div>

    <!-- Mobile controls -->
    <AppSheet
      v-model="controlsOpen"
      title="ตัวเลือกการแสดงผล"
      description="เลือกฉาก มุมกล้อง และองค์ประกอบของสนาม"
    >
      <StadiumControls
        :stands="stands"
        :stand-id="standId"
        :stunts="filteredStunts"
        :selected-stunt-id="selectedStuntId"
        :view-side="viewSide"
        :visual="visual"
        :preset="preset"
        :architecture="architecture"
        :side-status="sideStatus"
        :side-errors="sideErrors"
        :warnings="warnings"
        :following-live="followingLive"
        :can-follow-live="canFollowLive"
        :live-stunt-name="liveStuntName"
        :loading="loading"
        @update:stand-id="changeStand"
        @update:stunt-id="onStuntSelect"
        @update:view-side="onViewSide"
        @patch="onPatch"
        @camera="onCamera"
        @toggle-live="toggleFollowLive"
        @reload="reloadViewer"
      />
    </AppSheet>
  </div>
</template>

<style scoped>
.stadium-page {
  background: #f6f7f9;
  color: #1a2433;
  font-family: "Noto Sans Thai", Tahoma, system-ui, sans-serif;
  font-variant-numeric: tabular-nums;
}

/* ── top bar (reference .top: 66px desktop / 54px mobile) ───────── */
.stadium-topbar {
  height: 66px;
  flex: none;
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 0 24px;
  background: #fff;
  border-bottom: 1px solid #e3e6eb;
}
.stadium-topbar .top-title {
  flex: 1;
  min-width: 0;
}
.stadium-topbar h1 {
  margin: 0;
  font-size: 18px;
  line-height: 1.3;
  letter-spacing: -0.2px;
  font-weight: 700;
  color: #1a2433;
}
.stadium-topbar .top-sub {
  margin: 0;
  font-size: 13px;
  line-height: 1.35;
  color: #5a6878;
}
.stadium-topbar .top-status {
  flex: none;
}
.stadium-topbar .top-actions {
  display: flex;
  align-items: center;
  gap: 2px;
  flex: none;
}
.stadium-topbar .top-icon {
  border: 0;
  background: transparent;
  padding: 0;
  color: #5a6878;
}
.stadium-topbar .top-icon:hover {
  background: #f0f2f5;
  color: #1a2433;
}
.stadium-sidebar {
  background: #f6f7f9;
  border-left: 1px solid #e3e6eb;
}

/* ── viewer overlay cards ───────────────────────────────────────── */
.stadium-card {
  width: 100%;
  max-width: 420px;
  padding: 18px;
  border: 1px solid #e3e6eb;
  border-radius: 16px;
  background: #fff;
  color: #1a2433;
  box-shadow: 0 2px 3px #13244102;
  font-family: "Noto Sans Thai", Tahoma, system-ui, sans-serif;
  font-size: 14px;
  line-height: 1.5;
}
.stadium-card.center-card {
  text-align: center;
}
.stadium-card.error-card {
  border-color: #edc4cc;
}
.stadium-card .card-icon {
  display: block;
  margin: 0 auto;
  font-size: 30px;
  color: #7b8795;
}
.stadium-card .card-title {
  margin: 0;
  font-size: 17px;
  font-weight: 700;
  line-height: 1.4;
}
.stadium-card .card-icon + .card-title {
  margin-top: 8px;
}
.stadium-card.error-card .card-title {
  color: #8b1e2d;
}
.stadium-card .card-text {
  margin: 4px 0 0;
  font-size: 14px;
  color: #5a6878;
}
.stadium-card .card-list {
  margin: 10px 0 0;
  padding-left: 20px;
  list-style: disc;
  font-size: 13px;
  color: #8b1e2d;
}
.stadium-card .card-list li + li {
  margin-top: 4px;
}
.card-action {
  margin-top: 16px;
}
.ref-btn {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  gap: 8px;
  min-height: 48px;
  padding: 8px 16px;
  border: 1px solid #d8dde4;
  border-radius: 10px;
  background: #fff;
  color: #1a2433;
  font-size: 14px;
  font-weight: 600;
  line-height: 1.4;
  text-decoration: none;
  cursor: pointer;
  transition: background 0.15s;
}
.ref-btn:hover {
  background: #f0f2f5;
}
.ref-btn.primary {
  background: #a51d36;
  border-color: #a51d36;
  color: #fff;
}
.ref-btn.primary:hover {
  background: #87132a;
}

/* ── board click inspector ──────────────────────────────────────── */
.board-card {
  position: absolute;
  right: 16px;
  bottom: 16px;
  width: max-content;
  max-width: 260px;
  padding: 12px 14px;
  border: 1px solid #e3e6eb;
  border-radius: 14px;
  background: #fff;
  color: #1a2433;
  box-shadow: 0 10px 28px rgba(15, 25, 40, 0.22);
  font-family: "Noto Sans Thai", Tahoma, system-ui, sans-serif;
  font-size: 14px;
  line-height: 1.45;
}
.board-head {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 8px;
}
.board-title {
  margin: 0;
  font-size: 14px;
  font-weight: 700;
  color: #1a2433;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.board-sub {
  margin: 2px 0 0;
  font-size: 12px;
  color: #5a6878;
}
.board-empty {
  margin-top: 8px;
}
.board-close {
  display: grid;
  place-items: center;
  width: 48px;
  height: 48px;
  flex: none;
  margin: -12px -12px -12px 0;
  padding: 0;
  border: 0;
  border-radius: 10px;
  background: transparent;
  color: #5a6878;
  cursor: pointer;
}
.board-close:hover {
  background: #f0f2f5;
  color: #1a2433;
}
.board-plate {
  display: grid;
  gap: 2px;
  margin-top: 8px;
  overflow-x: auto;
}
.board-cell {
  display: block;
  width: 14px;
  height: 14px;
  border: 1px solid #d8dde4;
  border-radius: 2px;
}

/* ── responsive ─────────────────────────────────────────────────── */
@media (max-width: 960px) {
  .stadium-topbar {
    height: 54px;
    padding: 0 16px;
    gap: 8px;
  }
  .stadium-topbar h1 {
    font-size: 15px;
  }
  .stadium-topbar .top-sub {
    font-size: 12px;
  }
}
@media (max-width: 639px) {
  .stadium-topbar .top-status {
    display: none;
  }
}

.toast-enter-active,
.toast-leave-active {
  transition: opacity 0.18s ease, transform 0.18s ease;
}
.toast-enter-from,
.toast-leave-to {
  opacity: 0;
  transform: translateY(6px);
}
</style>
