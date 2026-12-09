<script setup lang="ts">
/**
 * 👥 ที่นั่ง & รายชื่อ (Event Workspace Hub)
 *
 * รวม 3 งานที่เกี่ยวกับรายชื่อในงานไว้จุดเดียวแบบไม่ซ้อนแท็บ:
 * 1. StandSeatTab: จัดที่นั่งแสตน (ผังหลัก Mini-Map + ตารางรายชื่อในแสตน)
 * 2. RoomPositionTab: กำหนดตำแหน่ง/ฝ่ายรายห้อง (Natural Sort) + สลับสำรอง
 * 3. RosterImportTab: นำเข้าไฟล์ CSV/XLSX
 */
import { computed, onMounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import AppTabs from '@/components/ui/AppTabs.vue'
import PageHeader from '@/components/ui/PageHeader.vue'
import RoomPositionTab from '@/components/roster/RoomPositionTab.vue'
import RosterImportTab from '@/components/roster/RosterImportTab.vue'
import ShirtSizeSummaryTab from '@/components/roster/ShirtSizeSummaryTab.vue'
import StandSeatTab from '@/components/roster/StandSeatTab.vue'
import type { AppTabOption } from '@/components/ui/types'
import { useEventContext } from '@/composables/eventContext'
import { errorMessage } from '@/lib/format'
import * as standsService from '@/services/stands'
import { useAuthStore } from '@/stores/auth'
import type { StandOut } from '@/types/domain'

type RosterTab = 'seats' | 'rooms' | 'sizes' | 'import'

const route = useRoute()
const router = useRouter()
const authStore = useAuthStore()
const ctx = useEventContext()
const event = ctx?.event

const stands = ref<StandOut[]>([])
const loading = ref(true)
const error = ref('')

const seatTabRef = ref<InstanceType<typeof StandSeatTab> | null>(null)
const roomTabRef = ref<InstanceType<typeof RoomPositionTab> | null>(null)

const canEdit = computed(() => authStore.hasPermission('MANAGE_ROSTERS'))

const tabs = computed<AppTabOption[]>(() => {
  const list: AppTabOption[] = [
    { key: 'seats', label: 'จัดที่นั่งแสตน' },
    { key: 'rooms', label: 'ตำแหน่ง/ฝ่ายรายห้อง' },
    { key: 'sizes', label: 'สรุปไซส์เสื้อ' },
  ]
  if (canEdit.value) {
    list.push({ key: 'import', label: 'นำเข้าไฟล์' })
  }
  return list
})

function resolveTab(raw: unknown): RosterTab {
  if (raw === 'rooms') return 'rooms'
  if (raw === 'sizes') return 'sizes'
  if (raw === 'import' && canEdit.value) return 'import'
  return 'seats'
}

const activeTab = ref<RosterTab>(resolveTab(route.query.tab))

watch(
  () => route.query.tab,
  (q) => {
    activeTab.value = resolveTab(q)
  },
)

function onTabChange(nextKey: string): void {
  const next = resolveTab(nextKey)
  activeTab.value = next
  void router.replace({
    query: { ...route.query, tab: next },
  })
}

async function loadStands(): Promise<void> {
  if (!event?.value) return
  loading.value = true
  error.value = ''
  try {
    stands.value = await standsService.listStands(event.value.id)
  } catch (e) {
    error.value = errorMessage(e)
  } finally {
    loading.value = false
  }
}

function onSeatsChanged(): void {
  void roomTabRef.value?.reloadState()
}

function onRoomsChanged(): void {
  void seatTabRef.value?.refreshActive()
}

function onImported(): void {
  void seatTabRef.value?.refreshActive()
  void roomTabRef.value?.reloadState()
  activeTab.value = 'seats'
  void router.replace({ query: { ...route.query, tab: 'seats' } })
}

watch(() => event?.value?.id, () => {
  void loadStands()
})

onMounted(loadStands)
</script>

<template>
  <div v-if="event" class="space-y-4">
    <PageHeader
      title="ที่นั่ง & รายชื่อ"
      :description="`${event.name} — จัดที่นั่งแสตน ตำแหน่ง/ฝ่ายรายห้อง และนำเข้าไฟล์รายชื่อ`"
    />

    <p v-if="error" class="rounded-control border border-danger/30 bg-danger-soft px-3 py-2 text-caption text-danger">
      {{ error }}
    </p>

    <AppTabs :tabs="tabs" :model-value="activeTab" @update:model-value="onTabChange" />

    <div v-if="loading" class="h-44 rounded-card border border-line bg-surface skeleton-shimmer" />

    <template v-else>
      <StandSeatTab
        v-if="activeTab === 'seats'"
        ref="seatTabRef"
        :event-id="event.id"
        :stands="stands"
        :can-edit="canEdit"
        @go-import="onTabChange('import')"
        @changed="onSeatsChanged"
      />

      <RoomPositionTab
        v-else-if="activeTab === 'rooms'"
        ref="roomTabRef"
        :event-id="event.id"
        :can-edit="canEdit"
        @changed="onRoomsChanged"
      />

      <ShirtSizeSummaryTab
        v-else-if="activeTab === 'sizes'"
        :event-id="event.id"
      />

      <RosterImportTab
        v-else-if="activeTab === 'import'"
        :event-id="event.id"
        :stands="stands"
        :can-edit="canEdit"
        @imported="onImported"
      />
    </template>
  </div>
</template>
