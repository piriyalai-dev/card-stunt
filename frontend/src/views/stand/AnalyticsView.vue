<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { RouterLink, useRoute } from 'vue-router'
import LayoutBar from '@/components/stand/LayoutBar.vue'
import StageButton from '@/components/stand/StageButton.vue'
import StagePanel from '@/components/stand/StagePanel.vue'
import StageTabs, { type StageTabItem } from '@/components/stand/StageTabs.vue'
import { useRehearsalWorkspace } from '@/composables/stand/useRehearsalWorkspace'
import {
  colIndices,
  label,
  rowIndices,
  rowLabel,
  saveEquipment,
  type ItemKind,
  type Kit,
} from '@/services/stand/rehearsal'

const route = useRoute()
const projectId = Number(route.params.projectId)
const ws = useRehearsalWorkspace(projectId)

type EquipmentTab = 'catalog' | 'assign' | 'packing'
const activeTab = ref<EquipmentTab>('catalog')
const tabItems: StageTabItem[] = [
  { key: 'catalog', label: 'ชนิดอุปกรณ์', icon: 'bi-tags' },
  { key: 'assign', label: 'จัดอุปกรณ์ประจำที่นั่ง', icon: 'bi-grid-3x3-gap' },
  { key: 'packing', label: 'สรุปจำนวนและจัดของ', icon: 'bi-box-seam' },
]

// Equipment catalog CRUD state
const editingItemName = ref<string | null>(null)
const gearName = ref('')
const gearKind = ref<ItemKind>('สองหน้า')
const faceFirst = ref('#00ff00')
const faceSecond = ref('#ffffff')
const showCustomHex = ref(false)
const PRESET_PROP_COLORS = ['#FFFFFF', '#D71932', '#EC4899', '#237A50', '#2563EB', '#FACC15', '#111827']

// Order buffer % (0..50, default 10)
const bufferPct = ref(10)

// Packing row filter ('all' or rowIndex string)
const selectedRowFilter = ref<string>('all')

onMounted(() => {
  const preferredLayout = Number(route.query.layout) || 0
  void ws.runAction(() => ws.ensureLoaded(false, preferredLayout))
})

const blockedSet = computed(
  () => new Set((ws.layout.value?.blocked_seats ?? []).map((s) => `${s.row},${s.col}`)),
)

const clampedBuffer = computed(() => Math.max(0, Math.min(50, Math.round(bufferPct.value || 0))))

// สรุปจำนวนอุปกรณ์ทั้งผังพร้อม Buffer % สำหรับเบิก/สั่งซื้อ
const inventorySummary = computed(() => {
  const counts: Record<
    string,
    {
      name: string
      kind: string
      total: number
      extra: number
      orderTotal: number
      states: Record<string, string>
    }
  > = {}
  const kit = ws.dashboard.value?.equipment
  if (!kit) return []
  for (const [name, def] of Object.entries(kit.items)) {
    counts[name] = { name, kind: def.kind, total: 0, extra: 0, orderTotal: 0, states: def.states }
  }
  for (const holdings of Object.values(kit.seats)) {
    for (const h of holdings) {
      if (counts[h.item]) counts[h.item]!.total += 1
    }
  }
  for (const entry of Object.values(counts)) {
    entry.orderTotal = Math.ceil((entry.total * (100 + clampedBuffer.value)) / 100)
    entry.extra = entry.orderTotal - entry.total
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
    const rowItemCounts: Record<string, number> = {}
    for (const s of seats) {
      for (const h of s.holdings) {
        rowItemCounts[h.item] = (rowItemCounts[h.item] ?? 0) + 1
      }
    }
    return {
      rowIndex: r,
      rowName: rowLabel(g, r),
      seats,
      rowItemSummary: Object.entries(rowItemCounts)
        .map(([itemName, qty]) => `${itemName} ${qty}`)
        .join(' · '),
    }
  })
})

const visiblePackingRows = computed(() => {
  if (selectedRowFilter.value === 'all') return packingByRow.value
  const target = Number(selectedRowFilter.value)
  return packingByRow.value.filter((g) => g.rowIndex === target)
})

async function persistKit(nextKit: Kit, successMsg: string) {
  if (!ws.layout.value || !ws.dashboard.value) return
  const eqVersion = ws.dashboard.value.equipment_version ?? ws.dashboard.value.version
  await saveEquipment(ws.layout.value.id, eqVersion, nextKit)
  await ws.refreshDashboard()
  ws.statusMsg.value = successMsg
}

function resetCatalogForm() {
  editingItemName.value = null
  gearName.value = ''
  gearKind.value = 'สองหน้า'
  faceFirst.value = '#00ff00'
  faceSecond.value = '#ffffff'
}

function itemIsHeldBySeats(itemName: string): boolean {
  if (!ws.dashboard.value) return false
  return Object.values(ws.dashboard.value.equipment.seats).some((list) =>
    list.some((h) => h.item === itemName),
  )
}

async function handleDefineItem() {
  if (!ws.canEditRehearsal.value) throw new Error('ไม่มีสิทธิ์แก้ไขคลังอุปกรณ์ในสถานะงานนี้')
  const name = gearName.value.trim()
  if (!name) throw new Error('กรุณาใส่ชื่ออุปกรณ์')
  if (!ws.dashboard.value) return
  const next: Kit = JSON.parse(JSON.stringify(ws.dashboard.value.equipment))
  const editing = editingItemName.value
  const existing = editing ? next.items[editing] : undefined

  if (editing && existing) {
    const held = itemIsHeldBySeats(editing)
    if (held && (name !== editing || existing.kind !== gearKind.value)) {
      throw new Error(
        `ยังมีที่นั่งถือ "${editing}" อยู่ จึงไม่สามารถเปลี่ยนชื่อหรือชนิดได้ (แก้ไขเฉพาะสีได้ หรือถอนออกจากที่นั่งก่อน)`,
      )
    }
    if (name !== editing && next.items[name]) {
      throw new Error(`มีอุปกรณ์ชื่อ "${name}" อยู่แล้ว`)
    }
    // Preserve existing state keys when kind is unchanged so song cue references remain intact
    const states: Record<string, string> =
      existing.kind === gearKind.value
        ? (() => {
            const keys = Object.keys(existing.states)
            const out: Record<string, string> = {}
            if (keys[0]) out[keys[0]] = faceFirst.value
            if (keys[1]) out[keys[1]] = faceSecond.value
            return Object.keys(out).length ? out : { หน้า: faceFirst.value }
          })()
        : gearKind.value === 'เปิดปิด'
          ? { ปิด: faceFirst.value, เปิด: faceSecond.value }
          : gearKind.value === 'สองหน้า'
            ? { หน้า: faceFirst.value, หลัง: faceSecond.value }
            : { หน้า: faceFirst.value }

    if (name !== editing) {
      delete next.items[editing]
    }
    next.items[name] = { kind: gearKind.value, states }
    await persistKit(next, `อัปเดตอุปกรณ์ "${name}" แล้ว`)
    resetCatalogForm()
    return
  }

  const states: Record<string, string> =
    gearKind.value === 'เปิดปิด'
      ? { ปิด: faceFirst.value, เปิด: faceSecond.value }
      : gearKind.value === 'สองหน้า'
        ? { หน้า: faceFirst.value, หลัง: faceSecond.value }
        : { หน้า: faceFirst.value }
  next.items[name] = { kind: gearKind.value, states }
  await persistKit(next, `บันทึกอุปกรณ์ "${name}" แล้ว`)
  resetCatalogForm()
}

function editExistingItem(name: string) {
  const def = ws.dashboard.value?.equipment.items[name]
  if (!def) return
  editingItemName.value = name
  gearName.value = name
  gearKind.value = (def.kind as ItemKind) || 'สองหน้า'
  const cols = Object.values(def.states)
  faceFirst.value = cols[0] || '#00ff00'
  faceSecond.value = cols[1] || '#ffffff'
}

async function handleDeleteItem(name: string) {
  if (!ws.canEditRehearsal.value) throw new Error('ไม่มีสิทธิ์ลบอุปกรณ์ในสถานะงานนี้')
  if (!ws.dashboard.value) return
  const inUse = Object.values(ws.dashboard.value.equipment.seats).some((list) =>
    list.some((h) => h.item === name),
  )
  if (inUse) throw new Error(`ยังมีที่นั่งถือ "${name}" อยู่ กรุณาถอนออกจากผังก่อน`)
  const next: Kit = JSON.parse(JSON.stringify(ws.dashboard.value.equipment))
  delete next.items[name]
  await persistKit(next, `ลบอุปกรณ์ "${name}" แล้ว`)
}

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
        :can-create-layout="ws.canManageDesign.value"
        @select-layout="(id) => ws.runAction(() => ws.selectLayout(id))"
        @create-layout="(p) => ws.runAction(() => ws.addLayout(p).then(() => {}))"
      />
    </div>

    <template v-if="ws.layout.value && ws.dashboard.value">
      <div class="av-no-print">
        <StageTabs v-model="activeTab" :items="tabItems" />
      </div>

      <!-- Tab 1: Equipment Catalog CRUD -->
      <StagePanel
        v-show="activeTab === 'catalog'"
        class="av-no-print"
        title="คลังชนิดอุปกรณ์ของผัง"
        meta="กำหนดชื่อ ชนิด และสีแต่ละหน้าของอุปกรณ์ (หลังบันทึกสามารถแจกประจำที่นั่งได้ทันที)"
      >
        <template #actions>
          <StageButton variant="outline" size="sm" @click="activeTab = 'assign'">
            <i class="bi bi-grid-3x3-gap" aria-hidden="true" /> จัดอุปกรณ์ประจำที่นั่ง →
          </StageButton>
        </template>
        <div v-if="!ws.canEditRehearsal.value" class="av-readonly">
          สถานะงานปัจจุบันไม่อนุญาตให้แก้ไขคลังอุปกรณ์ (อ่านและพิมพ์ได้อย่างเดียว)
        </div>

        <div class="av-form">
          <label class="av-field">
            <span>ชื่ออุปกรณ์</span>
            <input
              v-model="gearName"
              type="text"
              placeholder="เช่น เพลทเขียว-ขาว, ป้ายเปิด"
              :disabled="!ws.canEditRehearsal.value"
            />
          </label>
          <label class="av-field">
            <span>ชนิด</span>
            <select v-model="gearKind" :disabled="!ws.canEditRehearsal.value">
              <option value="หน้าเดียว">หน้าเดียว</option>
              <option value="สองหน้า">สองหน้า (พลิกหน้า-หลัง)</option>
              <option value="เปิดปิด">เปิดปิด (ปิด-เปิด)</option>
            </select>
          </label>
          <div class="av-field">
            <span>{{ gearKind === 'เปิดปิด' ? 'สีตอนปิด' : 'สีหน้าแรก' }}</span>
            <div class="av-color-row">
              <button
                v-for="hex in PRESET_PROP_COLORS"
                :key="`f1-${hex}`"
                type="button"
                class="av-preset-dot"
                :class="{ 'av-preset-dot--on': faceFirst.toUpperCase() === hex }"
                :style="{ backgroundColor: hex }"
                :disabled="!ws.canEditRehearsal.value"
                :aria-label="`เลือกสีหน้าแรก ${hex}`"
                @click="faceFirst = hex"
              />
              <input v-model="faceFirst" type="color" class="av-color" :disabled="!ws.canEditRehearsal.value" />
              <input v-if="showCustomHex" v-model="faceFirst" type="text" class="av-hex" :disabled="!ws.canEditRehearsal.value" />
            </div>
          </div>
          <div v-if="gearKind !== 'หน้าเดียว'" class="av-field">
            <span>{{ gearKind === 'เปิดปิด' ? 'สีตอนเปิด' : 'สีหน้าหลัง' }}</span>
            <div class="av-color-row">
              <button
                v-for="hex in PRESET_PROP_COLORS"
                :key="`f2-${hex}`"
                type="button"
                class="av-preset-dot"
                :class="{ 'av-preset-dot--on': faceSecond.toUpperCase() === hex }"
                :style="{ backgroundColor: hex }"
                :disabled="!ws.canEditRehearsal.value"
                :aria-label="`เลือกสีหน้าหลัง ${hex}`"
                @click="faceSecond = hex"
              />
              <input v-model="faceSecond" type="color" class="av-color" :disabled="!ws.canEditRehearsal.value" />
              <input v-if="showCustomHex" v-model="faceSecond" type="text" class="av-hex" :disabled="!ws.canEditRehearsal.value" />
            </div>
          </div>
          <StageButton
            :disabled="!ws.canEditRehearsal.value || ws.busy.value"
            @click="ws.runAction(handleDefineItem)"
          >
            {{ editingItemName ? 'บันทึกการแก้ไข' : 'บันทึกชนิดอุปกรณ์' }}
          </StageButton>
          <StageButton
            variant="ghost"
            size="sm"
            @click="showCustomHex = !showCustomHex"
          >
            {{ showCustomHex ? 'ซ่อนรหัสสี' : 'รหัสสีขั้นสูง' }}
          </StageButton>
          <StageButton
            v-if="editingItemName"
            variant="ghost"
            size="sm"
            :disabled="ws.busy.value"
            @click="resetCatalogForm"
          >
            ยกเลิก
          </StageButton>
        </div>

        <div v-if="inventorySummary.length" class="av-cards" style="margin-top: 14px">
          <div v-for="item in inventorySummary" :key="`cat-${item.name}`" class="av-card">
            <div class="av-card-top">
              <strong>{{ item.name }}</strong>
              <div class="av-card-actions av-no-print">
                <span class="av-kind">{{ item.kind }}</span>
                <button
                  v-if="ws.canEditRehearsal.value"
                  type="button"
                  class="st-btn st-btn--ghost st-btn--sm"
                  :aria-label="`แก้ไขอุปกรณ์ ${item.name}`"
                  @click="editExistingItem(item.name)"
                >
                  แก้
                </button>
                <button
                  v-if="ws.canEditRehearsal.value"
                  type="button"
                  class="st-btn st-btn--ghost st-btn--sm"
                  :aria-label="`ลบอุปกรณ์ ${item.name}`"
                  @click="ws.runAction(() => handleDeleteItem(item.name))"
                >
                  ×
                </button>
              </div>
            </div>
            <div class="av-breakdown">แจกแล้ว {{ item.total }} ที่นั่ง</div>
            <div class="av-swatches">
              <span v-for="(col, face) in item.states" :key="face" class="av-face">
                <span class="av-dot" :style="{ backgroundColor: col }" />
                {{ face }}
              </span>
            </div>
          </div>
        </div>
      </StagePanel>

      <!-- Tab 2: Seat Equipment Assignment Link -->
      <StagePanel
        v-show="activeTab === 'assign'"
        class="av-no-print"
        title="จัดอุปกรณ์ประจำที่นั่งบนผัง"
        meta="กำหนดว่าแต่ละที่นั่งถืออุปกรณ์ใดในมือซ้าย มือขวา หรือสองมือ"
      >
        <p class="av-assign-note">
          คลังปัจจุบันมี <strong>{{ Object.keys(ws.dashboard.value.equipment.items).length }}</strong> ชนิดอุปกรณ์ ·
          แจกอุปกรณ์แล้ว <strong>{{ Object.values(ws.dashboard.value.equipment.seats).filter((l) => l.length > 0).length }}</strong> ที่นั่ง
        </p>
        <RouterLink
          :to="{ path: `/stand/${projectId}/stand`, query: { mode: 'equipment' } }"
          class="st-btn st-btn--solid"
        >
          <i class="bi bi-grid-3x3-gap" aria-hidden="true" /> เปิดผังจัดอุปกรณ์ประจำที่นั่ง →
        </RouterLink>
      </StagePanel>

      <!-- Section 2 (Tab 3): Order Summary with Buffer % -->
      <StagePanel
        v-show="activeTab === 'packing'"
        class="av-printable"
        title="สรุปยอดสั่งซื้ออุปกรณ์ (พร้อมเผื่อสำรอง)"
        :meta="`${ws.layout.value.name} (${ws.layout.value.rows}×${ws.layout.value.cols}) · เผื่อสำรอง ${clampedBuffer}%`"
      >
        <template #actions>
          <div class="av-header-tools av-no-print">
            <label class="av-buffer-ctl">
              <span>เผื่อสำรอง (Buffer %)</span>
              <input v-model.number="bufferPct" type="range" min="0" max="50" step="1" />
              <input
                v-model.number="bufferPct"
                type="number"
                min="0"
                max="50"
                class="av-buffer-num"
                aria-label="เปอร์เซ็นต์เผื่อสำรอง"
              />
              <span>%</span>
            </label>
            <StageButton variant="outline" size="sm" @click="printPacking">
              <i class="bi bi-printer" aria-hidden="true" /> พิมพ์รายการจัดของ
            </StageButton>
          </div>
        </template>

        <div v-if="inventorySummary.length" class="av-cards">
          <div v-for="item in inventorySummary" :key="item.name" class="av-card">
            <div class="av-card-top">
              <strong>{{ item.name }}</strong>
              <div class="av-card-actions av-no-print">
                <span class="av-kind">{{ item.kind }}</span>
                <button
                  v-if="ws.canEditRehearsal.value"
                  type="button"
                  class="st-btn st-btn--ghost st-btn--sm"
                  :aria-label="`แก้ไขอุปกรณ์ ${item.name}`"
                  @click="editExistingItem(item.name)"
                >
                  แก้
                </button>
                <button
                  v-if="ws.canEditRehearsal.value"
                  type="button"
                  class="st-btn st-btn--ghost st-btn--sm"
                  :aria-label="`ลบอุปกรณ์ ${item.name}`"
                  @click="ws.runAction(() => handleDeleteItem(item.name))"
                >
                  ×
                </button>
              </div>
            </div>

            <div class="av-total">{{ item.orderTotal }} ชิ้น</div>
            <div class="av-breakdown">
              ใช้งานจริง {{ item.total }} ชิ้น · เผื่อสำรอง +{{ item.extra }} ชิ้น
            </div>

            <div class="av-swatches">
              <span v-for="(col, face) in item.states" :key="face" class="av-face">
                <span class="av-dot" :style="{ backgroundColor: col }" />
                {{ face }}
              </span>
            </div>
          </div>
        </div>
        <p v-else class="av-empty">ยังไม่มีการกำหนดอุปกรณ์ในผังนี้</p>
      </StagePanel>

      <!-- Section 3 (Tab 3): Packing List by Row -->
      <StagePanel
        v-show="activeTab === 'packing'"
        class="av-printable"
        title="รายการจัดของประจำที่นั่ง (แยกตามแถว)"
        meta="ใช้สำหรับทีมจัดของวางประจำแต่ละที่นั่งก่อนเริ่มซ้อม"
      >
        <template #actions>
          <label class="av-row-filter av-no-print">
            <span>กรองแถว</span>
            <select v-model="selectedRowFilter">
              <option value="all">ทุกแถว ({{ packingByRow.length }})</option>
              <option v-for="g in packingByRow" :key="g.rowIndex" :value="String(g.rowIndex)">
                แถว {{ g.rowName }}
              </option>
            </select>
          </label>
        </template>

        <div v-for="group in visiblePackingRows" :key="group.rowIndex" class="av-row-block">
          <div class="av-row-title">
            <span>แถว {{ group.rowName }}</span>
            <span v-if="group.rowItemSummary" class="av-row-sum">{{ group.rowItemSummary }}</span>
          </div>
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
.av-assign-note {
  margin-bottom: 12px;
  font-size: 13px;
  color: var(--st-text-2);
}
.av-preset-dot {
  width: 22px;
  height: 22px;
  border-radius: 5px;
  border: 1px solid var(--st-white-cell-line);
  cursor: pointer;
}
.av-preset-dot--on {
  outline: 2px solid var(--st-selection);
  outline-offset: 1px;
}
.av-readonly {
  margin-bottom: 10px;
  padding: 8px 10px;
  border-radius: 8px;
  background: var(--st-panel-2);
  font-size: 12px;
  color: var(--st-text-2);
}
.av-form {
  display: flex;
  flex-wrap: wrap;
  align-items: flex-end;
  gap: 10px;
}
.av-field {
  display: grid;
  gap: 4px;
  font-size: 12px;
  color: var(--st-text-2);
}
.av-field input[type='text'],
.av-field select {
  padding: 6px 10px;
  min-width: 140px;
  font-size: 13px;
}
.av-color-row {
  display: inline-flex;
  align-items: center;
  gap: 6px;
}
.av-color {
  width: 34px;
  height: 32px;
  padding: 2px;
}
.av-hex {
  width: 88px !important;
  min-width: 88px !important;
  font-family: 'JetBrains Mono', monospace;
}
.av-header-tools {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 10px;
}
.av-buffer-ctl,
.av-row-filter {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  font-size: 12px;
  color: var(--st-text-2);
}
.av-buffer-num {
  width: 56px;
  padding: 4px 6px;
  font-family: 'JetBrains Mono', monospace;
  font-size: 12px;
}
.av-cards {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(220px, 1fr));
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
.av-card-actions {
  display: inline-flex;
  align-items: center;
  gap: 4px;
}
.av-kind {
  font-size: 11px;
  color: var(--st-text-2);
}
.av-total {
  font-family: 'JetBrains Mono', monospace;
  font-variant-numeric: tabular-nums;
  font-size: 22px;
  font-weight: 700;
}
.av-breakdown {
  font-size: 12px;
  color: var(--st-text-2);
  font-variant-numeric: tabular-nums;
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
  display: flex;
  flex-wrap: wrap;
  justify-content: space-between;
  align-items: center;
  gap: 8px;
  font-size: 14px;
  font-weight: 700;
  margin: 0 0 6px;
  padding: 4px 8px;
  background: var(--st-panel-2);
  border-radius: 4px;
}
.av-row-sum {
  font-size: 12px;
  font-weight: 500;
  color: var(--st-text-2);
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
  :global(.st-mobile-top),
  :global(.st-bottom-nav) {
    display: none !important;
  }
  .av-printable {
    border: 0 !important;
    box-shadow: none !important;
  }
}
</style>
