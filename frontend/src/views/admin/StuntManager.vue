<script setup lang="ts">
import { computed, nextTick, onMounted, reactive, ref } from 'vue'
import { useRouter } from 'vue-router'
import AppDropdown from '@/components/ui/AppDropdown.vue'
import AppModal from '@/components/ui/AppModal.vue'
import IconButton from '@/components/ui/IconButton.vue'
import type { DropdownItem } from '@/components/ui/types'
import PixelArt from '@/components/pixel/PixelArt.vue'
import PixelIcon from '@/components/pixel/PixelIcon.vue'
import PixelSheet from '@/components/pixel/PixelSheet.vue'
import PixelTitle from '@/components/pixel/PixelTitle.vue'
import { useEventContext } from '@/composables/eventContext'
import { useFieldGuard } from '@/composables/useFieldGuard'
import { STUNT_STATUS } from '@/constants/status'
import { errorMessage, formatDateTime } from '@/lib/format'
import { fromApiGrid } from '@/lib/grid'
import { downloadGridPng, lookupFromColors } from '@/lib/renderer'
import { nextStuntCode } from '@/lib/stuntCode'
import PublishReview from '@/components/PublishReview.vue'
import * as palettesService from '@/services/palettes'
import { absoluteApiUrl } from '@/services/publicApi'
import * as queueService from '@/services/queue'
import * as standsService from '@/services/stands'
import * as stuntsService from '@/services/stunts'
import { useAuthStore } from '@/stores/auth'
import type { RealPhotoOut, Side, StandOut, StuntCreate, StuntOut, StuntStatus } from '@/types/domain'

const authStore = useAuthStore()
const router = useRouter()
const event = useEventContext()?.event
const fieldGuard = useFieldGuard(() => event?.value?.id)
const fieldEditable = fieldGuard.editable
const fieldLockedMessage = fieldGuard.lockedMessage

function ensureEditable(): boolean {
  if (fieldEditable.value) return true
  error.value = fieldLockedMessage.value || 'ยังแก้ไขเนื้อหาไม่ได้ในขณะนี้'
  return false
}

function handleMutationError(e: unknown): void {
  error.value = errorMessage(e)
  if ((e as { status?: number }).status === 409) void fieldGuard.reload()
}

const canPublish = computed(() => authStore.hasPermission('PUBLISH_STUNTS'))
const canManageStunts = computed(() => authStore.hasPermission('MANAGE_STUNTS'))
const canControlLive = computed(() => authStore.hasPermission('CONTROL_LIVE'))
const canPalettes = computed(() => authStore.hasPermission('MANAGE_PALETTES'))
const canStands = computed(() => authStore.hasPermission('MANAGE_STANDS'))
const canViewStunts = computed(() => authStore.hasPermission('VIEW_STUNTS'))

/** จำนวนฉากที่ยังไม่เผยแพร่ — ใช้แสดงในชุดแสดง */
const draftCount = computed(() => stunts.value.filter((s) => s.status !== 'published').length)
const publishedCount = computed(() => stunts.value.filter((s) => s.status === 'published').length)

const stunts = ref<StuntOut[]>([])
const stands = ref<StandOut[]>([])
const loading = ref(true)
const saving = ref(false)
const error = ref('')
const message = ref('')
const downloading = ref(false)
const downloadError = ref('')

/** โหมดเรียงลำดับ: เปิด drag handle + ปุ่มขึ้น/ลง */
const flatMode = ref(false)
const query = ref('')
type SceneFilter = 'ALL' | 'DRAFT' | 'A' | 'B'
const sceneFilter = ref<SceneFilter>('ALL')

const queueCount = ref<number | null>(null)
const queueLive = ref<boolean | null>(null)

async function loadQueueSummary() {
  if (!event?.value || !canControlLive.value) {
    queueCount.value = null
    queueLive.value = null
    return
  }
  try {
    const effective = await queueService.getEffectiveQueue(event.value.id)
    queueCount.value = effective.total
    queueLive.value = effective.live_is_active
  } catch {
    // การ์ดชุดแสดงเป็นข้อมูลเสริม — ถ้าโหลดไม่ได้ก็ยังใช้งานคลังฉากได้ตามปกติ
    queueCount.value = null
    queueLive.value = null
  }
}

async function load() {
  if (!event?.value) return
  loading.value = true
  error.value = ''
  const id = event.value.id
  try {
    const [st, sd] = await Promise.all([
      stuntsService.listStunts(id),
      standsService.listStands(id),
    ])
    stunts.value = [...st].sort((a, b) => a.order_index - b.order_index || a.id - b.id)
    stands.value = sd
    void loadQueueSummary()
  } catch (e) {
    error.value = errorMessage(e)
  } finally {
    loading.value = false
  }
}

onMounted(load)

function standName(id: number): string {
  return stands.value.find((s) => s.id === id)?.name ?? `#${id}`
}

const visibleStunts = computed(() => {
  const q = query.value.trim().toLowerCase()
  return stunts.value.filter((s) => {
    const matchesQuery = !q || s.title.toLowerCase().includes(q) || s.code.toLowerCase().includes(q)
    if (!matchesQuery) return false
    switch (sceneFilter.value) {
      case 'DRAFT':
        return s.status !== 'published'
      case 'A':
        return s.side === 'A'
      case 'B':
        return s.side === 'B'
      default:
        return true
    }
  })
})

const queueSummary = computed(() => {
  if (!canControlLive.value) return 'ดูรายละเอียดในหน้าคุมคิวสด'
  if (queueCount.value === null) return 'ยังไม่ทราบจำนวนคิว'
  return `${queueCount.value} คิว · ${queueLive.value ? 'กำลังแสดง' : 'ยังไม่เริ่มแสดง'}`
})

const designToolLabel = computed(() => {
  if (canPalettes.value) return 'ชุดสีและมุมมองแสตน'
  return 'ผังแสตนและเพลท 5×5'
})
const hasDesignTool = computed(() => canPalettes.value || canStands.value)

function goLive() {
  if (!event?.value || !canControlLive.value) return
  void router.push({ name: 'event-live', params: { eventId: event.value.id } })
}

function openDesignTool() {
  if (!event?.value) return
  if (canPalettes.value) {
    void router.push({ name: 'event-palettes', params: { eventId: event.value.id } })
  } else if (canStands.value) {
    void router.push({ name: 'event-stands', params: { eventId: event.value.id } })
  }
}

// ── detail sheet ──────────────────────────────────────────────────
const MAX_REAL_PHOTOS = 20
const detailTarget = ref<StuntOut | null>(null)
const detailRefUrl = ref<string | null>(null)
const detailRefLoading = ref(false)
const detailRefUploading = ref(false)
const detailRefError = ref('')
const detailRefMessage = ref('')
const detailRealPhotos = ref<RealPhotoOut[]>([])
const detailRealLoading = ref(false)
const detailRealUploading = ref(false)
const detailRealCaption = ref('')
const detailRealError = ref('')
const detailRealMessage = ref('')
const detailOpen = computed({
  get: () => Boolean(detailTarget.value),
  set: (open: boolean) => {
    if (!open) {
      detailTarget.value = null
      detailRefUrl.value = null
      detailRefError.value = ''
      detailRefMessage.value = ''
      detailRealPhotos.value = []
      detailRealCaption.value = ''
      detailRealError.value = ''
      detailRealMessage.value = ''
    }
  },
})

async function loadDetailReference(stunt: StuntOut) {
  detailRefUrl.value = null
  if (!stunt.reference_image_path) return
  detailRefLoading.value = true
  try {
    const urls = await stuntsService.getMediaUrls(stunt.id)
    if (detailTarget.value?.id !== stunt.id) return
    detailRefUrl.value = absoluteApiUrl(urls.reference_url)
  } catch {
    if (detailTarget.value?.id === stunt.id) detailRefUrl.value = null
  } finally {
    if (detailTarget.value?.id === stunt.id) detailRefLoading.value = false
  }
}

async function loadDetailRealPhotos(stunt: StuntOut) {
  detailRealPhotos.value = []
  detailRealLoading.value = true
  detailRealError.value = ''
  try {
    const photos = await stuntsService.listRealPhotos(stunt.id)
    if (detailTarget.value?.id !== stunt.id) return
    detailRealPhotos.value = photos
  } catch (e) {
    if (detailTarget.value?.id === stunt.id) detailRealError.value = errorMessage(e)
  } finally {
    if (detailTarget.value?.id === stunt.id) detailRealLoading.value = false
  }
}

function syncRealPhotoCount(stuntId: number, count: number) {
  const idx = stunts.value.findIndex((s) => s.id === stuntId)
  if (idx !== -1) stunts.value[idx] = { ...stunts.value[idx]!, real_photo_count: count }
  if (detailTarget.value?.id === stuntId) {
    detailTarget.value = { ...detailTarget.value, real_photo_count: count }
  }
}

function openDetail(stunt: StuntOut) {
  detailTarget.value = stunt
  detailRefError.value = ''
  detailRefMessage.value = ''
  detailRealCaption.value = ''
  detailRealError.value = ''
  detailRealMessage.value = ''
  void loadDetailReference(stunt)
  void loadDetailRealPhotos(stunt)
}

async function onDetailRealFiles(event: Event) {
  const input = event.target as HTMLInputElement
  const files = Array.from(input.files ?? [])
  input.value = ''
  const target = detailTarget.value
  if (!files.length || !target || detailRealUploading.value || !canManageStunts.value) return
  const remaining = MAX_REAL_PHOTOS - detailRealPhotos.value.length
  if (remaining <= 0) {
    detailRealError.value = `อัปโหลดรูปจริงได้ไม่เกิน ${MAX_REAL_PHOTOS} รูปต่อฉาก`
    return
  }
  const batch = files.slice(0, remaining)
  const skipped = files.length - batch.length
  detailRealUploading.value = true
  detailRealError.value = ''
  detailRealMessage.value = ''
  let uploadedCount = 0
  try {
    const caption = detailRealCaption.value.trim() || undefined
    for (const file of batch) {
      const added = await stuntsService.uploadRealPhoto(target.id, file, caption)
      if (detailTarget.value?.id === target.id) {
        detailRealPhotos.value = [added, ...detailRealPhotos.value]
        syncRealPhotoCount(target.id, detailRealPhotos.value.length)
      }
      uploadedCount += 1
    }
    if (detailTarget.value?.id === target.id) {
      detailRealCaption.value = ''
      detailRealMessage.value = uploadedCount > 1 ? `อัปโหลดรูปจริง ${uploadedCount} รูปแล้ว` : 'อัปโหลดรูปจริงแล้ว'
      if (skipped > 0) {
        detailRealError.value = `อัปโหลดได้สูงสุด ${MAX_REAL_PHOTOS} รูปต่อฉาก (ข้าม ${skipped} รูปที่เกิน)`
      }
    }
  } catch (e) {
    detailRealError.value = errorMessage(e)
  } finally {
    detailRealUploading.value = false
  }
}

async function deleteDetailRealPhoto(photo: RealPhotoOut) {
  const target = detailTarget.value
  if (!target || !canManageStunts.value) return
  detailRealError.value = ''
  detailRealMessage.value = ''
  try {
    await stuntsService.deleteRealPhoto(target.id, photo.id)
    if (detailTarget.value?.id === target.id) {
      detailRealPhotos.value = detailRealPhotos.value.filter((p) => p.id !== photo.id)
      syncRealPhotoCount(target.id, detailRealPhotos.value.length)
      detailRealMessage.value = 'ลบรูปจริงแล้ว'
    }
  } catch (e) {
    detailRealError.value = errorMessage(e)
  }
}

async function onDetailRefFile(event: Event) {
  const input = event.target as HTMLInputElement
  const file = input.files?.[0]
  input.value = ''
  const target = detailTarget.value
  if (!file || !target || detailRefUploading.value) return
  if (!ensureEditable()) return
  detailRefUploading.value = true
  detailRefError.value = ''
  detailRefMessage.value = ''
  try {
    const updated = await stuntsService.uploadReference(target.id, file)
    const idx = stunts.value.findIndex((s) => s.id === updated.id)
    if (idx !== -1) stunts.value[idx] = updated
    if (detailTarget.value?.id === updated.id) {
      detailTarget.value = updated
      detailRefMessage.value = 'อัปโหลดรูปต้นฉบับแล้ว'
      await loadDetailReference(updated)
    }
  } catch (e) {
    detailRefError.value = errorMessage(e)
    if ((e as { status?: number }).status === 409) void fieldGuard.reload()
  } finally {
    detailRefUploading.value = false
  }
}

async function downloadScenePng(stunt: StuntOut): Promise<void> {
  const currentEvent = event?.value
  if (!currentEvent || downloading.value) return
  downloading.value = true
  downloadError.value = ''
  try {
    const paletteId = stunt.side === 'B' ? currentEvent.palette_b_id : currentEvent.palette_a_id
    const [grid, palettes] = await Promise.all([
      stuntsService.getGrid(stunt.id),
      palettesService.listPalettes(currentEvent.id, true),
    ])
    const { grid_data: cells, grid_width: width, grid_height: height } = grid
    const palette = palettes.find((p) => p.id === paletteId)
    downloadGridPng(
      fromApiGrid(cells, width, height),
      width,
      height,
      lookupFromColors(palette?.colors ?? []),
      `${stunt.code}-${stunt.side}.png`,
    )
  } catch (e) {
    downloadError.value = `ดาวน์โหลด PNG ไม่สำเร็จ · ${errorMessage(e)}`
  } finally {
    downloading.value = false
  }
}

function afterDetail(fn: () => void) {
  detailTarget.value = null
  void nextTick(fn)
}

function detailStudio(stunt: StuntOut) {
  afterDetail(() => openStudio(stunt))
}
function detailConvert(stunt: StuntOut) {
  afterDetail(() => openConvert(stunt))
}
function detailStadium(stunt: StuntOut) {
  afterDetail(() => openStadium(stunt))
}
function detailEdit(stunt: StuntOut) {
  afterDetail(() => openEdit(stunt))
}
function detailDuplicate(stunt: StuntOut) {
  afterDetail(() => openDuplicate(stunt))
}
function detailDelete(stunt: StuntOut) {
  afterDetail(() => {
    deleteTarget.value = stunt
  })
}

// ── editor (create + edit) ───────────────────────────────────────
interface Draft {
  id: number | null
  code: string
  title: string
  owner_name: string
  section: string
  notes: string
  status: StuntStatus
  stand_id: number | null
  side: Side
  is_main: boolean
}

const editorOpen = ref(false)
const draft = reactive<Draft>({
  id: null,
  code: '',
  title: '',
  owner_name: '',
  section: '',
  notes: '',
  status: 'draft',
  stand_id: null,
  side: 'A',
  is_main: false,
})
const formError = ref('')
const duplicateTarget = ref<StuntOut | null>(null)
const duplicateCode = ref('')
const deleteTarget = ref<StuntOut | null>(null)
const mainSceneCount = computed(() => stunts.value.filter((stunt) => stunt.stand_id === draft.stand_id && stunt.is_main && stunt.id !== draft.id).length + (draft.is_main ? 1 : 0))

function openDuplicate(stunt: StuntOut) {
  if (!ensureEditable()) return
  duplicateTarget.value = stunt
  duplicateCode.value = `${stunt.code}-copy`
}

function openCreate() {
  if (!ensureEditable()) return
  if (stands.value.length === 0) {
    error.value = 'ต้องสร้างแสตนก่อนจึงจะสร้างฉากได้'
    return
  }
  Object.assign(draft, {
    id: null,
    code: nextStuntCode(stunts.value),
    title: '',
    owner_name: '',
    section: '',
    notes: '',
    status: 'draft',
    stand_id: stands.value[0]!.id,
    side: 'A' as Side,
    is_main: false,
  })
  formError.value = ''
  editorOpen.value = true
}

function openEdit(stunt: StuntOut) {
  if (!ensureEditable()) return
  Object.assign(draft, {
    id: stunt.id,
    code: stunt.code,
    title: stunt.title,
    owner_name: stunt.owner_name ?? '',
    section: stunt.section ?? '',
    notes: stunt.notes ?? '',
    status: stunt.status,
    stand_id: stunt.stand_id,
    side: stunt.side,
    is_main: stunt.is_main,
  })
  formError.value = ''
  editorOpen.value = true
}

async function saveDraft() {
  if (!event?.value || !ensureEditable()) return
  if (!draft.title.trim() || (draft.id !== null && !draft.code.trim())) {
    formError.value = draft.id === null ? 'ต้องใส่ชื่อฉาก' : 'ต้องใส่รหัสและชื่อฉาก'
    return
  }
  saving.value = true
  formError.value = ''
  try {
    if (draft.id === null) {
      const body: StuntCreate = {
        code: draft.code.trim() || null,
        title: draft.title.trim(),
        owner_name: draft.owner_name.trim() || null,
        section: draft.section.trim() || null,
        notes: draft.notes.trim() || null,
        order_index: stunts.value.length,
        stand_id: draft.stand_id,
        side: draft.side,
        is_main: draft.is_main,
      }
      await stuntsService.createStunt(event.value.id, body)
      message.value = 'สร้างฉากแล้ว'
    } else {
      await stuntsService.updateStunt(draft.id, {
        code: draft.code.trim(),
        title: draft.title.trim(),
        owner_name: draft.owner_name.trim() || null,
        section: draft.section.trim(),
        notes: draft.notes.trim(),
        ...(draft.status !== 'published' ? { status: draft.status } : {}),
        side: draft.side,
        is_main: draft.is_main,
      })
      message.value = 'บันทึกฉากแล้ว'
    }
    editorOpen.value = false
    await load()
  } catch (e) {
    formError.value = errorMessage(e)
    if ((e as { status?: number }).status === 409) void fieldGuard.reload()
  } finally {
    saving.value = false
  }
}

async function duplicateStunt() {
  const stunt = duplicateTarget.value
  const code = duplicateCode.value.trim()
  if (!event?.value || !stunt || !code || saving.value || !ensureEditable()) return
  saving.value = true
  error.value = ''
  message.value = ''
  let createdId: number | null = null
  try {
    const created = await stuntsService.createStunt(event.value.id, {
      code: code.trim(),
      title: `${stunt.title} (สำเนา)`,
      owner_name: stunt.owner_name,
      section: stunt.section,
      notes: stunt.notes,
      // order_index เดียวกับต้นฉบับ + id ใหม่ที่มากกว่า ⇒ อยู่ถัดจากต้นฉบับทันที
      order_index: stunt.order_index,
      stand_id: stunt.stand_id,
      side: stunt.side,
      is_main: stunt.is_main,
    })
    createdId = created.id
    const size = stunt.grid_width * stunt.grid_height
    const grid = await stuntsService.getGrid(stunt.id)
    if (grid.grid_data.length === size) {
      await stuntsService.saveGrid(created.id, {
        grid_data: grid.grid_data,
        note: `สำเนาจากฉาก ${stunt.code}`,
      })
    }
    await load()
    duplicateTarget.value = null
    message.value = `ทำสำเนาฉาก ${stunt.code} แล้ว`
  } catch (e) {
    if (createdId !== null) {
      try {
        await stuntsService.deleteStunt(createdId)
      } catch {
        /* ลบไม่ได้ก็ปล่อยเป็นฉากร่าง — ผู้ใช้ลบเองได้ */
      }
    }
    error.value = errorMessage(e)
    if ((e as { status?: number }).status === 409) void fieldGuard.reload()
  } finally {
    saving.value = false
  }
}

async function removeStunt() {
  const stunt = deleteTarget.value
  if (!stunt || saving.value || !ensureEditable()) return
  saving.value = true
  error.value = ''
  try {
    await stuntsService.deleteStunt(stunt.id)
    stunts.value = stunts.value.filter((s) => s.id !== stunt.id)
    deleteTarget.value = null
    message.value = 'ลบฉากแล้ว'
  } catch (e) {
    handleMutationError(e)
  } finally {
    saving.value = false
  }
}

// ── reorder ───────────────────────────────────────────────────────
async function persistOrder(ids: number[]) {
  if (!event?.value || !ensureEditable()) return
  const byId = new Map(stunts.value.map((s) => [s.id, s]))
  stunts.value = ids.map((id) => byId.get(id)!).filter(Boolean)
  saving.value = true
  try {
    await stuntsService.reorderStunts(event.value.id, ids)
  } catch (e) {
    handleMutationError(e)
    await load()
  } finally {
    saving.value = false
  }
}

async function move(stunt: StuntOut, delta: -1 | 1) {
  const ids = stunts.value.map((s) => s.id)
  const index = ids.indexOf(stunt.id)
  const target = index + delta
  if (index < 0 || target < 0 || target >= ids.length) return
  const [moved] = ids.splice(index, 1)
  ids.splice(target, 0, moved!)
  await persistOrder(ids)
}

const draggingId = ref<number | null>(null)

function onDragStart(stunt: StuntOut) {
  if (!fieldEditable.value) return
  draggingId.value = stunt.id
}

function onDrop(target: StuntOut) {
  const from = draggingId.value
  draggingId.value = null
  if (from === null || from === target.id || !fieldEditable.value) return
  const ids = stunts.value.map((s) => s.id)
  const fromIndex = ids.indexOf(from)
  const toIndex = ids.indexOf(target.id)
  if (fromIndex < 0 || toIndex < 0) return
  const [moved] = ids.splice(fromIndex, 1)
  ids.splice(toIndex, 0, moved!)
  void persistOrder(ids)
}

function openStudio(stunt: StuntOut) {
  void router.push({ name: 'stunt-studio', params: { stuntId: stunt.id } })
}

function openConvert(stunt: StuntOut) {
  void router.push({ name: 'event-stunt-convert', params: { eventId: stunt.event_id, stuntId: stunt.id } })
}

function openStadium(stunt: StuntOut) {
  void router.push({
    name: 'event-stadium',
    params: { eventId: stunt.event_id },
    query: { stunt: String(stunt.id) },
  })
}

function openSeatViewer() {
  if (!event?.value || !canViewStunts.value) return
  detailTarget.value = null
  void router.push({ name: 'event-seat-viewer', params: { eventId: event.value.id } })
}

function openUpload() {
  if (!event?.value || !ensureEditable()) return
  void router.push({ name: 'event-stunt-upload', params: { eventId: event.value.id } })
}

/** เมนู `⋮` ของแถวฉาก — คง action เดิมทั้งหมด */
function rowMenu(stunt: StuntOut): DropdownItem[] {
  if (!fieldEditable.value) {
    return [{ label: 'พรีวิว 3D', icon: 'bi-badge-3d', onClick: () => openStadium(stunt) }]
  }
  return [
    { label: 'แก้ไข', icon: 'bi-pencil', onClick: () => openEdit(stunt) },
    { label: 'พรีวิว 3D', icon: 'bi-badge-3d', onClick: () => openStadium(stunt) },
    { label: 'ทำสำเนา', icon: 'bi-copy', onClick: () => openDuplicate(stunt) },
    { label: 'ลบฉาก', icon: 'bi-trash', danger: true, onClick: () => { deleteTarget.value = stunt } },
  ]
}

const statusOptions = (Object.keys(STUNT_STATUS) as StuntStatus[]).map((key) => ({
  key,
  ...STUNT_STATUS[key],
}))

const editorTitle = computed(() => (draft.id === null ? 'สร้างฉากใหม่' : `แก้ไขฉาก ${draft.code}`))
</script>

<template>
  <div class="pixel-ref stuntsPage">
    <PixelTitle title="คลังฉาก">
      <template #actions>
        <button
          type="button"
          class="primary slim"
          :disabled="!fieldEditable || stands.length === 0"
          @click="openCreate"
        >
          <PixelIcon name="plus" />สร้างฉาก
        </button>
      </template>
    </PixelTitle>

    <p v-if="error" class="notice" role="alert">{{ error }}</p>
    <p v-if="downloadError && !detailOpen" class="notice" role="alert">{{ downloadError }}</p>
    <p v-if="message" class="notice good" role="status">{{ message }}</p>
    <p v-if="fieldLockedMessage" class="notice" role="status">{{ fieldLockedMessage }}</p>
    <p v-if="stands.length === 0" class="notice">
      ยังไม่มีแสตน — ไปที่ตั้งค่าแสตนเพื่อสร้างก่อน แล้วจึงสร้างฉากได้
    </p>

    <div class="cols scenesPage">
      <div class="stack">
        <div class="card">
          <div class="filterRow">
            <label class="search">
              <PixelIcon name="search" />
              <input
                v-model="query"
                type="search"
                placeholder="ชื่อหรือรหัส"
                aria-label="ค้นหาฉาก"
                autocomplete="off"
              />
            </label>
            <select v-model="sceneFilter" aria-label="กรองฉาก">
              <option value="ALL">ทั้งหมด</option>
              <option value="DRAFT">ร่าง</option>
              <option value="A">ด้าน A</option>
              <option value="B">ด้าน B</option>
            </select>
          </div>

          <div class="between listMeta">
            <small v-if="!loading">{{ visibleStunts.length }} จาก {{ stunts.length }} ฉาก</small>
            <small v-else>กำลังโหลดฉาก…</small>
            <div class="group listTools">
              <button
                type="button"
                class="text"
                aria-label="อัปโหลดรูป"
                :disabled="!fieldEditable || stands.length === 0"
                @click="openUpload"
              >
                <PixelIcon name="image" /><span class="toolLabel">อัปโหลดรูป</span>
              </button>
              <button
                type="button"
                class="text"
                :aria-pressed="flatMode"
                :disabled="loading || stunts.length === 0"
                @click="flatMode = !flatMode"
              >
                <PixelIcon :name="flatMode ? 'check' : 'list'" />{{ flatMode ? 'เสร็จสิ้น' : 'เรียงลำดับ' }}
              </button>
            </div>
          </div>

          <div v-if="loading" class="empty" role="status">กำลังโหลดฉาก…</div>
          <div v-else-if="stunts.length === 0" class="empty">
            <p>ยังไม่มีฉาก</p>
            <p class="note">สร้างฉากแรก แล้ววาดพิกเซลด้วยมือหรือแปลงจากรูป</p>
            <button
              type="button"
              class="primary"
              :disabled="!fieldEditable || stands.length === 0"
              @click="openCreate"
            >
              สร้างฉากแรก
            </button>
          </div>
          <div v-else-if="visibleStunts.length === 0" class="empty">ไม่พบฉาก</div>
          <div v-else class="library mt">
            <div
              v-for="(stunt, index) in visibleStunts"
              :key="stunt.id"
              class="entry"
              :class="{ 'is-dragging': draggingId === stunt.id, 'reorderEntry': flatMode }"
              :draggable="flatMode && fieldEditable"
              @dragstart="onDragStart(stunt)"
              @dragover.prevent
              @drop="onDrop(stunt)"
            >
              <template v-if="flatMode">
                <span class="num">{{ index + 1 }}</span>
                <span class="dragHandle" aria-hidden="true">⋮⋮</span>
              </template>

              <button
                type="button"
                class="bare grow sceneOpen"
                :aria-label="`ดูรายละเอียดฉาก ${stunt.code}`"
                @click="openDetail(stunt)"
              >
                <PixelArt
                  class="thumb"
                  :preview-url="stunt.preview_url"
                  :fallback-url="stunt.thumbnail_path"
                  :code="stunt.code"
                  :alt="`พรีวิวฉาก ${stunt.code}`"
                />
                <span class="grow min-w-0">
                  <b class="cut">{{ stunt.title }}</b>
                  <small class="cut">
                    {{ stunt.code }} · ด้าน {{ stunt.side }} · {{ STUNT_STATUS[stunt.status].label }}
                    <template v-if="(stunt.real_photo_count ?? 0) > 0"> · รูปจริง {{ stunt.real_photo_count }}</template>
                  </small>
                  <small v-if="flatMode" class="cut reorderMeta">
                    เจ้าของ: {{ stunt.owner_name || '—' }} · เพิ่มโดย {{ stunt.created_by_name || '—' }}
                  </small>
                </span>
              </button>

              <template v-if="flatMode">
                <div class="reorderBtns">
                  <button
                    type="button"
                    class="text"
                    :disabled="!fieldEditable || index === 0 || saving"
                    :aria-label="`เลื่อน ${stunt.code} ขึ้น`"
                    @click="move(stunt, -1)"
                  >
                    ขึ้น
                  </button>
                  <button
                    type="button"
                    class="text"
                    :disabled="!fieldEditable || index === visibleStunts.length - 1 || saving"
                    :aria-label="`เลื่อน ${stunt.code} ลง`"
                    @click="move(stunt, 1)"
                  >
                    ลง
                  </button>
                </div>
              </template>
              <IconButton
                v-else
                class="icon"
                icon="bi-download"
                :label="`ดาวน์โหลด PNG ฉาก ${stunt.code}`"
                :title="`ดาวน์โหลด PNG ฉาก ${stunt.code}`"
                :disabled="downloading"
                @click="downloadScenePng(stunt)"
              />

              <AppDropdown :items="rowMenu(stunt)" :label="`การกระทำสำหรับฉาก ${stunt.code}`">
                <template #trigger>
                  <PixelIcon name="more" />
                </template>
              </AppDropdown>
            </div>
          </div>
        </div>
      </div>

      <div class="stack">
        <div class="card">
          <div class="cardhead">
            <h2>ชุดแสดง</h2>
          </div>

          <button
            type="button"
            class="item"
            :disabled="!canControlLive"
            @click="goLive"
          >
            <PixelIcon name="list" />
            <span class="grow">
              <b>ชุดคิวแสดง</b>
              <small>{{ queueSummary }}</small>
            </span>
            <span v-if="canControlLive" class="chev"><PixelIcon name="right" /></span>
          </button>

          <div class="publishBlock">
            <div class="between">
              <span class="line">
                <PixelIcon name="image" />
                <b>ตรวจการเผยแพร่</b>
              </span>
              <small v-if="!loading">{{ publishedCount }} จาก {{ stunts.length }} ฉาก</small>
            </div>
            <p v-if="!loading && draftCount > 0" class="note">รอเผยแพร่ {{ draftCount }} ฉาก</p>
            <PublishReview v-if="canPublish && event && !loading" :event-id="event.id" class="publishAction" />
            <p v-else-if="!canPublish" class="note">ต้องมีสิทธิ์เผยแพร่จึงตรวจผลได้</p>
          </div>

          <button
            type="button"
            class="item"
            :disabled="!hasDesignTool"
            @click="openDesignTool"
          >
            <PixelIcon name="grid" />
            <span class="grow">
              <b>เครื่องมือออกแบบ</b>
              <small>{{ designToolLabel }}</small>
            </span>
            <span v-if="hasDesignTool" class="chev"><PixelIcon name="right" /></span>
          </button>
        </div>
      </div>
    </div>

    <!-- รายละเอียดฉาก: metadata + คำสั่งทั้งหมดของฉาก -->
    <PixelSheet v-model="detailOpen" :title="detailTarget?.title || 'รายละเอียดฉาก'">
      <template v-if="detailTarget">
        <PixelArt
          :preview-url="detailTarget.preview_url"
          :fallback-url="detailTarget.thumbnail_path"
          :code="detailTarget.code"
          :alt="`พรีวิวฉาก ${detailTarget.code}`"
        />
        <div class="row mt detailPills">
          <span class="pill">{{ detailTarget.code }}</span>
          <span class="pill">ด้าน {{ detailTarget.side }}</span>
          <span class="pill" :class="detailTarget.status === 'published' ? 'yes' : 'warn'">
            {{ STUNT_STATUS[detailTarget.status].label }}
          </span>
          <span v-if="detailTarget.is_main" class="pill warn">โค้ดหลัก</span>
        </div>
        <p class="note">
          {{ standName(detailTarget.stand_id) }} · {{ detailTarget.grid_width }}×{{ detailTarget.grid_height }}
          <template v-if="detailTarget.section"> · {{ detailTarget.section }}</template>
        </p>
        <p v-if="detailTarget.notes" class="detailNotes">{{ detailTarget.notes }}</p>

        <div class="detailMeta mt">
          <p v-if="detailTarget.owner_name">เจ้าของ: {{ detailTarget.owner_name }}</p>
          <p>เพิ่มโดย {{ detailTarget.created_by_name || '—' }}</p>
          <p>
            แก้ล่าสุด {{ formatDateTime(detailTarget.updated_at) }}<span v-if="detailTarget.updated_by_name"> โดย {{ detailTarget.updated_by_name }}</span>
          </p>
        </div>

        <div class="divider"></div>

        <div class="detailRefBlock">
          <div class="between">
            <b>รูปจริงหลังแปรอักษร</b>
            <small class="note">
              {{ detailRealPhotos.length > 0 ? `${detailRealPhotos.length} / ${MAX_REAL_PHOTOS} รูป` : `ยังไม่มีรูปจริง (สูงสุด ${MAX_REAL_PHOTOS} รูป)` }}
            </small>
          </div>
          <p v-if="detailRealError" class="notice" role="alert">{{ detailRealError }}</p>
          <p v-if="detailRealMessage" class="notice good" role="status">{{ detailRealMessage }}</p>

          <div v-if="canManageStunts" class="detailRealUpload">
            <input
              v-model="detailRealCaption"
              type="text"
              maxlength="200"
              placeholder="คำอธิบายรูป (ไม่บังคับ) เช่น รอบจริง, มุมสูง"
              :disabled="detailRealUploading || detailRealPhotos.length >= MAX_REAL_PHOTOS"
            />
            <label
              class="slim fileBtn"
              :class="{ disabled: detailRealUploading || detailRealPhotos.length >= MAX_REAL_PHOTOS }"
              :aria-busy="detailRealUploading || undefined"
            >
              <i v-if="detailRealUploading" class="bi bi-arrow-repeat animate-spin" aria-hidden="true" />
              <i v-else class="bi bi-camera" aria-hidden="true" />
              {{ detailRealUploading ? 'กำลังอัปโหลด…' : 'เพิ่มรูปจริง' }}
              <input
                type="file"
                accept="image/png,image/jpeg,image/webp"
                multiple
                class="hidden"
                :disabled="detailRealUploading || detailRealPhotos.length >= MAX_REAL_PHOTOS"
                @change="onDetailRealFiles"
              />
            </label>
          </div>

          <div v-if="detailRealLoading" class="note">กำลังโหลดรูปจริง…</div>
          <div v-else-if="detailRealPhotos.length > 0" class="detailRealList">
            <div v-for="photo in detailRealPhotos" :key="photo.id" class="detailRealItem">
              <a
                :href="absoluteApiUrl(photo.image_url) || '#'"
                target="_blank"
                rel="noopener noreferrer"
                class="detailRealThumb"
                title="เปิดดูรูปเต็ม"
              >
                <img
                  :src="absoluteApiUrl(photo.thumbnail_url ?? photo.image_url) || ''"
                  :alt="photo.caption || `รูปจริงฉาก ${detailTarget.code}`"
                  loading="lazy"
                />
              </a>
              <div class="detailRealInfo">
                <b v-if="photo.caption" class="cut">{{ photo.caption }}</b>
                <small class="note">
                  {{ formatDateTime(photo.created_at) }}<template v-if="photo.uploaded_by_name"> · {{ photo.uploaded_by_name }}</template>
                </small>
              </div>
              <IconButton
                v-if="canManageStunts"
                class="icon"
                icon="bi-trash"
                label="ลบรูปจริง"
                title="ลบรูปจริง"
                @click="deleteDetailRealPhoto(photo)"
              />
            </div>
          </div>
        </div>

        <div class="divider"></div>

        <div class="detailRefBlock">
          <div class="between">
            <b>รูปต้นฉบับ</b>
            <small class="note">
              {{ detailTarget.reference_image_path ? 'บันทึกไว้แล้ว' : 'ยังไม่มีรูปต้นฉบับ' }}
            </small>
          </div>
          <p v-if="detailRefError" class="notice" role="alert">{{ detailRefError }}</p>
          <p v-if="detailRefMessage" class="notice good" role="status">{{ detailRefMessage }}</p>
          <div v-if="detailRefLoading" class="note">กำลังโหลดรูปต้นฉบับ…</div>
          <div v-else-if="detailRefUrl" class="detailRefPreview">
            <img :src="detailRefUrl" :alt="`รูปต้นฉบับฉาก ${detailTarget.code}`" />
          </div>
          <div class="row detailRefActions">
            <a
              v-if="detailRefUrl"
              :href="detailRefUrl"
              target="_blank"
              rel="noopener noreferrer"
              class="slim buttonLink"
            >
              <i class="bi bi-box-arrow-up-right" aria-hidden="true" />เปิดดูรูปต้นฉบับ
            </a>
            <label
              v-if="fieldEditable"
              class="slim fileBtn"
              :class="{ disabled: detailRefUploading }"
              :aria-busy="detailRefUploading || undefined"
            >
              <i v-if="detailRefUploading" class="bi bi-arrow-repeat animate-spin" aria-hidden="true" />
              <i v-else class="bi bi-upload" aria-hidden="true" />
              {{ detailRefUploading ? 'กำลังอัปโหลด…' : (detailTarget.reference_image_path ? 'เปลี่ยนรูปต้นฉบับ' : 'อัปโหลดรูปต้นฉบับ') }}
              <input
                type="file"
                accept="image/png,image/jpeg,image/webp"
                class="hidden"
                :disabled="detailRefUploading"
                @change="onDetailRefFile"
              />
            </label>
          </div>
        </div>

        <div class="divider"></div>

        <div class="detailRefBlock">
          <div class="between">
            <b>รูปจริงหลังแปรอักษร</b>
            <small class="note">
              {{ detailRealPhotos.length > 0 ? `${detailRealPhotos.length} / ${MAX_REAL_PHOTOS} รูป` : `ยังไม่มีรูปจริง (สูงสุด ${MAX_REAL_PHOTOS} รูป)` }}
            </small>
          </div>
          <p v-if="detailRealError" class="notice" role="alert">{{ detailRealError }}</p>
          <p v-if="detailRealMessage" class="notice good" role="status">{{ detailRealMessage }}</p>

          <div v-if="canManageStunts" class="detailRealUpload">
            <input
              v-model="detailRealCaption"
              type="text"
              maxlength="200"
              placeholder="คำอธิบายรูป (ไม่บังคับ) เช่น รอบจริง, มุมสูง"
              :disabled="detailRealUploading || detailRealPhotos.length >= MAX_REAL_PHOTOS"
            />
            <label
              class="slim fileBtn"
              :class="{ disabled: detailRealUploading || detailRealPhotos.length >= MAX_REAL_PHOTOS }"
              :aria-busy="detailRealUploading || undefined"
            >
              <i v-if="detailRealUploading" class="bi bi-arrow-repeat animate-spin" aria-hidden="true" />
              <i v-else class="bi bi-camera" aria-hidden="true" />
              {{ detailRealUploading ? 'กำลังอัปโหลด…' : 'เพิ่มรูปจริง' }}
              <input
                type="file"
                accept="image/png,image/jpeg,image/webp"
                multiple
                class="hidden"
                :disabled="detailRealUploading || detailRealPhotos.length >= MAX_REAL_PHOTOS"
                @change="onDetailRealFiles"
              />
            </label>
          </div>

          <div v-if="detailRealLoading" class="note">กำลังโหลดรูปจริง…</div>
          <div v-else-if="detailRealPhotos.length > 0" class="detailRealList">
            <div v-for="photo in detailRealPhotos" :key="photo.id" class="detailRealItem">
              <a
                :href="absoluteApiUrl(photo.image_url) || '#'"
                target="_blank"
                rel="noopener noreferrer"
                class="detailRealThumb"
                title="เปิดดูรูปเต็ม"
              >
                <img
                  :src="absoluteApiUrl(photo.thumbnail_url ?? photo.image_url) || ''"
                  :alt="photo.caption || `รูปจริงฉาก ${detailTarget.code}`"
                  loading="lazy"
                />
              </a>
              <div class="detailRealInfo">
                <b v-if="photo.caption" class="cut">{{ photo.caption }}</b>
                <small class="note">
                  {{ formatDateTime(photo.created_at) }}<template v-if="photo.uploaded_by_name"> · {{ photo.uploaded_by_name }}</template>
                </small>
              </div>
              <IconButton
                v-if="canManageStunts"
                class="icon"
                icon="bi-trash"
                label="ลบรูปจริง"
                title="ลบรูปจริง"
                @click="deleteDetailRealPhoto(photo)"
              />
            </div>
          </div>
        </div>

        <div class="divider"></div>

        <div class="detailActions">
          <p v-if="downloadError" class="notice" role="alert">{{ downloadError }}</p>
          <button type="button" class="item" :disabled="downloading" @click="downloadScenePng(detailTarget!)">
            <i class="bi bi-download" aria-hidden="true" />
            <span class="grow"><b>{{ downloading ? 'กำลังเตรียม PNG…' : 'ดาวน์โหลด PNG' }}</b></span>
          </button>
          <button type="button" class="item" @click="detailStudio(detailTarget!)">
            <PixelIcon name="edit" />
            <span class="grow"><b>เปิด Studio</b><small>วาดและแก้ไขภาพพิกเซล</small></span>
            <span class="chev"><PixelIcon name="right" /></span>
          </button>
          <button type="button" class="item" @click="detailConvert(detailTarget!)">
            <PixelIcon name="image" />
            <span class="grow"><b>แปลงรูป</b><small>แปลงรูปภาพเป็นพิกเซล</small></span>
            <span class="chev"><PixelIcon name="right" /></span>
          </button>
          <button type="button" class="item" @click="detailStadium(detailTarget!)">
            <PixelIcon name="grid" />
            <span class="grow"><b>พรีวิว 3D</b><small>ดูฉากบนแสตนจำลอง</small></span>
            <span class="chev"><PixelIcon name="right" /></span>
          </button>
          <button v-if="canViewStunts && event" type="button" class="item" @click="openSeatViewer">
            <PixelIcon name="book" />
            <span class="grow"><b>ตรวจโพยรายที่นั่ง</b><small>ดูภาพฉากบนที่นั่ง</small></span>
            <span class="chev"><PixelIcon name="right" /></span>
          </button>

          <template v-if="fieldEditable">
            <button type="button" class="item" @click="detailEdit(detailTarget!)">
              <PixelIcon name="edit" />
              <span class="grow"><b>แก้ไขข้อมูลฉาก</b><small>ชื่อ รหัส ด้าน และสถานะ</small></span>
              <span class="chev"><PixelIcon name="right" /></span>
            </button>
            <button type="button" class="item" @click="detailDuplicate(detailTarget!)">
              <PixelIcon name="plus" />
              <span class="grow"><b>ทำสำเนา</b><small>สร้างฉากใหม่จากภาพนี้</small></span>
              <span class="chev"><PixelIcon name="right" /></span>
            </button>
            <button type="button" class="item red" @click="detailDelete(detailTarget!)">
              <PixelIcon name="x" />
              <span class="grow"><b>ลบฉาก</b><small>ลบพร้อมประวัติการแก้ไข</small></span>
              <span class="chev"><PixelIcon name="right" /></span>
            </button>
          </template>
          <p v-else class="note">รอบสนามกำลังเปิดอยู่ — ดูรายละเอียดได้อย่างเดียว</p>
        </div>
      </template>
    </PixelSheet>

    <!-- ฟอร์มสร้าง/แก้ไข -->
    <PixelSheet v-model="editorOpen" :title="editorTitle">
      <form class="editorForm" @submit.prevent="saveDraft">
        <label class="fieldLabel">
          <small>รหัสฉาก</small>
          <input
            v-model="draft.code"
            placeholder="CODE_01 (เว้นว่างให้ระบบสร้างได้)"
            :required="draft.id !== null"
          />
        </label>
        <label class="fieldLabel">
          <small>ชื่อฉาก</small>
          <input v-model="draft.title" placeholder="เปิดตัว" required />
        </label>
        <label class="fieldLabel">
          <small>เจ้าของรูป / ผู้ออกแบบ (ไม่บังคับ)</small>
          <input id="stunt-owner" v-model="draft.owner_name" maxlength="120" />
        </label>
        <label class="fieldLabel">
          <small>กลุ่ม/ช่วง</small>
          <input v-model="draft.section" placeholder="เช่น เพลงเชียร์ 1" />
        </label>
        <label class="fieldLabel">
          <small>แสตน</small>
          <select v-model.number="draft.stand_id" :disabled="draft.id !== null">
            <option v-for="stand in stands" :key="stand.id" :value="stand.id">
              {{ stand.name }} ({{ stand.rows }}×{{ stand.cols }})
            </option>
          </select>
        </label>
        <label class="fieldLabel">
          <small>ด้าน</small>
          <select v-model="draft.side">
            <option value="A">ด้าน A</option>
            <option value="B">ด้าน B</option>
          </select>
        </label>
        <div class="checkRow">
          <input v-model="draft.is_main" type="checkbox" aria-describedby="main-stunt-print-hint" />
          <label for="main-stunt-print-hint">โค้ดหลัก (ปริ้นท์ลงแผ่น)</label>
        </div>
        <p id="main-stunt-print-hint" class="note">
          แสตนนี้มี {{ mainSceneCount }} ฉากหลัก ·
          ใบโค้ดรายคนใช้ 3 คอลัมน์ × 4 แถว · แผ่นรวมภาพใช้ 2 คอลัมน์ × 6 แถว ·
          เกิน 12 ขึ้นแผ่นใหม่ (ใบโค้ดรายคนแยกตามคน) · เลือก/จัดลำดับได้ตอน export
        </p>
        <label v-if="draft.id !== null" class="fieldLabel">
          <small>สถานะ</small>
          <select v-model="draft.status">
            <option v-for="opt in statusOptions" :key="opt.key" :value="opt.key" :disabled="opt.key === 'published'">{{ opt.label }}</option>
          </select>
        </label>
        <label class="fieldLabel">
          <small>หมายเหตุ</small>
          <textarea v-model="draft.notes" rows="2" placeholder="คำใบ้ให้เด็ก เช่น ยกค้าง 8 จังหวะ" />
        </label>
        <p v-if="formError" class="red" role="alert">{{ formError }}</p>
        <div class="sheetFoot group">
          <button type="submit" class="primary grow" :disabled="saving || !fieldEditable">
            {{ saving ? 'กำลังบันทึก…' : 'บันทึก' }}
          </button>
          <button type="button" class="grow" @click="editorOpen = false">ยกเลิก</button>
        </div>
      </form>
    </PixelSheet>

    <AppModal :model-value="Boolean(duplicateTarget)" title="ทำสำเนาฉาก" @update:model-value="(open) => { if (!open && !saving) duplicateTarget = null }">
      <form class="space-y-3" @submit.prevent="duplicateStunt">
        <label class="block text-sm">
          รหัสของฉากสำเนา
          <input v-model="duplicateCode" class="field mt-1" required :disabled="saving" />
        </label>
        <p v-if="error" class="text-sm text-danger" role="alert">{{ error }}</p>
        <button type="submit" class="btn-primary" :disabled="!fieldEditable || !duplicateCode.trim() || saving">
          {{ saving ? 'กำลังทำสำเนา…' : 'ทำสำเนา' }}
        </button>
      </form>
    </AppModal>
    <AppModal :model-value="Boolean(deleteTarget)" title="ลบฉาก" @update:model-value="(open) => { if (!open && !saving) deleteTarget = null }">
      <p class="mb-3 text-sm">ลบฉาก {{ deleteTarget?.code }} · {{ deleteTarget?.title }} พร้อมประวัติการแก้ไข</p>
      <p v-if="error" class="mb-2 text-sm text-danger" role="alert">{{ error }}</p>
      <button type="button" class="btn-danger" :disabled="!fieldEditable || saving" @click="removeStunt">
        {{ saving ? 'กำลังลบ…' : 'ยืนยันลบฉาก' }}
      </button>
    </AppModal>
  </div>
</template>

<style scoped>
.stuntsPage .listMeta {
  margin-top: 12px;
  margin-bottom: 2px;
}
.sceneOpen {
  min-width: 0;
  gap: 10px;
  padding: 0;
}
.stuntsPage .library .entry:not(.reorderEntry) .thumb {
  width: clamp(110px, 45%, 176px);
}
@media (max-width: 480px) {
  .entry:not(.reorderEntry) .sceneOpen {
    flex-direction: column;
    align-items: flex-start;
  }
  .entry:not(.reorderEntry) .sceneOpen .grow {
    width: 100%;
  }
  .stuntsPage .library .entry:not(.reorderEntry) .thumb {
    width: min(100%, 136px);
  }
}
.listTools {
  gap: 4px;
  flex: none;
  align-items: center;
}
.listTools button {
  flex: none;
  white-space: nowrap;
}
.listMeta small {
  white-space: nowrap;
}
@media (max-width: 600px) {
  .toolLabel {
    display: none;
  }
}
.entry :deep(button[aria-haspopup='menu']) {
  border: 0;
  background: transparent;
  width: 48px;
  min-width: 48px;
  padding: 0;
  color: var(--muted);
}
.detailPills {
  flex-wrap: wrap;
  gap: 8px;
}
.detailNotes {
  margin-top: 10px;
}
.detailMeta {
  display: grid;
  gap: 4px;
  color: var(--muted);
  font-size: 14px;
}
.detailActions {
  margin-top: 4px;
}
.detailRefBlock {
  display: grid;
  gap: 8px;
}
.detailRefPreview {
  border-radius: 10px;
  border: 1px solid var(--line);
  background: var(--surface, #f8fafc);
  overflow: hidden;
  max-height: 180px;
  display: grid;
  place-items: center;
}
.detailRefPreview img {
  max-width: 100%;
  max-height: 180px;
  object-fit: contain;
}
.detailRefActions {
  flex-wrap: wrap;
  gap: 8px;
}
.detailRefActions .fileBtn,
.detailRefActions .buttonLink {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  cursor: pointer;
  text-decoration: none;
}
.detailRefActions .fileBtn.disabled {
  opacity: 0.6;
  pointer-events: none;
}
.detailRealUpload {
  display: flex;
  gap: 8px;
  align-items: center;
  flex-wrap: wrap;
}
.detailRealUpload input[type='text'] {
  flex: 1 1 180px;
  min-width: 0;
}
.detailRealUpload .fileBtn {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  cursor: pointer;
  flex: none;
}
.detailRealUpload .fileBtn.disabled {
  opacity: 0.6;
  pointer-events: none;
}
.detailRealList {
  display: grid;
  gap: 8px;
}
.detailRealItem {
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 6px;
  border: 1px solid var(--line);
  border-radius: 10px;
  background: var(--surface, #f8fafc);
}
.detailRealThumb {
  width: 64px;
  height: 48px;
  flex: none;
  border-radius: 6px;
  overflow: hidden;
  border: 1px solid var(--line);
  display: grid;
  place-items: center;
  background: white;
}
.detailRealThumb img {
  width: 100%;
  height: 100%;
  object-fit: cover;
}
.detailRealInfo {
  flex: 1 1 auto;
  min-width: 0;
  display: grid;
  gap: 2px;
}
.publishBlock {
  padding: 11px 0;
  border-bottom: 1px solid var(--line);
}
.publishBlock .line {
  gap: 8px;
}
.publishBlock .publishAction {
  margin-top: 8px;
}
.publishBlock .publishAction :deep(button) {
  width: 100%;
}
.reorderEntry {
  gap: 6px;
}
.dragHandle {
  color: var(--muted);
  font-size: 14px;
  letter-spacing: -2px;
  flex: none;
  cursor: grab;
}
.reorderMeta {
  color: var(--muted);
}
.reorderBtns {
  display: flex;
  gap: 2px;
  flex: none;
}
.reorderEntry.is-dragging {
  opacity: 0.5;
}
.editorForm {
  display: grid;
  gap: 12px;
  padding-bottom: 2px;
}
.fieldLabel {
  display: block;
}
.fieldLabel small {
  margin-bottom: 4px;
}
.editorForm textarea {
  width: 100%;
  min-height: 76px;
  padding: 10px 14px;
  border-radius: 10px;
  border: 1px solid #d8dde4;
  background: white;
  resize: vertical;
}
.checkRow {
  display: flex;
  align-items: center;
  gap: 8px;
}
.checkRow input[type='checkbox'] {
  width: 20px;
  height: 20px;
  min-height: 20px;
  padding: 0;
  accent-color: var(--red);
  flex: none;
}
.editorForm .sheetFoot {
  margin-top: 4px;
}
.btn-primary,
.btn-danger {
  min-height: 48px;
  border-radius: 10px;
  padding: 8px 16px;
  font-weight: 600;
  cursor: pointer;
}
.btn-primary {
  background: #a51d36;
  color: white;
}
.btn-danger {
  background: #b42318;
  color: white;
}
</style>
