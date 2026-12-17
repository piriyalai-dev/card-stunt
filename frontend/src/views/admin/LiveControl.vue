<script setup lang="ts">
/**
 * 📡 คุมคิวสด (staff) — แยกโหมดชัดเจนเพื่อความปลอดภัยหน้างานจริง
 *
 * - โหมด "ควบคุมสด": กด ก่อนหน้า / ถัดไป / ปุ่ม "แสดง" ที่ฉากต้องการ (คลิกแถวไม่เผลอข้ามฉาก!)
 *   + แสดงภาพตัวอย่าง (Thumbnail) ทั้งฉากปัจจุบันและฉากถัดไป
 * - โหมด "จัดลำดับคิว": เรียงลำดับ ▲▼ / นำออกจากคิว / เพิ่มฉากเข้าท้ายคิว
 */
import { computed, onMounted, onUnmounted, ref, watch } from 'vue'
import StuntThumb from '@/components/StuntThumb.vue'
import AppButton from '@/components/ui/AppButton.vue'
import AppCard from '@/components/ui/AppCard.vue'
import AppTabs from '@/components/ui/AppTabs.vue'
import IconButton from '@/components/ui/IconButton.vue'
import type { AppTabOption } from '@/components/ui/types'
import { useEventContext } from '@/composables/eventContext'
import { errorMessage, naturalSortBy } from '@/lib/format'
import * as liveService from '@/services/live'
import * as queueService from '@/services/queue'
import * as stuntsService from '@/services/stunts'
import type { LiveAdminState, LiveQueueItem, StuntOut } from '@/types/domain'

const ctx = useEventContext()
const event = ctx?.event

const mode = ref<'live' | 'queue'>('live')
const tabs: AppTabOption[] = [
  { key: 'live', label: 'ควบคุมสด' },
  { key: 'queue', label: 'จัดลำดับคิว' },
]

const live = ref<LiveAdminState | null>(null)
const stunts = ref<StuntOut[]>([])
const queue = ref<LiveQueueItem[]>([])
const loading = ref(true)
const busy = ref(false)
const error = ref('')

const toast = ref('')
let toastTimer: number | null = null
let pollTimer: number | null = null

const currentIndex = computed(() => {
  const idx = live.value?.current_index
  if (idx === null || idx === undefined || idx < 0 || idx >= queue.value.length) return null
  return idx
})

const current = computed(() =>
  queue.value.find((q) => q.stunt_id === live.value?.current_stunt_id) ?? null,
)

const nextItem = computed(() => {
  if (queue.value.length === 0) return null
  if (currentIndex.value === null) return queue.value[0] ?? null
  return queue.value[currentIndex.value + 1] ?? null
})

const currentPos = computed(() => (currentIndex.value !== null ? currentIndex.value + 1 : null))

const canPrev = computed(() => currentIndex.value !== null && currentIndex.value > 0)
const canNext = computed(() => {
  if (queue.value.length === 0) return false
  if (currentIndex.value === null) return true
  return currentIndex.value < queue.value.length - 1
})

function showToast(text: string): void {
  toast.value = text
  if (toastTimer) window.clearTimeout(toastTimer)
  toastTimer = window.setTimeout(() => {
    toast.value = ''
  }, 3000)
}

async function load(): Promise<void> {
  if (!event?.value) return
  loading.value = true
  error.value = ''
  try {
    const [state, list, q] = await Promise.all([
      liveService.getLive(event.value.id),
      stuntsService.listStunts(event.value.id),
      queueService.getQueue(event.value.id),
    ])
    live.value = state
    stunts.value = list
    queue.value = q
  } catch (e) {
    error.value = errorMessage(e)
  } finally {
    loading.value = false
  }
}

async function refreshState(): Promise<void> {
  if (!event?.value || busy.value) return
  try {
    const state = await liveService.getLive(event.value.id)
    if (!busy.value && (state.live_seq ?? 0) >= (live.value?.live_seq ?? 0)) live.value = state
  } catch {
    // poll เงียบ ๆ — หลุดแล้วรอบหน้าลองใหม่
  }
}

async function advance(action: 'next' | 'prev' | 'goto', stuntId?: number): Promise<void> {
  if (!event?.value) return
  busy.value = true
  error.value = ''
  try {
    live.value = await liveService.advanceLive(event.value.id, action, stuntId)
    showToast(
      live.value.current_stunt_id
        ? 'เลื่อนคิวแล้ว — ผู้ชมที่เปิดอยู่จะตามภายในไม่กี่วินาที'
        : 'อัปเดตคิวแล้ว',
    )
  } catch (e) {
    error.value = errorMessage(e)
  } finally {
    busy.value = false
  }
}

async function toggleViewerLock(): Promise<void> {
  if (!event?.value || !live.value || busy.value) return
  busy.value = true
  error.value = ''
  try {
    live.value = await liveService.setViewerLock(event.value.id, !live.value.viewer_locked)
    showToast(live.value.viewer_locked ? 'ล็อกหน้าจอผู้ชมแล้ว' : 'ปลดล็อกหน้าจอผู้ชมแล้ว')
  } catch (e) {
    error.value = errorMessage(e)
  } finally {
    busy.value = false
  }
}

function showScene(item: LiveQueueItem): void {
  if (item.stunt_id === live.value?.current_stunt_id) return
  void advance('goto', item.stunt_id)
}

// ── จัดคิว (เรียง/แทรก/ลบ) ────────────────────────────────────────
const insertId = ref<number | null>(null)
const insertCandidates = computed(() => {
  const inQueue = new Set(queue.value.map((q) => q.stunt_id))
  return naturalSortBy(
    stunts.value.filter((s) => !inQueue.has(s.id)),
    (s) => s.code,
  )
})

async function reorderQueue(newOrder: number[]): Promise<void> {
  if (!event?.value) return
  busy.value = true
  error.value = ''
  try {
    queue.value = await queueService.setQueue(event.value.id, newOrder)
    showToast('บันทึกคิวแล้ว')
  } catch (e) {
    error.value = errorMessage(e)
  } finally {
    busy.value = false
  }
}

function moveQueue(item: LiveQueueItem, delta: -1 | 1): void {
  const ids = queue.value.map((q) => q.stunt_id)
  const index = ids.indexOf(item.stunt_id)
  const target = index + delta
  if (index < 0 || target < 0 || target >= ids.length) return
  const [moved] = ids.splice(index, 1)
  ids.splice(target, 0, moved!)
  void reorderQueue(ids)
}

function removeQueueItem(item: LiveQueueItem): void {
  if (!event?.value) return
  busy.value = true
  error.value = ''
  queueService
    .removeQueue(event.value.id, item.stunt_id)
    .then((q) => {
      queue.value = q
      showToast('นำออกจากคิวแล้ว')
    })
    .catch((e) => {
      error.value = errorMessage(e)
    })
    .finally(() => {
      busy.value = false
    })
}

function insert(): void {
  if (!event?.value || insertId.value === null) return
  busy.value = true
  error.value = ''
  queueService
    .insertQueue(event.value.id, insertId.value, queue.value.length)
    .then((q) => {
      queue.value = q
      insertId.value = null
      showToast('เพิ่มเข้าท้ายคิวแล้ว')
    })
    .catch((e) => {
      error.value = errorMessage(e)
    })
    .finally(() => {
      busy.value = false
    })
}

// ── พรีวิวฉาก (ให้ความสำคัญกับ preview_url ภาพพิกเซลจริงก่อน แล้วค่อย fallback รูปอ้างอิง) ──
const stuntById = computed(() => new Map(stunts.value.map((s) => [s.id, s])))
const insertStunt = computed(() => (insertId.value !== null ? stuntById.value.get(insertId.value) ?? null : null))
const currentStunt = computed(() => (current.value ? stuntById.value.get(current.value.stunt_id) ?? null : null))
const nextStuntObj = computed(() => (nextItem.value ? stuntById.value.get(nextItem.value.stunt_id) ?? null : null))

const currentFallbackThumb = ref<string | null>(null)
const nextFallbackThumb = ref<string | null>(null)
let currentThumbSeq = 0
let nextThumbSeq = 0

function syncFallbackThumb(
  item: LiveQueueItem | null,
  target: typeof currentFallbackThumb,
  getSeq: () => number,
  nextSeq: () => number,
): void {
  const seq = nextSeq()
  target.value = null
  if (!item) return
  const stunt = stuntById.value.get(item.stunt_id)
  if (!stunt || stunt.preview_url || !stunt.thumbnail_path) return
  stuntsService
    .getMediaUrls(item.stunt_id)
    .then((urls) => {
      if (seq !== getSeq()) return
      target.value = urls.thumbnail_url
    })
    .catch(() => {
      // thumbnail เป็นของเสริม — โหลดไม่ได้ไม่ควรทำหน้าเด้ง
    })
}

watch(current, (item) => {
  syncFallbackThumb(
    item,
    currentFallbackThumb,
    () => currentThumbSeq,
    () => {
      currentThumbSeq += 1
      return currentThumbSeq
    },
  )
})

watch(nextItem, (item) => {
  syncFallbackThumb(
    item,
    nextFallbackThumb,
    () => nextThumbSeq,
    () => {
      nextThumbSeq += 1
      return nextThumbSeq
    },
  )
})

onMounted(async () => {
  await load()
  pollTimer = window.setInterval(() => void refreshState(), 8000)
})

onUnmounted(() => {
  if (pollTimer) window.clearInterval(pollTimer)
  if (toastTimer) window.clearTimeout(toastTimer)
})
</script>

<template>
  <div v-if="event" class="space-y-4">
    <p v-if="error" class="rounded-control border border-danger/30 bg-danger-soft px-3 py-2 text-caption text-danger">
      {{ error }}
    </p>

    <!-- Toast ลอย (auto-dismiss) -->
    <Transition name="toast">
      <div
        v-if="toast"
        role="status"
        class="pointer-events-none fixed inset-x-0 bottom-24 z-50 flex justify-center px-4 lg:bottom-8"
      >
        <div
          class="pointer-events-auto flex max-w-sm items-center gap-2 rounded-control border border-ok-line bg-surface px-4 py-2.5 text-sm font-semibold text-ink-1 shadow-sheet"
        >
          <i class="bi bi-check-circle-fill text-ok-strong" aria-hidden="true" />
          <span class="min-w-0">{{ toast }}</span>
        </div>
      </div>
    </Transition>

    <div class="flex flex-wrap items-center justify-between gap-2">
      <div>
        <h2 class="font-display text-title-l font-bold text-ink-1">คิวสดวันแข่ง</h2>
        <p class="text-caption text-ink-2">
          {{ mode === 'live' ? 'โหมดควบคุมสด — กดปุ่ม “แสดง” หรือ “ถัดไป” เพื่อเปลี่ยนฉากให้ผู้ชม' : 'โหมดจัดลำดับคิว — ปรับลำดับได้ปลอดภัยโดยไม่เปลี่ยนฉากสด' }}
        </p>
      </div>
    </div>

    <AppTabs :tabs="tabs" :model-value="mode" @update:model-value="(k) => (mode = k === 'queue' ? 'queue' : 'live')" />

    <div v-if="loading" class="h-44 rounded-card border border-line bg-surface skeleton-shimmer" />

    <!-- โหมด 1: ควบคุมสด -->
    <template v-else-if="mode === 'live'">
      <AppCard :padded="true">
        <div v-if="live" class="mb-3 flex flex-wrap items-center gap-2">
          <AppButton
            variant="secondary"
            :disabled="busy || (!live.viewer_locked && (!live.is_active || currentIndex === null))"
            @click="toggleViewerLock"
          >
            <i :class="live.viewer_locked ? 'bi bi-unlock' : 'bi bi-lock'" aria-hidden="true" />
            {{ live.viewer_locked ? 'ปลดล็อกหน้าจอผู้ชม' : 'ล็อกหน้าจอผู้ชม' }}
          </AppButton>
          <span class="text-caption text-ink-2">
            {{ live.viewer_locked ? 'ล็อกอยู่ ผู้ชมจะตามคิวสดของงานนี้' : 'เมื่อเปิดล็อก ผู้ชมจะถูกพากลับมาที่คิวปัจจุบัน' }}
          </span>
        </div>
        <p v-if="queue.length === 0" class="rounded-control bg-warn-soft p-3 text-caption text-warn">
          คิวยังว่าง — สลับไปแท็บ “จัดลำดับคิว” เพื่อเพิ่มฉาก แล้วเผยแพร่งานก่อนคุมคิวสด
        </p>

        <template v-else>
          <!-- ฉากปัจจุบัน + ฉากถัดไป (มีภาพ Preview ทั้งคู่) -->
          <div class="grid gap-3 md:grid-cols-2">
            <!-- กำลังแสดง -->
            <div class="flex gap-3 rounded-control bg-canvas p-3">
              <StuntThumb
                :code="current ? current.code : '—'"
                :preview-url="currentStunt?.preview_url"
                :fallback-url="currentFallbackThumb"
                class="h-20 w-28 shrink-0 text-lg"
              />
              <div class="min-w-0 flex-1">
                <div class="flex flex-wrap items-center gap-1.5">
                  <span
                    class="inline-flex shrink-0 items-center gap-1.5 rounded-full px-2 py-0.5 text-[11px] font-semibold"
                    :class="live?.is_active ? 'bg-ok-tint text-ok-strong' : 'bg-surface text-ink-3'"
                  >
                    <span v-if="live?.is_active" class="h-1.5 w-1.5 rounded-full bg-ok-bright animate-pulse" aria-hidden="true" />
                    {{ live?.is_active ? 'กำลังแสดงสด' : 'ยังไม่เริ่ม' }}
                  </span>
                  <span
                    v-if="current"
                    class="shrink-0 rounded-full px-2 py-0.5 text-[10px] font-bold"
                    :class="current.side === 'A' ? 'bg-brand-tint text-brand' : 'bg-surface text-ink-2'"
                  >
                    ด้าน {{ current.side }}
                  </span>
                </div>
                <div data-testid="now-playing-title" class="mt-1 truncate font-display text-title-m font-bold text-ink-1">
                  {{ current ? `${current.code} ${current.title}` : '— ยังไม่เลือกฉาก —' }}
                </div>
                <div v-if="current && currentPos" class="mt-0.5 text-caption text-ink-2">
                  ฉากที่ {{ currentPos }} จาก {{ queue.length }}
                </div>
              </div>
            </div>

            <!-- ฉากถัดไป -->
            <div class="flex gap-3 rounded-control bg-canvas p-3">
              <StuntThumb
                :code="nextItem ? nextItem.code : 'จบ'"
                :preview-url="nextStuntObj?.preview_url"
                :fallback-url="nextFallbackThumb"
                :muted="!nextItem"
                class="h-20 w-28 shrink-0 text-lg"
              />
              <div class="min-w-0 flex-1">
                <div class="flex flex-wrap items-center gap-1.5">
                  <span class="rounded-full bg-surface px-2 py-0.5 text-[11px] font-semibold text-ink-2">
                    ถัดไปในคิว
                  </span>
                  <span
                    v-if="nextItem"
                    class="shrink-0 rounded-full px-2 py-0.5 text-[10px] font-bold"
                    :class="nextItem.side === 'A' ? 'bg-brand-tint text-brand' : 'bg-surface text-ink-2'"
                  >
                    ด้าน {{ nextItem.side }}
                  </span>
                </div>
                <div class="mt-1 truncate font-display text-base font-bold text-ink-1">
                  {{ nextItem ? `${nextItem.code} ${nextItem.title}` : '— สิ้นสุดคิว —' }}
                </div>
                <div class="mt-0.5 text-caption text-ink-3">
                  {{ nextItem ? 'กด “ถัดไป” เพื่อส่งฉากนี้ขึ้นจอผู้ชม' : 'ไม่มีฉากถัดไปต่อจากนี้' }}
                </div>
              </div>
            </div>
          </div>

          <!-- ก่อนหน้า / ถัดไป -->
          <div class="mt-3 grid grid-cols-2 gap-2">
            <AppButton size="lg" variant="secondary" :disabled="busy || !canPrev" @click="advance('prev')">
              <i class="bi bi-chevron-left" aria-hidden="true" /> ก่อนหน้า
            </AppButton>
            <AppButton size="lg" :disabled="busy || !canNext" @click="advance('next')">
              ถัดไป <i class="bi bi-chevron-right" aria-hidden="true" />
            </AppButton>
          </div>

          <p v-if="!live?.viewer_locked" class="mt-2 text-[11px] text-ink-3">
            ผู้ชมที่เปิดหน้าโฟกัสจะเลื่อนตามอัตโนมัติ (SSE) · ถ้าผู้ชมปิด “ตามคิวสด” ไว้ เขาจะยังเลื่อนเองได้
          </p>
        </template>
      </AppCard>

      <!-- รายการคิวแบบปลอดภัย: คลิกทั้งแถวไม่สลับฉาก ต้องกดปุ่ม "แสดง" เท่านั้น -->
      <AppCard v-if="queue.length > 0" :padded="true">
        <div class="mb-2 flex items-center justify-between gap-2">
          <h3 class="font-display text-title-m font-bold">รายการคิว ({{ queue.length }} ฉาก)</h3>
          <span class="text-caption text-ink-3">กด “แสดง” เพื่อข้ามไปฉากนั้น</span>
        </div>
        <ol class="divide-y divide-line">
          <li
            v-for="(item, i) in queue"
            :key="item.stunt_id"
            class="flex items-center gap-2.5 py-2.5 first:pt-0 last:pb-0"
            :class="item.stunt_id === live?.current_stunt_id ? 'bg-brand-tint/50 -mx-2 px-2 rounded-control' : ''"
          >
            <span class="w-6 shrink-0 text-center font-mono text-xs text-ink-3">
              {{ String(i + 1).padStart(2, '0') }}
            </span>
            <StuntThumb
              :code="item.code"
              :preview-url="stuntById.get(item.stunt_id)?.preview_url"
              class="h-10 w-16 shrink-0 text-xs"
            />
            <span
              class="shrink-0 rounded-full px-2 py-0.5 text-[10px] font-bold"
              :class="item.side === 'A' ? 'bg-brand-tint text-brand' : 'bg-canvas text-ink-2'"
            >
              {{ item.side }}
            </span>
            <span class="min-w-0 flex-1 truncate text-sm text-ink-1">
              <span class="font-semibold">{{ item.code }}</span> {{ item.title }}
            </span>
            <span
              v-if="item.stunt_id === live?.current_stunt_id"
              class="shrink-0 rounded-full bg-brand px-2.5 py-1 text-[11px] font-bold text-white"
            >
              กำลังแสดง
            </span>
            <AppButton
              v-else
              size="sm"
              variant="secondary"
              :disabled="busy"
              @click="showScene(item)"
            >
              แสดง
            </AppButton>
          </li>
        </ol>
      </AppCard>
    </template>

    <!-- โหมด 2: จัดลำดับคิว (แก้ไขลำดับโดยไม่เสี่ยงสลับฉากสด) -->
    <AppCard v-else :padded="true">
      <h3 class="font-display text-title-m font-bold mb-1">จัดลำดับคิวแสดง</h3>
      <p class="text-caption text-ink-2 mb-3">
        ปรับลำดับขึ้น/ลงหรือเพิ่ม-ลดฉากในคิวได้อย่างปลอดภัยโดยไม่เปลี่ยนฉากที่กำลังแสดงสด
      </p>

      <ol v-if="queue.length > 0" class="divide-y divide-line">
        <li
          v-for="(item, i) in queue"
          :key="item.stunt_id"
          class="flex items-center gap-1.5 py-2 first:pt-0 last:pb-0"
        >
          <span class="w-6 shrink-0 text-center font-mono text-xs text-ink-3">
            {{ String(i + 1).padStart(2, '0') }}
          </span>
          <StuntThumb
            :code="item.code"
            :preview-url="stuntById.get(item.stunt_id)?.preview_url"
            class="h-9 w-14 shrink-0 text-xs"
          />
          <span
            class="shrink-0 rounded-full px-1.5 py-0.5 text-[10px] font-bold"
            :class="item.side === 'A' ? 'bg-brand-tint text-brand' : 'bg-canvas text-ink-2'"
          >
            {{ item.side }}
          </span>
          <span class="min-w-0 flex-1 truncate text-sm text-ink-1">
            <span class="font-semibold">{{ item.code }}</span> {{ item.title }}
          </span>
          <IconButton
            icon="bi-arrow-up"
            :label="`เลื่อนฉาก ${item.code} ขึ้นหนึ่งลำดับ`"
            :disabled="busy || i === 0"
            @click="moveQueue(item, -1)"
          />
          <IconButton
            icon="bi-arrow-down"
            :label="`เลื่อนฉาก ${item.code} ลงหนึ่งลำดับ`"
            :disabled="busy || i === queue.length - 1"
            @click="moveQueue(item, 1)"
          />
          <IconButton
            icon="bi-trash3"
            danger
            :label="`นำฉาก ${item.code} ออกจากคิว`"
            :disabled="busy"
            @click="removeQueueItem(item)"
          />
        </li>
      </ol>
      <p v-else class="rounded-control bg-canvas p-4 text-center text-caption text-ink-3">
        คิวยังว่าง — เพิ่มฉากจากรายการด้านล่าง
      </p>

      <div class="mt-4 flex flex-wrap items-end gap-2 border-t border-line pt-4">
        <StuntThumb
          v-if="insertStunt"
          :code="insertStunt.code"
          :preview-url="insertStunt.preview_url"
          class="h-11 w-16 shrink-0 text-xs"
        />
        <div class="min-w-0 flex-1">
          <label class="block text-caption font-semibold text-ink-2 mb-1">เพิ่มฉากเข้าคิว</label>
          <select v-model.number="insertId" class="field">
            <option :value="null">— เลือกฉาก —</option>
            <option v-for="s in insertCandidates" :key="s.id" :value="s.id">
              {{ s.code }} {{ s.title }} · ด้าน {{ s.side }}
            </option>
          </select>
        </div>
        <AppButton :disabled="busy || insertId === null" @click="insert">เพิ่มเข้าท้ายคิว</AppButton>
      </div>
    </AppCard>
  </div>
</template>

<style scoped>
.toast-enter-active,
.toast-leave-active {
  transition:
    opacity 0.2s ease,
    transform 0.2s ease;
}
.toast-enter-from,
.toast-leave-to {
  opacity: 0;
  transform: translateY(8px);
}
</style>
