<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { RouterLink, useRoute, useRouter } from 'vue-router'
import PixelIcon from '@/components/pixel/PixelIcon.vue'
import { useEventContext } from '@/composables/eventContext'
import { EVENT_NAV_ITEMS, hasEventNavAccess } from '@/constants/nav'
import { roleLabel } from '@/constants/roles'
import { setAppChoice } from '@/lib/appChoice'
import { exitToHost } from '@/services/hostBridge'
import { useAuthStore } from '@/stores/auth'

type Layer = 'report' | 'device' | 'account' | null

const route = useRoute()
const router = useRouter()
const auth = useAuthStore()
const ctx = useEventContext()
const event = computed(() => ctx?.event.value ?? null)
const eventId = computed(() => Number(route.params.eventId))
const can = (p: string) => auth.hasPermission(p)
const canAny = (items: string[]) => items.some(can)

const layer = ref<Layer>(null)
const qr = ref<HTMLDialogElement | null>(null)
const copied = ref(false)
let ignoreNextPop = false

const viewerUrl = computed(() => {
  const ev = event.value
  if (!ev?.public_access_enabled || !ev.published_version || !ev.slug) return ''
  return `${window.location.origin}/e/${ev.slug}`
})

interface Row {
  key: string
  label: string
  icon: string
  route?: string
  permission?: string
  permissionAny?: string[]
}

const has = (row: Row) => {
  if ((row.permission && !can(row.permission)) || (row.permissionAny && !canAny(row.permissionAny))) {
    return false
  }
  const nav = row.route ? EVENT_NAV_ITEMS.find((n) => n.name === row.route) : undefined
  return !nav || hasEventNavAccess(nav, can)
}

const reportRows: Row[] = [
  { key: 'exports', label: 'พิมพ์และส่งออก', icon: 'print', route: 'event-exports' },
  { key: 'checkin', label: 'เช็กชื่อสนาม', icon: 'clock', route: 'event-checkin' },
  { key: 'stunts', label: 'ฉากแปรอักษร', icon: 'image', route: 'event-stunts', permission: 'MANAGE_STUNTS' },
  { key: 'usage', label: 'สถิติการเข้าใช้งาน', icon: 'live', route: 'event-attendance' },
  { key: 'stadium', label: 'พรีวิวแสตน 3D', icon: 'image', route: 'event-stadium' },
]
const deviceRows: Row[] = [
  { key: 'settings', label: 'ตั้งค่ารอบ', icon: 'sliders', route: 'event-settings' },
  { key: 'readiness', label: 'ตรวจการเชื่อมต่อ', icon: 'wifi', route: 'event-readiness' },
  { key: 'viewer', label: 'เปิดหน้าผู้ชม', icon: 'live', route: 'event-overview' },
]
const reportVisible = computed(() => reportRows.filter(has))
const deviceVisible = computed(() => deviceRows.filter(has))
const canSeatBook = computed(() => can('VIEW_STUNTS'))
const canHelp = computed(() => canAny(['CONTROL_LIVE', 'VIEW_ROSTERS']))
const accountDetail = computed(() =>
  [roleLabel(auth.role), event.value?.name].filter(Boolean).join(' · '),
)
const layerTitle = computed(() => {
  if (layer.value === 'report') return 'เอกสารและรายงาน'
  if (layer.value === 'device') return 'รอบและอุปกรณ์'
  return 'บัญชีและระบบ'
})

function openLayer(next: Exclude<Layer, null>) {
  layer.value = next
  // Back closes the open group first before leaving this page.
  try {
    window.history.pushState({ pixelMoreLayer: next }, '')
  } catch {
    /* history state is only an enhancement */
  }
}

function closeLayer(fromHistory = false) {
  if (!layer.value) return
  layer.value = null
  if (!fromHistory && window.history.state?.pixelMoreLayer) {
    ignoreNextPop = true
    window.history.back()
  }
}

function onPopState() {
  if (ignoreNextPop) {
    ignoreNextPop = false
    return
  }
  if (layer.value) layer.value = null
}

function openPanelFromQuery() {
  if (route.query.panel === 'account' && !layer.value) layer.value = 'account'
}

watch(() => route.query.panel, openPanelFromQuery)

onMounted(() => {
  window.addEventListener('popstate', onPopState)
  openPanelFromQuery()
})
onBeforeUnmount(() => window.removeEventListener('popstate', onPopState))

async function copyLink() {
  if (!viewerUrl.value) return
  try {
    await navigator.clipboard.writeText(viewerUrl.value)
    copied.value = true
    window.setTimeout(() => (copied.value = false), 2000)
  } catch {
    copied.value = false
  }
}

function switchStand() {
  layer.value = null
  setAppChoice('stand', auth.user?.id)
  void router.push({ name: 'stand-home' })
}

function leave() {
  layer.value = null
  auth.logout()
}

function backToPiri() {
  layer.value = null
  exitToHost()
}

function openPublicFromSheet() {
  closeLayer()
  qr.value?.showModal()
}
</script>

<template>
  <div class="final-more block">
    <h1 class="notice">เพิ่มเติม</h1>

    <div class="tools">
      <RouterLink v-if="canSeatBook" :to="{ name: 'event-seat-viewer', params: { eventId } }">
        <PixelIcon name="book" /><span>ตรวจโพย</span>
      </RouterLink>
      <RouterLink v-if="canHelp" :to="{ name: 'event-field', params: { eventId } }">
        <PixelIcon name="flag" /><span>งานช่วยเหลือ</span>
      </RouterLink>
      <button type="button" :disabled="!viewerUrl" aria-haspopup="dialog" @click="qr?.showModal()">
        <PixelIcon name="grid" /><span>แชร์ QR</span>
      </button>
    </div>

    <section v-if="reportVisible.length || deviceVisible.length" class="group">
      <h2>เครื่องมืออื่น</h2>
      <div class="card">
        <button v-if="reportVisible.length" type="button" class="line" @click="openLayer('report')">
          <PixelIcon name="print" /><span class="grow">เอกสารและรายงาน</span><span class="chev"><PixelIcon name="right" /></span>
        </button>
        <button v-if="deviceVisible.length" type="button" class="line" @click="openLayer('device')">
          <PixelIcon name="sliders" /><span class="grow">รอบและอุปกรณ์</span><span class="chev"><PixelIcon name="right" /></span>
        </button>
      </div>
    </section>

    <section class="group">
      <h2>บัญชีและระบบ</h2>
      <div class="card">
        <button type="button" class="line" @click="openLayer('account')">
          <PixelIcon name="people" />
          <span class="grow">{{ auth.displayName || 'บัญชี' }}<small>{{ accountDetail }}</small></span>
          <span class="chev"><PixelIcon name="right" /></span>
        </button>
      </div>
    </section>

    <div v-if="layer && layer !== 'account'" class="overlay" @click.self="closeLayer()">
      <section class="panel" role="dialog" aria-modal="true" :aria-label="layerTitle">
        <div class="row head">
          <button type="button" class="backbtn" aria-label="ย้อนกลับ" @click="closeLayer()"><PixelIcon name="left" /></button>
          <h2 class="grow">{{ layerTitle }}</h2>
          <button type="button" aria-label="ปิด" @click="closeLayer()"><PixelIcon name="x" /></button>
        </div>
        <template v-if="layer === 'report'">
          <div class="card">
            <RouterLink v-for="row in reportVisible" :key="row.key" class="line" :to="{ name: row.route!, params: { eventId } }" @click="layer = null">
              <PixelIcon :name="row.icon" /><span class="grow">{{ row.label }}</span><span class="chev"><PixelIcon name="right" /></span>
            </RouterLink>
          </div>
        </template>
        <template v-else-if="layer === 'device'">
          <div class="card">
            <RouterLink v-for="row in deviceVisible" :key="row.key" class="line" :to="{ name: row.route!, params: { eventId } }" @click="layer = null">
              <PixelIcon :name="row.icon" /><span class="grow">{{ row.label }}</span><span class="chev"><PixelIcon name="right" /></span>
            </RouterLink>
            <button type="button" class="line" :disabled="!viewerUrl" @click="openPublicFromSheet">
              <PixelIcon name="grid" /><span class="grow">แชร์ลิงก์ผู้ชม</span>
              <span class="chev"><PixelIcon name="right" /></span>
            </button>
          </div>
          <p class="muted note">การเปิดหน้าผู้ชมหรือลิงก์นักเรียนจะบันทึกเป็นสถิติการเข้าใช้งาน แยกจากผลเช็กชื่อจริง</p>
        </template>
      </section>
    </div>

    <div v-if="layer === 'account'" class="overlay" role="presentation" @click.self="closeLayer()">
      <section class="panel" role="dialog" aria-modal="true" aria-label="บัญชีและระบบ">
        <div class="row head"><h2 class="grow">บัญชีและระบบ</h2><button type="button" aria-label="ปิด" @click="closeLayer()"><PixelIcon name="x" /></button></div>
        <p class="muted accountline">{{ auth.displayName || '—' }} · {{ accountDetail }}</p>
        <div class="card">
          <RouterLink class="line" :to="{ name: 'admin-home' }" @click="closeLayer()"><PixelIcon name="home" /><span class="grow">งานทั้งหมด</span></RouterLink>
          <button type="button" class="line" @click="switchStand"><PixelIcon name="next" /><span class="grow">สลับระบบแสตนเชียร์</span></button>
          <button type="button" class="line" @click="backToPiri"><PixelIcon name="prev" /><span class="grow">กลับ PIRIvoice</span></button>
          <button type="button" class="line danger" @click="leave"><PixelIcon name="x" /><span class="grow">ออกจากระบบ</span></button>
        </div>
      </section>
    </div>

    <dialog ref="qr" class="qr-dialog" aria-label="แชร์ QR ผู้ชม" @close="copied = false">
      <div class="row head"><h2 class="grow">แชร์ QR</h2><button type="button" aria-label="ปิด" @click="qr?.close()"><PixelIcon name="x" /></button></div>
      <template v-if="viewerUrl">
        <p class="muted">ลิงก์นักเรียนสำหรับเปิดโพย ไม่มีข้อมูลบัญชีหรือ session ของสตาฟ</p>
        <p class="muted note">การเปิดหน้าผู้ชมหรือลิงก์นักเรียนจะบันทึกเป็นสถิติการเข้าใช้งาน ซึ่งแยกจากผลเช็กชื่อจริง</p>
        <div class="box"><code>{{ viewerUrl }}</code></div>
        <div class="flex">
          <button type="button" class="outline" @click="copyLink">{{ copied ? 'คัดลอกแล้ว' : 'คัดลอกลิงก์' }}</button>
          <a class="primary" :href="viewerUrl" target="_blank" rel="noopener">เปิดหน้าผู้ชม</a>
        </div>
      </template>
      <p v-else class="muted">ต้องเผยแพร่งานและเปิดผู้ชมก่อนจึงแชร์ได้</p>
    </dialog>
  </div>
</template>

<style scoped>
.final-more{max-width:740px;margin:auto;color:#192332;font:15px/1.5 Arial,"Noto Sans Thai",Tahoma,sans-serif;--m:#606d7c;--r:#a51c36;--l:#e4e7eb}
.final-more *{box-sizing:border-box}
:where(.final-more) button{font:inherit;color:inherit;cursor:pointer;background:none;border:none;display:inline-flex;align-items:center;justify-content:center;gap:7px;min-height:44px;padding:0;font-weight:600}
.final-more button:focus-visible,.final-more a:focus-visible{outline:2px solid #306bb3}
.final-more svg{width:20px;height:20px;flex:none;vertical-align:middle}
h1{margin:0;font-size:23px;letter-spacing:-.4px}
.notice{padding-top:10px}
h2{margin:0;font-size:14px;color:var(--m)}
small{display:block;font-size:13px;font-weight:400;color:var(--m)}
.tools{display:grid;grid-template-columns:repeat(3,1fr);gap:9px;margin:15px 0 24px}
.tools a,.tools button{min-height:84px;border:1px solid var(--l);border-radius:14px;background:#fff;display:flex;flex-direction:column;align-items:center;justify-content:center;gap:5px;font-weight:600;font-size:14px;color:inherit;text-decoration:none;cursor:pointer;padding:17px 0}
.tools a:hover,.tools button:hover:not(:disabled){background:#fff8fa}
.tools :deep(svg){color:var(--r);width:24px;height:24px}
.tools button:disabled{opacity:.45;cursor:not-allowed}
.group{margin-top:20px}
.group .card{margin-top:7px}
.card{border:1px solid var(--l);border-radius:16px;background:#fff;padding:0 16px;margin-top:13px}
.line{display:flex;align-items:center;gap:10px;width:100%;min-height:58px;padding:11px 0;border:0;border-top:1px solid #edf0f3;background:none;text-align:left;text-decoration:none;color:inherit;font:inherit;font-weight:600;cursor:pointer}
.line:first-child{border-top:0}
.line:disabled{opacity:.45;cursor:not-allowed}
.grow{flex:1;min-width:0;overflow-wrap:anywhere}
.chev{color:#697785}
.chev :deep(svg){width:16px;height:16px}
.line :deep(svg){width:20px;height:20px;flex:none}
.danger{color:var(--r)}
.muted{color:var(--m);font-size:14px}
.note{padding:10px 2px 4px;font-size:13px}
.accountline{padding:0 0 8px}
.row{display:flex;align-items:center;gap:10px}
.head{padding:9px 0}
.head button{min-width:44px;min-height:44px;border:0;background:none;display:grid;place-items:center}
.head .backbtn{margin-right:-10px}
.overlay{position:fixed;inset:0;background:#101c3059;z-index:60;display:flex;align-items:flex-end;justify-content:center}
.panel{background:#fff;width:100%;max-width:510px;max-height:90dvh;overflow:auto;border-radius:22px 22px 0 0;padding:0 19px calc(21px + env(safe-area-inset-bottom))}
.flex{display:flex;gap:9px}.flex>*{flex:1}
.primary,.outline{min-height:46px;border-radius:11px;display:inline-flex;align-items:center;justify-content:center;font-weight:600;text-decoration:none}
.primary{background:var(--r);color:#fff;border:1px solid var(--r);cursor:pointer;padding:0 12px}
.outline{background:#fff;border:1px solid #dce0e6;color:inherit;outline:0}
.box{padding:15px;background:#f4f6f9;border-radius:13px;margin:5px 0 14px;overflow-wrap:anywhere}
.qr-dialog{border:0;border-radius:22px 22px 0 0;width:100%;max-width:510px;max-height:90dvh;margin:auto auto 0;padding:0 19px calc(21px + env(safe-area-inset-bottom));color:inherit}
.qr-dialog::backdrop{background:#101c3059}
@media(min-width:650px){.qr-dialog{margin:auto;border-radius:20px}.overlay{align-items:center}.panel{border-radius:20px}}
@media(min-width:760px){.tools{gap:16px}.tools a,.tools button{flex-direction:row;gap:13px;font-size:16px;min-height:72px}}
@media(max-width:359px){.tools a,.tools button{font-size:13px}.tools{gap:7px}}
</style>
