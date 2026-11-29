<script setup lang="ts">
/**
 * 👥 จัดการผู้ใช้ (admin — MANAGE_USERS)
 *
 * เพิ่มผู้ใช้ไปที่หน้าเต็ม `/users/new` (ไม่ใช่ modal) · แก้ role/display_name · ลบ
 * role 4 ระดับ: admin / designer / staff / student (student เป็น SSO fallback — แสดงเป็น badge เทา)
 * ชื่อ/คำอธิบาย role มาจาก `constants/roles.ts` จุดเดียว (ตรงกับ config/roles.json)
 */
import { onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import AppButton from '@/components/ui/AppButton.vue'
import AppCard from '@/components/ui/AppCard.vue'
import { errorMessage } from '@/lib/format'
import { ROLE_LABELS, ROLE_OPTIONS } from '@/constants/roles'
import * as usersService from '@/services/users'
import type { UserOut, UserRole } from '@/types/domain'

const router = useRouter()

const users = ref<UserOut[]>([])
const loading = ref(true)
const error = ref('')
const actionError = ref('')
const message = ref('')

const ROLE_BADGE: Record<string, string> = {
  admin: 'bg-brand-tint text-brand border-brand/20',
  designer: 'bg-ok-soft text-ok-strong border-ok-line',
  staff: 'bg-canvas text-ink-2 border-line',
}

/** บทบาทพื้นฐาน/ยังไม่ตั้ง (student/อื่น ๆ) → badge เทาอ่อน ไม่ใช่ช่องว่าง `—` */
function roleBadge(role: string): string {
  return ROLE_BADGE[role] ?? 'bg-canvas text-ink-2 border-line'
}
function roleText(role: string): string {
  return ROLE_LABELS[role] ?? 'ผู้ใช้งานทั่วไป'
}

// ── edit modal ────────────────────────────────────────────────────
const editOpen = ref(false)
const editing = ref<UserOut | null>(null)
const editForm = ref({ display_name: '', role: 'staff' as UserRole })
const saving = ref(false)

function goCreate(): void {
  void router.push({ name: 'admin-users-new' })
}

function openEdit(u: UserOut): void {
  editing.value = u
  editForm.value = { display_name: u.display_name ?? '', role: u.role }
  actionError.value = ''
  editOpen.value = true
}

function closeEdit(): void {
  editOpen.value = false
  editing.value = null
}

async function load(): Promise<void> {
  loading.value = true
  error.value = ''
  try {
    users.value = await usersService.listUsers()
  } catch (e) {
    error.value = errorMessage(e)
  } finally {
    loading.value = false
  }
}

async function saveEdit(): Promise<void> {
  if (!editing.value || saving.value) return
  saving.value = true
  actionError.value = ''
  try {
    await usersService.updateUser(editing.value.id, {
      display_name: editForm.value.display_name.trim() || null,
      role: editForm.value.role,
    })
    message.value = `อัปเดต "${editing.value.username}" แล้ว`
    closeEdit()
    await load()
  } catch (e) {
    actionError.value = errorMessage(e)
  } finally {
    saving.value = false
  }
}

async function remove(u: UserOut): Promise<void> {
  if (!window.confirm(`ลบบัญชี "${u.username}"? ทำแล้วย้อนกลับไม่ได้`)) return
  try {
    await usersService.deleteUser(u.id)
    message.value = `ลบ "${u.username}" แล้ว`
    await load()
  } catch (e) {
    actionError.value = errorMessage(e)
  }
}

onMounted(load)
</script>

<template>
  <div>
    <!-- header แถวเดียว: ชื่อ + subtitle ซ้าย · ปุ่มเพิ่มผู้ใช้ขวา -->
    <div class="mb-4 flex items-start justify-between gap-4">
      <div class="min-w-0">
        <h1 class="font-display text-title-l font-bold text-ink-1">จัดการผู้ใช้</h1>
        <p class="mt-1 text-sm text-ink-2">บัญชีผู้ดูแลระบบแปรอักษร — ค้นชื่อจาก PIRIvoice แล้วตั้ง role</p>
      </div>
      <AppButton @click="goCreate">
        <i class="bi bi-person-plus mr-1"></i> เพิ่มผู้ใช้
      </AppButton>
    </div>

    <p v-if="message" class="mb-3 rounded-lg bg-ok-soft px-3 py-2 text-sm text-ok-strong">
      {{ message }}
    </p>
    <p v-if="actionError" class="mb-3 rounded-lg bg-danger-soft px-3 py-2 text-sm text-danger">
      {{ actionError }}
    </p>

    <AppCard>
      <div v-if="loading" class="py-10 text-center text-sm text-ink-2">กำลังโหลด…</div>

      <p v-else-if="error" class="py-10 text-center text-sm text-danger">{{ error }}</p>

      <div v-else-if="users.length === 0" class="py-10 text-center text-sm text-ink-2">
        ยังไม่มีผู้ใช้
      </div>

      <template v-else>
        <!-- ตารางผู้ใช้ (desktop) -->
        <table class="hidden w-full text-sm md:table">
          <thead>
            <tr class="border-b border-line text-left text-xs font-semibold text-ink-3">
              <th class="py-2 pr-3">ผู้ใช้</th>
              <th class="py-2 pr-3">role</th>
              <th class="py-2 text-right">จัดการ</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="u in users" :key="u.id" class="border-b border-line last:border-0">
              <td class="py-3 pr-3">
                <div class="font-medium text-ink-1">{{ u.display_name || u.username }}</div>
                <div class="text-xs text-ink-3">@{{ u.username }}</div>
              </td>
              <td class="py-3 pr-3">
                <span
                  class="inline-flex rounded-full border px-2 py-0.5 text-xs font-medium"
                  :class="roleBadge(u.role)"
                >
                  {{ roleText(u.role) }}
                </span>
              </td>
              <td class="py-3 text-right">
                <AppButton variant="text" size="sm" @click="openEdit(u)">แก้ไข</AppButton>
                <AppButton variant="danger" size="sm" @click="remove(u)">ลบ</AppButton>
              </td>
            </tr>
          </tbody>
        </table>

        <!-- รายชื่อผู้ใช้ (มือถือ — card list) -->
        <div class="divide-y divide-line md:hidden">
          <div v-for="u in users" :key="u.id" class="flex items-center gap-2 py-3">
            <div class="min-w-0 flex-1">
              <div class="truncate font-medium text-ink-1">{{ u.display_name || u.username }}</div>
              <div class="text-xs text-ink-3">@{{ u.username }}</div>
              <span
                class="mt-1 inline-flex rounded-full border px-2 py-0.5 text-xs font-medium"
                :class="roleBadge(u.role)"
              >
                {{ roleText(u.role) }}
              </span>
            </div>
            <div class="flex shrink-0 items-center gap-1">
              <AppButton variant="text" size="sm" @click="openEdit(u)">แก้ไข</AppButton>
              <AppButton variant="danger" size="sm" @click="remove(u)">ลบ</AppButton>
            </div>
          </div>
        </div>
      </template>
    </AppCard>

    <!-- edit modal -->
    <div
      v-if="editOpen"
      class="fixed inset-0 z-50 flex items-center justify-center bg-ink-1/40 p-4"
      @click.self="closeEdit"
    >
      <div class="w-full max-w-sm rounded-2xl border border-line bg-surface p-5 shadow-lg">
        <h3 class="text-base font-bold text-ink-1">แก้ไขผู้ใช้</h3>

        <label class="mt-4 block text-xs font-semibold text-ink-2">
          ชื่อที่แสดง
          <input
            v-model="editForm.display_name"
            type="text"
            class="mt-1 w-full rounded-lg border border-line px-3 py-2 text-sm text-ink-1"
          />
        </label>

        <label class="mt-3 block text-xs font-semibold text-ink-2">
          Role
          <select
            v-model="editForm.role"
            class="mt-1 w-full rounded-lg border border-line bg-surface px-3 py-2 text-sm text-ink-1"
          >
            <option v-for="opt in ROLE_OPTIONS" :key="opt.value" :value="opt.value">
              {{ opt.label }}
            </option>
          </select>
        </label>

        <p v-if="actionError" class="mt-3 text-sm text-danger">{{ actionError }}</p>

        <div class="mt-5 flex justify-end gap-2">
          <AppButton variant="secondary" @click="closeEdit">ยกเลิก</AppButton>
          <AppButton :loading="saving" @click="saveEdit">บันทึก</AppButton>
        </div>
      </div>
    </div>
  </div>
</template>
