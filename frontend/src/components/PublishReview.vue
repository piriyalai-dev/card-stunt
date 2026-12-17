<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import StuntThumb from '@/components/StuntThumb.vue'
import AppButton from '@/components/ui/AppButton.vue'
import AppModal from '@/components/ui/AppModal.vue'
import { STUNT_STATUS } from '@/constants/status'
import type { ApiError } from '@/services/api'
import { getPublishReview, publishRelease } from '@/services/events'
import { useAuthStore } from '@/stores/auth'
import type { PublishReview, PublishReviewDifference } from '@/types/domain'

const props = defineProps<{ eventId: number }>()
const route = useRoute()
const router = useRouter()
const auth = useAuthStore()
const hash = '#publish-review'
const open = ref(false)
const review = ref<PublishReview | null>(null)
const error = ref('')
const loading = ref(false)
const publishing = ref(false)
const actionError = ref('')
const actionMessage = ref('')
const pendingRequest = ref<{ revision: string; id: string } | null>(null)
const pending = computed(() => review.value?.scenes.filter(s => s.status !== 'published') ?? [])
const first = computed(() => review.value?.scenes.find(s => s.queue_number === 1 && s.stand_name))
const canConfirm = computed(() => review.value?.field_state === 'closed'
  && review.value.scenes.length > 0
  && review.value.projected_version !== null
  && review.value.invalid_queue_count === 0
  && Boolean(first.value))
const time = new Intl.DateTimeFormat('th-TH', {
  dateStyle: 'medium', timeStyle: 'short', timeZone: 'Asia/Bangkok',
})
function localTime(value: string) {
  return time.format(new Date(value))
}
function newRequestId() {
  if (typeof crypto !== 'undefined' && typeof crypto.randomUUID === 'function') return crypto.randomUUID()
  return 'xxxxxxxx-xxxx-4xxx-yxxx-xxxxxxxxxxxx'.replace(/[xy]/g, char => {
    const value = Math.floor(Math.random() * 16)
    return (char === 'x' ? value : (value % 4) + 8).toString(16)
  })
}
function errorDetail(e: unknown) {
  const detail = (e as ApiError).detail
  if (typeof detail === 'string') return detail
  if (detail && typeof detail === 'object' && 'message' in detail) {
    const message = (detail as { message?: unknown }).message
    if (typeof message === 'string') return message
  }
  return ''
}
function diffLabel(diff: PublishReviewDifference) {
  const scene = [diff.code, diff.title].filter(Boolean).join(' · ')
  const suffix = scene ? ` ${scene}` : ''
  switch (diff.kind) {
    case 'scene_added': return `เพิ่มฉาก${suffix}`
    case 'scene_removed': return `นำฉาก${suffix} ออก`
    case 'scene_changed': return `เปลี่ยนเนื้อหาฉาก${suffix}`
    case 'scene_reordered': return 'ลำดับฉากเปลี่ยน'
    case 'queue_changed': return 'ชุดคิวเปลี่ยน'
    case 'stands_changed': return 'รูปทรงแสตนเปลี่ยน'
    case 'palettes_changed': return 'ชุดสีเปลี่ยน'
    case 'settings_changed': return 'ตั้งค่าการเผยแพร่หรือช่วงเวลาเปลี่ยน'
    default: return 'มีการเปลี่ยนแปลง'
  }
}

let request = 0
let openedHere = false
function show() {
  openedHere = true
  void router.push({ path: route.path, query: route.query, hash })
}
function close() {
  if (openedHere) router.back()
  else void router.replace({ path: route.path, query: route.query, hash: '' })
}

async function load() {
  const id = ++request
  loading.value = true
  error.value = ''
  try {
    const data = await getPublishReview(props.eventId)
    if (id !== request) return
    if (data.event_id !== props.eventId) throw new Error('event mismatch')
    review.value = data
  } catch (e) {
    if (id !== request) return
    const status = (e as ApiError).status
    review.value = null
    error.value = status === 403 ? 'ไม่มีสิทธิ์ตรวจผลเผยแพร่ของงานนี้' : 'โหลดผลตรวจไม่ได้'
  } finally {
    if (id === request) loading.value = false
  }
}

async function confirmPublish() {
  const data = review.value
  if (!data || !canConfirm.value || publishing.value) return
  if (!pendingRequest.value || pendingRequest.value.revision !== data.review_revision) {
    pendingRequest.value = { revision: data.review_revision, id: newRequestId() }
  }
  publishing.value = true
  actionError.value = ''
  actionMessage.value = ''
  try {
    const result = await publishRelease(props.eventId, {
      request_id: pendingRequest.value.id,
      expected_review_revision: data.review_revision,
    })
    if (result.event_id !== props.eventId) throw new Error('event mismatch')
    pendingRequest.value = null
    actionMessage.value = `เผยแพร่แล้ว v.${result.published_version}`
    await load()
  } catch (e) {
    const status = (e as ApiError).status
    if (status === 409) {
      pendingRequest.value = null
      actionError.value = 'ข้อมูลหรือสถานะรอบสนามเปลี่ยนแล้ว ระบบตรวจใหม่ให้แล้ว กรุณาทบทวนก่อนยืนยัน'
      await load()
    } else if (status === 403) {
      pendingRequest.value = null
      actionError.value = 'ไม่มีสิทธิ์เผยแพร่งานนี้'
    } else if (status === 400) {
      pendingRequest.value = null
      actionError.value = errorDetail(e) || 'ข้อมูลยังไม่พร้อมเผยแพร่'
    } else {
      actionError.value = 'เผยแพร่ไม่สำเร็จ ลองยืนยันซ้ำหรือตรวจข้อมูลอีกครั้ง'
    }
  } finally {
    publishing.value = false
  }
}

function syncPanel() {
  ++request
  review.value = null
  actionError.value = ''
  actionMessage.value = ''
  pendingRequest.value = null
  open.value = route.hash === hash && Number(route.params.eventId) === props.eventId
  if (open.value) void load()
  else openedHere = false
}
watch([() => route.hash, () => props.eventId, () => auth.user?.id], syncPanel)
onMounted(syncPanel)
onBeforeUnmount(() => { ++request })
</script>

<template>
  <AppButton
    variant="secondary"
    class="!h-auto min-h-[48px] max-w-full !whitespace-normal py-2"
    @click="show"
  >
    <template #icon><i class="bi bi-journal-check" aria-hidden="true" /></template>
    ตรวจผลเผยแพร่
  </AppButton>

  <AppModal :model-value="open" title="ตรวจผลเผยแพร่" size="lg" @update:model-value="close">
    <div class="space-y-4 text-sm text-ink-1 [overflow-wrap:anywhere]">
      <p v-if="loading && !review" role="status" class="text-ink-2">กำลังตรวจข้อมูลทั้งงาน…</p>
      <div v-else-if="error" role="alert" class="space-y-2">
        <p class="text-danger">{{ error }}</p>
        <AppButton variant="secondary" class="min-h-[48px]" @click="load">ลองใหม่</AppButton>
      </div>
      <template v-else-if="review">
        <div>
          <h3 class="text-base font-bold">{{ review.name }}</h3>
          <p class="text-caption text-ink-2">ข้อมูล ณ {{ localTime(review.as_of) }} น. (ไทย)</p>
        </div>
        <p class="rounded-control bg-warn-soft px-3 py-2 text-warn">
          <span v-if="review.field_state === 'open'"><strong>ดูผลกระทบเท่านั้น</strong> · รอบสนามกำลังเปิด จึงยังเผยแพร่ไม่ได้</span>
          <span v-else-if="review.field_state === 'closed'"><strong>รอบสนามปิดแล้ว</strong> · ยืนยันได้หลังจากทบทวนรายการด้านล่าง</span>
          <span v-else><strong>ดูผลกระทบเท่านั้น</strong> · ยังยืนยันสถานะรอบสนามไม่ได้ จึงยังเผยแพร่ไม่ได้</span>
        </p>
        <section class="space-y-1">
          <h3 class="font-bold">ผลของการเผยแพร่ทั้งงาน</h3>
          <p v-if="!review.scenes.length">ยังไม่มีฉากสำหรับเผยแพร่</p>
          <template v-else>
            <p>เผยแพร่ทุกฉาก เปิดผู้ชมและเริ่มคิวแรก</p>
            <p class="tabular-nums">
              {{ review.published_version ? 'ฉบับที่เผยแพร่ v.' + review.published_version : 'ยังไม่เคยเผยแพร่' }}
              · {{ review.projected_version === null ? 'ยังระบุฉบับถัดไปไม่ได้' : 'คาดว่าเป็น v.' + review.projected_version }}
            </p>
            <p>เผยแพร่แล้ว {{ review.scenes.length - pending.length }}/{{ review.scenes.length }} ฉาก · รอเผยแพร่ {{ pending.length }} ฉาก</p>
            <p v-if="!review.comparison_available" class="text-ink-2">เทียบฉบับเก่าไม่ได้</p>
            <p v-else-if="!review.differences.length" class="text-ink-2">ไม่พบความต่างจากฉบับเผยแพร่ล่าสุด</p>
            <div v-else class="space-y-1">
              <p class="font-semibold">ความต่างจากฉบับเผยแพร่ล่าสุด</p>
              <ul class="list-disc space-y-1 pl-5">
                <li v-for="(diff, index) in review.differences" :key="`${diff.kind}-${diff.stunt_id ?? index}`">
                  {{ diffLabel(diff) }}
                </li>
              </ul>
            </div>
            <p v-if="review.queue_source === 'library'">ชุดคิวว่าง จะสร้างตามลำดับคลัง {{ review.queue_count }} คิว</p>
            <p v-else>ใช้ชุดเดิม {{ review.queue_count }} คิว ไม่เพิ่มฉากใหม่ให้อัตโนมัติ</p>
            <p v-if="review.invalid_queue_count" class="text-danger">ตรวจสอบคิวที่อ้างถึงฉากหรือแสตนไม่ได้ {{ review.invalid_queue_count }} รายการ</p>
            <p v-if="first" class="font-semibold">คิวแรก · {{ first.code }} · ด้าน {{ first.side }} · {{ first.title }} · {{ first.stand_name }}</p>
            <p v-else class="text-danger">ระบุคิวแรกไม่ได้</p>
          </template>
        </section>
        <section class="space-y-1 border-t border-line pt-3">
          <h3 class="font-bold">การเข้าถึงของนักเรียน</h3>
          <p>ลิงก์ผู้ชม{{ review.public_access_enabled ? 'เปิดอยู่' : 'ปิดอยู่' }} · ต้องมีชื่อในผัง</p>
          <p v-if="review.viewer_locked" class="font-semibold text-warn">ยังล็อกการเข้าดู แม้เปิดลิงก์ผู้ชม</p>
          <p v-if="review.live_viewer_locked">บังคับตามคิวสดเมื่อเริ่มแสดง</p>
          <p v-if="review.viewer_access_start">เริ่ม {{ localTime(review.viewer_access_start) }} น. (ไทย)</p>
          <p v-if="review.viewer_access_end">สิ้นสุด {{ localTime(review.viewer_access_end) }} น. (ไทย)</p>
          <p v-if="!review.viewer_access_start && !review.viewer_access_end">ไม่จำกัดช่วงเวลา</p>
        </section>
        <section class="space-y-1 border-t border-line pt-3">
          <h3 class="font-bold">ชุดสี</h3>
          <p v-for="palette in review.palettes" :key="palette.side" :class="{ 'text-warn': !palette.color_count }">
            ด้าน {{ palette.side }} · {{ palette.name ?? 'ยังไม่ได้กำหนดชุดสี' }}
            <template v-if="palette.name"> · {{ palette.color_count }} สี</template>
          </p>
        </section>
        <section v-if="review.scenes.length">
          <h3 class="pb-2 font-bold">ทุกฉากตามลำดับคลัง</h3>
          <ul class="divide-y divide-line border-y border-line">
            <li v-for="scene in review.scenes" :key="scene.id" class="flex flex-wrap items-center gap-3 py-3">
              <StuntThumb v-if="scene.preview_url" :code="scene.code" :preview-url="scene.preview_url" class="h-14 w-24 max-w-full text-caption" />
              <div class="min-w-0 flex-[1_1_10rem]">
                <p class="font-semibold">{{ scene.code }} · ด้าน {{ scene.side }} · {{ scene.title }}</p>
                <p class="text-ink-2">{{ scene.stand_name ?? 'ไม่พบแสตน' }} · {{ scene.queue_number ? 'คิว ' + scene.queue_number : 'นอกชุดคิว' }}</p>
                <p :class="scene.status === 'published' ? 'text-ink-2' : 'text-warn'">
                  {{ scene.status === 'ready' ? 'พร้อมเผยแพร่' : STUNT_STATUS[scene.status].label }}
                  <span v-if="!scene.preview_url"> · ไม่มีภาพพรีวิว</span>
                </p>
              </div>
            </li>
          </ul>
        </section>
        <p v-if="actionError" role="alert" class="rounded-control border border-danger/30 bg-danger-soft px-3 py-2 text-danger">
          {{ actionError }}
        </p>
        <p v-if="actionMessage" role="status" class="rounded-control border border-ok-line bg-ok-soft px-3 py-2 font-semibold text-ok-strong">
          {{ actionMessage }}
        </p>
        <p v-if="review.field_state === 'closed' && !canConfirm" class="text-danger">
          ยังยืนยันไม่ได้ เพราะต้องมีแสตน ฉาก และคิวที่พร้อมเผยแพร่ครบถ้วน
        </p>
        <div class="flex flex-wrap gap-2 border-t border-line pt-3">
          <AppButton
            v-if="canConfirm"
            variant="primary"
            class="!h-auto min-h-[48px] max-w-full !whitespace-normal py-2"
            :loading="publishing"
            :disabled="loading || publishing"
            @click="confirmPublish"
          >
            ยืนยันเผยแพร่ทั้งงาน
          </AppButton>
          <AppButton variant="secondary" class="!h-auto min-h-[48px] max-w-full !whitespace-normal py-2" :loading="loading" :disabled="publishing" @click="load">
            ตรวจข้อมูลอีกครั้ง
          </AppButton>
        </div>
      </template>
    </div>
  </AppModal>
</template>
