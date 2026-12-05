<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { useRoute } from 'vue-router'
import LayoutBar from '@/components/stand/LayoutBar.vue'
import RehearsalSeatGrid from '@/components/stand/RehearsalSeatGrid.vue'
import StageButton from '@/components/stand/StageButton.vue'
import StagePanel from '@/components/stand/StagePanel.vue'
import { useRehearsalWorkspace } from '@/composables/stand/useRehearsalWorkspace'
import { label, saveEquipment, type Hand, type ItemKind, type Kit } from '@/services/stand/rehearsal'

const route = useRoute()
const projectId = Number(route.params.projectId)
const ws = useRehearsalWorkspace(projectId)

const selected = ref<string[]>([])
const reverse = ref(false)
const inspectedSeat = ref('')

// ฟอร์มสร้างชนิดอุปกรณ์
const gearName = ref('')
const gearKind = ref<ItemKind>('สองหน้า')
const faceFirst = ref('#00ff00')
const faceSecond = ref('#ffffff')

// ฟอร์มแจกอุปกรณ์
const activeHand = ref<Hand>('ซ้าย')
const activeItem = ref('')

const hands: Hand[] = ['ซ้าย', 'ขวา', 'สองมือ']
const itemNames = computed(() => Object.keys(ws.dashboard.value?.equipment.items ?? {}))

const seatBadges = computed<Record<string, string>>(() => {
  const out: Record<string, string> = {}
  const seats = ws.dashboard.value?.equipment.seats ?? {}
  for (const [k, holdings] of Object.entries(seats)) {
    if (holdings.length) out[k] = `${holdings.length} ชิ้น`
  }
  return out
})

const inspectedHoldings = computed(() => {
  const key = inspectedSeat.value || selected.value[0] || ''
  if (!key || !ws.dashboard.value) return { key: '', items: [] as { item: string; hand: string; states: Record<string, string> }[] }
  const holdings = ws.dashboard.value.equipment.seats[key] ?? []
  return {
    key,
    items: holdings.map((h) => ({
      item: h.item,
      hand: h.hand,
      states: ws.dashboard.value?.equipment.items[h.item]?.states ?? {},
    })),
  }
})

onMounted(() => void ws.runAction(() => ws.ensureLoaded()))

async function persistKit(nextKit: Kit, successMsg: string) {
  if (!ws.layout.value || !ws.dashboard.value) return
  await saveEquipment(ws.layout.value.id, ws.dashboard.value.version, nextKit)
  await ws.refreshDashboard()
  ws.statusMsg.value = successMsg
}

async function handleDefineItem() {
  const name = gearName.value.trim()
  if (!name) throw new Error('กรุณาใส่ชื่ออุปกรณ์')
  if (!ws.dashboard.value) return
  const next: Kit = JSON.parse(JSON.stringify(ws.dashboard.value.equipment))
  const states: Record<string, string> =
    gearKind.value === 'เปิดปิด'
      ? { ปิด: faceFirst.value, เปิด: faceSecond.value }
      : gearKind.value === 'สองหน้า'
        ? { หน้า: faceFirst.value, หลัง: faceSecond.value }
        : { หน้า: faceFirst.value }
  next.items[name] = { kind: gearKind.value, states }
  await persistKit(next, `บันทึกอุปกรณ์ "${name}" แล้ว`)
  activeItem.value = name
  gearName.value = ''
}

async function handleDeleteItem(name: string) {
  if (!ws.dashboard.value) return
  const inUse = Object.values(ws.dashboard.value.equipment.seats).some((list) =>
    list.some((h) => h.item === name),
  )
  if (inUse) throw new Error(`ยังมีที่นั่งถือ "${name}" อยู่ กรุณาถอนออกจากผังก่อน`)
  const next: Kit = JSON.parse(JSON.stringify(ws.dashboard.value.equipment))
  delete next.items[name]
  await persistKit(next, `ลบอุปกรณ์ "${name}" แล้ว`)
  if (activeItem.value === name) activeItem.value = ''
}

async function handleDistribute(remove: boolean) {
  if (!selected.value.length) throw new Error('กรุณาเลือกที่นั่งบนผังก่อน')
  if (!activeItem.value) throw new Error('กรุณาเลือกอุปกรณ์ที่ต้องการแจกหรือถอน')
  if (!ws.dashboard.value) return
  const next: Kit = JSON.parse(JSON.stringify(ws.dashboard.value.equipment))
  for (const key of selected.value) {
    const list = (next.seats[key] ?? []).filter(
      (h) => h.item !== activeItem.value || h.hand !== activeHand.value,
    )
    if (!remove) list.push({ item: activeItem.value, hand: activeHand.value })
    if (list.length) next.seats[key] = list
    else delete next.seats[key]
  }
  await persistKit(
    next,
    remove
      ? `ถอน "${activeItem.value}" (มือ${activeHand.value}) จาก ${selected.value.length} ที่นั่งแล้ว`
      : `แจก "${activeItem.value}" (มือ${activeHand.value}) ให้ ${selected.value.length} ที่นั่งแล้ว`,
  )
}
</script>

<template>
  <div class="sv-page">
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
      <div class="sv-top">
        <StagePanel title="1. กำหนดคลังอุปกรณ์" meta="ระบุชนิดอุปกรณ์และสีแต่ละหน้าก่อนแจกลงที่นั่ง">
          <div class="sv-form">
            <label class="sv-field">
              <span>ชื่ออุปกรณ์</span>
              <input v-model="gearName" type="text" placeholder="เช่น เพลทเขียว-ขาว, ป้ายเปิด" />
            </label>
            <label class="sv-field">
              <span>ชนิด</span>
              <select v-model="gearKind">
                <option value="หน้าเดียว">หน้าเดียว</option>
                <option value="สองหน้า">สองหน้า (พลิกหน้า-หลัง)</option>
                <option value="เปิดปิด">เปิดปิด (ปิด-เปิด)</option>
              </select>
            </label>
            <label class="sv-field">
              <span>{{ gearKind === 'เปิดปิด' ? 'สีตอนปิด' : 'สีหน้าแรก' }}</span>
              <div class="sv-color-row">
                <input v-model="faceFirst" type="color" class="sv-color" />
                <input v-model="faceFirst" type="text" class="sv-hex" />
              </div>
            </label>
            <label v-if="gearKind !== 'หน้าเดียว'" class="sv-field">
              <span>{{ gearKind === 'เปิดปิด' ? 'สีตอนเปิด' : 'สีหน้าหลัง' }}</span>
              <div class="sv-color-row">
                <input v-model="faceSecond" type="color" class="sv-color" />
                <input v-model="faceSecond" type="text" class="sv-hex" />
              </div>
            </label>
            <StageButton :disabled="ws.busy.value" @click="ws.runAction(handleDefineItem)">
              บันทึกชนิดอุปกรณ์
            </StageButton>
          </div>

          <div v-if="itemNames.length" class="sv-chips">
            <div
              v-for="(item, name) in ws.dashboard.value.equipment.items"
              :key="name"
              class="sv-chip"
              :class="{ 'sv-chip--active': activeItem === name }"
              @click="activeItem = String(name)"
            >
              <strong>{{ name }}</strong>
              <span class="sv-chip-kind">{{ item.kind }}</span>
              <span
                v-for="(col, face) in item.states"
                :key="face"
                class="sv-swatch"
                :style="{ backgroundColor: col }"
                :title="`${face}: ${col}`"
              />
              <button
                type="button"
                class="sv-chip-del"
                title="ลบอุปกรณ์"
                @click.stop="ws.runAction(() => handleDeleteItem(String(name)))"
              >
                ×
              </button>
            </div>
          </div>
          <p v-else class="sv-empty">ยังไม่มีอุปกรณ์ในผังนี้ (ท่ามือเปล่าใช้งานได้ทันทีในหน้าใบเพลง)</p>
        </StagePanel>

        <StagePanel
          title="2. แจกอุปกรณ์ประจำที่นั่ง"
          meta="เลือกที่นั่งบนผังด้านล่าง แล้วระบุมือของเด็กและอุปกรณ์"
        >
          <div class="sv-form">
            <label class="sv-field">
              <span>มือของเด็ก</span>
              <select v-model="activeHand">
                <option v-for="h in hands" :key="h" :value="h">มือ{{ h }}</option>
              </select>
            </label>
            <label class="sv-field">
              <span>อุปกรณ์</span>
              <select v-model="activeItem">
                <option value="">-- เลือกอุปกรณ์ --</option>
                <option v-for="n in itemNames" :key="n" :value="n">{{ n }}</option>
              </select>
            </label>
            <StageButton
              :disabled="ws.busy.value || !selected.length || !activeItem"
              @click="ws.runAction(() => handleDistribute(false))"
            >
              แจกให้ที่เลือก ({{ selected.length }})
            </StageButton>
            <StageButton
              variant="outline"
              :disabled="ws.busy.value || !selected.length || !activeItem"
              @click="ws.runAction(() => handleDistribute(true))"
            >
              ถอนจากที่เลือก
            </StageButton>
          </div>

          <div v-if="inspectedHoldings.key" class="sv-inspector">
            <span class="sv-insp-title">
              ที่นั่ง {{ label(ws.layout.value, inspectedHoldings.key) }}:
            </span>
            <template v-if="inspectedHoldings.items.length">
              <span
                v-for="(h, i) in inspectedHoldings.items"
                :key="i"
                class="sv-insp-badge"
              >
                มือ{{ h.hand }} · {{ h.item }}
              </span>
            </template>
            <span v-else class="sv-empty">มือเปล่า (ยังไม่ได้แจกอุปกรณ์)</span>
          </div>
        </StagePanel>
      </div>

      <StagePanel title="ผังที่นั่งแสตนเชียร์">
        <RehearsalSeatGrid
          v-model="selected"
          v-model:reverse="reverse"
          :layout="ws.layout.value"
          :badges="seatBadges"
          :zones="ws.dashboard.value.zones ?? []"
          @seat-click="(k) => (inspectedSeat = k)"
        />
      </StagePanel>
    </template>
  </div>
</template>

<style scoped>
.sv-page {
  display: grid;
  gap: 14px;
}
.sv-top {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(320px, 1fr));
  gap: 14px;
}
.sv-form {
  display: flex;
  flex-wrap: wrap;
  align-items: flex-end;
  gap: 10px;
}
.sv-field {
  display: grid;
  gap: 4px;
  font-size: 12px;
  color: var(--st-text-2);
}
.sv-field input[type='text'],
.sv-field select {
  padding: 6px 10px;
  min-width: 140px;
  font-size: 13px;
}
.sv-color-row {
  display: inline-flex;
  align-items: center;
  gap: 6px;
}
.sv-color {
  width: 34px;
  height: 32px;
  padding: 2px;
}
.sv-hex {
  width: 88px !important;
  min-width: 88px !important;
  font-family: 'JetBrains Mono', monospace;
}
.sv-chips {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  margin-top: 12px;
}
.sv-chip {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  padding: 5px 10px;
  border: 1px solid var(--st-line-strong);
  border-radius: 999px;
  font-size: 12px;
  cursor: pointer;
  background: var(--st-panel-2);
}
.sv-chip--active {
  border-color: var(--st-accent);
  background: #fef2f2;
}
.sv-chip-kind {
  color: var(--st-text-2);
  font-size: 11px;
}
.sv-swatch {
  width: 14px;
  height: 14px;
  border-radius: 50%;
  border: 1px solid rgba(0, 0, 0, 0.2);
}
.sv-chip-del {
  font-size: 14px;
  line-height: 1;
  color: var(--st-text-3);
  padding: 0 2px;
}
.sv-chip-del:hover {
  color: var(--st-danger);
}
.sv-inspector {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 6px;
  margin-top: 12px;
  padding-top: 10px;
  border-top: 1px solid var(--st-line);
  font-size: 13px;
}
.sv-insp-title {
  font-weight: 600;
}
.sv-insp-badge {
  padding: 2px 8px;
  border-radius: 999px;
  background: var(--st-panel-2);
  border: 1px solid var(--st-line);
  font-size: 12px;
}
.sv-empty {
  font-size: 12px;
  color: var(--st-text-3);
  margin: 8px 0 0;
}
</style>
