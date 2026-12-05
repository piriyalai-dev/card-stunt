<script setup lang="ts">
import { computed, onMounted, ref, watch } from 'vue'
import { useRoute } from 'vue-router'
import LayoutBar from '@/components/stand/LayoutBar.vue'
import RehearsalSeatGrid from '@/components/stand/RehearsalSeatGrid.vue'
import StageButton from '@/components/stand/StageButton.vue'
import StagePanel from '@/components/stand/StagePanel.vue'
import { useRehearsalWorkspace } from '@/composables/stand/useRehearsalWorkspace'
import {
  describe,
  fetchSeatPreview,
  fetchSong,
  highlightLyricParts,
  label,
  type Sheet,
  type StudentReviewSheet,
} from '@/services/stand/rehearsal'

const route = useRoute()
const projectId = Number(route.params.projectId)
const ws = useRehearsalWorkspace(projectId)

const songId = ref(0)
const sheet = ref<Sheet | null>(null)
const frames = ref<Record<string, string>[]>([])
const cueIndex = ref(0)
const selected = ref<string[]>([])
const reverse = ref(false)
const preview = ref<StudentReviewSheet | null>(null)

const previewSeat = computed(() => selected.value[0] || '')
const gridColors = computed(() => {
  if (!sheet.value) return {}
  return {
    ...sheet.value.cues[cueIndex.value]?.targets,
    ...frames.value[cueIndex.value],
  }
})

async function loadSong(id: number) {
  songId.value = id
  preview.value = null
  cueIndex.value = 0
  if (!id || !ws.layout.value) {
    sheet.value = null
    frames.value = []
    return
  }
  const r = await fetchSong(ws.layout.value.id, id)
  sheet.value = r.sheet
  frames.value = r.frames
}

onMounted(() =>
  void ws.runAction(async () => {
    await ws.ensureLoaded()
    const first = ws.dashboard.value?.songs[0]
    if (first) await loadSong(first.id)
  }),
)

watch([previewSeat, songId], async ([seat, id]) => {
  preview.value = null
  if (!seat || !id || !ws.layout.value) return
  try {
    const result = await fetchSeatPreview(ws.layout.value.id, id, seat)
    if (previewSeat.value === seat && songId.value === id) {
      preview.value = result
    }
  } catch (err) {
    ws.errorMsg.value = (err as Error).message
  }
})

function printSheet() {
  window.print()
}
</script>

<template>
  <div class="gv-page">
    <div class="gv-no-print">
      <LayoutBar
        :layouts="ws.layouts.value"
        :layout-id="ws.layoutId.value"
        :busy="ws.busy.value"
        :status-msg="ws.statusMsg.value"
        :error-msg="ws.errorMsg.value"
        @select-layout="
          (id) =>
            ws.runAction(async () => {
              await ws.selectLayout(id)
              songId = 0
              sheet = null
              preview = null
            })
        "
        @create-layout="(p) => ws.runAction(() => ws.addLayout(p).then(() => {}))"
      />
    </div>

    <template v-if="ws.layout.value && ws.dashboard.value">
      <StagePanel
        class="gv-no-print"
        title="ตรวจใบเพลงจากมุมเด็ก (ก่อนเผยแพร่)"
        meta="เลือกเพลง แล้วคลิกที่นั่งใดก็ได้บนผังเพื่ออ่านใบเดียวกับที่เด็กจะได้รับ"
      >
        <div class="gv-controls">
          <label class="gv-field">
            <span>เพลง</span>
            <select
              :value="songId"
              @change="ws.runAction(() => loadSong(Number(($event.target as HTMLSelectElement).value)))"
            >
              <option :value="0">-- เลือกเพลง --</option>
              <option v-for="s in ws.dashboard.value.songs" :key="s.id" :value="s.id">
                {{ s.title }}
              </option>
            </select>
          </label>
          <label v-if="sheet && sheet.cues.length" class="gv-field">
            <span>ดูภาพผังของคิว</span>
            <select v-model="cueIndex">
              <option v-for="(c, i) in sheet.cues" :key="i" :value="i">
                คิว {{ i + 1 }} · {{ c.signal }}
              </option>
            </select>
          </label>
        </div>

        <RehearsalSeatGrid
          v-model="selected"
          v-model:reverse="reverse"
          mode="single"
          :show-shortcuts="false"
          :layout="ws.layout.value"
          :colors="gridColors"
        />
      </StagePanel>

      <StagePanel v-if="preview && previewSeat" class="gv-printable">
        <template #actions>
          <StageButton class="gv-no-print" variant="outline" size="sm" @click="printSheet">
            <i class="bi bi-printer" /> พิมพ์ใบเพลงที่นั่งนี้
          </StageButton>
        </template>

        <div class="gv-header">
          <div>
            <h2 class="gv-title">
              ที่นั่ง {{ label(ws.layout.value, previewSeat) }} · {{ preview.title }}
            </h2>
            <p class="gv-sub">{{ preview.bpm }} BPM · จังหวะ {{ preview.meter }}</p>
          </div>
          <div v-if="preview.equipment?.length" class="gv-gear">
            <strong>อุปกรณ์ประจำที่นั่ง:</strong>
            <span v-for="(g, idx) in preview.equipment" :key="idx" class="gv-gear-chip">
              มือ{{ g.hand }} · {{ g.item }}
            </span>
          </div>
        </div>

        <table class="gv-table">
          <thead>
            <tr>
              <th>#</th>
              <th>สัญญาณ / คำร้อง</th>
              <th>สิ่งที่ต้องทำ</th>
              <th>จังหวะ</th>
              <th>ค้างถึง</th>
            </tr>
          </thead>
          <tbody>
            <tr
              v-for="(c, i) in preview.cues"
              :key="i"
              :class="{ 'gv-row-move': c.moves.length > 0 }"
            >
              <td class="gv-mono">{{ i + 1 }}</td>
              <td>
                <div class="gv-sig">
                  <span class="gv-kind">{{ c.kind }}</span>
                  <strong>{{ c.signal }}</strong>
                </div>
                <div v-if="c.line && preview.lyrics[c.line - 1]" class="gv-lyric">
                  <template
                    v-for="(seg, si) in highlightLyricParts(preview.lyrics[c.line - 1]!, c.highlight)"
                    :key="si"
                  >
                    <mark v-if="seg.highlighted">{{ seg.text }}</mark>
                    <span v-else>{{ seg.text }}</span>
                  </template>
                </div>
              </td>
              <td>
                <template v-if="c.moves.length">
                  <strong>{{ c.moves.map(describe).join(' / ') }}</strong>
                </template>
                <span v-else class="gv-hold">
                  ค้างท่าเดิม
                  <template v-if="c.held.length">({{ c.held.map(describe).join(' / ') }})</template>
                </span>
              </td>
              <td class="gv-mono">{{ c.beats }}</td>
              <td class="gv-until">
                {{ c.until ? `คิว ${c.until}` : 'จบเพลง' }}
              </td>
            </tr>
          </tbody>
        </table>
      </StagePanel>
    </template>
  </div>
</template>

<style scoped>
.gv-page {
  display: grid;
  gap: 14px;
}
.gv-controls {
  display: flex;
  flex-wrap: wrap;
  gap: 10px;
  margin-bottom: 12px;
}
.gv-field {
  display: grid;
  gap: 4px;
  font-size: 12px;
  color: var(--st-text-2);
}
.gv-field select {
  padding: 6px 10px;
  min-width: 200px;
}
.gv-header {
  display: flex;
  flex-wrap: wrap;
  justify-content: space-between;
  align-items: flex-start;
  gap: 10px;
  margin-bottom: 12px;
}
.gv-title {
  font-size: 18px;
  font-weight: 700;
  margin: 0;
}
.gv-sub {
  font-size: 12px;
  color: var(--st-text-2);
  margin: 2px 0 0;
}
.gv-gear {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 6px;
  font-size: 12px;
}
.gv-gear-chip {
  padding: 2px 8px;
  border-radius: 999px;
  background: var(--st-panel-2);
  border: 1px solid var(--st-line);
}
.gv-table {
  width: 100%;
  border-collapse: collapse;
  font-size: 13px;
}
.gv-table th,
.gv-table td {
  padding: 8px;
  border-bottom: 1px solid var(--st-line);
  text-align: left;
  vertical-align: top;
}
.gv-table th {
  font-size: 12px;
  color: var(--st-text-2);
  background: var(--st-panel-2);
}
.gv-row-move {
  background: #fffbeb;
}
.gv-mono {
  font-family: 'JetBrains Mono', monospace;
}
.gv-sig {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 6px;
}
.gv-kind {
  font-size: 11px;
  padding: 1px 6px;
  border-radius: 4px;
  background: var(--st-panel-2);
  border: 1px solid var(--st-line);
}
.gv-lyric {
  font-size: 12px;
  color: var(--st-text-2);
  margin-top: 2px;
}
.gv-lyric mark {
  background: #fde047;
  color: #1f2328;
  padding: 0 2px;
  border-radius: 2px;
}
.gv-hold {
  color: var(--st-text-2);
  font-size: 12px;
}
.gv-until {
  font-size: 12px;
  color: var(--st-text-2);
  white-space: nowrap;
}
@media print {
  .gv-no-print,
  :global(.st-sidebar),
  :global(.st-header),
  :global(.st-mobile-header),
  :global(.st-bottom-nav) {
    display: none !important;
  }
  .gv-printable {
    border: 0 !important;
    box-shadow: none !important;
    padding: 0 !important;
  }
}
</style>
