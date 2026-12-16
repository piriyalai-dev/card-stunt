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
import StuntThumb from '@/components/StuntThumb.vue'
import ExportDownloadAction, { type DownloadState } from '@/components/exports/ExportDownloadAction.vue'
import AppButton from '@/components/ui/AppButton.vue'
import AppCard from '@/components/ui/AppCard.vue'
import AppEmptyState from '@/components/ui/AppEmptyState.vue'
import PageHeader from '@/components/ui/PageHeader.vue'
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
  PositionOut,
  StandOut,
  StuntOut,
} from '@/types/domain'

const route = useRoute()
const ctx = useEventContext()
const event = ctx?.event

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
const DOWNLOAD_IDLE_MS = 60_000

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

/** ค่าเริ่มต้น = ลำดับจาก job ล่าสุดที่มี sheet_stunt_ids (sheet หรือ pdf)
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

function toggleSheetCode(id: number): void {
  sheetSelectedIds.value = sheetSelectedIds.value.includes(id)
    ? sheetSelectedIds.value.filter((item) => item !== id)
    : [...sheetSelectedIds.value, id]
}

function removeSheetCode(id: number): void {
  sheetSelectedIds.value = sheetSelectedIds.value.filter((item) => item !== id)
}

function moveSheet(index: number, delta: number): void {
  const next = [...sheetSelectedIds.value]
  const target = index + delta
  if (target < 0 || target >= next.length) return
  const a = next[index]
  const b = next[target]
  if (a === undefined || b === undefined) return
  next[index] = b
  next[target] = a
  sheetSelectedIds.value = next
}

function selectAllSheetCodes(): void {
  const selected = new Set(sheetSelectedIds.value)
  const next = [...sheetSelectedIds.value]
  for (const stunt of sheetFilteredPool.value) {
    if (!selected.has(stunt.id)) next.push(stunt.id)
  }
  sheetSelectedIds.value = next
}

function clearSheet(): void {
  sheetSelectedIds.value = []
}

function resetSheetMain(): void {
  sheetSelectedIds.value = sheetPool.value.filter((s) => s.is_main).map((s) => s.id)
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
  extra: { stunt_ids?: number[] } = {},
): Promise<void> {
  if (!event?.value) return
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
  } catch (e) {
    actionError.value = errorMessage(e)
  } finally {
    creating.value = null
  }
}

async function createSheetExport(): Promise<void> {
  if (sheetSelectedIds.value.length === 0) {
    actionError.value = 'เลือกอย่างน้อย 1 โค้ดก่อนสร้างแผ่นรวมภาพ'
    return
  }
  await createExport('sheet', { stunt_ids: [...sheetSelectedIds.value] })
}

async function createSeatPdfExport(): Promise<void> {
  if (sheetSelectedIds.value.length === 0) {
    actionError.value = 'เลือกอย่างน้อย 1 โค้ดก่อนสร้างใบโค้ดรายคน'
    return
  }
  await createExport('pdf', { stunt_ids: [...sheetSelectedIds.value] })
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
  const currentEvent = event?.value
  if (!currentEvent || downloadControllers.has(job.id)) return

  const controller = new AbortController()
  downloadControllers.set(job.id, controller)
  downloadStates.set(job.id, { status: 'downloading', received: 0 })

  let timedOut = false
  const abortStalledDownload = () => {
    timedOut = true
    controller.abort()
  }
  let idleTimer = window.setTimeout(abortStalledDownload, DOWNLOAD_IDLE_MS)
  let lastLoaded = 0

  try {
    const blob = await exportsService.downloadExport(job.id, {
      signal: controller.signal,
      onDownloadProgress: ({ loaded, total }) => {
        if (controller.signal.aborted || loaded === lastLoaded) return
        lastLoaded = loaded
        window.clearTimeout(idleTimer)
        idleTimer = window.setTimeout(abortStalledDownload, DOWNLOAD_IDLE_MS)
        downloadStates.set(job.id, { status: 'downloading', received: loaded, total })
      },
    })
    controller.signal.throwIfAborted()
    const ext = job.format === 'sheet' ? 'pdf' : job.format
    exportsService.saveBlob(blob, `${currentEvent.slug}-${job.format}-${job.id}.${ext}`)
    downloadStates.set(job.id, { status: 'done' })
  } catch (e) {
    if (controller.signal.aborted && !timedOut) return
    downloadStates.set(job.id, {
      status: 'failed',
      error: timedOut ? 'ดาวน์โหลดหยุดตอบสนองเกิน 1 นาที' : `ดาวน์โหลดไม่สำเร็จ · ${errorMessage(e)}`,
    })
  } finally {
    window.clearTimeout(idleTimer)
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

async function handleExportPositions(): Promise<void> {
  if (!event?.value || !selectedLevel.value) {
    actionError.value = 'กรุณาเลือกระดับชั้น'
    return
  }
  if (selectedFields.value.length === 0) {
    actionError.value = 'กรุณาเลือกอย่างน้อย 1 คอลัมน์'
    return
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
  } catch (e) {
    actionError.value = errorMessage(e)
  } finally {
    exportingXlsx.value = false
  }
}

async function handleExportSeatChecklist(): Promise<void> {
  const currentEvent = event?.value
  const standId = checklistStandId.value
  if (!currentEvent || standId === null) return

  exportingChecklist.value = true
  actionError.value = ''
  message.value = ''
  try {
    const blob = await exportSeatChecklistXlsx(currentEvent.id, standId)
    exportsService.saveBlob(blob, `seat-checklist-${currentEvent.slug}-${standId}-${localDateStamp()}.xlsx`)
    message.value = 'สร้างไฟล์ Excel ใบเช็กชื่อแยกตามหลักแล้ว'
  } catch (e) {
    actionError.value = errorMessage(e)
  } finally {
    exportingChecklist.value = false
  }
}

// ── shirt size Excel export (ทั้งงาน) ──────────────────────────────
async function handleExportShirtSizes(): Promise<void> {
  if (!event?.value) return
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
  } catch (e) {
    shirtError.value = errorMessage(e)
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

async function handleBadgeExport(): Promise<void> {
  if (!event?.value || !selectedLevel.value) {
    badgeError.value = 'กรุณาเลือกระดับชั้น'
    return
  }
  badgeExporting.value = true
  badgeError.value = ''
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
  } catch (e) {
    badgeError.value = errorMessage(e)
  } finally {
    badgeExporting.value = false
  }
}

watch(exportStandId, () => {
  if (!sheetPrefilled) return
  const poolIds = new Set(sheetPool.value.map((s) => s.id))
  const kept = sheetSelectedIds.value.filter((id) => poolIds.has(id))
  sheetSelectedIds.value = kept.length
    ? kept
    : sheetPool.value.filter((s) => s.is_main).map((s) => s.id)
})

watch(selectedLevel, (level) => {
  if (level) void loadBadgeRooms(level)
})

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
  <div v-if="event" class="space-y-5">
    <PageHeader
      title="ส่งออกไฟล์"
      :description="`${event.name} — รวมไฟล์ใบโค้ด ภาพกริด และรายชื่อตำแหน่ง/ฝ่ายไว้ที่เดียว`"
    />

    <p v-if="error" class="rounded-control border border-danger/30 bg-danger-soft px-3 py-2 text-caption text-danger">
      {{ error }}
    </p>
    <p v-if="actionError" class="rounded-control border border-danger/30 bg-danger-soft px-3 py-2 text-caption text-danger">
      {{ actionError }}
    </p>
    <p v-if="message" class="rounded-control border border-ok-line bg-ok-soft px-3 py-2 text-caption font-semibold text-ok-strong">
      {{ message }}
    </p>

    <!-- 1) ส่งออกเอกสารและภาพกริด -->
    <AppCard :padded="true">
      <div class="flex flex-wrap items-end justify-between gap-3">
        <div class="min-w-0 flex-1">
          <h3 class="font-display text-title-m font-bold">ใบโค้ด & ภาพกริด</h3>
          <p class="mt-0.5 text-caption text-ink-2">
            เลือกแสตนหรือส่งออกทั้งกิจกรรม
          </p>
          <ul class="mt-2 space-y-1 text-caption text-ink-2">
            <li><strong>ใบโค้ดรายคน</strong> · 1 คน/แผ่นขึ้นไป · 12 โค้ด/แผ่น (3 คอลัมน์ × 4 แถว) · ใช้รายการโค้ด/ลำดับจากส่วนถัดไป · เกิน 12 ขึ้นแผ่นใหม่ของคนเดิม</li>
            <li><strong>แผ่นรวมภาพโค้ด</strong> · 12 โค้ด/หน้า (2 คอลัมน์ × 6 แถว) · พร้อมภาพอ้างอิงของแต่ละฉาก</li>
          </ul>
        </div>
        <label class="w-full sm:w-56">
          <span class="mb-1 block text-caption font-semibold text-ink-2">ขอบเขต</span>
          <select v-model.number="exportStandId" class="field !h-10 !py-1.5 text-sm">
            <option :value="null">ทั้งงาน (ทุกแสตน)</option>
            <option v-for="s in stands" :key="s.id" :value="s.id">{{ s.name }}</option>
          </select>
        </label>
      </div>

      <div class="mt-3 grid grid-cols-1 gap-2 sm:grid-cols-2">
        <AppButton
          v-for="format in (['csv', 'zip'] as ExportFormat[])"
          :key="format"
          variant="secondary"
          :loading="creating === format"
          :disabled="!!creating"
          @click="createExport(format)"
        >
          <template #icon><i class="bi bi-file-earmark-arrow-down" aria-hidden="true" /></template>
          {{ FORMAT_LABEL[format] }}
        </AppButton>
      </div>
    </AppCard>

    <!-- 2) ใบโค้ดรายคน & แผ่นรวมภาพ A4 — เลือก + จัดลำดับโค้ดร่วมกัน -->
    <AppCard :padded="true">
      <div class="flex flex-wrap items-start justify-between gap-3 border-b border-line pb-4">
        <div>
          <h3 class="font-display text-title-m font-bold">ใบโค้ดรายคน & แผ่นรวมภาพ A4</h3>
          <p class="mt-0.5 text-caption text-ink-2">
            เลือกโค้ดและลากจัดลำดับ · ใช้รายการเดียวกันทั้งใบโค้ดรายคน (3×4) และแผ่นรวมภาพ (2×6)
          </p>
        </div>
      </div>

      <p v-if="sheetError" class="mt-3 rounded-control bg-danger-soft px-3 py-2 text-caption text-danger">
        {{ sheetError }}
      </p>
      <div v-else-if="sheetLoading" class="mt-4 h-40 rounded-control bg-canvas skeleton-shimmer" />
      <AppEmptyState
        v-else-if="sheetPool.length === 0"
        compact
        icon="bi-collection"
        title="ยังไม่มีโค้ดให้เลือก"
        description="สร้างฉากในแสตนก่อน แล้วกลับมาเลือกโค้ดสำหรับแผ่น"
      />

      <div v-else class="mt-4 grid items-start gap-4 xl:grid-cols-2">
        <!-- รายการโค้ดทั้งหมด -->
        <div class="rounded-control border border-line">
          <div class="border-b border-line p-3">
            <div class="flex flex-wrap items-center justify-between gap-2">
              <h4 class="text-sm font-semibold text-ink-1">โค้ดทั้งหมด ({{ sheetPool.length }})</h4>
              <div class="flex flex-wrap gap-1">
                <AppButton
                  size="sm"
                  variant="text"
                  :disabled="sheetFilteredPool.length === 0"
                  @click="selectAllSheetCodes"
                >
                  เลือกทั้งหมด
                </AppButton>
                <AppButton
                  size="sm"
                  variant="text"
                  :disabled="sheetSelectedIds.length === 0"
                  @click="clearSheet"
                >
                  ล้าง
                </AppButton>
              </div>
            </div>
            <input
              v-model="sheetQuery"
              type="search"
              class="field mt-2 !h-9 !py-1.5 text-sm"
              placeholder="ค้นหารหัสหรือชื่อโค้ด…"
              aria-label="ค้นหาโค้ด"
            />
          </div>
          <ul class="max-h-[26rem] divide-y divide-line overflow-auto">
            <li
              v-for="stunt in sheetFilteredPool"
              :key="stunt.id"
              class="flex items-center gap-2 px-3 py-2"
            >
              <StuntThumb
                :code="stunt.code"
                :preview-url="stunt.preview_url"
                class="h-9 w-14 shrink-0 text-xs"
              />
              <div class="min-w-0 flex-1">
                <div class="flex flex-wrap items-center gap-1.5">
                  <span class="font-mono text-[13px] font-semibold text-ink-1">{{ stunt.code }}</span>
                  <span class="rounded-full border border-line px-1.5 text-[10px] text-ink-3">
                    ด้าน {{ stunt.side }}
                  </span>
                  <span
                    class="rounded-full border px-1.5 text-[10px] font-semibold"
                    :class="STUNT_STATUS[stunt.status].className"
                  >
                    {{ STUNT_STATUS[stunt.status].label }}
                  </span>
                  <span
                    v-if="stunt.is_main"
                    class="rounded-full border border-brand/30 bg-brand-tint px-1.5 text-[10px] font-semibold text-brand"
                  >
                    โค้ดหลัก
                  </span>
                </div>
                <p class="truncate text-caption text-ink-2">{{ stunt.title }}</p>
                <p class="truncate text-[11px] text-ink-3">{{ standName(stunt.stand_id) }}</p>
              </div>
              <AppButton
                size="sm"
                :variant="sheetSelectedIds.includes(stunt.id) ? 'secondary' : 'text'"
                :aria-pressed="sheetSelectedIds.includes(stunt.id)"
                :aria-label="sheetSelectedIds.includes(stunt.id) ? `ถอดโค้ด ${stunt.code}` : `เพิ่มโค้ด ${stunt.code}`"
                @click="toggleSheetCode(stunt.id)"
              >
                <i
                  :class="sheetSelectedIds.includes(stunt.id) ? 'bi bi-check-lg' : 'bi bi-plus-lg'"
                  aria-hidden="true"
                />
                {{ sheetSelectedIds.includes(stunt.id) ? 'เลือกแล้ว' : 'เพิ่ม' }}
              </AppButton>
            </li>
            <li
              v-if="sheetFilteredPool.length === 0"
              class="px-3 py-6 text-center text-caption text-ink-3"
            >
              ไม่พบโค้ดที่ค้นหา
            </li>
          </ul>
        </div>

        <!-- ลำดับโค้ดบนแผ่น -->
        <div class="rounded-control bg-canvas p-3">
          <div class="mb-2 flex flex-wrap items-center justify-between gap-2">
            <div>
              <h4 class="text-sm font-semibold text-ink-1">
                ลำดับบนแผ่น ({{ sheetSelectedIds.length }})
              </h4>
              <p class="text-caption text-ink-3">
                {{
                  sheetSelectedIds.length === 0
                    ? 'ยังไม่ได้เลือกโค้ด'
                    : `${sheetPageCount} หน้า · ${SHEET_CODES_PER_PAGE} โค้ด/หน้า`
                }}
              </p>
            </div>
            <AppButton size="sm" variant="text" @click="resetSheetMain">
              รีเซ็ตเป็นโค้ดหลัก
            </AppButton>
          </div>

          <div
            v-if="sheetSelectedIds.length === 0"
            class="py-8 text-center text-caption text-ink-3"
          >
            เลือกโค้ดจากรายการด้านซ้าย
          </div>
          <ol v-else class="max-h-[26rem] divide-y divide-line overflow-auto">
            <li
              v-for="(stunt, index) in sheetSelected"
              :key="stunt.id"
              draggable="true"
              class="flex items-center gap-1.5 py-1.5"
              :class="sheetDraggingId === stunt.id ? 'opacity-50' : ''"
              @dragstart="onSheetDragStart(stunt.id)"
              @dragend="sheetDraggingId = null"
              @dragover.prevent
              @drop="onSheetDrop(stunt.id)"
            >
              <i class="bi bi-grip-vertical shrink-0 cursor-grab text-ink-3" aria-hidden="true" />
              <span class="w-5 shrink-0 text-center text-caption text-ink-3 tabular-nums">
                {{ index + 1 }}
              </span>
              <StuntThumb
                :code="stunt.code"
                :preview-url="stunt.preview_url"
                class="h-8 w-12 shrink-0 text-[10px]"
              />
              <span class="min-w-0 flex-1 truncate text-xs font-semibold text-ink-1">
                <span class="font-mono">{{ stunt.code }}</span> · {{ stunt.title }}
              </span>
              <button
                type="button"
                class="flex h-8 w-8 items-center justify-center rounded-control text-ink-2 hover:bg-surface disabled:cursor-not-allowed disabled:text-ink-3"
                :disabled="index === 0"
                :aria-label="`เลื่อนขึ้น ${stunt.code}`"
                @click="moveSheet(index, -1)"
              >
                <i class="bi bi-arrow-up" aria-hidden="true" />
              </button>
              <button
                type="button"
                class="flex h-8 w-8 items-center justify-center rounded-control text-ink-2 hover:bg-surface disabled:cursor-not-allowed disabled:text-ink-3"
                :disabled="index === sheetSelectedIds.length - 1"
                :aria-label="`เลื่อนลง ${stunt.code}`"
                @click="moveSheet(index, 1)"
              >
                <i class="bi bi-arrow-down" aria-hidden="true" />
              </button>
              <button
                type="button"
                class="flex h-8 w-8 items-center justify-center rounded-control text-danger hover:bg-danger-soft"
                :aria-label="`ถอดโค้ด ${stunt.code}`"
                @click="removeSheetCode(stunt.id)"
              >
                <i class="bi bi-x-lg" aria-hidden="true" />
              </button>
            </li>
          </ol>

          <div class="mt-3 border-t border-line pt-3">
            <p class="text-caption text-ink-3">
              แผ่นรวมภาพ {{ sheetPageCount }} หน้า · ใบโค้ดรายคน 12 โค้ด/แผ่น ต่อคน
            </p>
            <div class="mt-2 flex flex-wrap gap-2">
              <AppButton
                size="sm"
                :loading="creating === 'sheet'"
                :disabled="!!creating || sheetLoading || sheetSelectedIds.length === 0"
                @click="createSheetExport"
              >
                <template #icon><i class="bi bi-file-earmark-pdf-fill" aria-hidden="true" /></template>
                สร้างแผ่นรวมภาพโค้ด PDF
              </AppButton>
              <AppButton
                size="sm"
                variant="secondary"
                :loading="creating === 'pdf'"
                :disabled="!!creating || sheetLoading || sheetSelectedIds.length === 0"
                @click="createSeatPdfExport"
              >
                <template #icon><i class="bi bi-file-earmark-person" aria-hidden="true" /></template>
                สร้างใบโค้ดรายคน PDF
              </AppButton>
            </div>
          </div>
        </div>
      </div>
    </AppCard>

    <!-- 3) ประวัติการส่งออก (เอกสาร/กริด) -->
    <AppCard :padded="true">
      <h3 class="font-display text-title-m font-bold">ประวัติไฟล์ที่สั่งสร้าง</h3>
      <div v-if="loading" class="mt-3 h-24 rounded-control bg-canvas skeleton-shimmer" />
      <p v-else-if="jobs.length === 0" class="mt-2 text-caption text-ink-2">ยังไม่มีประวัติการสั่งสร้างไฟล์</p>
      <template v-else>
        <!-- Desktop Table -->
        <div class="mt-3 hidden overflow-x-auto md:block">
          <table class="w-full min-w-[560px] text-sm">
            <thead class="text-left text-caption text-ink-2">
              <tr class="border-b border-line">
                <th class="py-2 pr-3 font-semibold">#</th>
                <th class="py-2 pr-3 font-semibold">รูปแบบ</th>
                <th class="py-2 pr-3 font-semibold">ขอบเขต</th>
                <th class="py-2 pr-3 font-semibold">สถานะ</th>
                <th class="py-2 pr-3 font-semibold">เวลา</th>
                <th class="py-2 font-semibold" />
              </tr>
            </thead>
            <tbody class="divide-y divide-line">
              <tr v-for="job in jobs" :key="job.id" class="align-top">
                <td class="py-2.5 pr-3 font-mono text-xs">{{ job.id }}</td>
                <td class="py-2.5 pr-3 font-medium">{{ FORMAT_LABEL[job.format] }}</td>
                <td class="py-2.5 pr-3 text-ink-2">{{ standName(job.stand_id) }}</td>
                <td class="py-2.5 pr-3">
                  <span class="inline-block rounded-full border px-2 py-0.5 text-[11px] font-semibold" :class="STATUS_META[job.status].className">
                    {{ STATUS_META[job.status].label }}
                  </span>
                  <p v-if="job.error" class="mt-1 max-w-xs text-[11px] text-danger">{{ job.error }}</p>
                </td>
                <td class="py-2.5 pr-3 text-xs text-ink-3">{{ formatDateTime(job.created_at) }}</td>
                <td class="py-2.5 text-right">
                  <ExportDownloadAction
                    v-if="job.status === 'done'"
                    :state="downloadStates.get(job.id)"
                    variant="text"
                    @download="download(job)"
                  />
                  <AppButton v-else-if="job.status === 'failed'" size="sm" variant="text" @click="retry(job)">
                    ลองใหม่
                  </AppButton>
                  <span v-else class="text-caption text-ink-3">…</span>
                </td>
              </tr>
            </tbody>
          </table>
        </div>

        <!-- Mobile Card List -->
        <div class="mt-3 divide-y divide-line md:hidden">
          <div v-for="job in jobs" :key="job.id" class="flex items-center gap-2 py-2.5 first:pt-0 last:pb-0">
            <div class="min-w-0 flex-1">
              <div class="flex flex-wrap items-center gap-1.5">
                <span class="font-mono text-xs text-ink-3">#{{ job.id }}</span>
                <span class="text-sm font-semibold text-ink-1">{{ FORMAT_LABEL[job.format] }}</span>
                <span class="inline-block rounded-full border px-2 py-0.5 text-[11px] font-semibold" :class="STATUS_META[job.status].className">
                  {{ STATUS_META[job.status].label }}
                </span>
              </div>
              <p class="mt-0.5 text-caption text-ink-2">
                {{ standName(job.stand_id) }} · {{ formatDateTime(job.created_at) }}
              </p>
              <p v-if="job.error" class="mt-0.5 text-[11px] text-danger">{{ job.error }}</p>
            </div>
            <ExportDownloadAction
              v-if="job.status === 'done'"
              :state="downloadStates.get(job.id)"
              variant="secondary"
              @download="download(job)"
            />
            <AppButton v-else-if="job.status === 'failed'" variant="secondary" size="sm" @click="retry(job)">
              ลองใหม่
            </AppButton>
            <span v-else class="text-caption text-ink-3">…</span>
          </div>
        </div>
      </template>
    </AppCard>

    <AppCard :padded="true">
      <div class="flex flex-wrap items-end justify-between gap-3">
        <div>
          <h3 class="font-display text-title-m font-bold">ใบเช็กชื่อแยกตามหลัก</h3>
          <p class="mt-0.5 text-caption text-ink-2">
            Excel จากผังที่นั่ง · 1 ชีตต่อหลัก · ช่องเช็กชื่อ 6 ช่อง · พร้อมพิมพ์ A4 แนวนอน
          </p>
        </div>
        <div class="flex flex-wrap items-end gap-2">
          <label>
            <span class="mb-1 block text-caption font-semibold text-ink-2">แสตน</span>
            <select
              v-model="checklistStandId"
              class="field !h-10 !w-auto min-w-[9rem] !py-1.5 text-sm"
              :disabled="loading || exportingChecklist || stands.length === 0"
            >
              <option v-if="checklistStandId === null" :value="null">
                {{ loading ? 'กำลังโหลด…' : error ? 'โหลดแสตนไม่สำเร็จ' : 'ยังไม่มีแสตน' }}
              </option>
              <option v-for="stand in stands" :key="stand.id" :value="stand.id">{{ stand.name }}</option>
            </select>
          </label>
          <AppButton
            size="sm"
            :loading="exportingChecklist"
            :disabled="loading || checklistStandId === null"
            @click="handleExportSeatChecklist"
          >
            <template #icon><i class="bi bi-file-earmark-excel-fill" aria-hidden="true" /></template>
            ดาวน์โหลด Excel
          </AppButton>
        </div>
      </div>
    </AppCard>

    <!-- 4) ส่งออก Excel ตำแหน่ง/ฝ่าย (รวมจาก PositionExportView) -->
    <AppCard :padded="true">
      <div class="flex flex-wrap items-start justify-between gap-3 border-b border-line pb-4">
        <div>
          <h3 class="font-display text-title-m font-bold">Excel ตำแหน่ง/ฝ่ายรายห้อง</h3>
          <p class="mt-0.5 text-caption text-ink-2">
            สร้างไฟล์ Excel (ชีตสรุปภาพรวม + สรุปตามห้อง + ชีตแยกตามห้อง) · คอลัมน์ตำแหน่ง/ฝ่ายเป็นข้อความรวม
          </p>
        </div>
        <div class="flex flex-wrap items-center gap-2">
          <select
            v-model="selectedLevel"
            aria-label="เลือกระดับชั้น"
            class="field !h-10 !w-auto min-w-[7rem] !py-1.5 text-sm"
            :disabled="posLoading || sortedLevels.length === 0"
          >
            <option v-for="lvl in sortedLevels" :key="lvl" :value="lvl">{{ lvl }}</option>
          </select>
          <AppButton
            size="sm"
            :loading="exportingXlsx"
            :disabled="posLoading || !selectedLevel || selectedFields.length === 0"
            @click="handleExportPositions"
          >
            <template #icon><i class="bi bi-file-earmark-excel-fill" aria-hidden="true" /></template>
            สร้างไฟล์ Excel
          </AppButton>
        </div>
      </div>

      <p v-if="posError" class="mt-3 rounded-control bg-danger-soft px-3 py-2 text-caption text-danger">
        {{ posError }}
      </p>

      <div v-if="posLoading" class="mt-4 h-32 rounded-control bg-canvas skeleton-shimmer" />

      <AppEmptyState
        v-else-if="!posError && sortedLevels.length === 0"
        compact
        icon="bi-cloud-slash"
        title="ยังไม่มีข้อมูลระดับชั้น"
        description="PIRIvoice ไม่พร้อมหรือยังไม่มีนักเรียน active ในปีนี้"
      />

      <div v-else class="mt-4 grid items-start gap-4 xl:grid-cols-12">
        <!-- หมวดคอลัมน์ -->
        <div class="space-y-4 xl:col-span-7">
          <div v-for="cat in categories" :key="cat.id" class="border-b border-line pb-4 last:border-0 last:pb-0">
            <div class="mb-2 flex items-center gap-2">
              <i :class="[cat.icon, 'text-brand']" aria-hidden="true" />
              <h4 class="text-sm font-semibold text-ink-1">{{ cat.name }}</h4>
            </div>
            <div class="flex flex-wrap gap-2">
              <button
                v-for="field in cat.fields"
                :key="field.id"
                type="button"
                class="flex min-h-10 items-center gap-1.5 rounded-control border px-3 py-1.5 text-xs font-semibold transition-colors"
                :class="isSelected(field)
                  ? 'border-brand bg-brand-tint text-brand'
                  : 'border-line bg-surface text-ink-2 hover:border-brand'"
                @click="toggleField(field)"
              >
                <i :class="isSelected(field) ? 'bi bi-check-circle-fill' : 'bi bi-circle'" aria-hidden="true" />
                {{ field.label }}
              </button>
            </div>
          </div>
        </div>

        <!-- ลำดับคอลัมน์ที่เลือก -->
        <div class="rounded-control bg-canvas p-3 xl:col-span-5">
          <div class="mb-2 flex items-center justify-between gap-2">
            <div>
              <h4 class="text-sm font-semibold text-ink-1">คอลัมน์ที่เลือก ({{ selectedFields.length }})</h4>
            </div>
            <AppButton
              size="sm"
              variant="text"
              :disabled="selectedFields.length === 0"
              @click="clearAllFields"
            >
              ล้างทั้งหมด
            </AppButton>
          </div>
          <div v-if="selectedFields.length === 0" class="py-6 text-center text-caption text-ink-3">
            ยังไม่ได้เลือกคอลัมน์
          </div>
          <ol v-else class="divide-y divide-line">
            <li
              v-for="(id, index) in selectedFields"
              :key="id"
              class="flex items-center gap-1.5 py-1.5"
            >
              <span class="w-5 text-center text-caption text-ink-3 tabular-nums">{{ index + 1 }}</span>
              <span class="min-w-0 flex-1 truncate text-xs font-semibold text-ink-1">
                {{ fieldLabels.get(id) ?? id }}
              </span>
              <button
                type="button"
                class="flex h-8 w-8 items-center justify-center rounded-control text-ink-2 hover:bg-surface disabled:cursor-not-allowed disabled:text-ink-3"
                :disabled="index === 0"
                aria-label="เลื่อนขึ้น"
                @click="moveField(index, -1)"
              >
                <i class="bi bi-arrow-up" aria-hidden="true" />
              </button>
              <button
                type="button"
                class="flex h-8 w-8 items-center justify-center rounded-control text-ink-2 hover:bg-surface disabled:cursor-not-allowed disabled:text-ink-3"
                :disabled="index === selectedFields.length - 1"
                aria-label="เลื่อนลง"
                @click="moveField(index, 1)"
              >
                <i class="bi bi-arrow-down" aria-hidden="true" />
              </button>
              <button
                type="button"
                class="flex h-8 w-8 items-center justify-center rounded-control text-danger hover:bg-danger-soft"
                aria-label="ลบคอลัมน์"
                @click="removeField(id)"
              >
                <i class="bi bi-x-lg" aria-hidden="true" />
              </button>
            </li>
          </ol>
        </div>
      </div>
    </AppCard>

    <!-- 5) Excel ไซส์เสื้อตามแถวที่นั่ง (ทั้งงาน ทุกระดับชั้น) -->
    <AppCard id="shirt-sizes-export" :padded="true">
      <div class="flex flex-wrap items-start justify-between gap-3 border-b border-line pb-4">
        <div>
          <h3 class="font-display text-title-m font-bold">Excel ไซส์เสื้อตามแถวที่นั่ง</h3>
          <p class="mt-0.5 text-caption text-ink-2">
            ทั้งงาน ทุกระดับชั้น · ชีทเดียวรวมทุกแถว · เลขที่รัน 1..N + ตำแหน่งที่นั่ง (A1→A33, B1→B33) · สรุปไซส์รายแถว + สรุปรวมท้ายชีท
          </p>
        </div>
        <AppButton
          size="sm"
          :loading="shirtExporting"
          @click="handleExportShirtSizes"
        >
          <template #icon><i class="bi bi-file-earmark-excel-fill" aria-hidden="true" /></template>
          สร้าง Excel ไซส์เสื้อ
        </AppButton>
      </div>

      <p v-if="shirtError" class="mt-3 rounded-control bg-danger-soft px-3 py-2 text-caption text-danger">
        {{ shirtError }}
      </p>
    </AppCard>

    <!-- 6) ป้ายชื่อ A4 แนวนอน -->
    <AppCard :padded="true">
      <div class="flex flex-wrap items-start justify-between gap-3 border-b border-line pb-4">
        <div>
          <h3 class="font-display text-title-m font-bold">ป้ายชื่อ (A4 แนวนอน)</h3>
          <p class="mt-0.5 text-caption text-ink-2">
            1 ป้าย = 1 หน้า (A4 แนวนอน) · รหัสตำแหน่งแบบ pixel · ชื่อ ชั้น เลขที่จาก PIRIvoice
          </p>
        </div>
        <AppButton
          size="sm"
          :loading="badgeExporting"
          :disabled="!selectedLevel"
          @click="handleBadgeExport"
        >
          <template #icon><i class="bi bi-file-earmark-person-fill" aria-hidden="true" /></template>
          สร้าง PDF ป้ายชื่อ
        </AppButton>
      </div>

      <p v-if="badgeError" class="mt-3 rounded-control bg-danger-soft px-3 py-2 text-caption text-danger">
        {{ badgeError }}
      </p>

      <div class="mt-4 space-y-4">
        <div class="flex flex-wrap items-end gap-3">
          <label class="w-full sm:w-56">
            <span class="mb-1 block text-caption font-semibold text-ink-2">ห้อง</span>
            <select
              v-model="badgeRoom"
              class="field !h-10 !py-1.5 text-sm"
              :disabled="badgeRoomsLoading"
            >
              <option value="">ทุกห้องในระดับ {{ selectedLevel || '—' }}</option>
              <option v-for="room in badgeRooms" :key="room" :value="room">{{ room }}</option>
            </select>
          </label>
          <p class="pb-2 text-caption text-ink-3">
            {{ badgeRoomsLoading ? 'กำลังโหลดห้อง…' : `${badgeRooms.length} ห้อง` }}
          </p>
        </div>

        <div>
          <div class="mb-2 flex flex-wrap items-center gap-2">
            <span class="text-caption font-semibold text-ink-2">ตำแหน่งที่ออกป้าย</span>
            <button
              type="button"
              class="rounded-control px-2 py-1 text-caption font-semibold text-brand hover:bg-brand-tint"
              @click="badgeSelectedPositions = []"
            >
              ทุกคน
            </button>
          </div>
          <div class="flex flex-wrap gap-2">
            <button
              v-for="position in badgePositions"
              :key="position.id"
              type="button"
              class="flex min-h-10 items-center gap-1.5 rounded-control border px-3 py-1.5 text-xs font-semibold transition-colors"
              :class="badgeSelectedPositions.includes(position.id)
                ? 'border-brand bg-brand-tint text-brand'
                : 'border-line bg-surface text-ink-2 hover:border-brand'"
              :aria-pressed="badgeSelectedPositions.includes(position.id)"
              @click="toggleBadgePosition(position.id)"
            >
              <i
                :class="badgeSelectedPositions.includes(position.id)
                  ? 'bi bi-check-circle-fill'
                  : 'bi bi-circle'"
                aria-hidden="true"
              />
              {{ position.name }}
              <span class="text-[11px] font-normal opacity-70">
                {{ position.member_count ?? 0 }}
              </span>
            </button>
          </div>
          <p class="mt-1.5 text-caption text-ink-3">
            ไม่เลือกตำแหน่ง = ออกป้ายทุกคน · เลือกหลายตำแหน่งได้ (คนที่ตรงอย่างน้อยหนึ่งตำแหน่ง)
          </p>
        </div>
      </div>
    </AppCard>
  </div>
</template>
