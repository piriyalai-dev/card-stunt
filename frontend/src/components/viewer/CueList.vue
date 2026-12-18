<script setup lang="ts">
/**
 * 📋 My Cue List — fallback list of every scene with the seat's 5×5 plate.
 * Restyled to the approved Reference entry/card language. The primary
 * student experience remains FocusMode (`focusShell` + `student()`).
 */
import { computed } from 'vue'
import PlateGrid from './PlateGrid.vue'
import { colorIndex, cueView } from '@/lib/seatView'
import type { ViewerMeta, PublicSeat } from '@/types/public'

const props = withDefaults(
  defineProps<{
    meta: ViewerMeta
    seat: PublicSeat
    offline: boolean
    savedAt: number | null
    liveConnected?: boolean
    showLiveStatus?: boolean
    embedded?: boolean
  }>(),
  { liveConnected: true, showLiveStatus: true, embedded: false },
)

const emit = defineEmits<{
  (e: 'focus', index: number): void
}>()

const colors = computed(() => colorIndex(props.seat.palettes))
const cues = computed(() =>
  props.seat.stunts.map((stunt, index) => cueView(stunt, colors.value, index)),
)

function savedAtText(ts: number | null): string {
  if (!ts) return ''
  return new Date(ts).toLocaleTimeString('th-TH', { hour: '2-digit', minute: '2-digit' })
}

function pad(value: number): string {
  return String(value).padStart(2, '0')
}
</script>

<template>
  <div class="studentList" :class="{ embedded }">
    <header class="card listHeader">
      <div class="between listTopRow">
        <div class="min-w-0">
          <p class="small eventName">{{ meta.name }}</p>
          <h1>แถว {{ seat.row_label }} · ที่นั่ง {{ seat.seat_label }}</h1>
          <p class="small studentLine">
            <span v-if="seat.student?.student_name">{{ seat.student.student_name }}</span>
            <span v-else>ไม่ระบุชื่อ</span>
            <span v-if="seat.student?.student_code"> · {{ seat.student.student_code }}</span>
          </p>
        </div>
        <div class="listMeta small">
          <div>v.{{ meta.published_version }}</div>
          <div v-if="offline" class="warnText">
            ออฟไลน์{{ savedAt ? ` · ${savedAtText(savedAt)}` : '' }}
          </div>
          <template v-else-if="showLiveStatus">
            <div v-if="liveConnected" class="okText">ออนไลน์</div>
            <div v-else class="warnText">ไม่ได้รับคิวสด</div>
          </template>
        </div>
      </div>
    </header>

    <p v-if="cues.length === 0" class="card empty">
      ยังไม่มีฉากที่เผยแพร่ — รอผู้ดูแลงานเผยแพร่ก่อน
    </p>

    <div v-else class="card cueCard">
      <ol class="cueList">
        <li v-for="cue in cues" :key="cue.stunt.id">
          <button
            type="button"
            class="entry cueEntry"
            @click="emit('focus', cue.index)"
          >
            <span class="num">{{ pad(cue.index + 1) }}</span>
            <span class="grow cueText">
              <span class="cueTitle">
                <b class="cut">{{ cue.stunt.code }} · {{ cue.stunt.title }}</b>
                <span class="pill" :class="{ yes: cue.stunt.side === 'A' }">
                  ด้าน {{ cue.stunt.side }}
                </span>
              </span>
              <small v-if="cue.stunt.notes">{{ cue.stunt.notes }}</small>
              <span class="small cueColors">
                {{ cue.colors.length ? cue.colors.map((c) => `${c.code} ${c.name_th}`).join(' · ') : 'ว่าง' }}
              </span>
            </span>
            <span class="listPlateWrap">
              <PlateGrid class="listPlate" :plate="cue.plate" :colors="colors" />
            </span>
          </button>
        </li>
      </ol>
    </div>
  </div>
</template>

<style scoped>
.studentList {
  width: 100%;
  max-width: 570px;
  margin: 0 auto;
  padding: 14px 16px calc(28px + env(safe-area-inset-bottom, 0px));
}

.listHeader {
  margin-bottom: 12px;
}

.listTopRow {
  align-items: flex-start;
  gap: 12px;
}

.eventName {
  color: var(--red);
  font-weight: 600;
}

.listHeader h1 {
  font-size: 24px;
  line-height: 1.35;
  margin-top: 2px;
}

.studentLine {
  margin-top: 2px;
}

.listMeta {
  flex: none;
  text-align: right;
}

.okText {
  color: var(--green);
}

.warnText {
  color: var(--amber);
  font-weight: 600;
}

.cueCard {
  padding: 4px 16px;
}

.cueList {
  list-style: none;
  margin: 0;
  padding: 0;
}

.cueEntry {
  display: flex;
  align-items: center;
  justify-content: flex-start;
  gap: 10px;
  width: 100%;
  min-height: 64px;
  margin: 0;
  padding: 10px 0;
  border: 0;
  border-radius: 0;
  background: none;
  color: inherit;
  text-align: left;
  font-weight: 400;
}

.cueList li + li .cueEntry {
  border-top: 1px solid var(--line);
}

.cueText {
  min-width: 0;
  display: flex;
  flex-direction: column;
  gap: 2px;
}

.cueTitle {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 6px;
  min-width: 0;
}

.cueTitle b {
  font-size: 15px;
  max-width: 100%;
}

.cueTitle .pill {
  font-size: 11px;
  padding: 2px 6px;
  flex: none;
}

.cueColors {
  display: block;
  font-size: 12px;
}

.num {
  flex: none;
  width: 22px;
  text-align: center;
  font: 700 13px Arial, sans-serif;
  color: var(--muted);
}

.listPlateWrap {
  width: 76px;
  flex: none;
}

.listPlate {
  width: 100%;
}

.listPlate :deep(div) {
  aspect-ratio: 1;
  display: grid;
  place-items: center;
  border-radius: 3px;
  font-family: Arial, sans-serif;
  font-weight: 700;
  font-size: 8px;
  line-height: 1;
}

@media (max-width: 359px) {
  .studentList {
    padding-left: 12px;
    padding-right: 12px;
  }
  .listPlateWrap {
    width: 66px;
  }
  .listHeader h1 {
    font-size: 21px;
  }
}
</style>
