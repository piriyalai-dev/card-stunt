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
import AppModal from '@/components/ui/AppModal.vue'
import PixelIcon from '@/components/pixel/PixelIcon.vue'
import PixelTitle from '@/components/pixel/PixelTitle.vue'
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

// tone map for the reference `.pill` (admin = red tint, designer = green, staff/other = neutral)
const ROLE_BADGE: Record<string, string> = {
  admin: 'role-admin',
  designer: 'yes',
  staff: 'role-staff',
}

/** บทบาทพื้นฐาน/ยังไม่ตั้ง (student/อื่น ๆ) → badge เทาอ่อน ไม่ใช่ช่องว่าง `—` */
function roleBadge(role: string): string {
  return ROLE_BADGE[role] ?? 'role-staff'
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
  <div class="pixel-ref users-page">
    <!-- header: ชื่อ + subtitle · ปุ่มเพิ่มผู้ใช้ -->
    <PixelTitle title="จัดการผู้ใช้">
      <template #actions>
        <button type="button" class="primary slim" @click="goCreate">
          <PixelIcon name="plus" />เพิ่มผู้ใช้
        </button>
      </template>
    </PixelTitle>
    <p class="page-desc">บัญชีผู้ดูแลระบบแปรอักษร — ค้นชื่อจาก PIRIvoice แล้วตั้ง role</p>

    <p v-if="message" class="notice good">{{ message }}</p>
    <p v-if="actionError" class="notice error">{{ actionError }}</p>

    <section class="card users-card">
      <div class="cardhead">
        <h2>รายชื่อผู้ใช้</h2>
        <small v-if="!loading && !error && users.length">{{ users.length }} บัญชี</small>
      </div>

      <div v-if="loading" class="empty">กำลังโหลด…</div>

      <p v-else-if="error" class="empty error">{{ error }}</p>

      <div v-else-if="users.length === 0" class="empty">ยังไม่มีผู้ใช้</div>

      <template v-else>
        <!-- ตารางผู้ใช้ (desktop) -->
        <table class="users-table">
          <thead>
            <tr>
              <th>ผู้ใช้</th>
              <th>role</th>
              <th class="actionsCol">จัดการ</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="u in users" :key="u.id">
              <td class="userCol">
                <div class="userName">{{ u.display_name || u.username }}</div>
                <div class="userHandle">@{{ u.username }}</div>
              </td>
              <td>
                <span class="pill" :class="roleBadge(u.role)">{{ roleText(u.role) }}</span>
              </td>
              <td class="actionsCol">
                <button type="button" class="text actionBtn" @click="openEdit(u)">แก้ไข</button>
                <button type="button" class="text actionBtn dangerText" @click="remove(u)">ลบ</button>
              </td>
            </tr>
          </tbody>
        </table>

        <!-- รายชื่อผู้ใช้ (มือถือ — stacked rows) -->
        <div class="users-mobile">
          <div v-for="u in users" :key="u.id" class="entry userRow">
            <div class="grow userInfo">
              <b class="cut">{{ u.display_name || u.username }}</b>
              <small class="cut">@{{ u.username }}</small>
              <span class="pill" :class="roleBadge(u.role)">{{ roleText(u.role) }}</span>
            </div>
            <div class="userActions">
              <button type="button" class="text actionBtn" @click="openEdit(u)">แก้ไข</button>
              <button type="button" class="text actionBtn dangerText" @click="remove(u)">ลบ</button>
            </div>
          </div>
        </div>
      </template>
    </section>

    <!-- edit modal -->
    <AppModal v-model="editOpen" title="แก้ไขผู้ใช้" size="sm">
      <div class="editForm">
        <label class="fieldLabel">
          <small>ชื่อที่แสดง</small>
          <input v-model="editForm.display_name" type="text" />
        </label>

        <label class="fieldLabel">
          <small>Role</small>
          <select v-model="editForm.role">
            <option v-for="opt in ROLE_OPTIONS" :key="opt.value" :value="opt.value">
              {{ opt.label }}
            </option>
          </select>
        </label>

        <p v-if="actionError" class="formError">{{ actionError }}</p>
      </div>

      <template #footer>
        <div class="modalFoot">
          <button type="button" @click="closeEdit">ยกเลิก</button>
          <button
            type="button"
            class="primary"
            :disabled="saving"
            :aria-busy="saving || undefined"
            @click="saveEdit"
          >
            บันทึก
          </button>
        </div>
      </template>
    </AppModal>
  </div>
</template>

<style scoped>
.users-page {
  min-width: 0;
}
.page-desc {
  margin: -8px 0 14px;
  font-size: 14px;
  color: var(--muted);
}
.users-page .notice.error {
  background: #fdecee;
  color: var(--red);
}
.users-page .empty.error {
  color: var(--red);
}
.users-card .cardhead {
  margin-bottom: 4px;
}
.users-page .pill.role-admin {
  background: var(--redbg);
  color: var(--red);
}
.users-page .pill.role-staff {
  background: #f1f3f6;
  color: #526071;
}
.users-table {
  display: none;
  width: 100%;
  border-collapse: collapse;
}
.users-mobile {
  display: block;
}
@media (min-width: 768px) {
  .users-table {
    display: table;
  }
  .users-mobile {
    display: none;
  }
}
.users-table th {
  padding: 0 12px 8px 0;
  text-align: left;
  font-size: 13px;
  font-weight: 600;
  color: var(--muted);
  white-space: nowrap;
}
.users-table td {
  padding: 10px 12px 10px 0;
  border-top: 1px solid var(--line);
  vertical-align: middle;
}
.users-table th:last-child,
.users-table td:last-child {
  padding-right: 0;
}
.users-table .actionsCol {
  text-align: right;
  white-space: nowrap;
}
.userCol {
  min-width: 0;
}
.userName {
  font-size: 15px;
  font-weight: 600;
  color: var(--ink);
  overflow-wrap: anywhere;
}
.userHandle {
  font-size: 13px;
  color: var(--muted);
  overflow-wrap: anywhere;
}
.users-page .actionBtn {
  padding: 0 8px;
  min-height: 48px;
  border-radius: 10px;
  font-size: 14px;
  font-weight: 600;
  flex: none;
}
.users-page .dangerText {
  color: var(--red);
}
.users-page .actionsCol .actionBtn + .actionBtn {
  margin-left: 2px;
}
.users-page .userRow {
  align-items: center;
  flex-wrap: wrap;
  gap: 8px 12px;
}
.users-page .userInfo {
  display: grid;
  gap: 2px;
  min-width: 0;
}
.userInfo b {
  display: block;
  font-size: 15px;
  color: var(--ink);
}
.userInfo small {
  display: block;
  font-size: 13px;
  color: var(--muted);
}
.userInfo .pill {
  justify-self: start;
  margin-top: 4px;
}
.userActions {
  display: flex;
  align-items: center;
  flex: none;
  margin-left: auto;
}
.editForm {
  display: grid;
  gap: 12px;
  padding-bottom: 2px;
}
.fieldLabel {
  display: block;
}
.fieldLabel small {
  display: block;
  margin-bottom: 4px;
  font-size: 13px;
  font-weight: 600;
  color: var(--muted);
}
.formError {
  color: var(--red);
  font-size: 14px;
}
.modalFoot {
  display: flex;
  justify-content: flex-end;
  gap: 8px;
  flex-wrap: wrap;
}
</style>
