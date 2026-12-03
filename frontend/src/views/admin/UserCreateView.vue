<script setup lang="ts">
/**
 * ➕ เพิ่มผู้ใช้จาก PIRIvoice — หน้าเต็ม (แทน modal เดิม)
 *
 * ค้นหาแบบ Inline List (ไม่ลอยทะลุกรอบ) · แยกชื่อซ้ำด้วย @username/รหัส+ห้อง/กลุ่ม
 * · badge "มีในระบบแล้ว" (เทียบ pirivoice_user_id กับ users ที่มีอยู่) · เลือก role แบบ Radio Card
 */
import { computed, onMounted, onUnmounted, ref, watch } from 'vue'
import { RouterLink, useRouter } from 'vue-router'
import AppButton from '@/components/ui/AppButton.vue'
import { ROLE_OPTIONS } from '@/constants/roles'
import { errorMessage } from '@/lib/format'
import { canSearchPirivoice } from '@/lib/searchGuard'
import { provisionUser, searchPirivoiceUsers } from '@/services/pirivoiceUsers'
import { listUsers } from '@/services/users'
import type { PirivoiceUserSearchItem, UserRole } from '@/types/domain'

type ScopeFilter = 'all' | 'teacher' | 'student'

const router = useRouter()

const query = ref('')
const items = ref<PirivoiceUserSearchItem[]>([])
const loading = ref(false)
const error = ref('')
const scopeFilter = ref<ScopeFilter>('all')

const selected = ref<PirivoiceUserSearchItem | null>(null)
const role = ref<UserRole>('staff')
const submitting = ref(false)
const actionError = ref('')
const success = ref('')

// pirivoice_user_id ของผู้ใช้ที่มีอยู่แล้วในระบบ → ใช้ปิดปุ่ม "มีในระบบแล้ว"
const existingIds = ref<Set<number>>(new Set())

const rolePanelRef = ref<HTMLElement | null>(null)

let timer: number | null = null

const FILTERS: { key: ScopeFilter; label: string }[] = [
  { key: 'all', label: 'ทั้งหมด' },
  { key: 'teacher', label: 'ครู/เจ้าหน้าที่' },
  { key: 'student', label: 'นักเรียน' },
]

async function loadExisting(): Promise<void> {
  try {
    const users = await listUsers()
    existingIds.value = new Set(
      users.map((u) => u.pirivoice_user_id).filter((id): id is number => id != null),
    )
  } catch {
    existingIds.value = new Set()
  }
}

watch(query, (q) => {
  if (timer) window.clearTimeout(timer)
  const trimmed = q.trim()
  if (!canSearchPirivoice(q)) {
    items.value = []
    error.value = ''
    loading.value = false
    return
  }
  timer = window.setTimeout(async () => {
    loading.value = true
    error.value = ''
    try {
      items.value = await searchPirivoiceUsers(trimmed, 'all')
    } catch (e) {
      error.value = errorMessage(e)
      items.value = []
    } finally {
      loading.value = false
    }
  }, 300)
})

// 🔎 แยก "นักเรียน" vs "ครู/เจ้าหน้าที่" จาก account_type/class_role (ค่า enum มาจาก PIRIvoice)
//    fallback: มี student_id/classroom และไม่มี title_position → นับเป็นนักเรียน
function isStudent(u: PirivoiceUserSearchItem): boolean {
  const at = (u.account_type || '').toLowerCase()
  const cr = (u.class_role || '').toLowerCase()
  if (at) return at === 'student'
  if (cr) return cr === 'student'
  return !!(u.student_id || u.classroom) && !u.title_position
}

const filteredItems = computed(() => {
  if (scopeFilter.value === 'all') return items.value
  return items.value.filter((u) => (scopeFilter.value === 'student' ? isStudent(u) : !isStudent(u)))
})

function isExisting(u: PirivoiceUserSearchItem): boolean {
  return existingIds.value.has(u.pirivoice_user_id)
}

function name(u: PirivoiceUserSearchItem): string {
  return u.full_name || u.username || '—'
}

function initials(u: PirivoiceUserSearchItem): string {
  return name(u).charAt(0) || '?'
}

/** บรรทัดแยกแยะคนชื่อซ้ำ — @username/รหัส · ห้อง/กลุ่ม */
function identity(u: PirivoiceUserSearchItem): string {
  const id = u.username ? `@${u.username}` : u.student_id ? `@${u.student_id}` : ''
  const parts = [id]
  if (u.classroom) parts.push(u.classroom)
  if (u.class_role) parts.push(u.class_role)
  return parts.filter(Boolean).join(' · ')
}

function select(u: PirivoiceUserSearchItem): void {
  if (isExisting(u)) return
  selected.value = u
  // มือถือ — เลื่อนลงมาส่วนกำหนด role
  if (typeof window !== 'undefined' && window.innerWidth < 1024) {
    rolePanelRef.value?.scrollIntoView({ behavior: 'smooth', block: 'start' })
  }
}

async function submit(): Promise<void> {
  if (!selected.value || submitting.value) return
  submitting.value = true
  actionError.value = ''
  try {
    const created = await provisionUser(selected.value.pirivoice_user_id, role.value)
    existingIds.value.add(selected.value.pirivoice_user_id)
    success.value = `เพิ่ม "${created.display_name || created.username}" เรียบร้อยแล้ว`
    selected.value = null
  } catch (e) {
    actionError.value = errorMessage(e)
  } finally {
    submitting.value = false
  }
}

/** เพิ่มคนต่อไป — เคลียร์ฟอร์มแต่ยังอยู่หน้านี้ */
function resetForm(): void {
  query.value = ''
  items.value = []
  selected.value = null
  role.value = 'staff'
  scopeFilter.value = 'all'
  success.value = ''
  actionError.value = ''
}

function cancel(): void {
  void router.push({ name: 'admin-users' })
}

onMounted(loadExisting)
onUnmounted(() => {
  if (timer) window.clearTimeout(timer)
})
</script>

<template>
  <div>
    <RouterLink
      :to="{ name: 'admin-users' }"
      class="inline-flex items-center gap-1.5 text-sm text-ink-2 hover:text-brand"
    >
      <i class="bi bi-arrow-left" aria-hidden="true" /> กลับไปจัดการผู้ใช้
    </RouterLink>

    <div class="mb-4 mt-3">
      <h1 class="font-display text-title-l font-bold text-ink-1">เพิ่มผู้ใช้เข้าสู่ระบบ Pixel Stand</h1>
      <p class="mt-1 text-sm text-ink-2">ค้นหาบัญชีจากฐานข้อมูล PIRIvoice แล้วกำหนดสิทธิ์การใช้งาน</p>
    </div>

    <div v-if="success" class="mb-4 rounded-control border border-ok-line bg-ok-soft p-3 text-sm text-ok-strong">
      <div class="flex flex-wrap items-center gap-3">
        <span class="min-w-0 flex-1"><i class="bi bi-check-circle-fill mr-1" />{{ success }}</span>
        <AppButton variant="secondary" size="sm" @click="resetForm">เพิ่มคนต่อไป</AppButton>
        <AppButton size="sm" @click="cancel">กลับไปจัดการผู้ใช้</AppButton>
      </div>
    </div>

    <div class="grid gap-6 lg:grid-cols-12">
      <!-- คอลัมน์ซ้าย: ค้นหาและเลือกผู้ใช้ (7/12) -->
      <section class="lg:col-span-7">
        <h2 class="mb-2 text-base font-bold text-ink-1">1. ค้นหาและเลือกผู้ใช้จาก PIRIvoice</h2>

        <div class="relative">
          <i class="bi bi-search pointer-events-none absolute left-3 top-1/2 -translate-y-1/2 text-ink-3" aria-hidden="true" />
          <input
            v-model="query"
            type="text"
            placeholder="พิมพ์ชื่อ, @username, หรือรหัส"
            class="h-11 w-full rounded-control border border-line bg-surface pl-10 pr-3 text-body focus:border-brand focus:outline-none"
          />
        </div>

        <div class="mt-2 flex gap-1">
          <button
            v-for="f in FILTERS"
            :key="f.key"
            type="button"
            class="rounded-full px-3 py-1.5 text-xs font-semibold transition-colors"
            :class="scopeFilter === f.key ? 'bg-brand text-white' : 'bg-surface text-ink-2 hover:bg-brand-tint'"
            @click="scopeFilter = f.key"
          >
            {{ f.label }}
          </button>
        </div>

        <!-- ผลการค้นหา Inline List — ไม่ลอยทะลุกรอบ -->
        <div class="mt-3 overflow-hidden rounded-card border border-line bg-surface">
          <div v-if="query.trim().length === 0" class="px-4 py-10 text-center text-sm text-ink-3">
            พิมพ์อย่างน้อย 2 ตัวอักษรเพื่อค้นหาชื่อหรือรหัสจาก PIRIvoice
          </div>
          <div v-else-if="query.trim().length < 2" class="px-4 py-10 text-center text-sm text-ink-3">
            พิมพ์อย่างน้อย 2 ตัวอักษรเพื่อค้นหาชื่อหรือรหัสจาก PIRIvoice
          </div>
          <div v-else-if="loading" class="divide-y divide-line">
            <div v-for="n in 3" :key="n" class="flex items-center gap-3 px-3 py-3">
              <div class="h-9 w-9 shrink-0 rounded-full bg-canvas skeleton-shimmer" />
              <div class="flex-1 space-y-2">
                <div class="h-3 w-40 rounded bg-canvas skeleton-shimmer" />
                <div class="h-3 w-56 rounded bg-canvas skeleton-shimmer" />
              </div>
            </div>
          </div>
          <div v-else-if="error" class="px-4 py-10 text-center text-sm text-danger">{{ error }}</div>
          <div v-else-if="filteredItems.length === 0" class="px-4 py-10 text-center text-sm text-ink-3">
            ไม่พบผลลัพธ์
          </div>
          <div v-else class="max-h-[480px] divide-y divide-line overflow-y-auto">
            <button
              v-for="u in filteredItems"
              :key="u.pirivoice_user_id"
              type="button"
              class="flex w-full items-center gap-3 px-3 py-3 text-left transition-colors"
              :class="
                isExisting(u)
                  ? 'cursor-not-allowed bg-canvas text-ink-3'
                  : selected?.pirivoice_user_id === u.pirivoice_user_id
                    ? 'bg-brand-tint'
                    : 'hover:bg-canvas'
              "
              :disabled="isExisting(u)"
              @click="select(u)"
            >
              <span
                class="grid h-9 w-9 shrink-0 place-items-center rounded-full text-sm font-bold"
                :class="isExisting(u) ? 'bg-line text-ink-3' : 'bg-brand-tint text-brand'"
              >
                {{ initials(u) }}
              </span>
              <span class="min-w-0 flex-1">
                <span
                  class="block truncate text-sm font-semibold"
                  :class="isExisting(u) ? 'text-ink-3' : 'text-ink-1'"
                >
                  {{ name(u) }}
                </span>
                <span class="block truncate text-xs text-ink-3">{{ identity(u) }}</span>
              </span>
              <span v-if="isExisting(u)" class="shrink-0 rounded-full border border-line bg-surface px-2 py-0.5 text-[11px] text-ink-3">
                มีในระบบแล้ว
              </span>
              <span
                v-else-if="selected?.pirivoice_user_id === u.pirivoice_user_id"
                class="grid h-5 w-5 shrink-0 place-items-center rounded-full bg-brand text-white"
              >
                <i class="bi bi-check text-xs" aria-hidden="true" />
              </span>
              <span v-else class="shrink-0 text-xs font-semibold text-brand">เลือก</span>
            </button>
          </div>
        </div>
      </section>

      <!-- คอลัมน์ขวา: กำหนดสิทธิ์และยืนยัน (5/12 sticky) -->
      <section ref="rolePanelRef" class="lg:col-span-5">
        <div class="lg:sticky lg:top-6">
          <h2 class="mb-2 text-base font-bold text-ink-1">2. กำหนดสิทธิ์และยืนยัน</h2>

          <div class="rounded-card border border-line bg-surface p-3">
            <div v-if="selected" class="flex items-center gap-3">
              <span class="grid h-9 w-9 shrink-0 place-items-center rounded-full bg-brand-tint text-sm font-bold text-brand">
                {{ initials(selected) }}
              </span>
              <div class="min-w-0">
                <div class="truncate text-sm font-semibold text-ink-1">{{ name(selected) }}</div>
                <div class="truncate text-xs text-ink-3">{{ identity(selected) }}</div>
              </div>
            </div>
            <div v-else class="py-2 text-sm text-ink-3">ยังไม่ได้เลือกผู้ใช้</div>
          </div>

          <div class="mt-3 space-y-2">
            <label
              v-for="opt in ROLE_OPTIONS"
              :key="opt.value"
              class="flex cursor-pointer items-start gap-3 rounded-control border p-3 transition-colors"
              :class="role === opt.value ? 'border-brand bg-brand-tint' : 'border-line bg-surface hover:border-brand/40'"
            >
              <input v-model="role" type="radio" :value="opt.value" class="sr-only" />
              <span
                class="mt-0.5 grid h-5 w-5 shrink-0 place-items-center rounded-full border text-white"
                :class="role === opt.value ? 'border-brand bg-brand' : 'border-line bg-surface'"
              >
                <i v-if="role === opt.value" class="bi bi-check text-xs" aria-hidden="true" />
              </span>
              <span class="min-w-0">
                <span class="block text-sm font-semibold text-ink-1">{{ opt.label }}</span>
                <span class="block text-caption text-ink-2">{{ opt.description }}</span>
              </span>
            </label>
          </div>

          <p v-if="actionError" class="mt-3 text-sm text-danger">{{ actionError }}</p>

          <div class="mt-4 space-y-2">
            <AppButton block :loading="submitting" :disabled="!selected" @click="submit">
              <i class="bi bi-person-plus mr-1"></i> เพิ่มผู้ใช้นี้เข้าสู่ระบบ
            </AppButton>
            <AppButton block variant="secondary" @click="cancel">ยกเลิก</AppButton>
          </div>
        </div>
      </section>
    </div>
  </div>
</template>
