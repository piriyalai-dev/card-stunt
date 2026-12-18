<script setup lang="ts">
import { computed, onMounted, reactive, ref } from 'vue'
import AppButton from '@/components/ui/AppButton.vue'
import AppCard from '@/components/ui/AppCard.vue'
import PageHeader from '@/components/ui/PageHeader.vue'
import { useEventContext } from '@/composables/eventContext'
import { EVENT_STATUS } from '@/constants/status'
import { errorMessage, toDateInputValue } from '@/lib/format'
import * as eventsService from '@/services/events'
import * as fieldService from '@/services/field'
import * as palettesService from '@/services/palettes'
import * as standsService from '@/services/stands'
import { listUsers } from '@/services/users'
import type {
  EventStatus, FieldGrant, FieldRunState, PaletteOut, StandOut, UserOut,
} from '@/types/domain'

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

// ── โหมดสนามนำร่อง (Pilot): enroll + grants + run lifecycle ──
const pilotState = ref<'legacy' | 'unknown' | 'open' | 'closed' | 'loading'>('loading')
const pilotBusy = ref(false)
const pilotError = ref('')
const pilotMessage = ref('')
const pilotGrants = ref<FieldGrant[]>([])
const pilotRun = ref<FieldRunState | null>(null)
const pilotUsers = ref<UserOut[]>([])
const pilotStands = ref<StandOut[]>([])
const grantForm = reactive({
  user_id: null as number | null,
  scope: 'conductor',
  zoneKey: '',
})
const runCollect = ref(true)
const runHelp = ref(true)

const GRANT_SCOPES = [
  { value: 'conductor', label: 'ผู้คุมรอบ (conductor)' },
  { value: 'help.manage', label: 'จัดการเรื่องช่วยเหลือ (help.manage)' },
  { value: 'ready.manage', label: 'บันทึกความพร้อมกระดาษ (ready.manage)' },
  { value: 'field.read', label: 'อ่านข้อมูลสนาม (field.read)' },
  { value: 'roster.read', label: 'อ่านรายชื่อ (roster.read)' },
  { value: 'roster.manage', label: 'แก้รายชื่อ (roster.manage)' },
  { value: 'seat.read', label: 'อ่านโพย (seat.read)' },
  { value: 'draft.read', label: 'ดูร่าง (draft.read)' },
  { value: 'publish', label: 'เผยแพร่ (publish)' },
  { value: 'attendance.read', label: 'อ่านรอบเช็กชื่อ (attendance.read)' },
]

const zoneOptions = computed(() => {
  const out: Array<{ key: string; label: string; stand_id: number; zone_name: string }> = []
  for (const stand of pilotStands.value) {
    for (const zone of stand.zones ?? []) {
      out.push({
        key: `${stand.id}|${zone.name}`,
        label: `${stand.name} · ${zone.name}`,
        stand_id: stand.id,
        zone_name: zone.name,
      })
    }
  }
  return out
})

async function loadPilot(): Promise<void> {
  if (!event?.value) return
  const id = event.value.id
  pilotError.value = ''
  try {
    const status = await eventsService.getFieldStatus(id)
    pilotState.value = status.field_state
    if (status.field_state !== 'legacy') {
      try {
        pilotRun.value = await fieldService.fetchFieldRunState(id)
        runCollect.value = pilotRun.value?.collect ?? true
        runHelp.value = pilotRun.value?.help_enabled ?? true
      } catch {
        pilotRun.value = null
      }
      try {
        pilotGrants.value = await fieldService.listFieldGrants(id)
      } catch {
        pilotGrants.value = []
      }
    } else {
      pilotRun.value = null
      pilotGrants.value = []
    }
  } catch (e) {
    pilotError.value = errorMessage(e)
  }
  try {
    pilotUsers.value = await listUsers()
  } catch {
    pilotUsers.value = []
  }
  try {
    pilotStands.value = await standsService.listStands(id)
  } catch {
    pilotStands.value = []
  }
}

async function enrollPilot(): Promise<void> {
  if (!event?.value || pilotBusy.value) return
  pilotBusy.value = true
  pilotError.value = ''
  pilotMessage.value = ''
  try {
    await fieldService.enrollFieldEvent(event.value.id)
    pilotMessage.value = 'เปิดใช้งานโหมดสนามแล้ว — ติดตั้งสิทธิ์ผู้คุมก่อนเริ่มรอบ'
    await loadPilot()
  } catch (e) {
    pilotError.value = errorMessage(e)
  } finally {
    pilotBusy.value = false
  }
}

async function startPilotRun(): Promise<void> {
  if (!event?.value || pilotBusy.value) return
  const rs = pilotRun.value
  if (!rs || !rs.release_id) {
    pilotError.value = 'ยังไม่มีฉบับที่เผยแพร่สำหรับรอบสนาม — เผยแพร่ฉบับก่อน'
    return
  }
  pilotBusy.value = true
  pilotError.value = ''
  try {
    await fieldService.startFieldRun(event.value.id, {
      request_id: fieldService.newRequestId(),
      expected_revision: rs.revision,
      release_id: rs.release_id,
      queue_revision: rs.queue_revision,
      collect: runCollect.value,
      help: runHelp.value,
    })
    pilotMessage.value = 'เปิดรอบสนามแล้ว'
    await loadPilot()
  } catch (e) {
    pilotError.value = errorMessage(e)
    await loadPilot()
  } finally {
    pilotBusy.value = false
  }
}

async function endPilotRun(): Promise<void> {
  const ev = event?.value
  const rs = pilotRun.value
  if (!ev || pilotBusy.value || !rs?.run_id || !rs.release_id) return
  pilotBusy.value = true
  pilotError.value = ''
  try {
    await fieldService.endFieldRun(ev.id, rs.run_id, {
      request_id: fieldService.newRequestId(),
      expected_revision: rs.revision,
      release_id: rs.release_id,
      queue_revision: rs.queue_revision,
      action: 'end',
    })
    pilotMessage.value = 'จบรอบสนามแล้ว'
    await loadPilot()
  } catch (e) {
    pilotError.value = errorMessage(e)
    await loadPilot()
  } finally {
    pilotBusy.value = false
  }
}

async function configurePilotRun(): Promise<void> {
  const ev = event?.value
  const rs = pilotRun.value
  if (!ev || pilotBusy.value || !rs?.run_id || !rs.release_id) return
  pilotBusy.value = true
  pilotError.value = ''
  try {
    await fieldService.configureFieldRun(ev.id, rs.run_id, {
      request_id: fieldService.newRequestId(),
      expected_revision: rs.revision,
      release_id: rs.release_id,
      queue_revision: rs.queue_revision,
      action: 'configure',
      collect: runCollect.value,
      help: runHelp.value,
    })
    pilotMessage.value = 'บันทึกการตั้งค่ารอบแล้ว'
    await loadPilot()
  } catch (e) {
    pilotError.value = errorMessage(e)
    await loadPilot()
  } finally {
    pilotBusy.value = false
  }
}

async function addPilotGrant(): Promise<void> {
  if (!event?.value || pilotBusy.value || grantForm.user_id === null) return
  pilotBusy.value = true
  pilotError.value = ''
  pilotMessage.value = ''
  try {
    const zone = zoneOptions.value.find((z) => z.key === grantForm.zoneKey)
    await fieldService.createFieldGrant(event.value.id, {
      user_id: grantForm.user_id,
      scope: grantForm.scope,
      ...(zone ? { stand_id: zone.stand_id, zone_name: zone.zone_name } : {}),
    })
    pilotMessage.value = 'เพิ่มสิทธิ์แล้ว'
    grantForm.zoneKey = ''
    await loadPilot()
  } catch (e) {
    pilotError.value = errorMessage(e)
  } finally {
    pilotBusy.value = false
  }
}

async function revokePilotGrant(grant: FieldGrant): Promise<void> {
  if (!event?.value || pilotBusy.value) return
  pilotBusy.value = true
  pilotError.value = ''
  try {
    await fieldService.revokeFieldGrant(event.value.id, grant.id)
    pilotMessage.value = 'ถอนสิทธิ์แล้ว'
    await loadPilot()
  } catch (e) {
    pilotError.value = errorMessage(e)
  } finally {
    pilotBusy.value = false
  }
}

onMounted(() => {
  syncSettings()
  void loadPalettes()
  void loadPilot()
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
          <label class="flex items-center justify-between gap-3 border-b border-line pb-3 sm:col-span-2">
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
          ลายน้ำ · ล็อกการเข้าดู · ช่วงเวลาเปิดดู
        </p>
        <div class="divide-y divide-line">
          <label class="flex items-center justify-between gap-3 py-3 first:pt-0">
            <span>
              <span class="block text-sm font-medium">ลายน้ำไดนามิก</span>
              <span class="block text-caption text-ink-3">รหัสที่นั่ง · ชื่อ · เวลา บนหน้าจอผู้ชม</span>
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

          <label class="flex items-center justify-between gap-3 rounded-control bg-danger-soft/60 px-3 py-3">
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

          <div class="grid gap-3 pt-3 sm:grid-cols-2">
            <div>
              <label class="mb-1 block text-caption font-semibold text-ink-2" for="set-access-start">เปิดให้เข้าดูตั้งแต่</label>
              <input id="set-access-start" v-model="settings.viewer_access_start" type="datetime-local" class="field" />
            </div>
            <div>
              <label class="mb-1 block text-caption font-semibold text-ink-2" for="set-access-end">จนถึง</label>
              <input id="set-access-end" v-model="settings.viewer_access_end" type="datetime-local" class="field" />
            </div>
          </div>
          <p class="pt-2 text-caption text-ink-3">เว้นว่าง = ไม่จำกัดเวลา · นอกช่วงเวลา ผู้ชมจะเห็นข้อความแจ้งแทนโพย</p>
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

    <!-- โหมดสนามนำร่อง (Pilot) -->
    <AppCard :padded="true" class="mt-4">
      <div class="flex flex-wrap items-center justify-between gap-2">
        <h3 class="font-display text-title-m font-bold">โหมดสนามนำร่อง (Pilot)</h3>
        <span
          class="rounded-full px-2.5 py-1 text-caption font-semibold"
          :class="
            pilotState === 'open'
              ? 'bg-ok-tint text-ok-strong'
              : pilotState === 'closed'
                ? 'bg-canvas text-ink-2'
                : 'bg-canvas text-ink-2'
          "
        >
          {{
            pilotState === 'legacy'
              ? 'งานเดิม (legacy)'
              : pilotState === 'open'
                ? 'รอบเปิด'
                : pilotState === 'closed'
                  ? 'ปิดรอบ'
                  : pilotState === 'unknown'
                    ? 'ไม่ทราบสถานะ'
                    : 'กำลังตรวจ…'
          }}
        </span>
      </div>
      <p class="mt-1 text-caption text-ink-2">
        งานเดิมใช้คุมคิวแบบเก่า · เปิดโหมดสนามเพื่อใช้รอบสนาม สิทธิ์แยก และหน้าทีมสนาม
      </p>
      <p v-if="pilotError" class="mt-2 rounded-control bg-danger-soft px-3 py-2 text-caption text-danger">
        {{ pilotError }}
      </p>
      <p v-if="pilotMessage" class="mt-2 rounded-control bg-ok-soft px-3 py-2 text-caption text-ok-strong">
        {{ pilotMessage }}
      </p>

      <div v-if="pilotState === 'legacy'" class="mt-3">
        <AppButton :loading="pilotBusy" :disabled="pilotBusy" @click="enrollPilot">
          เปิดใช้งานโหมดสนาม
        </AppButton>
      </div>

      <template v-else-if="pilotState === 'closed' || pilotState === 'open'">
        <div class="mt-3 space-y-2 border-t border-line pt-3">
          <div class="flex flex-wrap items-center gap-4">
            <label class="inline-flex min-h-[48px] items-center gap-2 text-sm">
              <input v-model="runCollect" type="checkbox" /> รับยืนยันความพร้อม
            </label>
            <label class="inline-flex min-h-[48px] items-center gap-2 text-sm">
              <input v-model="runHelp" type="checkbox" /> เปิดรับเรื่องช่วยเหลือ
            </label>
          </div>
          <div class="flex flex-wrap gap-2">
            <AppButton v-if="pilotState === 'closed'" :disabled="pilotBusy || !pilotRun?.release_id" @click="startPilotRun">
              เปิดรอบสนาม
            </AppButton>
            <template v-else>
              <AppButton :disabled="pilotBusy" @click="configurePilotRun">บันทึก flags กลางรอบ</AppButton>
              <AppButton variant="danger" :disabled="pilotBusy" @click="endPilotRun">จบรอบสนาม</AppButton>
            </template>
          </div>
          <p v-if="pilotState === 'closed' && !pilotRun?.release_id" class="text-caption text-warn">
            ยังไม่มีฉบับเผยแพร่สำหรับรอบสนาม — เผยแพร่ฉบับจากหน้าภาพรวมก่อน
          </p>
          <p v-if="!pilotRun" class="text-caption text-ink-3">
            ผู้คุมต้องมีสิทธิ์ conductor ก่อนจึงจะเริ่มรอบได้
          </p>
        </div>

        <div class="mt-3 space-y-2 border-t border-line pt-3">
          <h4 class="text-sm font-semibold text-ink-1">สิทธิ์สนาม (field grants)</h4>
          <div class="grid gap-2 sm:grid-cols-2">
            <select v-model.number="grantForm.user_id" class="field">
              <option :value="null" disabled>เลือกผู้ใช้</option>
              <option v-for="u in pilotUsers" :key="u.id" :value="u.id">
                {{ u.display_name || u.username }}
              </option>
            </select>
            <select v-model="grantForm.scope" class="field">
              <option v-for="s in GRANT_SCOPES" :key="s.value" :value="s.value">{{ s.label }}</option>
            </select>
            <select v-if="zoneOptions.length" v-model="grantForm.zoneKey" class="field">
              <option value="">ทั้งงาน</option>
              <option v-for="z in zoneOptions" :key="z.key" :value="z.key">{{ z.label }}</option>
            </select>
            <AppButton :disabled="pilotBusy || grantForm.user_id === null" @click="addPilotGrant">
              เพิ่มสิทธิ์
            </AppButton>
          </div>
          <ul v-if="pilotGrants.length" class="divide-y divide-line rounded-control border border-line">
            <li v-for="g in pilotGrants" :key="g.id" class="flex items-center justify-between gap-2 px-3 py-2 text-sm">
              <span class="min-w-0">
                <span class="font-semibold">{{ g.display_name || g.username || `#${g.user_id}` }}</span>
                · {{ g.scope }}
                <span v-if="g.zone_name">· {{ g.stand_name }} / {{ g.zone_name }}</span>
              </span>
              <AppButton size="sm" variant="danger" :disabled="pilotBusy" @click="revokePilotGrant(g)">ถอน</AppButton>
            </li>
          </ul>
          <p v-else class="text-caption text-ink-3">ยังไม่มีสิทธิ์สนาม</p>
        </div>
      </template>
    </AppCard>
  </div>
</template>
