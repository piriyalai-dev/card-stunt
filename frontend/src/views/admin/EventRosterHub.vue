<script setup lang="ts">
/**
 * 👥 คนและที่นั่ง (Event Workspace Hub)
 *
 * รวมงานรายชื่อในงานไว้จุดเดียว:
 * 1. StandSeatTab: ค้นหาที่นั่ง + ผังย่อ + จัดคนในแสตน
 * 2. RoomPositionTab: กำหนดตำแหน่ง/ฝ่ายรายห้อง + สลับสำรอง
 * 3. สรุปไซส์เสื้อ / นำเข้าไฟล์ — เครื่องมือเสริม (query tab เดิมยังใช้ได้)
 * แท็บ "สถิติการเข้าใช้งาน" เปิดหน้า AttendanceView (route เดิม)
 */
import { computed, onMounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import PixelTitle from '@/components/pixel/PixelTitle.vue'
import RoomPositionTab from '@/components/roster/RoomPositionTab.vue'
import RosterImportTab from '@/components/roster/RosterImportTab.vue'
import ShirtSizeSummaryTab from '@/components/roster/ShirtSizeSummaryTab.vue'
import StandSeatTab from '@/components/roster/StandSeatTab.vue'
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

function openAttendance(): void {
  if (!event?.value) return
  void router.push({ name: 'event-attendance', params: { eventId: event.value.id } })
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
  <div v-if="event" class="pixel-ref rosterHub">
    <PixelTitle title="คนและที่นั่ง" />

    <p v-if="error" class="notice" role="alert">{{ error }}</p>

    <div class="rosterTabsRow">
      <div class="tabs" role="tablist" aria-label="หน้าคนและที่นั่ง">
        <button
          type="button"
          role="tab"
          :aria-selected="activeTab === 'seats'"
          @click="onTabChange('seats')"
        >
          ที่นั่ง
        </button>
        <button
          type="button"
          role="tab"
          :aria-selected="activeTab === 'rooms'"
          @click="onTabChange('rooms')"
        >
          รายห้อง
        </button>
        <button type="button" role="tab" aria-selected="false" @click="openAttendance">
          สถิติการเข้าใช้งาน
        </button>
      </div>
      <div class="rosterTools" role="tablist" aria-label="เครื่องมือรายชื่อ">
        <button
          type="button"
          role="tab"
          :aria-selected="activeTab === 'sizes'"
          @click="onTabChange('sizes')"
        >
          สรุปไซส์เสื้อ
        </button>
        <button
          v-if="canEdit"
          type="button"
          role="tab"
          :aria-selected="activeTab === 'import'"
          @click="onTabChange('import')"
        >
          นำเข้าไฟล์
        </button>
      </div>
    </div>

    <div v-if="loading" class="empty" role="status">กำลังโหลดข้อมูลแสตน…</div>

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

<style scoped>
.rosterHub {
  min-width: 0;
}
.rosterTabsRow {
  display: flex;
  align-items: flex-end;
  justify-content: space-between;
  flex-wrap: wrap;
  gap: 0 10px;
  border-bottom: 1px solid var(--line);
  margin: 0 0 15px;
}
.rosterTabsRow .tabs {
  border-bottom: 0;
  margin: 0;
  flex: 1;
  min-width: 0;
}
.rosterTools {
  display: flex;
  gap: 12px;
  padding-bottom: 5px;
}
.rosterTools button {
  background: none;
  border: 0;
  border-radius: 0;
  border-bottom: 3px solid transparent;
  padding: 5px 0;
  min-height: 48px;
  font-size: 13px;
  font-weight: 500;
  color: var(--muted);
}
.rosterTools button[aria-selected='true'] {
  color: var(--red);
  border-color: var(--red);
  font-weight: 600;
}
.rosterTools button:hover {
  background: none;
  color: var(--ink);
}
@media (max-width: 600px) {
  .rosterTabsRow {
    flex-direction: column;
    align-items: stretch;
    gap: 0;
  }
  .rosterTabsRow .tabs {
    width: 100%;
    overflow-x: auto;
  }
  .rosterTools {
    justify-content: flex-end;
    padding-bottom: 2px;
  }
  .rosterTools button {
    min-height: 48px;
    font-size: 12px;
  }
}
</style>
