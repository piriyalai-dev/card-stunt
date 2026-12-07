<script setup lang="ts">
import { computed, onBeforeUnmount, ref, watch } from 'vue'
import { RouterLink, RouterView, useRoute, useRouter } from 'vue-router'
import LifecycleBadge from '@/components/stand/LifecycleBadge.vue'
import StageMenu from '@/components/stand/StageMenu.vue'
import type { StageMenuItem } from '@/components/stand/types'
import { setAppChoice } from '@/lib/appChoice'
import { exitToHost } from '@/services/hostBridge'
import {
  computeStandPermissions,
  sharedStandProject,
  syncSharedProject,
} from '@/composables/stand/useRehearsalWorkspace'
import * as projectsService from '@/services/stand/projects'
import { useAuthStore } from '@/stores/auth'
import type { StandProject } from '@/types/stand'

/** 🎭 Stand shell — Task-grouped Clean Workspace navigation (02-design-system-and-ia §2.2) */
const route = useRoute()
const router = useRouter()
const authStore = useAuthStore()

const project = ref<StandProject | null>(null)
const loading = ref(false)
const error = ref('')
let projectRequest = 0

const projectId = computed(() => {
  const raw = route.params.projectId
  return raw ? Number(raw) : null
})

interface StandNavItem {
  key: string
  label: string
  icon: string
  routeName: string
  query?: Record<string, string>
  isActive: () => boolean
}

const permissions = computed(() =>
  computeStandPermissions({
    isAdmin: authStore.isAdmin,
    role: project.value?.my_role,
    lifecycle: project.value?.lifecycle,
  }),
)

const standModeQuery = computed(() =>
  typeof route.query.mode === 'string' ? route.query.mode : '',
)

const navGroups = computed<Array<{ label: string; items: StandNavItem[] }>>(() => [
  {
    label: 'เตรียมงาน',
    items: [
      {
        key: 'zones',
        label: 'ผังแสตน',
        icon: 'bi-grid-3x3-gap',
        routeName: 'stand-stand',
        query: { mode: 'zones' },
        isActive: () => route.name === 'stand-stand' && standModeQuery.value === 'zones',
      },
      {
        key: 'roster',
        label: 'รายชื่อนักเรียน',
        icon: 'bi-person-badge',
        routeName: 'stand-badges',
        isActive: () => route.name === 'stand-badges',
      },
      {
        key: 'equipment',
        label: 'จัดการอุปกรณ์',
        icon: 'bi-backpack2',
        routeName: 'stand-analytics',
        isActive: () =>
          route.name === 'stand-analytics' ||
          (route.name === 'stand-stand' && standModeQuery.value === 'equipment'),
      },
    ],
  },
  {
    label: 'การแสดง',
    items: [
      {
        key: 'songs',
        label: 'เพลงและท่าเชียร์',
        icon: 'bi-music-note-list',
        routeName: 'stand-songs',
        isActive: () => route.name === 'stand-songs',
      },
      {
        key: 'preview',
        label: 'ตรวจสอบและซ้อม',
        icon: 'bi-play-circle',
        routeName: 'stand-stand',
        query: { mode: 'preview' },
        isActive: () => route.name === 'stand-stand' && standModeQuery.value === 'preview',
      },
      ...(permissions.value.canRunLive
        ? [
            {
              key: 'live',
              label: 'ควบคุมการแสดงสด',
              icon: 'bi-broadcast',
              routeName: 'stand-live',
              isActive: () => route.name === 'stand-live',
            },
          ]
        : []),
    ],
  },
  {
    label: 'เอกสาร',
    items: [
      {
        key: 'print',
        label: 'พิมพ์เอกสาร',
        icon: 'bi-printer',
        routeName: 'stand-gallery',
        isActive: () => route.name === 'stand-gallery',
      },
    ],
  },
])

const mobileTabs = computed(() => [
  {
    key: 'overview',
    label: 'ภาพรวม',
    icon: 'bi-grid',
    to: { name: 'stand-stand', params: { projectId: projectId.value } },
    active: route.name === 'stand-stand' && standModeQuery.value !== 'zones',
  },
  {
    key: 'zones',
    label: 'ผังแสตน',
    icon: 'bi-grid-3x3-gap',
    to: { name: 'stand-stand', params: { projectId: projectId.value }, query: { mode: 'zones' } },
    active: route.name === 'stand-stand' && standModeQuery.value === 'zones',
  },
  {
    key: 'badges',
    label: 'รายชื่อ',
    icon: 'bi-person-badge',
    to: { name: 'stand-badges', params: { projectId: projectId.value } },
    active: route.name === 'stand-badges',
  },
  {
    key: 'songs',
    label: 'เพลง',
    icon: 'bi-music-note-list',
    to: { name: 'stand-songs', params: { projectId: projectId.value } },
    active: route.name === 'stand-songs',
  },
  {
    key: 'gallery',
    label: 'พิมพ์',
    icon: 'bi-printer',
    to: { name: 'stand-gallery', params: { projectId: projectId.value } },
    active: route.name === 'stand-gallery',
  },
])

const settingsVisible = computed(
  () =>
    authStore.isAdmin ||
    ['head', 'designer', 'staff'].includes(project.value?.my_role ?? ''),
)

const displayName = computed(() => authStore.displayName || '—')

const roleLabels: Record<string, string> = {
  admin: 'แอดมิน',
  designer: 'นักออกแบบ',
  staff: 'สตาฟ',
  student: 'นักเรียน',
}
const roleText = computed(() =>
  authStore.role ? roleLabels[authStore.role] ?? authStore.role : '',
)

function errText(value: unknown): string {
  return value instanceof Error ? value.message : 'เกิดข้อผิดพลาด'
}

async function loadProject(id: number) {
  const request = ++projectRequest
  loading.value = true
  error.value = ''
  try {
    const loaded = await projectsService.getProject(id)
    if (request !== projectRequest) return
    project.value = loaded
    syncSharedProject(loaded)
  } catch (cause) {
    if (request !== projectRequest) return
    project.value = null
    syncSharedProject(null)
    error.value = errText(cause)
  } finally {
    if (request === projectRequest) loading.value = false
  }
}

watch(sharedStandProject, (next) => {
  if (next && projectId.value && next.id === projectId.value) {
    project.value = next
  }
})

function reload() {
  if (projectId.value) void loadProject(projectId.value)
}

watch(
  projectId,
  (id) => {
    if (id) {
      void loadProject(id)
    } else {
      projectRequest += 1
      project.value = null
      syncSharedProject(null)
      error.value = ''
      loading.value = false
    }
  },
  { immediate: true },
)

onBeforeUnmount(() => {
  projectRequest += 1
  syncSharedProject(null)
})

function goPixel() {
  setAppChoice('pixel', authStore.user?.id)
  void router.push({ name: 'admin-home' })
}

function openLauncher() {
  void router.push({ name: 'launcher' })
}

function goBackToPirivoice() {
  exitToHost()
}

function handleLogout() {
  void authStore.logout()
}

const menuItems = computed<StageMenuItem[]>(() => {
  const items: StageMenuItem[] = []
  if (projectId.value) {
    items.push({
      label: 'งานของฉัน',
      icon: 'bi-collection',
      onClick: () => void router.push({ name: 'stand-home' }),
    })
    if (settingsVisible.value) {
      items.push({
        label: 'ตั้งค่าโปรเจกต์',
        icon: 'bi-gear',
        onClick: () =>
          void router.push({
            name: 'stand-settings',
            params: { projectId: projectId.value },
          }),
      })
    }
  }
  items.push({ label: 'สลับไป Pixel Stand', icon: 'bi-easel2', onClick: goPixel })
  items.push({ label: 'เลือกแอป…', icon: 'bi-grid', onClick: openLauncher })
  items.push({ label: 'กลับสู่ PIRIvoice', icon: 'bi-arrow-left', onClick: goBackToPirivoice })
  items.push({
    label: 'ออกจากระบบ',
    icon: 'bi-box-arrow-right',
    danger: true,
    onClick: handleLogout,
  })
  return items
})
</script>

<template>
  <div class="stand-root st-shell">
    <!-- sidebar (desktop) -->
    <aside class="st-sidebar">
      <div class="st-sidebar-brand">
        <span class="st-sidebar-mark">P</span>
        <div style="min-width: 0; line-height: 1.2">
          <div style="font-size: 14px; font-weight: 700">PIRIvoice</div>
          <div class="st-panel-meta" style="font-size: 11px">ระบบแสตนเชียร์</div>
        </div>
      </div>

      <div class="st-sidebar-project">
        <template v-if="project">
          <div class="st-row" style="min-width: 0">
            <span
              class="st-dot"
              :style="{ background: project.color_hex || 'var(--st-accent)' }"
            />
            <span
              style="
                overflow: hidden;
                font-weight: 600;
                text-overflow: ellipsis;
                white-space: nowrap;
              "
            >
              {{ project.name }}
            </span>
          </div>
          <div style="margin-top: 6px">
            <LifecycleBadge :lifecycle="project.lifecycle" />
          </div>
        </template>
        <template v-else>
          <div style="font-size: 14px; font-weight: 600">งานของฉัน</div>
          <p class="st-panel-meta">เลือกงานแสตนของคุณ</p>
        </template>
      </div>

      <nav class="st-sidebar-nav">
        <RouterLink
          :to="{ name: 'stand-home' }"
          class="st-nav-link"
          :class="{ 'st-nav-link--active': route.name === 'stand-home' }"
        >
          <i class="bi bi-collection" aria-hidden="true" /> งานของฉัน
        </RouterLink>

        <template v-if="project && projectId">
          <RouterLink
            :to="{ name: 'stand-stand', params: { projectId } }"
            class="st-nav-link"
            :class="{
              'st-nav-link--active':
                route.name === 'stand-stand' &&
                !['zones', 'equipment', 'preview'].includes(standModeQuery),
            }"
          >
            <i class="bi bi-grid" aria-hidden="true" /> ภาพรวมงาน
          </RouterLink>

          <template v-for="group in navGroups" :key="group.label">
            <div class="st-nav-label">{{ group.label }}</div>
            <RouterLink
              v-for="item in group.items"
              :key="item.key"
              :to="{ name: item.routeName, params: { projectId }, query: item.query }"
              class="st-nav-link"
              :class="{ 'st-nav-link--active': item.isActive() }"
            >
              <i :class="`bi ${item.icon}`" aria-hidden="true" />
              {{ item.label }}
            </RouterLink>
          </template>

          <RouterLink
            v-if="settingsVisible"
            :to="{ name: 'stand-settings', params: { projectId } }"
            class="st-nav-link"
            :class="{ 'st-nav-link--active': route.name === 'stand-settings' }"
            style="margin-top: 8px"
          >
            <i class="bi bi-gear" aria-hidden="true" /> ตั้งค่างาน
          </RouterLink>
        </template>
      </nav>

      <div class="st-sidebar-foot">
        <button type="button" class="st-nav-link" style="width: 100%" @click="goPixel">
          <i class="bi bi-easel2" aria-hidden="true" /> สลับไป Pixel Stand
        </button>
        <button type="button" class="st-nav-link" style="width: 100%" @click="openLauncher">
          <i class="bi bi-grid" aria-hidden="true" /> เลือกแอป…
        </button>
        <button type="button" class="st-nav-link" style="width: 100%" @click="goBackToPirivoice">
          <i class="bi bi-arrow-left" aria-hidden="true" /> กลับสู่ PIRIvoice
        </button>
        <hr class="st-divider" />
        <div style="font-size: 14px; font-weight: 600">{{ displayName }}</div>
        <div class="st-panel-meta">{{ roleText }}</div>
        <button
          type="button"
          class="st-nav-link"
          style="margin-top: 4px; width: 100%"
          @click="handleLogout"
        >
          <i class="bi bi-box-arrow-right" aria-hidden="true" /> ออกจากระบบ
        </button>
      </div>
    </aside>

    <div class="st-main">
      <!-- mobile top bar -->
      <header class="st-mobile-top">
        <RouterLink
          v-if="projectId"
          :to="{ name: 'stand-home' }"
          class="st-btn st-btn--ghost st-btn--sm"
          aria-label="กลับงานของฉัน"
        >
          <i class="bi bi-arrow-left text-lg" aria-hidden="true" />
        </RouterLink>
        <span v-else class="st-sidebar-mark">P</span>

        <div style="min-width: 0; flex: 1">
          <div
            style="
              overflow: hidden;
              font-size: 14px;
              font-weight: 600;
              text-overflow: ellipsis;
              white-space: nowrap;
            "
          >
            {{ project?.name || (projectId ? 'งานแสตน' : 'ระบบแสตนเชียร์') }}
          </div>
        </div>

        <LifecycleBadge v-if="project" :lifecycle="project.lifecycle" />
        <StageMenu :items="menuItems" label="เมนู" />
      </header>

      <!-- desktop header -->
      <header v-if="projectId" class="st-header">
        <div style="min-width: 0">
          <div style="font-size: 14px; font-weight: 600">
            {{ project?.name || '…' }}
          </div>
        </div>
        <LifecycleBadge v-if="project" :lifecycle="project.lifecycle" />
        <div class="st-row" style="margin-left: auto">
          <RouterLink
            v-if="settingsVisible"
            :to="{ name: 'stand-settings', params: { projectId } }"
            class="st-btn st-btn--ghost st-btn--sm"
          >
            <i class="bi bi-gear" aria-hidden="true" /> ตั้งค่า
          </RouterLink>
          <StageMenu :items="menuItems" label="เมนู" />
        </div>
      </header>

      <main class="st-content">
        <div v-if="projectId && loading" class="st-stack">
          <div class="st-skeleton" style="height: 32px; width: 240px" />
          <div class="st-skeleton" style="height: 180px" />
        </div>

        <div v-else-if="projectId && error" class="st-stack">
          <div class="st-error">{{ error }}</div>
          <div class="st-row">
            <button type="button" class="st-btn st-btn--outline" @click="reload">
              ลองใหม่
            </button>
            <RouterLink :to="{ name: 'stand-home' }" class="st-btn st-btn--ghost">
              กลับงานของฉัน
            </RouterLink>
          </div>
        </div>

        <RouterView v-else :key="route.path" />
      </main>

      <!-- mobile bottom nav -->
      <nav v-if="projectId" class="st-bottom-nav" aria-label="แท็บงาน">
        <RouterLink
          v-for="item in mobileTabs"
          :key="item.key"
          :to="item.to"
          class="st-bottom-item"
          :class="{ 'st-bottom-item--active': item.active }"
        >
          <i :class="`bi ${item.icon}`" aria-hidden="true" />
          <span>{{ item.label }}</span>
        </RouterLink>
      </nav>
    </div>
  </div>
</template>
