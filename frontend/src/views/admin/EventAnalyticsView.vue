<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import AppCard from '@/components/ui/AppCard.vue'
import AppEmptyState from '@/components/ui/AppEmptyState.vue'
import { useEventContext } from '@/composables/eventContext'
import { errorMessage } from '@/lib/format'
import * as analyticsService from '@/services/analytics'
import type { EventAnalytics, SeatComplexity } from '@/types/domain'

const ctx = useEventContext()
const event = ctx?.event
const eventId = computed(() => event?.value?.id ?? null)

const data = ref<EventAnalytics | null>(null)
const loading = ref(true)
const error = ref('')

async function load() {
  if (!eventId.value) return
  loading.value = true
  error.value = ''
  try {
    data.value = await analyticsService.getAnalytics(eventId.value)
  } catch (e) {
    error.value = errorMessage(e)
  } finally {
    loading.value = false
  }
}

onMounted(load)

// heatmap ต่อ stand — สร้างกริดจาก (row,col) สูงสุด แล้วลงสีตามจำนวนครั้งเปลี่ยน
interface HeatGrid {
  standId: number
  rows: number
  cols: number
  max: number
  cell: Map<string, number>
}
const heatGrids = computed<HeatGrid[]>(() => {
  const byStand = new Map<number, SeatComplexity[]>()
  for (const c of data.value?.seat_complexity ?? []) {
    const arr = byStand.get(c.stand_id) ?? []
    arr.push(c)
    byStand.set(c.stand_id, arr)
  }
  const grids: HeatGrid[] = []
  for (const [standId, cells] of byStand) {
    const rows = Math.max(...cells.map((c) => c.row)) + 1
    const cols = Math.max(...cells.map((c) => c.col)) + 1
    const max = Math.max(1, ...cells.map((c) => c.changes))
    const map = new Map<string, number>()
    for (const c of cells) map.set(`${c.row},${c.col}`, c.changes)
    grids.push({ standId, rows, cols, max, cell: map })
  }
  return grids
})

function heatAt(g: HeatGrid, r: number, c: number): number {
  return g.cell.get(`${r},${c}`) ?? 0
}
function heatOpacity(g: HeatGrid, r: number, c: number): number {
  const v = heatAt(g, r, c)
  if (!v) return 0
  return 0.15 + 0.85 * (v / g.max)
}

const propName = computed(() => {
  const m: Record<number, string> = {}
  for (const p of data.value?.props ?? []) m[p.id] = p.name
  return m
})
function nameOf(id: number): string {
  return propName.value[id] ?? `#${id}`
}
</script>

<template>
  <div>
    <div class="mb-5">
      <h2 class="text-title-l font-bold text-ink-1">วิเคราะห์ & โลจิสติกส์</h2>
      <p class="mt-0.5 text-sm text-ink-2">คำนวณจากเฟรมจริงทั้งงาน — อุปกรณ์, จุดเปลี่ยนไม่ทัน, ความพร้อม</p>
    </div>

    <p v-if="error" class="mb-4 rounded-control border border-danger/30 bg-danger-soft px-3 py-2 text-caption text-danger">{{ error }}</p>

    <div v-if="loading" class="space-y-3">
      <div v-for="n in 3" :key="n" class="h-24 rounded-card border border-line bg-surface skeleton-shimmer" />
    </div>

    <AppEmptyState v-else-if="!data" icon="bi-graph-up" title="ไม่มีข้อมูล" description="ยังไม่มี section/เฟรมให้วิเคราะห์" />

    <div v-else class="grid gap-4">
      <!-- readiness -->
      <AppCard :padded="true">
        <div class="mb-1 flex items-center justify-between">
          <h3 class="font-display text-title-m font-bold">ความพร้อมการผูกที่นั่ง</h3>
          <span class="text-title-m font-bold tabular-nums text-brand">{{ data.readiness.percent }}%</span>
        </div>
        <div class="h-2 overflow-hidden rounded-full bg-canvas">
          <div class="h-full bg-brand" :style="{ width: `${data.readiness.percent}%` }" />
        </div>
        <p class="mt-1 text-caption text-ink-2">
          ผูกแล้ว {{ data.readiness.assigned }} / {{ data.readiness.total_seats }} ที่นั่ง
        </p>
      </AppCard>

      <!-- impossible swaps -->
      <AppCard :padded="true">
        <h3 class="mb-2 font-display text-title-m font-bold">
          จุดเปลี่ยนอุปกรณ์ไม่ทัน
          <span class="ml-1 rounded-full bg-warn-soft px-2 py-0.5 text-caption text-warn">{{ data.impossible_swaps.length }}</span>
        </h3>
        <p v-if="data.impossible_swaps.length === 0" class="text-caption text-ok-strong">✓ ไม่พบจุดเสี่ยง</p>
        <ul v-else class="space-y-1 text-caption">
          <li v-for="(sw, i) in data.impossible_swaps.slice(0, 20)" :key="i" class="flex items-center gap-2">
            <span class="rounded bg-canvas px-1.5 py-0.5 font-bold">{{ sw.label }}</span>
            <span class="text-ink-2">{{ sw.from.map(nameOf).join('/') }} → {{ sw.to.map(nameOf).join('/') }}</span>
            <span class="ml-auto text-warn tabular-nums">{{ sw.duration_ms }} ms</span>
          </li>
        </ul>
      </AppCard>

      <!-- inventory -->
      <AppCard :padded="true">
        <h3 class="mb-2 font-display text-title-m font-bold">ยอดอุปกรณ์ (คำนวณทั้งงาน)</h3>
        <div class="overflow-x-auto">
          <table class="w-full text-sm">
            <thead class="text-left text-caption text-ink-3">
              <tr>
                <th class="py-1">อุปกรณ์</th>
                <th class="py-1 text-right">ใช้รวม</th>
                <th class="py-1 text-right">พร้อมกันสูงสุด</th>
                <th class="py-1 text-right">ควรสั่ง (+10%)</th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="p in data.props" :key="p.id" class="border-t border-line">
                <td class="py-1.5">
                  <span class="inline-flex items-center gap-1.5">
                    <span class="h-3.5 w-3.5 rounded-full border border-line" :style="p.color_hex ? { backgroundColor: p.color_hex } : {}" />
                    {{ p.name }}
                  </span>
                </td>
                <td class="py-1.5 text-right tabular-nums">{{ p.total_uses }}</td>
                <td class="py-1.5 text-right tabular-nums">{{ p.max_simultaneous }}</td>
                <td class="py-1.5 text-right font-bold tabular-nums">{{ p.suggested_order }}</td>
              </tr>
            </tbody>
          </table>
        </div>
      </AppCard>

      <!-- heatmap -->
      <AppCard v-if="heatGrids.length" :padded="true">
        <h3 class="mb-2 font-display text-title-m font-bold">แผนที่ความยาก (จำนวนครั้งเปลี่ยนอุปกรณ์)</h3>
        <div v-for="g in heatGrids" :key="g.standId" class="mb-3">
          <div
            class="mx-auto grid gap-0.5"
            :style="{ gridTemplateColumns: `repeat(${g.cols}, minmax(0, 1fr))`, maxWidth: '520px' }"
          >
            <template v-for="r in g.rows" :key="r">
              <div
                v-for="c in g.cols"
                :key="`${r}-${c}`"
                class="aspect-square rounded-[2px] bg-brand"
                :style="{ opacity: heatOpacity(g, r - 1, c - 1) || 0.06 }"
                :title="`แถว ${r} หลัก ${c}: ${heatAt(g, r - 1, c - 1)} ครั้ง`"
              />
            </template>
          </div>
        </div>
      </AppCard>

      <!-- packing -->
      <AppCard :padded="true">
        <h3 class="mb-2 font-display text-title-m font-bold">ใบจัดอุปกรณ์รายที่นั่ง</h3>
        <div class="max-h-80 space-y-1 overflow-y-auto text-caption">
          <div v-for="s in data.seat_packing" :key="`${s.stand_id}-${s.row}-${s.col}`" class="flex items-center gap-2 border-b border-line py-1">
            <span class="w-12 shrink-0 font-bold">{{ s.label }}</span>
            <span class="flex flex-wrap gap-1">
              <span v-for="pid in s.props" :key="pid" class="rounded-full bg-canvas px-2 py-0.5">{{ nameOf(pid) }}</span>
            </span>
          </div>
        </div>
      </AppCard>
    </div>
  </div>
</template>
