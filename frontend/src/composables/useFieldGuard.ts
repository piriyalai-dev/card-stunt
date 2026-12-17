import { computed, ref, watch } from 'vue'
import { getFieldStatus } from '@/services/events'
import type { FieldGuardStatus, FieldState } from '@/types/domain'

/**
 * Server-owned field lock status for editor screens.
 * Fails closed: while loading or on any error no write is allowed.
 */
export function useFieldGuard(eventId: () => number | null | undefined) {
  const status = ref<FieldGuardStatus | null>(null)
  const loading = ref(false)
  const error = ref(false)
  let sequence = 0

  async function load(): Promise<void> {
    const id = eventId()
    if (!id) {
      status.value = null
      return
    }
    const current = ++sequence
    loading.value = true
    error.value = false
    try {
      const data = await getFieldStatus(id)
      if (current !== sequence) return
      if (data.event_id !== id) throw new Error('event mismatch')
      status.value = data
    } catch {
      if (current !== sequence) return
      status.value = null
      error.value = true
    } finally {
      if (current === sequence) loading.value = false
    }
  }

  watch(eventId, () => {
    status.value = null
    error.value = false
    void load()
  }, { immediate: true })

  const editable = computed(() => status.value?.content_editable === true)
  const legacyOnly = computed(() => status.value?.field_state === 'legacy')
  const state = computed<FieldState | 'loading' | 'unavailable'>(() => {
    if (status.value) return status.value.field_state
    return loading.value ? 'loading' : 'unavailable'
  })
  const lockedMessage = computed(() => {
    if (status.value) {
      switch (status.value.field_state) {
        case 'open':
          return 'รอบสนามกำลังเปิดอยู่ — ดูเนื้อหาได้ แต่ห้ามแก้ไข ลบ เปลี่ยนคิว หรือเผยแพร่'
        case 'unknown':
          return 'ตรวจสถานะรอบสนามไม่ตรงกัน ระบบจึงปิดการแก้ไขไว้ก่อน'
        case 'closed':
          return 'รอบสนามปิดแล้ว — แก้ไขได้ แต่ต้องตรวจและเผยแพร่ฉบับใหม่ก่อนเปิดรอบ'
        default:
          return ''
      }
    }
    return loading.value
      ? 'กำลังตรวจสถานะรอบสนาม…'
      : 'ตรวจสอบสถานะรอบสนามไม่ได้ ระบบจึงปิดการแก้ไขไว้ก่อน'
  })

  return { status, loading, error, editable, legacyOnly, state, lockedMessage, reload: load }
}
