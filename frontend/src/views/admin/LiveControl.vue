<script setup lang="ts">
/**
 * 📡 คุมคิวสด (staff) — จัดคิวล่วงหน้า (เรียง/แทรก/ลบ) + กด next/prev/goto แล้วผู้ชมตาม
 *
 * ⚠️ การกด advance **ไม่แทนที่** การทำงานฝั่งผู้ชม: ผู้ชมยังเลื่อนเองได้และจะกลับมา
 *    ตามคิวสดเมื่อกดเปิด "ตามคิวสด" อีกครั้ง ⇒ หน้า admin ต้องบอกเรื่องนี้ให้ชัด
 */
import { computed, onMounted, onUnmounted, ref, watch } from 'vue'
import AppButton from '@/components/ui/AppButton.vue'
import AppCard from '@/components/ui/AppCard.vue'
import IconButton from '@/components/ui/IconButton.vue'
import { useEventContext } from '@/composables/eventContext'
import { errorMessage } from '@/lib/format'
import { absoluteApiUrl } from '@/services/publicApi'
import * as liveService from '@/services/live'
import * as queueService from '@/services/queue'
import * as stuntsService from '@/services/stunts'
import type { LiveAdminState, LiveQueueItem, StuntOut } from '@/types/domain'

const ctx = useEventContext()
const event = ctx?.event

const live = ref<LiveAdminState | null>(null)
const stunts = ref<StuntOut[]>([])
const queue = ref<LiveQueueItem[]>([])
const selectedId = ref<number | null>(null)
const loading = ref(true)
const busy = ref(false)
const error = ref('')

/** ข้อความยืนยันแบบ toast ลอย — แทนแบนเนอร์ inline เดิม (auto-dismiss ~3s) */
const toast = ref('')
let toastTimer: number | null = null

let pollTimer: number | null = null

const current = computed(() => queue.value.find((q) => q.stunt_id === live.value?.current_stunt_id) ?? null)
const currentPos = computed(() => {
  if (!live.value || live.value.current_index === null) return null
  return live.value.current_index + 1
})

/** ปุ่ม ก่อนหน้า/ถัดไป — ปิดเมื่ออยู่ขอบคิว (หรือยังไม่มีฉากปัจจุบัน) */
const canPrev = computed(() => {
  const i = live.value?.current_index
  if (i === null || i === undefined) return false
  return i > 0
})
const canNext = computed(() => {
  if (queue.value.length === 0) return false
  const i = live.value?.current_index
  if (i === null || i === undefined) return true // ยังไม่เลือก → next เริ่มฉากแรก
  return i < queue.value.length - 1
})

const viewerPath = computed(() => (event?.value ? `/e/${event.value.slug}` : null))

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
    if (selectedId.value === null && state.current_stunt_id !== null) {
      selectedId.value = state.current_stunt_id
    }
  } catch (e) {
    error.value = errorMessage(e)
  } finally {
    loading.value = false
  }
}

async function refreshState(): Promise<void> {
  if (!event?.value || busy.value) return
  try {
    live.value = await liveService.getLive(event.value.id)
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
    selectedId.value = live.value.current_stunt_id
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

function gotoSelected(): void {
  if (selectedId.value === null) return
  // ไม่ต้องส่ง request ถ้าเลือกฉากที่กำลังแสดงอยู่แล้ว
  if (selectedId.value === live.value?.current_stunt_id) return
  void advance('goto', selectedId.value)
}

/** คลิกแถวคิว → ข้ามไปฉากนั้น (ข้ามถ้าเป็นฉากปัจจุบันอยู่แล้ว) */
function jumpTo(item: LiveQueueItem): void {
  if (item.stunt_id === live.value?.current_stunt_id) return
  void advance('goto', item.stunt_id)
}

// ── จัดคิว (เรียง/แทรก/ลบ) ────────────────────────────────────────
const insertId = ref<number | null>(null)
const insertCandidates = computed(() => {
  const inQueue = new Set(queue.value.map((q) => q.stunt_id))
  return stunts.value.filter((s) => !inQueue.has(s.id))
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

// ── ภาพตัวอย่างฉากปัจจุบัน (signed URL) ──────────────────────────
const currentThumb = ref<string | null>(null)
let thumbSeq = 0

watch(current, (item) => {
  thumbSeq += 1
  const seq = thumbSeq
  currentThumb.value = null
  if (!item) return
  // มี thumbnail_path ใน StuntOut → ค่อยเรียก signed URL (ฉากวาดมือจะไม่มี thumbnail)
  const stunt = stunts.value.find((s) => s.id === item.stunt_id)
  if (!stunt?.thumbnail_path) return
  stuntsService
    .getMediaUrls(item.stunt_id)
    .then((urls) => {
      if (seq !== thumbSeq) return
      currentThumb.value = absoluteApiUrl(urls.thumbnail_url)
    })
    .catch(() => {
      // thumbnail เป็นของเสริม — โหลดไม่ได้ไม่ควรทำหน้าเด้ง
    })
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

    <!-- Deck "กำลังแสดง" -->
    <AppCard :padded="true">
      <div class="flex items-center justify-between gap-3">
        <h3 class="font-display text-title-m font-bold">คิวสดวันแข่ง</h3>
        <a
          v-if="viewerPath"
          :href="viewerPath"
          target="_blank"
          rel="noopener"
          class="inline-flex h-11 items-center gap-1.5 rounded-control border border-line bg-surface px-3 text-[13px] font-semibold text-ink-2 hover:text-brand"
        >
          <i class="bi bi-box-arrow-up-right" aria-hidden="true" />
          เปิดหน้าผู้ชม
        </a>
      </div>

      <div v-if="loading" class="mt-4 h-36 rounded-control bg-canvas skeleton-shimmer" />

      <template v-else>
        <p v-if="queue.length === 0" class="mt-4 rounded-control bg-warn-soft p-3 text-caption text-warn">
          คิวยังว่าง — เพิ่มฉากลงคิวด้านล่าง แล้วเผยแพร่งานก่อนคุมคิวสด
        </p>

        <template v-else>
          <!-- ฉากปัจจุบัน: thumbnail + ชื่อ + ด้าน + สถานะสด -->
          <div class="mt-4 flex gap-3 rounded-control border border-line bg-surface p-3">
            <div class="grid h-20 w-20 shrink-0 place-items-center overflow-hidden rounded-control bg-canvas">
              <img
                v-if="currentThumb"
                :src="currentThumb"
                alt=""
                class="h-full w-full object-cover"
              />
              <span v-else class="font-mono text-lg font-bold text-ink-2">
                {{ current ? current.code : '—' }}
              </span>
            </div>
            <div class="min-w-0 flex-1">
              <div class="flex flex-wrap items-center gap-1.5">
                <span
                  v-if="current"
                  class="shrink-0 rounded-full px-2 py-0.5 text-[10px] font-bold"
                  :class="current.side === 'A' ? 'bg-brand-tint text-brand' : 'bg-canvas text-ink-2'"
                >
                  ด้าน {{ current.side }}
                </span>
                <span
                  class="inline-flex shrink-0 items-center gap-1.5 rounded-full px-2 py-0.5 text-[11px] font-semibold"
                  :class="live?.is_active ? 'bg-ok-tint text-ok-strong' : 'bg-canvas text-ink-3'"
                >
                  <span v-if="live?.is_active" class="h-1.5 w-1.5 rounded-full bg-ok-bright animate-pulse" aria-hidden="true" />
                  {{ live?.is_active ? 'กำลังแสดงสด' : 'ยังไม่เริ่ม' }}
                </span>
              </div>
              <div data-testid="now-playing-title" class="mt-1 truncate font-display text-title-m font-bold">
                {{ current ? `${current.code} ${current.title}` : '— ยังไม่เลือกฉาก —' }}
              </div>
              <div v-if="current && currentPos" class="mt-0.5 text-caption text-ink-2">
                ฉากที่ {{ currentPos }} จาก {{ queue.length }}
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

          <!-- ข้ามไปฉาก (เลือกแล้วไปทันที) -->
          <div class="mt-3">
            <label for="quick-jump" class="mb-1 block text-caption font-semibold text-ink-2">ข้ามไปฉาก</label>
            <select
              id="quick-jump"
              v-model.number="selectedId"
              class="field"
              @change="gotoSelected"
            >
              <option v-for="(item, i) in queue" :key="item.stunt_id" :value="item.stunt_id">
                {{ String(i + 1).padStart(2, '0') }} · {{ item.code }} {{ item.title }} · ด้าน {{ item.side }}
              </option>
            </select>
          </div>

          <p class="mt-2 text-[11px] text-ink-3">
            ผู้ชมที่เปิดหน้าโฟกัสจะเลื่อนตามอัตโนมัติ (SSE) · ถ้าผู้ชมปิด “ตามคิวสด” ไว้ เขาจะยังเลื่อนเองได้
          </p>
        </template>
      </template>
    </AppCard>

    <!-- จัดคิว -->
    <AppCard :padded="true">
      <h3 class="font-display text-title-m font-bold mb-1">จัดคิวแสดง</h3>
      <p class="text-caption text-ink-2 mb-3">
        เรียงลำดับที่จะแสดงล่วงหน้า — กดแถวเพื่อข้ามไปฉากนั้น หรือกด ▲▼/🗑 จัดลำดับ
      </p>

      <ol v-if="queue.length > 0" class="space-y-1.5">
        <li
          v-for="(item, i) in queue"
          :key="item.stunt_id"
          class="flex items-center gap-1 rounded-control border px-2 py-1.5"
          :class="item.stunt_id === live?.current_stunt_id ? 'border-brand bg-brand-tint' : 'border-line bg-surface'"
        >
          <button
            type="button"
            class="flex min-w-0 flex-1 items-center gap-2 rounded-[8px] px-1 py-1 text-left"
            :aria-label="`ข้ามไปฉาก ${item.code} ${item.title}`"
            @click="jumpTo(item)"
          >
            <span class="w-5 shrink-0 text-center font-mono text-[11px] text-ink-3">
              {{ String(i + 1).padStart(2, '0') }}
            </span>
            <span
              class="shrink-0 rounded-full px-1.5 py-0.5 text-[10px] font-bold"
              :class="item.side === 'A' ? 'bg-brand-tint text-brand' : 'bg-canvas text-ink-2'"
            >
              {{ item.side }}
            </span>
            <span class="min-w-0 flex-1 truncate text-sm">
              <span class="font-semibold">{{ item.code }}</span> {{ item.title }}
            </span>
          </button>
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

      <div class="mt-4 flex flex-wrap items-end gap-2">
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
