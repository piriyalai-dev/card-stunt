<script setup lang="ts">
/**
 * 👕 สรุปไซส์เสื้อรายระดับชั้น — เลือกชั้น → จำนวนคนต่อไซส์ + สรุปตามห้อง
 * (backend นับจาก PIRIvoice + entry ของ event; 'ไม่ระบุ' = ยังไม่กรอก)
 */
import { computed, onMounted, ref, watch } from 'vue'
import { useRouter } from 'vue-router'
import AppButton from '@/components/ui/AppButton.vue'
import AppCard from '@/components/ui/AppCard.vue'
import AppEmptyState from '@/components/ui/AppEmptyState.vue'
import { errorMessage, naturalSortBy } from '@/lib/format'
import { formatSizeLabel } from '@/lib/shirtSizes'
import { listLevels } from '@/services/pirivoiceUsers'
import { fetchShirtSizeSummary } from '@/services/shirtSizes'
import { useAuthStore } from '@/stores/auth'
import type { ShirtSizeRoomSummary, ShirtSizeSummary } from '@/types/domain'

const props = defineProps<{ eventId: number }>()

const router = useRouter()
const authStore = useAuthStore()
const canManage = computed(() => authStore.hasPermission('MANAGE_ROSTERS'))
const canExport = computed(() => authStore.hasPermission('EXPORT'))

const levels = ref<string[]>([])
const selectedLevel = ref<string | null>(null)
const summary = ref<ShirtSizeSummary | null>(null)
const loading = ref(true)
const error = ref('')

const sortedLevels = computed(() => naturalSortBy(levels.value, (l) => l))
const totalCounts = computed(() => {
  const map = new Map<number, number>()
  for (const item of summary.value?.totals.counts ?? []) {
    map.set(item.size_id, item.count)
  }
  return map
})

function roomCount(room: ShirtSizeRoomSummary, sizeId: number): number {
  return room.counts.find((item) => item.size_id === sizeId)?.count ?? 0
}

async function loadSummary(level: string): Promise<void> {
  loading.value = true
  error.value = ''
  try {
    const result = await fetchShirtSizeSummary(props.eventId, level)
    if (selectedLevel.value !== level) return
    summary.value = result
  } catch (e) {
    if (selectedLevel.value === level) {
      summary.value = null
      error.value = errorMessage(e)
    }
  } finally {
    if (selectedLevel.value === level) loading.value = false
  }
}

function selectLevel(level: string): void {
  if (!level || level === selectedLevel.value) return
  selectedLevel.value = level
  summary.value = null
  void loadSummary(level)
}

async function init(): Promise<void> {
  loading.value = true
  error.value = ''
  try {
    const list = await listLevels()
    levels.value = list
    const first = naturalSortBy(list, (level) => level)[0] ?? null
    selectedLevel.value = first
    if (first) await loadSummary(first)
    else loading.value = false
  } catch (e) {
    error.value = errorMessage(e)
    loading.value = false
  }
}

watch(() => props.eventId, () => {
  void init()
})

function goExportAll(): void {
  void router.push({
    name: 'event-exports',
    params: { eventId: props.eventId },
    hash: '#shirt-sizes-export',
  })
}

onMounted(init)
</script>

<template>
  <div class="space-y-4">
    <p v-if="error" class="rounded-control border border-danger/30 bg-danger-soft px-3 py-2 text-caption text-danger">
      {{ error }}
    </p>

    <section class="rounded-card border border-line bg-surface p-3.5">
      <div class="flex flex-wrap items-center justify-between gap-2">
        <div class="flex flex-wrap gap-1.5">
          <button
            v-for="level in sortedLevels"
            :key="level"
            type="button"
            class="min-h-10 rounded-control px-3 text-sm font-semibold transition-colors"
            :class="selectedLevel === level ? 'bg-brand text-white' : 'bg-canvas text-ink-2 hover:bg-brand-tint hover:text-brand'"
            @click="selectLevel(level)"
          >
            {{ level }}
          </button>
        </div>
        <div class="flex flex-wrap items-center gap-2">
          <AppButton
            v-if="canExport"
            size="sm"
            variant="secondary"
            @click="goExportAll"
          >
            <template #icon><i class="bi bi-file-earmark-excel" aria-hidden="true" /></template>
            Export ไซส์ทั้งงาน
          </AppButton>
          <AppButton
            v-if="canManage"
            size="sm"
            variant="secondary"
            :to="{ name: 'admin-shirt-sizes' }"
          >
            <template #icon><i class="bi bi-rulers" aria-hidden="true" /></template>
            จัดการชุดไซส์
          </AppButton>
        </div>
      </div>
    </section>

    <div v-if="loading" class="h-44 rounded-card border border-line bg-surface skeleton-shimmer" />

    <AppEmptyState
      v-else-if="!error && !summary"
      icon="bi-rulers"
      title="ยังไม่มีข้อมูลสรุป"
      description="เลือกระดับชั้นหรือลองใหม่อีกครั้ง"
    />

    <AppEmptyState
      v-else-if="summary && summary.set === null"
      icon="bi-rulers"
      title="ยังไม่มีชุดไซส์"
      description="สร้างชุดไซส์ก่อน แล้วกลับมากรอกไซส์รายคนในแท็บตำแหน่ง/ฝ่ายรายห้อง"
    >
      <AppButton v-if="canManage" size="sm" :to="{ name: 'admin-shirt-sizes' }">
        ไปตั้งค่าชุดไซส์
      </AppButton>
    </AppEmptyState>

    <AppEmptyState
      v-else-if="summary && summary.totals.total === 0"
      icon="bi-people"
      title="ไม่พบนักเรียนในระดับนี้"
      description="ตรวจสอบข้อมูลรายชื่อในระบบ PIRIvoice"
    />

    <template v-else-if="summary">
      <AppCard :padded="true" class="space-y-3">
        <div class="flex flex-wrap items-start justify-between gap-2 border-b border-line pb-3">
          <div>
            <h3 class="font-display text-title-m font-bold text-ink-1">
              สรุปไซส์เสื้อ — {{ summary.level }}
            </h3>
            <p class="mt-0.5 text-caption text-ink-2">
              ชุด: {{ summary.set?.name ?? '—' }} · นักเรียน {{ summary.totals.total }} คน
            </p>
          </div>
          <span class="text-caption text-ink-3">
            ไม่ระบุ {{ summary.totals.unspecified }} คน
          </span>
        </div>

        <div class="overflow-x-auto">
          <table class="w-full min-w-[320px] text-left text-sm">
            <thead class="border-b border-line text-caption text-ink-2">
              <tr>
                <th class="py-2 pr-3 font-semibold">ไซส์</th>
                <th class="py-2 pr-3 font-semibold">ขนาด</th>
                <th class="py-2 text-right font-semibold">จำนวน (คน)</th>
              </tr>
            </thead>
            <tbody class="divide-y divide-line">
              <tr v-for="size in summary.sizes" :key="size.id">
                <td class="py-2.5 pr-3 font-semibold text-ink-1">{{ size.label }}</td>
                <td class="py-2.5 pr-3 tabular-nums text-ink-2">{{ size.size_value || '—' }}</td>
                <td class="py-2.5 text-right tabular-nums text-ink-1">
                  {{ totalCounts.get(size.id) ?? 0 }}
                </td>
              </tr>
              <tr class="bg-canvas">
                <td class="py-2.5 pr-3 font-semibold text-ink-2">ไม่ระบุ</td>
                <td class="py-2.5 pr-3 text-ink-3">—</td>
                <td class="py-2.5 text-right tabular-nums font-semibold text-ink-2">
                  {{ summary.totals.unspecified }}
                </td>
              </tr>
              <tr class="bg-brand-tint">
                <td class="py-2.5 pr-3 font-bold text-brand">รวม</td>
                <td class="py-2.5 pr-3 text-ink-2" />
                <td class="py-2.5 text-right tabular-nums font-bold text-brand">
                  {{ summary.totals.total }}
                </td>
              </tr>
            </tbody>
          </table>
        </div>
      </AppCard>

      <AppCard :padded="true" class="space-y-3">
        <h3 class="font-display text-title-m font-bold text-ink-1">สรุปตามห้อง</h3>
        <div class="overflow-x-auto">
          <table class="w-full min-w-[560px] text-left text-sm">
            <thead class="border-b border-line text-caption text-ink-2">
              <tr>
                <th class="py-2 pr-3 font-semibold">ห้อง</th>
                <th
                  v-for="size in summary.sizes"
                  :key="`h-${size.id}`"
                  class="py-2 pr-3 text-right font-semibold"
                >
                  {{ formatSizeLabel(size) }}
                </th>
                <th class="py-2 pr-3 text-right font-semibold">ไม่ระบุ</th>
                <th class="py-2 text-right font-semibold">รวม</th>
              </tr>
            </thead>
            <tbody class="divide-y divide-line">
              <tr v-for="room in summary.rooms" :key="room.room_code">
                <td class="py-2.5 pr-3 font-semibold text-ink-1">{{ room.room_code }}</td>
                <td
                  v-for="size in summary.sizes"
                  :key="`${room.room_code}-${size.id}`"
                  class="py-2.5 pr-3 text-right tabular-nums text-ink-2"
                >
                  {{ roomCount(room, size.id) }}
                </td>
                <td class="py-2.5 pr-3 text-right tabular-nums text-ink-3">
                  {{ room.unspecified }}
                </td>
                <td class="py-2.5 text-right tabular-nums font-semibold text-ink-1">
                  {{ room.total }}
                </td>
              </tr>
            </tbody>
          </table>
        </div>
      </AppCard>
    </template>
  </div>
</template>
