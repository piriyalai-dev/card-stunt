<script setup lang="ts">
import { computed, nextTick, onBeforeUnmount, onMounted, reactive, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import AppButton from '@/components/ui/AppButton.vue'
import AppCard from '@/components/ui/AppCard.vue'
import PixelPaletteGuidance from '@/components/PixelPaletteGuidance.vue'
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

async function applyToStudio() {
  const scene = stunt.value
  const grid = resultGrid.value
  if (!grid || !scene || !palette.value || !matchesSceneSide.value || computing.value) return
  if (!fieldEditable.value) {
    error.value = fieldLockedMessage.value || 'ยังแก้ไขเนื้อหาไม่ได้ในขณะนี้'
    return
  }
  const key = pendingImportKey(scene.id)
  try {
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
  <div class="space-y-4 px-4 py-4 sm:px-6">
    <div class="flex flex-wrap items-center gap-2">
      <AppButton variant="secondary" size="sm" @click="backToStunts">
        <template #icon><i class="bi bi-arrow-left" aria-hidden="true" /></template>
        กลับไปฉาก
      </AppButton>
      <div class="min-w-0">
        <h2 class="font-display text-title-m font-bold truncate">
          แปลงรูปเป็นพิกเซล
          <span v-if="stunt" class="text-ink-2">· {{ stunt.code }} {{ stunt.title }}</span>
        </h2>
        <p class="text-caption text-ink-2">
          กริด {{ gridWidth }} × {{ gridHeight }} · {{ formatNumber(total) }} ช่อง
        </p>
      </div>
      <div class="ml-auto inline-flex rounded-control border border-line bg-surface p-0.5">
        <button
          type="button"
          class="h-9 rounded-lg px-3 text-[13px] font-semibold"
          :class="side === 'A' ? 'bg-brand-tint text-brand' : 'text-ink-2'"
          @click="setSide('A')"
        >
          ด้าน A
        </button>
        <button
          type="button"
          class="h-9 rounded-lg px-3 text-[13px] font-semibold disabled:cursor-not-allowed disabled:bg-canvas disabled:text-ink-3"
          :class="side === 'B' ? 'bg-brand-tint text-brand' : 'text-ink-2'"
          :disabled="!canUseSideB"
          @click="setSide('B')"
        >
          ด้าน B
        </button>
      </div>
    </div>

    <p v-if="error" class="rounded-control border border-danger/30 bg-danger-soft px-3 py-2 text-caption text-danger">
      {{ error }}
    </p>
    <p v-if="message" class="rounded-control border border-ok-line bg-ok-soft px-3 py-2 text-caption text-ok-strong">
      {{ message }}
    </p>
    <p
      v-if="fieldLockedMessage"
      role="status"
      class="rounded-control border px-3 py-2 text-caption"
      :class="fieldEditable ? 'border-warn/30 bg-warn-soft text-warn' : 'border-danger/30 bg-danger-soft text-danger'"
    >
      {{ fieldLockedMessage }}
    </p>

    <div v-if="loading" class="h-64 rounded-card border border-line bg-surface skeleton-shimmer" />

    <AppButton v-else-if="!stunt || !stand" size="sm" variant="secondary" @click="load">ลองโหลดใหม่</AppButton>

    <PixelPaletteGuidance v-if="!loading && stunt && stand" :event-name="eventName" :sides="missingSides" />

    <div v-if="!loading && stunt && stand && colors.length" class="grid items-start gap-4 lg:grid-cols-2">
      <!-- ฝั่งซ้าย: crop -->
      <AppCard :padded="true">
        <div class="mb-3 flex flex-wrap items-center justify-between gap-2">
          <h3 class="font-display text-title-m font-bold">ครอปภาพ</h3>
          <label class="inline-flex h-9 cursor-pointer items-center gap-1.5 rounded-control border border-line bg-surface px-3 text-[13px] font-semibold hover:bg-canvas">
            <i class="bi bi-upload" aria-hidden="true" />
            เลือกรูป
            <input type="file" accept="image/*" class="hidden" @change="onFile" />
          </label>
        </div>

        <div ref="frameBox" class="w-full" data-testid="pixel-converter-drop" @dragover.prevent @drop.prevent="onDrop">
          <div v-if="!base" class="grid place-items-center rounded-control border border-line bg-canvas px-4 py-16 text-center">
            <div>
              <i class="bi bi-image text-3xl text-ink-3" aria-hidden="true" />
              <p class="mt-2 text-sm font-semibold">ลากวางหรือเลือกรูป</p>
              <p class="mt-1 text-caption text-ink-2">PNG · JPG · WEBP ไม่เกิน 10 MB</p>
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
            <AppButton
              size="sm"
              variant="secondary"
              :loading="uploadingRef"
              :disabled="!fieldEditable || !originalFile"
              @click="uploadReference"
            >
              อัปโหลดเป็นภาพอ้างอิง
            </AppButton>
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
        <h3 class="font-display text-title-m font-bold mb-3">ปรับแต่ง</h3>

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

          <div class="border-t border-line pt-3">
            <label class="flex items-center gap-2 text-sm">
              <input v-model="useBackground" type="checkbox" class="h-4 w-4" />
              ทำสีพื้นหลังให้เป็นช่องว่าง
            </label>
            <div v-if="useBackground" class="mt-2 flex flex-wrap items-center gap-2">
              <input v-model="backgroundHex" type="color" class="h-9 w-12 cursor-pointer rounded border border-line bg-surface p-1" aria-label="สีพื้นหลัง" />
              <input v-model="backgroundHex" class="field max-w-[130px] !py-1.5" />
              <label class="flex flex-1 items-center gap-2 text-caption text-ink-2">
                ความคลาดได้
                <input v-model.number="backgroundTolerance" type="range" min="0" max="30" class="w-full accent-brand" />
                {{ backgroundTolerance }}
              </label>
            </div>
          </div>
        </div>

        <div class="mt-4">
          <div class="mb-1 flex items-center justify-between">
            <span class="text-caption font-semibold text-ink-2">สีที่ใช้ ({{ allowed.size }}/{{ colors.length }})</span>
            <button type="button" class="text-caption text-brand" @click="resetAllowed">ใช้ทุกสี</button>
          </div>
          <div class="flex flex-wrap gap-1.5">
            <button
              v-for="color in colors"
              :key="color.id"
              type="button"
              class="inline-flex h-8 items-center gap-1 rounded-full border px-2 text-[12px] font-semibold"
              :class="allowed.has(color.id) ? 'border-brand/30 bg-brand-tint text-brand' : 'border-line bg-surface text-ink-3 line-through'"
              :aria-pressed="allowed.has(color.id)"
              @click="toggleColor(color.id)"
            >
              <span class="h-3.5 w-3.5 rounded-full border border-ink-3/30" :style="{ backgroundColor: color.hex }" aria-hidden="true" />
              {{ color.code }}
            </button>
          </div>
        </div>
      </AppCard>
    </div>

    <!-- ผลลัพธ์ -->
    <AppCard v-if="resultGrid" :padded="true">
      <div class="mb-2 flex flex-wrap items-center justify-between gap-2">
        <h3 class="font-display text-title-m font-bold">ผลลัพธ์</h3>
        <span class="text-caption" :class="computing ? 'text-warn' : 'text-ink-2'">
          {{ computing ? 'กำลังประมวลผล…' : `${formatNumber(filled)} / ${formatNumber(total)} ช่องมีสี` }}
        </span>
      </div>
      <div class="grid gap-4 sm:grid-cols-[minmax(0,1fr)_260px]">
        <div class="max-w-full overflow-auto rounded-control border border-line bg-canvas p-2">
          <canvas
            ref="resultCanvas"
            class="block"
            style="image-rendering: pixelated"
            :style="resultDisplay"
          />
        </div>
        <div class="space-y-1.5">
          <div
            v-for="row in colorUsage"
            :key="row.color.id"
            class="flex items-center gap-2 text-caption"
          >
            <span class="h-4 w-4 rounded border border-ink-3/30" :style="{ backgroundColor: row.color.hex }" aria-hidden="true" />
            <span class="font-mono">{{ row.color.code }}</span>
            <span class="min-w-0 flex-1 truncate text-ink-2">{{ row.color.name_th }}</span>
            <span class="tabular-nums text-ink-2">{{ formatNumber(row.count) }}</span>
          </div>
        </div>
      </div>
      <div class="mt-4 flex flex-wrap items-center gap-2">
        <p v-if="!matchesSceneSide" class="text-sm text-ink-2">ฉากนี้ใช้ชุดสีด้าน {{ stunt?.side }} เลือกด้านนี้ก่อนนำเข้า Pixel Studio</p>
        <AppButton :disabled="!fieldEditable || !resultGrid || filled === 0 || computing || !matchesSceneSide" @click="applyToStudio">
          <template #icon><i class="bi bi-brush" aria-hidden="true" /></template>
          ส่งไปที่ Studio
        </AppButton>
        <p class="text-caption text-ink-3">ผลลัพธ์จะกลายเป็น 1 ขั้น undo ใน Studio — กด Undo ได้ถ้าไม่ชอบ</p>
      </div>
    </AppCard>
  </div>
</template>
