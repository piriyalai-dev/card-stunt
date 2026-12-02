<script setup lang="ts">
import { onMounted, reactive, ref } from 'vue'
import AppButton from '@/components/ui/AppButton.vue'
import AppCard from '@/components/ui/AppCard.vue'
import PageHeader from '@/components/ui/PageHeader.vue'
import { useEventContext } from '@/composables/eventContext'
import { EVENT_STATUS } from '@/constants/status'
import { errorMessage, toDateInputValue } from '@/lib/format'
import * as eventsService from '@/services/events'
import * as palettesService from '@/services/palettes'
import type { EventStatus, PaletteOut } from '@/types/domain'

/**
 * ⚙ ตั้งค่างาน — หน้าย่อยแยกจากภาพรวม (route `event-settings`)
 * กลุ่ม 1 ข้อมูลทั่วไป · กลุ่ม 2 การแสดงผลและสี · ปุ่มบันทึก + สถานะ dirty
 */
const ctx = useEventContext()
const event = ctx?.event

const palettes = ref<PaletteOut[]>([])
const saving = ref(false)
const settingsError = ref('')
const saved = ref(false)

const settings = reactive({
  name: '',
  description: '',
  event_date: '',
  status: 'draft' as EventStatus,
  public_access_enabled: false,
  watermark_enabled: true,
  viewer_locked: false,
  viewer_access_start: '',
  viewer_access_end: '',
  showcase_enabled: false,
  palette_a_id: null as number | null,
  palette_b_id: null as number | null,
})

/** ISO → ค่า `datetime-local` ตามเขตเวลาของเครื่อง (ค่าว่าง = ไม่จำกัด) */
function toLocalDateTime(iso: string | null): string {
  if (!iso) return ''
  const d = new Date(iso)
  if (Number.isNaN(d.getTime())) return ''
  const pad = (n: number) => String(n).padStart(2, '0')
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}T${pad(d.getHours())}:${pad(d.getMinutes())}`
}

const statusOptions = (Object.keys(EVENT_STATUS) as EventStatus[]).map((key) => ({
  key,
  ...EVENT_STATUS[key],
}))

function syncSettings() {
  if (!event?.value) return
  settings.name = event.value.name
  settings.description = event.value.description ?? ''
  settings.event_date = toDateInputValue(event.value.event_date)
  settings.status = event.value.status
  settings.public_access_enabled = event.value.public_access_enabled
  settings.watermark_enabled = event.value.watermark_enabled
  settings.viewer_locked = event.value.viewer_locked
  settings.viewer_access_start = toLocalDateTime(event.value.viewer_access_start)
  settings.viewer_access_end = toLocalDateTime(event.value.viewer_access_end)
  settings.showcase_enabled = event.value.showcase_enabled
  settings.palette_a_id = event.value.palette_a_id
  settings.palette_b_id = event.value.palette_b_id
}

async function loadPalettes() {
  if (!event?.value) return
  try {
    palettes.value = await palettesService.listPalettes(event.value.id)
  } catch {
    palettes.value = []
  }
}

onMounted(() => {
  syncSettings()
  void loadPalettes()
})

async function saveSettings() {
  if (!event?.value) return
  saving.value = true
  settingsError.value = ''
  saved.value = false
  try {
    const hadWindow = !!(event.value.viewer_access_start || event.value.viewer_access_end)
    const hasWindow = !!(settings.viewer_access_start || settings.viewer_access_end)
    await eventsService.updateEvent(event.value.id, {
      name: settings.name.trim(),
      description: settings.description.trim() || undefined,
      event_date: settings.event_date || undefined,
      status: settings.status,
      public_access_enabled: settings.public_access_enabled,
      watermark_enabled: settings.watermark_enabled,
      viewer_locked: settings.viewer_locked,
      showcase_enabled: settings.showcase_enabled,
      viewer_access_start: settings.viewer_access_start
        ? new Date(settings.viewer_access_start).toISOString()
        : null,
      viewer_access_end: settings.viewer_access_end
        ? new Date(settings.viewer_access_end).toISOString()
        : null,
      clear_access_window: hadWindow && !hasWindow,
      palette_a_id: settings.palette_a_id,
      palette_b_id: settings.palette_b_id,
    })
    await ctx?.reload()
    syncSettings()
    saved.value = true
  } catch (e) {
    settingsError.value = errorMessage(e)
  } finally {
    saving.value = false
  }
}
</script>

<template>
  <div v-if="event" class="space-y-4">
    <PageHeader
      title="ตั้งค่างาน"
      :description="event.name"
      eyebrow="การตั้งค่าของงานนี้"
    />

    <form @submit.prevent="saveSettings">
      <AppCard :padded="true">
        <h3 class="mb-3 font-display text-title-m font-bold">ข้อมูลทั่วไป</h3>
        <div class="grid gap-3 sm:grid-cols-2">
          <div class="sm:col-span-2">
            <label class="mb-1 block text-caption font-semibold text-ink-2" for="set-name">ชื่องาน</label>
            <input id="set-name" v-model="settings.name" class="field" required />
          </div>
          <div>
            <label class="mb-1 block text-caption font-semibold text-ink-2" for="set-date">วันที่จัดงาน</label>
            <input id="set-date" v-model="settings.event_date" type="date" class="field" />
          </div>
          <div>
            <label class="mb-1 block text-caption font-semibold text-ink-2" for="set-status">สถานะ</label>
            <select id="set-status" v-model="settings.status" class="field">
              <option v-for="opt in statusOptions" :key="opt.key" :value="opt.key">{{ opt.label }}</option>
            </select>
          </div>
          <div class="sm:col-span-2">
            <label class="mb-1 block text-caption font-semibold text-ink-2" for="set-desc">รายละเอียด</label>
            <textarea id="set-desc" v-model="settings.description" class="field" rows="3" />
          </div>
        </div>
      </AppCard>

      <AppCard :padded="true" class="mt-4">
        <h3 class="mb-3 font-display text-title-m font-bold">การแสดงผลและสี</h3>
        <div class="grid gap-3 sm:grid-cols-2">
          <label class="flex items-center justify-between gap-3 rounded-control border border-line px-3 py-3 sm:col-span-2">
            <span class="text-sm font-medium">เปิดให้ผู้ชมเข้าดู</span>
            <button
              type="button"
              role="switch"
              :aria-checked="settings.public_access_enabled"
              class="relative h-6 w-11 shrink-0 rounded-full transition-colors"
              :class="settings.public_access_enabled ? 'bg-brand' : 'bg-line'"
              @click="settings.public_access_enabled = !settings.public_access_enabled"
            >
              <span
                class="absolute left-0.5 top-0.5 h-5 w-5 rounded-full bg-white shadow transition-transform"
                :class="settings.public_access_enabled ? 'translate-x-5' : ''"
              />
            </button>
          </label>
          <div>
            <label class="mb-1 block text-caption font-semibold text-ink-2" for="set-palette-a">ชุดสี ด้าน A</label>
            <select id="set-palette-a" v-model.number="settings.palette_a_id" class="field">
              <option :value="null">— ไม่ระบุ —</option>
              <option v-for="palette in palettes" :key="palette.id" :value="palette.id">
                {{ palette.name }} ({{ palette.colors.length }} สี)
              </option>
            </select>
          </div>
          <div>
            <label class="mb-1 block text-caption font-semibold text-ink-2" for="set-palette-b">ชุดสี ด้าน B</label>
            <select id="set-palette-b" v-model.number="settings.palette_b_id" class="field">
              <option :value="null">— ไม่ระบุ —</option>
              <option v-for="palette in palettes" :key="palette.id" :value="palette.id">
                {{ palette.name }} ({{ palette.colors.length }} สี)
              </option>
            </select>
          </div>
        </div>
      </AppCard>

      <AppCard :padded="true" class="mt-4">
        <h3 class="mb-1 font-display text-title-m font-bold">ความปลอดภัยของผู้ชม</h3>
        <p class="mb-3 text-caption text-ink-2">
          ลายน้ำ · ล็อกการเข้าดู · ช่วงเวลาเปิดดู · แกลเลอรีหลังจบงาน
        </p>
        <div class="space-y-3">
          <label class="flex items-center justify-between gap-3 rounded-control border border-line px-3 py-3">
            <span>
              <span class="block text-sm font-medium">ลายน้ำไดนามิก</span>
              <span class="block text-caption text-ink-3">รหัสที่นั่ง · ชื่อ · เวลา บนหน้าจอผู้ชมและไฟล์ export</span>
            </span>
            <button
              type="button"
              role="switch"
              aria-label="ลายน้ำไดนามิก"
              :aria-checked="settings.watermark_enabled"
              class="relative h-6 w-11 shrink-0 rounded-full transition-colors"
              :class="settings.watermark_enabled ? 'bg-brand' : 'bg-line'"
              @click="settings.watermark_enabled = !settings.watermark_enabled"
            >
              <span
                class="absolute left-0.5 top-0.5 h-5 w-5 rounded-full bg-white shadow transition-transform"
                :class="settings.watermark_enabled ? 'translate-x-5' : ''"
              />
            </button>
          </label>

          <label class="flex items-center justify-between gap-3 rounded-control border border-danger/40 bg-danger-soft/40 px-3 py-3">
            <span>
              <span class="block text-sm font-semibold text-danger">ล็อกการเข้าดูทันที (kill switch)</span>
              <span class="block text-caption text-ink-3">ปิดผู้ชมทุกคนทันที แม้ยังอยู่ในช่วงเวลา — ใช้เมื่อโค้ดหลุด</span>
            </span>
            <button
              type="button"
              role="switch"
              aria-label="ล็อกการเข้าดูทันที"
              :aria-checked="settings.viewer_locked"
              class="relative h-6 w-11 shrink-0 rounded-full transition-colors"
              :class="settings.viewer_locked ? 'bg-danger' : 'bg-line'"
              @click="settings.viewer_locked = !settings.viewer_locked"
            >
              <span
                class="absolute left-0.5 top-0.5 h-5 w-5 rounded-full bg-white shadow transition-transform"
                :class="settings.viewer_locked ? 'translate-x-5' : ''"
              />
            </button>
          </label>

          <div class="grid gap-3 sm:grid-cols-2">
            <div>
              <label class="mb-1 block text-caption font-semibold text-ink-2" for="set-access-start">เปิดให้เข้าดูตั้งแต่</label>
              <input id="set-access-start" v-model="settings.viewer_access_start" type="datetime-local" class="field" />
            </div>
            <div>
              <label class="mb-1 block text-caption font-semibold text-ink-2" for="set-access-end">จนถึง</label>
              <input id="set-access-end" v-model="settings.viewer_access_end" type="datetime-local" class="field" />
            </div>
          </div>
          <p class="text-caption text-ink-3">เว้นว่าง = ไม่จำกัดเวลา · นอกช่วงเวลา ผู้ชมจะเห็นข้อความแจ้งแทนโพย</p>

          <label class="flex items-center justify-between gap-3 rounded-control border border-line px-3 py-3">
            <span>
              <span class="block text-sm font-medium">แกลเลอรีหลังจบงาน (showcase)</span>
              <span class="block text-caption text-ink-3">เปิดให้ดูแอนิเมชันรวมได้โดยไม่ต้องมีชื่อในรายชื่อ</span>
            </span>
            <button
              type="button"
              role="switch"
              aria-label="แกลเลอรีหลังจบงาน"
              :aria-checked="settings.showcase_enabled"
              class="relative h-6 w-11 shrink-0 rounded-full transition-colors"
              :class="settings.showcase_enabled ? 'bg-brand' : 'bg-line'"
              @click="settings.showcase_enabled = !settings.showcase_enabled"
            >
              <span
                class="absolute left-0.5 top-0.5 h-5 w-5 rounded-full bg-white shadow transition-transform"
                :class="settings.showcase_enabled ? 'translate-x-5' : ''"
              />
            </button>
          </label>
          <RouterLink
            v-if="settings.showcase_enabled"
            :to="`/showcase/${event.slug}`"
            class="inline-flex items-center gap-1 text-caption font-semibold text-brand hover:underline"
          >
            <i class="bi bi-box-arrow-up-right" aria-hidden="true" /> เปิดหน้าแกลเลอรี
          </RouterLink>
        </div>
      </AppCard>

      <p v-if="settingsError" class="mt-3 text-caption text-danger">{{ settingsError }}</p>

      <div class="mt-4 flex items-center gap-3">
        <AppButton type="submit" :loading="saving" :disabled="saving">
          <template #icon><i class="bi bi-check-lg" aria-hidden="true" /></template>
          บันทึกการตั้งค่า
        </AppButton>
        <span v-if="saved" class="text-caption text-ok-strong">✓ บันทึกแล้ว</span>
      </div>
    </form>
  </div>
</template>
