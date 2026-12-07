<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref } from 'vue'
import { RouterLink, useRoute } from 'vue-router'
import '@/styles/stand.css'
import LifecycleBadge from '@/components/stand/LifecycleBadge.vue'
import RehearsalSeatGrid from '@/components/stand/RehearsalSeatGrid.vue'
import { useLiveConductor } from '@/composables/stand/useLiveConductor'
import { formatMsMmSs } from '@/lib/stand/liveHelpers'
import { highlightLyricParts } from '@/services/stand/rehearsal'

const route = useRoute()
const projectId = Number(route.params.projectId)
const rawQueryLayoutId = Number(route.query.layoutId)
const initialLayoutId =
  Number.isInteger(rawQueryLayoutId) && rawQueryLayoutId > 0 ? rawQueryLayoutId : undefined

const lc = useLiveConductor({ projectId, initialLayoutId })
const reverseGrid = ref(false)
const emptySelection = ref<string[]>([])

const activeSongSummary = computed(() =>
  lc.publishedSongs.value.find((s) => s.id === lc.selectedSongId.value) ?? null,
)

const nextPublishedSong = computed(() => {
  const list = lc.publishedSongs.value
  const idx = list.findIndex((s) => s.id === lc.selectedSongId.value)
  return idx >= 0 && idx + 1 < list.length ? list[idx + 1]! : null
})

const liveStatusBadge = computed(() => {
  const live = lc.liveState.value
  if (!live || !live.is_active) {
    return { label: 'ยังไม่เปิดคุมสด', cls: 'lc-pill--idle' }
  }
  if (live.is_stale) {
    return { label: 'สัญญาณขาดหาย (>2 นาที)', cls: 'lc-pill--stale' }
  }
  if (lc.isController.value) {
    return {
      label: live.mode === 'hold' ? 'กำลังคุมสด · ค้างท่า (Hold)' : live.mode === 'auto' ? 'กำลังคุมสด · Auto-BPM' : 'กำลังคุมสด',
      cls: 'lc-pill--live',
    }
  }
  return {
    label: `โหมดดูสถานะ · ${live.controller_name || 'ผู้กำกับท่านอื่น'}`,
    cls: 'lc-pill--observer',
  }
})

function kindClass(kind: string): string {
  if (kind === 'กลองเปลี่ยนเพลง') return 'lc-kind--transition'
  if (kind === 'กลอง') return 'lc-kind--drum'
  if (kind === 'คำร้อง') return 'lc-kind--lyric'
  return 'lc-kind--count'
}

function isEditableTarget(target: EventTarget | null): boolean {
  if (!(target instanceof HTMLElement)) return false
  const tag = target.tagName
  return tag === 'INPUT' || tag === 'TEXTAREA' || tag === 'SELECT' || target.isContentEditable
}

function onKeyDown(event: KeyboardEvent): void {
  if (isEditableTarget(event.target)) return
  if (event.metaKey || event.ctrlKey || event.altKey) return

  if (event.key === 'ArrowLeft') {
    event.preventDefault()
    lc.stepCue(-1)
  } else if (event.key === 'ArrowRight') {
    event.preventDefault()
    lc.stepCue(1)
  } else if (event.code === 'Space') {
    event.preventDefault()
    if (lc.autoRunning.value) {
      lc.holdCue()
    } else if (lc.controlMode.value === 'auto') {
      void lc.startAutoBpm()
    } else {
      lc.stepCue(1)
    }
  } else if (event.key === 'h' || event.key === 'H') {
    event.preventDefault()
    lc.holdCue()
  } else if (event.key === 'c' || event.key === 'C') {
    event.preventDefault()
    if (lc.countInActive.value) {
      lc.stopCountIn()
    } else {
      void lc.startCountIn()
    }
  }
}

onMounted(() => {
  void lc.load()
  if (typeof window !== 'undefined') {
    window.addEventListener('keydown', onKeyDown)
  }
})

onBeforeUnmount(() => {
  if (typeof window !== 'undefined') {
    window.removeEventListener('keydown', onKeyDown)
  }
})
</script>

<template>
  <div class="stand-root">
    <div class="stand-studio-dark lc-shell">
      <!-- Top Conductor Header -->
      <header class="lc-header">
        <div class="lc-header-left">
          <RouterLink
            :to="{ name: 'stand-stand', params: { projectId } }"
            class="st-btn st-btn--ghost st-btn--sm"
          >
            <i class="bi bi-arrow-left" aria-hidden="true" /> กลับภาพรวมแสตน
          </RouterLink>
          <div class="lc-brand">
            <strong class="lc-project-name">{{ lc.project.value?.name || 'ห้องคุมซ้อมสด' }}</strong>
            <LifecycleBadge
              v-if="lc.project.value"
              :lifecycle="lc.project.value.lifecycle"
            />
          </div>
        </div>

        <div class="lc-header-right">
          <label v-if="lc.layouts.value.length > 0" class="lc-layout-select">
            <span class="lc-sr-label">ผัง</span>
            <select
              aria-label="เลือกผังคุมซ้อมสด"
              :value="lc.layoutId.value"
              @change="void lc.selectLayout(Number(($event.target as HTMLSelectElement).value))"
            >
              <option v-for="l in lc.layouts.value" :key="l.id" :value="l.id">
                {{ l.name }} ({{ l.rows }}×{{ l.cols }})
              </option>
            </select>
          </label>

          <span class="lc-pill" :class="liveStatusBadge.cls" data-testid="live-status-pill">
            {{ liveStatusBadge.label }}
          </span>

          <button
            v-if="lc.wakeLock.supported"
            type="button"
            class="st-btn st-btn--outline st-btn--sm"
            :aria-pressed="lc.wakeLock.active.value"
            @click="void lc.wakeLock.toggle()"
          >
            <i class="bi bi-brightness-high" aria-hidden="true" />
            {{ lc.wakeLock.active.value ? 'กันจอดับ: เปิด' : 'กันจอดับ' }}
          </button>
        </div>
      </header>

      <!-- Status / Conflict Banners -->
      <div class="lc-banners">
        <div
          v-if="lc.studentAccessWarning.value"
          class="lc-banner lc-banner--warn"
          role="status"
          data-testid="live-student-access-banner"
        >
          <i class="bi bi-shield-exclamation" aria-hidden="true" />
          <div>
            <strong>{{ lc.studentAccessWarning.value.title }}</strong>
            <div style="font-size: 12px; opacity: 0.9">
              {{ lc.studentAccessWarning.value.detail }}
            </div>
          </div>
        </div>

        <div v-if="lc.project.value && !lc.canRunLive.value" class="lc-banner lc-banner--warn" role="status">
          <i class="bi bi-eye" aria-hidden="true" />
          <span>สถานะงานปัจจุบันอนุญาตให้ดูสถานะซ้อมสดเท่านั้น (สิทธิ์อ่านอย่างเดียว)</span>
        </div>

        <div v-if="lc.writesDisabledNotice.value" class="lc-banner lc-banner--warn" role="alert">
          <i class="bi bi-tools" aria-hidden="true" />
          <span>{{ lc.writesDisabledNotice.value }}</span>
        </div>

        <div v-if="lc.releaseMismatchNotice.value" class="lc-banner lc-banner--warn" role="alert">
          <i class="bi bi-arrow-repeat" aria-hidden="true" />
          <span>{{ lc.releaseMismatchNotice.value }}</span>
          <button
            type="button"
            class="st-btn st-btn--outline st-btn--sm"
            @click="void lc.reloadLatestSnapshot()"
          >
            โหลด Snapshot ล่าสุด
          </button>
        </div>

        <div
          v-if="lc.takeoverPrompt.value"
          class="lc-banner lc-banner--danger"
          role="dialog"
          aria-label="ยืนยันรับช่วงคุมซ้อมสด"
        >
          <i class="bi bi-exclamation-triangle" aria-hidden="true" />
          <span>
            ขณะนี้ <strong>{{ lc.takeoverPrompt.value.controllerName }}</strong> กำลังคุมซ้อมสดอยู่ —
            ต้องการรับช่วงคุมต่อหรือไม่?
          </span>
          <div class="lc-banner-actions">
            <button
              type="button"
              class="st-btn st-btn--solid st-btn--sm"
              @click="lc.confirmTakeover()"
            >
              ยืนยันรับช่วงคุมต่อ
            </button>
            <button
              type="button"
              class="st-btn st-btn--outline st-btn--sm"
              @click="lc.dismissTakeover()"
            >
              ดูสถานะต่อไป
            </button>
          </div>
        </div>

        <div v-else-if="lc.observerNotice.value" class="lc-banner lc-banner--info" role="status">
          <i class="bi bi-broadcast" aria-hidden="true" />
          <span>{{ lc.observerNotice.value }}</span>
          <button
            v-if="lc.canRunLive.value && lc.isObserver.value && lc.snapshot.value"
            type="button"
            class="st-btn st-btn--outline st-btn--sm"
            @click="lc.claimControl()"
          >
            รับช่วงคุมต่อ
          </button>
        </div>

        <div v-if="lc.errorMsg.value" class="lc-banner lc-banner--danger" role="alert">
          <i class="bi bi-x-circle" aria-hidden="true" />
          <span>{{ lc.errorMsg.value }}</span>
        </div>

        <div v-if="lc.statusMsg.value" class="lc-banner lc-banner--ok" role="status">
          <span>{{ lc.statusMsg.value }}</span>
        </div>
      </div>

      <!-- Loading / Empty -->
      <main class="lc-main">
        <div v-if="lc.loading.value" class="lc-state-box">
          <p>กำลังโหลดข้อมูลห้องคุมซ้อมสด…</p>
        </div>

        <div v-else-if="!lc.loading.value && !lc.errorMsg.value && !lc.publishedSongs.value.length" class="lc-state-box">
          <h2>ยังไม่มีเพลงที่เผยแพร่แล้วในผังนี้</h2>
          <p class="lc-muted">
            กรุณาเผยแพร่เพลงจากหน้าใบเพลงหรือ Stand Studio ก่อนเริ่มคุมซ้อมสด
          </p>
          <RouterLink
            :to="{ name: 'stand-songs', params: { projectId } }"
            class="st-btn st-btn--solid st-btn--sm"
          >
            ไปหน้าใบเพลง
          </RouterLink>
        </div>

        <!-- NOW / NEXT Stage -->
        <template v-else-if="lc.snapshot.value">
          <div class="lc-stage">
            <!-- NOW Panel -->
            <section class="lc-card lc-card--now" aria-label="คิวปัจจุบัน (NOW)">
              <div class="lc-card-head">
                <div>
                  <span class="lc-tag lc-tag--now">NOW</span>
                  <h1 class="lc-song-title">
                    <span v-if="activeSongSummary?.show_code" class="st-mono">
                      [{{ activeSongSummary.show_code }}]
                    </span>
                    {{ lc.snapshot.value.sheet.title }}
                  </h1>
                </div>
                <div class="lc-meta st-mono">
                  <span>คิว {{ lc.activeCueIndex.value + 1 }} / {{ lc.cues.value.length }}</span>
                  <span>{{ lc.snapshot.value.sheet.bpm }} BPM</span>
                  <span>{{ lc.snapshot.value.sheet.meter }}</span>
                  <span>รวม {{ formatMsMmSs(lc.totalDurationMs.value) }}</span>
                </div>
              </div>

              <!-- Count-in Visual Bar -->
              <div
                v-if="lc.countInActive.value"
                class="lc-countin-bar"
                role="status"
                data-testid="live-countin-bar"
              >
                <span class="lc-countin-label">เคาะนับเข้า</span>
                <div class="lc-countin-dots">
                  <span
                    v-for="n in lc.countInTotal.value"
                    :key="n"
                    class="lc-countin-num st-mono"
                    :class="{ 'lc-countin-num--active': n === lc.countInBeat.value }"
                  >
                    {{ n }}
                  </span>
                </div>
              </div>

              <div v-if="lc.currentCue.value" class="lc-cue-hero">
                <div class="lc-cue-row">
                  <span class="lc-kind" :class="kindClass(lc.currentCue.value.kind)">
                    {{ lc.currentCue.value.kind }}
                  </span>
                  <span class="lc-beats st-mono">{{ lc.currentCue.value.beats }} บีต</span>
                </div>
                <p class="lc-signal-text">{{ lc.currentCue.value.signal }}</p>
                <p
                  v-if="
                    lc.currentCue.value.line &&
                    lc.snapshot.value.sheet.lyrics[lc.currentCue.value.line - 1]
                  "
                  class="lc-lyric"
                >
                  <template
                    v-for="(seg, si) in highlightLyricParts(
                      lc.snapshot.value.sheet.lyrics[lc.currentCue.value.line - 1]!,
                      lc.currentCue.value.highlight,
                    )"
                    :key="si"
                  >
                    <mark v-if="seg.highlighted">{{ seg.text }}</mark>
                    <span v-else>{{ seg.text }}</span>
                  </template>
                </p>
              </div>

              <div v-if="lc.snapshotLayout.value" class="lc-grid-wrap">
                <RehearsalSeatGrid
                  v-model="emptySelection"
                  v-model:reverse="reverseGrid"
                  mode="single"
                  :show-shortcuts="false"
                  :layout="lc.snapshotLayout.value"
                  :colors="lc.currentFrameColors.value"
                />
              </div>
            </section>

            <!-- NEXT Panel -->
            <section class="lc-card lc-card--next" aria-label="คิวถัดไป (NEXT)">
              <div class="lc-card-head">
                <span class="lc-tag lc-tag--next">NEXT</span>
                <span v-if="lc.nextCue.value" class="lc-meta st-mono">
                  คิว {{ lc.activeCueIndex.value + 2 }} · {{ lc.nextCue.value.beats }} บีต
                </span>
              </div>

              <template v-if="lc.nextCue.value">
                <div class="lc-cue-next">
                  <span class="lc-kind" :class="kindClass(lc.nextCue.value.kind)">
                    {{ lc.nextCue.value.kind }}
                  </span>
                  <p class="lc-next-signal">{{ lc.nextCue.value.signal }}</p>
                  <p
                    v-if="
                      lc.nextCue.value.line &&
                      lc.snapshot.value.sheet.lyrics[lc.nextCue.value.line - 1]
                    "
                    class="lc-lyric lc-lyric--sm"
                  >
                    <template
                      v-for="(seg, si) in highlightLyricParts(
                        lc.snapshot.value.sheet.lyrics[lc.nextCue.value.line - 1]!,
                        lc.nextCue.value.highlight,
                      )"
                      :key="si"
                    >
                      <mark v-if="seg.highlighted">{{ seg.text }}</mark>
                      <span v-else>{{ seg.text }}</span>
                    </template>
                  </p>
                </div>

                <div v-if="lc.snapshotLayout.value" class="lc-grid-wrap lc-grid-wrap--sm">
                  <RehearsalSeatGrid
                    v-model="emptySelection"
                    :reverse="reverseGrid"
                    mode="single"
                    :show-shortcuts="false"
                    :layout="lc.snapshotLayout.value"
                    :colors="lc.nextFrameColors.value"
                  />
                </div>
              </template>

              <div v-else class="lc-end-box">
                <p class="lc-end-title">คิวสุดท้ายของเพลง</p>
                <p class="lc-muted">สามารถกดหยุดคุมสด หรือสลับไปเพลงถัดไปได้ทันที</p>
                <button
                  v-if="nextPublishedSong"
                  type="button"
                  class="st-btn st-btn--outline st-btn--sm"
                  :disabled="!lc.canRunLive.value"
                  @click="void lc.selectSong(nextPublishedSong.id)"
                >
                  ไปเพลงถัดไป: {{ nextPublishedSong.title }}
                </button>
              </div>
            </section>
          </div>

          <!-- Cue Strip -->
          <div class="lc-strip" role="list" aria-label="รายการคิวในเพลง">
            <button
              v-for="(cue, i) in lc.cues.value"
              :key="i"
              type="button"
              class="lc-strip-btn"
              :class="{ 'lc-strip-btn--active': i === lc.activeCueIndex.value }"
              :aria-current="i === lc.activeCueIndex.value ? 'step' : undefined"
              @click="lc.jumpToCue(i)"
            >
              <span class="st-mono">{{ i + 1 }}</span>
              <span class="lc-strip-sig">{{ cue.signal }}</span>
              <span class="lc-strip-beats st-mono">{{ cue.beats }}♩</span>
            </button>
          </div>
        </template>
      </main>

      <!-- Bottom Control Dock -->
      <footer v-if="lc.publishedSongs.value.length" class="lc-dock">
        <div class="lc-dock-group">
          <label class="lc-song-picker">
            <span>เพลงที่เผยแพร่แล้ว</span>
            <select
              aria-label="เลือกเพลงคุมซ้อมสด"
              :value="lc.selectedSongId.value"
              @change="void lc.selectSong(Number(($event.target as HTMLSelectElement).value))"
            >
              <option v-for="s in lc.publishedSongs.value" :key="s.id" :value="s.id">
                {{ s.show_code ? `[${s.show_code}] ` : '' }}{{ s.title }}
              </option>
            </select>
          </label>
          <span v-if="lc.unpublishedSongCount.value > 0" class="lc-muted">
            (ซ่อนเพลงร่าง {{ lc.unpublishedSongCount.value }} เพลง)
          </span>
        </div>

        <div class="lc-dock-group">
          <div class="lc-mode-seg" role="group" aria-label="โหมดการเดินคิว">
            <button
              type="button"
              class="lc-seg-btn"
              :class="{ 'lc-seg-btn--active': lc.controlMode.value === 'manual' }"
              :disabled="!lc.canRunLive.value"
              @click="lc.holdCue()"
            >
              Manual / Hold
            </button>
            <button
              type="button"
              class="lc-seg-btn"
              :class="{ 'lc-seg-btn--active': lc.controlMode.value === 'auto' }"
              :disabled="!lc.canRunLive.value || !lc.cues.value.length"
              @click="void lc.startAutoBpm()"
            >
              Local Auto-BPM
            </button>
          </div>

          <button
            type="button"
            class="st-btn st-btn--outline st-btn--sm"
            :disabled="!lc.cues.value.length"
            @click="lc.countInActive.value ? lc.stopCountIn() : void lc.startCountIn()"
          >
            {{ lc.countInActive.value ? 'หยุดนับเข้า' : 'เคาะนับเข้า 1-2-3-4' }}
          </button>

          <button
            v-if="lc.metronomeAudioState.value === 'suspended'"
            type="button"
            class="st-btn st-btn--outline st-btn--sm"
            @click="void lc.unlockMetronomeAudio()"
          >
            🔇 แตะเพื่อเปิดเสียงเคาะจังหวะ
          </button>
        </div>

        <div class="lc-dock-group lc-transport">
          <button
            type="button"
            class="st-btn st-btn--outline"
            :disabled="!lc.cues.value.length || lc.activeCueIndex.value <= 0"
            @click="lc.stepCue(-1)"
          >
            ⏮ ก่อนหน้า
          </button>

          <button
            v-if="lc.isController.value"
            type="button"
            class="st-btn st-btn--outline"
            :disabled="!lc.canRunLive.value"
            @click="lc.holdCue()"
          >
            ⏸ ค้างท่านี้ (Hold)
          </button>

          <button
            type="button"
            class="st-btn st-btn--outline"
            :disabled="!lc.cues.value.length || lc.activeCueIndex.value >= lc.cues.value.length - 1"
            @click="lc.stepCue(1)"
          >
            คิวถัดไป ⏭
          </button>

          <button
            v-if="lc.isController.value"
            type="button"
            class="st-btn lc-btn-stop"
            :disabled="!lc.canRunLive.value"
            @click="lc.stopLive()"
          >
            ⏹ หยุดคุมสด
          </button>
          <button
            v-else
            type="button"
            class="st-btn st-btn--solid"
            :disabled="!lc.canRunLive.value || !lc.snapshot.value || !lc.cues.value.length"
            @click="lc.startLive()"
          >
            <i class="bi bi-broadcast" aria-hidden="true" />
            {{ lc.liveState.value?.is_stale ? 'รับช่วงคุมต่อ' : 'เริ่มคุมสด' }}
          </button>
        </div>
      </footer>
    </div>
  </div>
</template>

<style scoped>
.lc-shell {
  display: flex;
  flex-direction: column;
  min-height: 100dvh;
}
.lc-header {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
  padding: 10px 16px;
  border-bottom: 1px solid var(--st-line);
  background: var(--st-panel);
}
.lc-header-left,
.lc-header-right,
.lc-brand {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 10px;
}
.lc-project-name {
  font-size: 15px;
  font-weight: 700;
}
.lc-layout-select {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  font-size: 12px;
  color: var(--st-text-2);
}
.lc-layout-select select {
  padding: 5px 8px;
  font-size: 13px;
}
.lc-sr-label {
  color: var(--st-text-2);
}
.lc-pill {
  padding: 4px 10px;
  border-radius: 999px;
  font-size: 12px;
  font-weight: 600;
  border: 1px solid var(--st-line-strong);
}
.lc-pill--live {
  background: rgba(74, 222, 128, 0.16);
  border-color: var(--st-ok);
  color: var(--st-ok);
}
.lc-pill--stale {
  background: rgba(251, 191, 36, 0.16);
  border-color: var(--st-warn);
  color: var(--st-warn);
}
.lc-pill--observer {
  background: rgba(96, 165, 250, 0.16);
  border-color: var(--st-info);
  color: var(--st-info);
}
.lc-pill--idle {
  color: var(--st-text-2);
}
.lc-seq {
  font-size: 12px;
  color: var(--st-text-2);
}
.lc-banners {
  display: grid;
  gap: 6px;
  padding: 8px 16px 0;
}
.lc-banner {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 10px;
  padding: 10px 12px;
  border-radius: var(--st-r-ctl);
  font-size: 13px;
  border: 1px solid var(--st-line);
}
.lc-banner--warn {
  background: rgba(251, 191, 36, 0.12);
  border-color: rgba(251, 191, 36, 0.45);
  color: var(--st-warn);
}
.lc-banner--danger {
  background: rgba(248, 113, 113, 0.12);
  border-color: rgba(248, 113, 113, 0.45);
  color: var(--st-danger);
}
.lc-banner--info {
  background: rgba(96, 165, 250, 0.12);
  border-color: rgba(96, 165, 250, 0.45);
  color: var(--st-info);
}
.lc-banner--ok {
  background: rgba(74, 222, 128, 0.12);
  border-color: rgba(74, 222, 128, 0.45);
  color: var(--st-ok);
}
.lc-banner-actions {
  display: flex;
  gap: 8px;
  margin-left: auto;
}
.lc-main {
  flex: 1;
  display: flex;
  flex-direction: column;
  gap: 12px;
  padding: 14px 16px;
}
.lc-state-box {
  margin: auto;
  max-width: 460px;
  text-align: center;
  display: grid;
  gap: 10px;
  justify-items: center;
  padding: 24px;
  border: 1px solid var(--st-line);
  border-radius: var(--st-r-panel);
  background: var(--st-panel);
}
.lc-stage {
  display: grid;
  gap: 14px;
  grid-template-columns: minmax(0, 1.55fr) minmax(0, 1fr);
}
@media (max-width: 1023px) {
  .lc-stage {
    grid-template-columns: 1fr;
  }
}
.lc-card {
  display: flex;
  flex-direction: column;
  gap: 12px;
  padding: 16px;
  border: 1px solid var(--st-line);
  border-radius: var(--st-r-panel);
  background: var(--st-panel);
}
.lc-card--now {
  border-color: var(--st-accent);
}
.lc-card-head {
  display: flex;
  flex-wrap: wrap;
  justify-content: space-between;
  align-items: flex-start;
  gap: 10px;
}
.lc-tag {
  display: inline-block;
  padding: 2px 8px;
  border-radius: var(--st-r-tag);
  font-size: 11px;
  font-weight: 700;
  margin-bottom: 4px;
}
.lc-tag--now {
  background: var(--st-accent);
  color: var(--st-accent-ink);
}
.lc-tag--next {
  background: var(--st-hover);
  color: var(--st-text-2);
  border: 1px solid var(--st-line-strong);
}
.lc-song-title {
  font-size: 20px;
  font-weight: 700;
}
.lc-meta {
  display: flex;
  flex-wrap: wrap;
  gap: 10px;
  font-size: 12px;
  color: var(--st-text-2);
}
.lc-countin-bar {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  padding: 10px 14px;
  border-radius: var(--st-r-ctl);
  border: 1px solid var(--st-warn);
  background: rgba(251, 191, 36, 0.14);
}
.lc-countin-label {
  font-size: 13px;
  font-weight: 700;
  color: var(--st-warn);
}
.lc-countin-dots {
  display: flex;
  gap: 8px;
}
.lc-countin-num {
  width: 34px;
  height: 34px;
  display: grid;
  place-items: center;
  border-radius: var(--st-r-ctl);
  border: 1px solid var(--st-line-strong);
  font-size: 16px;
  font-weight: 700;
  color: var(--st-text-2);
}
.lc-countin-num--active {
  background: var(--st-warn);
  border-color: var(--st-warn);
  color: #09090b;
}
.lc-cue-hero {
  padding: 14px;
  border-radius: var(--st-r-ctl);
  background: var(--st-panel-2);
  border: 1px solid var(--st-line);
  display: grid;
  gap: 6px;
}
.lc-cue-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
}
.lc-kind {
  display: inline-block;
  padding: 2px 8px;
  border-radius: 999px;
  font-size: 11px;
  font-weight: 600;
  border: 1px solid var(--st-line-strong);
}
.lc-kind--lyric {
  color: var(--st-ok);
  border-color: var(--st-ok);
}
.lc-kind--drum {
  color: var(--st-warn);
  border-color: var(--st-warn);
}
.lc-kind--transition {
  color: var(--st-danger);
  border-color: var(--st-danger);
}
.lc-kind--count {
  color: var(--st-info);
  border-color: var(--st-info);
}
.lc-beats {
  font-size: 13px;
  color: var(--st-text-2);
}
.lc-signal-text {
  font-size: 26px;
  font-weight: 700;
  line-height: 1.25;
}
.lc-next-signal {
  font-size: 18px;
  font-weight: 600;
}
.lc-lyric {
  font-size: 16px;
  color: var(--st-text-2);
}
.lc-lyric--sm {
  font-size: 14px;
}
.lc-lyric mark {
  background: var(--st-warn);
  color: #09090b;
  padding: 0 3px;
  border-radius: 3px;
}
.lc-cue-next {
  display: grid;
  gap: 6px;
  padding: 12px;
  border-radius: var(--st-r-ctl);
  background: var(--st-panel-2);
  border: 1px solid var(--st-line);
}
.lc-grid-wrap {
  overflow: auto;
}
.lc-grid-wrap--sm {
  opacity: 0.92;
}
.lc-end-box {
  margin: auto 0;
  padding: 20px;
  border-radius: var(--st-r-ctl);
  border: 1px dashed var(--st-line-strong);
  text-align: center;
  display: grid;
  gap: 8px;
  justify-items: center;
}
.lc-end-title {
  font-size: 16px;
  font-weight: 700;
}
.lc-muted {
  font-size: 12px;
  color: var(--st-text-2);
}
.lc-strip {
  display: flex;
  gap: 6px;
  overflow-x: auto;
  padding: 4px 0;
}
.lc-strip-btn {
  flex: 0 0 auto;
  display: inline-flex;
  align-items: center;
  gap: 6px;
  padding: 6px 10px;
  border-radius: var(--st-r-ctl);
  border: 1px solid var(--st-line);
  background: var(--st-panel);
  color: var(--st-text-2);
  font-size: 12px;
}
.lc-strip-btn--active {
  border-color: var(--st-accent);
  background: color-mix(in srgb, var(--st-accent) 22%, transparent);
  color: var(--st-white);
}
.lc-strip-sig {
  max-width: 140px;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.lc-strip-beats {
  color: var(--st-text-3);
}
.lc-dock {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  padding: 12px 16px;
  border-top: 1px solid var(--st-line);
  background: var(--st-panel);
}
.lc-dock-group {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 8px;
}
.lc-song-picker {
  display: inline-flex;
  align-items: center;
  gap: 8px;
  font-size: 12px;
  color: var(--st-text-2);
}
.lc-song-picker select {
  padding: 6px 10px;
  min-width: 190px;
  font-size: 13px;
}
.lc-mode-seg {
  display: inline-flex;
  border: 1px solid var(--st-line-strong);
  border-radius: var(--st-r-ctl);
  overflow: hidden;
}
.lc-seg-btn {
  padding: 6px 10px;
  font-size: 12px;
  color: var(--st-text-2);
}
.lc-seg-btn--active {
  background: var(--st-accent);
  color: var(--st-accent-ink);
  font-weight: 600;
}
.lc-seg-btn:disabled {
  opacity: 0.5;
  cursor: not-allowed;
}
.lc-btn-stop {
  background: var(--st-danger);
  color: #09090b;
  font-weight: 700;
}
</style>
