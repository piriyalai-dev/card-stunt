<script setup lang="ts">
import { computed, onBeforeUnmount, ref, watch } from 'vue'
import { RouterLink } from 'vue-router'
import QrCode from '@/components/QrCode.vue'
import PixelIcon from '@/components/pixel/PixelIcon.vue'
import PixelSheet from '@/components/pixel/PixelSheet.vue'
import {
  EVENT_NAV_ITEMS,
  getEventMoreSections,
  hasEventNavAccess,
  resolveEventWorkspaceParent,
  type EventNavItem,
} from '@/constants/nav'
import { roleLabel } from '@/constants/roles'
import { useAuthStore } from '@/stores/auth'

const props = defineProps<{
  modelValue: boolean
  eventId: number
  eventName: string
  publicPath: string | null
  activeRouteName: unknown
}>()

const emit = defineEmits<{
  'update:modelValue': [value: boolean]
  navigate: []
  'open-public': []
  'switch-stand': []
  'go-pirivoice': []
  logout: []
}>()

const authStore = useAuthStore()

const ICONS: Record<string, string> = {
  'event-exports': 'print',
  'event-seat-viewer': 'book',
  'event-settings': 'sliders',
  'event-field-issues': 'flag',
  'event-field': 'people',
  'event-readiness': 'wifi',
  'event-attendance': 'clock',
  'event-stands': 'grid',
  'event-palettes': 'image',
  'event-stunts': 'image',
  'event-roster': 'people',
  'event-live': 'live',
  'event-overview': 'home',
}

const TITLES: Record<string, string> = {
  'event-exports': 'พิมพ์และส่งออก',
  'event-seat-viewer': 'ตรวจโพยรายที่นั่ง',
  'event-readiness': 'การเชื่อมต่อ',
  'event-attendance': 'เช็กชื่อรายรอบ',
  'event-stadium': 'พรีวิว 3D',
  'event-stands': 'ข้อมูลแสตน',
  'event-palettes': 'ชุดสี',
  'event-field-issues': 'เรื่องช่วยเหลือ (Help Desk)',
  'event-field': 'งานช่วยเหลือ (ทีมสนาม)',
}

const DESCRIPTIONS: Record<string, string> = {
  'event-exports': 'ใบโค้ด · รายงาน · ประวัติไฟล์',
  'event-seat-viewer': 'ดูในฐานะสตาฟ',
  'event-readiness': 'ตรวจความพร้อมนักเรียนและสัญญาณสด',
  'event-attendance': 'เช็กชื่อนักเรียนและผลรอบย้อนหลัง',
  'event-stadium': 'จำลองมุมกล้องและคลื่นแสตน',
  'event-stands': 'ขนาดแสตน ช่องปิด และแกนพิกัด',
  'event-palettes': 'สีประจำด้าน A / B และรหัสสี',
  'event-field-issues': 'รับ · โอน · ปิดเรื่องข้ามคิวจากสนาม',
  'event-field': 'ผังแสตน · รับ/โอน/ปิดเรื่องหน้างาน',
}

/** ลำดับตาม Reference: เครื่องมือก่อน แล้วค่อยกิจกรรม */
const TOOL_ORDER = [
  'event-exports',
  'event-seat-viewer',
  'event-readiness',
  'event-attendance',
  'event-stadium',
] as const
const ACTIVITY_ORDER = [
  'event-stands',
  'event-palettes',
  'event-field-issues',
  'event-field',
] as const

const can = (permission: string) => authStore.hasPermission(permission)
const sections = computed(() => getEventMoreSections(can))
const userSummary = computed(() => `${props.eventName} · ${authStore.displayName || '—'} (${roleLabel(authStore.role)})`)
const activeParent = computed(() => resolveEventWorkspaceParent(props.activeRouteName))

const moreItems = computed(() => {
  const map = new Map<string, EventNavItem>()
  for (const section of sections.value) {
    for (const item of section.items) map.set(item.name, item)
  }
  return map
})

function canAccess(name: string): boolean {
  const item = EVENT_NAV_ITEMS.find((nav) => nav.name === name)
  return !!item && hasEventNavAccess(item, can)
}

/**
 * Reference “ตั้งค่ารอบ”:
 * - admin เปิดหน้าตั้งค่าที่ส่วนเครื่องมือรอบ (#round-tools)
 * - staff ที่คุมคิวสดได้ เปิด tools sheet ของหน้าคุมคิวสดผ่าน ?tools=round
 * ถ้าไม่มีสิทธิ์ทั้งสองแบบ จะไม่แสดงรายการนี้
 */
const roundTools = computed<{
  title: string
  description: string
  icon: string
  to: Record<string, unknown>
  active: boolean
} | null>(() => {
  if (moreItems.value.has('event-settings')) {
    return {
      title: 'ตั้งค่ารอบ',
      description: 'การยืนยันและการตามคิว',
      icon: 'sliders',
      to: {
        name: 'event-settings',
        params: { eventId: props.eventId },
        hash: '#round-tools',
      },
      active: activeParent.value === 'event-settings',
    }
  }
  if (canAccess('event-live')) {
    return {
      title: 'ตั้งค่ารอบ',
      description: 'การยืนยันและการตามคิว',
      icon: 'sliders',
      to: {
        name: 'event-live',
        params: { eventId: props.eventId },
        query: { tools: 'round' },
      },
      active: false,
    }
  }
  return null
})

function toolItem(name: string, index: number) {
  const item = moreItems.value.get(name)
  if (!item) return null
  return { item, index }
}

const toolItems = computed(() =>
  TOOL_ORDER.map((name, index) => toolItem(name, index)).filter(
    (entry): entry is { item: EventNavItem; index: number } => entry !== null,
  ),
)

const activityItems = computed(() => {
  const ordered = ACTIVITY_ORDER.map((name) => moreItems.value.get(name)).filter(
    (item): item is EventNavItem => item !== undefined,
  )
  const known = new Set<string>([
    ...TOOL_ORDER,
    ...ACTIVITY_ORDER,
    'event-settings',
    'event-overview',
    'event-live',
    'event-stunts',
    'event-roster',
  ])
  const extra = [...moreItems.value.values()].filter((item) => !known.has(item.name))
  return [...ordered, ...extra]
})

const hasToolCard = computed(() => toolItems.value.length > 0 || roundTools.value !== null)
const canShare = computed(() => !!props.publicPath)
const viewerUrl = computed(() => {
  if (!props.publicPath) return ''
  return `${window.location.origin}${props.publicPath}`
})

const shareOpen = ref(false)
const copied = ref(false)
const qrRef = ref<InstanceType<typeof QrCode> | null>(null)
let copiedTimer: number | null = null

function iconFor(item: EventNavItem): string {
  return ICONS[item.name] ?? 'grid'
}

function titleFor(item: EventNavItem): string {
  return TITLES[item.name] ?? item.mobileLabel
}

function descriptionFor(item: EventNavItem): string {
  return DESCRIPTIONS[item.name] ?? item.description ?? ''
}

function close(): void {
  emit('update:modelValue', false)
}

function handleNavigate(): void {
  emit('navigate')
}

function openShare(): void {
  if (!canShare.value) return
  copied.value = false
  shareOpen.value = true
}

async function copyViewerUrl(): Promise<void> {
  if (!viewerUrl.value) return
  try {
    await navigator.clipboard.writeText(viewerUrl.value)
    copied.value = true
    if (copiedTimer) window.clearTimeout(copiedTimer)
    copiedTimer = window.setTimeout(() => (copied.value = false), 2000)
  } catch {
    /* clipboard ต้องใช้ secure context */
  }
}

function downloadQr(): void {
  void qrRef.value?.download(`qr-${props.eventId}.png`)
}

function openViewer(): void {
  if (viewerUrl.value) window.open(viewerUrl.value, '_blank', 'noopener')
}

function runAction(action: 'open-public' | 'switch-stand' | 'go-pirivoice' | 'logout'): void {
  close()
  if (action === 'open-public') emit('open-public')
  else if (action === 'switch-stand') emit('switch-stand')
  else if (action === 'go-pirivoice') emit('go-pirivoice')
  else emit('logout')
}

watch(
  () => props.modelValue,
  (open) => {
    if (!open) shareOpen.value = false
  },
)

onBeforeUnmount(() => {
  if (copiedTimer) window.clearTimeout(copiedTimer)
})
</script>

<template>
  <PixelSheet
    :model-value="props.modelValue"
    title="เพิ่มเติม"
    :description="userSummary"
    @update:model-value="emit('update:modelValue', $event)"
  >
    <div class="pixel-ref more-sheet">
      <section v-if="hasToolCard" class="card">
        <h2>เอกสารและเครื่องมือ</h2>

        <RouterLink
          v-for="entry in toolItems.slice(0, 2)"
          :key="entry.item.name"
          :to="{ name: entry.item.name, params: { eventId: props.eventId } }"
          class="item"
          :class="{ active: activeParent === entry.item.name }"
          :aria-current="activeParent === entry.item.name ? 'page' : undefined"
          @click="handleNavigate"
        >
          <PixelIcon :name="iconFor(entry.item)" />
          <span class="grow">
            <b>{{ titleFor(entry.item) }}</b>
            <small>{{ descriptionFor(entry.item) }}</small>
          </span>
          <span class="chev"><PixelIcon name="right" /></span>
        </RouterLink>

        <RouterLink
          v-if="roundTools"
          :to="roundTools.to"
          class="item"
          :class="{ active: roundTools.active }"
          :aria-current="roundTools.active ? 'page' : undefined"
          @click="handleNavigate"
        >
          <PixelIcon :name="roundTools.icon" />
          <span class="grow">
            <b>{{ roundTools.title }}</b>
            <small>{{ roundTools.description }}</small>
          </span>
          <span class="chev"><PixelIcon name="right" /></span>
        </RouterLink>

        <RouterLink
          v-for="entry in toolItems.slice(2)"
          :key="entry.item.name"
          :to="{ name: entry.item.name, params: { eventId: props.eventId } }"
          class="item"
          :class="{ active: activeParent === entry.item.name }"
          :aria-current="activeParent === entry.item.name ? 'page' : undefined"
          @click="handleNavigate"
        >
          <PixelIcon :name="iconFor(entry.item)" />
          <span class="grow">
            <b>{{ titleFor(entry.item) }}</b>
            <small>{{ descriptionFor(entry.item) }}</small>
          </span>
          <span class="chev"><PixelIcon name="right" /></span>
        </RouterLink>
      </section>

      <section class="card">
        <h2>กิจกรรม</h2>
        <RouterLink
          v-for="item in activityItems"
          :key="item.name"
          :to="{ name: item.name, params: { eventId: props.eventId } }"
          class="item"
          :class="{ active: activeParent === item.name }"
          :aria-current="activeParent === item.name ? 'page' : undefined"
          @click="handleNavigate"
        >
          <PixelIcon :name="iconFor(item)" />
          <span class="grow">
            <b>{{ titleFor(item) }}</b>
            <small>{{ descriptionFor(item) }}</small>
          </span>
          <span class="chev"><PixelIcon name="right" /></span>
        </RouterLink>

        <button
          type="button"
          class="item"
          :disabled="!canShare"
          aria-haspopup="dialog"
          @click="openShare"
        >
          <PixelIcon name="grid" />
          <span class="grow">
            <b>แชร์ลิงก์นักเรียน</b>
            <small>{{ canShare ? 'เปิดโพยที่นั่งของตัวเอง' : 'ต้องเผยแพร่งานและเปิดผู้ชมก่อนจึงแชร์ได้' }}</small>
          </span>
          <span class="chev"><PixelIcon name="right" /></span>
        </button>
      </section>

      <section class="card">
        <h2>บัญชีและระบบ</h2>
        <RouterLink :to="{ name: 'admin-home' }" class="item" @click="handleNavigate">
          <PixelIcon name="home" />
          <span class="grow"><b>งานทั้งหมด</b><small>กลับหน้าจัดการงานและระบบกลาง</small></span>
          <span class="chev"><PixelIcon name="right" /></span>
        </RouterLink>
        <button
          v-if="canShare"
          type="button"
          class="item"
          @click="runAction('open-public')"
        >
          <PixelIcon name="grid" />
          <span class="grow"><b>เปิดหน้าผู้ชม</b><small>เปิดในบัญชีนี้ · อาจบันทึกการเข้า</small></span>
          <span class="chev"><PixelIcon name="right" /></span>
        </button>
        <button type="button" class="item" @click="runAction('switch-stand')">
          <PixelIcon name="live" />
          <span class="grow"><b>สลับไประบบแสตนเชียร์</b></span>
          <span class="chev"><PixelIcon name="right" /></span>
        </button>
        <button type="button" class="item" @click="runAction('go-pirivoice')">
          <PixelIcon name="left" />
          <span class="grow"><b>กลับ PIRIvoice</b></span>
          <span class="chev"><PixelIcon name="right" /></span>
        </button>
        <button type="button" class="item red" @click="runAction('logout')">
          <PixelIcon name="x" />
          <span class="grow"><b>ออกจากระบบ</b></span>
        </button>
      </section>

      <Teleport to="body">
        <PixelSheet v-model="shareOpen" title="แชร์ลิงก์นักเรียน">
          <div class="pixel-ref share-sheet">
            <p class="note">นักเรียนเปิดลิงก์นี้บนมือถือเพื่อดูโพยของตัวเอง · ต้องมีชื่อในรายชื่อที่นั่งก่อน</p>
            <div class="share-grid">
              <QrCode ref="qrRef" :value="viewerUrl" :size="168" />
              <div class="grow">
                <code class="share-url">{{ viewerUrl }}</code>
                <div class="row mt">
                  <button type="button" @click="copyViewerUrl">คัดลอกลิงก์</button>
                  <button type="button" @click="downloadQr">ดาวน์โหลด QR</button>
                  <button type="button" class="primary" @click="openViewer">เปิดหน้าผู้ชม</button>
                </div>
                <p v-if="copied" class="note green">คัดลอกแล้ว</p>
              </div>
            </div>
          </div>
        </PixelSheet>
      </Teleport>
    </div>
  </PixelSheet>
</template>

<style scoped>
.more-sheet {
  display: grid;
  gap: 14px;
  padding: 8px 0 16px;
}
.more-sheet .card h2 {
  margin-bottom: 6px;
}
.more-sheet a.item {
  color: inherit;
  text-decoration: none;
  display: flex;
  align-items: center;
  gap: 12px;
  background: none;
}
.more-sheet a.item:hover {
  background: #f7f8fa;
}
.more-sheet .item.active {
  color: var(--red);
  font-weight: 700;
}
.more-sheet .item small {
  line-height: 1.4;
}
.more-sheet .item:disabled {
  cursor: default;
  opacity: 0.6;
}
.share-sheet {
  padding: 6px 0 16px;
}
.share-grid {
  display: flex;
  align-items: flex-start;
  gap: 16px;
  flex-wrap: wrap;
}
.share-url {
  display: block;
  word-break: break-all;
  background: #f3f5f8;
  border-radius: 8px;
  padding: 8px 10px;
  font-size: 13px;
}
@media (max-width: 480px) {
  .share-grid {
    flex-direction: column;
    align-items: center;
  }
  .share-grid .grow {
    width: 100%;
  }
}
</style>
