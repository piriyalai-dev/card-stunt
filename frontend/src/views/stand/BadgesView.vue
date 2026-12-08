<script setup lang="ts">
import { computed, onMounted, ref, watch } from 'vue'
import { useRoute } from 'vue-router'
import QRCode from 'qrcode'
import LayoutBar from '@/components/stand/LayoutBar.vue'
import RehearsalSeatGrid from '@/components/stand/RehearsalSeatGrid.vue'
import StageButton from '@/components/stand/StageButton.vue'
import StagePanel from '@/components/stand/StagePanel.vue'
import { useRehearsalWorkspace } from '@/composables/stand/useRehearsalWorkspace'
import {
  assignSeat,
  bulkImportRoster,
  fetchSwapHistory,
  label,
  parseRosterCsv,
  swapSeats,
  unassignSeat,
  type SwapHistoryItem,
} from '@/services/stand/rehearsal'

const route = useRoute()
const projectId = Number(route.params.projectId)
const ws = useRehearsalWorkspace(projectId)

const selected = ref<string[]>([])
const reverse = ref(false)
const studentName = ref('')
const studentCode = ref('')
const swapReason = ref('')
const searchQuery = ref('')
const csvReport = ref('')

// Swap history state (cursor paginated)
const swapHistory = ref<SwapHistoryItem[]>([])
const historyNextCursor = ref<number | null>(null)
const historyLoading = ref(false)
const historyError = ref('')

const showSwapHistory = ref(true)
// QR ปลอดข้อมูลส่วนตัวสำหรับ /stand/e/{slug}
const qrDataUrl = ref('')

const reviewPath = computed(() => (ws.project.value ? `/stand/e/${ws.project.value.slug}` : ''))
const reviewUrl = computed(() => {
  if (!reviewPath.value) return ''
  const origin = typeof window !== 'undefined' ? window.location.origin : ''
  return `${origin}${reviewPath.value}`
})

watch(
  reviewUrl,
  async (url) => {
    if (!url) {
      qrDataUrl.value = ''
      return
    }
    try {
      qrDataUrl.value = await QRCode.toDataURL(url, { width: 180, margin: 1 })
    } catch {
      qrDataUrl.value = ''
    }
  },
  { immediate: true },
)

async function loadSwapHistory(reset = true) {
  if (!ws.layoutId.value) {
    swapHistory.value = []
    historyNextCursor.value = null
    return
  }
  historyLoading.value = true
  historyError.value = ''
  try {
    const page = await fetchSwapHistory(ws.layoutId.value, {
      limit: 20,
      cursor: reset ? undefined : (historyNextCursor.value ?? undefined),
    })
    swapHistory.value = reset ? page.items : [...swapHistory.value, ...page.items]
    historyNextCursor.value = page.next_cursor
  } catch (err) {
    historyError.value = err instanceof Error ? err.message : 'ไม่สามารถโหลดประวัติการสลับได้'
  } finally {
    historyLoading.value = false
  }
}

watch(
  () => ws.layoutId.value,
  (id) => {
    if (id) void loadSwapHistory(true)
  },
)

onMounted(() =>
  void ws.runAction(async () => {
    await ws.ensureLoaded()
    if (ws.layoutId.value) await loadSwapHistory(true)
  }),
)

const seatBadges = computed<Record<string, string>>(() => {
  const out: Record<string, string> = {}
  for (const r of ws.dashboard.value?.roster ?? []) {
    out[`${r.row_index},${r.col_index}`] = r.nickname || r.fullname.split(' ')[0] || '•'
  }
  return out
})

const filteredRoster = computed(() => {
  const q = searchQuery.value.trim().toLowerCase()
  const list = ws.dashboard.value?.roster ?? []
  if (!q) return list
  return list.filter((r) => {
    const seatStr = ws.layout.value ? label(ws.layout.value, `${r.row_index},${r.col_index}`) : ''
    return (
      r.fullname.toLowerCase().includes(q) ||
      (r.nickname || '').toLowerCase().includes(q) ||
      (r.student_code || '').toLowerCase().includes(q) ||
      seatStr.toLowerCase().includes(q)
    )
  })
})

const printableSelectionActive = computed(() => {
  if (!ws.layout.value || selected.value.length === 0) return false
  const picked = new Set(selected.value)
  return filteredRoster.value.some((r) => picked.has(`${r.row_index},${r.col_index}`))
})

const printableBadges = computed(() => {
  if (!ws.layout.value) return []
  const list = filteredRoster.value
  if (selected.value.length > 0) {
    const picked = new Set(selected.value)
    const matched = list.filter((r) => picked.has(`${r.row_index},${r.col_index}`))
    if (matched.length > 0) return matched
  }
  return list
})

const badgePreviewList = computed(() => {
  if (printableSelectionActive.value) return printableBadges.value
  return printableBadges.value.slice(0, 12)
})

function hasDistinctNickname(nickname: string | null | undefined, fullname: string): boolean {
  const nick = (nickname ?? '').trim()
  return Boolean(nick && nick !== fullname.trim())
}

function formatTimestamp(iso: string): string {
  try {
    return new Date(iso).toLocaleString('th-TH', {
      timeZone: 'Asia/Bangkok',
      dateStyle: 'short',
      timeStyle: 'short',
    })
  } catch {
    return iso
  }
}

function onSeatClick(key: string) {
  const person = (ws.dashboard.value?.roster ?? []).find(
    (r) => `${r.row_index},${r.col_index}` === key,
  )
  if (person && selected.value.length <= 1) {
    studentName.value = person.fullname
    studentCode.value = person.student_code || ''
  }
}

async function handleAssign() {
  if (!ws.canManageRoster.value) throw new Error('ไม่มีสิทธิ์จัดการรายชื่อในสถานะงานนี้')
  if (!ws.layout.value) return
  if (selected.value.length !== 1) throw new Error('กรุณาเลือกหนึ่งที่นั่งบนผัง')
  await assignSeat(ws.layout.value.id, {
    code: studentCode.value,
    name: studentName.value,
    seat: selected.value[0]!,
  })
  await ws.refreshDashboard()
  ws.statusMsg.value = `บันทึกที่นั่ง ${label(ws.layout.value, selected.value[0]!)} แล้ว`
}

async function handleUnassign(seatKey?: string) {
  if (!ws.canManageRoster.value) throw new Error('ไม่มีสิทธิ์ถอนรายชื่อในสถานะงานนี้')
  if (!ws.layout.value) return
  const target = seatKey || selected.value[0]
  if (!target) throw new Error('กรุณาเลือกที่นั่งที่ต้องการถอน')
  await unassignSeat(ws.layout.value.id, target)
  await ws.refreshDashboard()
  ws.statusMsg.value = `ถอนรายชื่อออกจาก ${label(ws.layout.value, target)} แล้ว`
}

async function handleSwap() {
  if (!ws.canManageRoster.value) throw new Error('ไม่มีสิทธิ์สลับที่นั่งในสถานะงานนี้')
  if (!ws.layout.value) return
  if (selected.value.length !== 2) throw new Error('กรุณาเลือกสองที่นั่งบนผังเพื่อสลับตำแหน่ง')
  const [a, b] = selected.value
  await swapSeats(ws.layout.value.id, {
    seat_a: a!,
    seat_b: b!,
    reason: swapReason.value,
  })
  await ws.refreshDashboard()
  await loadSwapHistory(true)
  swapReason.value = ''
  selected.value = []
  ws.statusMsg.value = `สลับที่นั่ง ${label(ws.layout.value, a!)} ↔ ${label(ws.layout.value, b!)} เรียบร้อย (ท่าและอุปกรณ์ยังอยู่ที่ตำแหน่งเดิม)`
}

async function handleCsvUpload(e: Event) {
  if (!ws.canManageRoster.value) throw new Error('ไม่มีสิทธิ์นำเข้ารายชื่อในสถานะงานนี้')
  if (!ws.layout.value) return
  const file = (e.target as HTMLInputElement).files?.[0]
  if (!file) return
  const text = await file.text()
  const rows = parseRosterCsv(text, ws.layout.value)
  if (!rows.length) throw new Error('ไม่พบแถวข้อมูลในไฟล์ CSV')
  const res = await bulkImportRoster(ws.layout.value.id, rows)
  await ws.refreshDashboard()
  csvReport.value = `นำเข้าและผูกที่นั่งสำเร็จ ${res.imported} คน`
  ws.statusMsg.value = csvReport.value
}

async function copyReviewUrl() {
  if (!reviewUrl.value || typeof navigator === 'undefined' || !navigator.clipboard) return
  await navigator.clipboard.writeText(reviewUrl.value)
  ws.statusMsg.value = 'คัดลอกลิงก์หน้าทบทวนสำหรับเด็กแล้ว'
}

function printBadges() {
  window.print()
}
</script>

<template>
  <div class="bv-page">
    <div class="bv-no-print">
      <LayoutBar
        :layouts="ws.layouts.value"
        :layout-id="ws.layoutId.value"
        :busy="ws.busy.value"
        :status-msg="ws.statusMsg.value"
        :error-msg="ws.errorMsg.value"
        :can-create-layout="ws.canManageDesign.value"
        @select-layout="(id) => ws.runAction(() => ws.selectLayout(id))"
        @create-layout="(p) => ws.runAction(() => ws.addLayout(p).then(() => {}))"
      />
    </div>

    <template v-if="ws.layout.value && ws.dashboard.value">
      <!-- Roster Edit Controls (STAND_ROSTER gated) -->
      <div v-if="ws.canManageRoster.value" class="bv-top bv-no-print">
        <StagePanel
          title="ผูกคนกับที่นั่ง / สลับที่นั่ง"
          meta="เลือก 1 ที่นั่งเพื่อผูกหรือถอนรายชื่อ · เลือก 2 ที่นั่งเพื่อสลับตำแหน่ง (ท่าและอุปกรณ์อยู่ที่ตำแหน่งเดิม)"
        >
          <div class="bv-form">
            <label class="bv-field">
              <span>ชื่อ-สกุล</span>
              <input v-model="studentName" type="text" placeholder="ชื่อนักเรียน" />
            </label>
            <label class="bv-field">
              <span>รหัสนักเรียน</span>
              <input v-model="studentCode" type="text" placeholder="เช่น 67001" />
            </label>
            <StageButton
              :disabled="ws.busy.value || selected.length !== 1"
              @click="ws.runAction(handleAssign)"
            >
              บันทึกที่นั่ง
            </StageButton>
            <StageButton
              variant="outline"
              :disabled="ws.busy.value || selected.length !== 1"
              @click="ws.runAction(() => handleUnassign())"
            >
              ถอนออกจากที่นั่ง
            </StageButton>
          </div>

          <div v-if="selected.length === 2" class="bv-swap-box">
            <strong>
              สลับตำแหน่ง {{ label(ws.layout.value, selected[0]!) }} ↔
              {{ label(ws.layout.value, selected[1]!) }}
            </strong>
            <input
              v-model="swapReason"
              type="text"
              placeholder="เหตุผลการสลับ (ไม่บังคับ)"
              class="bv-swap-reason"
            />
            <StageButton :disabled="ws.busy.value" @click="ws.runAction(handleSwap)">
              ยืนยันสลับที่นั่ง
            </StageButton>
          </div>
        </StagePanel>

        <StagePanel
          title="นำเข้ารายชื่อจาก CSV"
          meta="คอลัมน์: code, name, nickname (ไม่บังคับ), seat (เช่น A1)"
        >
          <input
            type="file"
            accept=".csv,text/csv"
            @change="(e) => ws.runAction(() => handleCsvUpload(e))"
          />
          <p v-if="csvReport" class="bv-ok">{{ csvReport }}</p>
        </StagePanel>
      </div>
      <div v-else class="bv-readonly bv-no-print">
        สิทธิ์ปัจจุบันสำหรับจัดรายชื่อเป็นแบบอ่านอย่างเดียว — คุณยังดูรายชื่อ ประวัติการสลับ และพิมพ์ป้ายชื่อ/QR ได้
      </div>

      <!-- Seat Grid -->
      <StagePanel class="bv-no-print" title="ผังที่นั่ง">
        <RehearsalSeatGrid
          v-model="selected"
          v-model:reverse="reverse"
          :layout="ws.layout.value"
          :badges="seatBadges"
          :zones="ws.dashboard.value.zones ?? []"
          @seat-click="onSeatClick"
        />
      </StagePanel>

      <!-- Roster Table -->
      <StagePanel
        class="bv-no-print"
        :title="`รายชื่อที่จัดที่นั่งแล้ว (${ws.dashboard.value.roster.length} คน)`"
      >
        <template #actions>
          <input
            v-model="searchQuery"
            type="search"
            placeholder="ค้นหาชื่อ / รหัส / ที่นั่ง..."
            class="bv-search"
          />
        </template>

        <table v-if="filteredRoster.length" class="bv-table">
          <thead>
            <tr>
              <th>ที่นั่ง</th>
              <th>ชื่อ-สกุล</th>
              <th>รหัสนักเรียน</th>
              <th v-if="ws.canManageRoster.value" />
            </tr>
          </thead>
          <tbody>
            <tr v-for="r in filteredRoster" :key="`${r.row_index},${r.col_index}`">
              <td class="bv-mono">
                <strong>{{ label(ws.layout.value, `${r.row_index},${r.col_index}`) }}</strong>
              </td>
              <td>{{ r.fullname }}</td>
              <td class="bv-mono">{{ r.student_code || '—' }}</td>
              <td v-if="ws.canManageRoster.value" style="text-align: right">
                <StageButton
                  variant="ghost"
                  size="sm"
                  @click="ws.runAction(() => handleUnassign(`${r.row_index},${r.col_index}`))"
                >
                  ถอน
                </StageButton>
              </td>
            </tr>
          </tbody>
        </table>
        <p v-else class="bv-empty">ยังไม่มีรายชื่อที่ตรงกับการค้นหา</p>
      </StagePanel>

      <!-- Swap History -->
      <StagePanel
        class="bv-no-print"
        title="ประวัติการสลับที่นั่ง"
        meta="บันทึกทุกครั้งที่มีการสลับตำแหน่งพร้อมผู้ทำรายการและเหตุผล"
      >
        <template #actions>
          <StageButton variant="ghost" size="sm" @click="showSwapHistory = !showSwapHistory">
            {{ showSwapHistory ? 'ซ่อนประวัติ ▴' : 'แสดงประวัติ ▾' }}
          </StageButton>
        </template>
        <template v-if="showSwapHistory">
        <p v-if="historyLoading && !swapHistory.length" class="bv-empty">กำลังโหลดประวัติการสลับ…</p>
        <div v-else-if="historyError" class="st-error">{{ historyError }}</div>
        <div v-else-if="swapHistory.length" class="bv-history-list">
          <div v-for="item in swapHistory" :key="item.batch_id" class="bv-history-row">
            <div class="bv-history-head">
              <strong>#{{ item.batch_id }}</strong>
              <span>{{ formatTimestamp(item.created_at) }}</span>
              <span v-if="item.actor_name">โดย {{ item.actor_name }}</span>
              <span class="bv-history-reason">{{ item.reason || 'ไม่ระบุเหตุผล' }}</span>
            </div>
            <div class="bv-history-moves">
              <span v-for="m in item.moves" :key="`${item.batch_id}-${m.roster_member_id}`" class="bv-move-chip">
                {{ m.nickname || m.fullname }} →
                <strong>{{ label(ws.layout.value, m.to_seat) }}</strong>
              </span>
            </div>
          </div>

          <StageButton
            v-if="historyNextCursor !== null"
            variant="outline"
            size="sm"
            :disabled="historyLoading"
            @click="loadSwapHistory(false)"
          >
            {{ historyLoading ? 'กำลังโหลด…' : 'โหลดประวัติเพิ่มเติม' }}
          </StageButton>
        </div>
        <p v-else class="bv-empty">ยังไม่มีประวัติการสลับที่นั่งในผังนี้</p>
        </template>
      </StagePanel>

      <!-- Printable Student Badges & QR -->
      <StagePanel
        class="bv-printable"
        title="ป้ายประจำตัว & QR ทบทวนสำหรับเด็ก"
        meta="QR ชี้ไปยังลิงก์ทบทวนของโปรเจกต์โดยไม่ฝังโทเค็นหรือข้อมูลส่วนบุคคล (นักเรียนเข้าสู่ระบบก่อนดูท่าของตนเอง)"
      >
        <template #actions>
          <div class="bv-qr-actions av-no-print bv-no-print">
            <StageButton variant="outline" size="sm" @click="copyReviewUrl">
              คัดลอกลิงก์
            </StageButton>
            <StageButton size="sm" :disabled="!printableBadges.length" @click="printBadges">
              <i class="bi bi-printer" aria-hidden="true" />
              {{
                printableSelectionActive
                  ? `พิมพ์ที่เลือก (${printableBadges.length} ใบ)`
                  : `พิมพ์ป้าย A4 (${printableBadges.length} ใบ)`
              }}
            </StageButton>
          </div>
        </template>

        <div class="bv-qr-bar bv-no-print">
          <img
            v-if="qrDataUrl"
            :src="qrDataUrl"
            alt="QR ลิงก์หน้าทบทวนสำหรับเด็ก"
            class="bv-qr-img"
            :data-qr-url="reviewUrl"
          />
          <div class="bv-qr-info">
            <div class="bv-qr-title">ลิงก์หน้าทบทวนกลาง (ปลอดภัย · ไม่ฝังข้อมูลส่วนตัว)</div>
            <code class="bv-mono bv-qr-url">{{ reviewUrl }}</code>
          </div>
        </div>

        <div v-if="printableBadges.length" class="bv-print-scope bv-no-print">
          <span v-if="printableSelectionActive">
            ขอบเขตการพิมพ์: <strong>เฉพาะที่นั่งที่เลือก {{ printableBadges.length }} ใบ</strong>
          </span>
          <span v-else>
            ขอบเขตการพิมพ์: <strong>ทั้งหมดที่แสดง {{ printableBadges.length }} ใบ</strong>
            <template v-if="printableBadges.length > badgePreviewList.length">
              (ตัวอย่างบนจอแสดง {{ badgePreviewList.length }} ใบแรก · กดพิมพ์จะได้ครบทุกหน้า A4)
            </template>
          </span>
        </div>

        <div v-if="badgePreviewList.length" class="bv-badge-grid bv-screen-only">
          <div
            v-for="r in badgePreviewList"
            :key="`badge-${r.row_index},${r.col_index}`"
            class="bv-badge-card"
          >
            <div class="bv-badge-seat">
              {{ label(ws.layout.value, `${r.row_index},${r.col_index}`) }}
            </div>
            <div class="bv-badge-name">{{ r.nickname || r.fullname }}</div>
            <div v-if="hasDistinctNickname(r.nickname, r.fullname)" class="bv-badge-full">
              {{ r.fullname }}
            </div>
            <div class="bv-badge-layout">{{ ws.layout.value.name }}</div>
            <img v-if="qrDataUrl" :src="qrDataUrl" alt="QR ทบทวน" class="bv-badge-qr" />
          </div>
        </div>

        <div v-if="printableBadges.length" class="bv-badge-grid bv-print-only" aria-hidden="true">
          <div
            v-for="r in printableBadges"
            :key="`print-badge-${r.row_index},${r.col_index}`"
            class="bv-badge-card"
          >
            <div class="bv-badge-seat">
              {{ label(ws.layout.value, `${r.row_index},${r.col_index}`) }}
            </div>
            <div class="bv-badge-name">{{ r.nickname || r.fullname }}</div>
            <div v-if="hasDistinctNickname(r.nickname, r.fullname)" class="bv-badge-full">
              {{ r.fullname }}
            </div>
            <div class="bv-badge-layout">{{ ws.layout.value.name }}</div>
            <img v-if="qrDataUrl" :src="qrDataUrl" alt="QR ทบทวน" class="bv-badge-qr" />
          </div>
        </div>
        <p v-else class="bv-empty">ยังไม่มีรายชื่อสำหรับพิมพ์ป้ายประจำตัว</p>
      </StagePanel>
    </template>
  </div>
</template>

<style scoped>
.bv-page {
  display: grid;
  gap: 14px;
}
.bv-readonly {
  padding: 10px 12px;
  border-radius: 8px;
  background: var(--st-panel-2);
  font-size: 13px;
  color: var(--st-text-2);
}
.bv-top {
  display: grid;
  grid-template-columns: 2fr 1fr;
  gap: 14px;
}
@media (max-width: 820px) {
  .bv-top {
    grid-template-columns: 1fr;
  }
}
.bv-form {
  display: flex;
  flex-wrap: wrap;
  align-items: flex-end;
  gap: 8px;
}
.bv-field {
  display: grid;
  gap: 4px;
  font-size: 12px;
  color: var(--st-text-2);
}
.bv-field input {
  padding: 6px 10px;
  min-width: 150px;
}
.bv-swap-box {
  margin-top: 12px;
  padding: 10px;
  border-radius: var(--st-r-ctl);
  background: #eff6ff;
  border: 1px solid #bfdbfe;
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 8px;
  font-size: 13px;
}
.bv-swap-reason {
  padding: 6px 10px;
  flex: 1 1 180px;
}
.bv-search {
  padding: 5px 10px;
  font-size: 13px;
  min-width: 200px;
}
.bv-table {
  width: 100%;
  border-collapse: collapse;
  font-size: 13px;
}
.bv-table th,
.bv-table td {
  padding: 6px 8px;
  border-bottom: 1px solid var(--st-line);
  text-align: left;
}
.bv-table th {
  font-size: 12px;
  color: var(--st-text-2);
}
.bv-history-list {
  display: grid;
  gap: 8px;
}
.bv-history-row {
  padding: 10px;
  border: 1px solid var(--st-line);
  border-radius: 8px;
  background: var(--st-panel-2);
  display: grid;
  gap: 6px;
}
.bv-history-head {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  font-size: 12px;
  color: var(--st-text-2);
}
.bv-history-reason {
  color: var(--st-text);
  font-weight: 500;
}
.bv-history-moves {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
}
.bv-move-chip {
  padding: 2px 8px;
  border-radius: 999px;
  background: var(--st-panel);
  border: 1px solid var(--st-line);
  font-size: 12px;
}
.bv-qr-actions {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
}
.bv-qr-bar {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 14px;
  padding: 10px;
  border-radius: 8px;
  background: var(--st-panel-2);
  margin-bottom: 12px;
}
.bv-qr-img {
  width: 96px;
  height: 96px;
  border-radius: 6px;
  background: #fff;
  padding: 4px;
}
.bv-qr-info {
  display: grid;
  gap: 4px;
}
.bv-qr-title {
  font-size: 13px;
  font-weight: 600;
}
.bv-qr-url {
  font-size: 12px;
  color: var(--st-accent);
  word-break: break-all;
}
.bv-print-scope {
  margin-bottom: 10px;
  padding: 8px 10px;
  border-radius: var(--st-r-ctl);
  background: var(--st-panel-2);
  font-size: 12px;
  color: var(--st-text-2);
}
.bv-print-only {
  display: none;
}
.bv-badge-grid {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(180px, 1fr));
  gap: 10px;
}
.bv-badge-card {
  padding: 12px;
  border: 1px solid var(--st-line-strong);
  border-radius: 10px;
  background: var(--st-panel);
  display: grid;
  justify-items: center;
  text-align: center;
  gap: 4px;
  break-inside: avoid;
}
.bv-badge-seat {
  font-family: 'JetBrains Mono', monospace;
  font-size: 24px;
  font-weight: 800;
}
.bv-badge-name {
  font-size: 14px;
  font-weight: 700;
}
.bv-badge-full,
.bv-badge-layout {
  font-size: 11px;
  color: var(--st-text-2);
}
.bv-badge-qr {
  width: 84px;
  height: 84px;
  margin-top: 4px;
}
.bv-mono {
  font-family: 'JetBrains Mono', monospace;
}
.bv-ok {
  font-size: 12px;
  color: var(--st-ok);
  margin-top: 8px;
}
.bv-empty {
  font-size: 12px;
  color: var(--st-text-3);
}
@media print {
  .bv-no-print,
  .bv-screen-only,
  :global(.st-sidebar),
  :global(.st-header),
  :global(.st-mobile-top),
  :global(.st-bottom-nav) {
    display: none !important;
  }
  .bv-print-only {
    display: grid !important;
  }
  .bv-printable {
    border: 0 !important;
    box-shadow: none !important;
  }
}
</style>
