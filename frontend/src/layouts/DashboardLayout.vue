<script setup lang="ts">
import { computed } from 'vue'
import { RouterLink, RouterView, useRoute, useRouter } from 'vue-router'
import type { RouteLocationRaw } from 'vue-router'
import { useShellLayout } from '@/composables/useShellLayout'
import { filterGlobalNavGroups } from '@/constants/nav'
import { roleLabel } from '@/constants/roles'
import { setAppChoice } from '@/lib/appChoice'
import { exitToHost } from '@/services/hostBridge'
import { useAuthStore } from '@/stores/auth'
import AppDropdown from '@/components/ui/AppDropdown.vue'
import PixelLogo from '@/components/pixel/PixelLogo.vue'
import type { DropdownItem } from '@/components/ui/types'

/**
 * 🏠 Global Shell — หน้าแดชบอร์ด + หน้าระบบ (users / audit / positions / shirt-sizes)
 * เดสก์ท็อป = sidebar ซ้าย · มือถือ = top bar + เมนู ⋮
 */
const route = useRoute()
const router = useRouter()
const authStore = useAuthStore()
const { isLargeFont } = useShellLayout()

const groups = computed(() =>
  filterGlobalNavGroups((permission) => authStore.hasPermission(permission)),
)

const displayName = computed(() => authStore.displayName || '—')
const roleText = computed(() => roleLabel(authStore.role))

const currentLabel = computed(() => {
  const fromNav = groups.value.flatMap((g) => g.items).find((i) => i.key && route.name === i.to.name)
  if (fromNav) return fromNav.label
  if (route.name === 'admin-users-new') return 'เพิ่มผู้ใช้'
  return 'งานทั้งหมด'
})

const mobileItems = computed(() => groups.value.flatMap((g) => g.items))

const MOBILE_LABEL: Record<string, string> = {
  home: 'งานทั้งหมด',
  positions: 'ตำแหน่ง',
  'shirt-sizes': 'ไซส์เสื้อ',
  users: 'ผู้ใช้',
  audit: 'บันทึก',
}

function mobileLabel(item: { key?: string; label: string }): string {
  return MOBILE_LABEL[item.key ?? ''] ?? item.label
}

function handleLogout() {
  authStore.logout()
}

// 🧭 สลับไประบบแสตน — จำ choice ต่อผู้ใช้
function switchToStand() {
  setAppChoice('stand', authStore.user?.id)
  void router.push({ name: 'stand-home' })
}

// 🔗 "← กลับสู่ PIRIvoice" — ถ้าอยู่ใน iframe ส่ง postMessage ให้ parent จัดการ (ไม่ navigate ตัว iframe)
function goBackToPirivoice() {
  exitToHost()
}

// เมนู ⋮ บนมือถือ — ใช้กลุ่มสิทธิ์เดียวกับ sidebar
const menuItems = computed<DropdownItem[]>(() => {
  const system = groups.value
    .flatMap((g) => g.items)
    .filter((i) => i.permission)
    .map((i) => ({ label: i.label, icon: i.icon, to: i.to as RouteLocationRaw }))
  return [
    ...system,
    { label: 'สลับไประบบแสตนเชียร์', icon: 'bi-music-note-beamed', onClick: switchToStand },
    { label: 'กลับสู่ PIRIvoice', icon: 'bi-arrow-left', onClick: goBackToPirivoice },
    { label: 'ออกจากระบบ', icon: 'bi-box-arrow-right', danger: true, onClick: handleLogout },
  ]
})
</script>

<template>
  <div class="pixel-shell" :class="{ 'is-flow': isLargeFont }">
    <aside aria-label="เมนูหลัก">
      <PixelLogo :to="{ name: 'admin-home' }" />
      <div class="sectionLabel">พื้นที่ทำงาน</div>

      <nav class="primary-nav" aria-label="เมนูหลัก">
        <template v-for="g in groups" :key="g.key">
          <div v-if="g.key !== 'overview'" class="sectionLabel dash-group">{{ g.label }}</div>
          <RouterLink
            v-for="item in g.items"
            :key="item.key"
            :to="item.to"
            class="sideLink"
            :class="{ active: route.name === item.to.name }"
            :aria-current="route.name === item.to.name ? 'page' : undefined"
          >
            <i :class="['bi', item.icon, 'shrink-0']" aria-hidden="true" />
            <span class="min-w-0 break-words">{{ item.label }}</span>
          </RouterLink>
        </template>
      </nav>

      <div class="sideBottom">
        <button
          type="button"
          class="sideLink"
          @click="switchToStand"
        >
          <i class="bi bi-music-note-beamed shrink-0" aria-hidden="true" />
          <span class="min-w-0 break-words">สลับไประบบแสตนเชียร์</span>
        </button>
        <button
          type="button"
          class="sideLink"
          @click="goBackToPirivoice"
        >
          <i class="bi bi-arrow-left shrink-0" aria-hidden="true" />
          <span class="min-w-0 break-words">กลับสู่ PIRIvoice</span>
        </button>
        <button
          type="button"
          class="sideLink dash-logout"
          @click="handleLogout"
        >
          <i class="bi bi-box-arrow-right shrink-0" aria-hidden="true" />
          <span class="min-w-0 break-words">ออกจากระบบ</span>
        </button>
        <div class="line sideUser">
          <span class="avatar" aria-hidden="true">{{ (displayName || 'ผ').trim().charAt(0) || 'ผ' }}</span>
          <span class="min-w-0">
            <b class="cut">{{ displayName }}</b>
            <small>{{ roleText }}</small>
          </span>
        </div>
      </div>
    </aside>

    <div class="shell">
      <header class="top">
        <div class="line grow">
          <PixelLogo class="onlyMobile" compact :to="{ name: 'admin-home' }" />
          <b class="event cut">Pixel Stand</b>
          <span class="desktop crumb">/</span>
          <span class="desktop small">{{ currentLabel }}</span>
        </div>
        <div class="desktop line">
          <span class="small">{{ displayName }}</span>
          <span class="avatar" aria-hidden="true">{{ (displayName || 'ผ').trim().charAt(0) || 'ผ' }}</span>
        </div>
        <div class="onlyMobile ml-auto flex items-center">
          <AppDropdown :items="menuItems" label="เมนู">
            <template #trigger><i class="bi bi-person-circle text-[22px]" aria-hidden="true" /></template>
          </AppDropdown>
        </div>
      </header>

      <main>
        <div class="pixel-ref">
          <RouterView />
        </div>
      </main>
    </div>

    <nav class="mobileNav" aria-label="เมนูหลัก">
      <RouterLink
        v-for="item in mobileItems"
        :key="item.key"
        :to="item.to"
        :class="{ active: route.name === item.to.name }"
        :aria-current="route.name === item.to.name ? 'page' : undefined"
      >
        <i :class="['bi', item.icon]" aria-hidden="true" />
        <span>{{ mobileLabel(item) }}</span>
      </RouterLink>
    </nav>
  </div>
</template>

<style scoped>
.primary-nav {
  display: flex;
  flex-direction: column;
}
.dash-group {
  margin-top: 16px;
}
.dash-logout {
  color: var(--red);
}
.sideLink .bi {
  width: 21px;
  font-size: 18px;
  line-height: 1;
  text-align: center;
  flex: none;
}
.mobileNav .bi {
  font-size: 18px;
  line-height: 1;
}
</style>
