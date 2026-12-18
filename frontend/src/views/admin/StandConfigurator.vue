<script setup lang="ts">
import { computed, onMounted, reactive, ref, watch } from 'vue'
import AppModal from '@/components/ui/AppModal.vue'
import PixelIcon from '@/components/pixel/PixelIcon.vue'
import PixelTitle from '@/components/pixel/PixelTitle.vue'
import SeatMapEditor from '@/components/stand/SeatMapEditor.vue'
import { useEventContext } from '@/composables/eventContext'
import { gridSize, seatLabels } from '@/lib/geometry'
import { errorMessage, formatNumber } from '@/lib/format'
import * as standsService from '@/services/stands'
import * as stuntsService from '@/services/stunts'
import type {
  ColDirection,
  LabelStyle,
  RowDirection,
  StandCreate,
  StandOut,
} from '@/types/domain'

const ctx = useEventContext()
const event = ctx?.event

const MAX_TOTAL_CELLS = 200000

const stands = ref<StandOut[]>([])
const selectedId = ref<number | null>(null)
const mode = ref<'view' | 'create'>('view')
const loading = ref(true)
const saving = ref(false)
const error = ref('')
const message = ref('')

const stuntCount = ref(0)

const selected = computed(() => stands.value.find((s) => s.id === selectedId.value) ?? null)

interface FormShape {
  name: string
  rows: number
  cols: number
  subRows: number
  subCols: number
  aspect: number
  rowDirection: RowDirection
  colDirection: ColDirection
  rowLabelStyle: LabelStyle
  colLabelStyle: LabelStyle
  rowPrefix: string
  colPrefix: string
}

function emptyForm(): FormShape {
  return {
    name: 'โซนกลาง',
    rows: 9,
    cols: 33,
    subRows: 5,
    subCols: 5,
    aspect: 1,
    rowDirection: 'bottom_to_top',
    colDirection: 'left_to_right',
    rowLabelStyle: 'alpha',
    colLabelStyle: 'numeric',
    rowPrefix: '',
    colPrefix: '',
  }
}

const form = reactive<FormShape>(emptyForm())
const blockedDraft = ref<Array<{ row: number; col: number }>>([])

const geometry = computed(() => ({
  rows: form.rows,
  cols: form.cols,
  subRows: form.subRows,
  subCols: form.subCols,
}))

const size = computed(() => gridSize(geometry.value))
const totalCells = computed(() => size.value.width * size.value.height)
const tooBig = computed(() => totalCells.value > MAX_TOTAL_CELLS)

const sampleLabels = computed(() => {
  const spec = {
    rowStyle: form.rowLabelStyle,
    colStyle: form.colLabelStyle,
    rowPrefix: form.rowPrefix,
    colPrefix: form.colPrefix,
  }
  return {
    first: seatLabels(0, 0, spec),
    last: seatLabels(
      Math.max(0, form.rows - 1),
      Math.max(0, form.cols - 1),
      spec,
    ),
  }
})

const directionHint = computed(() => {
  const rowHint =
    form.rowDirection === 'bottom_to_top'
      ? 'แถวแรกอยู่ด้านล่าง (ชิดสนาม)'
      : 'แถวแรกอยู่ด้านบน'
  const colHint =
    form.colDirection === 'left_to_right'
      ? 'ที่นั่ง 1 อยู่ซ้ายสุด'
      : 'ที่นั่ง 1 อยู่ขวาสุด'
  return `${rowHint} · ${colHint}`
})

function fillFormFromStand(stand: StandOut) {
  form.name = stand.name
  form.rows = stand.rows
  form.cols = stand.cols
  form.subRows = stand.sub_rows
  form.subCols = stand.sub_cols
  form.aspect = stand.seat_aspect_ratio
  form.rowDirection = stand.row_direction
  form.colDirection = stand.col_direction
  form.rowLabelStyle = stand.row_label_style
  form.colLabelStyle = stand.col_label_style
  form.rowPrefix = stand.row_label_prefix
  form.colPrefix = stand.col_label_prefix
  blockedDraft.value = stand.blocked_seats.map((s) => ({ ...s }))
}

function clearMessages() {
  error.value = ''
  message.value = ''
}

async function load() {
  if (!event?.value) return
  loading.value = true
  clearMessages()
  try {
    const [list, stunts] = await Promise.all([
      standsService.listStands(event.value.id),
      stuntsService.listStunts(event.value.id),
    ])
    stands.value = list
    stuntCount.value = stunts.length
    if (list.length === 0) {
      mode.value = 'create'
      form.name = emptyForm().name
    } else if (selectedId.value === null || !list.some((s) => s.id === selectedId.value)) {
      selectedId.value = list[0]!.id
    }
    if (selectedId.value !== null) {
      const stand = list.find((s) => s.id === selectedId.value)
      if (stand) fillFormFromStand(stand)
    }
  } catch (e) {
    error.value = errorMessage(e)
  } finally {
    loading.value = false
  }
}

onMounted(load)

watch(selectedId, () => {
  const stand = selected.value
  if (stand) {
    mode.value = 'view'
    fillFormFromStand(stand)
    clearMessages()
  }
})

function startCreate() {
  mode.value = 'create'
  selectedId.value = null
  Object.assign(form, emptyForm())
  blockedDraft.value = []
  clearMessages()
}

function validateDimensions(): string | null {
  if (!Number.isInteger(form.rows) || form.rows <= 0) return 'จำนวนแถวต้องมากกว่า 0'
  if (!Number.isInteger(form.cols) || form.cols <= 0) return 'จำนวนที่นั่งต่อแถวต้องมากกว่า 0'
  if (form.subRows < 1 || form.subRows > 16) return 'ช่องย่อยต่อแถวต้องอยู่ระหว่าง 1–16'
  if (form.subCols < 1 || form.subCols > 16) return 'ช่องย่อยต่อที่นั่งต้องอยู่ระหว่าง 1–16'
  if (tooBig.value) return `กริดรวม ${formatNumber(totalCells.value)} ช่อง เกินเพดาน ${formatNumber(MAX_TOTAL_CELLS)}`
  return null
}

async function createStand() {
  if (!event?.value) return
  const problem = validateDimensions()
  if (problem) {
    error.value = problem
    return
  }
  saving.value = true
  clearMessages()
  try {
    const body: StandCreate = {
      name: form.name.trim() || 'แสตน',
      rows: form.rows,
      cols: form.cols,
      sub_rows: form.subRows,
      sub_cols: form.subCols,
      seat_aspect_ratio: form.aspect,
      row_direction: form.rowDirection,
      col_direction: form.colDirection,
      row_label_style: form.rowLabelStyle,
      col_label_style: form.colLabelStyle,
      row_label_prefix: form.rowPrefix,
      col_label_prefix: form.colPrefix,
      blocked_seats: blockedDraft.value,
    }
    const created = await standsService.createStand(event.value.id, body)
    stands.value = [...stands.value, created]
    selectedId.value = created.id
    mode.value = 'view'
    message.value = 'สร้างแสตนแล้ว'
  } catch (e) {
    error.value = errorMessage(e)
  } finally {
    saving.value = false
  }
}

function replaceStand(updated: StandOut) {
  stands.value = stands.value.map((s) => (s.id === updated.id ? updated : s))
  fillFormFromStand(updated)
}

// ── resize ────────────────────────────────────────────────────────
const resize = reactive({
  rows: 0,
  cols: 0,
  subRows: 5,
  subCols: 5,
  allowCrop: false,
})
const showResize = ref(false)

function openResize() {
  if (!selected.value) return
  resize.rows = selected.value.rows
  resize.cols = selected.value.cols
  resize.subRows = selected.value.sub_rows
  resize.subCols = selected.value.sub_cols
  resize.allowCrop = false
  showResize.value = true
  clearMessages()
}

const resizeSize = computed(() =>
  gridSize({
    rows: resize.rows,
    cols: resize.cols,
    subRows: resize.subRows,
    subCols: resize.subCols,
  }),
)
const resizeTooBig = computed(
  () => resizeSize.value.width * resizeSize.value.height > MAX_TOTAL_CELLS,
)

async function applyResize() {
  if (!selected.value) return
  if (resizeTooBig.value) {
    error.value = 'ขนาดใหม่เกินเพดานกริด'
    return
  }
  if (
    stuntCount.value > 0 &&
    !window.confirm(
      `แสตนนี้มี ${stuntCount.value} ฉากที่อาจมีพิกเซลอยู่แล้ว\n` +
        'การเปลี่ยนขนาดจะครอป/เติมพิกเซลแบบยึดมุมบนซ้าย และเก็บ revision ไว้ให้ย้อนได้\nดำเนินการต่อ?',
    )
  ) {
    return
  }
  saving.value = true
  clearMessages()
  try {
    const updated = await standsService.resizeStand(selected.value.id, {
      rows: resize.rows,
      cols: resize.cols,
      sub_rows: resize.subRows,
      sub_cols: resize.subCols,
      allow_crop: stuntCount.value > 0 ? true : resize.allowCrop,
    })
    replaceStand(updated)
    // blocked ที่หลุดขอบใหม่ — ลองบันทึกเฉพาะที่ยังอยู่ในขอบ
    const filtered = updated.blocked_seats.filter(
      (s) => s.row < updated.rows && s.col < updated.cols,
    )
    if (filtered.length !== updated.blocked_seats.length) {
      const fixed = await standsService.setBlockedSeats(updated.id, filtered)
      replaceStand(fixed)
    }
    showResize.value = false
    message.value = 'ปรับขนาดแสตนแล้ว — ตรวจผังและแก้ช่องที่บล็อกอีกครั้ง'
  } catch (e) {
    error.value = errorMessage(e)
  } finally {
    saving.value = false
  }
}

function clearBlocked() {
  blockedDraft.value = []
}

const rowDirectionOptions: Array<{ value: RowDirection; label: string }> = [
  { value: 'bottom_to_top', label: 'ล่าง → บน (แถว 1 อยู่ล่าง)' },
  { value: 'top_to_bottom', label: 'บน → ล่าง (แถว 1 อยู่บน)' },
]
const colDirectionOptions: Array<{ value: ColDirection; label: string }> = [
  { value: 'left_to_right', label: 'ซ้าย → ขวา' },
  { value: 'right_to_left', label: 'ขวา → ซ้าย' },
]
const labelStyleOptions: Array<{ value: LabelStyle; label: string }> = [
  { value: 'numeric', label: 'ตัวเลข 1, 2, 3…' },
  { value: 'alpha', label: 'ตัวอักษร A, B, C…' },
]

const seatsCount = computed(() => form.rows * form.cols - blockedDraft.value.length)

/** กัน canvas ผังใหญ่เกินเป็นร้อยล้านพิกเซล — ผังจริงงานโรงเรียนอยู่ราว 4,000 ที่นั่ง */
const seatMapTooLarge = computed(() => form.rows * form.cols > 20000)

// ── โหมดผังที่นั่ง: มาร์ก vs เลื่อน + ขยายเต็มจอ ──────────────────
const seatMapMode = ref<'mark' | 'pan'>('mark')
const seatMapFullscreen = ref(false)

/** ช่องที่มาร์กต่างจากที่บันทึกไว้แล้ว */
const blockedDirty = computed(() => {
  if (!selected.value) return false
  const saved = new Set(selected.value.blocked_seats.map((s) => `${s.row},${s.col}`))
  const draft = new Set(blockedDraft.value.map((s) => `${s.row},${s.col}`))
  if (saved.size !== draft.size) return true
  for (const k of saved) if (!draft.has(k)) return true
  return false
})

const metaDirty = computed(() => {
  const s = selected.value
  if (!s) return false
  return (
    form.name.trim() !== s.name ||
    form.aspect !== s.seat_aspect_ratio ||
    form.rowDirection !== s.row_direction ||
    form.colDirection !== s.col_direction ||
    form.rowLabelStyle !== s.row_label_style ||
    form.colLabelStyle !== s.col_label_style ||
    form.rowPrefix !== s.row_label_prefix ||
    form.colPrefix !== s.col_label_prefix
  )
})

const hasAnyChanges = computed(() => metaDirty.value || blockedDirty.value)

async function saveAll(): Promise<void> {
  if (!event?.value || !selected.value) return
  if (!metaDirty.value && !blockedDirty.value) return
  saving.value = true
  clearMessages()
  try {
    let latest = selected.value
    if (metaDirty.value) {
      latest = await standsService.updateStand(event.value.id, latest.id, {
        name: form.name.trim(),
        seat_aspect_ratio: form.aspect,
        row_direction: form.rowDirection,
        col_direction: form.colDirection,
        row_label_style: form.rowLabelStyle,
        col_label_style: form.colLabelStyle,
        row_label_prefix: form.rowPrefix,
        col_label_prefix: form.colPrefix,
      })
    }
    if (blockedDirty.value) {
      latest = await standsService.setBlockedSeats(latest.id, blockedDraft.value)
    }
    replaceStand(latest)
    message.value = 'บันทึกการตั้งค่าแสตนและผังที่นั่งแล้ว'
  } catch (e) {
    error.value = errorMessage(e)
  } finally {
    saving.value = false
  }
}
</script>

<template>
  <div class="pixel-ref stands-page">
    <div>
      <PixelTitle title="ผังแสตนและเพลท 5×5" />
      <p v-if="event" class="small stands-desc">
        กำหนดขนาดแถว หลัก ทิศทางป้าย และที่นั่งปิดกั้นของ {{ event.name }}
      </p>
    </div>

    <p v-if="error" class="notice errorNotice">{{ error }}</p>
    <p v-if="message" class="notice good">{{ message }}</p>

    <div v-if="loading" class="card skeleton" />

    <template v-else>
      <!-- เลือก/สร้างแสตน -->
      <div class="standBar">
        <div
          v-if="stands.length"
          class="tabs standTabs"
        >
          <button
            v-for="stand in stands"
            :key="stand.id"
            type="button"
            :class="{ selected: selectedId === stand.id && mode === 'view' }"
            @click="selectedId = stand.id"
          >
            {{ stand.name }}
            <span class="standSize">{{ stand.rows }}×{{ stand.cols }}</span>
          </button>
        </div>
        <button type="button" class="slim newStand" @click="startCreate">
          <PixelIcon name="plus" />สร้างแสตนใหม่
        </button>
      </div>

      <!-- ฟอร์ม (สร้าง/แก้ไข ใช้ร่วมกัน) -->
      <section class="card">
        <div class="cardhead">
          <h2>{{ mode === 'create' ? 'สร้างแสตนใหม่' : `ตั้งค่า: ${selected?.name ?? ''}` }}</h2>
          <span v-if="mode === 'view' && hasAnyChanges" class="pill warn">
            มีการแก้ไขที่ยังไม่บันทึก
          </span>
        </div>

        <div class="formGrid">
          <div class="span2">
            <label class="fieldLabel">ชื่อแสตน</label>
            <input v-model="form.name" />
          </div>

          <!-- โหมดดู/แก้ไข: สรุปขนาดที่ล็อกไว้เป็นแถบ 1 บรรทัด (ไม่แสดง input สีเทาใหญ่ 4 ช่อง) -->
          <div v-if="mode === 'view'" class="summaryBar span2">
            <div class="grow">
              <div class="summaryMain">
                {{ form.rows }}×{{ form.cols }} ที่นั่ง · ช่องย่อย {{ form.subRows }}×{{ form.subCols }} = {{ formatNumber(totalCells) }} ช่อง
              </div>
              <div class="small">
                กริด {{ size.width }} × {{ size.height }} · {{ formatNumber(seatsCount) }} ที่นั่งใช้งาน
              </div>
            </div>
            <button type="button" class="slim" @click="openResize">
              <PixelIcon name="sliders" />ปรับขนาด
            </button>
          </div>

          <!-- โหมดสร้าง: กรอกขนาดตั้งต้น -->
          <template v-else>
            <div>
              <label class="fieldLabel">จำนวนแถว</label>
              <input v-model.number="form.rows" type="number" min="1" />
            </div>
            <div>
              <label class="fieldLabel">ที่นั่งต่อแถว</label>
              <input v-model.number="form.cols" type="number" min="1" />
            </div>
            <div>
              <label class="fieldLabel">ช่องย่อย/แถว</label>
              <input v-model.number="form.subRows" type="number" min="1" max="16" />
            </div>
            <div>
              <label class="fieldLabel">ช่องย่อย/ที่นั่ง</label>
              <input v-model.number="form.subCols" type="number" min="1" max="16" />
            </div>
          </template>
          <div class="span2">
            <label class="fieldLabel">สัดส่วนเพลท</label>
            <input v-model.number="form.aspect" type="number" step="0.1" min="0.4" max="2.5" />
          </div>
          <div>
            <label class="fieldLabel">ทิศทางแถว</label>
            <select v-model="form.rowDirection">
              <option v-for="opt in rowDirectionOptions" :key="opt.value" :value="opt.value">{{ opt.label }}</option>
            </select>
          </div>
          <div>
            <label class="fieldLabel">ทิศทางที่นั่ง</label>
            <select v-model="form.colDirection">
              <option v-for="opt in colDirectionOptions" :key="opt.value" :value="opt.value">{{ opt.label }}</option>
            </select>
          </div>
          <div>
            <label class="fieldLabel">ป้ายแถว</label>
            <select v-model="form.rowLabelStyle">
              <option v-for="opt in labelStyleOptions" :key="opt.value" :value="opt.value">{{ opt.label }}</option>
            </select>
          </div>
          <div>
            <label class="fieldLabel">ป้ายที่นั่ง</label>
            <select v-model="form.colLabelStyle">
              <option v-for="opt in labelStyleOptions" :key="opt.value" :value="opt.value">{{ opt.label }}</option>
            </select>
          </div>
          <div>
            <label class="fieldLabel">คำนำหน้าแถว</label>
            <input v-model="form.rowPrefix" placeholder="เช่น แถว " />
          </div>
          <div>
            <label class="fieldLabel">คำนำหน้าที่นั่ง</label>
            <input v-model="form.colPrefix" placeholder="เช่น ที่นั่ง " />
          </div>
        </div>

        <p class="note">
          {{ directionHint }} · ตัวอย่างป้าย: <b>{{ sampleLabels.first.row }} / {{ sampleLabels.first.col }}</b>
          … <b>{{ sampleLabels.last.row }} / {{ sampleLabels.last.col }}</b>
          · {{ formatNumber(seatsCount) }} ที่นั่งใช้งาน
        </p>
        <p v-if="tooBig" class="note red">
          กริดรวมเกินเพดาน {{ formatNumber(MAX_TOTAL_CELLS) }} ช่อง — ลดจำนวนที่นั่งหรือช่องย่อย
        </p>

        <div class="formActions">
          <button
            v-if="mode === 'create'"
            type="button"
            class="primary"
            :disabled="saving"
            :aria-busy="saving || undefined"
            @click="createStand"
          >
            <i v-if="saving" class="bi bi-arrow-repeat animate-spin" aria-hidden="true" />สร้างแสตน
          </button>
          <button
            v-else
            type="button"
            class="primary"
            :disabled="saving || !hasAnyChanges"
            :aria-busy="saving || undefined"
            @click="saveAll"
          >
            <i v-if="saving" class="bi bi-arrow-repeat animate-spin" aria-hidden="true" />
            <PixelIcon v-else name="check" />บันทึกการตั้งค่าและผัง
          </button>
          <span v-if="mode === 'view' && !hasAnyChanges" class="small">
            ข้อมูลล่าสุดบันทึกแล้ว
          </span>
        </div>
      </section>

      <!-- ผังแสตน (มาร์กช่องบันได) -->
      <section class="card mapCard">
        <div class="cardhead mapHead">
          <div>
            <h2>ผังที่นั่ง (มาร์กช่องบันได)</h2>
            <p class="small">บล็อกแล้ว {{ blockedDraft.length }} ช่อง</p>
          </div>
          <div class="row mapActions">
            <button
              v-if="!seatMapTooLarge"
              type="button"
              class="slim"
              @click="seatMapFullscreen = true"
            >
              <PixelIcon name="grid" />เปิดเต็มจอ
            </button>
            <button type="button" class="slim" @click="clearBlocked">ล้างช่องทั้งหมด</button>
          </div>
        </div>

        <!-- Legend + โหมดมาร์ก/เลื่อน -->
        <div class="mapTools">
          <div class="legend mapLegend">
            <span class="line">
              <i class="swatch normal" aria-hidden="true" />
              ที่นั่งปกติ
            </span>
            <span class="line">
              <i class="swatch blocked" aria-hidden="true" />
              ช่องบันได/บล็อก
            </span>
          </div>
          <div class="group modeGroup">
            <button
              type="button"
              :class="{ selected: seatMapMode === 'mark' }"
              @click="seatMapMode = 'mark'"
            >
              <PixelIcon name="edit" />มาร์ก
            </button>
            <button
              type="button"
              :class="{ selected: seatMapMode === 'pan' }"
              @click="seatMapMode = 'pan'"
            >
              <PixelIcon name="prev" />เลื่อน
            </button>
          </div>
        </div>

        <p v-if="seatMapMode === 'pan'" class="note">
          โหมดเลื่อน: ลากเพื่อเลื่อนดูผัง (สลับเป็น "มาร์ก" เพื่อมาร์กช่อง)
        </p>

        <p
          v-if="seatMapTooLarge"
          class="notice"
        >
          ผังนี้มี {{ formatNumber(form.rows * form.cols) }} ที่นั่ง — ใหญ่เกินกว่าจะวาดบนจอได้ลื่น
          (เพดานแสดงผล 20,000 ที่นั่ง) · ลดจำนวนแถว/ที่นั่ง หรือยอมรับว่าจะมาร์กช่องด้วยผังไม่ได้
        </p>
        <SeatMapEditor
          v-else
          v-model:blocked="blockedDraft"
          :rows="form.rows"
          :cols="form.cols"
          :row-direction="form.rowDirection"
          :col-direction="form.colDirection"
          :row-label-style="form.rowLabelStyle"
          :col-label-style="form.colLabelStyle"
          :row-prefix="form.rowPrefix"
          :col-prefix="form.colPrefix"
          :pan-mode="seatMapMode === 'pan'"
        />

        <div v-if="mode === 'view' && blockedDirty" class="dirtyBar">
          <span>ผังที่นั่งมีการเปลี่ยนแปลงที่ยังไม่บันทึก</span>
          <button
            type="button"
            class="primary slim"
            :disabled="saving"
            :aria-busy="saving || undefined"
            @click="saveAll"
          >
            <i v-if="saving" class="bi bi-arrow-repeat animate-spin" aria-hidden="true" />บันทึก
          </button>
        </div>
        <p v-if="mode === 'create'" class="note">
          ช่องที่มาร์กจะถูกบันทึกพร้อมการสร้างแสตน
        </p>
      </section>

      <!-- Resize Modal -->
      <AppModal
        v-model="showResize"
        title="ปรับขนาดแสตน"
        :description="`มีผลกับกริดของทุกฉากในแสตนนี้ (${stuntCount} ฉาก) — ครอป/เติมพิกเซลยึดมุมบนซ้ายและเก็บ revision ให้ย้อนกลับได้`"
      >
        <div class="resizeForm">
          <div class="resizeGrid">
            <div>
              <label class="fieldLabel">แถว</label>
              <input v-model.number="resize.rows" type="number" min="1" />
            </div>
            <div>
              <label class="fieldLabel">ที่นั่งต่อแถว</label>
              <input v-model.number="resize.cols" type="number" min="1" />
            </div>
            <div>
              <label class="fieldLabel">ช่องย่อย/แถว</label>
              <input v-model.number="resize.subRows" type="number" min="1" max="16" />
            </div>
            <div>
              <label class="fieldLabel">ช่องย่อย/ที่นั่ง</label>
              <input v-model.number="resize.subCols" type="number" min="1" max="16" />
            </div>
          </div>
          <p class="small" :class="{ red: resizeTooBig }">
            กริดใหม่ {{ resizeSize.width }} × {{ resizeSize.height }} =
            {{ formatNumber(resizeSize.width * resizeSize.height) }} ช่อง
          </p>
        </div>
        <template #footer>
          <div class="row modalFoot">
            <button type="button" @click="showResize = false">ยกเลิก</button>
            <button
              type="button"
              class="primary"
              :disabled="resizeTooBig || saving"
              :aria-busy="saving || undefined"
              @click="applyResize"
            >
              <i v-if="saving" class="bi bi-arrow-repeat animate-spin" aria-hidden="true" />ยืนยันปรับขนาด
            </button>
          </div>
        </template>
      </AppModal>

      <!-- ขยายผังเต็มจอ (มาร์กนิ้วบนมือถือ) -->
      <Teleport to="body">
        <div
          v-if="seatMapFullscreen && !seatMapTooLarge"
          class="pixel-ref seatFullscreen"
        >
          <div class="seatFullscreenHead">
            <div class="line">
              <b class="seatFullscreenTitle">ผังที่นั่ง</b>
              <span class="pill">{{ blockedDraft.length }} ช่อง</span>
            </div>
            <div class="line seatFullscreenActions">
              <div class="group fullscreenMode">
                <button
                  type="button"
                  :class="{ selected: seatMapMode === 'mark' }"
                  @click="seatMapMode = 'mark'"
                >
                  <PixelIcon name="edit" />มาร์ก
                </button>
                <button
                  type="button"
                  :class="{ selected: seatMapMode === 'pan' }"
                  @click="seatMapMode = 'pan'"
                >
                  <PixelIcon name="prev" />เลื่อน
                </button>
              </div>
              <button
                v-if="mode === 'view' && blockedDirty"
                type="button"
                class="primary slim"
                :disabled="saving"
                :aria-busy="saving || undefined"
                @click="saveAll"
              >
                <i v-if="saving" class="bi bi-arrow-repeat animate-spin" aria-hidden="true" />บันทึก
              </button>
              <button
                type="button"
                class="icon"
                aria-label="ปิด"
                @click="seatMapFullscreen = false"
              >
                <PixelIcon name="x" />
              </button>
            </div>
          </div>
          <div class="seatFullscreenBody">
            <SeatMapEditor
              v-model:blocked="blockedDraft"
              :rows="form.rows"
              :cols="form.cols"
              :row-direction="form.rowDirection"
              :col-direction="form.colDirection"
              :row-label-style="form.rowLabelStyle"
              :col-label-style="form.colLabelStyle"
              :row-prefix="form.rowPrefix"
              :col-prefix="form.colPrefix"
              :pan-mode="seatMapMode === 'pan'"
            />
          </div>
        </div>
      </Teleport>
    </template>
  </div>
</template>

<style scoped>
.stands-page {
  display: grid;
  gap: 14px;
  min-width: 0;
}
.stands-page .title {
  margin-bottom: 0;
}
.stands-desc {
  margin: -8px 0 0;
}
.stands-page .notice {
  margin: 0;
}
.stands-page .notice.errorNotice {
  background: #fdecef;
  color: #8b1e2d;
}
.stands-page .skeleton {
  min-height: 160px;
  background: #f3f5f8;
}
.standBar {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 8px 12px;
  border-bottom: 1px solid var(--line);
  margin-bottom: 2px;
  min-width: 0;
}
.standBar .standTabs {
  border-bottom: 0;
  margin: 0;
  flex: 1;
  min-width: 0;
  gap: 18px;
  overflow-x: auto;
}
.standTabs button {
  white-space: nowrap;
}
.standSize {
  font: 600 13px/1 Arial, sans-serif;
  color: var(--muted);
}
.standTabs button.selected .standSize {
  color: var(--red);
}
.newStand {
  flex: none;
  margin: 0 0 8px auto;
  min-height: 48px;
}
.formGrid {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 12px;
  margin-top: 12px;
}
.formGrid .span2,
.resizeGrid .span2 {
  grid-column: 1 / -1;
}
.fieldLabel {
  display: block;
  font-size: 13px;
  font-weight: 600;
  color: var(--muted);
  margin-bottom: 4px;
}
.summaryBar {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 10px 12px;
  background: #f5f7fa;
  border: 1px solid var(--line);
  border-radius: 10px;
  padding: 10px 12px;
}
.summaryMain {
  font-size: 14px;
  font-weight: 600;
}
.summaryBar button {
  flex: none;
}
.formGrid + .note {
  margin-top: 12px;
}
.formActions {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 10px 12px;
  border-top: 1px solid var(--line);
  padding-top: 12px;
  margin-top: 16px;
}
.mapCard {
  min-width: 0;
}
.mapCard .mapHead {
  align-items: flex-start;
  flex-wrap: wrap;
  height: auto;
  margin-bottom: 10px;
}
.mapCard .mapHead h2 {
  margin: 0;
}
.mapCard .mapHead .small {
  margin-top: 2px;
}
.mapCard .mapActions {
  gap: 6px;
}
.mapTools {
  display: flex;
  align-items: center;
  justify-content: space-between;
  flex-wrap: wrap;
  gap: 8px 12px;
  margin: 0 0 10px;
}
.mapTools .mapLegend {
  margin-top: 0;
  gap: 12px;
}
.mapLegend .line {
  gap: 6px;
}
.mapLegend .swatch {
  display: inline-block;
  width: 12px;
  height: 12px;
  border-radius: 3px;
  flex: none;
}
.mapLegend .swatch.normal {
  background: #fff;
  border: 1px solid var(--line);
}
.mapLegend .swatch.blocked {
  background: #6b6f76;
}
.mapTools .modeGroup {
  flex: none;
  width: 196px;
  max-width: 100%;
  gap: 6px;
}
.modeGroup button {
  padding: 6px 10px;
  min-height: 48px;
}
.seatFullscreenActions .fullscreenMode {
  flex: none;
  width: 196px;
  max-width: 100%;
}
.fullscreenMode button {
  padding: 6px 10px;
  min-height: 48px;
}
.dirtyBar {
  display: flex;
  align-items: center;
  justify-content: space-between;
  flex-wrap: wrap;
  gap: 8px 10px;
  background: #fff3df;
  color: var(--amber);
  border-radius: 10px;
  padding: 10px 12px;
  margin-top: 12px;
  font-size: 14px;
  font-weight: 600;
}
.dirtyBar button {
  flex: none;
}
.resizeForm {
  display: grid;
  gap: 12px;
  padding-top: 8px;
}
.resizeGrid {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 12px;
}
.modalFoot {
  justify-content: flex-end;
  gap: 8px;
}
.modalFoot button {
  flex: 1;
  min-width: 0;
}
.seatFullscreen {
  position: fixed;
  inset: 0;
  z-index: 70;
  display: flex;
  flex-direction: column;
  background: var(--paper);
  color: var(--ink);
  font: 16px/1.5 "Noto Sans Thai", Tahoma, system-ui, sans-serif;
  font-variant-numeric: tabular-nums;
  overflow-wrap: anywhere;
}
.seatFullscreen * {
  box-sizing: border-box;
  min-width: 0;
}
.seatFullscreenHead {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 8px 12px;
  flex: none;
  min-height: 66px;
  padding: 8px 16px;
  background: white;
  border-bottom: 1px solid var(--line);
}
.seatFullscreenTitle {
  font-size: 19px;
  line-height: 1.45;
  font-weight: 700;
}
.seatFullscreenHead .pill {
  flex: none;
}
.seatFullscreenHead .seatFullscreenActions {
  margin-left: auto;
  flex-wrap: wrap;
  gap: 8px;
}
.seatFullscreenActions .icon {
  width: 48px;
  min-height: 48px;
  background: none;
  border: 0;
  padding: 0;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  color: var(--muted);
  cursor: pointer;
}
.seatFullscreenActions .icon:hover {
  background: #f0f2f5;
  color: var(--ink);
}
.seatFullscreenBody {
  min-height: 0;
  flex: 1;
  overflow: auto;
  padding: 16px;
}
@media (max-width: 600px) {
  .formGrid,
  .resizeGrid {
    grid-template-columns: repeat(2, minmax(0, 1fr));
    gap: 10px;
  }
  .standBar {
    border-bottom: 0;
    margin-bottom: 0;
  }
  .standTabs {
    flex-basis: 100%;
    border-bottom: 1px solid var(--line);
    padding-bottom: 0;
  }
  .newStand {
    margin-left: auto;
  }
  .mapCard .mapActions {
    width: 100%;
  }
  .mapCard .mapActions button {
    flex: 1;
  }
  .mapTools .modeGroup,
  .seatFullscreenActions .fullscreenMode {
    width: auto;
    flex: 1;
  }
  .seatFullscreenBody {
    padding: 10px;
  }
}
@media (max-width: 359px) {
  .formGrid,
  .resizeGrid {
    grid-template-columns: 1fr;
  }
  .formGrid .span2,
  .resizeGrid .span2 {
    grid-column: auto;
  }
  .seatFullscreenActions .group button {
    padding: 7px;
    font-size: 14px;
  }
}
</style>
