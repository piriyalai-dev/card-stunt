<script setup lang="ts">
/**
 * 📦 ส่งออกไฟล์ (Export Hub) — รวมทุกการส่งออกของงานไว้ที่เดียว
 *
 * 1. ส่งออกเอกสาร & ภาพกริด (Async Worker): CSV ตารางรวม / ZIP ภาพกริด
 * 2. ใบโค้ดรายคน & แผ่นรวมภาพ A4 — เลือก/ลากจัดลำดับโค้ดร่วมกัน (12 โค้ด/หน้า)
 *    แล้วค่อยส่งเข้า Worker
 * 3. ส่งออก Excel ตำแหน่ง/ฝ่าย (รวมจาก PositionExportView เดิม — ผูก eventId อัตโนมัติ)
 * 4. ส่งออก Excel ไซส์เสื้อทั้งงาน — ชีทเดียว รวมทุกแถวที่นั่ง + สรุปรายแถว/สรุปรวม
 * 5. ประวัติการส่งออก (poll อัตโนมัติจนเสร็จ พร้อมดาวน์โหลด/ลองใหม่)
 */
import { computed, onMounted, onUnmounted, reactive, ref, watch } from 'vue'
import { useRoute } from 'vue-router'
import ExportDownloadAction, { type DownloadState } from '@/components/exports/ExportDownloadAction.vue'
import PixelIcon from '@/components/pixel/PixelIcon.vue'
import PixelSheet from '@/components/pixel/PixelSheet.vue'
import PixelTitle from '@/components/pixel/PixelTitle.vue'
import { useEventContext } from '@/composables/eventContext'
import {
  buildPositionExportCategories,
  DEFAULT_EXPORT_FIELD_IDS,
  type ExportCategory,
  type ExportField,
} from '@/constants/positionExportFields'
import { STUNT_STATUS } from '@/constants/status'
import { errorMessage, formatDateTime, naturalSortBy } from '@/lib/format'
import { exportBadgesPdf } from '@/services/badges'
import * as exportsService from '@/services/exports'
import { listGrade, listLevels } from '@/services/pirivoiceUsers'
import { exportPositionsXlsx, exportSeatChecklistXlsx, listEventPositions } from '@/services/positions'
import { exportShirtSizesXlsx } from '@/services/shirtSizes'
import * as standsService from '@/services/stands'
import * as stuntsService from '@/services/stunts'
import type {
  ExportFormat,
  ExportJob,
  ExportStatus,
  PdfColorMode,
  PositionOut,
  StandOut,
  StuntOut,
} from '@/types/domain'

const route = useRoute()
const ctx = useEventContext()
const event = ctx?.event

type DocKind = ExportFormat | 'checklist' | 'positions' | 'shirts' | 'badges'
type PrintTab = 'pick' | 'order'

const DOC_OPTIONS: Array<{
  value: DocKind
  label: string
  icon: string
  description: string
}> = [
  {
    value: 'pdf',
    label: 'ใบโค้ดรายคน · PDF',
    icon: 'book',
    description: 'ใบโค้ดรายคน 3×4 · ใช้รายการโค้ดและลำดับเดียวกับแผ่นรวมภาพ · 12 โค้ด/แผ่นต่อคน',
  },
  {
    value: 'scene_pdf',
    label: 'ใบโค้ดรายภาพ · PDF',
    icon: 'grid',
    description: 'รวมโค้ดของคนที่ลงชื่อในแต่ละฉาก · 12 ที่นั่ง/แผ่น · พิมพ์สี',
  },
  {
    value: 'sheet',
    label: 'แผ่นรวมภาพ · PDF',
    icon: 'image',
    description: 'แผ่นรวมภาพโค้ด 2×6 · 12 โค้ด/หน้า · ใช้รายการโค้ดและลำดับเดียวกับใบโค้ดรายคน',
  },
  {
    value: 'csv',
    label: 'ตารางรวม · CSV',
    icon: 'list',
    description: 'ตารางรวมข้อมูลโค้ดทั้งหมด · เลือกขอบเขตทั้งงานหรือรายแสตน',
  },
  {
    value: 'zip',
    label: 'ภาพกริด · ZIP',
    icon: 'grid',
    description: 'ภาพกริดทุกฉากในรูปแบบ ZIP · เลือกขอบเขตทั้งงานหรือรายแสตน',
  },
  {
    value: 'checklist',
    label: 'ใบเช็กชื่อเปล่า',
    icon: 'print',
    description: 'Excel จากผังที่นั่ง · 1 ชีตต่อหลัก · ช่องเช็กชื่อ 6 ช่อง · พร้อมพิมพ์ A4 แนวนอน',
  },
  {
    value: 'positions',
    label: 'หน้าที่รายห้อง',
    icon: 'people',
    description: 'Excel ตำแหน่ง/ฝ่ายรายห้อง · คอลัมน์ตำแหน่ง/ฝ่ายเป็นข้อความรวม',
  },
  {
    value: 'shirts',
    label: 'ไซส์เสื้อรายแถว',
    icon: 'list',
    description: 'ทั้งงาน ทุกระดับชั้น · ชีทเดียวรวมทุกแถว · สรุปไซส์รายแถว + สรุปรวมท้ายชีท',
  },
  {
    value: 'badges',
    label: 'ป้ายชื่อ · PDF',
    icon: 'flag',
    description: '1 ป้าย = 1 หน้า (A4 แนวนอน) · รหัสตำแหน่งแบบ pixel · ชื่อ ชั้น เลขที่จาก PIRIvoice',
  },
]

function initialDocKind(): DocKind {
  if (route.hash === '#shirt-sizes-export') return 'shirts'
  if (typeof route.query.room === 'string' && route.query.room) return 'badges'
  if (typeof route.query.doc === 'string' && DOC_OPTIONS.some((doc) => doc.value === route.query.doc)) {
    return route.query.doc as DocKind
  }
  if (typeof route.query.level === 'string' && route.query.level) return 'positions'
  return 'pdf'
}

const docKind = ref<DocKind>(initialDocKind())
const printTab = ref<PrintTab>('pick')
const summaryOpen = ref(false)
const historyOpen = ref(false)
const setPrintOpen = ref(false)
const moveTargetId = ref<number | null>(null)
const moveTargetPosition = ref<number | ''>(1)
const moveError = ref('')
const sheetUndo = ref<number[] | null>(null)

const stands = ref<StandOut[]>([])
const jobs = ref<ExportJob[]>([])
const loading = ref(true)
const error = ref('')
const actionError = ref('')
const message = ref('')

// ── async exports ──────────────────────────────────────────────────
const exportStandId = ref<number | null>(null)
const creating = ref<ExportFormat | null>(null)
const downloadStates = reactive(new Map<number, DownloadState>())
const downloadControllers = new Map<number, AbortController>()
const seatPdfColorMode = ref<PdfColorMode>('color')

// ── ใบโค้ดรายคน & แผ่นรวมภาพ A4 (เลือก + จัดลำดับโค้ดร่วมกัน) ─────────
const SHEET_CODES_PER_PAGE = 12 // ใบโค้ดรายคน 3×4 · แผ่นรวมภาพ 2×6 (12/หน้า)
const sheetStunts = ref<StuntOut[]>([])
const sheetSelectedIds = ref<number[]>([])
const sheetQuery = ref('')
const sheetLoading = ref(true)
const sheetError = ref('')
const sheetDraggingId = ref<number | null>(null)
let sheetPrefilled = false

// ── position Excel export ──────────────────────────────────────────
const levels = ref<string[]>([])
const selectedLevel = ref<string | null>(null)
const selectedFields = ref<string[]>([...DEFAULT_EXPORT_FIELD_IDS])
const posLoading = ref(false)
const posError = ref('')
const exportingXlsx = ref(false)
const checklistStandId = ref<number | null>(null)
const exportingChecklist = ref(false)

// ── badge PDF (ป้ายชื่อ A4 แนวนอน) ────────────────────────────────
const badgePositions = ref<PositionOut[]>([])
const badgeRooms = ref<string[]>([])
const badgeRoom = ref('')
const badgeSelectedPositions = ref<number[]>([])
const badgeLoading = ref(false)
const badgeRoomsLoading = ref(false)
const badgeExporting = ref(false)
const badgeError = ref('')
let badgePrefilled = false

// ── shirt size Excel export (ทั้งงาน) ──────────────────────────────
const shirtExporting = ref(false)
const shirtError = ref('')

const STATUS_META: Record<ExportStatus, { label: string; className: string }> = {
  queued: { label: 'รอคิว', className: 'bg-canvas text-ink-2 border-line' },
  running: { label: 'กำลังสร้าง', className: 'bg-warn-soft text-warn border-warn/30' },
  done: { label: 'เสร็จ', className: 'bg-ok-soft text-ok-strong border-ok-line' },
  failed: { label: 'ล้มเหลว', className: 'bg-danger-soft text-danger border-danger/30' },
}

const FORMAT_LABEL: Record<ExportFormat, string> = {
  pdf: 'ใบโค้ดรายคน (A4 PDF)',
  sheet: 'แผ่นรวมภาพโค้ด (A4 PDF)',
  scene_pdf: 'ใบโค้ดรายภาพ (A4 PDF)',
  csv: 'CSV ตารางรวม',
  zip: 'ZIP ภาพกริดทุกฉาก',
}

const standName = computed(() => {
  const map = new Map(stands.value.map((s) => [s.id, s.name]))
  return (id: number | null) => (id === null ? 'ทั้งงาน' : map.get(id) ?? `stand #${id}`)
})

const hasActiveJobs = computed(() =>
  jobs.value.some((j) => j.status === 'queued' || j.status === 'running'),
)

const sortedLevels = computed(() => naturalSortBy(levels.value, (l) => l))
const categories = computed<ExportCategory[]>(() => buildPositionExportCategories())
const fieldLabels = computed(() => {
  const map = new Map<string, string>()
  for (const category of categories.value) {
    for (const field of category.fields) map.set(field.id, field.label)
  }
  return map
})

// ── ใบโค้ด/แผ่นรวมภาพ: pool / ลำดับที่เลือก ────────────────────────
const sheetById = computed(() => new Map(sheetStunts.value.map((s) => [s.id, s])))

const sheetPool = computed(() => {
  const standIds = new Set(stands.value.map((s) => s.id))
  return sheetStunts.value
    .filter((s) => standIds.has(s.stand_id))
    .filter((s) => (exportStandId.value ? s.stand_id === exportStandId.value : true))
    .sort((a, b) => a.order_index - b.order_index || a.id - b.id)
})

const sheetFilteredPool = computed(() => {
  const q = sheetQuery.value.trim().toLowerCase()
  if (!q) return sheetPool.value
  return sheetPool.value.filter(
    (s) => s.code.toLowerCase().includes(q) || s.title.toLowerCase().includes(q),
  )
})

const sheetSelected = computed(() =>
  sheetSelectedIds.value
    .map((id) => sheetById.value.get(id))
    .filter((s): s is StuntOut => s !== undefined),
)

const sheetPageCount = computed(() =>
  Math.ceil(sheetSelectedIds.value.length / SHEET_CODES_PER_PAGE),
)

const isSceneDoc = computed(() =>
  docKind.value === 'pdf' || docKind.value === 'sheet' || docKind.value === 'scene_pdf',
)
const currentDoc = computed(
  () => DOC_OPTIONS.find((doc) => doc.value === docKind.value) ?? DOC_OPTIONS[0]!,
)
const draftSelectedCount = computed(
  () => sheetSelected.value.filter((stunt) => stunt.status !== 'published').length,
)

const sheetDisabledReason = computed(() => {
  if (sheetLoading.value) return 'กำลังโหลดรายการฉาก…'
  if (sheetError.value) return 'โหลดรายการฉากไม่สำเร็จ'
  if (sheetPool.value.length === 0) return 'ยังไม่มีโค้ดให้เลือก'
  if (sheetSelectedIds.value.length === 0) return 'เลือกอย่างน้อย 1 ฉากก่อนสร้างไฟล์'
  if (creating.value) return 'กำลังสร้างไฟล์…'
  return ''
})

const checklistDisabledReason = computed(() => {
  if (loading.value) return 'กำลังโหลดแสตน…'
  if (exportingChecklist.value) return 'กำลังสร้างไฟล์…'
  if (checklistStandId.value === null) return error.value ? 'โหลดแสตนไม่สำเร็จ' : 'ยังไม่มีแสตน'
  return ''
})

const positionsDisabledReason = computed(() => {
  if (posLoading.value) return 'กำลังโหลดระดับชั้น…'
  if (exportingXlsx.value) return 'กำลังสร้างไฟล์…'
  if (!selectedLevel.value) return 'เลือกระดับชั้นก่อน'
  if (selectedFields.value.length === 0) return 'เลือกอย่างน้อย 1 คอลัมน์'
  return ''
})

const shirtsDisabledReason = computed(() => (shirtExporting.value ? 'กำลังสร้างไฟล์…' : ''))

const badgesDisabledReason = computed(() => {
  if (badgeExporting.value) return 'กำลังสร้างไฟล์…'
  if (!selectedLevel.value) return 'เลือกระดับชั้นก่อน'
  if (badgeLoading.value) return 'กำลังโหลดตำแหน่ง…'
  if (badgeRoomsLoading.value) return 'กำลังโหลดห้อง…'
  return ''
})

const docDisabledReason = computed(() => {
  if (isSceneDoc.value) return sheetDisabledReason.value
  if (docKind.value === 'csv' || docKind.value === 'zip') {
    return creating.value ? 'กำลังสร้างไฟล์…' : ''
  }
  if (docKind.value === 'checklist') return checklistDisabledReason.value
  if (docKind.value === 'positions') return positionsDisabledReason.value
  if (docKind.value === 'shirts') return shirtsDisabledReason.value
  return badgesDisabledReason.value
})

const summaryBusy = computed(
  () =>
    creating.value !== null ||
    exportingChecklist.value ||
    exportingXlsx.value ||
    shirtExporting.value ||
    badgeExporting.value,
)

const activeDocError = computed(() => {
  if (error.value) return error.value
  if (isSceneDoc.value) {
    return actionError.value || sheetError.value
  }
  if (docKind.value === 'shirts') return shirtError.value
  if (docKind.value === 'badges') return badgeError.value
  return actionError.value
})

const summaryActionLabel = computed(() => {
  switch (docKind.value) {
    case 'pdf': return 'สร้างใบโค้ดรายคน PDF'
    case 'sheet': return 'สร้างแผ่นรวมภาพโค้ด PDF'
    case 'scene_pdf': return 'สร้างใบโค้ดรายภาพ PDF'
    case 'csv': return FORMAT_LABEL.csv
    case 'zip': return FORMAT_LABEL.zip
    case 'checklist': return 'ดาวน์โหลด Excel'
    case 'positions': return 'สร้างไฟล์ Excel'
    case 'shirts': return 'สร้าง Excel ไซส์เสื้อ'
    default: return 'สร้าง PDF ป้ายชื่อ'
  }
})

const summaryActionIcon = computed(() => {
  switch (docKind.value) {
    case 'pdf': return 'book'
    case 'sheet': return 'image'
    case 'scene_pdf': return 'grid'
    case 'csv': return 'list'
    case 'zip': return 'grid'
    case 'checklist': return 'print'
    case 'positions': return 'grid'
    case 'shirts': return 'list'
    default: return 'flag'
  }
})

const summaryHeading = computed(() => {
  if (docKind.value === 'pdf' || docKind.value === 'sheet') return `ประมาณ ${sheetPageCount.value} หน้า`
  return currentDoc.value.label
})

const summaryDetail = computed(() => {
  switch (docKind.value) {
    case 'pdf':
      return `${sheetSelectedIds.value.length} ฉาก · ${sheetPageCount.value} หน้า/คน · 12 โค้ด/แผ่น (3×4) · โหมดสี ${seatPdfColorMode.value === 'monochrome' ? 'ขาวดำ' : 'สี'}`
    case 'sheet':
      return `${sheetSelectedIds.value.length} ฉาก · 12 ภาพ/หน้า (2×6)`
    case 'scene_pdf':
      return `${sheetSelectedIds.value.length} ฉาก · 12 ที่นั่ง/แผ่น (3×4) · พิมพ์สี`
    case 'csv':
    case 'zip':
      return `ขอบเขต ${standName.value(exportStandId.value)}`
    case 'checklist':
      return `แสตน ${standName.value(checklistStandId.value)} · 1 ชีตต่อหลัก`
    case 'positions':
      return `ระดับชั้น ${selectedLevel.value ?? '—'} · ${selectedFields.value.length} คอลัมน์`
    case 'shirts':
      return 'ทั้งงาน · ทุกระดับชั้น'
    default:
      return `ระดับ ${selectedLevel.value ?? '—'} · ${badgeRoom.value || 'ทุกห้อง'} · ${
        badgeSelectedPositions.value.length
          ? `${badgeSelectedPositions.value.length} ตำแหน่ง`
          : 'ทุกคน'
      }`
  }
})

const summaryCodesText = computed(() => {
  if (isSceneDoc.value) {
    return sheetSelected.value.map((stunt) => stunt.code).join(' → ') || 'ยังไม่ได้เลือกฉาก'
  }
  if (docKind.value === 'positions') {
    return selectedFields.value.map((id) => fieldLabels.value.get(id) ?? id).join(' → ')
      || 'ยังไม่ได้เลือกคอลัมน์'
  }
  if (docKind.value === 'badges') {
    if (!badgeSelectedPositions.value.length) return 'ทุกคน'
    const names = badgePositions.value
      .filter((position) => badgeSelectedPositions.value.includes(position.id))
      .map((position) => position.name)
    return names.join(' · ')
  }
  return ''
})

const moveTarget = computed(
  () => sheetSelected.value.find((stunt) => stunt.id === moveTargetId.value) ?? null,
)
const moveSheetOpen = computed({
  get: () => moveTargetId.value !== null,
  set: (open: boolean) => {
    if (!open) {
      moveTargetId.value = null
      moveError.value = ''
    }
  },
})
const moveTitle = computed(() => (moveTarget.value ? `จัดลำดับ ${moveTarget.value.code}` : 'จัดลำดับ'))
const moveTargetIndex = computed(() =>
  moveTarget.value ? sheetSelectedIds.value.indexOf(moveTarget.value.id) : -1,
)

function statusPillClass(status: ExportStatus): string {
  if (status === 'running') return 'warn'
  if (status === 'done') return 'yes'
  if (status === 'failed') return 'fail'
  return ''
}

let pollTimer: number | null = null

async function load(): Promise<void> {
  if (!event?.value) return
  loading.value = true
  error.value = ''
  try {
    const eventId = event.value.id
    const [standList, jobList] = await Promise.all([
      standsService.listStands(eventId),
      exportsService.listExports(eventId),
    ])
    stands.value = standList
    if (!standList.some((stand) => stand.id === checklistStandId.value)) {
      checklistStandId.value = standList[0]?.id ?? null
    }
    jobs.value = jobList
    if (hasActiveJobs.value) startPolling()
  } catch (e) {
    error.value = errorMessage(e)
  } finally {
    loading.value = false
    maybePrefillSheet()
  }
}

async function loadSheetStunts(): Promise<void> {
  if (!event?.value) {
    sheetLoading.value = false
    return
  }
  sheetLoading.value = true
  sheetError.value = ''
  try {
    sheetStunts.value = await stuntsService.listStunts(event.value.id)
  } catch (e) {
    sheetStunts.value = []
    sheetError.value = errorMessage(e)
  } finally {
    sheetLoading.value = false
    maybePrefillSheet()
  }
}

/** ค่าเริ่มต้น = ลำดับจาก job ล่าสุดที่มี sheet_stunt_ids
 *  ถ้ายังไม่มี ใช้โค้ดหลักทั้งหมด */
function applySheetDefault(): void {
  const poolIds = new Set(sheetPool.value.map((s) => s.id))
  const lastSelectedJob = jobs.value.find(
    (j) => (j.sheet_stunt_ids?.length ?? 0) > 0,
  )
  const remembered = (lastSelectedJob?.sheet_stunt_ids ?? []).filter((id) => poolIds.has(id))
  sheetSelectedIds.value = remembered.length
    ? remembered
    : sheetPool.value.filter((s) => s.is_main).map((s) => s.id)
}

function maybePrefillSheet(): void {
  if (sheetPrefilled || loading.value || sheetLoading.value || sheetError.value) return
  applySheetDefault()
  sheetPrefilled = true
}

function rememberSheetOrder(): void {
  sheetUndo.value = [...sheetSelectedIds.value]
}

function undoSheet(): void {
  if (!sheetUndo.value) return
  sheetSelectedIds.value = [...sheetUndo.value]
  sheetUndo.value = null
  setPrintOpen.value = false
}

function toggleSheetCode(id: number): void {
  rememberSheetOrder()
  sheetSelectedIds.value = sheetSelectedIds.value.includes(id)
    ? sheetSelectedIds.value.filter((item) => item !== id)
    : [...sheetSelectedIds.value, id]
}

function removeSheetCode(id: number): void {
  rememberSheetOrder()
  sheetSelectedIds.value = sheetSelectedIds.value.filter((item) => item !== id)
}

function moveSheet(index: number, delta: number): void {
  const next = [...sheetSelectedIds.value]
  const target = index + delta
  if (target < 0 || target >= next.length) return
  const a = next[index]
  const b = next[target]
  if (a === undefined || b === undefined) return
  rememberSheetOrder()
  next[index] = b
  next[target] = a
  sheetSelectedIds.value = next
}

function placeSheetCode(id: number, destination: number): void {
  const current = sheetSelectedIds.value
  const fromIndex = current.indexOf(id)
  if (fromIndex < 0) return
  const target = Math.max(0, Math.min(current.length - 1, destination - 1))
  if (target === fromIndex) {
    moveTargetId.value = null
    return
  }
  rememberSheetOrder()
  const next = current.filter((item) => item !== id)
  next.splice(target, 0, id)
  sheetSelectedIds.value = next
  moveTargetId.value = null
  moveError.value = ''
}

function openMoveSheet(id: number): void {
  const index = sheetSelectedIds.value.indexOf(id)
  if (index < 0) return
  moveTargetId.value = id
  moveTargetPosition.value = index + 1
  moveError.value = ''
}

function moveTargetTo(destination: number): void {
  if (!moveTarget.value) return
  placeSheetCode(moveTarget.value.id, destination)
}

function moveTargetStep(delta: -1 | 1): void {
  if (!moveTarget.value) return
  moveSheet(moveTargetIndex.value, delta)
  moveTargetId.value = null
  moveError.value = ''
}

function submitMoveTarget(): void {
  if (!moveTarget.value) return
  const destination = Number(moveTargetPosition.value)
  if (
    !Number.isInteger(destination)
    || destination < 1
    || destination > sheetSelectedIds.value.length
  ) {
    moveError.value = `ลำดับต้องอยู่ระหว่าง 1 ถึง ${sheetSelectedIds.value.length}`
    return
  }
  moveTargetTo(destination)
}

function removeMoveTarget(): void {
  if (!moveTarget.value) return
  const id = moveTarget.value.id
  moveTargetId.value = null
  removeSheetCode(id)
}

function selectAllSheetCodes(): void {
  const selected = new Set(sheetSelectedIds.value)
  const next = [...sheetSelectedIds.value]
  for (const stunt of sheetFilteredPool.value) {
    if (!selected.has(stunt.id)) next.push(stunt.id)
  }
  if (next.length !== sheetSelectedIds.value.length) rememberSheetOrder()
  sheetSelectedIds.value = next
  setPrintOpen.value = false
}

function clearSheet(): void {
  if (sheetSelectedIds.value.length > 0) rememberSheetOrder()
  sheetSelectedIds.value = []
  setPrintOpen.value = false
}

function resetSheetMain(): void {
  rememberSheetOrder()
  sheetSelectedIds.value = sheetPool.value.filter((s) => s.is_main).map((s) => s.id)
  setPrintOpen.value = false
}

function onSheetDragStart(id: number): void {
  sheetDraggingId.value = id
}

function onSheetDrop(targetId: number): void {
  const from = sheetDraggingId.value
  sheetDraggingId.value = null
  if (from === null || from === targetId) return
  const ids = [...sheetSelectedIds.value]
  const fromIndex = ids.indexOf(from)
  const toIndex = ids.indexOf(targetId)
  if (fromIndex < 0 || toIndex < 0) return
  rememberSheetOrder()
  const [moved] = ids.splice(fromIndex, 1)
  if (moved === undefined) return
  ids.splice(toIndex, 0, moved)
  sheetSelectedIds.value = ids
}

async function loadPositionExportData(): Promise<void> {
  posLoading.value = true
  posError.value = ''
  try {
    levels.value = await listLevels()
    const qLevel = typeof route.query.level === 'string' ? route.query.level : ''
    selectedLevel.value =
      (qLevel && levels.value.includes(qLevel) ? qLevel : null) ??
      naturalSortBy(levels.value, (l) => l)[0] ??
      null
  } catch (e) {
    posError.value = errorMessage(e)
  } finally {
    posLoading.value = false
  }
}

function startPolling(): void {
  if (pollTimer) return
  pollTimer = window.setInterval(() => void pollJobs(), 2500)
}

function stopPolling(): void {
  if (!pollTimer) return
  window.clearInterval(pollTimer)
  pollTimer = null
}

async function pollJobs(): Promise<void> {
  const active = jobs.value.filter((j) => j.status === 'queued' || j.status === 'running')
  if (active.length === 0) {
    stopPolling()
    return
  }
  try {
    const updated = await Promise.all(active.map((j) => exportsService.getExport(j.id)))
    const byId = new Map(updated.map((j) => [j.id, j]))
    jobs.value = jobs.value.map((j) => byId.get(j.id) ?? j)
    if (!hasActiveJobs.value) stopPolling()
  } catch {
    // poll ล้มชั่วคราว — รอบหน้าลองใหม่
  }
}

async function createExport(
  format: ExportFormat,
  extra: { stunt_ids?: number[]; pdf_color_mode?: PdfColorMode } = {},
): Promise<boolean> {
  if (!event?.value) return false
  creating.value = format
  actionError.value = ''
  message.value = ''
  try {
    const job = await exportsService.createExport(event.value.id, {
      format,
      stand_id: exportStandId.value,
      scope: exportStandId.value ? 'stand' : 'event',
      ...extra,
    })
    jobs.value = [job, ...jobs.value]
    message.value = `สั่งสร้าง ${FORMAT_LABEL[format]} แล้ว — รอ Worker สร้างไฟล์`
    startPolling()
    return true
  } catch (e) {
    actionError.value = errorMessage(e)
    return false
  } finally {
    creating.value = null
  }
}

async function createSceneDoc(format: 'pdf' | 'sheet' | 'scene_pdf'): Promise<boolean> {
  if (sheetSelectedIds.value.length === 0) {
    actionError.value = 'เลือกอย่างน้อย 1 ฉากก่อนสร้างไฟล์'
    return false
  }
  return createExport(format, {
    stunt_ids: [...sheetSelectedIds.value],
    ...(format === 'pdf' ? { pdf_color_mode: seatPdfColorMode.value } : {}),
  })
}

async function retry(job: ExportJob): Promise<void> {
  actionError.value = ''
  try {
    const updated = await exportsService.retryExport(job.id)
    jobs.value = jobs.value.map((j) => (j.id === job.id ? updated : j))
    startPolling()
  } catch (e) {
    actionError.value = errorMessage(e)
  }
}

async function download(job: ExportJob): Promise<void> {
  if (downloadControllers.has(job.id)) return

  const controller = new AbortController()
  downloadControllers.set(job.id, controller)
  downloadStates.set(job.id, { status: 'preparing' })
  try {
    await exportsService.openExportDownload(job.id, controller.signal)
    downloadStates.set(job.id, { status: 'handed-off' })
  } catch (e) {
    if (controller.signal.aborted) return
    downloadStates.set(job.id, {
      status: 'failed',
      error: `เปิดดาวน์โหลดไม่สำเร็จ · ${errorMessage(e)}`,
    })
  } finally {
    downloadControllers.delete(job.id)
  }
}

// ── Excel position helpers ─────────────────────────────────────────
function isSelected(field: ExportField): boolean {
  return selectedFields.value.includes(field.id)
}

function toggleField(field: ExportField): void {
  selectedFields.value = isSelected(field)
    ? selectedFields.value.filter((id) => id !== field.id)
    : [...selectedFields.value, field.id]
}

function removeField(id: string): void {
  selectedFields.value = selectedFields.value.filter((f) => f !== id)
}

function moveField(index: number, delta: number): void {
  const next = [...selectedFields.value]
  const target = index + delta
  if (target < 0 || target >= next.length) return
  const a = next[index]
  const b = next[target]
  if (a === undefined || b === undefined) return
  next[index] = b
  next[target] = a
  selectedFields.value = next
}

function clearAllFields(): void {
  selectedFields.value = []
}

function localDateStamp(): string {
  const now = new Date()
  return `${now.getFullYear()}${String(now.getMonth() + 1).padStart(2, '0')}${String(now.getDate()).padStart(2, '0')}`
}

async function handleExportPositions(): Promise<boolean> {
  if (!event?.value || !selectedLevel.value) {
    actionError.value = 'กรุณาเลือกระดับชั้น'
    return false
  }
  if (selectedFields.value.length === 0) {
    actionError.value = 'กรุณาเลือกอย่างน้อย 1 คอลัมน์'
    return false
  }
  exportingXlsx.value = true
  actionError.value = ''
  message.value = ''
  try {
    const blob = await exportPositionsXlsx(
      event.value.id,
      selectedLevel.value,
      selectedFields.value,
    )
    const safeEvent = (event.value.slug || `event-${event.value.id}`).replace(/[/\\:*?"<>|]/g, '-')
    const safeLevel = selectedLevel.value.replace(/[/\\:*?"<>|]/g, '-')
    exportsService.saveBlob(blob, `positions-${safeEvent}-${safeLevel}-${localDateStamp()}.xlsx`)
    message.value = 'สร้างไฟล์ Excel ตำแหน่ง/ฝ่ายแล้ว'
    return true
  } catch (e) {
    actionError.value = errorMessage(e)
    return false
  } finally {
    exportingXlsx.value = false
  }
}

async function handleExportSeatChecklist(): Promise<boolean> {
  const currentEvent = event?.value
  const standId = checklistStandId.value
  if (!currentEvent || standId === null) return false

  exportingChecklist.value = true
  actionError.value = ''
  message.value = ''
  try {
    const blob = await exportSeatChecklistXlsx(currentEvent.id, standId)
    exportsService.saveBlob(blob, `seat-checklist-${currentEvent.slug}-${standId}-${localDateStamp()}.xlsx`)
    message.value = 'สร้างไฟล์ Excel ใบเช็กชื่อแยกตามหลักแล้ว'
    return true
  } catch (e) {
    actionError.value = errorMessage(e)
    return false
  } finally {
    exportingChecklist.value = false
  }
}

// ── shirt size Excel export (ทั้งงาน) ──────────────────────────────
async function handleExportShirtSizes(): Promise<boolean> {
  if (!event?.value) return false
  shirtExporting.value = true
  shirtError.value = ''
  message.value = ''
  try {
    const blob = await exportShirtSizesXlsx(event.value.id)
    const safeEvent = (event.value.slug || `event-${event.value.id}`)
      .replace(/[/\\:*?"<>|]/g, '-')
    exportsService.saveBlob(
      blob,
      `shirt-sizes-${safeEvent}-${localDateStamp()}.xlsx`,
    )
    message.value = 'สร้างไฟล์ Excel ไซส์เสื้อแล้ว'
    return true
  } catch (e) {
    shirtError.value = errorMessage(e)
    return false
  } finally {
    shirtExporting.value = false
  }
}

// ── badge PDF helpers ───────────────────────────────────────────────
function toggleBadgePosition(id: number): void {
  badgeSelectedPositions.value = badgeSelectedPositions.value.includes(id)
    ? badgeSelectedPositions.value.filter((item) => item !== id)
    : [...badgeSelectedPositions.value, id]
}

async function loadBadgePositions(): Promise<void> {
  if (!event?.value) return
  badgeLoading.value = true
  badgeError.value = ''
  try {
    const positions = await listEventPositions(event.value.id)
    badgePositions.value = positions
    const seated = positions.find((position) => position.system_key === 'seated')
    const reserve = positions.find((position) => position.system_key === 'reserve')
    badgeSelectedPositions.value = [seated?.id, reserve?.id].filter(
      (id): id is number => typeof id === 'number',
    )
  } catch (e) {
    badgeError.value = errorMessage(e)
  } finally {
    badgeLoading.value = false
  }
}

async function loadBadgeRooms(level: string): Promise<void> {
  badgeRoomsLoading.value = true
  try {
    const grade = await listGrade(level)
    badgeRooms.value = naturalSortBy(grade.rooms, (room) => room.room_code)
      .map((room) => room.room_code)

    const wanted = typeof route.query.room === 'string' ? route.query.room : ''
    if (!badgePrefilled && wanted && badgeRooms.value.includes(wanted)) {
      badgeRoom.value = wanted
    }
    if (badgeRoom.value && !badgeRooms.value.includes(badgeRoom.value)) {
      badgeRoom.value = ''
    }
    badgePrefilled = true
  } catch {
    badgeRooms.value = []
  } finally {
    badgeRoomsLoading.value = false
  }
}

async function handleBadgeExport(): Promise<boolean> {
  if (!event?.value || !selectedLevel.value) {
    badgeError.value = 'กรุณาเลือกระดับชั้น'
    return false
  }
  badgeExporting.value = true
  badgeError.value = ''
  message.value = ''
  try {
    const blob = await exportBadgesPdf(event.value.id, {
      level: selectedLevel.value,
      room_codes: badgeRoom.value ? [badgeRoom.value] : [],
      position_ids: badgeSelectedPositions.value,
    })
    const safeEvent = (event.value.slug || `event-${event.value.id}`)
      .replace(/[/\\:*?"<>|]/g, '-')
    const safeLevel = selectedLevel.value.replace(/[/\\:*?"<>|]/g, '-')
    const safeRoom = badgeRoom.value
      ? `-${badgeRoom.value.replace(/[/\\:*?"<>|]/g, '-')}`
      : ''
    exportsService.saveBlob(
      blob,
      `badges-${safeEvent}-${safeLevel}${safeRoom}-${localDateStamp()}.pdf`,
    )
    message.value = 'สร้าง PDF ป้ายชื่อแล้ว'
    return true
  } catch (e) {
    badgeError.value = errorMessage(e)
    return false
  } finally {
    badgeExporting.value = false
  }
}

async function runSummaryAction(): Promise<void> {
  if (summaryBusy.value) return
  let ok = false
  switch (docKind.value) {
    case 'pdf':
    case 'sheet':
    case 'scene_pdf':
      ok = await createSceneDoc(docKind.value)
      break
    case 'csv':
    case 'zip':
      ok = await createExport(docKind.value)
      break
    case 'checklist':
      ok = await handleExportSeatChecklist()
      break
    case 'positions':
      ok = await handleExportPositions()
      break
    case 'shirts':
      ok = await handleExportShirtSizes()
      break
    case 'badges':
      ok = await handleBadgeExport()
      break
  }
  if (ok) summaryOpen.value = false
}

watch(exportStandId, () => {
  if (!sheetPrefilled) return
  const poolIds = new Set(sheetPool.value.map((s) => s.id))
  const kept = sheetSelectedIds.value.filter((id) => poolIds.has(id))
  sheetUndo.value = null
  sheetSelectedIds.value = kept.length
    ? kept
    : sheetPool.value.filter((s) => s.is_main).map((s) => s.id)
})

watch(selectedLevel, (level) => {
  if (level) void loadBadgeRooms(level)
})

watch(
  () => route.hash,
  (hash) => {
    if (hash === '#shirt-sizes-export') docKind.value = 'shirts'
  },
)

onMounted(() => {
  void load()
  void loadSheetStunts()
  void loadPositionExportData()
  void loadBadgePositions()
})
onUnmounted(() => {
  stopPolling()
  for (const controller of downloadControllers.values()) controller.abort()
})
</script>

<template>
  <div v-if="event" id="shirt-sizes-export" class="pixel-ref exports-page">
    <PixelTitle title="พิมพ์และส่งออก">
      <template #actions>
        <button type="button" class="text" @click="historyOpen = true">
          <PixelIcon name="clock" />
          <span>ประวัติ</span>
        </button>
      </template>
    </PixelTitle>

    <div v-if="!summaryOpen && !historyOpen && !setPrintOpen && !moveSheetOpen" class="pageNotices">
      <div v-if="error" class="notice errorNotice" role="alert">
        <span class="grow">{{ error }}</span>
        <button type="button" class="text" @click="load">ลองใหม่</button>
      </div>
      <p v-if="actionError" class="notice errorNotice" role="alert">{{ actionError }}</p>
      <p v-if="message" class="notice good" role="status">{{ message }}</p>
    </div>

    <div class="cols">
      <section class="card kindCard">
        <div class="cardhead">
          <h2>ประเภทเอกสาร</h2>
        </div>
        <div class="kindSelect">
          <select v-model="docKind" aria-label="เอกสาร">
            <option v-for="doc in DOC_OPTIONS" :key="doc.value" :value="doc.value">
              {{ doc.label }}
            </option>
          </select>
        </div>
        <p class="note">{{ currentDoc.description }}</p>

        <template v-if="isSceneDoc">
          <button type="button" class="item setPrintItem" @click="setPrintOpen = true">
            <PixelIcon name="list" />
            <span class="grow">
              <b>จัดการชุดพิมพ์</b>
              <small>{{ sheetSelectedIds.length }} ฉาก · ไม่มีผลต่อคิวสด</small>
            </span>
            <span class="chev"><PixelIcon name="right" /></span>
          </button>

          <div class="fieldGroup">
            <label class="fieldLabel" for="export-scope">ขอบเขต</label>
            <select id="export-scope" v-model.number="exportStandId" aria-label="ขอบเขต">
              <option :value="null">ทั้งงาน (ทุกแสตน)</option>
              <option v-for="s in stands" :key="s.id" :value="s.id">{{ s.name }}</option>
            </select>
          </div>

          <div v-if="docKind === 'pdf'" class="fieldGroup">
            <label class="fieldLabel" for="export-pdf-color">โหมดสีของใบโค้ดรายคน</label>
            <select
              id="export-pdf-color"
              v-model="seatPdfColorMode"
              aria-label="โหมดสีของใบโค้ดรายคน"
              :disabled="!!creating"
            >
              <option value="color">สี</option>
              <option value="monochrome">ขาวดำ</option>
            </select>
          </div>

          <p v-if="sheetError" class="notice errorNotice" role="alert">{{ sheetError }}</p>
        </template>

        <p v-if="docDisabledReason && !summaryOpen" class="note reason">{{ docDisabledReason }}</p>

        <button
          type="button"
          class="primary full mt"
          :disabled="!!docDisabledReason"
          @click="summaryOpen = true"
        >
          ตรวจสรุป
        </button>
      </section>

      <!-- Scene-set document: select / order rows -->
      <section v-if="isSceneDoc" class="card printCard">
        <div class="cardhead">
          <h2>{{ currentDoc.label }}</h2>
        </div>

        <div v-if="sheetError" class="notice errorNotice" role="alert">{{ sheetError }}</div>
        <div v-else-if="sheetLoading" class="skeletonBox" aria-busy="true">
          <p class="note">กำลังโหลดรายการฉาก…</p>
        </div>
        <div v-else-if="sheetPool.length === 0" class="empty">
          <p>ยังไม่มีโค้ดให้เลือก</p>
          <small>สร้างฉากในแสตนก่อน แล้วกลับมาเลือกโค้ดสำหรับแผ่น</small>
        </div>
        <template v-else>
          <div class="tabs" role="tablist" aria-label="ชุดพิมพ์">
            <button
              type="button"
              role="tab"
              :aria-selected="printTab === 'pick'"
              :class="{ selected: printTab === 'pick' }"
              @click="printTab = 'pick'"
            >
              เลือกฉาก
            </button>
            <button
              type="button"
              role="tab"
              :aria-selected="printTab === 'order'"
              :class="{ selected: printTab === 'order' }"
              @click="printTab = 'order'"
            >
              เรียงที่เลือก ({{ sheetSelectedIds.length }})
            </button>
          </div>

          <template v-if="printTab === 'pick'">
            <label class="search">
              <PixelIcon name="search" />
              <input
                v-model="sheetQuery"
                type="search"
                :placeholder="`ค้นหาใน ${sheetPool.length} ฉาก`"
                :aria-label="`ค้นหาใน ${sheetPool.length} ฉาก`"
              />
            </label>

            <div class="printRows">
              <button
                v-for="stunt in sheetFilteredPool"
                :key="stunt.id"
                type="button"
                class="item printRow"
                :aria-pressed="sheetSelectedIds.includes(stunt.id)"
                :aria-label="
                  sheetSelectedIds.includes(stunt.id)
                    ? `ถอดโค้ด ${stunt.code}`
                    : `เพิ่มโค้ด ${stunt.code}`
                "
                @click="toggleSheetCode(stunt.id)"
              >
                <span class="check" :class="{ chosen: sheetSelectedIds.includes(stunt.id) }">
                  <PixelIcon v-if="sheetSelectedIds.includes(stunt.id)" name="check" />
                </span>
                <span class="grow cut printText">
                  <b>{{ stunt.title }}</b>
                  <small>{{ stunt.code }} · ด้าน {{ stunt.side }}</small>
                </span>
                <span v-if="stunt.status !== 'published'" class="pill warn">
                  {{ STUNT_STATUS[stunt.status].label }}
                </span>
              </button>
              <p v-if="sheetFilteredPool.length === 0" class="empty">ไม่พบโค้ดที่ค้นหา</p>
            </div>
          </template>

          <template v-else>
            <p v-if="sheetSelectedIds.length === 0" class="empty">เลือกโค้ดจากแท็บ “เลือกฉาก”</p>
            <div v-else class="printRows">
              <button
                v-for="(stunt, index) in sheetSelected"
                :key="stunt.id"
                type="button"
                class="item printRow orderRow"
                :class="{ dragging: sheetDraggingId === stunt.id }"
                :aria-label="`จัดลำดับ ${stunt.code}`"
                draggable="true"
                @click="openMoveSheet(stunt.id)"
                @dragstart="onSheetDragStart(stunt.id)"
                @dragend="sheetDraggingId = null"
                @dragover.prevent
                @drop.prevent="onSheetDrop(stunt.id)"
              >
                <span class="num">{{ String(index + 1).padStart(2, '0') }}</span>
                <span class="grow cut printText">
                  <b>{{ stunt.title }}</b>
                  <small>{{ stunt.code }} · ด้าน {{ stunt.side }}</small>
                </span>
                <span v-if="stunt.status !== 'published'" class="pill warn">
                  {{ STUNT_STATUS[stunt.status].label }}
                </span>
                <PixelIcon name="more" />
              </button>
            </div>
          </template>

          <div class="printSummary">
            <div class="between summaryLine">
              <div>
                <b>{{ sheetSelectedIds.length }} ฉาก</b>
                <small>
                  {{
                    sheetPageCount === 0
                      ? 'ยังไม่ได้เลือกฉาก'
                      : docKind === 'scene_pdf'
                        ? '12 ที่นั่ง/แผ่น · แต่ละฉากเริ่มหน้าใหม่'
                        : `ประมาณ ${sheetPageCount} หน้า${docKind === 'pdf' ? ' ต่อคน' : ''}`
                  }}
                </small>
              </div>
              <button
                type="button"
                class="primary"
                :disabled="!!sheetDisabledReason"
                @click="summaryOpen = true"
              >
                ตรวจสรุป
              </button>
            </div>
            <p v-if="sheetDisabledReason" class="note reason summaryReason">
              {{ sheetDisabledReason }}
            </p>
          </div>
        </template>
      </section>

      <!-- Non-scene document options -->
      <section v-else class="card optionsCard">
        <template v-if="docKind === 'checklist'">
          <div class="cardhead">
            <h2>ใบเช็กชื่อแยกตามหลัก</h2>
          </div>
          <p class="note">
            Excel จากผังที่นั่ง · 1 ชีตต่อหลัก · ช่องเช็กชื่อ 6 ช่อง · พร้อมพิมพ์ A4 แนวนอน
          </p>
          <div class="fieldGroup">
            <label class="fieldLabel" for="export-checklist-stand">แสตน</label>
            <select
              id="export-checklist-stand"
              v-model="checklistStandId"
              aria-label="แสตน"
              :disabled="loading || exportingChecklist || stands.length === 0"
            >
              <option v-if="checklistStandId === null" :value="null">
                {{ loading ? 'กำลังโหลด…' : error ? 'โหลดแสตนไม่สำเร็จ' : 'ยังไม่มีแสตน' }}
              </option>
              <option v-for="stand in stands" :key="stand.id" :value="stand.id">
                {{ stand.name }}
              </option>
            </select>
          </div>
        </template>

        <template v-else-if="docKind === 'positions'">
          <div class="cardhead">
            <h2>Excel ตำแหน่ง/ฝ่ายรายห้อง</h2>
          </div>
          <p class="note">
            สร้างไฟล์ Excel (ชีตสรุปภาพรวม + สรุปตามห้อง + ชีตแยกตามห้อง) ·
            คอลัมน์ตำแหน่ง/ฝ่ายเป็นข้อความรวม
          </p>
          <p v-if="posError" class="notice errorNotice" role="alert">{{ posError }}</p>
          <div v-if="posLoading" class="skeletonBox" aria-busy="true">
            <p class="note">กำลังโหลดระดับชั้น…</p>
          </div>
          <p v-else-if="sortedLevels.length === 0" class="empty">
            ยังไม่มีข้อมูลระดับชั้น<br />
            <small>PIRIvoice ไม่พร้อมหรือยังไม่มีนักเรียน active ในปีนี้</small>
          </p>
          <template v-else>
            <div class="fieldGroup">
              <label class="fieldLabel" for="export-pos-level">ระดับชั้น</label>
              <select
                id="export-pos-level"
                v-model="selectedLevel"
                aria-label="เลือกระดับชั้น"
                :disabled="posLoading || sortedLevels.length === 0"
              >
                <option v-for="lvl in sortedLevels" :key="lvl" :value="lvl">{{ lvl }}</option>
              </select>
            </div>

            <h3 class="sectionTitle">คอลัมน์ในไฟล์</h3>
            <div class="fieldCategories">
              <div v-for="cat in categories" :key="cat.id" class="categoryBlock">
                <h4 class="categoryName">{{ cat.name }}</h4>
                <div class="fieldgrid">
                  <button
                    v-for="field in cat.fields"
                    :key="field.id"
                    type="button"
                    class="chip"
                    :class="{ selected: isSelected(field) }"
                    :aria-pressed="isSelected(field)"
                    @click="toggleField(field)"
                  >
                    {{ field.label }}
                  </button>
                </div>
              </div>
            </div>

            <div class="selectedFields">
              <div class="between">
                <h3>คอลัมน์ที่เลือก ({{ selectedFields.length }})</h3>
                <button
                  type="button"
                  class="text"
                  :disabled="selectedFields.length === 0"
                  @click="clearAllFields"
                >
                  ล้างทั้งหมด
                </button>
              </div>
              <p v-if="selectedFields.length === 0" class="empty">ยังไม่ได้เลือกคอลัมน์</p>
              <div v-else class="fieldList">
                <div v-for="(id, index) in selectedFields" :key="id" class="fieldEntry">
                  <span class="num">{{ String(index + 1).padStart(2, '0') }}</span>
                  <span class="grow cut fieldName">{{ fieldLabels.get(id) ?? id }}</span>
                  <button
                    type="button"
                    class="icon"
                    :disabled="index === 0"
                    aria-label="เลื่อนขึ้น"
                    @click="moveField(index, -1)"
                  >
                    <PixelIcon name="down" class="rot180" />
                  </button>
                  <button
                    type="button"
                    class="icon"
                    :disabled="index === selectedFields.length - 1"
                    aria-label="เลื่อนลง"
                    @click="moveField(index, 1)"
                  >
                    <PixelIcon name="down" />
                  </button>
                  <button
                    type="button"
                    class="icon dangerIcon"
                    aria-label="ลบคอลัมน์"
                    @click="removeField(id)"
                  >
                    <PixelIcon name="x" />
                  </button>
                </div>
              </div>
            </div>
          </template>
        </template>

        <template v-else-if="docKind === 'shirts'">
          <div class="cardhead">
            <h2>Excel ไซส์เสื้อตามแถวที่นั่ง</h2>
          </div>
          <p class="note">
            ทั้งงาน ทุกระดับชั้น · ชีทเดียวรวมทุกแถว · เลขที่รัน 1..N + ตำแหน่งที่นั่ง
            (A1→A33, B1→B33) · สรุปไซส์รายแถว + สรุปรวมท้ายชีท
          </p>
          <p v-if="shirtError" class="notice errorNotice" role="alert">{{ shirtError }}</p>
        </template>

        <template v-else-if="docKind === 'badges'">
          <div class="cardhead">
            <h2>ป้ายชื่อ (A4 แนวนอน)</h2>
          </div>
          <p class="note">
            1 ป้าย = 1 หน้า (A4 แนวนอน) · รหัสตำแหน่งแบบ pixel · ชื่อ ชั้น เลขที่จาก PIRIvoice
          </p>
          <p v-if="badgeError" class="notice errorNotice" role="alert">{{ badgeError }}</p>

          <div class="fieldGroup">
            <label class="fieldLabel" for="export-badge-level">ระดับชั้น</label>
            <select
              id="export-badge-level"
              v-model="selectedLevel"
              aria-label="เลือกระดับชั้นสำหรับป้ายชื่อ"
              :disabled="posLoading || sortedLevels.length === 0"
            >
              <option v-for="lvl in sortedLevels" :key="lvl" :value="lvl">{{ lvl }}</option>
            </select>
          </div>
          <div class="fieldGroup">
            <label class="fieldLabel" for="export-badge-room">ห้อง</label>
            <select id="export-badge-room" v-model="badgeRoom" :disabled="badgeRoomsLoading">
              <option value="">ทุกห้องในระดับ {{ selectedLevel || '—' }}</option>
              <option v-for="room in badgeRooms" :key="room" :value="room">{{ room }}</option>
            </select>
            <p class="note">
              {{ badgeRoomsLoading ? 'กำลังโหลดห้อง…' : `${badgeRooms.length} ห้อง` }}
            </p>
          </div>

          <div class="badgePositions">
            <div class="between">
              <h3>ตำแหน่งที่ออกป้าย</h3>
              <button type="button" class="text" @click="badgeSelectedPositions = []">ทุกคน</button>
            </div>
            <p v-if="badgeLoading" class="note">กำลังโหลดตำแหน่ง…</p>
            <div v-else class="fieldgrid">
              <button
                v-for="position in badgePositions"
                :key="position.id"
                type="button"
                class="chip"
                :class="{ selected: badgeSelectedPositions.includes(position.id) }"
                :aria-pressed="badgeSelectedPositions.includes(position.id)"
                @click="toggleBadgePosition(position.id)"
              >
                {{ position.name }}
                <span class="count">{{ position.member_count ?? 0 }}</span>
              </button>
            </div>
            <p class="note">
              ไม่เลือกตำแหน่ง = ออกป้ายทุกคน · เลือกหลายตำแหน่งได้ (คนที่ตรงอย่างน้อยหนึ่งตำแหน่ง)
            </p>
          </div>
        </template>
      </section>
    </div>

    <PixelSheet v-model="summaryOpen" :title="currentDoc.label">
      <div class="sheetBody summarySheet">
        <h2>{{ summaryHeading }}</h2>
        <p class="note">{{ summaryDetail }}</p>
        <p v-if="isSceneDoc && draftSelectedCount > 0" class="notice">
          ชุดนี้มีฉากที่ยังไม่เผยแพร่ {{ draftSelectedCount }} ฉาก · ตรวจสอบก่อนแจก
        </p>
        <p v-if="summaryCodesText" class="summaryCodes">{{ summaryCodesText }}</p>
        <p v-if="docKind === 'positions' && posError" class="notice errorNotice" role="alert">
          {{ posError }}
        </p>
        <p v-if="activeDocError" class="notice errorNotice" role="alert">{{ activeDocError }}</p>
        <p v-if="message" class="notice good" role="status">{{ message }}</p>
        <p v-if="summaryBusy" class="note">กำลังดำเนินการ…</p>
        <p v-else-if="docDisabledReason" class="note reason">{{ docDisabledReason }}</p>
        <div class="sheetFoot">
          <button
            type="button"
            class="primary full"
            :disabled="!!docDisabledReason || summaryBusy"
            :aria-busy="summaryBusy || undefined"
            @click="runSummaryAction"
          >
            <PixelIcon :name="summaryActionIcon" />
            <span>{{ summaryActionLabel }}</span>
          </button>
        </div>
      </div>
    </PixelSheet>

    <PixelSheet v-model="historyOpen" title="ประวัติไฟล์">
      <div class="sheetBody historySheet">
        <div v-if="error" class="notice errorNotice" role="alert">
          <span class="grow">{{ error }}</span>
          <button type="button" class="text" @click="load">ลองใหม่</button>
        </div>
        <p v-if="loading" class="note">กำลังโหลดประวัติ…</p>
        <p v-else-if="!error && jobs.length === 0" class="empty">ยังไม่มีประวัติการสั่งสร้างไฟล์</p>
        <div v-else class="historyList">
          <div v-for="job in jobs" :key="job.id" class="entry jobRow">
            <div class="grow jobMain">
              <div class="line jobTop">
                <b>
                  {{ FORMAT_LABEL[job.format] }}
                  <template v-if="job.pdf_color_mode === 'monochrome'"> · ขาวดำ</template>
                </b>
                <span class="pill" :class="statusPillClass(job.status)">
                  {{ STATUS_META[job.status].label }}
                </span>
              </div>
              <small>#{{ job.id }} · {{ standName(job.stand_id) }} · {{ formatDateTime(job.created_at) }}</small>
              <p v-if="job.error" class="small red jobError">{{ job.error }}</p>
            </div>
            <ExportDownloadAction
              v-if="job.status === 'done'"
              :state="downloadStates.get(job.id)"
              variant="secondary"
              @download="download(job)"
            />
            <button
              v-else-if="job.status === 'failed'"
              type="button"
              class="text"
              @click="retry(job)"
            >
              ลองใหม่
            </button>
            <span v-else class="small muted" aria-hidden="true">…</span>
          </div>
        </div>
        <p v-if="hasActiveJobs" class="note">กำลังอัปเดตสถานะอัตโนมัติ…</p>
      </div>
    </PixelSheet>

    <PixelSheet v-model="setPrintOpen" title="ชุดพิมพ์">
      <div class="sheetBody setPrintSheet">
        <button type="button" class="item" @click="selectAllSheetCodes">
          <PixelIcon name="check" />
          <span class="grow">
            <b>เลือกทั้งหมด</b>
            <small>รวมฉากร่างถ้ามี · เฉพาะรายการที่แสดงอยู่</small>
          </span>
          <span class="chev"><PixelIcon name="right" /></span>
        </button>
        <button type="button" class="item" @click="resetSheetMain">
          <PixelIcon name="list" />
          <span class="grow">
            <b>ใช้โค้ดหลัก</b>
            <small>แทนที่ชุดเดิมตามลำดับคลัง</small>
          </span>
          <span class="chev"><PixelIcon name="right" /></span>
        </button>
        <button type="button" class="item" @click="clearSheet">
          <PixelIcon name="x" />
          <span class="grow">
            <b>ล้างชุดพิมพ์</b>
            <small>เก็บฉากต้นฉบับไว้</small>
          </span>
          <span class="chev"><PixelIcon name="right" /></span>
        </button>
        <button v-if="sheetUndo" type="button" class="item" @click="undoSheet">
          <PixelIcon name="prev" />
          <span class="grow">
            <b>ย้อนคืนการเปลี่ยนล่าสุด</b>
            <small>{{ sheetUndo.length }} ฉาก</small>
          </span>
          <span class="chev"><PixelIcon name="right" /></span>
        </button>
      </div>
    </PixelSheet>

    <PixelSheet
      v-model="moveSheetOpen"
      :title="moveTitle"
      :description="moveTarget?.title"
    >
      <div v-if="moveTarget" class="sheetBody moveSheet">
        <p class="note mb">{{ moveTarget.title }}</p>
        <label class="fieldLabel" for="move-target-position">ลำดับที่ต้องการ</label>
        <input
          id="move-target-position"
          v-model.number="moveTargetPosition"
          type="number"
          min="1"
          :max="sheetSelectedIds.length"
          required
        />
        <p v-if="moveError" class="notice errorNotice" role="alert">{{ moveError }}</p>
        <div class="group mt">
          <button
            type="button"
            :disabled="moveTargetIndex <= 0"
            @click="moveTargetTo(1)"
          >
            ไปต้น
          </button>
          <button
            type="button"
            :disabled="moveTargetIndex < 0 || moveTargetIndex >= sheetSelectedIds.length - 1"
            @click="moveTargetTo(sheetSelectedIds.length)"
          >
            ไปท้าย
          </button>
        </div>
        <div class="group mt">
          <button
            type="button"
            :disabled="moveTargetIndex <= 0"
            @click="moveTargetStep(-1)"
          >
            ขึ้น
          </button>
          <button
            type="button"
            :disabled="moveTargetIndex < 0 || moveTargetIndex >= sheetSelectedIds.length - 1"
            @click="moveTargetStep(1)"
          >
            ลง
          </button>
        </div>
        <button type="button" class="primary full mt" @click="submitMoveTarget">
          ย้ายไปลำดับที่กรอก
        </button>
        <button type="button" class="link full mt moveRemove" @click="removeMoveTarget">
          นำออกจากชุดพิมพ์
        </button>
      </div>
    </PixelSheet>
  </div>
</template>

<style scoped>
.exports-page {
  padding-bottom: 8px;
}
.pageNotices {
  display: grid;
  gap: 4px;
  margin-bottom: 10px;
}
.exports-page .notice.errorNotice {
  display: flex;
  align-items: center;
  gap: 10px;
  background: #fdecef;
  color: #8b1e2d;
}
.exports-page .notice.good {
  background: #e6f5ee;
  color: var(--green);
}
.exports-page .kindSelect {
  margin-top: 8px;
}
.exports-page .fieldGroup {
  display: grid;
  gap: 4px;
  margin-top: 12px;
}
.exports-page .fieldLabel {
  display: block;
  font-size: 13px;
  font-weight: 600;
  color: var(--muted);
  margin-top: 4px;
}
.exports-page .fieldGroup .fieldLabel {
  margin-top: 0;
}
.exports-page .reason {
  color: var(--amber, #a15c00);
  font-size: 13px;
}
.exports-page .setPrintItem {
  margin-top: 4px;
}
.exports-page .printCard {
  min-width: 0;
}
.exports-page .printCard .cardhead {
  margin-bottom: 6px;
}
.exports-page .search {
  margin-bottom: 6px;
}
.exports-page .search input {
  flex: 1;
  min-width: 0;
  min-height: 48px;
  border: 0;
  border-radius: 0;
  background: none;
  padding: 5px 4px;
}
.exports-page .printRows {
  min-width: 0;
}
.exports-page .printRow {
  display: flex;
  align-items: center;
  gap: 10px;
  width: 100%;
  padding: 4px 0;
  min-height: 59px;
  border: 0;
  border-radius: 0;
  border-bottom: 1px solid var(--line);
  background: none;
  text-align: left;
  justify-content: flex-start;
}
.exports-page .printRow:last-child {
  border-bottom: 0;
}
.exports-page .printRow:hover {
  background: #f7f8fa;
}
.exports-page .printRow .check {
  color: white;
}
.exports-page .printRow .check svg {
  width: 15px;
  height: 15px;
}
.exports-page .printRow .check:not(.chosen) svg {
  display: none;
}
.exports-page .printText {
  min-width: 0;
}
.exports-page .printText b {
  display: block;
  font-size: 15px;
}
.exports-page .printText small {
  font-size: 13px;
  color: var(--muted);
}
.exports-page .printRow .pill {
  flex: none;
  font-size: 12px;
}
.exports-page .printRow > svg {
  color: #617287;
}
.exports-page .orderRow.dragging {
  opacity: 0.45;
}
.exports-page .printSummary {
  margin-top: 6px;
}
.exports-page .summaryLine {
  align-items: center;
}
.exports-page .printSummary small {
  display: block;
  font-size: 13px;
  color: var(--muted);
}
.exports-page .printSummary .primary {
  min-width: 110px;
}
.exports-page .summaryReason {
  margin: 6px 0 0;
}
.exports-page .skeletonBox {
  background: #f3f5f8;
  border-radius: 10px;
  padding: 18px 14px;
}
.exports-page .optionsCard {
  min-width: 0;
}
.exports-page .optionsCard .cardhead {
  margin-bottom: 4px;
}
.exports-page .sectionTitle {
  margin: 14px 0 4px;
  font-size: 14px;
}
.exports-page .categoryBlock {
  margin-top: 10px;
}
.exports-page .categoryName {
  margin: 0 0 6px;
  font-size: 13px;
  font-weight: 600;
  color: var(--muted);
}
.exports-page .chip {
  min-height: 48px;
  padding: 6px 10px;
  font-size: 13px;
  font-weight: 600;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  gap: 5px;
  width: 100%;
}
.exports-page .chip.selected {
  border-color: var(--red);
  background: #fbe9ed;
  color: var(--red);
}
.exports-page .fieldgrid .count {
  font-size: 11px;
  font-weight: 400;
  opacity: 0.7;
}
.exports-page .selectedFields {
  margin-top: 14px;
}
.exports-page .fieldList {
  margin-top: 4px;
}
.exports-page .fieldEntry {
  display: flex;
  align-items: center;
  gap: 2px;
  min-height: 52px;
  padding: 2px 0;
  border-bottom: 1px solid var(--line);
}
.exports-page .fieldEntry:last-child {
  border-bottom: 0;
}
.exports-page .fieldEntry .num {
  width: 28px;
}
.exports-page .fieldName {
  font-size: 14px;
  font-weight: 600;
}
.exports-page .fieldEntry .icon {
  width: 48px;
  min-width: 48px;
  min-height: 48px;
  padding: 0;
  background: none;
  border: 0;
}
.exports-page .fieldEntry .dangerIcon {
  color: var(--red);
}
.exports-page .rot180 {
  transform: rotate(180deg);
}
.exports-page .badgePositions {
  margin-top: 14px;
}
.exports-page .badgePositions h3 {
  font-size: 14px;
}
.exports-page :deep(dialog) {
  overflow-y: auto;
}
.exports-page .sheetBody {
  padding-bottom: 12px;
}
.exports-page .summarySheet h2 {
  margin-top: 4px;
}
.exports-page .summaryCodes {
  font-size: 14px;
  font-weight: 600;
  margin: 8px 0;
  overflow-wrap: anywhere;
}
.exports-page .pill.fail {
  color: #8b1e2d;
  background: #fdecef;
}
.exports-page .historyList {
  margin-top: 4px;
}
.exports-page .jobRow {
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 10px 0;
}
.exports-page .jobMain {
  min-width: 0;
}
.exports-page .jobTop {
  gap: 8px;
  flex-wrap: wrap;
  justify-content: flex-start;
  align-items: center;
}
.exports-page .jobTop b {
  font-size: 15px;
}
.exports-page .jobRow small {
  display: block;
  font-size: 13px;
  color: var(--muted);
}
.exports-page .jobError {
  margin-top: 2px;
}
.exports-page .moveSheet .group > * {
  min-width: 0;
}
.exports-page .moveRemove {
  min-height: 48px;
  color: var(--red);
}
@media (max-width: 600px) {
  .exports-page .printRow {
    gap: 8px;
  }
  .exports-page .printText b {
    font-size: 14px;
  }
  .exports-page .printText small {
    font-size: 12px;
  }
  .exports-page .fieldgrid {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }
}
</style>
