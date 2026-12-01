<script setup lang="ts">
import { onMounted, reactive, ref } from 'vue'
import AppButton from '@/components/ui/AppButton.vue'
import AppCard from '@/components/ui/AppCard.vue'
import AppEmptyState from '@/components/ui/AppEmptyState.vue'
import { errorMessage } from '@/lib/format'
import * as housesService from '@/services/houses'
import * as usersService from '@/services/users'
import type { House, HouseMember, HouseRole, UserOut } from '@/types/domain'

const houses = ref<House[]>([])
const users = ref<UserOut[]>([])
const loading = ref(true)
const error = ref('')

const ROLE_LABELS: Record<HouseRole, string> = {
  head: 'เฮด/หัวหน้าคณะ',
  designer: 'นักออกแบบ',
  staff: 'สตาฟ',
  student: 'นักเรียน',
}
const ROLE_OPTIONS = (Object.keys(ROLE_LABELS) as HouseRole[]).map((r) => ({
  value: r,
  label: ROLE_LABELS[r],
}))

async function load() {
  loading.value = true
  error.value = ''
  try {
    ;[houses.value, users.value] = await Promise.all([
      housesService.listHouses(),
      usersService.listUsers(),
    ])
  } catch (e) {
    error.value = errorMessage(e)
  } finally {
    loading.value = false
  }
}

onMounted(load)

// ── สร้างคณะสี ────────────────────────────────────────────────────
const showCreate = ref(false)
const saving = ref(false)
const formError = ref('')
const form = reactive({ name: '', slug: '', color_hex: '' })

function openCreate() {
  form.name = ''
  form.slug = ''
  form.color_hex = ''
  formError.value = ''
  showCreate.value = true
}

async function submitCreate() {
  if (!form.name.trim()) {
    formError.value = 'ต้องใส่ชื่อคณะสี'
    return
  }
  saving.value = true
  formError.value = ''
  try {
    await housesService.createHouse({
      name: form.name.trim(),
      slug: form.slug?.trim() || undefined,
      color_hex: form.color_hex?.trim() || null,
    })
    showCreate.value = false
    await load()
  } catch (e) {
    formError.value = errorMessage(e)
  } finally {
    saving.value = false
  }
}

async function removeHouse(h: House) {
  if (!window.confirm(`ลบคณะสี "${h.name}"?`)) return
  try {
    await housesService.deleteHouse(h.id)
    await load()
  } catch (e) {
    error.value = errorMessage(e)
  }
}

// ── สมาชิก ────────────────────────────────────────────────────────
const expandedId = ref<number | null>(null)
const members = ref<HouseMember[]>([])
const membersError = ref('')

async function toggleMembers(h: House) {
  if (expandedId.value === h.id) {
    expandedId.value = null
    return
  }
  expandedId.value = h.id
  members.value = []
  membersError.value = ''
  try {
    members.value = await housesService.listMembers(h.id)
  } catch (e) {
    membersError.value = errorMessage(e)
  }
}

const addForm = reactive<{ user_id: number | null; role: HouseRole }>({ user_id: null, role: 'student' })

async function addMember(h: House) {
  if (!addForm.user_id) return
  try {
    await housesService.addMember(h.id, addForm.user_id, addForm.role)
    addForm.user_id = null
    addForm.role = 'student'
    members.value = await housesService.listMembers(h.id)
  } catch (e) {
    membersError.value = errorMessage(e)
  }
}

async function changeRole(h: House, m: HouseMember, role: HouseRole) {
  try {
    await housesService.updateMember(h.id, m.user_id, role)
    members.value = await housesService.listMembers(h.id)
  } catch (e) {
    membersError.value = errorMessage(e)
  }
}

async function removeMember(h: House, m: HouseMember) {
  try {
    await housesService.removeMember(h.id, m.user_id)
    members.value = await housesService.listMembers(h.id)
  } catch (e) {
    membersError.value = errorMessage(e)
  }
}

function userName(id: number): string {
  const u = users.value.find((x) => x.id === id)
  return u ? u.display_name || u.username : `#${id}`
}
</script>

<template>
  <div class="flex min-h-[calc(100dvh-6rem)] flex-col lg:min-h-[calc(100dvh-2.5rem)]">
    <div class="mb-5 flex items-center justify-between gap-3">
      <div class="min-w-0">
        <h2 class="text-title-l font-bold text-ink-1">จัดการคณะสี</h2>
        <p class="mt-0.5 truncate text-sm text-ink-2">คณะสี = tenant ของโหมดแสตนเชียร์ (แยกข้อมูลเด็ดขาด)</p>
      </div>
      <AppButton @click="openCreate">
        <template #icon><i class="bi bi-plus-lg" aria-hidden="true" /></template>
        สร้างคณะสี
      </AppButton>
    </div>

    <p v-if="error" class="mb-4 rounded-control border border-danger/30 bg-danger-soft px-3 py-2 text-caption text-danger">
      {{ error }}
    </p>

    <AppCard v-if="showCreate" class="mb-5" :padded="true">
      <h3 class="mb-3 font-display text-title-m font-bold">สร้างคณะสีใหม่</h3>
      <form class="grid gap-3 sm:grid-cols-3" @submit.prevent="submitCreate">
        <div>
          <label class="mb-1 block text-caption font-semibold text-ink-2" for="house-name">ชื่อคณะสี</label>
          <input id="house-name" v-model="form.name" class="field" placeholder="เช่น คณะสีเขียว" required />
        </div>
        <div>
          <label class="mb-1 block text-caption font-semibold text-ink-2" for="house-slug">slug (ไม่บังคับ)</label>
          <input id="house-slug" v-model="form.slug" class="field" placeholder="green" />
        </div>
        <div>
          <label class="mb-1 block text-caption font-semibold text-ink-2" for="house-color">สี (ไม่บังคับ)</label>
          <input id="house-color" v-model="form.color_hex" class="field" placeholder="#16a34a" />
        </div>
        <p v-if="formError" class="text-caption text-danger sm:col-span-3">{{ formError }}</p>
        <div class="flex gap-2 sm:col-span-3">
          <AppButton type="submit" :loading="saving">สร้าง</AppButton>
          <AppButton variant="secondary" @click="showCreate = false">ยกเลิก</AppButton>
        </div>
      </form>
    </AppCard>

    <div v-if="loading" class="grid gap-3 sm:grid-cols-2">
      <div v-for="n in 2" :key="n" class="h-24 rounded-card border border-line bg-surface skeleton-shimmer" />
    </div>

    <AppEmptyState
      v-else-if="houses.length === 0"
      icon="bi-flag"
      title="ยังไม่มีคณะสี"
      description="สร้างคณะสีแรก แล้วผูกสมาชิก (เฮด/นักออกแบบ/สตาฟ/นักเรียน)"
    />

    <div v-else class="grid gap-3">
      <AppCard v-for="h in houses" :key="h.id" :padded="true">
        <div class="flex items-center gap-3">
          <span
            class="h-6 w-6 shrink-0 rounded-full border border-line"
            :style="h.color_hex ? { backgroundColor: h.color_hex } : {}"
          />
          <div class="min-w-0 flex-1">
            <h3 class="truncate font-display text-title-m font-bold">{{ h.name }}</h3>
            <p class="truncate text-caption text-ink-3">{{ h.slug }}</p>
          </div>
          <AppButton size="sm" variant="secondary" @click="toggleMembers(h)">
            {{ expandedId === h.id ? 'ปิดสมาชิก' : 'สมาชิก' }}
          </AppButton>
          <AppButton size="sm" variant="secondary" @click="removeHouse(h)">
            <i class="bi bi-trash" aria-hidden="true" />
          </AppButton>
        </div>

        <div v-if="expandedId === h.id" class="mt-4 border-t border-line pt-4">
          <p v-if="membersError" class="mb-2 text-caption text-danger">{{ membersError }}</p>

          <div class="mb-3 flex flex-wrap items-end gap-2">
            <div class="min-w-40 flex-1">
              <label class="mb-1 block text-caption font-semibold text-ink-2" for="member-user">ผู้ใช้</label>
              <select id="member-user" v-model="addForm.user_id" class="field">
                <option :value="null" disabled>เลือกผู้ใช้…</option>
                <option v-for="u in users" :key="u.id" :value="u.id">
                  {{ u.display_name || u.username }}
                </option>
              </select>
            </div>
            <div class="w-40">
              <label class="mb-1 block text-caption font-semibold text-ink-2" for="member-role">บทบาท</label>
              <select id="member-role" v-model="addForm.role" class="field">
                <option v-for="r in ROLE_OPTIONS" :key="r.value" :value="r.value">{{ r.label }}</option>
              </select>
            </div>
            <AppButton size="sm" @click="addMember(h)">เพิ่มสมาชิก</AppButton>
          </div>

          <ul v-if="members.length" class="divide-y divide-line">
            <li v-for="m in members" :key="m.user_id" class="flex items-center gap-3 py-2">
              <span class="min-w-0 flex-1 truncate text-sm text-ink-1">{{ userName(m.user_id) }}</span>
              <select
                :value="m.role"
                class="field !w-auto !py-1 text-caption"
                @change="changeRole(h, m, ($event.target as HTMLSelectElement).value as HouseRole)"
              >
                <option v-for="r in ROLE_OPTIONS" :key="r.value" :value="r.value">{{ r.label }}</option>
              </select>
              <AppButton size="sm" variant="secondary" @click="removeMember(h, m)">
                <i class="bi bi-x-lg" aria-hidden="true" />
              </AppButton>
            </li>
          </ul>
          <p v-else class="text-caption text-ink-3">ยังไม่มีสมาชิก</p>
        </div>
      </AppCard>
    </div>
  </div>
</template>
