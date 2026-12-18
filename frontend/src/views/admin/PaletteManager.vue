<script setup lang="ts">
import { computed, onMounted, reactive, ref, watch } from 'vue'
import AppButton from '@/components/ui/AppButton.vue'
import AppDropdown from '@/components/ui/AppDropdown.vue'
import AppModal from '@/components/ui/AppModal.vue'
import PixelPaletteGuidance from '@/components/PixelPaletteGuidance.vue'
import PixelIcon from '@/components/pixel/PixelIcon.vue'
import PixelTitle from '@/components/pixel/PixelTitle.vue'
import { useEventContext } from '@/composables/eventContext'
import { autoTextColor, normalizeHex } from '@/lib/color'
import { errorMessage } from '@/lib/format'
import * as palettesService from '@/services/palettes'
import { updateEvent } from '@/services/events'
import { useAuthStore } from '@/stores/auth'
import type { DropdownItem } from '@/components/ui/types'
import type { ColorCreate, ColorOut, PaletteOut } from '@/types/domain'

const ctx = useEventContext()
const event = ctx?.event
const auth = useAuthStore()
const canBindPalettes = computed(() => auth.hasPermission('MANAGE_EVENTS'))

/** ชุดสีมาตรฐาน 12 สี — ใช้ได้ทั้งสร้างใหม่และเติมเข้าชุดเดิม */
const PRESET: Array<{ code: string; name_th: string; hex: string }> = [
  { code: '01', name_th: 'แดง', hex: '#B91C1C' },
  { code: '02', name_th: 'ขาว', hex: '#FFFFFF' },
  { code: '03', name_th: 'ดำ', hex: '#111111' },
  { code: '04', name_th: 'เหลือง', hex: '#FACC15' },
  { code: '05', name_th: 'ส้ม', hex: '#F97316' },
  { code: '06', name_th: 'เขียว', hex: '#15803D' },
  { code: '07', name_th: 'เขียวอ่อน', hex: '#86EFAC' },
  { code: '08', name_th: 'ฟ้า', hex: '#0EA5E9' },
  { code: '09', name_th: 'น้ำเงิน', hex: '#1D4ED8' },
  { code: '10', name_th: 'ม่วง', hex: '#7E22CE' },
  { code: '11', name_th: 'ชมพู', hex: '#EC4899' },
  { code: '12', name_th: 'เทา', hex: '#78716C' },
]

const palettes = ref<PaletteOut[]>([])
const selectedId = ref<number | null>(null)
const loading = ref(true)
const loadFailed = ref(false)
const saving = ref(false)
const error = ref('')
const message = ref('')

const selected = computed(() => palettes.value.find((p) => p.id === selectedId.value) ?? null)
const sides = ['A', 'B'] as const
const bindingField = { A: 'palette_a_id', B: 'palette_b_id' } as const
const missingSides = computed(() => sides.filter((side) => !event?.value?.[bindingField[side]]))
const bindingSaving = ref(false)

async function bindSide(side: 'A' | 'B', change: Event) {
  const currentEvent = event?.value
  const select = change.target as HTMLSelectElement
  if (!currentEvent || !canBindPalettes.value || bindingSaving.value) return
  const field = bindingField[side]
  const paletteId = Number(select.value)
  if (!palettes.value.some((palette) => palette.id === paletteId)) return
  if (paletteId === currentEvent[field]) return
  bindingSaving.value = true
  clearMessages()
  try {
    await updateEvent(currentEvent.id, { [field]: paletteId })
    await ctx?.reload()
    message.value = `บันทึกชุดสีด้าน ${side} แล้ว`
  } catch (e) {
    select.value = String(currentEvent[field] ?? '')
    error.value = errorMessage(e)
  } finally {
    bindingSaving.value = false
  }
}

// ── Palette Create & Edit Modals ───────────────────────────────────
const showCreate = ref(false)
const createForm = reactive({ name: 'ชุดสีหลัก', description: '' })

const showMetaModal = ref(false)
const paletteForm = reactive({ name: '', description: '', is_default: false })

function clearMessages() {
  error.value = ''
  message.value = ''
}

async function load() {
  if (!event?.value) return
  loading.value = true
  loadFailed.value = false
  clearMessages()
  try {
    palettes.value = await palettesService.listPalettes(event.value.id)
    if (palettes.value.length > 0) {
      if (!palettes.value.some((p) => p.id === selectedId.value)) {
        selectedId.value = palettes.value[0]!.id
      }
    } else {
      selectedId.value = null
    }
    syncPaletteForm()
  } catch (e) {
    loadFailed.value = true
    error.value = errorMessage(e)
  } finally {
    loading.value = false
  }
}

onMounted(load)

watch(selectedId, () => {
  syncPaletteForm()
  clearMessages()
})

function syncPaletteForm() {
  const p = selected.value
  if (!p) return
  paletteForm.name = p.name
  paletteForm.description = p.description ?? ''
  paletteForm.is_default = p.is_default
}

function replacePalette(updated: PaletteOut) {
  palettes.value = palettes.value.map((p) => (p.id === updated.id ? updated : p))
  syncPaletteForm()
}

async function refreshSelected() {
  if (!selected.value) return
  const fresh = await palettesService.getPalette(selected.value.id)
  replacePalette(fresh)
}

async function createPalette(withPreset: boolean) {
  if (!event?.value) return
  if (!createForm.name.trim()) {
    error.value = 'ต้องใส่ชื่อชุดสี'
    return
  }
  saving.value = true
  clearMessages()
  try {
    const colors: ColorCreate[] = withPreset
      ? PRESET.map((c, i) => ({
          code: c.code,
          name_th: c.name_th,
          hex: c.hex,
          text_color: autoTextColor(c.hex),
          order_index: i,
        }))
      : []
    const created = await palettesService.createPalette(event.value.id, {
      name: createForm.name.trim(),
      description: createForm.description.trim() || null,
      colors,
    })
    palettes.value = [...palettes.value, created]
    selectedId.value = created.id
    showCreate.value = false
    createForm.name = 'ชุดสีหลัก'
    createForm.description = ''
    message.value = withPreset ? 'สร้างชุดสีจาก preset แล้ว' : 'สร้างชุดสีแล้ว'
  } catch (e) {
    error.value = errorMessage(e)
  } finally {
    saving.value = false
  }
}

function openMetaEdit() {
  syncPaletteForm()
  showMetaModal.value = true
}

async function savePalette() {
  if (!selected.value) return
  saving.value = true
  clearMessages()
  try {
    const updated = await palettesService.updatePalette(selected.value.id, {
      name: paletteForm.name.trim(),
      description: paletteForm.description.trim() || null,
      is_default: paletteForm.is_default,
    })
    replacePalette(updated)
    showMetaModal.value = false
    message.value = 'บันทึกชุดสีแล้ว'
  } catch (e) {
    error.value = errorMessage(e)
  } finally {
    saving.value = false
  }
}

async function removePalette() {
  const p = selected.value
  if (!p) return
  if (!window.confirm(`ลบชุดสี "${p.name}"? สีทั้งหมดในชุดจะหายไปด้วย`)) return
  saving.value = true
  clearMessages()
  try {
    await palettesService.deletePalette(p.id)
    palettes.value = palettes.value.filter((x) => x.id !== p.id)
    selectedId.value = palettes.value[0]?.id ?? null
    showMetaModal.value = false
    message.value = 'ลบชุดสีแล้ว'
  } catch (e) {
    error.value = errorMessage(e)
  } finally {
    saving.value = false
  }
}

// ── Color Add / Edit Modal (แทนฟอร์มค้างท้ายตาราง) ─────────────────
const showColorModal = ref(false)
const editingColorId = ref<number | null>(null)
const colorForm = reactive({
  code: '',
  name_th: '',
  hex: '#B91C1C',
  text_color: autoTextColor('#B91C1C'),
})

function openAddColor() {
  editingColorId.value = null
  colorForm.code = ''
  colorForm.name_th = ''
  colorForm.hex = '#B91C1C'
  colorForm.text_color = autoTextColor('#B91C1C')
  clearMessages()
  showColorModal.value = true
}

function openEditColor(color: ColorOut) {
  editingColorId.value = color.id
  colorForm.code = color.code
  colorForm.name_th = color.name_th
  colorForm.hex = color.hex
  colorForm.text_color = color.text_color
  clearMessages()
  showColorModal.value = true
}

function onColorHexInput() {
  const normalized = normalizeHex(colorForm.hex)
  if (normalized) {
    colorForm.hex = normalized
    colorForm.text_color = autoTextColor(normalized)
  }
}

async function saveColorModal() {
  if (!selected.value) return
  if (!colorForm.code.trim() || !colorForm.name_th.trim()) {
    error.value = 'ต้องใส่รหัสสีและชื่อสี'
    return
  }
  const hex = normalizeHex(colorForm.hex)
  if (!hex) {
    error.value = 'สีต้องอยู่ในรูป #RRGGBB'
    return
  }
  saving.value = true
  clearMessages()
  try {
    if (editingColorId.value === null) {
      await palettesService.addColor(selected.value.id, {
        code: colorForm.code.trim(),
        name_th: colorForm.name_th.trim(),
        hex,
        text_color: colorForm.text_color,
        order_index: selected.value.colors.length,
      })
      message.value = 'เพิ่มสีแล้ว'
    } else {
      await palettesService.updateColor(selected.value.id, editingColorId.value, {
        code: colorForm.code.trim(),
        name_th: colorForm.name_th.trim(),
        hex,
        text_color: colorForm.text_color,
      })
      message.value = 'บันทึกสีแล้ว'
    }
    await refreshSelected()
    showColorModal.value = false
  } catch (e) {
    error.value = errorMessage(e)
  } finally {
    saving.value = false
  }
}

async function addPresetColors() {
  const p = selected.value
  if (!p) return
  saving.value = true
  clearMessages()
  try {
    const used = new Set(p.colors.map((c) => c.code))
    let added = 0
    let order = p.colors.length
    for (const preset of PRESET) {
      if (used.has(preset.code)) continue
      await palettesService.addColor(p.id, {
        ...preset,
        text_color: autoTextColor(preset.hex),
        order_index: order,
      })
      order += 1
      added += 1
    }
    await refreshSelected()
    message.value = added > 0 ? `เพิ่ม ${added} สีจาก preset` : 'มีสีครบ preset แล้ว'
  } catch (e) {
    error.value = errorMessage(e)
  } finally {
    saving.value = false
  }
}

async function moveColor(color: ColorOut, delta: -1 | 1) {
  const p = selected.value
  if (!p) return
  const index = p.colors.findIndex((c) => c.id === color.id)
  const other = p.colors[index + delta]
  if (!other) return
  saving.value = true
  clearMessages()
  try {
    await palettesService.updateColor(p.id, color.id, { order_index: other.order_index })
    await palettesService.updateColor(p.id, other.id, { order_index: color.order_index })
    await refreshSelected()
  } catch (e) {
    error.value = errorMessage(e)
  } finally {
    saving.value = false
  }
}

// ── ลบสี (AppModal + เลือกสีทดแทน) ─────────────────────────────────
const deletingId = ref<number | null>(null)
const replacementId = ref<number | null>(null)

const deleteTarget = computed(() =>
  selected.value?.colors.find((c) => c.id === deletingId.value) ?? null,
)
const deleteOpen = computed({
  get: () => deleteTarget.value !== null,
  set: (v: boolean) => {
    if (!v) deletingId.value = null
  },
})
const replacementOptions = computed(() =>
  (selected.value?.colors ?? []).filter((c) => c.id !== deletingId.value),
)

function startDelete(color: ColorOut) {
  deletingId.value = color.id
  replacementId.value = replacementOptions.value[0]?.id ?? null
  clearMessages()
}

async function confirmDelete() {
  if (!selected.value || deletingId.value === null) return
  saving.value = true
  clearMessages()
  try {
    await palettesService.deleteColor(
      selected.value.id,
      deletingId.value,
      replacementId.value,
    )
    await refreshSelected()
    deletingId.value = null
    message.value = 'ลบสีแล้ว — ฉากที่ใช้สีนี้ถูกแทนสีให้แล้ว'
  } catch (e) {
    error.value = errorMessage(e)
  } finally {
    saving.value = false
  }
}

// ── JSON import / export ─────────────────────────────────────────
const fileInput = ref<HTMLInputElement | null>(null)

function exportJson() {
  const p = selected.value
  if (!p) return
  const payload = {
    name: p.name,
    description: p.description,
    colors: p.colors.map((c) => ({
      code: c.code,
      name_th: c.name_th,
      hex: c.hex,
      text_color: c.text_color,
    })),
  }
  const blob = new Blob([JSON.stringify(payload, null, 2)], { type: 'application/json' })
  const url = URL.createObjectURL(blob)
  const a = document.createElement('a')
  a.href = url
  a.download = `palette-${p.id}.json`
  a.click()
  URL.revokeObjectURL(url)
}

async function onImportFile(domEvent: Event) {
  const input = domEvent.target as HTMLInputElement
  const file = input.files?.[0]
  if (!file || !event?.value) return
  saving.value = true
  clearMessages()
  try {
    const raw = JSON.parse(await file.text()) as {
      name?: unknown
      description?: unknown
      colors?: unknown
    }
    const name = typeof raw.name === 'string' && raw.name.trim() ? raw.name.trim() : 'ชุดสีนำเข้า'
    if (!Array.isArray(raw.colors)) throw new Error('ไฟล์ไม่มีรายการ colors')
    const colors: ColorCreate[] = raw.colors.map((item, index) => {
      const c = item as Record<string, unknown>
      const code = typeof c.code === 'string' ? c.code.trim() : ''
      const nameTh = typeof c.name_th === 'string' ? c.name_th.trim() : ''
      const hex = typeof c.hex === 'string' ? normalizeHex(c.hex) : null
      if (!code || !nameTh || !hex) {
        throw new Error(`สีรายการที่ ${index + 1} ไม่ครบ (code/name_th/hex)`)
      }
      const text = typeof c.text_color === 'string' ? normalizeHex(c.text_color) : null
      return {
        code,
        name_th: nameTh,
        hex,
        text_color: text ?? autoTextColor(hex),
        order_index: index,
      }
    })
    const created = await palettesService.createPalette(event.value.id, {
      name,
      description: typeof raw.description === 'string' ? raw.description : null,
      colors,
    })
    palettes.value = [...palettes.value, created]
    selectedId.value = created.id
    message.value = `นำเข้าชุดสี ${colors.length} สีแล้ว`
  } catch (e) {
    error.value = errorMessage(e)
  } finally {
    saving.value = false
    if (fileInput.value) fileInput.value.value = ''
  }
}

const textColorPreviewStyle = (hex: string, text: string) => ({
  backgroundColor: hex,
  color: text,
})

const paletteMenu = computed<DropdownItem[]>(() => {
  const items: DropdownItem[] = []
  if (selected.value) {
    items.push({ label: 'แก้ไขชุดสี', icon: 'bi-pencil', onClick: openMetaEdit })
    items.push({ label: 'ส่งออก JSON', icon: 'bi-download', onClick: exportJson })
  }
  items.push({ label: 'นำเข้า JSON', icon: 'bi-upload', onClick: () => fileInput.value?.click() })
  if (selected.value) {
    items.push({ label: 'ลบชุดสีนี้', icon: 'bi-trash3', danger: true, onClick: removePalette })
  }
  return items
})

/** แถบตัวอย่างสีของชุดสี (ใช้แสดงในรายการเลือกชุดสี — ไม่แก้ข้อมูล) */
function paletteSwatchStyle(palette: PaletteOut): Record<string, string> {
  const colors = palette.colors.slice(0, 4).map((color) => color.hex)
  if (colors.length === 0) return { background: '#eff2f6' }
  return { background: `linear-gradient(90deg, ${colors.join(', ')})` }
}
</script>

<template>
  <div class="pixel-ref palettePage">
    <PixelTitle title="ชุดสี">
      <template #actions>
        <button type="button" class="primary slim" @click="showCreate = true">
          <PixelIcon name="plus" />
          ชุดสีใหม่
        </button>
        <div class="paletteMenuWrap">
          <AppDropdown :items="paletteMenu" label="ตัวเลือกชุดสี">
            <template #trigger><PixelIcon name="more" /></template>
          </AppDropdown>
        </div>
      </template>
    </PixelTitle>

    <p
      v-if="error && !showColorModal && !showMetaModal && !showCreate"
      class="notice errorNotice"
      role="alert"
    >
      {{ error }}
    </p>
    <p v-if="message" class="notice good" role="status">{{ message }}</p>

    <div v-if="loading" class="card" role="status" aria-busy="true">
      <p class="note">กำลังโหลดชุดสี…</p>
    </div>

    <template v-else>
      <div v-if="event && !loadFailed" class="guidanceWrap">
        <PixelPaletteGuidance :event-name="event.name" :sides="missingSides" />
      </div>

      <div class="cols paletteCols">
        <div class="stack">
          <section v-if="event && !loadFailed" class="card">
            <div class="cardhead">
              <h2>ชุดสีด้าน A และ B</h2>
            </div>
            <div class="sideGrid">
              <div v-for="side in sides" :key="side" class="sideBox">
                <label :for="`palette-side-${side}`" class="sideLabel">ด้าน {{ side }}</label>
                <select
                  v-if="canBindPalettes"
                  :id="`palette-side-${side}`"
                  :value="event[bindingField[side]] ?? ''"
                  class="sideSelect"
                  :disabled="bindingSaving"
                  @change="bindSide(side, $event)"
                >
                  <option value="" disabled>ยังไม่ได้กำหนดชุดสี</option>
                  <option v-for="palette in palettes" :key="palette.id" :value="palette.id">
                    {{ palette.name }}
                  </option>
                </select>
                <p v-else class="sideName">
                  {{ palettes.find((palette) => palette.id === event?.[bindingField[side]])?.name ?? 'ยังไม่ได้กำหนดชุดสี' }}
                </p>
              </div>
            </div>
          </section>

          <section class="card paletteSampleCard">
            <div class="cardhead">
              <h2>ชุดสีตัวอย่าง</h2>
              <small v-if="selected">{{ selected.colors.length }} สี</small>
            </div>

            <input
              ref="fileInput"
              type="file"
              accept="application/json,.json"
              class="visuallyHidden"
              @change="onImportFile"
            />

            <div v-if="!selected" class="empty">
              <p><b>ยังไม่มีชุดสี</b></p>
              <p class="note">สร้างชุดสีใหม่ (เลือกใช้ preset 12 สีมาตรฐานได้) หรือนำเข้าไฟล์ JSON</p>
              <button type="button" class="primary slim" @click="showCreate = true">สร้างชุดสี</button>
            </div>

            <template v-else>
              <div class="selectedHead">
                <div class="min-w-0">
                  <h3>{{ selected.name }} ({{ selected.colors.length }} สี)</h3>
                  <p v-if="selected.description" class="note">{{ selected.description }}</p>
                </div>
                <div class="row colorActions">
                  <button type="button" class="text" @click="openMetaEdit">
                    <PixelIcon name="edit" />
                    <span>แก้ไขชุดสี</span>
                  </button>
                  <button type="button" class="text" :disabled="saving" @click="addPresetColors">
                    เติมสี preset
                  </button>
                  <button type="button" class="primary slim" @click="openAddColor">
                    <PixelIcon name="plus" />
                    เพิ่มสี
                  </button>
                </div>
              </div>

              <p v-if="selected.colors.length === 0" class="empty">
                ยังไม่มีสีในชุดนี้ — กด “เพิ่มสี” หรือ “เติมสี preset” ด้านบน
              </p>

              <div v-else class="colorList">
                <div
                  v-for="(color, index) in selected.colors"
                  :key="color.id"
                  class="entry colorRow"
                >
                  <span
                    class="seat colorSwatch"
                    :style="{ backgroundColor: color.hex, color: color.text_color }"
                    aria-hidden="true"
                  >
                    {{ color.code }}
                  </span>
                  <div class="grow min-w-0">
                    <b class="cut">{{ color.code }} · {{ color.name_th }}</b>
                    <small class="cut">{{ color.hex }} · อักษร {{ color.text_color }}</small>
                  </div>
                  <div class="colorTools">
                    <button
                      type="button"
                      class="icon"
                      :disabled="index === 0"
                      aria-label="เลื่อนขึ้น"
                      @click="moveColor(color, -1)"
                    >
                      <span class="flipUp"><PixelIcon name="down" /></span>
                    </button>
                    <button
                      type="button"
                      class="icon"
                      :disabled="index === selected.colors.length - 1"
                      aria-label="เลื่อนลง"
                      @click="moveColor(color, 1)"
                    >
                      <PixelIcon name="down" />
                    </button>
                    <button
                      type="button"
                      class="text editBtn"
                      aria-label="แก้ไข"
                      @click="openEditColor(color)"
                    >
                      <PixelIcon name="edit" />
                      <span>แก้ไข</span>
                    </button>
                    <button
                      type="button"
                      class="text red deleteBtn"
                      aria-label="ลบ"
                      @click="startDelete(color)"
                    >
                      <PixelIcon name="x" />
                      <span>ลบ</span>
                    </button>
                  </div>
                </div>
              </div>
            </template>
          </section>
        </div>

        <div class="stack">
          <section class="card paletteListCard">
            <div class="cardhead">
              <h2>ชุดสีในระบบ</h2>
              <small>{{ palettes.length }} ชุด</small>
            </div>
            <p v-if="palettes.length === 0" class="empty">ยังไม่มีชุดสีในงานนี้</p>
            <div v-else class="paletteList">
              <button
                v-for="palette in palettes"
                :key="palette.id"
                type="button"
                class="item paletteItem"
                :class="{ selected: selectedId === palette.id }"
                :aria-pressed="selectedId === palette.id"
                @click="selectedId = palette.id"
              >
                <span
                  class="palettePreview"
                  :style="paletteSwatchStyle(palette)"
                  aria-hidden="true"
                />
                <span class="grow min-w-0">
                  <b class="cut">
                    <span v-if="palette.is_default" aria-label="ชุดหลัก">★ </span>
                    {{ palette.name }}
                  </b>
                  <small class="cut">
                    {{ palette.colors.length }} สี{{ palette.description ? ` · ${palette.description}` : '' }}
                  </small>
                </span>
                <span v-if="selectedId === palette.id" class="pill yes">ใช้อยู่</span>
              </button>
            </div>
          </section>
        </div>
      </div>
    </template>

    <!-- Create Palette Modal -->
    <AppModal v-model="showCreate" title="สร้างชุดสีใหม่" size="md">
      <div class="space-y-3">
        <div>
          <label class="mb-1 block text-caption font-semibold text-ink-2">ชื่อชุดสี</label>
          <input v-model="createForm.name" class="field" />
        </div>
        <div>
          <label class="mb-1 block text-caption font-semibold text-ink-2">คำอธิบาย</label>
          <input v-model="createForm.description" class="field" />
        </div>
        <p v-if="error" class="text-caption text-danger">{{ error }}</p>
      </div>
      <template #footer>
        <div class="flex flex-wrap justify-end gap-2">
          <AppButton variant="secondary" :loading="saving" @click="createPalette(false)">สร้างชุดเปล่า</AppButton>
          <AppButton :loading="saving" @click="createPalette(true)">สร้างพร้อม preset 12 สี</AppButton>
        </div>
      </template>
    </AppModal>

    <!-- Edit Palette Meta Modal -->
    <AppModal v-model="showMetaModal" title="แก้ไขชุดสี" size="md">
      <div class="space-y-3">
        <div>
          <label class="mb-1 block text-caption font-semibold text-ink-2">ชื่อชุดสี</label>
          <input v-model="paletteForm.name" class="field" />
        </div>
        <div>
          <label class="mb-1 block text-caption font-semibold text-ink-2">คำอธิบาย</label>
          <input v-model="paletteForm.description" class="field" />
        </div>
        <label class="flex items-center gap-2 text-sm">
          <input v-model="paletteForm.is_default" type="checkbox" class="h-4 w-4 accent-brand" />
          ใช้เป็นชุดหลัก
        </label>
        <p v-if="error" class="text-caption text-danger">{{ error }}</p>
      </div>
      <template #footer>
        <div class="flex flex-wrap items-center justify-between gap-2">
          <AppButton variant="danger" @click="removePalette">ลบชุดสี</AppButton>
          <div class="flex gap-2">
            <AppButton variant="secondary" @click="showMetaModal = false">ยกเลิก</AppButton>
            <AppButton :loading="saving" @click="savePalette">บันทึก</AppButton>
          </div>
        </div>
      </template>
    </AppModal>

    <!-- Add / Edit Color Modal -->
    <AppModal
      v-model="showColorModal"
      :title="editingColorId === null ? 'เพิ่มสีใหม่' : 'แก้ไขสี'"
      size="md"
    >
      <form id="color-modal-form" class="space-y-3" @submit.prevent="saveColorModal">
        <div class="grid grid-cols-2 gap-3">
          <div>
            <label class="mb-1 block text-caption font-semibold text-ink-2">รหัส</label>
            <input v-model="colorForm.code" class="field" placeholder="01" required />
          </div>
          <div>
            <label class="mb-1 block text-caption font-semibold text-ink-2">ชื่อสี</label>
            <input v-model="colorForm.name_th" class="field" placeholder="แดงสด" required />
          </div>
        </div>
        <div class="grid gap-3 sm:grid-cols-2">
          <div>
            <label class="mb-1 block text-caption font-semibold text-ink-2">สีพื้นเพลท</label>
            <div class="flex gap-1.5">
              <input v-model="colorForm.hex" class="field" @input="onColorHexInput" />
              <input
                v-model="colorForm.hex"
                type="color"
                class="h-11 w-11 shrink-0 cursor-pointer rounded-control border border-line bg-surface p-1"
                aria-label="เลือกสี"
                @input="onColorHexInput"
              />
            </div>
          </div>
          <div>
            <label class="mb-1 block text-caption font-semibold text-ink-2">สีตัวอักษร</label>
            <div class="flex gap-1.5">
              <input v-model="colorForm.text_color" class="field" />
              <input
                v-model="colorForm.text_color"
                type="color"
                class="h-11 w-11 shrink-0 cursor-pointer rounded-control border border-line bg-surface p-1"
                aria-label="เลือกสีตัวอักษร"
              />
            </div>
          </div>
        </div>
        <div class="flex items-center gap-3 rounded-control bg-canvas px-3 py-2.5">
          <span class="text-caption text-ink-2">ตัวอย่างบนเพลท:</span>
          <span
            class="inline-block rounded border border-ink-3/30 px-3 py-1 text-sm font-bold"
            :style="textColorPreviewStyle(colorForm.hex || '#FFFFFF', colorForm.text_color || '#000000')"
          >
            {{ colorForm.code || '01' }}
          </span>
        </div>
        <p v-if="error" class="text-caption text-danger">{{ error }}</p>
      </form>
      <template #footer>
        <div class="flex justify-end gap-2">
          <AppButton variant="secondary" @click="showColorModal = false">ยกเลิก</AppButton>
          <AppButton type="submit" form="color-modal-form" :loading="saving">
            {{ editingColorId === null ? 'เพิ่มสี' : 'บันทึกสี' }}
          </AppButton>
        </div>
      </template>
    </AppModal>

    <!-- Delete Color Modal -->
    <AppModal
      v-model="deleteOpen"
      :title="deleteTarget ? `ลบสี ${deleteTarget.code} · ${deleteTarget.name_th}` : 'ลบสี'"
      description="ถ้าสีนี้ถูกใช้ในฉาก ระบบจะแทนด้วยสีที่เลือกและบันทึกฉากทั้งหมดใหม่ทันที"
      size="sm"
    >
      <div>
        <label class="mb-1 block text-caption font-semibold text-ink-2">สีทดแทน</label>
        <select v-model.number="replacementId" class="field">
          <option :value="null">— ไม่มี (ลบได้เฉพาะเมื่อไม่มีฉากใช้) —</option>
          <option v-for="c in replacementOptions" :key="c.id" :value="c.id">
            {{ c.code }} · {{ c.name_th }}
          </option>
        </select>
      </div>
      <template #footer>
        <div class="flex justify-end gap-2">
          <AppButton variant="secondary" @click="deleteOpen = false">ยกเลิก</AppButton>
          <AppButton variant="danger" :loading="saving" @click="confirmDelete">ยืนยันลบสี</AppButton>
        </div>
      </template>
    </AppModal>
  </div>
</template>

<style scoped>
.palettePage {
  min-width: 0;
}
.palettePage .stack {
  gap: 14px;
}
.paletteMenuWrap {
  display: flex;
  align-items: center;
}
.paletteMenuWrap :deep(.relative > button) {
  width: 48px;
  min-height: 48px;
  padding: 0;
  border: 0;
  border-radius: 10px;
  background: none;
  color: #5a6878;
}
.paletteMenuWrap :deep(.relative > button:hover) {
  background: #f0f2f5;
}
.guidanceWrap {
  margin-bottom: 12px;
}

/* ── ด้าน A / B ─────────────────────────────────────────────────── */
.sideGrid {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 10px;
}
.sideBox {
  min-width: 0;
  border: 1px solid var(--line);
  border-radius: 10px;
  padding: 10px 12px;
}
.sideLabel {
  display: block;
  font-size: 14px;
  font-weight: 700;
  margin-bottom: 4px;
}
.sideSelect {
  width: 100%;
  min-height: 48px;
}
.sideName {
  display: flex;
  align-items: center;
  min-height: 48px;
  font-size: 14px;
  color: var(--muted);
}

/* ── ชุดสีตัวอย่าง ──────────────────────────────────────────────── */
.selectedHead {
  display: flex;
  flex-wrap: wrap;
  align-items: flex-start;
  justify-content: space-between;
  gap: 8px 12px;
  margin: 2px 0 8px;
}
.selectedHead h3 {
  margin: 0;
}
.colorActions {
  margin-left: auto;
  flex: none;
}
.colorList {
  margin-top: 2px;
}
.colorRow {
  flex-wrap: wrap;
  gap: 8px 10px;
  min-height: 64px;
  padding: 8px 0;
}
.colorSwatch {
  width: 56px;
  height: 42px;
  flex: none;
  font-size: 15px;
  font-weight: 700;
  border-radius: 8px;
  box-shadow: inset 0 0 0 1px #1017201a;
}
.colorRow b {
  display: block;
  font-size: 15px;
}
.colorTools {
  display: flex;
  flex: none;
  flex-wrap: wrap;
  align-items: center;
  justify-content: flex-end;
  gap: 2px;
  margin-left: auto;
}
.colorTools .icon {
  width: 44px;
  min-height: 44px;
  padding: 0;
  color: #5a6878;
  border-radius: 10px;
}
.colorTools .text {
  min-height: 44px;
  padding: 0 6px;
  gap: 4px;
  font-size: 13px;
}
.colorTools .text svg {
  width: 16px;
  height: 16px;
}
.flipUp {
  display: inline-flex;
  transform: rotate(180deg);
}
.colorTools .red {
  color: var(--red);
}
.visuallyHidden {
  position: absolute;
  width: 1px;
  height: 1px;
  padding: 0;
  margin: -1px;
  overflow: hidden;
  clip: rect(0 0 0 0);
  white-space: nowrap;
  border: 0;
}

/* ── รายการชุดสีในระบบ ─────────────────────────────────────────── */
.paletteListCard .paletteItem {
  gap: 12px;
  background: none;
  min-height: 64px;
}
.paletteListCard .paletteItem:hover {
  background: #f7f8fa;
}
.paletteListCard .paletteItem.selected {
  color: var(--red);
}
.paletteListCard .paletteItem.selected b {
  color: var(--red);
}
.palettePreview {
  width: 52px;
  height: 40px;
  flex: none;
  border-radius: 9px;
  border: 1px solid var(--line);
  box-shadow: inset 0 0 0 1px #10172014;
}
.paletteListCard .paletteItem b {
  display: block;
  font-size: 15px;
}
.paletteListCard .paletteItem small {
  display: block;
  font-size: 13px;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.errorNotice {
  background: #fdecee;
  color: var(--red);
}

@media (max-width: 960px) {
  .sideGrid {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }
}
@media (max-width: 600px) {
  .sideGrid {
    grid-template-columns: 1fr;
  }
  .selectedHead .colorActions {
    width: 100%;
    margin-left: 0;
  }
  .selectedHead .colorActions > * {
    flex: 1;
  }
  .colorRow {
    align-items: flex-start;
  }
  .colorTools {
    width: 100%;
    justify-content: flex-start;
    margin-left: 0;
  }
  .colorTools .icon {
    width: 48px;
    min-height: 48px;
  }
  .colorTools .text {
    min-height: 48px;
  }
}
@media (max-width: 359px) {
  .colorSwatch {
    width: 48px;
    height: 38px;
    font-size: 14px;
  }
}
</style>
