<script setup lang="ts">
import { computed } from 'vue'
import { RouterLink, RouterView, useRoute, useRouter } from 'vue-router'
import type { RouteLocationRaw } from 'vue-router'
import { useAuthStore } from '@/stores/auth'
import { NAV_GROUPS } from '@/constants/nav'
import { roleLabel } from '@/constants/roles'
import { exitToHost } from '@/services/hostBridge'
import { setAppChoice } from '@/lib/appChoice'
import AppDropdown from '@/components/ui/AppDropdown.vue'
import type { DropdownItem } from '@/components/ui/types'

/**
 * 🏠 Global Shell — หน้าแดชบอร์ด + หน้าระบบ (users / audit / staff-seats)
 * เดสก์ท็อป = sidebar ซ้าย · มือถือ = top bar + เมนู ⋮ (surface หน้าระบบที่ไม่มี sidebar)
 */
const route = useRoute()
const router = useRouter()
const authStore = useAuthStore()

const groups = computed(() =>
  NAV_GROUPS.map((g) => ({
    ...g,
    items: g.items.filter((item) => !item.permission || authStore.hasPermission(item.permission)),
  })).filter((g) => g.items.length > 0),
)

const displayName = computed(() => authStore.displayName || '—')
const roleText = computed(() => roleLabel(authStore.role))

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

// เมนู ⋮ บนมือถือ — รวมหน้าระบบที่ไม่มี sidebar บนมือถือ (surface menu)
const menuItems = computed<DropdownItem[]>(() => {
  const system = NAV_GROUPS.flatMap((g) => g.items)
    .filter((i) => i.permission && authStore.hasPermission(i.permission))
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
  <div class="flex h-[100dvh] overflow-hidden overscroll-none bg-canvas font-sans text-ink-1">
    <!-- sidebar (desktop) -->
    <aside class="hidden w-56 shrink-0 flex-col border-r border-line bg-surface lg:flex">
      <div class="flex h-14 items-center gap-2.5 border-b border-line px-4">
        <div class="grid h-8 w-8 place-items-center rounded-control bg-brand font-display font-extrabold text-white">P</div>
        <div class="min-w-0 leading-tight">
          <div class="font-display text-sm font-bold text-ink-1">PIRIvoice</div>
          <div class="text-[11px] text-ink-2">ระบบแปรอักษรแผ่นป้าย</div>
        </div>
      </div>

      <nav class="flex-1 overflow-y-auto px-3 py-4">
        <div v-for="g in groups" :key="g.key" class="mb-5">
          <div class="mb-1 px-2 text-caption font-semibold text-ink-3">{{ g.label }}</div>
          <RouterLink
            v-for="item in g.items"
            :key="item.key"
            :to="item.to"
            class="flex items-center gap-2.5 rounded-control px-2 py-2.5 text-sm"
            :class="route.name === item.to.name ? 'bg-brand-tint text-brand' : 'text-ink-2 hover:bg-brand-tint hover:text-brand'"
          >
            <i :class="`bi ${item.icon}`" aria-hidden="true"></i>
            {{ item.label }}
          </RouterLink>
        </div>
      </nav>

      <div class="border-t border-line px-4 py-3.5">
        <div class="px-1">
          <div class="truncate text-sm font-semibold text-ink-1">{{ displayName }}</div>
          <div class="text-caption text-ink-2">{{ roleText }}</div>
        </div>
        <div class="mt-2.5 space-y-0.5 border-t border-line pt-2.5">
          <button
            type="button"
            class="flex w-full items-center gap-2 rounded-control px-2 py-1.5 text-left text-sm text-ink-2 transition-colors hover:bg-canvas hover:text-brand"
            @click="switchToStand"
          >
            <i class="bi bi-music-note-beamed text-base" aria-hidden="true" />
            <span>สลับไประบบแสตนเชียร์</span>
          </button>
          <button
            type="button"
            class="flex w-full items-center gap-2 rounded-control px-2 py-1.5 text-left text-sm text-ink-2 transition-colors hover:bg-canvas hover:text-brand"
            @click="goBackToPirivoice"
          >
            <i class="bi bi-arrow-left text-base" aria-hidden="true" />
            <span>กลับสู่ PIRIvoice</span>
          </button>
          <button
            type="button"
            class="flex w-full items-center gap-2 rounded-control px-2 py-1.5 text-left text-sm text-ink-2 transition-colors hover:bg-danger-soft hover:text-danger"
            @click="handleLogout"
          >
            <i class="bi bi-box-arrow-right text-base" aria-hidden="true" />
            <span>ออกจากระบบ</span>
          </button>
        </div>
      </div>
    </aside>

    <!-- main column -->
    <div class="flex min-w-0 flex-1 flex-col overflow-hidden">
      <!-- mobile top bar -->
      <header class="flex h-14 shrink-0 items-center gap-3 border-b border-line bg-surface px-4 lg:hidden">
        <div class="grid h-8 w-8 place-items-center rounded-lg bg-brand font-display font-extrabold text-white">P</div>
        <span class="whitespace-nowrap font-display font-bold">Pixel Stand</span>
        <div class="ml-auto flex items-center">
          <AppDropdown :items="menuItems" label="เมนู">
            <template #trigger><i class="bi bi-person-circle text-[22px]" aria-hidden="true" /></template>
          </AppDropdown>
        </div>
      </header>

      <!-- overscroll-contain: กัน scroll ทะลุไปทั้งหน้า (mobile) — layout/browser bar ไม่ขยับ -->
      <main class="flex-1 overflow-y-auto overscroll-contain">
        <div class="mx-auto w-full max-w-5xl px-4 py-5 sm:px-6 lg:px-8">
          <RouterView />
        </div>
      </main>
    </div>
  </div>
</template>
