<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { useRoute } from 'vue-router'
import LayoutBar from '@/components/stand/LayoutBar.vue'
import RehearsalSeatGrid from '@/components/stand/RehearsalSeatGrid.vue'
import StageButton from '@/components/stand/StageButton.vue'
import StagePanel from '@/components/stand/StagePanel.vue'
import { useRehearsalWorkspace } from '@/composables/stand/useRehearsalWorkspace'
import {
  assignSeat,
  bulkImportRoster,
  label,
  parseRosterCsv,
  swapSeats,
  unassignSeat,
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

onMounted(() => void ws.runAction(() => ws.ensureLoaded()))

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
  if (!ws.layout.value) return
  const target = seatKey || selected.value[0]
  if (!target) throw new Error('กรุณาเลือกที่นั่งที่ต้องการถอน')
  await unassignSeat(ws.layout.value.id, target)
  await ws.refreshDashboard()
  ws.statusMsg.value = `ถอนรายชื่อออกจาก ${label(ws.layout.value, target)} แล้ว`
}

async function handleSwap() {
  if (!ws.layout.value) return
  if (selected.value.length !== 2) throw new Error('กรุณาเลือกสองที่นั่งบนผังเพื่อสลับตำแหน่ง')
  const [a, b] = selected.value
  await swapSeats(ws.layout.value.id, {
    seat_a: a!,
    seat_b: b!,
    reason: swapReason.value,
  })
  await ws.refreshDashboard()
  swapReason.value = ''
  selected.value = []
  ws.statusMsg.value = `สลับที่นั่ง ${label(ws.layout.value, a!)} ↔ ${label(ws.layout.value, b!)} เรียบร้อย (ท่าและอุปกรณ์ยังอยู่ที่ตำแหน่งเดิม)`
}

async function handleCsvUpload(e: Event) {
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
</script>

<template>
  <div class="bv-page">
    <LayoutBar
      :layouts="ws.layouts.value"
      :layout-id="ws.layoutId.value"
      :busy="ws.busy.value"
      :status-msg="ws.statusMsg.value"
      :error-msg="ws.errorMsg.value"
      @select-layout="(id) => ws.runAction(() => ws.selectLayout(id))"
      @create-layout="(p) => ws.runAction(() => ws.addLayout(p).then(() => {}))"
    />

    <template v-if="ws.layout.value && ws.dashboard.value">
      <div class="bv-top">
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

      <StagePanel title="ผังที่นั่ง">
        <RehearsalSeatGrid
          v-model="selected"
          v-model:reverse="reverse"
          :layout="ws.layout.value"
          :badges="seatBadges"
          :zones="ws.dashboard.value.zones ?? []"
          @seat-click="onSeatClick"
        />
      </StagePanel>

      <StagePanel :title="`รายชื่อที่จัดที่นั่งแล้ว (${ws.dashboard.value.roster.length} คน)`">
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
              <th />
            </tr>
          </thead>
          <tbody>
            <tr v-for="r in filteredRoster" :key="`${r.row_index},${r.col_index}`">
              <td class="bv-mono">
                <strong>{{ label(ws.layout.value, `${r.row_index},${r.col_index}`) }}</strong>
              </td>
              <td>{{ r.fullname }}</td>
              <td class="bv-mono">{{ r.student_code || '—' }}</td>
              <td style="text-align: right">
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
    </template>
  </div>
</template>

<style scoped>
.bv-page {
  display: grid;
  gap: 14px;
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
</style>
