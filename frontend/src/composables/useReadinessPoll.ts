import { computed, onMounted, onUnmounted, ref } from 'vue'
import { fetchReadiness, mergeReadiness } from '@/services/readiness'
import type { EventReadiness } from '@/types/presence'

const POLL_MS = 3000

/**
 * Poll readiness ทุก 3 วิ เมื่อแท็บ visible; ETag/304 ลด bandwidth
 * - 304: คงข้อมูลเดิม + ถือว่า poll สำเร็จ (banner stale ไม่ขึ้น)
 * - error: คงข้อมูลเดิมไว้ (ห้ามล้างผังจนกว่าจะได้ข้อมูลใหม่)
 * - 403/404: หยุด poll และแสดงสถานะ fatal
 */
export function useReadinessPoll(eventId: () => number | null) {
  const data = ref<EventReadiness | null>(null)
  const etag = ref<string | null>(null)
  const receivedAt = ref(0)
  const now = ref(Date.now())
  const loading = ref(true)
  const error = ref('')
  const failures = ref(0)
  const fatal = ref(false)

  let timer: number | null = null
  let nowTimer: number | null = null
  let controller: AbortController | null = null
  let inFlight = false
  let stopped = true
  let visible = true

  const stale = computed(
    () =>
      failures.value >= 2
      || (receivedAt.value > 0 && now.value - receivedAt.value > 10_000),
  )
  const dataAgeMs = computed(() =>
    receivedAt.value > 0 ? Math.max(0, now.value - receivedAt.value) : null,
  )

  async function poll(): Promise<void> {
    if (stopped || inFlight) return
    const id = eventId()
    if (!id) return
    inFlight = true
    const ctrl = new AbortController()
    controller = ctrl
    try {
      const result = await fetchReadiness(id, etag.value, ctrl.signal)
      if (ctrl.signal.aborted) return
      const next = mergeReadiness(
        { data: data.value, receivedAt: receivedAt.value },
        result,
        Date.now(),
      )
      data.value = next.data
      receivedAt.value = next.receivedAt
      if (!result.notModified) etag.value = result.etag
      failures.value = 0
      error.value = ''
      loading.value = false
    } catch (err) {
      if (ctrl.signal.aborted) return
      const status = (err as { status?: number }).status
      failures.value += 1
      loading.value = false
      if (status === 403) {
        fatal.value = true
        error.value = 'ไม่มีสิทธิ์ดูความพร้อมของงานนี้'
        stop()
      } else if (status === 404) {
        fatal.value = true
        error.value = 'ไม่พบงานนี้ หรือยังไม่เปิดให้ตรวจความพร้อม'
        stop()
      } else {
        error.value = 'เชื่อมต่อข้อมูลความพร้อมไม่ได้'
      }
    } finally {
      inFlight = false
      if (controller === ctrl) controller = null
    }
  }

  function start(): void {
    if (!visible || timer !== null) return
    stopped = false
    void poll()
    timer = window.setInterval(() => void poll(), POLL_MS)
  }

  function stop(): void {
    stopped = true
    if (timer !== null) {
      window.clearInterval(timer)
      timer = null
    }
    controller?.abort()
    controller = null
  }

  function onVisibility(): void {
    visible = document.visibilityState === 'visible'
    if (visible) start()
    else stop()
  }

  function onOnline(): void {
    if (visible) void poll()
  }

  onMounted(() => {
    visible = document.visibilityState === 'visible'
    start()
    nowTimer = window.setInterval(() => {
      now.value = Date.now()
    }, 1000)
    document.addEventListener('visibilitychange', onVisibility)
    window.addEventListener('online', onOnline)
  })

  onUnmounted(() => {
    stop()
    if (nowTimer !== null) {
      window.clearInterval(nowTimer)
      nowTimer = null
    }
    document.removeEventListener('visibilitychange', onVisibility)
    window.removeEventListener('online', onOnline)
  })

  return {
    data,
    etag,
    receivedAt,
    now,
    loading,
    error,
    failures,
    fatal,
    stale,
    dataAgeMs,
    refresh: () => void poll(),
    stop,
    start,
  }
}
