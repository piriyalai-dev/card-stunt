<script setup lang="ts">
/**
 * 👥 จัดการผู้ใช้ (admin — MANAGE_USERS)
 *
 * เพิ่มผู้ใช้ผ่าน PIRIvoice (ค้นชื่อ → pre-provision) · แก้ role/display_name · ลบ
 * role 3 ระดับ: admin / designer / staff — สิทธิ์ย่อยมาจาก config/roles.json ฝั่ง backend
 */
import { onMounted, ref } from 'vue'
import AppButton from '@/components/ui/AppButton.vue'
import AppCard from '@/components/ui/AppCard.vue'
import PageHeader from '@/components/ui/PageHeader.vue'
import PirivoiceUserSearchInput from '@/components/PirivoiceUserSearchInput.vue'
import { errorMessage } from '@/lib/format'
import * as usersService from '@/services/users'
import { provisionUser } from '@/services/pirivoiceUsers'
import type { UserOut, UserRole, PirivoiceUserSearchItem } from '@/types/domain'

const users = ref<UserOut[]>([])
const loading = ref(true)
const error = ref('')
const actionError = ref('')
const message = ref('')

const ROLE_LABEL: Record<UserRole, string> = {
  admin: 'แอดมิน',
  designer: 'ดีไซเนอร์',
  staff: 'เจ้าหน้าที่',
}

const ROLE_BADGE: Record<UserRole, string> = {
  admin: 'bg-brand-tint text-brand border-brand/20',
  designer: 'bg-ok-soft text-ok-strong border-ok-line',
  staff: 'bg-canvas text-ink-2 border-line',
}

// ── create modal (ผ่าน PIRIvoice) ─────────────────────────────────
const createOpen = ref(false)
const createUser = ref<PirivoiceUserSearchItem | null>(null)
const createRole = ref<UserRole>('staff')
const creating = ref(false)

// ── edit modal ────────────────────────────────────────────────────
const editOpen = ref(false)
const editing = ref<UserOut | null>(null)
const editForm = ref({ display_name: '', role: 'staff' as UserRole })
const saving = ref(false)

function openCreate(): void {
  createUser.value = null
  createRole.value = 'staff'
  actionError.value = ''
  createOpen.value = true
}

function closeCreate(): void {
  createOpen.value = false
  createUser.value = null
}

function onPickUser(user: PirivoiceUserSearchItem): void {
  createUser.value = user
}

async function submitCreate(): Promise<void> {
  if (!createUser.value || creating.value) return
  creating.value = true
  actionError.value = ''
  try {
    const created = await provisionUser(createUser.value.pirivoice_user_id, createRole.value)
    message.value = `เพิ่ม "${created.display_name || created.username}" แล้ว`
    closeCreate()
    await load()
  } catch (e) {
    actionError.value = errorMessage(e)
  } finally {
    creating.value = false
  }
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
    <PageHeader
      title="จัดการผู้ใช้"
      description="บัญชีผู้ดูแลระบบแปรอักษร — ค้นชื่อจาก PIRIvoice แล้วตั้ง role"
    >
      <template #actions>
        <AppButton @click="openCreate">
          <i class="bi bi-person-plus mr-1"></i> เพิ่มผู้ใช้
        </AppButton>
      </template>
    </PageHeader>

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
                  :class="ROLE_BADGE[u.role]"
                >
                  {{ ROLE_LABEL[u.role] }}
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
                :class="ROLE_BADGE[u.role]"
              >
                {{ ROLE_LABEL[u.role] }}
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

    <!-- create modal (ผ่าน PIRIvoice) -->
    <div
      v-if="createOpen"
      class="fixed inset-0 z-50 flex items-center justify-center bg-ink-1/40 p-4"
      @click.self="closeCreate"
    >
      <div class="w-full max-w-sm rounded-2xl border border-line bg-surface p-5 shadow-lg">
        <h3 class="text-base font-bold text-ink-1">เพิ่มผู้ใช้จาก PIRIvoice</h3>
        <p class="mt-0.5 text-xs text-ink-3">ค้นชื่อ ครู/สภา/เจ้าหน้าที่ แล้วตั้ง role</p>

        <div class="mt-4">
          <PirivoiceUserSearchInput scope="all" @select="onPickUser" />
        </div>

        <p v-if="createUser" class="mt-2 text-sm text-ink-1">
          เลือก: <b>{{ createUser.full_name || createUser.username }}</b>
        </p>

        <label class="mt-3 block text-xs font-semibold text-ink-2">
          Role
          <select
            v-model="createRole"
            class="mt-1 w-full rounded-lg border border-line bg-surface px-3 py-2 text-sm text-ink-1"
          >
            <option value="admin">แอดมิน</option>
            <option value="designer">ดีไซเนอร์</option>
            <option value="staff">เจ้าหน้าที่</option>
          </select>
        </label>

        <p v-if="actionError" class="mt-3 text-sm text-danger">{{ actionError }}</p>

        <div class="mt-5 flex justify-end gap-2">
          <AppButton variant="secondary" @click="closeCreate">ยกเลิก</AppButton>
          <AppButton :loading="creating" :disabled="!createUser" @click="submitCreate">สร้าง</AppButton>
        </div>
      </div>
    </div>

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
            <option value="admin">แอดมิน</option>
            <option value="designer">ดีไซเนอร์</option>
            <option value="staff">เจ้าหน้าที่</option>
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
