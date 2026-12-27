<script setup lang="ts">
/**
 * 🖼️ อัปโหลดรูป → พรีวิวทั้ง 2 ชุดสี (ด้าน A / ด้าน B) → เลือกด้านแล้วสร้างฉากใหม่ทันที
 *
 * ต่างจาก ImageConverter (แปลงรูปของฉากที่มีอยู่แล้ว): นี่คือจุดเริ่มต้นสร้างฉากจากรูป
 * โดยไม่ต้องกรอกฟอร์มก่อน — quantize 2 รอบด้วย palette A/B แล้วให้เลือกว่าจะไปอยู่ด้านไหน
 */
import { computed, nextTick, onBeforeUnmount, onMounted, reactive, ref, shallowRef, watch } from 'vue'
import { RouterLink, onBeforeRouteLeave, onBeforeRouteUpdate, useRoute, useRouter } from 'vue-router'
import CopyStuntModal from '@/components/stunts/CopyStuntModal.vue'
import AppEmptyState from '@/components/ui/AppEmptyState.vue'
import PixelIcon from '@/components/pixel/PixelIcon.vue'
import PixelPaletteGuidance from '@/components/PixelPaletteGuidance.vue'
import PixelTitle from '@/components/pixel/PixelTitle.vue'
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
  createdSceneWarning.value = null
  error.value = ''
  message.value = ''
  conversion.invalidate()
  resultA.value = null
  resultB.value = null
  computing.value = false
  base.value = null
  originalFile.value = null
  imageName.value = ''
  try {
    const canvas = await conversion.decode(file)
    if (!canvas) return
    originalFile.value = file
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
    const extMap: Record<string, string> = {
      'image/png': 'png',
      'image/jpeg': 'jpg',
      'image/webp': 'webp',
    }
    const ext = extMap[blob.type] ?? 'png'
    await selectImage(new File([blob], `${scene.code}.${ext}`, { type: blob.type || 'image/png' }), scene)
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
const createdSceneWarning = shallowRef<{ scene: StuntOut; message: string } | null>(null)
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
  if (originalFile.value) {
    try {
      await stuntsService.uploadReference(scene.id, originalFile.value)
    } catch (e) {
      createdSceneWarning.value = {
        scene,
        message: `สร้างฉาก ${scene.code} แล้ว แต่บันทึกรูปต้นฉบับไม่สำเร็จ: ${errorMessage(e)}`,
      }
      return
    }
  }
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
  <div class="pixel-ref uploadPage">
    <PixelTitle title="อัปโหลดรูปสร้างฉาก">
      <template #badge>
        <span v-if="event" class="pill uploadEvent">{{ event.name }}</span>
      </template>
      <template #actions>
        <button type="button" class="text" @click="backToStunts">
          <PixelIcon name="left" /><span>กลับไปฉาก</span>
        </button>
      </template>
    </PixelTitle>
    <p class="small uploadDesc">เลือกรูป → พรีวิว 2 ชุดสี → เลือกด้าน A/B → สร้างฉาก</p>

    <p v-if="error" class="notice errorNotice">{{ error }}</p>
    <p v-if="message" class="notice good">{{ message }}</p>

    <div v-if="loading" class="card skeleton" />

    <button v-else-if="!event" type="button" class="slim loadRetry" @click="load">ลองโหลดใหม่</button>

    <div v-if="event && !loading && stands.length" class="copyRow">
      <button
        type="button"
        :disabled="creating || !!pendingWrite || !!pendingCreate || loadingSource"
        :aria-busy="loadingSource || undefined"
        @click="showCopy = true"
      >
        <i v-if="loadingSource" class="bi bi-arrow-repeat animate-spin" aria-hidden="true" />
        <i v-else class="bi bi-copy" aria-hidden="true" />
        เลือกจากโครงการอื่น
      </button>
    </div>
    <CopyStuntModal v-if="event && stands.length" v-model="showCopy"
      :key="eventId" :event-id="eventId" :stands="stands" :default-code="code" @copied="openScene" @convert="convertSource" />

    <PixelPaletteGuidance v-if="event && !loading" :event-name="event.name" :sides="missingSides" />

    <AppEmptyState
      v-if="event && !loading && stands.length === 0"
      icon="bi-grid-3x3-gap"
      title="ยังไม่มีแสตน"
      description="ต้องสร้างแสตนก่อนจึงจะอัปโหลดรูปสร้างฉากได้"
    >
      <RouterLink :to="{ name: 'event-stands', params: { eventId } }" class="primary linkButton">กลับไปตั้งค่าแสตน</RouterLink>
    </AppEmptyState>

    <section v-if="createdSceneWarning" class="card pendingCard">
      <p class="pendingText" role="alert">{{ createdSceneWarning.message }}</p>
      <div class="row">
        <button type="button" class="primary" @click="openScene(createdSceneWarning.scene)">เปิดฉากใน Pixel Studio</button>
        <button type="button" @click="backToStunts">กลับไปคลังฉาก</button>
      </div>
    </section>
    <section v-else-if="pendingWrite" class="card pendingCard">
      <p class="pendingText" role="status">สร้างฉาก {{ pendingWrite.scene.code }} แล้ว · รอการบันทึกรูป</p>
      <div class="row">
        <button
          type="button"
          class="primary"
          :disabled="creating"
          :aria-busy="creating || undefined"
          @click="retryGrid"
        >
          <i v-if="creating" class="bi bi-arrow-repeat animate-spin" aria-hidden="true" />บันทึกรูปอีกครั้ง
        </button>
        <button type="button" :disabled="creating" @click="openScene(pendingWrite.scene)">เปิดฉากใน Pixel Studio</button>
      </div>
    </section>
    <section v-else-if="pendingCreate" class="card pendingCard">
      <p class="pendingText" role="status">กำลังตรวจสอบว่าฉาก {{ pendingCreate.body.code }} ถูกสร้างแล้วหรือยัง</p>
      <button type="button" class="primary" :disabled="creating" @click="checkCreate">ตรวจสอบการสร้างฉาก</button>
    </section>

    <fieldset v-else-if="event && !loading && stands.length && missingSides.length < 2" :disabled="creating" class="min-w-0 uploadBody" :class="{ 'pointer-events-none': creating }">
      <div class="cols">
        <!-- ฝั่งซ้าย: เลือกรูป + ครอป -->
        <section class="card">
          <div class="cardhead cropHead">
            <h2>1) เลือกรูป + ครอป</h2>
            <label class="standPick">
              <span class="small">แสตน</span>
              <select v-model.number="standId">
                <option v-for="s in stands" :key="s.id" :value="s.id">{{ s.name }} ({{ s.grid_width }}×{{ s.grid_height }})</option>
              </select>
            </label>
          </div>

          <div ref="frameBox" class="dropZone" data-testid="pixel-converter-drop" @dragover.prevent @drop.prevent="onDrop">
            <div v-if="!base" class="dropEmpty">
              <div>
                <PixelIcon name="image" class="dropIcon" />
                <p class="dropTitle">เลือกรูปเพื่อเริ่ม</p>
                <p class="small">PNG · JPG · WEBP ไม่เกิน 10 MB</p>
                <label class="fileBtn primary">
                  <i class="bi bi-upload" aria-hidden="true" />
                  เลือกรูป
                  <input type="file" accept="image/*" class="hidden" @change="onFile" />
                </label>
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
              <label class="slim fileBtn">
                <i class="bi bi-upload" aria-hidden="true" />
                เปลี่ยนรูป
                <input type="file" accept="image/*" class="hidden" @change="onFile" />
              </label>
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
            <h2>2) ปรับแต่ง</h2>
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
          </div>
        </section>
      </div>

      <!-- ผลลัพธ์: 2 ชุดสี -->
      <section class="card">
        <div class="cardhead resultHead">
          <h2>3) เลือกด้าน</h2>
          <span class="small" :class="{ amber: computing }">
            {{ computing ? 'กำลังประมวลผล…' : `${formatNumber(total)} ช่องต่อด้าน` }}
          </span>
        </div>

        <div class="sideGrid">
          <div class="sidePanel">
            <div class="between sideTop">
              <span class="pill sideBadgeA">ด้าน A</span>
              <span class="small">{{ paletteA?.name ?? '— ไม่มีชุดสี —' }}</span>
            </div>
            <div v-if="resultA" class="previewBox">
              <canvas ref="canvasA" class="resultCanvas" style="image-rendering: pixelated" :style="resultDisplay" />
            </div>
            <div v-else class="previewEmpty">
              {{ computing ? 'กำลังแปลง…' : 'ยังไม่มีผลลัพธ์' }}
            </div>
            <p class="small filledLine">{{ filledA }} / {{ formatNumber(total) }} ช่องมีสี</p>
            <div class="usageRow">
              <span
                v-for="row in usageA"
                :key="row.color.id"
                class="pill usagePill"
                :title="row.color.name_th"
              >
                <i class="usageDot" :style="{ backgroundColor: row.color.hex }" aria-hidden="true" />
                {{ row.color.code }} {{ row.count }}
              </span>
            </div>
          </div>

          <div class="sidePanel">
            <div class="between sideTop">
              <span class="pill">ด้าน B</span>
              <span class="small">{{ paletteB?.name ?? '— ไม่มีชุดสี —' }}</span>
            </div>
            <div v-if="resultB" class="previewBox">
              <canvas ref="canvasB" class="resultCanvas" style="image-rendering: pixelated" :style="resultDisplay" />
            </div>
            <div v-else class="previewEmpty">
              {{ computing ? 'กำลังแปลง…' : 'ยังไม่มีผลลัพธ์' }}
            </div>
            <p class="small filledLine">{{ filledB }} / {{ formatNumber(total) }} ช่องมีสี</p>
            <div class="usageRow">
              <span
                v-for="row in usageB"
                :key="row.color.id"
                class="pill usagePill"
                :title="row.color.name_th"
              >
                <i class="usageDot" :style="{ backgroundColor: row.color.hex }" aria-hidden="true" />
                {{ row.color.code }} {{ row.count }}
              </span>
            </div>
          </div>
        </div>

        <!-- ฟอร์มสร้าง -->
        <div class="createBlock">
          <h3 class="createTitle">ตั้งชื่อฉาก แล้วเลือกด้านที่จะสร้าง</h3>
          <div class="nameGrid">
            <input v-model="code" placeholder="รหัสฉาก เช่น CODE_01 (เว้นว่างให้ระบบสร้างได้)" />
            <input v-model="title" placeholder="ชื่อฉาก เช่น เปิดตัว" />
            <input v-model="section" placeholder="กลุ่ม/ช่วง (ไม่บังคับ)" />
            <div class="spanAll">
              <label for="upload-stunt-owner" class="fieldLabel">เจ้าของรูป / ผู้ออกแบบ (ไม่บังคับ)</label>
              <input id="upload-stunt-owner" v-model="ownerName" maxlength="120" />
            </div>
          </div>
          <div class="row createActions">
            <button
              type="button"
              class="primary"
              :disabled="!resultA || computing || creating || !title.trim()"
              :aria-busy="creating || undefined"
              @click="createStunt('A')"
            >
              <i v-if="creating" class="bi bi-arrow-repeat animate-spin" aria-hidden="true" />
              <i v-else class="bi bi-plus-lg" aria-hidden="true" />
              สร้างเป็นด้าน A
            </button>
            <button
              type="button"
              :disabled="!resultB || computing || creating || !title.trim()"
              :aria-busy="creating || undefined"
              @click="createStunt('B')"
            >
              <i v-if="creating" class="bi bi-arrow-repeat animate-spin" aria-hidden="true" />
              <i v-else class="bi bi-plus-lg" aria-hidden="true" />
              สร้างเป็นด้าน B
            </button>
          </div>
          <p class="small createHint">สร้างแล้วจะเปิด Pixel Studio ให้แก้ไขต่อได้ทันที</p>
        </div>
      </section>
    </fieldset>
  </div>
</template>

<style scoped>
.uploadPage {
  display: grid;
  gap: 14px;
  min-width: 0;
}
.uploadPage .title {
  margin-bottom: 0;
  align-items: flex-start;
}
.uploadPage .title .row {
  flex: 1 1 auto;
  min-width: 0;
  flex-wrap: wrap;
}
.uploadPage .title h1 {
  min-width: 0;
  overflow-wrap: anywhere;
}
.uploadPage .title .actions {
  flex: 0 0 auto;
}
.uploadPage .title .actions button {
  white-space: nowrap;
}
.uploadEvent {
  max-width: 100%;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.uploadDesc {
  margin: -8px 0 0;
}
.uploadPage .notice {
  margin: 0;
}
.uploadPage .notice.errorNotice {
  background: #fdecef;
  color: #8b1e2d;
}
.uploadPage .skeleton {
  min-height: 200px;
  background: #f3f5f8;
}
.loadRetry {
  justify-self: start;
}
.copyRow {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
}
.copyRow button {
  flex: none;
}
.uploadPage :deep(p.mt-3) {
  margin-top: 12px;
}
.uploadPage :deep(p.mt-1) {
  margin-top: 4px;
}
.linkButton {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  gap: 8px;
  min-height: 48px;
  padding: 8px 14px;
  border: 1px solid var(--red);
  border-radius: 10px;
  background: var(--red);
  color: #fff;
  font-weight: 600;
  text-decoration: none;
}
@media (hover: hover) {
  .linkButton:hover {
    background: #87132a;
  }
}
.pendingCard {
  display: grid;
  gap: 12px;
}
.pendingText {
  font-weight: 600;
}
.uploadBody {
  border: 0;
  padding: 0;
  margin: 0;
  min-width: 0;
  display: grid;
  gap: 14px;
}
.uploadBody .cropHead {
  height: auto;
  min-height: 36px;
  flex-wrap: wrap;
  margin-bottom: 12px;
}
.uploadBody .cropHead h2 {
  margin: 0;
}
.standPick {
  display: flex;
  align-items: center;
  gap: 8px;
  min-width: 0;
}
.standPick .small {
  flex: none;
}
.standPick select {
  width: auto;
  min-width: 0;
  max-width: 220px;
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
.dropEmpty .fileBtn {
  margin-top: 14px;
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
  cursor: pointer;
  transition: background 0.15s;
  white-space: nowrap;
}
.fileBtn.slim {
  font-size: 14px;
  padding: 7px 12px;
}
.fileBtn.primary {
  background: var(--red);
  border-color: var(--red);
  color: #fff;
}
@media (hover: hover) {
  .fileBtn:hover {
    background: #f0f2f5;
  }
  .fileBtn.primary:hover {
    background: #87132a;
  }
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
  gap: 10px;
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
.uploadBody .resultHead {
  height: auto;
  min-height: 36px;
  flex-wrap: wrap;
  margin-bottom: 12px;
}
.uploadBody .resultHead h2 {
  margin: 0;
}
.sideGrid {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 14px;
}
.sidePanel {
  min-width: 0;
  background: #f6f7f9;
  border: 1px solid var(--line);
  border-radius: 12px;
  padding: 12px;
}
.sidePanel .sideTop {
  gap: 8px;
  flex-wrap: wrap;
  margin-bottom: 10px;
}
.sidePanel .sideBadgeA {
  background: var(--redbg);
  color: var(--red);
}
.previewBox {
  max-width: 100%;
  overflow: auto;
  background: white;
  border: 1px solid var(--line);
  border-radius: 10px;
  padding: 8px;
}
.resultCanvas {
  display: block;
}
.previewEmpty {
  display: grid;
  place-items: center;
  aspect-ratio: 4 / 3;
  background: white;
  border: 1px solid var(--line);
  border-radius: 10px;
  color: var(--muted);
  font-size: 14px;
  text-align: center;
  padding: 12px;
}
.filledLine {
  margin-top: 8px;
}
.usageRow {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
  margin-top: 8px;
}
.usageRow .usagePill {
  font-size: 12px;
  font-weight: 600;
  padding: 3px 8px;
  gap: 5px;
}
.usageDot {
  display: inline-block;
  width: 11px;
  height: 11px;
  border-radius: 50%;
  border: 1px solid #00000024;
  flex: none;
}
.createBlock {
  border-top: 1px solid var(--line);
  margin-top: 16px;
  padding-top: 14px;
}
.createTitle {
  margin-bottom: 10px;
  font-size: 14px;
  color: var(--muted);
}
.nameGrid {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: 10px;
}
.nameGrid .spanAll {
  grid-column: 1 / -1;
}
.createActions {
  gap: 8px;
  margin-top: 12px;
}
.createHint {
  margin-top: 8px;
}
@media (max-width: 960px) {
  .sideGrid {
    grid-template-columns: 1fr;
  }
}
@media (max-width: 700px) {
  .nameGrid {
    grid-template-columns: 1fr;
  }
  .standPick {
    width: 100%;
  }
  .standPick select {
    flex: 1;
    max-width: none;
  }
  .pairGrid {
    grid-template-columns: 1fr;
  }
  .createActions button {
    flex: 1 1 100%;
  }
}
@media (max-width: 600px) {
  .uploadPage .title .row {
    flex-wrap: wrap;
  }
  .sliderLabel {
    width: 84px;
  }
  .cropControls .row > * {
    flex: 1 1 auto;
  }
}
@media (max-width: 359px) {
  .sliderLabel {
    width: 74px;
  }
  .rangeInput {
    min-width: 0;
  }
}
</style>
