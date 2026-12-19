import fs from 'node:fs'
import path from 'node:path'
import { createApp, nextTick } from 'vue'
import { createPinia, setActivePinia } from 'pinia'
import { afterEach, beforeEach, describe, expect, it } from 'vitest'
import { createMemoryHistory, createRouter } from 'vue-router'
import EventBottomNav from '@/components/EventBottomNav.vue'
import EventMoreSheet from '@/components/EventMoreSheet.vue'
import {
  EVENT_NAV_ITEMS,
  eventRouteMeta,
  filterGlobalNavGroups,
  getEventBottomNavItems,
  getEventMoreSections,
  getEventSidebarGroups,
  isEventMoreRoute,
  resolveEventWorkspaceParent,
} from '@/constants/nav'
import { useAuthStore } from '@/stores/auth'

const ROLE_PERMISSIONS: Record<'admin' | 'designer' | 'staff' | 'student', Set<string>> = {
  admin: new Set([
    'MANAGE_USERS', 'MANAGE_EVENTS', 'MANAGE_STANDS', 'MANAGE_PALETTES',
    'MANAGE_STUNTS', 'MANAGE_REVISIONS', 'PUBLISH_STUNTS', 'CONTROL_LIVE',
    'MANAGE_ROSTERS', 'EXPORT', 'VIEW_AUDIT_LOG', 'VIEW_EVENTS', 'VIEW_STUNTS', 'VIEW_ROSTERS',
  ]),
  designer: new Set([
    'VIEW_EVENTS', 'VIEW_STUNTS', 'VIEW_ROSTERS',
    'MANAGE_STANDS', 'MANAGE_PALETTES', 'MANAGE_STUNTS', 'MANAGE_REVISIONS', 'PUBLISH_STUNTS',
    'MANAGE_ROSTERS', 'CONTROL_LIVE', 'EXPORT',
  ]),
  staff: new Set([
    'VIEW_EVENTS', 'VIEW_STUNTS', 'VIEW_ROSTERS',
    'MANAGE_ROSTERS', 'CONTROL_LIVE', 'EXPORT',
  ]),
  student: new Set(),
}

function checkerFor(role: keyof typeof ROLE_PERMISSIONS) {
  const perms = ROLE_PERMISSIONS[role]
  return (permission: string) => perms.has(permission)
}

function buildTestRouter() {
  const stub = { template: '<div />' }
  return createRouter({
    history: createMemoryHistory(),
    routes: [
      { path: '/admin/home', name: 'admin-home', component: stub },
      ...EVENT_NAV_ITEMS.map((item) => ({
        path: `/admin/events/:eventId/${item.name}`,
        name: item.name,
        component: stub,
        meta: eventRouteMeta(item.name),
      })),
      { path: '/admin/events/:eventId/roster/assign', name: 'event-roster-assign', component: stub },
      { path: '/admin/events/:eventId/attendance/:roundId', name: 'event-attendance-round', component: stub },
    ],
  })
}

describe('Single-source navigation & RBAC parity', () => {
  const mountedApps: Array<() => void> = []

  beforeEach(() => {
    setActivePinia(createPinia())
  })

  afterEach(() => {
    while (mountedApps.length) {
      mountedApps.pop()?.()
    }
    document.body.innerHTML = ''
  })

  it('ทุก route ใน EVENT_NAV_ITEMS ผูก eventRouteMeta อยู่ใน router/index.ts', () => {
    const routerSource = fs.readFileSync(
      path.resolve(process.cwd(), 'src/router/index.ts'),
      'utf8',
    )
    for (const item of EVENT_NAV_ITEMS) {
      expect(routerSource).toContain(`eventRouteMeta('${item.name}')`)
      const meta = eventRouteMeta(item.name)
      expect(meta.requiresAuth).toBe(true)
      expect(meta.requiresPermission ?? null).toBe(item.permission)
      expect(meta.requiresPermissionAny).toEqual(item.permissionAny)
    }
  })

  it('admin เห็นครบทั้ง sidebar, bottom nav 4+เพิ่มเติม และกลุ่มเพิ่มเติม', () => {
    const check = checkerFor('admin')
    const sidebar = getEventSidebarGroups(check).flatMap((g) => g.items.map((i) => i.name))
    const bottom = getEventBottomNavItems(check)
    const more = getEventMoreSections(check).flatMap((s) => s.items.map((i) => i.name))

    expect(bottom.map((i) => i.name)).toEqual([
      'event-overview',
      'event-stunts',
      'event-roster',
      'event-live',
    ])
    expect(bottom.find((i) => i.name === 'event-roster')?.accessibleLabel).toBe('คนและที่นั่ง')
    expect(new Set([...bottom.map((i) => i.name), ...more])).toEqual(new Set(sidebar))
  })

  it('staff เห็นสิทธิ์ตรงกันระหว่าง desktop sidebar, bottom nav และเพิ่มเติม', () => {
    const check = checkerFor('staff')
    const sidebarNames = getEventSidebarGroups(check).flatMap((g) => g.items.map((i) => i.name))
    const bottom = getEventBottomNavItems(check, 'staff')
    const bottomNames = bottom.map((i) => i.name)
    const moreNames = getEventMoreSections(check).flatMap((s) => s.items.map((i) => i.name))

    expect(bottomNames).toEqual(['event-overview', 'event-field', 'event-roster', 'event-live'])
    expect(bottom.find((i) => i.name === 'event-field')?.mobileLabel).toBe('ขอความช่วยเหลือ')
    expect(moreNames).toEqual([
      'event-exports',
      'event-seat-viewer',
      'event-stadium',
      'event-readiness',
      'event-attendance',
      'event-field',
    ])
    expect(new Set([...bottomNames, ...moreNames])).toEqual(new Set(sidebarNames))
    expect(EVENT_NAV_ITEMS.filter((item) => item.name.includes('field'))).toHaveLength(1)
    expect(sidebarNames).not.toContain('event-stands')
    expect(sidebarNames).not.toContain('event-palettes')
    expect(sidebarNames).not.toContain('event-settings')
  })

  it('student ไม่เห็นรายการเมนูระบบใน global nav และไม่เห็นเครื่องมือจัดการใน event nav', () => {
    const check = checkerFor('student')
    const globalKeys = filterGlobalNavGroups(check).flatMap((g) => g.items.map((i) => i.key))
    expect(globalKeys).toEqual(['home'])

    const sidebarNames = getEventSidebarGroups(check).flatMap((g) => g.items.map((i) => i.name))
    expect(sidebarNames).toEqual(['event-overview'])
  })

  it('resolveEventWorkspaceParent และ isEventMoreRoute จับคู่ route ลูกถูกต้อง', () => {
    expect(resolveEventWorkspaceParent('event-stunt-upload')).toBe('event-stunts')
    expect(resolveEventWorkspaceParent('event-stunt-convert')).toBe('event-stunts')
    expect(resolveEventWorkspaceParent('event-roster-assign')).toBe('event-roster')
    expect(resolveEventWorkspaceParent('event-attendance-round')).toBe('event-attendance')

    expect(isEventMoreRoute('event-seat-viewer')).toBe(true)
    expect(isEventMoreRoute('event-attendance-round')).toBe(true)
    expect(isEventMoreRoute('event-exports')).toBe(true)
    expect(isEventMoreRoute('event-roster-assign')).toBe(false)
    expect(isEventMoreRoute('event-overview')).toBe(false)
  })

  it('EventBottomNav แสดง 5 ช่อง, ตั้ง aria-label คนและที่นั่ง และไฮไลต์ route ลูกถูกต้อง', async () => {
    const auth = useAuthStore()
    auth.user = {
      id: 1,
      username: 'admin1',
      display_name: 'ผู้ดูแล',
      role: 'admin',
      is_admin: true,
      must_change_password: false,
      permissions: [...ROLE_PERMISSIONS.admin],
    }

    const router = buildTestRouter()
    await router.push({ name: 'event-roster-assign', params: { eventId: '1' } })
    await router.isReady()

    const host = document.createElement('div')
    document.body.appendChild(host)
    const app = createApp(EventBottomNav, { eventId: 1 })
    app.use(router)
    app.mount(host)
    mountedApps.push(() => app.unmount())
    await nextTick()

    const links = Array.from(host.querySelectorAll('a'))
    expect(links.map((a) => a.textContent?.trim())).toEqual(['ภาพรวม', 'ฉาก', 'คนและที่นั่ง', 'คิวสด'])
    const rosterLink = links.find((a) => a.textContent?.trim() === 'คนและที่นั่ง')
    expect(rosterLink?.getAttribute('aria-label')).toBe('คนและที่นั่ง')
    expect(rosterLink?.getAttribute('aria-current')).toBe('page')

    const moreBtn = host.querySelector('button')
    expect(moreBtn?.textContent?.trim()).toBe('เพิ่มเติม')
    expect(moreBtn?.getAttribute('aria-current')).toBeNull()

    await router.push({ name: 'event-attendance-round', params: { eventId: '1', roundId: '9' } })
    await nextTick()
    expect(moreBtn?.getAttribute('aria-current')).toBe('page')
  })

  it('EventMoreSheet กรองเมนูตามสิทธิ์ staff และวาง ออกจากระบบ เป็นรายการสุดท้าย', async () => {
    const auth = useAuthStore()
    auth.user = {
      id: 2,
      username: 'staff1',
      display_name: 'สตาฟสนาม',
      role: 'staff',
      is_admin: false,
      must_change_password: false,
      permissions: [...ROLE_PERMISSIONS.staff],
    }

    const router = buildTestRouter()
    await router.push({ name: 'event-overview', params: { eventId: '1' } })
    await router.isReady()

    const host = document.createElement('div')
    document.body.appendChild(host)
    const app = createApp(EventMoreSheet, {
      modelValue: true,
      eventId: 1,
      eventName: 'กีฬาสี 69',
      publicPath: null,
      activeRouteName: 'event-overview',
    })
    app.use(router)
    app.mount(host)
    mountedApps.push(() => app.unmount())
    await nextTick()

    const dialog = document.body.querySelector('[role="dialog"]')
    expect(dialog).not.toBeNull()
    const text = dialog?.textContent ?? ''
    expect(text).toContain('ตรวจโพยรายที่นั่ง')
    expect(text).toContain('พิมพ์และส่งออก')
    expect(text).toContain('การเชื่อมต่อ')
    expect(text).toContain('สถิติการเข้าใช้งาน')
    expect(text).not.toContain('ตั้งค่าแสตน')
    expect(text).not.toContain('ชุดสี')
    expect(text).not.toContain('ตั้งค่างาน')

    const buttons = Array.from(dialog?.querySelectorAll('a, button') ?? [])
    expect(buttons[buttons.length - 1]?.textContent?.trim()).toBe('ออกจากระบบ')
  })
})
