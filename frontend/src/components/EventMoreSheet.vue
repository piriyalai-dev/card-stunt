<script setup lang="ts">
import { computed } from 'vue'
import { RouterLink } from 'vue-router'
import AppSheet from '@/components/ui/AppSheet.vue'
import {
  getEventMoreSections,
  resolveEventWorkspaceParent,
  type EventNavItem,
} from '@/constants/nav'
import { roleLabel } from '@/constants/roles'
import { useAuthStore } from '@/stores/auth'

const props = defineProps<{
  modelValue: boolean
  eventId: number
  eventName: string
  publicPath: string | null
  activeRouteName: unknown
}>()

const emit = defineEmits<{
  'update:modelValue': [value: boolean]
  navigate: []
  'open-public': []
  'switch-stand': []
  'go-pirivoice': []
  logout: []
}>()

const authStore = useAuthStore()

const sections = computed(() => getEventMoreSections((perm) => authStore.hasPermission(perm)))
const activeParent = computed(() => resolveEventWorkspaceParent(props.activeRouteName))
const userSummary = computed(() => {
  const name = authStore.displayName || '—'
  const role = roleLabel(authStore.role)
  return `${props.eventName} · ${name} (${role})`
})

function close(): void {
  emit('update:modelValue', false)
}

function handleNavigate(): void {
  emit('navigate')
}

function isItemActive(item: EventNavItem): boolean {
  return activeParent.value === item.name
}

function runAction(action: 'open-public' | 'switch-stand' | 'go-pirivoice' | 'logout'): void {
  close()
  if (action === 'open-public') emit('open-public')
  else if (action === 'switch-stand') emit('switch-stand')
  else if (action === 'go-pirivoice') emit('go-pirivoice')
  else emit('logout')
}
</script>

<template>
  <AppSheet
    :model-value="props.modelValue"
    title="เพิ่มเติม"
    :description="userSummary"
    @update:model-value="emit('update:modelValue', $event)"
  >
    <div class="space-y-4 px-2 py-1">
      <section v-for="section in sections" :key="section.key" class="space-y-1">
        <h3 class="px-2 text-caption font-semibold text-ink-3">{{ section.label }}</h3>
        <div class="divide-y divide-line overflow-hidden rounded-card border border-line bg-surface">
          <RouterLink
            v-for="item in section.items"
            :key="item.name"
            :to="{ name: item.name, params: { eventId: props.eventId } }"
            class="flex min-h-[48px] items-center gap-3 px-3 py-2.5 text-left transition-colors hover:bg-canvas"
            :class="isItemActive(item) ? 'bg-brand-tint/60 text-brand' : 'text-ink-1'"
            :aria-current="isItemActive(item) ? 'page' : undefined"
            @click="handleNavigate"
          >
            <i :class="['bi', item.icon, 'shrink-0 text-lg']" aria-hidden="true" />
            <div class="min-w-0 flex-1">
              <div class="text-sm font-semibold leading-snug">{{ item.mobileLabel }}</div>
              <div v-if="item.description" class="text-caption leading-snug text-ink-2">
                {{ item.description }}
              </div>
            </div>
            <i class="bi bi-chevron-right shrink-0 text-sm text-ink-3" aria-hidden="true" />
          </RouterLink>
        </div>
      </section>

      <section class="space-y-1">
        <h3 class="px-2 text-caption font-semibold text-ink-3">บัญชีและระบบ</h3>
        <div class="divide-y divide-line overflow-hidden rounded-card border border-line bg-surface">
          <button
            v-if="props.publicPath"
            type="button"
            class="flex min-h-[48px] w-full items-center gap-3 px-3 py-2.5 text-left text-ink-1 transition-colors hover:bg-canvas"
            @click="runAction('open-public')"
          >
            <i class="bi bi-box-arrow-up-right shrink-0 text-lg" aria-hidden="true" />
            <div class="min-w-0 flex-1">
              <div class="text-sm font-semibold leading-snug">เปิดหน้าผู้ชม</div>
              <div class="text-caption leading-snug text-ink-2">เปิดในบัญชีนี้ · อาจบันทึกการเข้า</div>
            </div>
            <i class="bi bi-chevron-right shrink-0 text-sm text-ink-3" aria-hidden="true" />
          </button>

          <RouterLink
            :to="{ name: 'admin-home' }"
            class="flex min-h-[48px] items-center gap-3 px-3 py-2.5 text-left text-ink-1 transition-colors hover:bg-canvas"
            @click="handleNavigate"
          >
            <i class="bi bi-grid-1x2 shrink-0 text-lg" aria-hidden="true" />
            <div class="min-w-0 flex-1">
              <div class="text-sm font-semibold leading-snug">งานทั้งหมด</div>
              <div class="text-caption leading-snug text-ink-2">ตำแหน่ง · ทะเบียน · ชุดไซส์ · ผู้ใช้</div>
            </div>
            <i class="bi bi-chevron-right shrink-0 text-sm text-ink-3" aria-hidden="true" />
          </RouterLink>

          <button
            type="button"
            class="flex min-h-[48px] w-full items-center gap-3 px-3 py-2.5 text-left text-ink-1 transition-colors hover:bg-canvas"
            @click="runAction('switch-stand')"
          >
            <i class="bi bi-music-note-beamed shrink-0 text-lg" aria-hidden="true" />
            <div class="min-w-0 flex-1">
              <div class="text-sm font-semibold leading-snug">สลับไประบบแสตนเชียร์</div>
            </div>
            <i class="bi bi-chevron-right shrink-0 text-sm text-ink-3" aria-hidden="true" />
          </button>

          <button
            type="button"
            class="flex min-h-[48px] w-full items-center gap-3 px-3 py-2.5 text-left text-ink-1 transition-colors hover:bg-canvas"
            @click="runAction('go-pirivoice')"
          >
            <i class="bi bi-arrow-left shrink-0 text-lg" aria-hidden="true" />
            <div class="min-w-0 flex-1">
              <div class="text-sm font-semibold leading-snug">กลับ PIRIvoice</div>
            </div>
            <i class="bi bi-chevron-right shrink-0 text-sm text-ink-3" aria-hidden="true" />
          </button>

          <button
            type="button"
            class="flex min-h-[48px] w-full items-center gap-3 px-3 py-2.5 text-left text-danger transition-colors hover:bg-danger-soft"
            @click="runAction('logout')"
          >
            <i class="bi bi-box-arrow-right shrink-0 text-lg" aria-hidden="true" />
            <div class="min-w-0 flex-1">
              <div class="text-sm font-semibold leading-snug">ออกจากระบบ</div>
            </div>
            <i class="bi bi-chevron-right shrink-0 text-sm" aria-hidden="true" />
          </button>
        </div>
      </section>
    </div>
  </AppSheet>
</template>
