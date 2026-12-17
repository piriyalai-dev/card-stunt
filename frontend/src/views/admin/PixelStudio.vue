<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref, shallowRef, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import AppButton from '@/components/ui/AppButton.vue'
import AppDropdown from '@/components/ui/AppDropdown.vue'
import AppEmptyState from '@/components/ui/AppEmptyState.vue'
import AppSheet from '@/components/ui/AppSheet.vue'
import PixelPaletteGuidance from '@/components/PixelPaletteGuidance.vue'
import IconButton from '@/components/ui/IconButton.vue'
import StudioCanvas from '@/components/studio/StudioCanvas.vue'
import BrushSizeRail from '@/components/studio/BrushSizeRail.vue'
import NudgeControls from '@/components/studio/NudgeControls.vue'
import type { CanvasCellEvent } from '@/components/studio/types'
import type { DropdownItem } from '@/components/ui/types'
import { useFieldGuard } from '@/composables/useFieldGuard'
import { cellToSeat, geometryOf, labelStyleOf, seatLabels } from '@/lib/geometry'
import { HAPTIC, vibrate } from '@/lib/haptics'
import { FreehandStroke } from '@/lib/freehand'
import { errorMessage, formatDateTime, formatNumber } from '@/lib/format'
import { paletteSignature, pendingImportKey, type PixelImportContext } from '@/lib/pixelImport'
import {
  EMPTY,
  GridEditor,
  GridHistory,
  colorCounts,
  clipSegmentToRect,
  decodeRle,
  despeckle,
  diffGrids,
  drawEllipse,
  drawRect,
  encodeRle,
  extractRegion,
  floodFill,
  fromApiGrid,
  gridEquals,
  normalizeRegion,
  nudge,
  paintLine,
  paintRegion,
  regionIndices,
  shapeCells,
  toApiGrid,
  type Grid,
  type GridChange,
  type Region,
} from '@/lib/grid'
import { exportGridPngDataUrl, lookupFromColors } from '@/lib/renderer'
import { absoluteApiUrl } from '@/services/publicApi'
import * as eventsService from '@/services/events'
import * as palettesService from '@/services/palettes'
import * as standsService from '@/services/stands'
import * as stuntsService from '@/services/stunts'
import type { PaletteOut, RevisionOut, StandOut, StuntOut } from '@/types/domain'

type Tool =
  | 'brush'
  | 'eraser'
  | 'bucket'
  | 'eyedropper'
  | 'line'
  | 'rect'
  | 'ellipse'
  | 'select'

const TOOLS: Array<{ key: Tool; label: string; icon: string; shortcut: string }> = [
  { key: 'brush', label: 'พู่กัน', icon: 'bi-brush', shortcut: 'B' },
  { key: 'eraser', label: 'ยางลบ', icon: 'bi-eraser', shortcut: 'E' },
  { key: 'bucket', label: 'เทสี', icon: 'bi-paint-bucket', shortcut: 'G' },
  { key: 'eyedropper', label: 'ดูดสี', icon: 'bi-eyedropper', shortcut: 'I' },
  { key: 'line', label: 'เส้นตรง', icon: 'bi-slash-lg', shortcut: 'L' },
  { key: 'rect', label: 'สี่เหลี่ยม', icon: 'bi-square', shortcut: 'R' },
  { key: 'ellipse', label: 'วงรี', icon: 'bi-circle', shortcut: 'O' },
  { key: 'select', label: 'เลือก', icon: 'bi-bounding-box', shortcut: 'M' },
]

const route = useRoute()
const router = useRouter()
const stuntId = computed(() => Number(route.params.stuntId))

const stunt = ref<StuntOut | null>(null)
const stand = ref<StandOut | null>(null)
const palettes = ref<PaletteOut[]>([])
const loading = ref(true)
const error = ref('')
const message = ref('')

const gridW = ref(0)
const gridH = ref(0)
const grid = shallowRef<Grid>(new Int32Array(0))
const revision = ref(0)
const countsTick = ref(0)

const eventPaletteA = ref<number | null>(null)
const eventPaletteB = ref<number | null>(null)
const eventName = ref('')

const history = new GridHistory()
const historyTick = ref(0)

const dirty = ref(false)
const saving = ref(false)
const savedAt = ref<string | null>(null)

const tool = ref<Tool>('brush')
const brushSize = ref(1)
const selectedColorId = ref<number | null>(null)
/** สีที่ใช้ก่อนหน้า — สำหรับ quick swap */
const previousColorId = ref<number | null>(null)
/** pixel-perfect (ถอดมุม L) — ใช้กับพู่กัน/ยางลบขนาด 1 */
const pixelPerfect = ref(false)
const showGrid = ref(true)
const distanceMode = ref(false)
/** โหมดปากกา: เมื่อเปิด ปากกาวาดอย่างเดียว นิ้วเลื่อน/ซูม */
const stylusOnly = ref(false)
/** ชวนเปิด stylus-only เมื่อตรวจพบปากกาครั้งแรก */
const penSuggestion = ref(false)
/** HUD ลอยจางระหว่าง gesture แล้วคืนหลังปล่อยนิ้ว 900ms */
const hudVisible = ref(true)
/** gesture กำลังทำงานอยู่จริง (ใช้ dim brush rail ทันที ไม่รอ 900ms) */
const gestureActive = ref(false)
/** โหมดเต็มจอ — ซ่อน UI ทั้งหมด เหลือแค่ผืนผ้าใบ + ปุ่มออกมุมขวา */
const immersive = ref(false)
let hudTimer: number | null = null

function onInteractionStart() {
  gestureActive.value = true
  if (hudTimer !== null) {
    window.clearTimeout(hudTimer)
    hudTimer = null
  }
  hudVisible.value = false
}

function onInteractionEnd() {
  gestureActive.value = false
  if (hudTimer !== null) window.clearTimeout(hudTimer)
  hudTimer = window.setTimeout(() => {
    hudVisible.value = true
    hudTimer = null
  }, 900)
}

function toggleImmersive() {
  cancelInteraction()
  immersive.value = !immersive.value
}
/** แผ่น inspector บนมือถือ (ภาพอ้างอิง / จำนวนช่อง / ข้อความ / ประวัติ) */
const inspectorOpen = ref(false)
/** แท็บแถบขวาบนเดสก์ท็อป — ไม่ให้จำนวนช่องเบียดภาพอ้างอิงหลุดจอ */
const inspectorTab = ref<'paint' | 'info' | 'history'>('paint')
/** ป๊อปอัปที่เปิดอยู่ในแถบเครื่องมือล่าง (mobile) */
type DockPopover = 'shapes' | null
const dockPopover = ref<DockPopover>(null)
const dockRef = ref<HTMLElement | null>(null)

const hoverCell = ref<{ x: number; y: number; inside: boolean } | null>(null)

const preview = ref<number[] | null>(null)
const previewHex = ref<string | null>(null)

const selection = ref<Region | null>(null)
interface ClipboardState {
  paletteId: number
  w: number
  h: number
  values: Int32Array
}
const clipboard = ref<ClipboardState | null>(null)

const canvasRef = ref<{
  fit: () => void
  zoomBy: (factor: number) => void
  cancelInteraction: () => void
} | null>(null)

/** ยกเลิก stroke/gesture ที่ค้างก่อนทำ operation ที่แตะ grid หรือเปิด modal */
function cancelInteraction(): void {
  canvasRef.value?.cancelInteraction()
}

const referenceImage = shallowRef<HTMLImageElement | null>(null)
const referenceName = ref('')
const referenceFile = ref<File | null>(null)
const referenceUrl = ref<string | null>(null)
const showReference = ref(true)
const referenceOpacity = ref(0.35)

const showTextPanel = ref(false)
const textValue = ref('ข้อความ')
const textSize = ref(32)
const textBold = ref(true)

const showRevisions = ref(false)
const revisions = ref<RevisionOut[]>([])

interface DraftPayload {
  w: number
  h: number
  g: string
  at: number
}
const draftBanner = ref<DraftPayload | null>(null)
const draftSavedAt = ref<string | null>(null)

// ── derived ──────────────────────────────────────────────────────
const paletteId = computed(() =>
  stunt.value?.side === 'B' ? eventPaletteB.value : eventPaletteA.value,
)
const palette = computed(() => palettes.value.find((p) => p.id === paletteId.value) ?? null)
const colors = computed(() => palette.value?.colors ?? [])
const lookup = computed(() => lookupFromColors(colors.value))
const colorCodes = computed(() => new Map(colors.value.map((c) => [c.id, c.code])))
const canEdit = computed(() => !!palette.value && colors.value.length > 0)
const fieldGuard = useFieldGuard(() => stunt.value?.event_id ?? null)
const fieldEditable = fieldGuard.editable
const fieldLockedMessage = fieldGuard.lockedMessage
const canWrite = computed(() => canEdit.value && fieldEditable.value)

const geometry = computed(() => (stand.value ? geometryOf(stand.value) : null))
/** fallback สำหรับ template ก่อนข้อมูลโหลดครบ (ไม่ควรถูกใช้เมื่อ v-else-if ผ่าน) */
const displayGeometry = computed(() =>
  geometry.value ?? {
    rows: 1,
    cols: 1,
    subRows: 1,
    subCols: 1,
    rowDirection: 'top_to_bottom' as const,
    colDirection: 'left_to_right' as const,
  },
)
const labelsSpec = computed(() =>
  stand.value
    ? labelStyleOf(stand.value)
    : { rowStyle: 'alpha' as const, colStyle: 'numeric' as const, rowPrefix: '', colPrefix: '' },
)
const blocked = computed(
  () =>
    new Set(
      (stand.value?.blocked_seats ?? []).map((s) => `${s.row},${s.col}`),
    ),
)

function currentGrid(): Grid {
  return grid.value
}

/** ดาวน์โหลดกริดเป็น PNG (8 px ต่อช่อง) */
function downloadPng(): void {
  const g = grid.value
  if (!g.length || !gridW.value || !gridH.value) return
  const url = exportGridPngDataUrl(g, gridW.value, gridH.value, lookup.value, 8)
  const a = document.createElement('a')
  a.href = url
  a.download = `${stunt.value?.code ?? 'stunt'}-${stunt.value?.side ?? 'a'}.png`
  a.click()
}

const canUndo = computed(() => {
  if (historyTick.value < 0) return false
  return history.canUndo
})
const canRedo = computed(() => {
  if (historyTick.value < 0) return false
  return history.canRedo
})

const selectedColor = computed(
  () => colors.value.find((c) => c.id === selectedColorId.value) ?? null,
)
const previousColor = computed(
  () => colors.value.find((c) => c.id === previousColorId.value) ?? null,
)
const canSwap = computed(
  () => !!previousColor.value && previousColor.value.id !== selectedColorId.value,
)
const colorSwapTitle = computed(
  () => `สลับสี (X): ${selectedColor.value?.code ?? '-'} ⇄ ${previousColor.value?.code ?? '-'}`,
)

const counts = computed(() => {
  // ผูก dependency กับ tick — ไม่นับใหม่ทุก pointermove (ดู `countsTick`)
  if (countsTick.value < 0) return new Map<number, number>()
  return colorCounts(grid.value)
})

const filled = computed(() => {
  let sum = 0
  for (const value of counts.value.values()) sum += value
  return sum
})

const totalCells = computed(() => gridW.value * gridH.value)
const emptyCells = computed(() => totalCells.value - filled.value)

const colorUsage = computed(() =>
  colors.value.map((c) => ({ color: c, count: counts.value.get(c.id) ?? 0 })),
)

const hoverDetail = computed(() => {
  const h = hoverCell.value
  const g = geometry.value
  const st = stand.value
  if (!h?.inside || !g || !st) return null
  const ref = cellToSeat(h.y, h.x, g)
  const labels = seatLabels(ref.seatRow, ref.seatCol, labelStyleOf(st))
  const value = currentGrid()[h.y * gridW.value + h.x]!
  const color = colors.value.find((c) => c.id === value) ?? null
  return { labels, ref, color }
})

// ── load ─────────────────────────────────────────────────────────
async function load() {
  loading.value = true
  error.value = ''
  stunt.value = null
  try {
    const st = await stuntsService.getStunt(stuntId.value, true)
    stand.value = await standsService.getStand(st.stand_id)
    palettes.value = await palettesService.listPalettes(st.event_id, true)
    const ev = await eventsService.getEvent(st.event_id, true)
    eventName.value = ev.name
    eventPaletteA.value = ev.palette_a_id
    eventPaletteB.value = ev.palette_b_id
    gridW.value = st.grid_width
    gridH.value = st.grid_height
    textSize.value = Math.max(8, Math.floor(st.grid_height / 2))

    const g = await stuntsService.getGrid(st.id)
    stunt.value = st
    grid.value = fromApiGrid(g.grid_data, g.grid_width, g.grid_height)
    revision.value += 1
    countsTick.value += 1

    syncSelectedColor()

    const pending = takePendingImport()
    if (pending) {
      // 🔑 งานที่ยังไม่บันทึก (draft) ต้องมาก่อน แล้ว import ทับเป็นอีก 1 undo step
      //    ⇒ ผู้ใช้ไม่เสียสิ่งที่วาดไว้ก่อนไปหน้าแปลงรูป
      restoreDraftSilently()
      applyGridReplacement(pending.grid, '')
      localStorage.removeItem(draftKey.value)
      draftBanner.value = null
      message.value = 'นำเข้าจากตัวแปลงเป็นพิกเซลแล้ว'
    } else {
      readDraft()
    }

    // overlay ภาพอ้างอิงที่บันทึกไว้ — ไม่ block การโหลด Studio ถ้าโหลดรูปไม่ได้
    void loadSavedReference()
  } catch (e) {
    error.value = errorMessage(e)
  } finally {
    loading.value = false
  }
}

onMounted(() => {
  void load()
  window.addEventListener('keydown', onKeyDown)
  window.addEventListener('beforeunload', onBeforeUnload)
  document.addEventListener('pointerdown', onDocPointerDown)
})

onBeforeUnmount(() => {
  canvasRef.value?.cancelInteraction()
  if (dirty.value) persistDraft()
  window.removeEventListener('keydown', onKeyDown)
  window.removeEventListener('beforeunload', onBeforeUnload)
  document.removeEventListener('pointerdown', onDocPointerDown)
  if (draftTimer) window.clearTimeout(draftTimer)
  if (hudTimer !== null) window.clearTimeout(hudTimer)
  if (referenceUrl.value) URL.revokeObjectURL(referenceUrl.value)
})

function syncSelectedColor() {
  if (!colors.value.some((c) => c.id === selectedColorId.value)) {
    selectedColorId.value = colors.value[0]?.id ?? null
  }
  if (
    previousColorId.value !== null &&
    !colors.value.some((c) => c.id === previousColorId.value)
  ) {
    previousColorId.value = null
  }
}

/** เลือกสี + จำสีก่อนหน้าไว้สลับ (quick swap) */
function selectColor(id: number) {
  if (selectedColorId.value === id) return
  if (selectedColorId.value !== null) previousColorId.value = selectedColorId.value
  selectedColorId.value = id
}

function swapColors() {
  const previous = previousColorId.value
  if (previous === null) return
  if (!colors.value.some((c) => c.id === previous)) {
    previousColorId.value = null
    return
  }
  const current = selectedColorId.value
  selectedColorId.value = previous
  previousColorId.value = current
}

function togglePixelPerfect() {
  pixelPerfect.value = !pixelPerfect.value
  message.value = pixelPerfect.value
    ? 'เปิด pixel-perfect — ใช้กับพู่กัน/ยางลบขนาด 1'
    : 'ปิด pixel-perfect'
}

watch(paletteId, () => {
  cancelInteraction()
  syncSelectedColor()
  countsTick.value += 1
  revision.value += 1
})

// เปิด sheet/โมดัลบนมือถือระหว่าง stroke — ยกเลิกก่อน ไม่ให้ pointer ค้าง
watch(inspectorOpen, (open) => {
  if (open) cancelInteraction()
})

// ── pending import / draft ──────────────────────────────────────
function takePendingImport(): { grid: Grid } | null {
  const key = pendingImportKey(stuntId.value)
  const raw = sessionStorage.getItem(key)
  if (!raw) return null
  sessionStorage.removeItem(key)
  try {
    const data = JSON.parse(raw) as {
      width?: number
      height?: number
      rle?: string
      context?: PixelImportContext
    }
    if (data.width !== gridW.value || data.height !== gridH.value || !data.rle) {
      message.value = 'ผลลัพธ์จากตัวแปลงมีขนาดไม่ตรงกับกริด — ไม่ได้นำเข้า'
      return null
    }
    const context = data.context
    const scene = stunt.value
    if (context && (!scene || context.stuntId !== scene.id || context.eventId !== scene.event_id ||
        context.standId !== scene.stand_id || context.side !== scene.side || context.paletteId !== paletteId.value ||
        context.paletteSignature !== paletteSignature(colors.value))) {
      message.value = 'ฉากหรือชุดสีเปลี่ยนจากตอนแปลงรูป กรุณาแปลงใหม่ก่อนนำเข้า'
      return null
    }
    const decoded = decodeRle(data.rle, gridW.value * gridH.value)
    if (!decoded) {
      message.value = 'ข้อมูลจากตัวแปลงเสียหาย — ไม่ได้นำเข้า'
      return null
    }
    const allowed = new Set(colors.value.map((color) => color.id))
    if (decoded.some((color) => color !== EMPTY && !allowed.has(color))) {
      message.value = 'ผลแปลงรูปมีสีที่ไม่มีในชุดสีของฉาก กรุณาแปลงรูปใหม่'
      return null
    }
    return { grid: decoded }
  } catch {
    return null
  }
}

function applyGridReplacement(next: Grid, label: string) {
  cancelInteraction()
  const g = grid.value
  if (g.length !== next.length) return
  const editor = new GridEditor(g)
  for (let i = 0; i < g.length; i += 1) {
    if (g[i] !== next[i]) editor.set(i, next[i]!)
  }
  const change = sanitizeBlocked(editor.commit(), g)
  if (!change) return
  history.push(change)
  historyTick.value += 1
  countsTick.value += 1
  revision.value += 1
  dirty.value = true
  scheduleDraftSave()
  message.value = label
}

const draftKey = computed(() => (stunt.value ? `pixelstand:draft:${stunt.value.id}` : ''))
let draftTimer: number | undefined

function decodeDraft(data: DraftPayload): Grid | null {
  if (data.w !== gridW.value || data.h !== gridH.value) return null
  return decodeRle(data.g, data.w * data.h)
}

function readDraft() {
  const key = draftKey.value
  if (!key) return
  const raw = localStorage.getItem(key)
  if (!raw) return
  try {
    const data = JSON.parse(raw) as DraftPayload
    const decoded = decodeDraft(data)
    if (!decoded) {
      localStorage.removeItem(key)
      return
    }
    if (gridEquals(decoded, grid.value)) {
      localStorage.removeItem(key)
      return
    }
    draftBanner.value = data
  } catch {
    localStorage.removeItem(key)
  }
}

/**
 * กู้ draft เงียบ ๆ ก่อน import จาก converter — ไม่ต้องมี banner
 * (ผู้ใช้ไม่ได้ขอ "กู้คืน" แต่การทิ้งงานที่วาดไว้เพื่อรับ import คือสิ่งที่ไม่ควรเกิด)
 */
function restoreDraftSilently(): boolean {
  const key = draftKey.value
  if (!key) return false
  const raw = localStorage.getItem(key)
  if (!raw) return false
  try {
    const data = JSON.parse(raw) as DraftPayload
    const decoded = decodeDraft(data)
    if (!decoded) return false
    if (!gridEquals(decoded, grid.value)) {
      applyGridReplacement(decoded, '')
      return true
    }
    return false
  } catch {
    return false
  }
}

function persistDraft() {
  if (!stunt.value || !dirty.value) return
  try {
    const payload: DraftPayload = {
      w: gridW.value,
      h: gridH.value,
      g: encodeRle(grid.value),
      at: Date.now(),
    }
    localStorage.setItem(draftKey.value, JSON.stringify(payload))
    draftSavedAt.value = new Date().toISOString()
  } catch {
    /* localStorage เต็ม/ถูกปิด — ไม่ทำให้งานหลักล้ม */
  }
}

function scheduleDraftSave() {
  if (draftTimer) window.clearTimeout(draftTimer)
  draftTimer = window.setTimeout(persistDraft, 900)
}

function restoreDraft() {
  const data = draftBanner.value
  if (!data) return
  if (!canWrite.value) {
    error.value = fieldLockedMessage.value || 'ยังแก้ไขเนื้อหาไม่ได้ในขณะนี้'
    return
  }
  const decoded = decodeRle(data.g, gridW.value * gridH.value)
  if (!decoded) {
    draftBanner.value = null
    localStorage.removeItem(draftKey.value)
    return
  }
  applyGridReplacement(decoded, 'กู้คืนแบบร่างแล้ว')
  draftBanner.value = null
  localStorage.removeItem(draftKey.value)
}

function discardDraft() {
  draftBanner.value = null
  localStorage.removeItem(draftKey.value)
}

async function revertUnsaved() {
  if (!stunt.value) return
  cancelInteraction()
  if (!window.confirm('ทิ้งการแก้ไขที่ยังไม่บันทึกและโหลด grid จากเซิร์ฟเวอร์?')) return
  saving.value = true
  error.value = ''
  try {
    const g = await stuntsService.getGrid(stunt.value.id)
    grid.value = fromApiGrid(g.grid_data, g.grid_width, g.grid_height)
    history.clear()
    historyTick.value += 1
    countsTick.value += 1
    revision.value += 1
    dirty.value = false
    draftBanner.value = null
    draftSavedAt.value = null
    localStorage.removeItem(draftKey.value)
    message.value = 'โหลดจากเซิร์ฟเวอร์แล้ว'
  } catch (e) {
    error.value = errorMessage(e)
  } finally {
    saving.value = false
  }
}

// ── history helpers ─────────────────────────────────────────────
function sanitizeBlocked(
  change: GridChange | null,
  grid: Grid = currentGrid(),
): GridChange | null {
  if (!change) return null
  const g = geometry.value
  if (!g || blocked.value.size === 0) return change
  const keep: number[] = []
  for (let i = 0; i < change.indices.length; i += 1) {
    const index = change.indices[i]!
    const x = index % gridW.value
    const y = (index - x) / gridW.value
    const ref = cellToSeat(y, x, g)
    if (blocked.value.has(`${ref.seatRow},${ref.seatCol}`)) {
      grid[index] = change.before[i]!
    } else {
      keep.push(i)
    }
  }
  if (keep.length === change.indices.length) return change
  if (keep.length === 0) return null
  return {
    indices: Int32Array.from(keep, (i) => change.indices[i]!),
    before: Int32Array.from(keep, (i) => change.before[i]!),
    after: Int32Array.from(keep, (i) => change.after[i]!),
  }
}

function commitChange(change: GridChange | null) {
  if (!canWrite.value) return
  const safe = sanitizeBlocked(change)
  if (!safe) return
  history.push(safe)
  historyTick.value += 1
  countsTick.value += 1
  revision.value += 1
  dirty.value = true
  scheduleDraftSave()
}

function undo(): boolean {
  cancelInteraction()
  if (!canWrite.value || !history.undo(currentGrid())) return false
  historyTick.value += 1
  countsTick.value += 1
  revision.value += 1
  dirty.value = true
  scheduleDraftSave()
  return true
}

function redo(): boolean {
  cancelInteraction()
  if (!canWrite.value || !history.redo(currentGrid())) return false
  historyTick.value += 1
  countsTick.value += 1
  revision.value += 1
  dirty.value = true
  scheduleDraftSave()
  return true
}

function onGestureUndo() {
  if (undo()) vibrate(HAPTIC.undo)
}

function onGestureRedo() {
  if (redo()) vibrate(HAPTIC.redo)
}

// ── pointer tools ───────────────────────────────────────────────
interface Stroke {
  tool: Tool
  /** สีที่ใช้ตลอด stroke นี้ — ตรึงตอน pointerdown */
  value: number
  /** hex ของสีที่ใช้ (สำหรับ preview รูปทรง) */
  hex: string
  editor: GridEditor | null
  /** pixel-perfect stroke — ใช้ editor ตัวเดียวกับ `editor` */
  freehand?: FreehandStroke | null
  /** move ก่อนหน้าอยู่นอกกรอบ — ใช้ break segment ตอนกลับเข้า */
  outside?: boolean
  last: { x: number; y: number }
  /** พิกัดช่องแบบต่อเนื่องล่าสุด — อัปเดตแม้อยู่นอกกรอบ เพื่อ clip segment ที่ขอบ */
  lastContinuous: { gx: number; gy: number }
  start: { x: number; y: number }
}
let stroke: Stroke | null = null

// ── selection / clipboard ───────────────────────────────────────
let selectStart: { x: number; y: number } | null = null
interface MoveState {
  before: Grid
  source: Region
  values: Int32Array
  startX: number
  startY: number
}
let moving: MoveState | null = null

function insideRegion(x: number, y: number, region: Region): boolean {
  return x >= region.x && x < region.x + region.w && y >= region.y && y < region.y + region.h
}

function clampCellX(x: number): number {
  return Math.max(0, Math.min(gridW.value - 1, x))
}
function clampCellY(y: number): number {
  return Math.max(0, Math.min(gridH.value - 1, y))
}

function startSelection(event: CanvasCellEvent) {
  const grid = currentGrid()
  const sel = selection.value
  if (sel && insideRegion(event.x, event.y, sel)) {
    moving = {
      before: grid.slice(),
      source: sel,
      values: extractRegion(grid, gridW.value, sel),
      startX: event.x,
      startY: event.y,
    }
    return
  }
  moving = null
  selectStart = { x: event.x, y: event.y }
  selection.value = { x: event.x, y: event.y, w: 1, h: 1 }
  revision.value += 1
}

function moveSelection(event: CanvasCellEvent) {
  const x = clampCellX(event.x)
  const y = clampCellY(event.y)
  if (moving) {
    const dx = x - moving.startX
    const dy = y - moving.startY
    const grid = currentGrid()
    grid.set(moving.before)
    for (const index of regionIndices(moving.source, gridW.value)) grid[index] = EMPTY
    const editor = new GridEditor(grid)
    paintRegion(
      editor,
      gridW.value,
      gridH.value,
      moving.source.x + dx,
      moving.source.y + dy,
      moving.source,
      moving.values,
    )
    selection.value = normalizeRegion(
      moving.source.x + dx,
      moving.source.y + dy,
      moving.source.x + dx + moving.source.w - 1,
      moving.source.y + dy + moving.source.h - 1,
      gridW.value,
      gridH.value,
    )
    revision.value += 1
    return
  }
  if (selectStart) {
    selection.value = normalizeRegion(
      selectStart.x,
      selectStart.y,
      x,
      y,
      gridW.value,
      gridH.value,
    )
    revision.value += 1
  }
}

function finishSelection(event: CanvasCellEvent) {
  if (moving) {
    const before = moving.before
    moving = null
    commitChange(diffGrids(before, currentGrid()))
    return
  }
  if (selectStart) {
    selection.value = normalizeRegion(
      selectStart.x,
      selectStart.y,
      clampCellX(event.x),
      clampCellY(event.y),
      gridW.value,
      gridH.value,
    )
    selectStart = null
    revision.value += 1
  }
}

function copySelection() {
  const sel = selection.value
  const p = palette.value
  if (!sel || !p) return
  clipboard.value = {
    paletteId: p.id,
    w: sel.w,
    h: sel.h,
    values: extractRegion(currentGrid(), gridW.value, sel),
  }
  message.value = `คัดลอก ${sel.w}×${sel.h} ช่องแล้ว`
}

function cutSelection() {
  const sel = selection.value
  if (!sel || !palette.value) return
  cancelInteraction()
  copySelection()
  const editor = new GridEditor(currentGrid())
  for (const index of regionIndices(sel, gridW.value)) editor.set(index, EMPTY)
  commitChange(editor.commit())
  message.value = `ตัด ${sel.w}×${sel.h} ช่องแล้ว`
}

function pasteClipboard() {
  const clip = clipboard.value
  const p = palette.value
  if (!clip) return
  cancelInteraction()
  if (!p || clip.paletteId !== p.id) {
    error.value = 'คลิปบอร์ดมาจากชุดสีอื่น — สลับไปด้าน/ชุดสีเดิมก่อนจึงจะวางได้'
    return
  }
  const allowed = new Set(colors.value.map((c) => c.id))
  if (Array.from(clip.values).some((v) => v !== EMPTY && !allowed.has(v))) {
    error.value = 'สีในคลิปบอร์ดไม่อยู่ในชุดสีนี้แล้ว — คัดลอกใหม่'
    return
  }
  tool.value = 'select'
  const sel = selection.value
  const x = sel?.x ?? Math.floor((gridW.value - clip.w) / 2)
  const y = sel?.y ?? Math.floor((gridH.value - clip.h) / 2)
  const editor = new GridEditor(currentGrid())
  paintRegion(
    editor,
    gridW.value,
    gridH.value,
    x,
    y,
    { x: 0, y: 0, w: clip.w, h: clip.h },
    clip.values,
  )
  commitChange(editor.commit())
  selection.value = normalizeRegion(
    x,
    y,
    x + clip.w - 1,
    y + clip.h - 1,
    gridW.value,
    gridH.value,
  )
  revision.value += 1
  message.value = 'วางแล้ว — กด Undo ได้'
}

function deleteSelection() {
  const sel = selection.value
  if (!sel) return
  cancelInteraction()
  const editor = new GridEditor(currentGrid())
  for (const index of regionIndices(sel, gridW.value)) editor.set(index, EMPTY)
  commitChange(editor.commit())
}

function clearSelection() {
  selection.value = null
  moving = null
  selectStart = null
  revision.value += 1
}

function pickColor(event: CanvasCellEvent) {
  const value = currentGrid()[event.y * gridW.value + event.x]!
  if (value !== EMPTY) {
    selectColor(value)
    tool.value = 'brush'
  }
}

/** long-press eyedropper — เก็บสีโดยไม่สลับเครื่องมือ */
function onPickColor(event: CanvasCellEvent) {
  if (!event.inside || gridW.value === 0) return
  const value = currentGrid()[event.y * gridW.value + event.x]
  if (value === undefined || value < 0) return
  if (!colors.value.some((c) => c.id === value)) return
  selectColor(value)
  vibrate(HAPTIC.pick)
}

function onCellDown(event: CanvasCellEvent) {
  if (!canWrite.value || !event.inside || gridW.value === 0) return
  if (tool.value === 'eyedropper' || event.altKey) {
    pickColor(event)
    return
  }
  if (tool.value === 'select') {
    startSelection(event)
    return
  }
  const value = tool.value === 'eraser' ? EMPTY : selectedColorId.value ?? EMPTY
  const hex = colors.value.find((c) => c.id === value)?.hex ?? '#000000'
  if (tool.value === 'brush' || tool.value === 'eraser') {
    const usePixelPerfect = pixelPerfect.value && brushSize.value === 1
    let editor: GridEditor
    let freehand: FreehandStroke | null = null
    if (usePixelPerfect) {
      freehand = new FreehandStroke(currentGrid(), gridW.value, gridH.value, value)
      freehand.begin(event.x, event.y)
      editor = freehand.editor
    } else {
      editor = new GridEditor(currentGrid())
      paintLine(editor, gridW.value, gridH.value, event.x, event.y, event.x, event.y, value, brushSize.value)
    }
    stroke = {
      tool: tool.value,
      value,
      hex,
      editor,
      freehand,
      outside: false,
      last: { x: event.x, y: event.y },
      lastContinuous: { gx: event.gx, gy: event.gy },
      start: { x: event.x, y: event.y },
    }
    revision.value += 1
    return
  }
  if (tool.value === 'bucket') {
    // ยังไม่ commit — รอ pointerup เพื่อให้ยกเลิก (นิ้วที่ 2 ลง) ด้วย rollback ได้
    const editor = new GridEditor(currentGrid())
    floodFill(editor, gridW.value, gridH.value, event.x, event.y, value)
    stroke = {
      tool: 'bucket',
      value,
      hex,
      editor,
      last: { x: event.x, y: event.y },
      lastContinuous: { gx: event.gx, gy: event.gy },
      start: { x: event.x, y: event.y },
    }
    revision.value += 1
    return
  }
  stroke = {
    tool: tool.value,
    value,
    hex,
    editor: null,
    last: { x: event.x, y: event.y },
    lastContinuous: { gx: event.gx, gy: event.gy },
    start: { x: event.x, y: event.y },
  }
  updatePreview(event.x, event.y)
}

function onCellMove(event: CanvasCellEvent) {
  if (!stroke) {
    if (selectStart || moving) moveSelection(event)
    return
  }

  if (stroke.tool === 'brush' || stroke.tool === 'eraser') {
    // Clip ที่ขอบกรอบ: ออกนอกกรอบ = หยุดวาดที่ขอบ, กลับเข้า = เริ่มจากขอบที่เข้ามา
    // (ไม่ลาก Bresenham เชื่อมจากช่องสุดท้ายในกรอบไปช่องที่กลับเข้ามา)
    const prev = stroke.lastContinuous
    const wasOutside = stroke.outside === true
    stroke.outside = !event.inside
    const segment = clipSegmentToRect(
      prev.gx,
      prev.gy,
      event.gx,
      event.gy,
      gridW.value,
      gridH.value,
    )
    stroke.lastContinuous = { gx: event.gx, gy: event.gy }
    stroke.last = { x: event.x, y: event.y }
    if (!segment) return

    const maxX = gridW.value - 1
    const maxY = gridH.value - 1
    const x0 = Math.min(maxX, Math.max(0, Math.floor(segment.x0)))
    const y0 = Math.min(maxY, Math.max(0, Math.floor(segment.y0)))
    const x1 = Math.min(maxX, Math.max(0, Math.floor(segment.x1)))
    const y1 = Math.min(maxY, Math.max(0, Math.floor(segment.y1)))
    const value = stroke.value
    if (stroke.freehand) {
      if (wasOutside) {
        stroke.freehand.break()
        stroke.freehand.begin(x0, y0)
      }
      stroke.freehand.extendTo(x1, y1)
    } else {
      paintLine(
        stroke.editor!,
        gridW.value,
        gridH.value,
        x0,
        y0,
        x1,
        y1,
        value,
        brushSize.value,
      )
    }
    revision.value += 1
    return
  }

  if (!event.inside) return
  stroke.last = { x: event.x, y: event.y }
  updatePreview(event.x, event.y)
}

function onCellUp(event: CanvasCellEvent) {
  if (!stroke) {
    if (selectStart || moving) finishSelection(event)
    return
  }
  const active = stroke
  stroke = null
  if (active.tool === 'brush' || active.tool === 'eraser') {
    commitChange(active.editor!.commit())
    return
  }
  if (active.tool === 'bucket') {
    commitChange(active.editor!.commit())
    return
  }
  const end = event.inside ? event : active.last
  const editor = new GridEditor(currentGrid())
  const value = active.value
  if (active.tool === 'line') {
    paintLine(editor, gridW.value, gridH.value, active.start.x, active.start.y, end.x, end.y, value, brushSize.value)
  } else if (active.tool === 'rect') {
    drawRect(editor, gridW.value, gridH.value, active.start.x, active.start.y, end.x, end.y, value, false)
  } else if (active.tool === 'ellipse') {
    drawEllipse(editor, gridW.value, gridH.value, active.start.x, active.start.y, end.x, end.y, value, false)
  }
  preview.value = null
  previewHex.value = null
  commitChange(editor.commit())
}

/**
 * stroke ถูกยกเลิก (นิ้วที่ 2 ลงกลาง stroke / pointercancel / blur)
 * — คืน grid ให้เหมือนก่อนเริ่ม โดยไม่ push history
 */
function onCellCancel() {
  const active = stroke
  stroke = null
  let changed = false

  if (active?.editor) changed = active.editor.rollback()

  if (moving) {
    currentGrid().set(moving.before)
    selection.value = moving.source
    moving = null
    changed = true
  } else if (selectStart) {
    selectStart = null
    selection.value = null
    changed = true
  }

  preview.value = null
  previewHex.value = null

  if (changed) {
    revision.value += 1
    countsTick.value += 1
    scheduleDraftSave()
  }
}

function updatePreview(x: number, y: number) {
  if (!stroke) return
  if (stroke.tool !== 'line' && stroke.tool !== 'rect' && stroke.tool !== 'ellipse') return
  preview.value = shapeCells(
    stroke.tool,
    gridW.value,
    gridH.value,
    stroke.start.x,
    stroke.start.y,
    x,
    y,
  )
  previewHex.value = stroke.hex
  revision.value += 1
}

// ── whole-sheet ops ─────────────────────────────────────────────
function replaceWholeGrid(next: Grid) {
  cancelInteraction()
  const grid = currentGrid()
  const editor = new GridEditor(grid)
  for (let i = 0; i < grid.length; i += 1) {
    if (grid[i] !== next[i]) editor.set(i, next[i]!)
  }
  commitChange(editor.commit())
}

function shift(dx: number, dy: number) {
  if (!canWrite.value) return
  replaceWholeGrid(nudge(currentGrid(), gridW.value, gridH.value, dx, dy))
}

function runDespeckle() {
  if (!canWrite.value) return
  cancelInteraction()
  const editor = new GridEditor(currentGrid())
  commitChange(despeckle(editor, gridW.value, gridH.value))
  message.value = 'ลบจุดเดี่ยวแล้ว (กด Undo ได้)'
}

function clearGrid() {
  if (!canWrite.value) return
  cancelInteraction()
  if (!window.confirm('ล้างพิกเซลทั้งแผ่น? (กด Undo ได้)')) return
  replaceWholeGrid(new Int32Array(gridW.value * gridH.value).fill(EMPTY))
}

function applyText() {
  if (!canWrite.value) return
  cancelInteraction()
  const colorId = selectedColorId.value
  if (!colorId) return
  const canvas = document.createElement('canvas')
  canvas.width = gridW.value
  canvas.height = gridH.value
  const ctx = canvas.getContext('2d')
  if (!ctx) return
  const family = '"Noto Sans Thai", Tahoma, sans-serif'
  const weight = textBold.value ? '700' : '400'
  let size = Math.max(6, textSize.value)
  ctx.font = `${weight} ${size}px ${family}`
  const text = textValue.value || ' '
  const measured = ctx.measureText(text).width
  const maxWidth = gridW.value * 0.92
  if (measured > maxWidth) {
    size = Math.max(6, Math.floor((size * maxWidth) / measured))
    ctx.font = `${weight} ${size}px ${family}`
  }
  ctx.fillStyle = '#FFFFFF'
  ctx.textAlign = 'center'
  ctx.textBaseline = 'middle'
  ctx.fillText(text, gridW.value / 2, gridH.value / 2)
  const data = ctx.getImageData(0, 0, gridW.value, gridH.value).data
  const editor = new GridEditor(currentGrid())
  for (let i = 0; i < gridW.value * gridH.value; i += 1) {
    if (data[i * 4 + 3]! > 96) editor.set(i, colorId)
  }
  commitChange(editor.commit())
  showTextPanel.value = false
  message.value = 'เพิ่มข้อความแล้ว (กด Undo ได้)'
}

// ── save ────────────────────────────────────────────────────────
async function save() {
  cancelInteraction()
  if (!stunt.value || !canWrite.value || saving.value || !dirty.value) return
  saving.value = true
  error.value = ''
  message.value = ''
  try {
    const body: {
      grid_data: Array<number | null>
      note: string
    } = {
      grid_data: toApiGrid(grid.value),
      note: `Studio ${new Date().toLocaleString('th-TH')}`,
    }
    const updated = await stuntsService.saveGrid(stunt.value.id, body)
    stunt.value = updated
    dirty.value = false
    savedAt.value = new Date().toISOString()
    draftSavedAt.value = null
    localStorage.removeItem(draftKey.value)
    draftBanner.value = null
    message.value = 'บันทึกขึ้นเซิร์ฟเวอร์แล้ว'
  } catch (e) {
    error.value = errorMessage(e)
  } finally {
    saving.value = false
  }
}

// ── revisions ───────────────────────────────────────────────────
async function openRevisions() {
  if (!stunt.value) return
  cancelInteraction()
  try {
    revisions.value = await stuntsService.listRevisions(stunt.value.id)
    showRevisions.value = true
  } catch (e) {
    error.value = errorMessage(e)
  }
}

async function restoreRevision(rev: RevisionOut) {
  if (!stunt.value) return
  if (!canWrite.value) {
    error.value = fieldLockedMessage.value || 'ยังแก้ไขเนื้อหาไม่ได้ในขณะนี้'
    return
  }
  cancelInteraction()
  if (!window.confirm(`ย้อนกลับไป revision #${rev.revision_no}? สถานะปัจจุบันจะถูกเก็บเป็น revision ใหม่`)) {
    return
  }
  saving.value = true
  error.value = ''
  try {
    await stuntsService.restoreRevision(stunt.value.id, rev.id)
    const g = await stuntsService.getGrid(stunt.value.id)
    grid.value = fromApiGrid(g.grid_data, g.grid_width, g.grid_height)
    history.clear()
    historyTick.value += 1
    countsTick.value += 1
    revision.value += 1
    dirty.value = false
    draftBanner.value = null
    localStorage.removeItem(draftKey.value)
    showRevisions.value = false
    message.value = `ย้อนกลับไป revision #${rev.revision_no} แล้ว`
  } catch (e) {
    error.value = errorMessage(e)
  } finally {
    saving.value = false
  }
}

// ── reference image ─────────────────────────────────────────────
function onReferenceFile(domEvent: Event) {
  const input = domEvent.target as HTMLInputElement
  const file = input.files?.[0]
  if (!file) return
  if (!canWrite.value) {
    error.value = fieldLockedMessage.value || 'ยังแก้ไขเนื้อหาไม่ได้ในขณะนี้'
    input.value = ''
    return
  }
  if (!file.type.startsWith('image/')) {
    error.value = 'ไฟล์ต้องเป็นรูปภาพ'
    return
  }
  if (referenceUrl.value) URL.revokeObjectURL(referenceUrl.value)
  referenceFile.value = file
  referenceName.value = file.name
  const url = URL.createObjectURL(file)
  referenceUrl.value = url
  const img = new Image()
  img.onload = () => {
    referenceImage.value = img
    showReference.value = true
  }
  img.src = url
  input.value = ''
}

async function saveReference() {
  if (!stunt.value || !referenceFile.value) return
  if (!canWrite.value) {
    error.value = fieldLockedMessage.value || 'ยังแก้ไขเนื้อหาไม่ได้ในขณะนี้'
    return
  }
  saving.value = true
  error.value = ''
  try {
    await stuntsService.uploadReference(stunt.value.id, referenceFile.value)
    message.value = 'บันทึกภาพอ้างอิงแล้ว — ครั้งหน้าจะโหลดกลับมาเป็น overlay ให้อัตโนมัติ'
  } catch (e) {
    error.value = errorMessage(e)
  } finally {
    saving.value = false
  }
}

/**
 * โหลดภาพอ้างอิงที่เคยบันทึกไว้ (Phase 5 signed URL)
 *
 * ⚠️ ต้องตั้ง `crossOrigin` **ก่อน** `src` — ไม่งั้น canvas ถูก taint แล้ว `getImageData`
 *    (ซึ่ง Studio ใช้ตลอด) จะ throw SecurityError เมื่อรูปมาจากคนละ origin กับ frontend
 */
async function loadSavedReference() {
  if (!stunt.value?.reference_image_path || referenceFile.value) return
  try {
    const urls = await stuntsService.getMediaUrls(stunt.value.id)
    const absolute = absoluteApiUrl(urls.reference_url)
    if (!absolute) return
    const img = new Image()
    img.crossOrigin = 'anonymous'
    img.onload = () => {
      // ถ้าผู้ใช้เพิ่งเลือกไฟล์เองระหว่างรอ ให้ของผู้ใช้ชนะ
      if (referenceFile.value) return
      referenceImage.value = img
      referenceName.value = 'ภาพอ้างอิงที่บันทึกไว้'
    }
    img.src = absolute
  } catch {
    // overlay เป็นของเสริม — โหลดไม่ได้ก็ไม่ควรทำให้ Studio เปิดไม่ขึ้น
  }
}

// ── keyboard ────────────────────────────────────────────────────
function isTypingTarget(target: EventTarget | null): boolean {
  const el = target as HTMLElement | null
  if (!el) return false
  const tag = el.tagName
  return tag === 'INPUT' || tag === 'TEXTAREA' || tag === 'SELECT' || el.isContentEditable
}

function onKeyDown(event: KeyboardEvent) {
  if (isTypingTarget(event.target)) return
  const mod = event.ctrlKey || event.metaKey
  const key = event.key.toLowerCase()
  if (mod && key === 'z') {
    event.preventDefault()
    if (event.shiftKey) redo()
    else undo()
    return
  }
  if (mod && key === 'y') {
    event.preventDefault()
    redo()
    return
  }
  if (mod && key === 's') {
    event.preventDefault()
    void save()
    return
  }
  if (mod && key === 'c' && selection.value) {
    event.preventDefault()
    copySelection()
    return
  }
  if (mod && key === 'x' && selection.value) {
    event.preventDefault()
    cutSelection()
    return
  }
  if (mod && key === 'v' && clipboard.value) {
    event.preventDefault()
    pasteClipboard()
    return
  }
  if (mod) return

  if (key === 'x') {
    swapColors()
    return
  }
  if (key === 'f') {
    toggleImmersive()
    return
  }

  if ((event.key === 'Delete' || event.key === 'Backspace') && selection.value) {
    event.preventDefault()
    deleteSelection()
    return
  }
  if (event.key === 'Escape') {
    if (immersive.value) {
      immersive.value = false
      return
    }
    if (dockPopover.value) {
      dockPopover.value = null
      return
    }
    clearSelection()
    return
  }

  const shortcut: Record<string, Tool> = {
    b: 'brush',
    e: 'eraser',
    g: 'bucket',
    i: 'eyedropper',
    l: 'line',
    r: 'rect',
    o: 'ellipse',
    m: 'select',
  }
  if (shortcut[key]) {
    tool.value = shortcut[key]!
    return
  }
  if (key === 'p') {
    distanceMode.value = !distanceMode.value
    return
  }
  if (key === 't') {
    openTextPanel()
    return
  }
  if (key === '0') {
    canvasRef.value?.fit()
    return
  }
  if (key === '+' || key === '=') {
    canvasRef.value?.zoomBy(1.2)
    return
  }
  if (key === '-') {
    canvasRef.value?.zoomBy(1 / 1.2)
    return
  }
  if (event.key.startsWith('Arrow')) {
    event.preventDefault()
    const step = event.shiftKey ? 5 : 1
    if (event.key === 'ArrowUp') shift(0, -step)
    if (event.key === 'ArrowDown') shift(0, step)
    if (event.key === 'ArrowLeft') shift(-step, 0)
    if (event.key === 'ArrowRight') shift(step, 0)
  }
}

function onBeforeUnload(event: BeforeUnloadEvent) {
  if (!dirty.value) return
  event.preventDefault()
  event.returnValue = ''
}

function backToStunts() {
  if (dirty.value) persistDraft()
  if (!stunt.value) {
    // โหลดไม่สำเร็จ (ไม่มี event_id) → ถอยกลับ home แทนการติดค้างในหน้าล็อก
    void router.push({ name: 'admin-home' })
    return
  }
  void router.push({ name: 'event-stunts', params: { eventId: stunt.value.event_id } })
}

function openConverter() {
  cancelInteraction()
  if (dirty.value) persistDraft()
  if (!stunt.value) return
  void router.push({ name: 'event-stunt-convert', params: { eventId: stunt.value.event_id, stuntId: stunt.value.id } })
}

function setTool(next: Tool) {
  tool.value = next
  if (next !== 'line' && next !== 'rect' && next !== 'ellipse') {
    preview.value = null
  }
}

/** เลือกเครื่องมือจากแถบเครื่องมือล่าง (mobile) — ปิดป๊อปอัปที่ค้างอยู่ด้วย */
function pickTool(next: Tool) {
  setTool(next)
  dockPopover.value = null
}

// ── stylus-only mode ────────────────────────────────────────────
function onPenDetected() {
  if (!stylusOnly.value) penSuggestion.value = true
}

function enableStylusOnly() {
  stylusOnly.value = true
  penSuggestion.value = false
  message.value = 'เปิดโหมดปากกา: ปากกาวาด · นิ้วเลื่อน/ซูม'
}

function dismissPenSuggestion() {
  penSuggestion.value = false
}

function toggleStylusOnly() {
  stylusOnly.value = !stylusOnly.value
  penSuggestion.value = false
}

/** เมนู `⋮` ของหัวแถบ — action รองที่ไม่ควรเป็นปุ่มถาวรในแถบสูง 52px */
const studioMenu = computed<DropdownItem[]>(() => [
  { label: 'แปลงรูป', icon: 'bi-image', onClick: openConverter },
  { label: 'ส่งออก PNG', icon: 'bi-download', onClick: downloadPng },
  { label: 'ทำซ้ำ (Redo)', icon: 'bi-arrow-clockwise', onClick: redo },
  {
    label: stylusOnly.value ? 'ปิดโหมดปากกา (นิ้ววาดได้)' : 'ใช้ปากกาวาดเท่านั้น',
    icon: 'bi-pen',
    onClick: toggleStylusOnly,
  },
  {
    label: pixelPerfect.value
      ? 'ปิด pixel-perfect (ลบมุม L)'
      : 'เปิด pixel-perfect (ลบมุม L)',
    icon: 'bi-magic',
    onClick: togglePixelPerfect,
  },
  { label: 'โหมดเต็มจอ', icon: 'bi-arrows-fullscreen', onClick: toggleImmersive },
  { label: 'ข้อมูลกริด', icon: 'bi-info-circle', onClick: showGridInfo },
  { label: 'ล้างทั้งผัง', icon: 'bi-trash3', danger: true, onClick: clearGrid },
])

/** แสดงข้อมูลกริด (ขนาด + จำนวนช่องว่าง) ในแบนเนอร์ข้อความ — dims โชว์ในหัวแถบอยู่แล้ว */
function showGridInfo(): void {
  message.value = `กริด ${gridW.value} × ${gridH.value} = ${formatNumber(totalCells.value)} ช่อง · ว่าง ${formatNumber(emptyCells.value)}`
}

/** เปิดแผงข้อความ — สลับไปแท็บวาดบน desktop และเปิด inspector sheet บนมือถือ */
function openTextPanel(): void {
  cancelInteraction()
  showTextPanel.value = true
  inspectorTab.value = 'paint'
  inspectorOpen.value = true
}

/** ปิดป๊อปอัปของแถบเครื่องมือล่างเมื่อคลิก/แตะข้างนอก */
function onDocPointerDown(event: PointerEvent): void {
  if (dockPopover.value && dockRef.value && !dockRef.value.contains(event.target as Node)) {
    dockPopover.value = null
  }
}
</script>

<template>
  <!-- 🎨 เต็มจอแบบล็อก — ไม่มี scrollbar ของหน้า · top bar + stage + dock เรียงใน 100dvh -->
  <div class="flex h-[100dvh] flex-col overflow-hidden bg-canvas">
    <!-- แถบหัว slim 52px -->
    <header v-if="!immersive" class="flex h-[52px] shrink-0 items-center gap-1 border-b border-line bg-surface px-2 sm:gap-1.5 sm:px-3">
      <IconButton icon="bi-arrow-left" label="กลับไปฉาก" class="shrink-0" @click="backToStunts" />

      <div class="min-w-0 flex-1 overflow-hidden">
        <div class="flex min-w-0 items-center gap-1.5">
          <span class="min-w-0 truncate text-sm font-bold text-ink-1">
            {{ stunt ? `${stunt.code} ${stunt.title}` : 'Pixel Studio' }}
          </span>
          <span
            v-if="stunt"
            class="shrink-0 rounded-full px-1.5 py-0.5 text-[11px] font-bold sm:px-2"
            :class="stunt.side === 'A' ? 'bg-brand-tint text-brand' : 'bg-canvas text-ink-2'"
          >
            <span class="sm:hidden">{{ stunt.side }}</span>
            <span class="hidden sm:inline">ด้าน {{ stunt.side }}</span>
          </span>
        </div>
        <div class="hidden truncate text-[11px] text-ink-2 sm:block">
          {{ gridW }} × {{ gridH }} = {{ formatNumber(totalCells) }} ช่อง
          <span v-if="dirty" class="text-warn">· ยังไม่บันทึก</span>
          <span v-else-if="savedAt" class="text-ok-strong">· บันทึกแล้ว {{ formatDateTime(savedAt) }}</span>
        </div>
      </div>

      <div class="flex shrink-0 items-center gap-0.5 sm:gap-1">
        <IconButton icon="bi-arrow-counterclockwise" label="Undo (Ctrl+Z)" :disabled="!canWrite || !canUndo" @click="undo" />
        <IconButton icon="bi-arrow-clockwise" label="Redo (Ctrl+Shift+Z)" :disabled="!canWrite || !canRedo" class="hidden sm:inline-flex" @click="redo" />

        <AppButton size="sm" aria-label="บันทึก" :loading="saving" :disabled="!canWrite || !dirty" @click="save">
          <template #icon><i class="bi bi-cloud-arrow-up" aria-hidden="true" /></template>
          <span class="hidden sm:inline">บันทึก</span>
          <span class="sr-only sm:hidden">บันทึก</span>
          <span v-if="dirty" class="absolute right-1 top-1 h-2 w-2 rounded-full bg-brand ring-2 ring-surface" aria-hidden="true" />
        </AppButton>

        <IconButton icon="bi-sliders" label="ตัวเลือก (ภาพอ้างอิง/จำนวนช่อง/ประวัติ)" class="lg:hidden" @click="inspectorOpen = true" />
        <AppDropdown :items="studioMenu" label="เมนูเพิ่มเติม" />
      </div>
    </header>

    <!-- แบนเนอร์สถานะ (ชั่วคราว — ปรากฏเฉพาะเมื่อมีข้อความ) -->
    <div v-if="(!immersive || fieldLockedMessage) && (error || message || draftBanner || fieldLockedMessage)" class="shrink-0 space-y-2 px-3 py-2">
      <p
        v-if="fieldLockedMessage"
        role="status"
        class="rounded-control border px-3 py-2 text-caption"
        :class="fieldEditable ? 'border-warn/30 bg-warn-soft text-warn' : 'border-danger/30 bg-danger-soft text-danger'"
      >
        {{ fieldLockedMessage }}
      </p>
      <p v-if="error" class="rounded-control border border-danger/30 bg-danger-soft px-3 py-2 text-caption text-danger">
        {{ error }}
      </p>
      <p v-if="message" class="rounded-control border border-ok-line bg-ok-soft px-3 py-2 text-caption text-ok-strong">
        {{ message }}
      </p>
      <div v-if="draftBanner" class="flex flex-wrap items-center gap-2 rounded-control border border-warn/30 bg-warn-soft px-3 py-2 text-caption text-warn">
        <i class="bi bi-clock-history" aria-hidden="true" />
        พบแบบร่างที่ยังไม่บันทึก ({{ formatDateTime(new Date(draftBanner.at).toISOString()) }})
        <AppButton size="sm" variant="secondary" class="ml-auto" :disabled="!canWrite" @click="restoreDraft">กู้คืน</AppButton>
        <AppButton size="sm" variant="text" @click="discardDraft">ทิ้ง</AppButton>
      </div>
    </div>

    <!-- กำลังโหลด -->
    <div v-if="loading" class="flex min-h-0 flex-1 items-center justify-center px-4">
      <div class="h-72 w-full max-w-2xl rounded-card border border-line bg-surface skeleton-shimmer" />
    </div>

    <!-- ไม่มีชุดสี -->
    <div v-else-if="!stunt" class="flex min-h-0 flex-1 items-center justify-center">
      <AppButton variant="secondary" @click="load">ลองโหลดฉากใหม่</AppButton>
    </div>
    <div v-else-if="!canEdit" class="flex min-h-0 flex-1 items-center justify-center overflow-y-auto px-4">
      <AppEmptyState
        icon="bi-palette"
        title="ฉากนี้ยังไม่มีชุดสีที่ใช้ได้"
      >
        <div class="space-y-3">
          <PixelPaletteGuidance :event-name="eventName" :sides="[stunt.side]" />
          <AppButton size="sm" @click="backToStunts">กลับไปแก้ไขฉาก</AppButton>
        </div>
      </AppEmptyState>
    </div>

    <!-- ตัวแก้ไข -->
    <div v-else class="flex min-h-0 flex-1">
      <!-- rail เครื่องมือ (desktop) -->
      <aside v-if="!immersive" class="hidden w-14 shrink-0 flex-col items-center gap-0.5 overflow-y-auto border-r border-line bg-surface py-2 lg:flex">
        <IconButton
          v-for="item in TOOLS"
          :key="item.key"
          :icon="item.icon"
          :label="`${item.label} (${item.shortcut})`"
          :active="tool === item.key"
          @click="setTool(item.key)"
        />
      </aside>

      <!-- เวทีกลาง + dock (mobile) -->
      <div class="flex min-w-0 flex-1 flex-col">
        <div class="relative min-h-0 flex-1 overflow-hidden bg-canvas">
          <StudioCanvas
            ref="canvasRef"
            :grid="currentGrid()"
            :revision="revision"
            :width="gridW"
            :height="gridH"
            :lookup="lookup"
            :color-codes="colorCodes"
            :geometry="displayGeometry"
            :labels="labelsSpec"
            :blocked="blocked"
            :show-grid="showGrid"
            :distance-mode="distanceMode"
            :stylus-only="stylusOnly"
            :reference="referenceImage"
            :show-reference="showReference"
            :reference-opacity="referenceOpacity"
            :preview="preview"
            :preview-hex="previewHex"
            :selection="tool === 'select' ? selection : null"
            @cell-down="onCellDown"
            @cell-move="onCellMove"
            @cell-up="onCellUp"
            @cell-cancel="onCellCancel"
            @pen-detected="onPenDetected"
            @undo="onGestureUndo"
            @redo="onGestureRedo"
            @pick-color="onPickColor"
            @interaction-start="onInteractionStart"
            @interaction-end="onInteractionEnd"
            @hover="hoverCell = $event"
          />

          <!-- ชวนเปิดโหมดปากกาเมื่อตรวจพบปากกาครั้งแรก -->
          <div
            v-if="!immersive && penSuggestion"
            class="absolute left-1/2 top-14 z-30 flex max-w-[calc(100%-1rem)] -translate-x-1/2 flex-wrap items-center justify-center gap-2 rounded-control border border-line bg-surface/95 px-3 py-2 text-caption text-ink-1 shadow-sheet"
          >
            <i class="bi bi-pen" aria-hidden="true" />
            <span>ตรวจพบปากกา — ใช้ปากกาวาดอย่างเดียว?</span>
            <button
              type="button"
              class="rounded-control bg-brand px-2.5 py-1 text-[11px] font-bold text-white"
              @click="enableStylusOnly"
            >
              เปิด
            </button>
            <button
              type="button"
              class="rounded-control px-2 py-1 text-[11px] text-ink-2 hover:bg-canvas"
              @click="dismissPenSuggestion"
            >
              ไม่ใช่
            </button>
          </div>

          <!-- แถบขนาดพู่กันแนวตั้ง (จุดปรับขนาดเดียว) -->
          <BrushSizeRail
            v-if="!immersive && (tool === 'brush' || tool === 'eraser')"
            v-model="brushSize"
            :dimmed="gestureActive"
          />

          <!-- HUD พิกัด (ซ้ายบน) -->
          <div
            v-if="!immersive"
            class="pointer-events-none absolute left-2 top-2 rounded-control bg-surface/90 px-2.5 py-1 text-[11px] text-ink-2 shadow-sm transition-opacity duration-200"
            :class="hudVisible ? 'opacity-100' : 'opacity-0'"
          >
            <template v-if="hoverDetail">
              <span class="font-semibold text-ink-1">{{ hoverDetail.labels.row }} · {{ hoverDetail.labels.col }}</span>
              <span v-if="hoverDetail.color" class="text-ink-3"> · {{ hoverDetail.color.code }}</span>
            </template>
            <span v-else>ชี้บนผังเพื่อดูพิกัด</span>
          </div>

          <!-- HUD กริด/ทดสอบ/พอดีจอ (ขวาบน) -->
          <div
            v-if="!immersive"
            class="absolute right-2 top-2 flex items-center gap-0.5 rounded-control bg-surface/90 p-0.5 shadow-sm transition-opacity duration-200"
            :class="hudVisible ? 'opacity-100' : 'pointer-events-none opacity-0'"
          >
            <button type="button" class="flex h-11 w-11 items-center justify-center rounded-[10px] text-ink-2 hover:bg-canvas" aria-label="พอดีจอ (0)" @click="canvasRef?.fit()"><i class="bi bi-arrows-fullscreen" aria-hidden="true" /></button>
            <button type="button" class="flex h-11 w-11 items-center justify-center rounded-[10px]" :class="showGrid ? 'bg-brand/10 text-brand' : 'text-ink-2 hover:bg-canvas'" aria-label="แสดง/ซ่อนกริด" @click="showGrid = !showGrid"><i class="bi bi-grid-3x3" aria-hidden="true" /></button>
            <button type="button" class="flex h-11 w-11 items-center justify-center rounded-[10px]" :class="distanceMode ? 'bg-brand/10 text-brand' : 'text-ink-2 hover:bg-canvas'" aria-label="ทดสอบมองไกล (P)" @click="distanceMode = !distanceMode"><i class="bi bi-binoculars" aria-hidden="true" /></button>
            <button type="button" class="flex h-11 w-11 items-center justify-center rounded-[10px] text-ink-2 hover:bg-canvas" aria-label="โหมดเต็มจอ (F)" @click="toggleImmersive"><i class="bi bi-aspect-ratio" aria-hidden="true" /></button>
          </div>

          <!-- ป้ายโหมดทดสอบมองไกล -->
          <div
            v-if="!immersive && distanceMode"
            class="pointer-events-none absolute bottom-2 left-1/2 -translate-x-1/2 rounded-control bg-surface/90 px-3 py-1 text-[11px] text-ink-2 shadow-sm transition-opacity duration-200"
            :class="hudVisible ? 'opacity-100' : 'opacity-0'"
          >
            ทดสอบมองไกล — กด P อีกครั้งเพื่อกลับ
          </div>

          <!-- โหมดเต็มจอ: เหลือปุ่มออกปุ่มเดียว -->
          <button
            v-if="immersive"
            type="button"
            class="absolute right-2 z-40 flex h-11 w-11 items-center justify-center rounded-full bg-surface/75 text-ink-2 opacity-70 shadow-sm backdrop-blur transition-opacity hover:opacity-100"
            style="top: calc(env(safe-area-inset-top, 0px) + 8px)"
            aria-label="ออกจากโหมดเต็มจอ (Esc)"
            @click="toggleImmersive"
          >
            <i class="bi bi-fullscreen-exit" aria-hidden="true" />
          </button>
        </div>

        <!-- dock ล่าง (mobile) -->
        <div v-if="!immersive" ref="dockRef" class="relative z-40 shrink-0 border-t border-line bg-surface pb-safe lg:hidden">
          <!-- แถบชุดสี -->
          <div class="no-scrollbar flex h-12 items-center gap-1.5 overflow-x-auto border-b border-line px-2">
            <button
              type="button"
              class="flex h-9 shrink-0 items-center gap-1 rounded-control border border-line px-2 text-[11px] font-bold text-ink-2 transition disabled:opacity-40"
              :disabled="!canSwap"
              :title="colorSwapTitle"
              aria-label="สลับสี (X)"
              @click="swapColors"
            >
              <i class="bi bi-arrow-left-right" aria-hidden="true" />
              <span v-if="previousColor" class="tabular-nums">{{ previousColor.code }}</span>
            </button>
            <button
              v-for="color in colors"
              :key="color.id"
              type="button"
              class="relative flex h-9 shrink-0 items-center rounded-control border px-2.5 text-[11px] font-bold transition"
              :class="selectedColorId === color.id ? 'border-brand ring-2 ring-brand/30' : 'border-ink-3/30'"
              :style="{ backgroundColor: color.hex, color: color.text_color }"
              :title="`${color.code} · ${color.name_th}`"
              @click="selectColor(color.id)"
            >
              <span
                v-if="previousColorId === color.id"
                class="absolute -left-0.5 -top-0.5 h-2 w-2 rounded-full bg-ink-2 ring-1 ring-surface"
                aria-hidden="true"
              />
              {{ color.code }}
            </button>
          </div>

          <!-- แถบเครื่องมือ -->
          <div class="flex h-14 items-center gap-0.5 overflow-x-auto no-scrollbar px-2">
            <button type="button" class="relative flex h-11 w-11 shrink-0 items-center justify-center rounded-control transition-colors" :class="tool === 'brush' ? 'bg-brand/10 text-brand' : 'text-ink-2 hover:bg-canvas hover:text-ink-1'" aria-label="พู่กัน (B)" @click="pickTool('brush')">
              <i class="bi bi-brush text-xl" aria-hidden="true" />
              <span class="absolute -right-0.5 -top-0.5 grid h-4 min-w-4 place-items-center rounded-full bg-brand px-1 text-[10px] font-bold leading-none text-white">{{ brushSize }}</span>
            </button>
            <button type="button" class="flex h-11 w-11 shrink-0 items-center justify-center rounded-control transition-colors" :class="tool === 'eraser' ? 'bg-brand/10 text-brand' : 'text-ink-2 hover:bg-canvas hover:text-ink-1'" aria-label="ยางลบ (E)" @click="pickTool('eraser')"><i class="bi bi-eraser text-xl" aria-hidden="true" /></button>
            <button type="button" class="flex h-11 w-11 shrink-0 items-center justify-center rounded-control transition-colors" :class="tool === 'bucket' ? 'bg-brand/10 text-brand' : 'text-ink-2 hover:bg-canvas hover:text-ink-1'" aria-label="เทสี (G)" @click="pickTool('bucket')"><i class="bi bi-paint-bucket text-xl" aria-hidden="true" /></button>
            <button type="button" class="flex h-11 w-11 shrink-0 items-center justify-center rounded-control transition-colors" :class="tool === 'eyedropper' ? 'bg-brand/10 text-brand' : 'text-ink-2 hover:bg-canvas hover:text-ink-1'" aria-label="ดูดสี (I)" @click="pickTool('eyedropper')"><i class="bi bi-eyedropper text-xl" aria-hidden="true" /></button>
            <button type="button" class="flex h-11 w-11 shrink-0 items-center justify-center rounded-control transition-colors" :class="tool === 'select' ? 'bg-brand/10 text-brand' : 'text-ink-2 hover:bg-canvas hover:text-ink-1'" aria-label="เลือก (M)" @click="pickTool('select')"><i class="bi bi-bounding-box text-xl" aria-hidden="true" /></button>

            <span class="mx-1 h-8 w-px shrink-0 bg-line" aria-hidden="true" />

            <button type="button" class="flex h-11 w-11 shrink-0 items-center justify-center rounded-control text-ink-2 hover:bg-canvas hover:text-ink-1" aria-label="รูปทรงและข้อความ" @click="dockPopover = dockPopover === 'shapes' ? null : 'shapes'"><i class="bi bi-shapes text-xl" aria-hidden="true" /></button>

            <!-- แถบเลือก: คัดลอก/ตัด/วาง/ยกเลิกเลือก/ลบ -->
            <template v-if="selection || clipboard">
              <span class="mx-1 h-8 w-px shrink-0 bg-line" aria-hidden="true" />
              <button type="button" class="flex h-11 w-11 shrink-0 items-center justify-center rounded-control text-ink-2 hover:bg-canvas hover:text-ink-1 disabled:pointer-events-none disabled:opacity-40" aria-label="คัดลอก (Ctrl+C)" :disabled="!selection" @click="copySelection"><i class="bi bi-clipboard text-xl" aria-hidden="true" /></button>
              <button type="button" class="flex h-11 w-11 shrink-0 items-center justify-center rounded-control text-ink-2 hover:bg-canvas hover:text-ink-1 disabled:pointer-events-none disabled:opacity-40" aria-label="ตัด (Ctrl+X)" :disabled="!selection" @click="cutSelection"><i class="bi bi-scissors text-xl" aria-hidden="true" /></button>
              <button type="button" class="flex h-11 w-11 shrink-0 items-center justify-center rounded-control text-ink-2 hover:bg-canvas hover:text-ink-1 disabled:pointer-events-none disabled:opacity-40" aria-label="วาง (Ctrl+V)" :disabled="!clipboard" @click="pasteClipboard"><i class="bi bi-clipboard-plus text-xl" aria-hidden="true" /></button>
              <button type="button" class="flex h-11 w-11 shrink-0 items-center justify-center rounded-control text-ink-2 hover:bg-canvas hover:text-ink-1 disabled:pointer-events-none disabled:opacity-40" aria-label="ยกเลิกการเลือก (Esc)" :disabled="!selection" @click="clearSelection"><i class="bi bi-x-circle text-xl" aria-hidden="true" /></button>
              <button type="button" class="flex h-11 w-11 shrink-0 items-center justify-center rounded-control text-ink-2 hover:bg-canvas hover:text-ink-1 disabled:pointer-events-none disabled:opacity-40" aria-label="ลบที่เลือก (Delete)" :disabled="!selection" @click="deleteSelection"><i class="bi bi-x-square text-xl" aria-hidden="true" /></button>
            </template>
          </div>

          <!-- ป๊อปอัป: รูปทรง/ข้อความ -->
          <div v-if="dockPopover === 'shapes'" class="absolute bottom-full left-2 z-50 mb-2 w-60 rounded-control border border-line bg-surface p-1 shadow-sheet">
            <button type="button" class="flex w-full items-center gap-2.5 rounded-[10px] px-3 py-2.5 text-left text-sm text-ink-1 hover:bg-canvas" @click="pickTool('line')"><i class="bi bi-slash-lg" aria-hidden="true" />เส้นตรง</button>
            <button type="button" class="flex w-full items-center gap-2.5 rounded-[10px] px-3 py-2.5 text-left text-sm text-ink-1 hover:bg-canvas" @click="pickTool('rect')"><i class="bi bi-square" aria-hidden="true" />สี่เหลี่ยม</button>
            <button type="button" class="flex w-full items-center gap-2.5 rounded-[10px] px-3 py-2.5 text-left text-sm text-ink-1 hover:bg-canvas" @click="pickTool('ellipse')"><i class="bi bi-circle" aria-hidden="true" />วงรี</button>
            <button type="button" class="flex w-full items-center gap-2.5 rounded-[10px] px-3 py-2.5 text-left text-sm text-ink-1 hover:bg-canvas" @click="openTextPanel(); dockPopover = null"><i class="bi bi-fonts" aria-hidden="true" />ข้อความ</button>
          </div>
        </div>
      </div>

      <!-- inspector ขวา (desktop — แยก 3 แท็บ ลดความแออัด & ไม่ซ้ำพิกัดบน Canvas) -->
      <aside v-if="!immersive" class="hidden w-72 shrink-0 flex-col border-l border-line bg-surface lg:flex">
        <div class="grid grid-cols-3 border-b border-line" role="tablist" aria-label="แผงเครื่องมือขวา">
          <button
            type="button"
            role="tab"
            :aria-selected="inspectorTab === 'paint'"
            class="-mb-px border-b-2 px-2 py-2.5 text-xs font-semibold transition-colors"
            :class="inspectorTab === 'paint' ? 'border-brand text-brand' : 'border-transparent text-ink-2 hover:text-ink-1'"
            @click="inspectorTab = 'paint'"
          >
            วาด & สี
          </button>
          <button
            type="button"
            role="tab"
            :aria-selected="inspectorTab === 'info'"
            class="-mb-px border-b-2 px-2 py-2.5 text-xs font-semibold transition-colors"
            :class="inspectorTab === 'info' ? 'border-brand text-brand' : 'border-transparent text-ink-2 hover:text-ink-1'"
            @click="inspectorTab = 'info'"
          >
            อ้างอิง & สถิติ
          </button>
          <button
            type="button"
            role="tab"
            :aria-selected="inspectorTab === 'history'"
            class="-mb-px border-b-2 px-2 py-2.5 text-xs font-semibold transition-colors"
            :class="inspectorTab === 'history' ? 'border-brand text-brand' : 'border-transparent text-ink-2 hover:text-ink-1'"
            @click="inspectorTab = 'history'"
          >
            ประวัติ
          </button>
        </div>

        <div class="min-h-0 flex-1 overflow-y-auto divide-y divide-line p-3.5">
          <!-- Tab 1: ขนาดพู่กัน + ชุดสี + เพิ่มข้อความ -->
          <template v-if="inspectorTab === 'paint'">
            <section class="pb-3.5">
              <div class="flex items-center justify-between">
                <h3 class="text-caption font-bold text-ink-2">ขนาดพู่กัน</h3>
                <span class="text-caption font-semibold tabular-nums text-ink-1">{{ brushSize }}</span>
              </div>
              <p class="mt-1 text-[11px] text-ink-3">ปรับที่แถบแนวตั้งขอบซ้ายของผืนผ้าใบ</p>
              <button
                type="button"
                class="mt-2 flex w-full items-center justify-between rounded-control border border-line px-3 py-2 text-left"
                @click="toggleStylusOnly"
              >
                <span class="text-caption text-ink-1">ใช้ปากกาวาดเท่านั้น (นิ้วเลื่อนจอ)</span>
                <span
                  class="rounded-full px-2 py-0.5 text-[11px] font-bold"
                  :class="stylusOnly ? 'bg-brand text-white' : 'bg-canvas text-ink-2'"
                >
                  {{ stylusOnly ? 'เปิด' : 'ปิด' }}
                </span>
              </button>
            </section>

            <section class="py-3.5">
              <div class="mb-2 flex items-center justify-between">
                <h3 class="text-caption font-bold text-ink-2">ชุดสี ด้าน {{ stunt?.side }}</h3>
                <span class="truncate text-[11px] text-ink-3">{{ palette?.name }}</span>
              </div>
              <div class="mb-2 flex items-center justify-end">
                <button
                  type="button"
                  class="flex h-8 items-center gap-1 rounded-control border border-line px-2 text-[11px] font-bold text-ink-2 transition hover:bg-canvas disabled:opacity-40"
                  :disabled="!canSwap"
                  :title="colorSwapTitle"
                  aria-label="สลับสี (X)"
                  @click="swapColors"
                >
                  <i class="bi bi-arrow-left-right" aria-hidden="true" />
                  <span v-if="previousColor" class="tabular-nums">{{ previousColor.code }}</span>
                </button>
              </div>
              <div class="grid grid-cols-3 gap-1.5">
                <button
                  v-for="color in colors"
                  :key="color.id"
                  type="button"
                  class="relative flex h-10 items-center justify-center rounded-control border text-[12px] font-bold transition"
                  :class="selectedColorId === color.id ? 'border-brand ring-2 ring-brand ring-offset-1' : 'border-ink-3/30'"
                  :style="{ backgroundColor: color.hex, color: color.text_color }"
                  :title="`${color.code} · ${color.name_th}`"
                  @click="selectColor(color.id)"
                >
                  <span
                    v-if="previousColorId === color.id"
                    class="absolute left-1 top-1 h-1.5 w-1.5 rounded-full bg-ink-2 ring-1 ring-surface"
                    aria-hidden="true"
                  />
                  {{ color.code }}
                </button>
              </div>
              <div class="mt-2.5 text-caption text-ink-2">
                เลือกอยู่:
                <span class="font-semibold text-ink-1">{{ selectedColor ? `${selectedColor.code} · ${selectedColor.name_th}` : '—' }}</span>
              </div>
            </section>

            <section v-if="showTextPanel" class="pt-3.5">
              <h3 class="mb-2 text-caption font-bold text-ink-2">เพิ่มข้อความ</h3>
              <div class="space-y-2">
                <input v-model="textValue" class="field" placeholder="ข้อความ" />
                <label class="flex items-center gap-2 text-caption text-ink-2">
                  ขนาด
                  <input v-model.number="textSize" type="range" min="8" :max="gridH" class="w-full accent-brand" />
                  <span class="w-8 text-right tabular-nums">{{ textSize }}</span>
                </label>
                <label class="flex items-center gap-2 text-sm">
                  <input v-model="textBold" type="checkbox" class="h-4 w-4" /> ตัวหนา
                </label>
                <div class="flex gap-2">
                  <AppButton size="sm" @click="applyText">วาดข้อความ</AppButton>
                  <AppButton size="sm" variant="secondary" @click="showTextPanel = false">ปิด</AppButton>
                </div>
                <p class="text-[11px] text-ink-3">ใช้สีที่เลือกอยู่ · ผลลัพธ์เป็น 1 ขั้น undo</p>
              </div>
            </section>
          </template>

          <!-- Tab 2: ภาพอ้างอิง + สถิติจำนวนช่อง -->
          <template v-else-if="inspectorTab === 'info'">
            <section class="pb-3.5">
              <h3 class="mb-2 text-caption font-bold text-ink-2">ภาพอ้างอิง</h3>
              <label class="flex items-center gap-2 text-sm">
                <input v-model="showReference" type="checkbox" class="h-4 w-4" :disabled="!referenceImage" />
                แสดงภาพอ้างอิง
              </label>
              <label class="mt-1.5 flex items-center gap-2 text-caption text-ink-2">
                <span class="shrink-0 whitespace-nowrap">ความทึบ</span>
                <input v-model.number="referenceOpacity" type="range" min="0.05" max="1" step="0.05" class="w-full accent-brand" :disabled="!referenceImage" />
              </label>
              <div class="mt-2.5 flex flex-wrap gap-1.5">
                <label class="inline-flex h-9 cursor-pointer items-center gap-1 rounded-control border border-line bg-surface px-2.5 text-[12px] font-semibold hover:bg-canvas">
                  <i class="bi bi-image" aria-hidden="true" />
                  เลือกภาพ
                  <input type="file" accept="image/*" class="hidden" @change="onReferenceFile" />
                </label>
                <AppButton size="sm" variant="secondary" :disabled="!canWrite || !referenceFile" :loading="saving" @click="saveReference">บันทึกเป็นภาพอ้างอิง</AppButton>
              </div>
              <p v-if="referenceName" class="mt-1.5 truncate text-[11px] text-ink-3">{{ referenceName }}</p>
            </section>

            <NudgeControls class="py-3.5" @move="shift" @despeckle="runDespeckle" />

            <section class="pt-3.5">
              <div class="mb-2 flex items-center justify-between">
                <h3 class="text-caption font-bold text-ink-2">จำนวนช่องสี</h3>
                <span class="text-[11px] font-semibold" :class="emptyCells > 0 ? 'text-warn' : 'text-ok-strong'">ว่าง {{ formatNumber(emptyCells) }}</span>
              </div>
              <div class="space-y-1.5">
                <div v-for="row in colorUsage" :key="row.color.id" class="flex items-center gap-2 text-caption">
                  <span class="h-3.5 w-3.5 shrink-0 rounded border border-ink-3/30" :style="{ backgroundColor: row.color.hex }" aria-hidden="true" />
                  <span class="font-mono text-[11px]">{{ row.color.code }}</span>
                  <span class="min-w-0 flex-1 truncate text-ink-3">{{ row.color.name_th }}</span>
                  <span class="tabular-nums text-ink-2">{{ formatNumber(row.count) }}</span>
                </div>
              </div>
            </section>
          </template>

          <!-- Tab 3: ประวัติ & Revisions -->
          <template v-else>
            <section class="space-y-3">
              <h3 class="text-caption font-bold text-ink-2">ประวัติการบันทึก</h3>
              <div class="flex flex-wrap gap-1.5">
                <AppButton size="sm" variant="secondary" @click="openRevisions">ดู revisions</AppButton>
                <AppButton size="sm" variant="secondary" :disabled="!dirty" :loading="saving" @click="revertUnsaved">ทิ้งการแก้ไขที่ยังไม่บันทึก</AppButton>
              </div>
              <p class="text-[11px] text-ink-3">แบบร่างสำรองอัตโนมัติ: {{ draftSavedAt ? formatDateTime(draftSavedAt) : 'ยังไม่มี' }}</p>
              <div v-if="showRevisions" class="border-t border-line pt-3">
                <div class="mb-1 flex items-center justify-between">
                  <span class="text-caption font-semibold text-ink-2">Revisions</span>
                  <AppButton size="sm" variant="text" @click="showRevisions = false">ปิด</AppButton>
                </div>
                <p v-if="revisions.length === 0" class="text-caption text-ink-3">ยังไม่มี revision</p>
                <ul v-else class="divide-y divide-line">
                  <li v-for="rev in revisions" :key="rev.id" class="flex flex-wrap items-center gap-2 py-2">
                    <span class="text-sm font-semibold">#{{ rev.revision_no }}</span>
                    <span class="text-caption text-ink-2">{{ formatDateTime(rev.created_at) }}</span>
                    <span class="text-caption text-ink-3">{{ rev.grid_width }}×{{ rev.grid_height }}</span>
                    <AppButton size="sm" variant="secondary" class="ml-auto" :loading="saving" :disabled="!canWrite" @click="restoreRevision(rev)">ย้อนกลับ</AppButton>
                  </li>
                </ul>
              </div>
            </section>
          </template>
        </div>
      </aside>
    </div>

    <!-- inspector sheet (mobile — ใช้เส้นคั่น divide-y แทน Card ซ้อน Card) -->
    <AppSheet v-model="inspectorOpen" title="ตัวเลือก" description="ภาพอ้างอิง · จำนวนช่อง · ข้อความ · ประวัติ">
      <div class="divide-y divide-line px-2">
        <section class="py-3 first:pt-1">
          <div class="flex items-center justify-between">
            <h3 class="text-caption font-bold text-ink-2">ขนาดพู่กัน</h3>
            <span class="text-caption font-semibold tabular-nums text-ink-1">{{ brushSize }}</span>
          </div>
          <p class="mt-1 text-[11px] text-ink-3">ปรับที่แถบแนวตั้งขอบซ้ายของผืนผ้าใบ</p>
          <button
            type="button"
            class="mt-2 flex w-full items-center justify-between rounded-control border border-line px-3 py-2 text-left"
            @click="toggleStylusOnly"
          >
            <span class="text-caption text-ink-1">ใช้ปากกาวาดเท่านั้น (นิ้วเลื่อนจอ)</span>
            <span
              class="rounded-full px-2 py-0.5 text-[11px] font-bold"
              :class="stylusOnly ? 'bg-brand text-white' : 'bg-canvas text-ink-2'"
            >
              {{ stylusOnly ? 'เปิด' : 'ปิด' }}
            </span>
          </button>
        </section>

        <NudgeControls class="py-3" @move="shift" @despeckle="runDespeckle" />

        <section class="py-3">
          <h3 class="mb-2 text-caption font-bold text-ink-2">ภาพอ้างอิง</h3>
          <label class="flex items-center gap-2 text-sm">
            <input v-model="showReference" type="checkbox" class="h-4 w-4" :disabled="!referenceImage" />
            แสดงภาพอ้างอิง
          </label>
          <label class="mt-1 flex items-center gap-2 text-caption text-ink-2">
            <span class="shrink-0 whitespace-nowrap">ความทึบ</span>
            <input v-model.number="referenceOpacity" type="range" min="0.05" max="1" step="0.05" class="w-full accent-brand" :disabled="!referenceImage" />
          </label>
          <div class="mt-2 flex flex-wrap gap-1.5">
            <label class="inline-flex h-9 cursor-pointer items-center gap-1 rounded-control border border-line bg-surface px-2 text-[12px] font-semibold hover:bg-canvas">
              <i class="bi bi-image" aria-hidden="true" />
              เลือกภาพ
              <input type="file" accept="image/*" class="hidden" @change="onReferenceFile" />
            </label>
            <AppButton size="sm" variant="secondary" :disabled="!referenceFile" :loading="saving" @click="saveReference">บันทึกเป็นภาพอ้างอิง</AppButton>
          </div>
          <p v-if="referenceName" class="mt-1 truncate text-[11px] text-ink-3">{{ referenceName }}</p>
        </section>

        <section class="py-3">
          <div class="mb-2 flex items-center justify-between">
            <h3 class="text-caption font-bold text-ink-2">จำนวนช่อง</h3>
            <span class="text-[11px]" :class="emptyCells > 0 ? 'text-warn' : 'text-ok-strong'">ว่าง {{ formatNumber(emptyCells) }}</span>
          </div>
          <div class="space-y-1">
            <div v-for="row in colorUsage" :key="row.color.id" class="flex items-center gap-2 text-caption">
              <span class="h-3.5 w-3.5 rounded border border-ink-3/30" :style="{ backgroundColor: row.color.hex }" aria-hidden="true" />
              <span class="font-mono text-[11px]">{{ row.color.code }}</span>
              <span class="min-w-0 flex-1 truncate text-ink-3">{{ row.color.name_th }}</span>
              <span class="tabular-nums text-ink-2">{{ formatNumber(row.count) }}</span>
            </div>
          </div>
        </section>

        <section v-if="showTextPanel" class="py-3">
          <h3 class="mb-2 text-caption font-bold text-ink-2">เพิ่มข้อความ</h3>
          <div class="space-y-2">
            <input v-model="textValue" class="field" placeholder="ข้อความ" />
            <label class="flex items-center gap-2 text-caption text-ink-2">
              ขนาด
              <input v-model.number="textSize" type="range" min="8" :max="gridH" class="w-full accent-brand" />
              <span class="w-8 text-right tabular-nums">{{ textSize }}</span>
            </label>
            <label class="flex items-center gap-2 text-sm">
              <input v-model="textBold" type="checkbox" class="h-4 w-4" /> ตัวหนา
            </label>
            <div class="flex gap-2">
              <AppButton size="sm" @click="applyText">วาดข้อความ</AppButton>
              <AppButton size="sm" variant="secondary" @click="showTextPanel = false">ปิด</AppButton>
            </div>
            <p class="text-[11px] text-ink-3">ใช้สีที่เลือกอยู่ · ผลลัพธ์เป็น 1 ขั้น undo</p>
          </div>
        </section>

        <section class="py-3 last:pb-1">
          <h3 class="mb-2 text-caption font-bold text-ink-2">ประวัติ</h3>
          <div class="flex flex-wrap gap-1.5">
            <AppButton size="sm" variant="secondary" @click="openRevisions">ดู revisions</AppButton>
            <AppButton size="sm" variant="secondary" :disabled="!dirty" :loading="saving" @click="revertUnsaved">ทิ้งการแก้ไขที่ยังไม่บันทึก</AppButton>
          </div>
          <p class="mt-1 text-[11px] text-ink-3">แบบร่างสำรองอัตโนมัติ: {{ draftSavedAt ? formatDateTime(draftSavedAt) : 'ยังไม่มี' }}</p>
          <div v-if="showRevisions" class="mt-3 border-t border-line pt-2">
            <div class="mb-1 flex items-center justify-between">
              <span class="text-caption font-semibold text-ink-2">Revisions</span>
              <AppButton size="sm" variant="text" @click="showRevisions = false">ปิด</AppButton>
            </div>
            <p v-if="revisions.length === 0" class="text-caption text-ink-3">ยังไม่มี revision</p>
            <ul v-else class="divide-y divide-line">
              <li v-for="rev in revisions" :key="rev.id" class="flex flex-wrap items-center gap-2 py-2">
                <span class="text-sm font-semibold">#{{ rev.revision_no }}</span>
                <span class="text-caption text-ink-2">{{ formatDateTime(rev.created_at) }}</span>
                <span class="text-caption text-ink-3">{{ rev.grid_width }}×{{ rev.grid_height }}</span>
                <AppButton size="sm" variant="secondary" class="ml-auto" :loading="saving" @click="restoreRevision(rev)">ย้อนกลับ</AppButton>
              </li>
            </ul>
          </div>
        </section>
      </div>
    </AppSheet>
  </div>
</template>
