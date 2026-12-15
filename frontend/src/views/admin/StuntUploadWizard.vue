<script setup lang="ts">
/**
 * 🖼️ อัปโหลดรูป → พรีวิวทั้ง 2 ชุดสี (ด้าน A / ด้าน B) → เลือกด้านแล้วสร้างฉากใหม่ทันที
 *
 * ต่างจาก ImageConverter (แปลงรูปของฉากที่มีอยู่แล้ว): นี่คือจุดเริ่มต้นสร้างฉากจากรูป
 * โดยไม่ต้องกรอกฟอร์มก่อน — quantize 2 รอบด้วย palette A/B แล้วให้เลือกว่าจะไปอยู่ด้านไหน
 */
import { computed, nextTick, onBeforeUnmount, onMounted, reactive, ref, shallowRef, watch } from 'vue'
import { onBeforeRouteLeave, onBeforeRouteUpdate, useRoute, useRouter } from 'vue-router'
import CopyStuntModal from '@/components/stunts/CopyStuntModal.vue'
import AppButton from '@/components/ui/AppButton.vue'
import AppCard from '@/components/ui/AppCard.vue'
import AppEmptyState from '@/components/ui/AppEmptyState.vue'
import PixelPaletteGuidance from '@/components/PixelPaletteGuidance.vue'
import { usePixelConversion } from '@/composables/usePixelConversion'
import { useAuthStore } from '@/stores/auth'
import { paletteSignature } from '@/lib/pixelImport'
import type { ApiError } from '@/services/api'
import { absoluteApiUrl } from '@/services/publicApi'
import { coverLayout, fitFrame, frameAspect, sourceRect } from '@/lib/crop'
import { colorCounts, filledCount, toApiGrid, type Grid } from '@/lib/grid'
import { errorMessage, formatNumber } from '@/lib/format'
import { nextStuntCode } from '@/lib/stuntCode'
import type { DitherMode } from '@/lib/quantize'
import { createGridCanvas, lookupFromColors } from '@/lib/renderer'
import * as eventsService from '@/services/events'
import * as palettesService from '@/services/palettes'
import * as standsService from '@/services/stands'
import * as stuntsService from '@/services/stunts'
import type { ColorOut, EventOut, PaletteOut, StandOut, StuntCreate, StuntOut } from '@/types/domain'

const route = useRoute()
const router = useRouter()
const eventId = computed(() => Number(route.params.eventId))
const conversion = usePixelConversion()
const auth = useAuthStore()
let active = true

const event = ref<EventOut | null>(null)
const stands = ref<StandOut[]>([])
const palettes = ref<PaletteOut[]>([])
const standId = ref<number | null>(null)
const loading = ref(true)
const error = ref('')
const message = ref('')
const showCopy = ref(false)
const loadingSource = ref(false)
const importedSource = ref<Pick<StuntOut, 'notes' | 'is_main'> | null>(null)

const stand = computed(() => stands.value.find((s) => s.id === standId.value) ?? null)
const paletteA = computed(() => palettes.value.find((p) => p.id === event.value?.palette_a_id) ?? null)
const paletteB = computed(() => palettes.value.find((p) => p.id === event.value?.palette_b_id) ?? null)
const missingSides = computed(() => (['A', 'B'] as const).filter((side) => !(side === 'A' ? paletteA.value : paletteB.value)?.colors.length))

const gridWidth = computed(() => stand.value?.grid_width ?? 0)
const gridHeight = computed(() => stand.value?.grid_height ?? 0)
const seatAspect = computed(() => stand.value?.seat_aspect_ratio ?? 1)
const aspect = computed(() => frameAspect(gridWidth.value, gridHeight.value, seatAspect.value))

async function load() {
  loading.value = true
  error.value = ''
  try {
    const [ev, st, pl, existingStunts] = await Promise.all([
      eventsService.getEvent(eventId.value),
      standsService.listStands(eventId.value),
      palettesService.listPalettes(eventId.value),
      stuntsService.listStunts(eventId.value),
    ])
    if (!active) return
    event.value = ev
    stands.value = st
    palettes.value = pl
    standId.value = st[0]?.id ?? null
    if (!code.value.trim()) {
      code.value = nextStuntCode(existingStunts)
    }
  } catch (e) {
    error.value = errorMessage(e)
  } finally {
    loading.value = false
  }
}

onMounted(load)

// ── frame / crop ─────────────────────────────────────────────────
const frameBox = ref<HTMLElement | null>(null)
const boxW = ref(480)
let resizeObserver: ResizeObserver | null = null

const frame = computed(() => fitFrame(Math.min(boxW.value, 560), 420, aspect.value))
const frameW = computed(() => frame.value.width)
const frameH = computed(() => frame.value.height)

const base = ref<HTMLCanvasElement | null>(null)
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
  void nextTick(() => {
    drawCrop()
    scheduleCompute()
  })
}

function rebuildWith(quarterTurn: boolean, transform: (ctx: CanvasRenderingContext2D) => void) {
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
  if (file && !loadingSource.value) void selectImage(file)
}

function onDrop(event: DragEvent) {
  const file = event.dataTransfer?.files[0]
  if (file && !creating.value && !loadingSource.value) void selectImage(file)
}

async function selectImage(file: File, source?: StuntOut) {
  importedSource.value = null
  error.value = ''
  message.value = ''
  conversion.invalidate()
  resultA.value = null
  resultB.value = null
  computing.value = false
  base.value = null
  imageName.value = ''
  try {
    const canvas = await conversion.decode(file)
    if (!canvas) return
    imageName.value = file.name
    if (source) importedSource.value = source
    setBase(canvas)
  } catch (e) {
    if (active) error.value = errorMessage(e)
  }
}

async function convertSource(scene: StuntOut, destinationStandId: number, destinationCode: string) {
  if (loadingSource.value) return
  loadingSource.value = true
  error.value = ''
  try {
    const media = scene.reference_image_path ? await stuntsService.getMediaUrls(scene.id) : null
    const url = absoluteApiUrl(media?.reference_url ?? scene.preview_url)
    if (!url) throw new Error('ไม่พบรูปของฉากต้นทาง')
    const image = await fetch(url)
    if (!image.ok) throw new Error('โหลดรูปของฉากต้นทางไม่สำเร็จ')
    const blob = await image.blob()
    if (!active) return
    standId.value = destinationStandId
    code.value = destinationCode
    title.value = scene.title
    ownerName.value = scene.owner_name ?? ''
    section.value = scene.section ?? ''
    await selectImage(new File([blob], scene.code, { type: blob.type }), scene)
  } catch (err) {
    if (active) error.value = errorMessage(err)
  } finally {
    loadingSource.value = false
  }
}

// ── ปรับแต่ง + quantize (2 palettes) ─────────────────────────────
const adjust = reactive({ brightness: 0, contrast: 0, saturation: 0, sharpness: 0 })
const dither = ref<DitherMode>('none')
const ditherStrength = ref(0.6)
const despeckleOn = ref(false)

const resultA = ref<Grid | null>(null)
const resultB = ref<Grid | null>(null)
const canvasA = ref<HTMLCanvasElement | null>(null)
const canvasB = ref<HTMLCanvasElement | null>(null)
const computing = ref(false)

function scheduleCompute() {
  resultA.value = null
  resultB.value = null
  computing.value = Boolean(base.value && (paletteA.value?.colors.length || paletteB.value?.colors.length) && gridWidth.value && gridHeight.value)
  if (computing.value) conversion.schedule((token) => void compute(token))
  else conversion.invalidate()
}

function runQuantizeFor(image: ImageData, colors: ColorOut[]): Promise<Grid | null> {
  if (!colors.length) return Promise.resolve(null)
  return conversion.quantize({
    data: new Uint8ClampedArray(image.data),
    gw: image.width, gh: image.height, adjust: { ...adjust },
    colors: colors.map(({ id, hex }) => ({ id, hex })),
    options: {
      dither: dither.value, ditherStrength: ditherStrength.value, allowedIds: new Set(colors.map((c) => c.id)),
      alphaThreshold: 16, backgroundColor: null, backgroundTolerance: 0,
    },
    despeckleOn: despeckleOn.value,
  })
}

async function compute(token: number) {
  const src = base.value
  if (!src || !conversion.isCurrent(token)) return
  try {
    const gw = gridWidth.value
    const gh = gridHeight.value
    const pa = paletteA.value?.colors ?? []
    const pb = paletteB.value?.colors ?? []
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
    const image = context.getImageData(0, 0, gw, gh)
    const [a, b] = await Promise.all([runQuantizeFor(image, pa), runQuantizeFor(image, pb)])
    if (!conversion.isCurrent(token)) return
    resultA.value = a
    resultB.value = b
    await nextTick()
    if (!conversion.isCurrent(token)) return
    drawResult(canvasA.value, a, pa)
    drawResult(canvasB.value, b, pb)
  } catch (e) {
    if (conversion.isCurrent(token)) error.value = errorMessage(e)
  } finally {
    if (conversion.isCurrent(token)) computing.value = false
  }
}

function drawResult(canvas: HTMLCanvasElement | null, grid: Grid | null, colors: ColorOut[]): void {
  if (!canvas || !grid) return
  const gw = gridWidth.value
  const gh = gridHeight.value
  const lookup = lookupFromColors(colors)
  const off = createGridCanvas(grid, gw, gh, lookup)
  canvas.width = gw
  canvas.height = gh
  const ctx = canvas.getContext('2d')
  if (!ctx) return
  ctx.imageSmoothingEnabled = false
  ctx.drawImage(off, 0, 0)
}

const countsA = computed(() => (resultA.value ? colorCounts(resultA.value) : new Map<number, number>()))
const countsB = computed(() => (resultB.value ? colorCounts(resultB.value) : new Map<number, number>()))
const filledA = computed(() => (resultA.value ? filledCount(resultA.value) : 0))
const filledB = computed(() => (resultB.value ? filledCount(resultB.value) : 0))
const total = computed(() => gridWidth.value * gridHeight.value)

const usageA = computed(() => (paletteA.value?.colors ?? []).map((c) => ({ color: c, count: countsA.value.get(c.id) ?? 0 })))
const usageB = computed(() => (paletteB.value?.colors ?? []).map((c) => ({ color: c, count: countsB.value.get(c.id) ?? 0 })))

const resultDisplay = computed(() => {
  const ratio = gridHeight.value > 0 ? gridWidth.value / gridHeight.value : 1
  let width = 320
  let height = width / ratio
  if (height > 240) {
    height = 240
    width = height * ratio
  }
  return { width: `${Math.round(width)}px`, height: `${Math.round(height)}px` }
})

// ── create ───────────────────────────────────────────────────────
const code = ref('')
const title = ref('')
const ownerName = ref('')
const section = ref('')
const creating = ref(false)

interface SceneAttempt {
  eventId: number
  body: StuntCreate
  userId: number | undefined
  width: number
  height: number
  paletteId: number
  paletteSignature: string
  grid: Array<number | null>
}

const pendingCreate = shallowRef<SceneAttempt | null>(null)
const pendingWrite = shallowRef<{ attempt: SceneAttempt; scene: StuntOut } | null>(null)
let allowNavigate = false
onBeforeRouteLeave(() => allowNavigate || !creating.value)
onBeforeRouteUpdate(() => !creating.value)

function matchesAttempt(scene: StuntOut, attempt: SceneAttempt) {
  const body = attempt.body
  return scene.event_id === attempt.eventId && scene.stand_id === body.stand_id &&
    scene.side === body.side && (!body.code || scene.code === body.code) &&
    scene.grid_width === attempt.width && scene.grid_height === attempt.height
}

async function writeGrid(retry: boolean) {
  const pending = pendingWrite.value
  if (!pending) return
  const { attempt, scene } = pending
  if (!matchesAttempt(scene, attempt)) throw new Error('ข้อมูลฉากเปลี่ยน กรุณาเปิดฉากเพื่อตรวจสอบก่อนบันทึก')
  if (retry) {
    const [latestScene, currentEvent, palettes] = await Promise.all([
      stuntsService.getStunt(scene.id, true),
      eventsService.getEvent(attempt.eventId, true),
      palettesService.listPalettes(attempt.eventId, true),
    ])
    const binding = scene.side === 'A' ? currentEvent.palette_a_id : currentEvent.palette_b_id
    const palette = palettes.find((entry) => entry.id === binding)
    if (!matchesAttempt(latestScene, attempt) || palette?.id !== attempt.paletteId ||
        paletteSignature(palette.colors) !== attempt.paletteSignature) {
      throw new Error('ฉากหรือชุดสีเปลี่ยน กรุณาเปิดฉากแล้วแปลงรูปใหม่')
    }
  }
  await stuntsService.saveGrid(scene.id, { grid_data: attempt.grid })
  pendingWrite.value = null
  message.value = 'บันทึกรูปลงฉากแล้ว'
  openScene(scene)
}

function openScene(scene: StuntOut) {
  allowNavigate = true
  void router.push({ name: 'stunt-studio', params: { stuntId: scene.id } })
}

async function retryGrid() {
  if (creating.value || !pendingWrite.value) return
  creating.value = true
  error.value = ''
  try {
    await writeGrid(true)
  } catch (e) {
    error.value = errorMessage(e)
  } finally {
    creating.value = false
  }
}

async function verifyCreate() {
  const attempt = pendingCreate.value
  if (!attempt) return
  if (!attempt.body.code) {
    pendingCreate.value = null
    error.value = 'ไม่ได้ระบุรหัสฉาก กรุณาตรวจสอบในรายการฉากว่าฉากถูกสร้างแล้วหรือไม่'
    scheduleCompute()
    return
  }
  try {
    const matches = (await stuntsService.listStunts(attempt.eventId, true)).find((item) => item.code === attempt.body.code)
    pendingCreate.value = null
    if (!matches) {
      error.value = 'ยังไม่พบฉากรหัสนี้ในกิจกรรม สามารถลองสร้างด้วยรหัสเดิมได้'
      scheduleCompute()
      return
    }
    const sameAuthor = attempt.userId != null && matches.created_by === attempt.userId
    if (!sameAuthor || !matchesAttempt(matches, attempt) || matches.title !== attempt.body.title ||
        matches.section !== attempt.body.section || (matches.owner_name ?? null) !== attempt.body.owner_name || matches.has_grid) {
      error.value = 'พบฉากที่ใช้รหัสนี้แล้ว กรุณาตรวจสอบฉากในรายการก่อนสร้างใหม่'
      scheduleCompute()
      return
    }
    pendingWrite.value = { attempt, scene: matches }
    error.value = 'พบฉากที่สร้างแล้ว กดบันทึกรูปอีกครั้งเพื่อใช้ผลแปลงเดิม'
  } catch (e) {
    error.value = 'ยังตรวจสอบการสร้างฉากไม่ได้ กรุณาลองตรวจสอบอีกครั้ง: ' + errorMessage(e)
  }
}

async function checkCreate() {
  if (creating.value || !pendingCreate.value) return
  creating.value = true
  try {
    await verifyCreate()
  } finally {
    creating.value = false
  }
}

async function createStunt(side: 'A' | 'B') {
  if (!event.value || !stand.value || creating.value || loadingSource.value || computing.value || pendingCreate.value || pendingWrite.value) return
  const grid = side === 'A' ? resultA.value : resultB.value
  const palette = side === 'A' ? paletteA.value : paletteB.value
  if (!grid || !palette || !title.value.trim()) return
  const attempt: SceneAttempt = {
    eventId: event.value.id,
    userId: auth.user?.id,
    body: {
      code: code.value.trim() || null, title: title.value.trim(), owner_name: ownerName.value.trim() || null,
      section: section.value.trim() || null, stand_id: stand.value.id, side,
      notes: importedSource.value?.notes, is_main: importedSource.value?.is_main,
    },
    width: gridWidth.value, height: gridHeight.value, paletteId: palette.id,
    paletteSignature: paletteSignature(palette.colors), grid: toApiGrid(grid),
  }
  creating.value = true
  error.value = ''
  message.value = ''
  try {
    const [latestEvent, latestPalettes] = await Promise.all([
      eventsService.getEvent(attempt.eventId, true),
      palettesService.listPalettes(attempt.eventId, true),
    ])
    const binding = side === 'A' ? latestEvent.palette_a_id : latestEvent.palette_b_id
    const latestPalette = latestPalettes.find((entry) => entry.id === binding)
    if (latestPalette?.id !== attempt.paletteId || paletteSignature(latestPalette.colors) !== attempt.paletteSignature) {
      event.value = latestEvent
      palettes.value = latestPalettes
      throw new Error('ชุดสีเปลี่ยนแล้ว กรุณารอผลแปลงใหม่ก่อนสร้างฉาก')
    }
    if (!active || grid !== (side === 'A' ? resultA.value : resultB.value)) return
    try {
      const scene = await stuntsService.createStunt(attempt.eventId, attempt.body)
      pendingWrite.value = { attempt, scene }
    } catch (e) {
      const status = (e as ApiError).status
      if (status && status < 500 && status !== 408) throw e
      pendingCreate.value = attempt
      await verifyCreate()
      return
    }
    await writeGrid(false)
  } catch (e) {
    error.value = errorMessage(e)
  } finally {
    creating.value = false
  }
}

function backToStunts() {
  void router.push({ name: 'event-stunts', params: { eventId: eventId.value } })
}

// ── wiring ───────────────────────────────────────────────────────
watch([zoom, offsetX, offsetY, frameW, frameH], () => {
  drawCrop()
  scheduleCompute()
}, { flush: 'sync' })
watch(cropCanvas, (el) => {
  if (el) drawCrop()
})
watch(adjust, scheduleCompute, { deep: true, flush: 'sync' })
watch([
  dither, ditherStrength, despeckleOn, standId, paletteA, paletteB, gridWidth, gridHeight,
  () => paletteSignature(paletteA.value?.colors ?? []),
  () => paletteSignature(paletteB.value?.colors ?? []),
], scheduleCompute, { flush: 'sync' })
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
  <div class="space-y-4">
    <div class="flex flex-wrap items-center gap-2">
      <AppButton variant="secondary" size="sm" @click="backToStunts">
        <template #icon><i class="bi bi-arrow-left" aria-hidden="true" /></template>
        กลับไปฉาก
      </AppButton>
      <div class="min-w-0">
        <h2 class="font-display text-title-m font-bold truncate">
          อัปโหลดรูปสร้างฉาก
          <span v-if="event" class="text-ink-2">· {{ event.name }}</span>
        </h2>
        <p class="text-caption text-ink-2">เลือกรูป → พรีวิว 2 ชุดสี → เลือกด้าน A/B → สร้างฉาก</p>
      </div>
    </div>

    <p v-if="error" class="rounded-control border border-danger/30 bg-danger-soft px-3 py-2 text-caption text-danger">{{ error }}</p>
    <p v-if="message" class="rounded-control border border-ok-line bg-ok-soft px-3 py-2 text-caption text-ok-strong">{{ message }}</p>

    <div v-if="loading" class="h-64 rounded-card border border-line bg-surface skeleton-shimmer" />

    <AppButton v-else-if="!event" size="sm" variant="secondary" @click="load">ลองโหลดใหม่</AppButton>

    <AppButton v-if="event && !loading && stands.length" variant="secondary" :loading="loadingSource" :disabled="creating || !!pendingWrite || !!pendingCreate"
      @click="showCopy = true">
      <template #icon><i class="bi bi-copy" aria-hidden="true" /></template>
      เลือกจากโครงการอื่น
    </AppButton>
    <CopyStuntModal v-if="event && stands.length" v-model="showCopy"
      :key="eventId" :event-id="eventId" :stands="stands" :default-code="code" @copied="openScene" @convert="convertSource" />

    <PixelPaletteGuidance v-if="event && !loading" :event-name="event.name" :sides="missingSides" />

    <AppEmptyState
      v-if="event && !loading && stands.length === 0"
      icon="bi-grid-3x3-gap"
      title="ยังไม่มีแสตน"
      description="ต้องสร้างแสตนก่อนจึงจะอัปโหลดรูปสร้างฉากได้"
    >
      <AppButton size="sm" :to="{ name: 'event-stands', params: { eventId } }">กลับไปตั้งค่าแสตน</AppButton>
    </AppEmptyState>

    <AppCard v-if="pendingWrite" :padded="true">
      <p class="mb-3 font-semibold" role="status">สร้างฉาก {{ pendingWrite.scene.code }} แล้ว · รอการบันทึกรูป</p>
      <div class="flex flex-wrap gap-2">
        <AppButton :disabled="creating" @click="retryGrid">บันทึกรูปอีกครั้ง</AppButton>
        <AppButton variant="secondary" :disabled="creating" @click="openScene(pendingWrite.scene)">เปิดฉากใน Pixel Studio</AppButton>
      </div>
    </AppCard>
    <AppCard v-else-if="pendingCreate" :padded="true">
      <p class="mb-3" role="status">กำลังตรวจสอบว่าฉาก {{ pendingCreate.body.code }} ถูกสร้างแล้วหรือยัง</p>
      <AppButton :disabled="creating" @click="checkCreate">ตรวจสอบการสร้างฉาก</AppButton>
    </AppCard>

    <fieldset v-else-if="event && !loading && stands.length && missingSides.length < 2" :disabled="creating" class="min-w-0 space-y-4" :class="{ 'pointer-events-none': creating }">
      <div class="grid items-start gap-4 lg:grid-cols-2">
        <!-- ฝั่งซ้าย: เลือกรูป + ครอป -->
        <AppCard :padded="true">
          <div class="mb-3 flex flex-wrap items-center justify-between gap-2">
            <h3 class="font-display text-title-m font-bold">1) เลือกรูป + ครอป</h3>
            <div class="flex items-center gap-2">
              <label class="block text-caption text-ink-2">แสตน</label>
              <select v-model.number="standId" class="field !w-auto !py-1.5">
                <option v-for="s in stands" :key="s.id" :value="s.id">{{ s.name }} ({{ s.grid_width }}×{{ s.grid_height }})</option>
              </select>
            </div>
          </div>

          <div ref="frameBox" class="w-full" data-testid="pixel-converter-drop" @dragover.prevent @drop.prevent="onDrop">
            <div v-if="!base" class="grid place-items-center rounded-control border border-line bg-canvas px-4 py-16 text-center">
              <div>
                <i class="bi bi-image text-3xl text-ink-3" aria-hidden="true" />
                <p class="mt-2 text-sm font-semibold">เลือกรูปเพื่อเริ่ม</p>
                <p class="mt-1 text-caption text-ink-2">PNG · JPG · WEBP ไม่เกิน 10 MB</p>
                <label class="mt-4 inline-flex h-9 cursor-pointer items-center gap-1.5 rounded-control bg-brand px-3 text-[13px] font-semibold text-white hover:bg-brand-strong">
                  <i class="bi bi-upload" aria-hidden="true" />
                  เลือกรูป
                  <input type="file" accept="image/*" class="hidden" @change="onFile" />
                </label>
              </div>
            </div>
            <div v-else class="flex justify-center">
              <canvas
                ref="cropCanvas"
                class="block cursor-grab touch-none rounded-control active:cursor-grabbing"
                @pointerdown="onPointerDown"
                @pointermove="onPointerMove"
                @wheel.prevent="onWheel"
              />
            </div>
          </div>

          <div v-if="base" class="mt-3 space-y-2">
            <div class="flex flex-wrap gap-1.5">
              <AppButton size="sm" variant="secondary" @click="rotate90">หมุน 90°</AppButton>
              <AppButton size="sm" variant="secondary" @click="flipH">พลิกซ้าย–ขวา</AppButton>
              <AppButton size="sm" variant="secondary" @click="flipV">พลิกบน–ล่าง</AppButton>
              <label class="inline-flex h-9 cursor-pointer items-center gap-1.5 rounded-control border border-line bg-surface px-3 text-[13px] font-semibold hover:bg-canvas">
                <i class="bi bi-upload" aria-hidden="true" />
                เปลี่ยนรูป
                <input type="file" accept="image/*" class="hidden" @change="onFile" />
              </label>
            </div>
            <label class="flex items-center gap-2 text-sm">
              <span class="w-16 text-caption text-ink-2">ซูม</span>
              <input
                :value="zoom"
                type="range"
                min="1"
                max="4"
                step="0.05"
                class="w-full accent-brand"
                @input="setZoom(Number(($event.target as HTMLInputElement).value))"
              />
              <span class="w-10 text-right text-caption tabular-nums">{{ zoom.toFixed(1) }}×</span>
            </label>
            <p class="text-caption text-ink-3">
              ลากบนภาพเพื่อเลื่อน · ภาพถูกล็อกอัตราส่วนเดียวกับแสตน
              <span v-if="imageName">· {{ imageName }}</span>
            </p>
          </div>
        </AppCard>

        <!-- ฝั่งขวา: ปรับแต่ง -->
        <AppCard :padded="true">
          <h3 class="font-display text-title-m font-bold mb-3">2) ปรับแต่ง</h3>
          <div class="space-y-2.5">
            <label class="flex items-center gap-3 text-sm">
              <span class="w-24 text-caption text-ink-2">ความสว่าง</span>
              <input v-model.number="adjust.brightness" type="range" min="-100" max="100" class="w-full accent-brand" />
              <span class="w-10 text-right text-caption tabular-nums">{{ adjust.brightness }}</span>
            </label>
            <label class="flex items-center gap-3 text-sm">
              <span class="w-24 text-caption text-ink-2">คอนทราสต์</span>
              <input v-model.number="adjust.contrast" type="range" min="-100" max="100" class="w-full accent-brand" />
              <span class="w-10 text-right text-caption tabular-nums">{{ adjust.contrast }}</span>
            </label>
            <label class="flex items-center gap-3 text-sm">
              <span class="w-24 text-caption text-ink-2">ความอิ่มสี</span>
              <input v-model.number="adjust.saturation" type="range" min="-100" max="100" class="w-full accent-brand" />
              <span class="w-10 text-right text-caption tabular-nums">{{ adjust.saturation }}</span>
            </label>
            <label class="flex items-center gap-3 text-sm">
              <span class="w-24 text-caption text-ink-2">ความคม</span>
              <input v-model.number="adjust.sharpness" type="range" min="0" max="100" class="w-full accent-brand" />
              <span class="w-10 text-right text-caption tabular-nums">{{ adjust.sharpness }}</span>
            </label>

            <div class="grid gap-2 sm:grid-cols-2">
              <label class="block text-sm">
                <span class="mb-1 block text-caption text-ink-2">Dither</span>
                <select v-model="dither" class="field">
                  <option value="none">ไม่มี (โลโก้/ตัวหนังสือ)</option>
                  <option value="floyd">Floyd–Steinberg (ภาพถ่าย)</option>
                  <option value="bayer">Ordered Bayer 4×4</option>
                </select>
              </label>
              <label class="flex items-end gap-2 text-sm">
                <span class="flex-1">
                  <span class="mb-1 block text-caption text-ink-2">ความแรง dither</span>
                  <input v-model.number="ditherStrength" type="range" min="0" max="1" step="0.05" class="w-full accent-brand" />
                </span>
                <span class="w-10 pb-3 text-right text-caption tabular-nums">{{ ditherStrength.toFixed(2) }}</span>
              </label>
            </div>

            <label class="flex items-center gap-2 text-sm">
              <input v-model="despeckleOn" type="checkbox" class="h-4 w-4" />
              ลบจุดเดี่ยว (despeckle)
            </label>
          </div>
        </AppCard>
      </div>

      <!-- ผลลัพธ์: 2 ชุดสี -->
      <AppCard :padded="true">
        <div class="mb-2 flex flex-wrap items-center justify-between gap-2">
          <h3 class="font-display text-title-m font-bold">3) เลือกด้าน</h3>
          <span class="text-caption" :class="computing ? 'text-warn' : 'text-ink-2'">
            {{ computing ? 'กำลังประมวลผล…' : `${formatNumber(total)} ช่องต่อด้าน` }}
          </span>
        </div>

        <div class="grid gap-4 md:grid-cols-2">
          <div class="rounded-control bg-canvas p-3">
            <div class="mb-2 flex items-center justify-between">
              <span class="inline-flex items-center rounded-full bg-brand-tint px-2 py-0.5 text-[11px] font-bold text-brand">ด้าน A</span>
              <span class="text-caption text-ink-2">{{ paletteA?.name ?? '— ไม่มีชุดสี —' }}</span>
            </div>
            <div v-if="resultA" class="max-w-full overflow-auto rounded-control border border-line bg-surface p-2">
              <canvas ref="canvasA" class="block" style="image-rendering: pixelated" :style="resultDisplay" />
            </div>
            <div v-else class="grid aspect-[4/3] place-items-center rounded-control border border-line bg-surface text-caption text-ink-3">
              {{ computing ? 'กำลังแปลง…' : 'ยังไม่มีผลลัพธ์' }}
            </div>
            <p class="mt-1 text-caption text-ink-3">{{ filledA }} / {{ formatNumber(total) }} ช่องมีสี</p>
            <div class="mt-2 flex flex-wrap gap-1">
              <span
                v-for="row in usageA"
                :key="row.color.id"
                class="inline-flex items-center gap-1 rounded-full border border-ink-3/30 bg-surface px-1.5 py-0.5 text-[10px] text-ink-2"
                :title="row.color.name_th"
              >
                <span class="h-3 w-3 rounded-full border border-ink-3/30" :style="{ backgroundColor: row.color.hex }" aria-hidden="true" />
                {{ row.color.code }} {{ row.count }}
              </span>
            </div>
          </div>

          <div class="rounded-control bg-canvas p-3">
            <div class="mb-2 flex items-center justify-between">
              <span class="inline-flex items-center rounded-full bg-surface px-2 py-0.5 text-[11px] font-bold text-ink-2">ด้าน B</span>
              <span class="text-caption text-ink-2">{{ paletteB?.name ?? '— ไม่มีชุดสี —' }}</span>
            </div>
            <div v-if="resultB" class="max-w-full overflow-auto rounded-control border border-line bg-surface p-2">
              <canvas ref="canvasB" class="block" style="image-rendering: pixelated" :style="resultDisplay" />
            </div>
            <div v-else class="grid aspect-[4/3] place-items-center rounded-control border border-line bg-surface text-caption text-ink-3">
              {{ computing ? 'กำลังแปลง…' : 'ยังไม่มีผลลัพธ์' }}
            </div>
            <p class="mt-1 text-caption text-ink-3">{{ filledB }} / {{ formatNumber(total) }} ช่องมีสี</p>
            <div class="mt-2 flex flex-wrap gap-1">
              <span
                v-for="row in usageB"
                :key="row.color.id"
                class="inline-flex items-center gap-1 rounded-full border border-ink-3/30 bg-surface px-1.5 py-0.5 text-[10px] text-ink-2"
                :title="row.color.name_th"
              >
                <span class="h-3 w-3 rounded-full border border-ink-3/30" :style="{ backgroundColor: row.color.hex }" aria-hidden="true" />
                {{ row.color.code }} {{ row.count }}
              </span>
            </div>
          </div>
        </div>

        <!-- ฟอร์มสร้าง -->
        <div class="mt-4 border-t border-line pt-4">
          <h4 class="mb-2 text-caption font-bold text-ink-2">ตั้งชื่อฉาก แล้วเลือกด้านที่จะสร้าง</h4>
          <div class="grid gap-2 sm:grid-cols-3">
            <input v-model="code" class="field" placeholder="รหัสฉาก เช่น CODE_01 (เว้นว่างให้ระบบสร้างได้)" />
            <input v-model="title" class="field" placeholder="ชื่อฉาก เช่น เปิดตัว" />
            <input v-model="section" class="field" placeholder="กลุ่ม/ช่วง (ไม่บังคับ)" />
            <div class="sm:col-span-3">
              <label for="upload-stunt-owner" class="mb-1 block text-caption font-semibold text-ink-2">เจ้าของรูป / ผู้ออกแบบ (ไม่บังคับ)</label>
              <input id="upload-stunt-owner" v-model="ownerName" class="field" maxlength="120" />
            </div>
          </div>
          <div class="mt-3 flex flex-wrap gap-2">
            <AppButton :disabled="!resultA || computing || creating || !title.trim()" :loading="creating" @click="createStunt('A')">
              <template #icon><i class="bi bi-plus-lg" aria-hidden="true" /></template>
              สร้างเป็นด้าน A
            </AppButton>
            <AppButton variant="secondary" :disabled="!resultB || computing || creating || !title.trim()" :loading="creating" @click="createStunt('B')">
              <template #icon><i class="bi bi-plus-lg" aria-hidden="true" /></template>
              สร้างเป็นด้าน B
            </AppButton>
          </div>
          <p class="mt-2 text-caption text-ink-3">สร้างแล้วจะเปิด Pixel Studio ให้แก้ไขต่อได้ทันที</p>
        </div>
      </AppCard>
    </fieldset>
  </div>
</template>
