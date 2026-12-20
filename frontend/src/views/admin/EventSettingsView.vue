<script setup lang="ts">
import { computed, onMounted, reactive, ref } from 'vue'
import { RouterLink } from 'vue-router'
import PixelIcon from '@/components/pixel/PixelIcon.vue'
import PixelTitle from '@/components/pixel/PixelTitle.vue'
import { useEventContext } from '@/composables/eventContext'
import { EVENT_NAV_ITEMS, hasEventNavAccess } from '@/constants/nav'
import { EVENT_STATUS } from '@/constants/status'
import { errorMessage, toDateInputValue } from '@/lib/format'
import * as eventsService from '@/services/events'
import * as fieldService from '@/services/field'
import * as palettesService from '@/services/palettes'
import { useAuthStore } from '@/stores/auth'
import type { EventStatus, FieldRunState, PaletteOut } from '@/types/domain'

/**
 * ⚙ ตั้งค่างาน — หน้าย่อยแยกจากภาพรวม (route `event-settings`)
 * ส่วนบน “ตั้งค่ารอบ” เรียงตาม Reference settings() โดยผูกกับ API จริงทั้งหมด:
 * รับยืนยัน · รับเรื่องช่วยเหลือ · ตามคิวสด/ล็อกผู้ชม · ตรวจการเชื่อมต่อ · เริ่ม/จบรอบ
 * ด้านล่างเป็นข้อมูลงาน/การแสดงผล/ความปลอดภัยผู้ชมที่คงฟิลด์และสัญญาเดิมครบ
 */
const ctx = useEventContext()
const event = ctx?.event
const authStore = useAuthStore()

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

// ── รอบสนาม (Field run): เริ่ม/จบรอบ + flags — ใช้สิทธิ์ตาม role ไม่ต้องตั้ง grant ──
const pilotState = ref<'legacy' | 'unknown' | 'open' | 'closed' | 'loading'>('loading')
const pilotBusy = ref(false)
const pilotError = ref('')
const pilotMessage = ref('')
const pilotRun = ref<FieldRunState | null>(null)
const runCollect = ref(true)
const runHelp = ref(true)

const roundStateLabel = computed(() => {
  if (pilotState.value === 'open') return 'รอบเปิด'
  if (pilotState.value === 'closed' || pilotState.value === 'legacy') return 'ปิดรอบ'
  if (pilotState.value === 'unknown') return 'ไม่ทราบสถานะ'
  return 'กำลังตรวจ…'
})

const roundToneClass = computed(() => ({
  yes: pilotState.value === 'open',
  warn: pilotState.value === 'unknown',
}))

const roundStateSubtitle = computed(() => {
  if (pilotState.value === 'loading') return 'กำลังตรวจสถานะรอบ…'
  if (!pilotRun.value) return 'ตรวจสอบสถานะรอบไม่ได้ — ยังสั่งงานรอบไม่ได้'
  if (pilotState.value === 'open') {
    return `รอบเปิด · ${runCollect.value ? 'รับยืนยัน' : 'ปิดรับยืนยัน'}${runHelp.value ? ' · รับเรื่องช่วยเหลือ' : ''}`
  }
  if (pilotState.value === 'closed') return 'พักรอบ — ยังไม่เริ่มรอบสนาม'
  if (pilotState.value === 'legacy') return 'โหมดเดิม — ยังไม่ใช้รอบสนาม'
  return 'ไม่ทราบสถานะรอบ — ตรวจสอบอีกครั้งก่อนสั่งงาน'
})

const runId = computed(() => pilotRun.value?.run_id ?? null)
const runRelease = computed(() => pilotRun.value?.release_id ?? null)
const canManageRound = computed(() => authStore.hasPermission('CONTROL_LIVE'))
const canConfigureRun = computed(
  () => canManageRound.value && pilotState.value === 'open' && !!runId.value && !!runRelease.value && !pilotBusy.value,
)

const configureBlockedReason = computed(() => {
  if (pilotBusy.value) return 'กำลังบันทึกคำสั่งรอบ…'
  if (pilotState.value === 'loading') return 'กำลังตรวจสถานะรอบ…'
  if (!pilotRun.value) return 'ตรวจสอบสถานะรอบไม่ได้ — ยังแก้ไขการรับยืนยันไม่ได้'
  if (pilotState.value !== 'open') return 'พักรอบ — เปิดรอบก่อนจึงแก้ไขการรับยืนยัน'
  if (!runId.value || !runRelease.value) return 'ไม่พบรหัสรอบสำหรับแก้ไข'
  return ''
})

const roundActionBlockedReason = computed(() => {
  if (!canManageRound.value) return 'บัญชีนี้ไม่มีสิทธิ์ควบคุมคิวสด'
  if (pilotBusy.value) return 'กำลังบันทึกคำสั่งรอบ…'
  if (pilotState.value === 'loading') return 'กำลังตรวจสถานะรอบ…'
  if (!pilotRun.value) return 'ตรวจสอบสถานะรอบไม่ได้ — ยังเริ่มหรือจบรอบไม่ได้'
  if (pilotState.value === 'open' && (!runId.value || !runRelease.value)) {
    return 'ไม่พบรหัสรอบสำหรับจบรอบ'
  }
  return ''
})

const roundBlockedReason = computed(
  () => roundActionBlockedReason.value || configureBlockedReason.value,
)

const collectSubtitle = computed(() => {
  if (pilotState.value === 'loading') return 'กำลังตรวจสถานะรอบ…'
  if (!pilotRun.value) return 'ตรวจสอบสถานะรอบไม่ได้'
  if (pilotState.value !== 'open') return 'พักรอบ — เปิดรอบก่อนจึงรับยืนยัน'
  if (pilotBusy.value) return 'กำลังบันทึก…'
  return runCollect.value
    ? 'กำลังรับการยืนยัน — แตะเพื่อปิดรับการยืนยัน (นักเรียนจะยืนยันไม่ได้จนกว่าจะเปิดใหม่)'
    : 'ปิดรับการยืนยัน — แตะเพื่อเปิดรับตั้งแต่คิวถัดไป'
})

const helpSubtitle = computed(() => {
  if (pilotState.value === 'loading') return 'กำลังตรวจสถานะรอบ…'
  if (!pilotRun.value) return 'ตรวจสอบสถานะรอบไม่ได้'
  if (pilotState.value !== 'open') return 'พักรอบ — เปิดรอบก่อนจึงรับเรื่องช่วยเหลือ'
  if (pilotBusy.value) return 'กำลังบันทึก…'
  return runHelp.value
    ? 'กำลังรับเรื่องช่วยเหลือ — แตะเพื่อปิดรับเรื่องช่วยเหลือ'
    : 'ปิดรับเรื่องช่วยเหลือ — แตะเพื่อเปิดรับเรื่องช่วยเหลือ'
})

const viewerLockDirty = computed(
  () => settings.viewer_locked !== (event?.value?.viewer_locked ?? false),
)

const viewerLockSubtitle = computed(() => {
  if (viewerLockDirty.value) return 'ยังไม่บันทึก — กดปุ่มบันทึกด้านล่าง'
  return settings.viewer_locked
    ? 'กำลังบังคับตามคิว · ล็อกหน้าจอผู้ชมอยู่'
    : 'เด็กยังเลือกดูเองได้'
})

const pilotActionSubtitle = computed(() => {
  if (pilotState.value === 'open') return 'คงเรื่องค้างและหยุดส่งคิว'
  if (pilotState.value === 'loading') return 'กำลังตรวจสถานะรอบ…'
  return 'เริ่มนับใหม่จากคิวปัจจุบัน'
})

const canOpenNetwork = computed(() => {
  const item = EVENT_NAV_ITEMS.find((nav) => nav.name === 'event-readiness')
  return !!item && hasEventNavAccess(item, (perm) => authStore.hasPermission(perm))
})

async function loadPilot(keepError = false): Promise<void> {
  if (!event?.value) return
  const id = event.value.id
  if (!keepError) pilotError.value = ''
  try {
    const status = await eventsService.getFieldStatus(id)
    pilotState.value = status.field_state
    try {
      pilotRun.value = await fieldService.fetchFieldRunState(id)
    } catch {
      pilotRun.value = null
    }
    if (pilotRun.value && pilotRun.value.state === 'open') {
      // Closed/legacy states have no run; don't overwrite the defaults for the next start.
      runCollect.value = pilotRun.value.collect
      runHelp.value = pilotRun.value.help_enabled
    }
  } catch (e) {
    pilotState.value = 'unknown'
    pilotRun.value = null
    pilotError.value = errorMessage(e)
  }
}

async function startPilotRun(): Promise<void> {
  if (!event?.value || pilotBusy.value) return
  const rs = pilotRun.value
  if (!rs) {
    pilotError.value = 'ตรวจสถานะรอบไม่ได้ ลองใหม่'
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
    const reason = errorMessage(e)
    await loadPilot(true)
    pilotError.value = reason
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
    const reason = errorMessage(e)
    await loadPilot(true)
    pilotError.value = reason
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
    const reason = errorMessage(e)
    await loadPilot(true)
    pilotError.value = reason
  } finally {
    pilotBusy.value = false
  }
}

function toggleRunCollect(): void {
  if (!canConfigureRun.value) return
  runCollect.value = !runCollect.value
  void configurePilotRun()
}

function toggleRunHelp(): void {
  if (!canConfigureRun.value) return
  runHelp.value = !runHelp.value
  void configurePilotRun()
}

function toggleViewerLockDraft(): void {
  settings.viewer_locked = !settings.viewer_locked
}

function togglePilotRun(): void {
  if (roundActionBlockedReason.value) return
  if (pilotState.value === 'open') void endPilotRun()
  else void startPilotRun()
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
  <div v-if="event" class="pixel-ref settings-page">
    <PixelTitle title="ตั้งค่างาน">
      <template #badge>
        <span class="pill" :class="roundToneClass">{{ roundStateLabel }}</span>
      </template>
      <template #actions>
        <RouterLink
          v-if="canOpenNetwork"
          :to="{ name: 'event-readiness', params: { eventId: event.id } }"
          class="text"
          style="text-decoration: none; min-height: 48px; display: inline-flex; align-items: center"
        >
          <PixelIcon name="wifi" />ตรวจการเชื่อมต่อ
        </RouterLink>
      </template>
    </PixelTitle>

    <p class="settings-event small">{{ event.name }}</p>

    <!-- ตั้งค่ารอบ — Reference settings() rows ผูกกับ field run API จริง -->
    <section id="round-tools" class="card round-tools" aria-labelledby="round-tools-title">
      <div class="cardhead">
        <h2 id="round-tools-title">ตั้งค่ารอบ</h2>
        <small>{{ roundStateSubtitle }}</small>
      </div>
      <p class="note">คำสั่งในแผงนี้มีผลกับทั้งแสตนในงานนี้ · ระหว่างรอบเปิดจะแก้ชุดคิวและเผยแพร่ไม่ได้ แต่ยังส่งคิวสดได้ตามปกติ</p>

      <p v-if="pilotError" class="notice" role="alert" style="background: #fdecee; color: #a51d36">
        {{ pilotError }}
      </p>
      <p v-if="pilotMessage" class="notice good" role="status">{{ pilotMessage }}</p>

      <button
        v-if="canManageRound"
        type="button"
        class="item round-row"
        :disabled="!canConfigureRun"
        @click="toggleRunCollect"
      >
        <PixelIcon name="check" />
        <span class="grow">
          <b>รับการยืนยัน <span class="pill" :class="{ yes: runCollect }">{{ runCollect ? 'เปิด' : 'ปิด' }}</span></b>
          <small>{{ collectSubtitle }}</small>
        </span>
        <span class="chev"><PixelIcon name="right" /></span>
      </button>

      <button
        v-if="canManageRound"
        type="button"
        class="item round-row"
        :disabled="!canConfigureRun"
        @click="toggleRunHelp"
      >
        <PixelIcon name="bell" />
        <span class="grow">
          <b>รับเรื่องช่วยเหลือ <span class="pill" :class="{ yes: runHelp }">{{ runHelp ? 'เปิด' : 'ปิด' }}</span></b>
          <small>{{ helpSubtitle }}</small>
        </span>
        <span class="chev"><PixelIcon name="right" /></span>
      </button>

      <button type="button" class="item round-row" @click="toggleViewerLockDraft">
        <PixelIcon name="live" />
        <span class="grow">
          <b>{{ settings.viewer_locked ? 'ให้เด็กเลือกดูเองได้' : 'บังคับตามคิวสด' }}</b>
          <small>{{ viewerLockSubtitle }}</small>
        </span>
        <span class="chev"><PixelIcon name="right" /></span>
      </button>

      <RouterLink
        v-if="canOpenNetwork"
        :to="{ name: 'event-readiness', params: { eventId: event.id } }"
        class="item round-row"
      >
        <PixelIcon name="wifi" />
        <span class="grow">
          <b>ตรวจการเชื่อมต่อ</b>
          <small>ดูเฉพาะสถานะอุปกรณ์</small>
        </span>
        <span class="chev"><PixelIcon name="right" /></span>
      </RouterLink>

      <button
        v-if="canManageRound"
        type="button"
        class="item round-row"
        :disabled="!!roundActionBlockedReason"
        @click="togglePilotRun"
      >
        <PixelIcon name="flag" />
        <span class="grow">
          <b>{{ pilotState === 'open' ? 'จบรอบสนาม' : 'เริ่มรอบสนาม' }}</b>
          <small>{{ pilotActionSubtitle }}</small>
        </span>
        <span class="chev"><PixelIcon name="right" /></span>
      </button>

      <p v-if="roundBlockedReason" class="note round-blocked">{{ roundBlockedReason }}</p>
    </section>

    <form class="settings-form" @submit.prevent="saveSettings">
      <section class="card">
        <h2>ข้อมูลทั่วไป</h2>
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
      </section>

      <section class="card">
        <h2>การแสดงผลและสี</h2>
        <div class="grid gap-3 sm:grid-cols-2">
          <label class="flex items-center justify-between gap-3 border-b border-line pb-3 sm:col-span-2">
            <span class="text-sm font-medium">เปิดให้ผู้ชมเข้าดู</span>
            <button
              type="button"
              role="switch"
              aria-label="เปิดให้ผู้ชมเข้าดู"
              :aria-checked="settings.public_access_enabled"
              class="toggle"
              :class="{ on: settings.public_access_enabled }"
              @click="settings.public_access_enabled = !settings.public_access_enabled"
            >
              <span />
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
      </section>

      <section class="card">
        <h2>ความปลอดภัยของผู้ชม</h2>
        <p class="note">ลายน้ำ · ล็อกการเข้าดู · ช่วงเวลาเปิดดู</p>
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
              class="toggle"
              :class="{ on: settings.watermark_enabled }"
              @click="settings.watermark_enabled = !settings.watermark_enabled"
            >
              <span />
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
              class="toggle danger"
              :class="{ on: settings.viewer_locked }"
              @click="settings.viewer_locked = !settings.viewer_locked"
            >
              <span />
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
      </section>

      <p v-if="settingsError" class="notice" role="alert" style="background: #fdecee; color: #a51d36">
        {{ settingsError }}
      </p>

      <div class="row settings-save">
        <button type="submit" class="primary" :disabled="saving">
          <PixelIcon name="check" />{{ saving ? 'กำลังบันทึก…' : 'บันทึกการตั้งค่า' }}
        </button>
        <span v-if="saved" class="green small">✓ บันทึกแล้ว</span>
      </div>
    </form>
  </div>
</template>

<style scoped>
.settings-page {
  display: grid;
  gap: 14px;
}
.settings-event {
  margin: -6px 0 0;
}
.round-tools .cardhead {
  height: auto;
  flex-wrap: wrap;
  align-items: baseline;
}
.round-tools .cardhead h2 {
  margin-bottom: 0;
}
.round-row {
  min-height: 60px;
}
.round-row:disabled {
  opacity: 0.6;
}
.round-blocked {
  margin-bottom: 2px;
}
.settings-form {
  display: grid;
  gap: 14px;
}
.settings-form h2 {
  margin-bottom: 12px;
}
.settings-page .toggle {
  position: relative;
  width: 48px;
  height: 48px;
  min-width: 48px;
  min-height: 48px;
  padding: 0;
  border: 0;
  border-radius: 999px;
  background: transparent;
  flex: none;
  display: inline-flex;
  align-items: center;
  justify-content: center;
}
.settings-page .toggle::before {
  content: "";
  position: absolute;
  left: 2px;
  top: 12px;
  width: 44px;
  height: 24px;
  border-radius: 999px;
  background: #d8dde4;
}
.settings-page .toggle.on::before {
  background: var(--red);
}
.settings-page .toggle.danger.on::before {
  background: #a51d36;
}
.settings-page .toggle > span {
  position: absolute;
  top: 14px;
  left: 4px;
  width: 20px;
  height: 20px;
  border-radius: 50%;
  background: white;
  box-shadow: 0 1px 2px rgb(0 0 0 / 20%);
  transition: transform 0.15s;
  display: block;
}
.settings-page .toggle.on > span {
  transform: translateX(20px);
}
.settings-save {
  padding-bottom: 12px;
}
.settings-save .primary {
  padding: 8px 16px;
}
@media (max-width: 600px) {
  .round-tools .cardhead small {
    flex-basis: 100%;
  }
}
</style>
