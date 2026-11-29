<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import AppButton from '@/components/ui/AppButton.vue'
import AppCard from '@/components/ui/AppCard.vue'
import QrCode from '@/components/QrCode.vue'
import { useEventContext } from '@/composables/eventContext'
import { errorMessage, formatDate, formatDateTime, formatNumber } from '@/lib/format'
import * as eventsService from '@/services/events'
import * as palettesService from '@/services/palettes'
import * as standsService from '@/services/stands'
import * as stuntsService from '@/services/stunts'
import * as membersService from '@/services/eventMembers'
import PirivoiceUserSearchInput from '@/components/PirivoiceUserSearchInput.vue'
import { useAuthStore } from '@/stores/auth'
import type { PaletteOut, StandOut, StuntOut, PirivoiceUserSearchItem } from '@/types/domain'
import type { EventMember } from '@/services/eventMembers'

const authStore = useAuthStore()
const router = useRouter()
const ctx = useEventContext()
const event = ctx?.event

const loading = ref(true)
const error = ref('')
const actionError = ref('')
const actionMessage = ref('')

const stands = ref<StandOut[]>([])
const palettes = ref<PaletteOut[]>([])
const stunts = ref<StuntOut[]>([])

const members = ref<EventMember[]>([])
const memberRole = ref<'designer' | 'staff'>('staff')

const canManageEvent = computed(() => authStore.hasPermission('MANAGE_EVENTS'))
const canPublish = computed(() => authStore.hasPermission('PUBLISH_STUNTS'))
const canStands = computed(() => authStore.hasPermission('MANAGE_STANDS'))
const canPalettes = computed(() => authStore.hasPermission('MANAGE_PALETTES'))
const canStunts = computed(() => authStore.hasPermission('MANAGE_STUNTS'))

// ── ลิงก์ผู้ชม + QR ────────────────────────────────────────────────
const viewerUrl = computed(() => {
  const ev = event?.value
  return ev ? `${window.location.origin}/e/${ev.slug}` : ''
})
const copied = ref(false)

async function copyViewerUrl(): Promise<void> {
  try {
    await navigator.clipboard.writeText(viewerUrl.value)
    copied.value = true
    window.setTimeout(() => (copied.value = false), 2000)
  } catch {
    /* clipboard ต้องการ secure context — ปล่อยให้ copy เองจาก code block */
  }
}

function openViewer(): void {
  if (viewerUrl.value) window.open(viewerUrl.value, '_blank')
}

const stats = computed(() => {
  const seats = stands.value.reduce((sum, s) => sum + s.rows * s.cols - s.blocked_seats.length, 0)
  const colors = palettes.value.reduce((sum, p) => sum + p.colors.length, 0)
  return {
    seats,
    colors,
    stands: stands.value.length,
    stunts: stunts.value.length,
    colorSets: palettes.value.length,
    publishedStunts: stunts.value.filter((s) => s.status === 'published').length,
  }
})

// ── ขั้นตอนเตรียมงาน (stepper) ────────────────────────────────────
const steps = computed(() => [
  {
    name: 'event-stands',
    title: 'ตั้งค่าแสตน',
    done: stats.value.stands > 0,
    can: canStands.value,
    desc:
      stats.value.stands > 0
        ? `${stats.value.stands} แสตน · ${stats.value.seats} ที่นั่ง`
        : 'ยังไม่มีแสตน — กดเพื่อตั้งค่า',
  },
  {
    name: 'event-palettes',
    title: 'สร้างชุดสี',
    done: stats.value.colorSets > 0,
    can: canPalettes.value,
    desc:
      stats.value.colorSets > 0
        ? `${stats.value.colorSets} ชุด · ${stats.value.colors} สี`
        : 'ยังไม่มีชุดสี — กดเพื่อตั้งค่า',
  },
  {
    name: 'event-stunts',
    title: 'สร้างฉาก',
    done: stats.value.stunts > 0,
    can: canStunts.value,
    desc: stats.value.stunts > 0 ? `${stats.value.stunts} ฉาก` : 'ยังไม่มีฉาก — สร้างหรือแปลงรูป',
  },
])

const doneCount = computed(() => steps.value.filter((s) => s.done).length)

async function load() {
  if (!event?.value) return
  loading.value = true
  error.value = ''
  const id = event.value.id
  try {
    const [s, p, st] = await Promise.all([
      standsService.listStands(id),
      palettesService.listPalettes(id),
      stuntsService.listStunts(id),
    ])
    stands.value = s
    palettes.value = p
    stunts.value = st
  } catch (e) {
    error.value = errorMessage(e)
  } finally {
    loading.value = false
  }
}

async function loadMembers() {
  if (!event?.value || !canManageEvent.value) return
  try {
    members.value = await membersService.listMembers(event.value.id)
  } catch {
    members.value = []
  }
}

async function addMember(user: PirivoiceUserSearchItem): Promise<void> {
  if (!event?.value) return
  try {
    await membersService.addMember(event.value.id, user.pirivoice_user_id, memberRole.value)
    await loadMembers()
    actionMessage.value = 'เพิ่มทีมงานแล้ว'
  } catch (e) {
    actionError.value = errorMessage(e)
  }
}

async function removeMember(userId: number): Promise<void> {
  if (!event?.value) return
  try {
    await membersService.removeMember(event.value.id, userId)
    await loadMembers()
  } catch (e) {
    actionError.value = errorMessage(e)
  }
}

onMounted(() => {
  void load()
  void loadMembers()
})

// ── เผยแพร่ ───────────────────────────────────────────────────────
const publishing = ref(false)

async function publish() {
  if (!event?.value) return
  const ok = window.confirm(
    `เผยแพร่ทุกฉาก (${stats.value.stunts} ฉาก) ให้ผู้ชมเห็น และเริ่ม live ที่ฉากแรก?\n` +
      'ผู้ชมจะเห็นเวอร์ชันนี้ทันที',
  )
  if (!ok) return
  publishing.value = true
  actionError.value = ''
  actionMessage.value = ''
  try {
    await eventsService.publishEvent(event.value.id)
    await ctx?.reload()
    await load()
    actionMessage.value = 'เผยแพร่แล้ว — ลิงก์ผู้ชมพร้อมใช้งาน'
  } catch (e) {
    actionError.value = errorMessage(e)
  } finally {
    publishing.value = false
  }
}

function go(name: string) {
  if (!event?.value) return
  router.push({ name, params: { eventId: event.value.id } })
}
</script>

<template>
  <div v-if="event" class="space-y-5">
    <p v-if="error" class="rounded-control border border-danger/30 bg-danger-soft px-3 py-2 text-caption text-danger">
      {{ error }}
    </p>
    <p
      v-if="actionError"
      class="rounded-control border border-danger/30 bg-danger-soft px-3 py-2 text-caption text-danger"
    >
      {{ actionError }}
    </p>
    <p
      v-if="actionMessage"
      class="rounded-control border border-ok-line bg-ok-soft px-3 py-2 text-caption text-ok-strong"
    >
      {{ actionMessage }}
    </p>

    <!-- สถานะเผยแพร่ (เด่นที่สุด) -->
    <AppCard :padded="true">
      <div class="flex flex-wrap items-center gap-3">
        <div class="min-w-0 flex-1">
          <div class="text-sm font-semibold">
            <span v-if="event.published_version > 0" class="text-ok-strong">
              เผยแพร่แล้ว v.{{ event.published_version }}
            </span>
            <span v-else>สถานะเผยแพร่: ยังไม่เผยแพร่</span>
          </div>
          <div class="mt-0.5 text-caption text-ink-2">อัปเดตล่าสุด {{ formatDateTime(event.updated_at) }}</div>
        </div>
        <AppButton
          v-if="canPublish"
          :loading="publishing"
          :disabled="stats.stunts === 0"
          @click="publish"
        >
          <template #icon><i class="bi bi-send" aria-hidden="true" /></template>
          เผยแพร่ทุกฉาก
        </AppButton>
      </div>
    </AppCard>

    <!-- สถิติ (2×2 compact) -->
    <div class="grid grid-cols-2 gap-3">
      <AppCard class="!p-4">
        <div class="text-xl font-bold tabular-nums">{{ formatNumber(stats.stunts) }}</div>
        <div class="mt-0.5 text-caption text-ink-2">ฉาก · เผยแพร่แล้ว {{ stats.publishedStunts }}</div>
      </AppCard>
      <AppCard class="!p-4">
        <div class="text-xl font-bold tabular-nums">{{ formatNumber(stats.colorSets) }}</div>
        <div class="mt-0.5 text-caption text-ink-2">ชุดสี · {{ stats.colors }} สีรวม</div>
      </AppCard>
      <AppCard class="!p-4">
        <div class="text-xl font-bold tabular-nums">{{ formatNumber(stats.seats) }}</div>
        <div class="mt-0.5 text-caption text-ink-2">ที่นั่ง · {{ stats.stands }} แสตน</div>
      </AppCard>
      <AppCard class="!p-4">
        <div class="truncate text-lg font-bold">{{ formatDate(event.event_date) }}</div>
        <div class="mt-0.5 text-caption text-ink-2">วันจัดงาน</div>
      </AppCard>
    </div>

    <!-- ขั้นตอนเตรียมงาน (stepper) -->
    <AppCard :padded="true">
      <h3 class="mb-3 font-display text-title-m font-bold">
        ขั้นตอนเตรียมงาน
        <span class="ml-1 text-caption font-normal text-ink-2">({{ doneCount }}/3 เสร็จแล้ว)</span>
      </h3>
      <div class="space-y-2">
        <template v-for="(step, i) in steps" :key="step.name">
          <button
            v-if="step.can"
            type="button"
            class="flex w-full items-center gap-3 rounded-control border border-line p-3 text-left transition-colors hover:border-brand/40"
            @click="go(step.name)"
          >
            <span
              class="grid h-7 w-7 shrink-0 place-items-center rounded-full text-sm font-bold"
              :class="step.done ? 'bg-ok-tint text-ok-strong' : 'bg-canvas text-ink-2'"
            >
              <i v-if="step.done" class="bi bi-check-lg" aria-hidden="true" />
              <template v-else>{{ i + 1 }}</template>
            </span>
            <span class="min-w-0 flex-1">
              <span class="block text-sm font-semibold">{{ step.title }}</span>
              <span class="block truncate text-caption text-ink-2">{{ step.desc }}</span>
            </span>
            <i class="bi bi-chevron-right shrink-0 text-ink-3" aria-hidden="true" />
          </button>
          <div v-else class="flex items-center gap-3 rounded-control border border-line p-3 opacity-60">
            <span
              class="grid h-7 w-7 shrink-0 place-items-center rounded-full text-sm font-bold"
              :class="step.done ? 'bg-ok-tint text-ok-strong' : 'bg-canvas text-ink-2'"
            >
              <i v-if="step.done" class="bi bi-check-lg" aria-hidden="true" />
              <template v-else>{{ i + 1 }}</template>
            </span>
            <span class="min-w-0 flex-1">
              <span class="block text-sm font-semibold">{{ step.title }}</span>
              <span class="block truncate text-caption text-ink-2">{{ step.desc }}</span>
            </span>
            <i class="bi bi-lock shrink-0 text-ink-3" aria-hidden="true" />
          </div>
        </template>
      </div>
    </AppCard>

    <!-- ลิงก์ผู้ชม -->
    <AppCard v-if="event.public_access_enabled && event.published_version > 0" :padded="true">
      <h3 class="mb-1 font-display text-title-m font-bold">ลิงก์แจกผู้ชม</h3>
      <p class="mb-3 text-caption text-ink-2">นักเรียนเปิดลิงก์นี้บนมือถือเพื่อดูโพยของตัวเอง</p>
      <div class="flex flex-wrap items-center gap-4">
        <QrCode :value="viewerUrl" :size="160" />
        <div class="min-w-0 flex-1">
          <code class="block truncate rounded-control bg-canvas px-3 py-2 text-sm">{{ viewerUrl }}</code>
          <div class="mt-2 flex gap-2">
            <AppButton size="sm" variant="secondary" @click="copyViewerUrl">
              <template #icon><i class="bi bi-clipboard" aria-hidden="true" /></template>
              คัดลอกลิงก์
            </AppButton>
            <AppButton size="sm" variant="text" @click="openViewer">
              <template #icon><i class="bi bi-box-arrow-up-right" aria-hidden="true" /></template>
              เปิด
            </AppButton>
          </div>
          <p v-if="copied" class="mt-2 text-caption text-ok-strong">คัดลอกแล้ว</p>
        </div>
      </div>
    </AppCard>

    <!-- ทีมงานประจำงาน (admin) -->
    <AppCard v-if="canManageEvent" :padded="true">
      <h3 class="mb-1 font-display text-title-m font-bold">ทีมงานประจำงาน</h3>
      <p class="mb-3 text-caption text-ink-2">ค้นชื่อครู/สภา/เจ้าหน้าที่จาก PIRIvoice แล้วตั้ง role (designer / staff)</p>

      <div class="mb-3 flex gap-2">
        <select v-model="memberRole" class="field !w-40">
          <option value="designer">ดีไซเนอร์</option>
          <option value="staff">เจ้าหน้าที่</option>
        </select>
        <div class="min-w-0 flex-1">
          <PirivoiceUserSearchInput scope="all" @select="addMember" />
        </div>
      </div>

      <ul v-if="members.length" class="divide-y divide-line">
        <li v-for="m in members" :key="m.id" class="flex items-center justify-between py-2">
          <div class="min-w-0">
            <div class="text-sm font-medium text-ink-1">{{ m.display_name || m.username }}</div>
            <div class="text-caption text-ink-3">@{{ m.username }} · {{ m.member_role }}</div>
          </div>
          <AppButton variant="danger" size="sm" @click="removeMember(m.id)">ถอด</AppButton>
        </li>
      </ul>
      <p v-else class="text-caption text-ink-3">ยังไม่มีทีมงาน</p>
    </AppCard>

    <p v-if="loading" class="text-caption text-ink-3">กำลังโหลดข้อมูลงาน…</p>
  </div>
</template>
