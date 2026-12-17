<script setup lang="ts">
/**
 * 🔍 ค้นผู้ใช้ PIRIvoice (search proxy) — พิมพ์ ≥2 ตัวอักษรถึงจะยิง API
 * - Debounce 300ms · แสดงสูงสุด 15 รายการ · loading/empty/error state
 * - เลือกแล้ว emit `select` พร้อมข้อมูลผู้ใช้ทันที
 */
import { onUnmounted, ref, watch } from 'vue'
import { searchPirivoiceUsers } from '@/services/pirivoiceUsers'
import { canSearchPirivoice } from '@/lib/searchGuard'
import type { PirivoiceUserSearchItem } from '@/types/domain'

const props = withDefaults(
  defineProps<{
    scope?: 'students' | 'all'
    placeholder?: string
  }>(),
  {
    scope: 'students',
    placeholder: 'พิมพ์ชื่อ ชื่อเล่น หรือรหัสอย่างน้อย 2 ตัวอักษร',
  },
)

const emit = defineEmits<{ (e: 'select', user: PirivoiceUserSearchItem): void }>()

const query = ref('')
const items = ref<PirivoiceUserSearchItem[]>([])
const loading = ref(false)
const error = ref('')
const open = ref(false)

let timer: number | null = null
let seq = 0

function label(user: PirivoiceUserSearchItem): string {
  const name = user.full_name || user.username
  const nickname = user.nickname ? ` (${user.nickname})` : ''
  const code = user.student_id ? ` · ${user.student_id}` : ''
  const room = user.classroom ? ` · ${user.classroom}` : ''
  const title = user.title_position ? ` · ${user.title_position}` : ''
  return `${name}${nickname}${code}${room}${title}`
}

watch(query, (q) => {
  if (timer) window.clearTimeout(timer)
  // 🔢 กันผลลัพธ์เก่ามาทับ: request ก่อนหน้าต้องเช็ค seq ก่อนเขียน state
  const current = ++seq
  const trimmed = q.trim()
  if (!canSearchPirivoice(q)) {
    items.value = []
    error.value = ''
    loading.value = false
    open.value = false
    return
  }
  timer = window.setTimeout(async () => {
    loading.value = true
    error.value = ''
    try {
      const result = await searchPirivoiceUsers(trimmed, props.scope)
      if (current !== seq) return
      items.value = result
      open.value = true
    } catch (e) {
      if (current !== seq) return
      error.value = e instanceof Error ? e.message : 'ค้นหาไม่สำเร็จ'
      items.value = []
    } finally {
      if (current === seq) loading.value = false
    }
  }, 300)
})

function pick(user: PirivoiceUserSearchItem): void {
  emit('select', user)
  items.value = []
  query.value = ''
  open.value = false
}

onUnmounted(() => {
  if (timer) window.clearTimeout(timer)
})
</script>

<template>
  <div>
    <input
      v-model="query"
      type="text"
      :placeholder="placeholder"
      class="min-h-[48px] w-full rounded-control border border-line bg-surface px-3 py-2 text-body focus:border-brand focus:outline-none"
    />

    <!-- คำแนะนำก่อนพิมพ์ครบ 2 ตัวอักษร -->
    <p v-if="query.trim().length > 0 && query.trim().length < 2" class="mt-1 text-caption text-ink-3">
      พิมพ์ชื่อ ชื่อเล่น หรือรหัสอย่างน้อย 2 ตัวอักษร
    </p>

    <!-- ผลลัพธ์ inline — อยู่ใน flow ไม่ลอยทะลุกล่อง · overflow-y-auto ภายใน -->
    <div v-if="open" class="mt-1 max-h-72 overflow-y-auto divide-y divide-line rounded-control border border-line bg-surface">
      <div v-if="loading" class="px-3 py-3 text-center text-caption text-ink-3">กำลังค้นหา…</div>
      <div v-else-if="error" class="px-3 py-3 text-center text-caption text-danger">{{ error }}</div>
      <div v-else-if="items.length === 0" class="px-3 py-3 text-center text-caption text-ink-3">ไม่พบผู้ใช้</div>
      <button
        v-for="user in items"
        :key="user.pirivoice_user_id"
        type="button"
        class="flex min-h-[48px] w-full items-center gap-2 px-3 py-2.5 text-left text-body hover:bg-brand-tint"
        @click="pick(user)"
      >
        <i class="bi bi-person text-ink-3" aria-hidden="true" />
        <span class="min-w-0 flex-1 truncate">{{ label(user) }}</span>
      </button>
    </div>
  </div>
</template>
