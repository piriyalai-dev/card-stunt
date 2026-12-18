<script setup lang="ts">
/**
 * ➕ เพิ่มผู้ใช้จาก PIRIvoice — หน้าเต็ม (แทน modal เดิม)
 *
 * ค้นหาแบบ Inline List (ไม่ลอยทะลุกรอบ) · แยกชื่อซ้ำด้วย @username/รหัส+ห้อง/กลุ่ม
 * · badge "มีในระบบแล้ว" (เทียบ pirivoice_user_id กับ users ที่มีอยู่) · เลือก role แบบ Radio Card
 */
import { computed, onMounted, onUnmounted, ref, watch } from 'vue'
import { RouterLink, useRouter } from 'vue-router'
import PixelIcon from '@/components/pixel/PixelIcon.vue'
import PixelTitle from '@/components/pixel/PixelTitle.vue'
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
  <div class="pixel-ref create-page">
    <RouterLink :to="{ name: 'admin-users' }" class="backLink">
      <PixelIcon name="left" /> กลับไปจัดการผู้ใช้
    </RouterLink>

    <PixelTitle title="เพิ่มผู้ใช้เข้าสู่ระบบ Pixel Stand" />
    <p class="page-desc">ค้นหาบัญชีจากฐานข้อมูล PIRIvoice แล้วกำหนดสิทธิ์การใช้งาน</p>

    <div v-if="success" class="notice good successBar">
      <div class="between successInner">
        <span class="line successText">
          <PixelIcon name="check" />
          <span class="grow">{{ success }}</span>
        </span>
        <div class="row successActions">
          <button type="button" class="slim" @click="resetForm">เพิ่มคนต่อไป</button>
          <button type="button" class="primary slim" @click="cancel">กลับไปจัดการผู้ใช้</button>
        </div>
      </div>
    </div>

    <div class="cols createCols">
      <!-- คอลัมน์ซ้าย: ค้นหาและเลือกผู้ใช้ -->
      <section class="card searchCard">
        <h2>1. ค้นหาและเลือกผู้ใช้จาก PIRIvoice</h2>

        <label class="search">
          <PixelIcon name="search" />
          <input
            v-model="query"
            type="text"
            placeholder="พิมพ์ชื่อ, @username, หรือรหัส"
          />
        </label>

        <div class="tabs scopeTabs">
          <button
            v-for="f in FILTERS"
            :key="f.key"
            type="button"
            :class="{ selected: scopeFilter === f.key }"
            @click="scopeFilter = f.key"
          >
            {{ f.label }}
          </button>
        </div>

        <!-- ผลการค้นหา Inline List — ไม่ลอยทะลุกรอบ -->
        <div class="resultPanel">
          <div v-if="query.trim().length === 0" class="empty">
            พิมพ์อย่างน้อย 2 ตัวอักษรเพื่อค้นหาชื่อหรือรหัสจาก PIRIvoice
          </div>
          <div v-else-if="query.trim().length < 2" class="empty">
            พิมพ์อย่างน้อย 2 ตัวอักษรเพื่อค้นหาชื่อหรือรหัสจาก PIRIvoice
          </div>
          <div v-else-if="loading" class="resultList">
            <div v-for="n in 3" :key="n" class="item resultRow skeletonRow">
              <span class="avatar skeleton-shimmer" />
              <span class="grow skeletonLines">
                <span class="skLine skShort skeleton-shimmer" />
                <span class="skLine skLong skeleton-shimmer" />
              </span>
            </div>
          </div>
          <p v-else-if="error" class="empty error">{{ error }}</p>
          <div v-else-if="filteredItems.length === 0" class="empty">ไม่พบผลลัพธ์</div>
          <div v-else class="resultList resultScroll">
            <button
              v-for="u in filteredItems"
              :key="u.pirivoice_user_id"
              type="button"
              class="item resultRow"
              :class="{
                existingRow: isExisting(u),
                selectedRow: !isExisting(u) && selected?.pirivoice_user_id === u.pirivoice_user_id,
              }"
              :disabled="isExisting(u)"
              @click="select(u)"
            >
              <span class="avatar" :class="{ existingAvatar: isExisting(u) }">{{ initials(u) }}</span>
              <span class="grow resultText">
                <b class="cut">{{ name(u) }}</b>
                <small class="cut">{{ identity(u) }}</small>
              </span>
              <span v-if="isExisting(u)" class="pill">มีในระบบแล้ว</span>
              <span
                v-else-if="selected?.pirivoice_user_id === u.pirivoice_user_id"
                class="check chosen"
                aria-hidden="true"
              >
                <PixelIcon name="check" />
              </span>
              <span v-else class="selectHint">เลือก</span>
            </button>
          </div>
        </div>
      </section>

      <!-- คอลัมน์ขวา: กำหนดสิทธิ์และยืนยัน -->
      <section ref="rolePanelRef" class="rolePanel">
        <div class="card roleCard">
          <h2>2. กำหนดสิทธิ์และยืนยัน</h2>

          <div class="selectedCard">
            <template v-if="selected">
              <span class="avatar">{{ initials(selected) }}</span>
              <div class="grow selectedInfo">
                <b class="cut">{{ name(selected) }}</b>
                <small class="cut">{{ identity(selected) }}</small>
              </div>
            </template>
            <p v-else class="selectedEmpty">ยังไม่ได้เลือกผู้ใช้</p>
          </div>

          <div class="roleList">
            <label
              v-for="opt in ROLE_OPTIONS"
              :key="opt.value"
              class="roleOption"
              :class="{ selected: role === opt.value }"
            >
              <input v-model="role" type="radio" :value="opt.value" class="sr-only" />
              <span class="check" :class="{ chosen: role === opt.value }" aria-hidden="true">
                <PixelIcon v-if="role === opt.value" name="check" />
              </span>
              <span class="roleText">
                <b>{{ opt.label }}</b>
                <small>{{ opt.description }}</small>
              </span>
            </label>
          </div>

          <p v-if="actionError" class="formError">{{ actionError }}</p>

          <div class="roleActions">
            <button
              type="button"
              class="primary full"
              :disabled="!selected || submitting"
              :aria-busy="submitting || undefined"
              @click="submit"
            >
              <PixelIcon name="plus" />เพิ่มผู้ใช้นี้เข้าสู่ระบบ
            </button>
            <button type="button" class="full" @click="cancel">ยกเลิก</button>
          </div>
        </div>
      </section>
    </div>
  </div>
</template>

<style scoped>
.create-page {
  min-width: 0;
}
.backLink {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  min-height: 48px;
  color: var(--muted);
  font-size: 14px;
  text-decoration: none;
}
.backLink:hover {
  color: var(--red);
}
.backLink svg {
  width: 18px;
  height: 18px;
}
.page-desc {
  margin: -8px 0 14px;
  font-size: 14px;
  color: var(--muted);
}
.create-page .successBar {
  margin: 0 0 14px;
}
.create-page .successInner {
  flex-wrap: wrap;
  gap: 10px 12px;
}
.successText {
  flex: 1 1 220px;
  min-width: 0;
}
.successText svg {
  width: 20px;
  height: 20px;
  flex: none;
}
.successText span {
  min-width: 0;
  overflow-wrap: anywhere;
}
.successActions {
  flex: none;
  flex-wrap: wrap;
  gap: 8px;
}
.successActions button:not(.primary) {
  color: var(--ink);
  background: white;
}
.searchCard .search input {
  flex: 1;
  min-width: 0;
}
.create-page .scopeTabs {
  margin: 12px 0 10px;
}
.resultScroll {
  max-height: 480px;
  overflow-y: auto;
  overscroll-behavior: contain;
}
.create-page .resultRow {
  padding: 10px 10px;
  gap: 12px;
  width: 100%;
}
.create-page .resultRow:disabled {
  opacity: 1;
}
.create-page .resultRow.existingRow {
  cursor: not-allowed;
  background: #f8f9fb;
}
.create-page .resultRow.selectedRow {
  background: var(--redbg);
}
.create-page .resultRow.selectedRow:hover {
  background: var(--redbg);
}
.create-page .resultRow.skeletonRow:hover {
  background: transparent;
}
.create-page .resultText {
  display: block;
  min-width: 0;
}
.create-page .resultRow b {
  display: block;
  font-size: 15px;
}
.create-page .resultRow small {
  display: block;
  font-size: 13px;
}
.create-page .resultRow.existingRow b,
.create-page .resultRow.existingRow small {
  color: #7b8795;
}
.create-page .existingAvatar {
  background: #eef1f4;
  color: #7b8795;
}
.create-page .resultRow .pill {
  flex: none;
}
.create-page .selectHint {
  flex: none;
  font-size: 13px;
  font-weight: 600;
  color: var(--red);
}
.create-page .resultRow .check svg {
  width: 14px;
  height: 14px;
}
.skeletonRow {
  cursor: default;
}
.skeletonRow .avatar {
  background: #eef1f4;
}
.skeletonLines {
  display: grid;
  gap: 8px;
}
.skLine {
  display: block;
  height: 12px;
  border-radius: 6px;
  background: #edf0f3;
}
.skShort {
  width: 42%;
}
.skLong {
  width: 64%;
}
.create-page .empty.error {
  color: var(--red);
}
.rolePanel {
  min-width: 0;
}
@media (min-width: 961px) {
  .rolePanel {
    position: sticky;
    top: 16px;
  }
}
.selectedCard {
  display: flex;
  align-items: center;
  gap: 12px;
  min-height: 68px;
  padding: 12px;
  border: 1px solid var(--line);
  border-radius: 12px;
  background: #f8f9fb;
}
.selectedInfo {
  min-width: 0;
}
.selectedCard b {
  display: block;
  font-size: 15px;
  color: var(--ink);
}
.selectedCard small {
  display: block;
  font-size: 13px;
  color: var(--muted);
}
.selectedEmpty {
  color: var(--muted);
  font-size: 14px;
}
.roleList {
  display: grid;
  gap: 8px;
  margin-top: 12px;
}
.roleOption {
  display: flex;
  align-items: flex-start;
  gap: 12px;
  min-height: 48px;
  padding: 12px;
  border: 1px solid var(--line);
  border-radius: 12px;
  background: white;
  cursor: pointer;
  transition: border-color 0.15s, background 0.15s;
}
.roleOption:hover {
  border-color: #b7c0cb;
}
.roleOption.selected {
  border-color: var(--red);
  background: var(--redbg);
}
.roleOption:has(input:focus-visible) {
  outline: 3px solid #3b70bd;
  outline-offset: 2px;
}
.roleOption .check {
  margin-top: 1px;
}
.roleOption .check svg {
  width: 14px;
  height: 14px;
}
.roleText {
  display: block;
  min-width: 0;
}
.roleText b {
  display: block;
  font-size: 15px;
  font-weight: 600;
  color: var(--ink);
}
.roleText small {
  display: block;
  margin-top: 2px;
  font-size: 13px;
  line-height: 1.45;
  color: var(--muted);
}
.formError {
  margin-top: 12px;
  color: var(--red);
  font-size: 14px;
}
.roleActions {
  display: grid;
  gap: 8px;
  margin-top: 16px;
}
@media (max-width: 600px) {
  .create-page .resultRow {
    gap: 9px;
    padding: 10px 8px;
  }
}
</style>
