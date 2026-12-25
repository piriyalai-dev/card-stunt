<script setup lang="ts">
import { computed, ref } from 'vue'
import { RouterLink, useRouter } from 'vue-router'
import PixelIcon from '@/components/pixel/PixelIcon.vue'
import { useAuthStore } from '@/stores/auth'
import {
  createCheckinRound,
  type CheckinRoundListItem,
  type CheckinRoundMode,
} from '@/services/checkin'

const props = withDefaults(
  defineProps<{
    eventId: number
    rounds: CheckinRoundListItem[]
    loading?: boolean
    error?: string
  }>(),
  { loading: false, error: '' },
)
const emit = defineEmits<{ (e: 'changed'): void }>()

const router = useRouter()
const auth = useAuthStore()
const canCreate = computed(() => auth.hasPermission('CONTROL_LIVE'))

const createOpen = ref(false)
const newName = ref('')
const newMode = ref<CheckinRoundMode>('standard')
const creating = ref(false)
const createError = ref('')

const STATE_LABEL: Record<CheckinRoundListItem['state'], string> = {
  draft: 'ฉบับร่าง',
  open: 'กำลังเปิด',
  closed: 'ปิดแล้ว',
}

function formatDate(value: string | null | undefined): string {
  if (!value) return ''
  const d = new Date(value)
  if (Number.isNaN(d.getTime())) return ''
  return new Intl.DateTimeFormat('th-TH', {
    day: 'numeric',
    month: 'short',
    hour: '2-digit',
    minute: '2-digit',
  }).format(d)
}

function openCreate() {
  newName.value = ''
  newMode.value = 'standard'
  createError.value = ''
  createOpen.value = true
}

function closeCreate() {
  if (creating.value) return
  createOpen.value = false
}

async function submitCreate() {
  const name = newName.value.trim()
  if (!name || creating.value) return
  creating.value = true
  createError.value = ''
  try {
    const created = await createCheckinRound(props.eventId, name, newMode.value)
    createOpen.value = false
    emit('changed')
    await router.push({
      name: 'event-checkin-round',
      params: { eventId: props.eventId, roundId: created.id },
    })
  } catch (e) {
    const detail = (e as { response?: { data?: { detail?: unknown } } })?.response?.data?.detail
    createError.value = typeof detail === 'string' ? detail : e instanceof Error ? e.message : 'สร้างรอบไม่สำเร็จ'
  } finally {
    creating.value = false
  }
}

function roundSummary(r: CheckinRoundListItem): string {
  if (r.summary) {
    const s = r.summary
    return `อยู่บนแสตน ${s.on_stand}/${s.required_seats} ที่ · ต้องจัดสำรอง ${s.must_assign}`
  }
  if (r.state === 'draft') return 'ยังไม่เปิดรอบ'
  if (r.state === 'closed') return 'ดูประวัติย้อนหลัง'
  return 'เปิดดูรายละเอียดรอบ'
}
</script>

<template>
  <div class="round-list">
    <div class="row between listhead">
      <p class="muted">{{ loading ? 'กำลังโหลดรายการรอบ…' : `รอบเช็กชื่อทั้งหมด ${rounds.length} รอบ` }}</p>
      <button v-if="canCreate" type="button" class="primary small" @click="openCreate">
        <PixelIcon name="plus" />สร้างรอบใหม่
      </button>
    </div>

    <p v-if="error" class="notice err" role="alert">{{ error }}</p>

    <div v-if="loading" class="card pad muted">กำลังโหลดรายการรอบ…</div>
    <div v-else-if="rounds.length" class="card">
      <RouterLink
        v-for="r in rounds"
        :key="r.id"
        class="line roundrow"
        :to="{ name: 'event-checkin-round', params: { eventId, roundId: r.id } }"
      >
        <span class="grow">
          <b>{{ r.name }}</b>
          <small>{{ formatDate(r.created_at) }} · {{ roundSummary(r) }}</small>
          <span v-if="r.mode === 'reserve_only'" class="modetag">จัดสำรองอย่างเดียว</span>
        </span>
        <span class="tag" :class="r.state === 'open' ? '' : 'gray'">{{ STATE_LABEL[r.state] }}</span>
        <span class="chev"><PixelIcon name="right" /></span>
      </RouterLink>
    </div>
    <div v-else class="card pad empty">
      <div class="row between">
        <h2>ยังไม่มีรอบเช็กชื่อ</h2>
        <span class="tag gray">ยังไม่เริ่ม</span>
      </div>
      <p class="muted">
        รอบเช็กชื่อจริงแยกจากสถิติการเข้าใช้งาน ผลห้องกับผลหลักเก็บบันทึกแยกกัน
        และรอบใหม่จะไม่คัดลอกผลของรอบเก่า
      </p>
      <button v-if="canCreate" type="button" class="primary full" @click="openCreate">
        สร้างรอบเช็กชื่อ
      </button>
      <p v-else class="muted">ขอให้ผู้ควบคุมระบบสร้างรอบและให้สิทธิ์ขอบเขตให้บัญชีนี้ก่อน</p>
    </div>

    <div v-if="createOpen" class="overlay" @click.self="closeCreate">
      <section class="panel" role="dialog" aria-modal="true" aria-label="สร้างรอบเช็กชื่อ">
        <div class="row head">
          <h2 class="grow">สร้างรอบเช็กชื่อ</h2>
          <button type="button" class="smallbtn" aria-label="ปิด" @click="closeCreate">
            <PixelIcon name="x" />
          </button>
        </div>
        <p class="muted small">
          สร้างจากรายชื่อที่นั่งและตำแหน่งสำรองของงาน ณ ขณะนี้ รอบใหม่จะไม่คัดลอกผลของรอบเก่า
        </p>
        <label class="field">
          <span>ชื่อรอบ</span>
          <input
            v-model="newName"
            type="text"
            maxlength="120"
            placeholder="เช่น ซ้อมเช้า"
            @keyup.enter="submitCreate"
          />
        </label>
        <div class="field">
          <span>โหมดการทำงาน</span>
          <div class="modepick" role="radiogroup" aria-label="โหมดรอบเช็กชื่อ">
            <button
              type="button"
              role="radio"
              :aria-checked="newMode === 'standard'"
              :class="{ selected: newMode === 'standard' }"
              @click="newMode = 'standard'"
            >
              <b>เช็กชื่อตามปกติ</b>
              <small>ตามห้อง → ตามหลัก → สรุปยอด</small>
            </button>
            <button
              type="button"
              role="radio"
              :aria-checked="newMode === 'reserve_only'"
              :class="{ selected: newMode === 'reserve_only' }"
              @click="newMode = 'reserve_only'"
            >
              <b>จัดสำรองอย่างเดียว</b>
              <small>ไม่ต้องเช็กชื่อ ถือว่าทุกคนมาแล้ว เลือกได้ว่าสำรองขึ้นแทนใคร</small>
            </button>
          </div>
        </div>
        <p v-if="createError" class="err small" role="alert">{{ createError }}</p>
        <button
          type="button"
          class="primary full"
          :disabled="creating || !newName.trim()"
          @click="submitCreate"
        >
          สร้างรอบร่าง
        </button>
      </section>
    </div>
  </div>
</template>

<style scoped>
.round-list{color:#192332;font:15px/1.5 Arial,"Noto Sans Thai",Tahoma,sans-serif;--m:#606d7c;--r:#a81c37;--l:#e4e7eb}
.round-list *{box-sizing:border-box}
:where(.round-list) button{font:inherit;color:inherit;cursor:pointer;background:none;border:none;display:inline-flex;align-items:center;justify-content:center;gap:7px;min-height:48px;min-width:48px;padding:0;font-weight:600}
.round-list svg{width:20px;height:20px;flex:none;vertical-align:middle}
h2{margin:0;font-size:17px}
p{margin:0}
small{display:block;font-size:13px;font-weight:400;color:var(--m)}
.muted{color:var(--m);font-size:14px}
.small{font-size:13px}
.row{display:flex;align-items:center;gap:10px}
.between{justify-content:space-between}
.grow{min-width:0;flex:1}
.listhead{padding:6px 0 10px;gap:12px;flex-wrap:wrap}
.listhead .muted{margin:0}
.card{border:1px solid var(--l);border-radius:16px;background:#fff;padding:0 16px;margin-top:13px}
.card.pad{padding:15px}
.line{display:flex;align-items:center;gap:10px;width:100%;min-height:60px;padding:12px 0;border:0;border-top:1px solid #edf0f3;background:none;text-align:left;text-decoration:none;color:inherit;font-size:15px;line-height:1.55;font-weight:600;cursor:pointer}
.line:first-child{border-top:0}
.line .grow{overflow-wrap:anywhere}
.line b{font-weight:600}
.tag{font-size:12px;font-weight:600;border-radius:7px;background:#e3f6ee;color:#08765e;padding:4px 9px;white-space:nowrap}
.tag.gray{background:#edf0f4;color:var(--m)}
.chev{color:#697785}
.chev svg{width:16px;height:16px}
.primary{padding:12px;background:var(--r);color:#fff;border-radius:11px;min-height:48px;font-weight:600}
.primary.small{min-height:48px;padding:0 14px;font-size:14px}
.primary.full{width:100%;margin-top:12px}
.primary:disabled{background:#e7ebef;color:#66717e;cursor:default}
.empty .muted{padding:10px 0 4px}
.empty h2{font-size:17px}
.notice.err{padding:10px 14px;border-radius:11px;background:#fdecee;color:#a51d36;margin-top:10px;font-size:14px}
.modetag{display:inline-block;margin-top:4px;font-size:11px;font-weight:600;border-radius:6px;background:#eef2ff;color:#3647a8;padding:2px 7px}
.modepick{display:grid;gap:8px;margin-top:6px}
.modepick button{display:flex;flex-direction:column;align-items:flex-start;gap:2px;min-height:48px;padding:10px 12px;border:1px solid var(--l);border-radius:12px;text-align:left;background:#fff}
.modepick button.selected{border-color:var(--r);background:#fff6f7}
.modepick b{font-weight:600;font-size:14px}
.modepick small{display:block}
.overlay{position:fixed;inset:0;background:#101c3059;z-index:60;display:flex;align-items:flex-end;justify-content:center}
.panel{background:#fff;width:100%;max-width:510px;max-height:90dvh;overflow:auto;border-radius:22px 22px 0 0;padding:0 19px calc(21px + env(safe-area-inset-bottom))}
.head{padding:9px 0}
.head h2{font-size:17px}
.smallbtn{min-width:48px;min-height:48px}
.field{display:block;margin-top:12px}
.field span{display:block;font-size:13px;color:var(--m);margin-bottom:5px}
.field input{display:block;width:100%;border:1px solid #dce0e6;border-radius:11px;padding:10px 12px;min-height:48px;background:#fff;font-size:16px}
.err{color:#a51d36}
@media(min-width:800px){
  .overlay{align-items:center}
  .panel{border-radius:20px;padding-bottom:21px}
}
</style>
