<script setup lang="ts">
import { computed, nextTick, onBeforeUnmount, onMounted, reactive, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import PixelIcon from '@/components/pixel/PixelIcon.vue'
import PixelPaletteGuidance from '@/components/PixelPaletteGuidance.vue'
import PixelTitle from '@/components/pixel/PixelTitle.vue'
import { usePixelConversion } from '@/composables/usePixelConversion'
import { useFieldGuard } from '@/composables/useFieldGuard'
import { paletteSignature, pendingImportKey } from '@/lib/pixelImport'
import { coverLayout, fitFrame, frameAspect, sourceRect } from '@/lib/crop'
import { colorCounts, encodeRle, filledCount, type Grid } from '@/lib/grid'
import { errorMessage, formatNumber } from '@/lib/format'
import type { DitherMode } from '@/lib/quantize'
import { createGridCanvas } from '@/lib/renderer'
import * as eventsService from '@/services/events'
import * as palettesService from '@/services/palettes'
import * as standsService from '@/services/stands'
import * as stuntsService from '@/services/stunts'
import type { PaletteOut, StandOut, StuntOut } from '@/types/domain'

const route = useRoute()
const router = useRouter()
const stuntId = computed(() => Number(route.params.stuntId))
const eventId = computed(() => Number(route.params.eventId))
const conversion = usePixelConversion()
const eventName = ref('')
let active = true

const stunt = ref<StuntOut | null>(null)
const stand = ref<StandOut | null>(null)
const palettes = ref<PaletteOut[]>([])
const loading = ref(true)
const error = ref('')
const message = ref('')
const fieldGuard = useFieldGuard(() => stunt.value?.event_id ?? null)
const fieldEditable = fieldGuard.editable
const fieldLockedMessage = fieldGuard.lockedMessage

const side = ref<'A' | 'B'>('A')
const eventPaletteA = ref<number | null>(null)
const eventPaletteB = ref<number | null>(null)

const gridWidth = computed(() => stunt.value?.grid_width ?? 0)
const gridHeight = computed(() => stunt.value?.grid_height ?? 0)

const paletteId = computed(() =>
  side.value === 'A' ? eventPaletteA.value : eventPaletteB.value,
)
const palette = computed(
  () => palettes.value.find((p) => p.id === paletteId.value) ?? null,
)
const colors = computed(() => palette.value?.colors ?? [])

const aspect = computed(() =>
  stand.value
    ? frameAspect(gridWidth.value, gridHeight.value, stand.value.seat_aspect_ratio)
    : 1,
)

const missingSides = computed(() =>
  (['A', 'B'] as const).filter((candidate) => {
    const id = candidate === 'A' ? eventPaletteA.value : eventPaletteB.value
    return !palettes.value.some((entry) => entry.id === id && entry.colors.length)
  }),
)

async function load() {
  loading.value = true
  error.value = ''
  try {
    const st = await stuntsService.getStunt(stuntId.value, true)
    if (!active) return
    if (!Number.isSafeInteger(eventId.value)) {
      await router.replace({ name: 'event-stunt-convert', params: { eventId: st.event_id, stuntId: st.id }, query: route.query, hash: route.hash })
      return
    }
    if (st.event_id !== eventId.value) throw new Error('ฉากนี้ไม่อยู่ในกิจกรรมที่เปิด')
    const [currentStand, currentPalettes, ev] = await Promise.all([
      standsService.getStand(st.stand_id),
      palettesService.listPalettes(st.event_id),
      eventsService.getEvent(st.event_id),
    ])
    if (!active) return
    if (currentStand.event_id !== st.event_id) throw new Error('ผังแสตนของฉากไม่อยู่ในกิจกรรมนี้')
    eventName.value = ev.name
    stand.value = currentStand
    palettes.value = currentPalettes
    eventPaletteA.value = ev.palette_a_id
    eventPaletteB.value = ev.palette_b_id
    side.value = st.side
    stunt.value = st
    resetAllowed()
  } catch (e) {
    if (active) error.value = errorMessage(e)
  } finally {
    if (active) loading.value = false
  }
}

onMounted(load)

function resetAllowed() {
  allowed.value = new Set(colors.value.map((c) => c.id))
}

watch([paletteId, () => paletteSignature(colors.value)], () => {
  resetAllowed()
  scheduleCompute()
}, { flush: 'sync' })

const canUseSideB = computed(() => !missingSides.value.includes('B'))

function setSide(next: 'A' | 'B') {
  if (next === 'B' && !canUseSideB.value) return
  side.value = next
  scheduleCompute()
}

// ── frame / crop ─────────────────────────────────────────────────
const frameBox = ref<HTMLElement | null>(null)
const boxW = ref(480)
let resizeObserver: ResizeObserver | null = null

const frame = computed(() => fitFrame(Math.min(boxW.value, 560), 420, aspect.value))
const frameW = computed(() => frame.value.width)
const frameH = computed(() => frame.value.height)

const base = ref<HTMLCanvasElement | null>(null)
const originalFile = ref<File | null>(null)
const imageName = ref('')
const cropCanvas = ref<HTMLCanvasElement | null>(null)
const zoom = ref(1)
const offsetX = ref(0)
const offsetY = ref(0)

const layout = computed(() => {
  const src = base.value
  if (!src) return null
  return coverLayout(src.width, src.height, frameW.value, frameH.value, zoom.value, offsetX.value, offsetY.value)
})

function clampOffsets() {
  const src = base.value
  if (!src) return
  const scale = Math.max(frameW.value / src.width, frameH.value / src.height) * zoom.value
  const maxX = Math.max(0, (src.width * scale - frameW.value) / 2)
  const maxY = Math.max(0, (src.height * scale - frameH.value) / 2)
  offsetX.value = Math.min(maxX, Math.max(-maxX, offsetX.value))
  offsetY.value = Math.min(maxY, Math.max(-maxY, offsetY.value))
}

function drawCrop() {
  const canvas = cropCanvas.value
  const src = base.value
  const l = layout.value
  if (!canvas || !src || !l) return
  const dpr = window.devicePixelRatio || 1
  canvas.width = Math.round(frameW.value * dpr)
  canvas.height = Math.round(frameH.value * dpr)
  canvas.style.width = `${frameW.value}px`
  canvas.style.height = `${frameH.value}px`
  const ctx = canvas.getContext('2d')
  if (!ctx) return
  ctx.setTransform(dpr, 0, 0, dpr, 0, 0)
  ctx.fillStyle = '#1F2328'
  ctx.fillRect(0, 0, frameW.value, frameH.value)
  ctx.imageSmoothingEnabled = true
  ctx.imageSmoothingQuality = 'high'
  ctx.drawImage(src, l.x, l.y, l.drawW, l.drawH)
  // เส้นแบ่งสามส่วน (ช่วยจัดองค์ประกอบ)
  ctx.strokeStyle = 'rgba(255,255,255,.35)'
  ctx.lineWidth = 1
  ctx.beginPath()
  for (let i = 1; i <= 2; i += 1) {
    ctx.moveTo((frameW.value * i) / 3, 0)
    ctx.lineTo((frameW.value * i) / 3, frameH.value)
    ctx.moveTo(0, (frameH.value * i) / 3)
    ctx.lineTo(frameW.value, (frameH.value * i) / 3)
  }
  ctx.stroke()
  ctx.strokeStyle = 'rgba(255,255,255,.85)'
  ctx.strokeRect(0.5, 0.5, frameW.value - 1, frameH.value - 1)
}

let panning = false
let lastPanX = 0
let lastPanY = 0

function onPointerDown(event: PointerEvent) {
  if (!base.value) return
  panning = true
  lastPanX = event.clientX
  lastPanY = event.clientY
  cropCanvas.value?.setPointerCapture(event.pointerId)
  event.preventDefault()
}

function onPointerMove(event: PointerEvent) {
  if (!panning || !cropCanvas.value) return
  const rect = cropCanvas.value.getBoundingClientRect()
  const factor = frameW.value / Math.max(1, rect.width)
  offsetX.value += (event.clientX - lastPanX) * factor
  offsetY.value += (event.clientY - lastPanY) * factor
  lastPanX = event.clientX
  lastPanY = event.clientY
  clampOffsets()
  drawCrop()
  scheduleCompute()
}

function onPointerUp() {
  panning = false
}

function onWheel(event: WheelEvent) {
  if (!base.value) return
  const factor = event.deltaY < 0 ? 1.12 : 1 / 1.12
  setZoom(zoom.value * factor)
}

function setZoom(value: number) {
  zoom.value = Math.min(4, Math.max(1, value))
  clampOffsets()
  drawCrop()
  scheduleCompute()
}

function setBase(canvas: HTMLCanvasElement, resetOffsets = true) {
  base.value = canvas
  if (resetOffsets) {
    zoom.value = 1
    offsetX.value = 0
    offsetY.value = 0
  }
  clampOffsets()
  // ⚠️ canvas ในเทมเพลตถูก mount *หลัง* base เปลี่ยน (v-if)
  // ⇒ drawCrop() ทันทีจะเจอ ref = null และภาพ preview จะว่างถาวร
  void nextTick(() => {
    drawCrop()
    scheduleCompute()
  })
}

function rebuildWith(
  quarterTurn: boolean,
  transform: (ctx: CanvasRenderingContext2D) => void,
) {
  const src = base.value
  if (!src) return
  const c = document.createElement('canvas')
  c.width = quarterTurn ? src.height : src.width
  c.height = quarterTurn ? src.width : src.height
  const ctx = c.getContext('2d')
  if (!ctx) return
  transform(ctx)
  setBase(c, false)
}

function rotate90() {
  rebuildWith(true, (ctx) => {
    const src = base.value!
    ctx.translate(src.height / 2, src.width / 2)
    ctx.rotate(Math.PI / 2)
    ctx.drawImage(src, -src.width / 2, -src.height / 2)
  })
}

function flipH() {
  rebuildWith(false, (ctx) => {
    const src = base.value!
    ctx.translate(src.width, 0)
    ctx.scale(-1, 1)
    ctx.drawImage(src, 0, 0)
  })
}

function flipV() {
  rebuildWith(false, (ctx) => {
    const src = base.value!
    ctx.translate(0, src.height)
    ctx.scale(1, -1)
    ctx.drawImage(src, 0, 0)
  })
}

function onFile(event: Event) {
  const input = event.target as HTMLInputElement
  const file = input.files?.[0]
  input.value = ''
  if (file) void selectImage(file)
}

function onDrop(event: DragEvent) {
  const file = event.dataTransfer?.files[0]
  if (file) void selectImage(file)
}

async function selectImage(file: File) {
  error.value = ''
  message.value = ''
  conversion.invalidate()
  resultGrid.value = null
  computing.value = false
  base.value = null
  originalFile.value = null
  uploadedRefFile.value = null
  imageName.value = ''
  try {
    const canvas = await conversion.decode(file)
    if (!canvas) return
    originalFile.value = file
    imageName.value = file.name
    setBase(canvas)
  } catch (e) {
    if (active) error.value = errorMessage(e)
  }
}

// ── settings ─────────────────────────────────────────────────────
const adjust = reactive({ brightness: 0, contrast: 0, saturation: 0, sharpness: 0 })
const dither = ref<DitherMode>('none')
const ditherStrength = ref(0.6)
const allowed = ref<Set<number>>(new Set())
const useBackground = ref(false)
const backgroundHex = ref('#FFFFFF')
const backgroundTolerance = ref(10)
const despeckleOn = ref(false)

const resultGrid = ref<Grid | null>(null)
const resultCanvas = ref<HTMLCanvasElement | null>(null)
const computing = ref(false)

function scheduleCompute() {
  resultGrid.value = null
  computing.value = Boolean(base.value && palette.value && colors.value.length && gridWidth.value && gridHeight.value)
  if (computing.value) conversion.schedule((token) => void compute(token))
  else conversion.invalidate()
}

function toggleColor(id: number) {
  const next = new Set(allowed.value)
  if (next.has(id)) next.delete(id)
  else next.add(id)
  allowed.value = next
}

async function compute(token: number) {
  const src = base.value
  if (!src || !conversion.isCurrent(token)) return
  try {
    const gw = gridWidth.value
    const gh = gridHeight.value
    const crop = coverLayout(src.width, src.height, frameW.value, frameH.value, zoom.value, offsetX.value, offsetY.value)
    const rect = sourceRect(crop, frameW.value, frameH.value, src.width, src.height)
    const out = document.createElement('canvas')
    out.width = gw
    out.height = gh
    const context = out.getContext('2d')
    if (!context) throw new Error('ไม่สามารถเตรียมภาพตัวอย่างได้')
    context.imageSmoothingEnabled = true
    context.imageSmoothingQuality = 'high'
    context.drawImage(src, rect.sx, rect.sy, rect.sw, rect.sh, 0, 0, gw, gh)
    const grid = await conversion.quantize({
      data: context.getImageData(0, 0, gw, gh).data,
      gw, gh, adjust: { ...adjust },
      colors: colors.value.map(({ id, hex }) => ({ id, hex })),
      options: {
        dither: dither.value, ditherStrength: ditherStrength.value, allowedIds: new Set(allowed.value),
        alphaThreshold: 16, backgroundColor: useBackground.value ? backgroundHex.value : null,
        backgroundTolerance: backgroundTolerance.value,
      },
      despeckleOn: despeckleOn.value,
    })
    if (!conversion.isCurrent(token)) return
    resultGrid.value = grid
    await nextTick()
    if (conversion.isCurrent(token)) drawResult()
  } catch (e) {
    if (conversion.isCurrent(token)) error.value = errorMessage(e)
  } finally {
    if (conversion.isCurrent(token)) computing.value = false
  }
}

function drawResult() {
  const canvas = resultCanvas.value
  const grid = resultGrid.value
  if (!canvas || !grid) return
  const gw = gridWidth.value
  const gh = gridHeight.value
  const lookup = new Map(colors.value.map((c) => [c.id, c.hex]))
  const off = createGridCanvas(grid, gw, gh, lookup)
  canvas.width = gw
  canvas.height = gh
  const ctx = canvas.getContext('2d')
  if (!ctx) return
  ctx.imageSmoothingEnabled = false
  ctx.drawImage(off, 0, 0)
}

const counts = computed(() => (resultGrid.value ? colorCounts(resultGrid.value) : new Map()))
const filled = computed(() => (resultGrid.value ? filledCount(resultGrid.value) : 0))
const total = computed(() => gridWidth.value * gridHeight.value)

const colorUsage = computed(() =>
  colors.value.map((c) => ({ color: c, count: counts.value.get(c.id) ?? 0 })),
)

/** ขนาดแสดงผลของ canvas ผลลัพธ์ — ใหญ่พอเห็นชัด แต่ไม่ล้นจอ (wrapper เลื่อนได้) */
const resultDisplay = computed(() => {
  const ratio = gridHeight.value > 0 ? gridWidth.value / gridHeight.value : 1
  let width = 560
  let height = width / ratio
  if (height > 320) {
    height = 320
    width = height * ratio
  }
  return { width: `${Math.round(width)}px`, height: `${Math.round(height)}px` }
})

// ── apply ────────────────────────────────────────────────────────
const matchesSceneSide = computed(() => side.value === stunt.value?.side)
const applying = ref(false)
const uploadedRefFile = ref<File | null>(null)

async function applyToStudio() {
  const scene = stunt.value
  const grid = resultGrid.value
  if (!grid || !scene || !palette.value || !matchesSceneSide.value || computing.value || applying.value) return
  if (!fieldEditable.value) {
    error.value = fieldLockedMessage.value || 'ยังแก้ไขเนื้อหาไม่ได้ในขณะนี้'
    return
  }
  applying.value = true
  const key = pendingImportKey(scene.id)
  try {
    if (originalFile.value && uploadedRefFile.value !== originalFile.value) {
      try {
        await stuntsService.uploadReference(scene.id, originalFile.value)
        uploadedRefFile.value = originalFile.value
      } catch {
        // ไม่บล็อกการส่งผลแปลงไป Studio หากภาพต้นฉบับเกินขนาด/ไม่รองรับ
      }
    }
    sessionStorage.setItem(key, JSON.stringify({
      width: gridWidth.value,
      height: gridHeight.value,
      rle: encodeRle(grid),
      at: Date.now(),
      context: {
        eventId: scene.event_id,
        stuntId: scene.id,
        standId: scene.stand_id,
        side: scene.side,
        paletteId: palette.value.id,
        paletteSignature: paletteSignature(palette.value.colors),
      },
    }))
    const failure = await router.push({ name: 'stunt-studio', params: { stuntId: scene.id } })
    if (failure) sessionStorage.removeItem(key)
  } catch (e) {
    sessionStorage.removeItem(key)
    error.value = errorMessage(e)
  } finally {
    applying.value = false
  }
}

const uploadingRef = ref(false)

async function uploadReference() {
  const file = originalFile.value
  if (!stunt.value || !file || uploadingRef.value) return
  if (!fieldEditable.value) {
    error.value = fieldLockedMessage.value || 'ยังแก้ไขเนื้อหาไม่ได้ในขณะนี้'
    return
  }
  uploadingRef.value = true
  error.value = ''
  try {
    await stuntsService.uploadReference(stunt.value.id, file)
    uploadedRefFile.value = file
    if (active && file === originalFile.value) message.value = 'อัปโหลดภาพอ้างอิงแล้ว'
  } catch (e) {
    error.value = errorMessage(e)
  } finally {
    uploadingRef.value = false
  }
}

function backToStunts() {
  if (!Number.isSafeInteger(eventId.value)) { void router.push({ name: 'admin-home' }); return }
  void router.push({ name: 'event-stunts', params: { eventId: eventId.value } })
}

// ── wiring ───────────────────────────────────────────────────────
watch([zoom, offsetX, offsetY, frameW, frameH], () => {
  drawCrop()
  scheduleCompute()
}, { flush: 'sync' })

// canvas อาจถูก mount ทีหลัง (v-if) — วาดเมื่อ ref พร้อม
watch(cropCanvas, (el) => {
  if (el) drawCrop()
})
watch(adjust, scheduleCompute, { deep: true, flush: 'sync' })
watch(
  [
    dither,
    ditherStrength,
    useBackground,
    backgroundHex,
    backgroundTolerance,
    despeckleOn,
    allowed,
    gridWidth,
    gridHeight,
  ],
  scheduleCompute,
  { flush: 'sync' },
)

watch(frameBox, (el) => {
  resizeObserver?.disconnect()
  resizeObserver = null
  if (!el) return
  resizeObserver = new ResizeObserver((entries) => {
    const width = entries[0]?.contentRect.width
    if (width) boxW.value = width
  })
  resizeObserver.observe(el)
})

onMounted(() => {
  window.addEventListener('pointerup', onPointerUp)
  drawCrop()
})

onBeforeUnmount(() => {
  window.removeEventListener('pointerup', onPointerUp)
  resizeObserver?.disconnect()
  active = false
})
</script>

<template>
  <div class="pixel-ref converterPage">
    <PixelTitle title="แปลงรูปเป็นพิกเซล">
      <template #badge>
        <span v-if="stunt" class="pill converterScene">{{ stunt.code }} {{ stunt.title }}</span>
      </template>
      <template #actions>
        <button type="button" class="text" @click="backToStunts">
          <PixelIcon name="left" /><span>กลับไปฉาก</span>
        </button>
      </template>
    </PixelTitle>

    <div class="converterSub">
      <p class="small">
        กริด {{ gridWidth }} × {{ gridHeight }} · {{ formatNumber(total) }} ช่อง
      </p>
      <div class="group sideSwitch">
        <button
          type="button"
          :class="{ selected: side === 'A' }"
          @click="setSide('A')"
        >
          ด้าน A
        </button>
        <button
          type="button"
          :class="{ selected: side === 'B' }"
          :disabled="!canUseSideB"
          @click="setSide('B')"
        >
          ด้าน B
        </button>
      </div>
    </div>

    <p v-if="error" class="notice errorNotice">{{ error }}</p>
    <p v-if="message" class="notice good">{{ message }}</p>
    <p
      v-if="fieldLockedMessage"
      role="status"
      class="notice"
      :class="fieldEditable ? '' : 'errorNotice'"
    >
      {{ fieldLockedMessage }}
    </p>

    <div v-if="loading" class="card skeleton" />

    <button v-else-if="!stunt || !stand" type="button" class="slim loadRetry" @click="load">ลองโหลดใหม่</button>

    <PixelPaletteGuidance v-if="!loading && stunt && stand" :event-name="eventName" :sides="missingSides" />

    <div v-if="!loading && stunt && stand && colors.length" class="cols converterCols">
      <!-- ฝั่งซ้าย: crop -->
      <section class="card">
        <div class="cardhead cropHead">
          <h2>ครอปภาพ</h2>
          <label class="slim fileBtn">
            <i class="bi bi-upload" aria-hidden="true" />
            เลือกรูป
            <input type="file" accept="image/*" class="hidden" @change="onFile" />
          </label>
        </div>

        <div ref="frameBox" class="dropZone" data-testid="pixel-converter-drop" @dragover.prevent @drop.prevent="onDrop">
          <div v-if="!base" class="dropEmpty">
            <div>
              <PixelIcon name="image" class="dropIcon" />
              <p class="dropTitle">ลากวางหรือเลือกรูป</p>
              <p class="small">PNG · JPG · WEBP ไม่เกิน 10 MB</p>
            </div>
          </div>
          <div v-else class="cropWrap">
            <canvas
              ref="cropCanvas"
              class="cropCanvas"
              @pointerdown="onPointerDown"
              @pointermove="onPointerMove"
              @wheel.prevent="onWheel"
            />
          </div>
        </div>

        <div v-if="base" class="cropControls">
          <div class="row">
            <button type="button" class="slim" @click="rotate90">หมุน 90°</button>
            <button type="button" class="slim" @click="flipH">พลิกซ้าย–ขวา</button>
            <button type="button" class="slim" @click="flipV">พลิกบน–ล่าง</button>
            <button
              type="button"
              class="slim"
              :disabled="uploadingRef || !fieldEditable || !originalFile"
              :aria-busy="uploadingRef || undefined"
              @click="uploadReference"
            >
              <i v-if="uploadingRef" class="bi bi-arrow-repeat animate-spin" aria-hidden="true" />อัปโหลดเป็นภาพอ้างอิง
            </button>
          </div>
          <label class="sliderRow zoomRow">
            <span class="sliderLabel">ซูม</span>
            <input
              :value="zoom"
              type="range"
              min="1"
              max="4"
              step="0.05"
              class="rangeInput"
              @input="setZoom(Number(($event.target as HTMLInputElement).value))"
            />
            <span class="sliderValue">{{ zoom.toFixed(1) }}×</span>
          </label>
          <p class="small">
            ลากบนภาพเพื่อเลื่อน · ภาพถูกล็อกอัตราส่วนเดียวกับแสตน
            <span v-if="imageName">· {{ imageName }}</span>
          </p>
        </div>
      </section>

      <!-- ฝั่งขวา: ปรับแต่ง -->
      <section class="card">
        <div class="cardhead">
          <h2>ปรับแต่ง</h2>
        </div>

        <div class="adjustList">
          <label class="sliderRow">
            <span class="sliderLabel">ความสว่าง</span>
            <input v-model.number="adjust.brightness" type="range" min="-100" max="100" class="rangeInput" />
            <span class="sliderValue">{{ adjust.brightness }}</span>
          </label>
          <label class="sliderRow">
            <span class="sliderLabel">คอนทราสต์</span>
            <input v-model.number="adjust.contrast" type="range" min="-100" max="100" class="rangeInput" />
            <span class="sliderValue">{{ adjust.contrast }}</span>
          </label>
          <label class="sliderRow">
            <span class="sliderLabel">ความอิ่มสี</span>
            <input v-model.number="adjust.saturation" type="range" min="-100" max="100" class="rangeInput" />
            <span class="sliderValue">{{ adjust.saturation }}</span>
          </label>
          <label class="sliderRow">
            <span class="sliderLabel">ความคม</span>
            <input v-model.number="adjust.sharpness" type="range" min="0" max="100" class="rangeInput" />
            <span class="sliderValue">{{ adjust.sharpness }}</span>
          </label>

          <div class="pairGrid">
            <label class="fieldBlock">
              <span class="fieldLabel">Dither</span>
              <select v-model="dither">
                <option value="none">ไม่มี (โลโก้/ตัวหนังสือ)</option>
                <option value="floyd">Floyd–Steinberg (ภาพถ่าย)</option>
                <option value="bayer">Ordered Bayer 4×4</option>
              </select>
            </label>
            <label class="fieldBlock">
              <span class="fieldLabel">ความแรง dither</span>
              <span class="sliderRow inlineSlider">
                <input v-model.number="ditherStrength" type="range" min="0" max="1" step="0.05" class="rangeInput" />
                <span class="sliderValue">{{ ditherStrength.toFixed(2) }}</span>
              </span>
            </label>
          </div>

          <label class="checkLabel">
            <input v-model="despeckleOn" type="checkbox" class="checkInput" />
            ลบจุดเดี่ยว (despeckle)
          </label>

          <div class="bgBlock">
            <label class="checkLabel">
              <input v-model="useBackground" type="checkbox" class="checkInput" />
              ทำสีพื้นหลังให้เป็นช่องว่าง
            </label>
            <div v-if="useBackground" class="bgRow">
              <input v-model="backgroundHex" type="color" class="colorSwatch" aria-label="สีพื้นหลัง" />
              <input v-model="backgroundHex" class="hexInput" />
              <label class="toleranceLabel">
                ความคลาดได้
                <input v-model.number="backgroundTolerance" type="range" min="0" max="30" class="rangeInput" />
                {{ backgroundTolerance }}
              </label>
            </div>
          </div>
        </div>

        <div class="colorBlock">
          <div class="between colorHead">
            <span class="colorTitle">สีที่ใช้ ({{ allowed.size }}/{{ colors.length }})</span>
            <button type="button" class="link" @click="resetAllowed">ใช้ทุกสี</button>
          </div>
          <div class="colorGrid">
            <button
              v-for="color in colors"
              :key="color.id"
              type="button"
              class="colorChip"
              :class="{ off: !allowed.has(color.id) }"
              :aria-pressed="allowed.has(color.id)"
              @click="toggleColor(color.id)"
            >
              <i class="colorDot" :style="{ backgroundColor: color.hex }" aria-hidden="true" />
              {{ color.code }}
            </button>
          </div>
        </div>
      </section>
    </div>

    <!-- ผลลัพธ์ -->
    <section v-if="resultGrid" class="card resultCard">
      <div class="cardhead resultHead">
        <h2>ผลลัพธ์</h2>
        <span class="small" :class="{ amber: computing }">
          {{ computing ? 'กำลังประมวลผล…' : `${formatNumber(filled)} / ${formatNumber(total)} ช่องมีสี` }}
        </span>
      </div>
      <div class="resultGrid">
        <div class="resultCanvasWrap">
          <canvas
            ref="resultCanvas"
            class="resultCanvas"
            style="image-rendering: pixelated"
            :style="resultDisplay"
          />
        </div>
        <div class="usageList">
          <div
            v-for="row in colorUsage"
            :key="row.color.id"
            class="usageRow"
          >
            <i class="usageDot" :style="{ backgroundColor: row.color.hex }" aria-hidden="true" />
            <span class="usageCode">{{ row.color.code }}</span>
            <span class="usageName">{{ row.color.name_th }}</span>
            <span class="usageCount">{{ formatNumber(row.count) }}</span>
          </div>
        </div>
      </div>
      <div class="resultActions">
        <p v-if="!matchesSceneSide" class="small">ฉากนี้ใช้ชุดสีด้าน {{ stunt?.side }} เลือกด้านนี้ก่อนนำเข้า Pixel Studio</p>
        <button
          type="button"
          class="primary"
          :disabled="!fieldEditable || !resultGrid || filled === 0 || computing || applying || !matchesSceneSide"
          :aria-busy="applying || undefined"
          @click="applyToStudio"
        >
          <i v-if="applying" class="bi bi-arrow-repeat animate-spin" aria-hidden="true" />
          <i v-else class="bi bi-brush" aria-hidden="true" />ส่งไปที่ Studio
        </button>
        <p class="small">ผลลัพธ์จะกลายเป็น 1 ขั้น undo ใน Studio — กด Undo ได้ถ้าไม่ชอบ</p>
      </div>
    </section>
  </div>
</template>

<style scoped>
.converterPage {
  display: grid;
  gap: 14px;
  min-width: 0;
  padding-bottom: 8px;
}
.converterPage .title {
  margin-bottom: 0;
  align-items: flex-start;
}
.converterPage .title .row {
  flex: 1 1 auto;
  min-width: 0;
  flex-wrap: wrap;
}
.converterPage .title h1 {
  min-width: 0;
  overflow-wrap: anywhere;
}
.converterPage .title .actions {
  flex: 0 0 auto;
}
.converterPage .title .actions button {
  white-space: nowrap;
}
.converterScene {
  max-width: 100%;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.converterSub {
  display: flex;
  align-items: center;
  justify-content: space-between;
  flex-wrap: wrap;
  gap: 8px 12px;
  margin: -10px 0 0;
}
.converterSub .sideSwitch {
  flex: none;
  width: 220px;
  max-width: 100%;
  gap: 6px;
}
.converterSub .sideSwitch button {
  padding: 6px 10px;
  min-height: 48px;
}
.converterPage .notice {
  margin: 0;
}
.converterPage .notice.errorNotice {
  background: #fdecef;
  color: #8b1e2d;
}
.converterPage .skeleton {
  min-height: 256px;
  background: #f3f5f8;
}
.loadRetry {
  justify-self: start;
}
.converterPage .cardhead {
  height: auto;
  flex-wrap: wrap;
  margin-bottom: 12px;
}
.converterPage .cardhead h2 {
  margin: 0;
}
.cropHead {
  min-height: 36px;
}
.fileBtn {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  gap: 8px;
  min-height: 48px;
  padding: 8px 14px;
  border: 1px solid #d8dde4;
  border-radius: 10px;
  background: white;
  color: var(--ink);
  font-weight: 600;
  font-size: 14px;
  cursor: pointer;
  transition: background 0.15s;
  white-space: nowrap;
  flex: none;
}
@media (hover: hover) {
  .fileBtn:hover {
    background: #f0f2f5;
  }
}
.dropZone {
  width: 100%;
  min-width: 0;
}
.dropEmpty {
  display: grid;
  place-items: center;
  text-align: center;
  min-height: 240px;
  padding: 32px 16px;
  background: #f6f7f9;
  border: 1px solid var(--line);
  border-radius: 12px;
}
.dropIcon {
  display: block;
  width: 34px;
  height: 34px;
  margin: 0 auto;
  color: var(--muted);
}
.dropTitle {
  margin-top: 10px;
  font-size: 15px;
  font-weight: 600;
}
.cropWrap {
  display: flex;
  justify-content: center;
  overflow: auto;
  max-width: 100%;
}
.cropCanvas {
  display: block;
  cursor: grab;
  touch-action: none;
  border-radius: 10px;
}
.cropCanvas:active {
  cursor: grabbing;
}
.cropControls {
  display: grid;
  gap: 10px;
  margin-top: 12px;
}
.cropControls .row {
  gap: 6px;
}
.sliderRow {
  display: flex;
  align-items: center;
  gap: 10px;
  min-width: 0;
}
.sliderLabel {
  width: 96px;
  flex: none;
  font-size: 13px;
  font-weight: 600;
  color: var(--muted);
}
.zoomRow .sliderLabel {
  width: 64px;
}
.rangeInput {
  flex: 1;
  width: 100%;
  min-width: 0;
  min-height: 48px;
  padding: 0;
  border: 0;
  border-radius: 0;
  background: transparent;
  accent-color: var(--red);
  cursor: pointer;
}
.sliderValue {
  width: 44px;
  flex: none;
  text-align: right;
  font-size: 14px;
  color: var(--muted);
  font-variant-numeric: tabular-nums;
}
.adjustList {
  display: grid;
  gap: 8px;
  margin-top: 12px;
}
.pairGrid {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 12px;
  align-items: end;
}
.fieldBlock {
  display: block;
  min-width: 0;
}
.fieldLabel {
  display: block;
  font-size: 13px;
  font-weight: 600;
  color: var(--muted);
  margin-bottom: 4px;
}
.inlineSlider {
  min-height: 48px;
}
.checkLabel {
  display: flex;
  align-items: center;
  gap: 8px;
  min-height: 48px;
  font-size: 15px;
  cursor: pointer;
}
.checkInput {
  width: 20px;
  min-width: 20px;
  height: 20px;
  min-height: 20px;
  padding: 0;
  border: 1px solid #c6cfd9;
  border-radius: 5px;
  background: white;
  accent-color: var(--red);
  flex: none;
  cursor: pointer;
}
.bgBlock {
  border-top: 1px solid var(--line);
  padding-top: 8px;
  margin-top: 4px;
}
.bgRow {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 8px;
  margin-top: 6px;
}
.colorSwatch {
  width: 48px;
  min-width: 48px;
  height: 48px;
  min-height: 48px;
  padding: 4px;
  border: 1px solid #d8dde4;
  border-radius: 10px;
  background: white;
  cursor: pointer;
  flex: none;
}
.hexInput {
  width: 130px;
  max-width: 100%;
  flex: none;
}
.toleranceLabel {
  display: flex;
  align-items: center;
  gap: 6px;
  flex: 1;
  min-width: 170px;
  font-size: 13px;
  color: var(--muted);
}
.toleranceLabel .rangeInput {
  min-width: 0;
  flex: 1;
}
.colorBlock {
  border-top: 1px solid var(--line);
  margin-top: 14px;
  padding-top: 12px;
}
.colorBlock .colorHead {
  gap: 8px;
  margin-bottom: 8px;
}
.colorTitle {
  font-size: 13px;
  font-weight: 600;
  color: var(--muted);
}
.colorHead .link {
  flex: none;
  min-height: 48px;
}
.colorGrid {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(76px, 1fr));
  gap: 8px;
}
.colorGrid .colorChip {
  width: 100%;
  min-height: 48px;
  padding: 4px 8px;
  gap: 6px;
  font-size: 13px;
  font-weight: 600;
  border-radius: 10px;
}
.colorGrid .colorChip:not(.off) {
  border-color: #e6b7bf;
  background: var(--redbg);
  color: var(--red);
}
.colorGrid .colorChip.off {
  border-color: var(--line);
  background: #f1f3f6;
  color: var(--muted);
  text-decoration: line-through;
}
.colorDot {
  display: inline-block;
  width: 13px;
  height: 13px;
  border-radius: 50%;
  border: 1px solid #00000024;
  flex: none;
}
.resultCard {
  min-width: 0;
}
.resultGrid {
  display: grid;
  grid-template-columns: minmax(0, 1fr) 260px;
  gap: 14px;
  align-items: start;
}
.resultCanvasWrap {
  max-width: 100%;
  overflow: auto;
  background: #f6f7f9;
  border: 1px solid var(--line);
  border-radius: 10px;
  padding: 8px;
}
.resultCanvas {
  display: block;
}
.usageList {
  display: grid;
  gap: 6px;
  min-width: 0;
}
.usageRow {
  display: flex;
  align-items: center;
  gap: 8px;
  font-size: 13px;
  min-width: 0;
}
.usageDot {
  width: 14px;
  height: 14px;
  border-radius: 4px;
  border: 1px solid #00000024;
  flex: none;
}
.usageCode {
  font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace;
  font-weight: 600;
  flex: none;
}
.usageName {
  flex: 1;
  min-width: 0;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  color: var(--muted);
}
.usageCount {
  margin-left: auto;
  flex: none;
  color: var(--muted);
  font-variant-numeric: tabular-nums;
}
.resultActions {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 8px 10px;
  margin-top: 16px;
}
.resultActions .small {
  flex-basis: 100%;
}
@media (max-width: 960px) {
  .resultGrid {
    grid-template-columns: 1fr;
  }
}
@media (max-width: 700px) {
  .converterSub .sideSwitch {
    width: 100%;
  }
  .pairGrid {
    grid-template-columns: 1fr;
  }
  .bgRow {
    align-items: stretch;
  }
  .toleranceLabel {
    flex-basis: 100%;
  }
  .cropControls .row > * {
    flex: 1 1 auto;
  }
}
@media (max-width: 359px) {
  .sliderLabel {
    width: 74px;
  }
  .converterSub .sideSwitch {
    width: 100%;
  }
}
</style>
