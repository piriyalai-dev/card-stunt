<script setup lang="ts">
import { computed, onMounted } from 'vue'
import { useRoute } from 'vue-router'
import LayoutBar from '@/components/stand/LayoutBar.vue'
import StageButton from '@/components/stand/StageButton.vue'
import StagePanel from '@/components/stand/StagePanel.vue'
import { useRehearsalWorkspace } from '@/composables/stand/useRehearsalWorkspace'
import { colIndices, label, rowIndices, rowLabel } from '@/services/stand/rehearsal'

const route = useRoute()
const projectId = Number(route.params.projectId)
const ws = useRehearsalWorkspace(projectId)

onMounted(() => void ws.runAction(() => ws.ensureLoaded()))

const blockedSet = computed(
  () => new Set((ws.layout.value?.blocked_seats ?? []).map((s) => `${s.row},${s.col}`)),
)

// สรุปจำนวนอุปกรณ์ทั้งผังสำหรับเบิกของ
const inventorySummary = computed(() => {
  const counts: Record<string, { name: string; kind: string; total: number; states: Record<string, string> }> = {}
  const kit = ws.dashboard.value?.equipment
  if (!kit) return []
  for (const [name, def] of Object.entries(kit.items)) {
    counts[name] = { name, kind: def.kind, total: 0, states: def.states }
  }
  for (const holdings of Object.values(kit.seats)) {
    for (const h of holdings) {
      if (counts[h.item]) counts[h.item]!.total += 1
    }
  }
  return Object.values(counts)
})

// จัดกลุ่มรายการจัดของตามแถว (สำหรับพิมพ์แจกหน้างาน)
const packingByRow = computed(() => {
  const g = ws.layout.value
  const kit = ws.dashboard.value?.equipment
  if (!g || !kit) return []
  const rOrder = rowIndices(g)
  const cOrder = colIndices(g, false)
  const rosterBySeat = new Map<string, string>()
  for (const r of ws.dashboard.value?.roster ?? []) {
    rosterBySeat.set(`${r.row_index},${r.col_index}`, r.nickname || r.fullname)
  }

  return rOrder.map((r) => {
    const seats = cOrder
      .map((c) => `${r},${c}`)
      .filter((k) => !blockedSet.value.has(k))
      .map((k) => ({
        key: k,
        seatLabel: label(g, k),
        person: rosterBySeat.get(k) || '',
        holdings: kit.seats[k] ?? [],
      }))
    return {
      rowIndex: r,
      rowName: rowLabel(g, r),
      seats,
    }
  })
})

function printPacking() {
  window.print()
}
</script>

<template>
  <div class="av-page">
    <div class="av-no-print">
      <LayoutBar
        :layouts="ws.layouts.value"
        :layout-id="ws.layoutId.value"
        :busy="ws.busy.value"
        :status-msg="ws.statusMsg.value"
        :error-msg="ws.errorMsg.value"
        @select-layout="(id) => ws.runAction(() => ws.selectLayout(id))"
        @create-layout="(p) => ws.runAction(() => ws.addLayout(p).then(() => {}))"
      />
    </div>

    <template v-if="ws.layout.value && ws.dashboard.value">
      <StagePanel
        class="av-printable"
        title="สรุปยอดอุปกรณ์ทั้งผัง"
        :meta="`${ws.layout.value.name} (${ws.layout.value.rows}×${ws.layout.value.cols})`"
      >
        <template #actions>
          <StageButton class="av-no-print" variant="outline" size="sm" @click="printPacking">
            <i class="bi bi-printer" /> พิมพ์รายการจัดของ
          </StageButton>
        </template>

        <div v-if="inventorySummary.length" class="av-cards">
          <div v-for="item in inventorySummary" :key="item.name" class="av-card">
            <div class="av-card-top">
              <strong>{{ item.name }}</strong>
              <span class="av-kind">{{ item.kind }}</span>
            </div>
            <div class="av-total">{{ item.total }} ชิ้น</div>
            <div class="av-swatches">
              <span
                v-for="(col, face) in item.states"
                :key="face"
                class="av-face"
              >
                <span class="av-dot" :style="{ backgroundColor: col }" />
                {{ face }}
              </span>
            </div>
          </div>
        </div>
        <p v-else class="av-empty">ยังไม่มีการกำหนดอุปกรณ์ในผังนี้</p>
      </StagePanel>

      <StagePanel
        class="av-printable"
        title="รายการจัดของประจำที่นั่ง (แยกตามแถว)"
        meta="ใช้สำหรับทีมจัดของวางประจำแต่ละที่นั่งก่อนเริ่มซ้อม"
      >
        <div v-for="group in packingByRow" :key="group.rowIndex" class="av-row-block">
          <h3 class="av-row-title">แถว {{ group.rowName }}</h3>
          <table class="av-table">
            <thead>
              <tr>
                <th style="width: 80px">ที่นั่ง</th>
                <th style="width: 180px">ผู้ถือ (ถ้าจัดแล้ว)</th>
                <th>อุปกรณ์ที่ต้องวาง</th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="s in group.seats" :key="s.key">
                <td class="av-mono"><strong>{{ s.seatLabel }}</strong></td>
                <td>{{ s.person || '—' }}</td>
                <td>
                  <template v-if="s.holdings.length">
                    {{ s.holdings.map((h) => `มือ${h.hand}: ${h.item}`).join(' · ') }}
                  </template>
                  <span v-else class="av-empty-inline">มือเปล่า</span>
                </td>
              </tr>
            </tbody>
          </table>
        </div>
      </StagePanel>
    </template>
  </div>
</template>

<style scoped>
.av-page {
  display: grid;
  gap: 14px;
}
.av-cards {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(190px, 1fr));
  gap: 10px;
}
.av-card {
  padding: 12px;
  border: 1px solid var(--st-line);
  border-radius: var(--st-r-panel);
  background: var(--st-panel-2);
  display: grid;
  gap: 6px;
}
.av-card-top {
  display: flex;
  justify-content: space-between;
  align-items: center;
  gap: 6px;
  font-size: 13px;
}
.av-kind {
  font-size: 11px;
  color: var(--st-text-2);
}
.av-total {
  font-family: 'JetBrains Mono', monospace;
  font-size: 22px;
  font-weight: 700;
}
.av-swatches {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  font-size: 11px;
  color: var(--st-text-2);
}
.av-face {
  display: inline-flex;
  align-items: center;
  gap: 4px;
}
.av-dot {
  width: 10px;
  height: 10px;
  border-radius: 50%;
  border: 1px solid rgba(0, 0, 0, 0.25);
}
.av-row-block {
  margin-bottom: 16px;
  break-inside: avoid;
}
.av-row-title {
  font-size: 14px;
  font-weight: 700;
  margin: 0 0 6px;
  padding: 4px 8px;
  background: var(--st-panel-2);
  border-radius: 4px;
}
.av-table {
  width: 100%;
  border-collapse: collapse;
  font-size: 13px;
}
.av-table th,
.av-table td {
  padding: 5px 8px;
  border-bottom: 1px solid var(--st-line);
  text-align: left;
}
.av-table th {
  font-size: 11px;
  color: var(--st-text-2);
}
.av-mono {
  font-family: 'JetBrains Mono', monospace;
}
.av-empty,
.av-empty-inline {
  font-size: 12px;
  color: var(--st-text-3);
}
@media print {
  .av-no-print,
  :global(.st-sidebar),
  :global(.st-header),
  :global(.st-mobile-header),
  :global(.st-bottom-nav) {
    display: none !important;
  }
  .av-printable {
    border: 0 !important;
    box-shadow: none !important;
  }
}
</style>
