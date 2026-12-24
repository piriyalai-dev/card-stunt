import { accessToken } from '@/services/token'
import { reportPageVisit } from '@/services/opsActivity'
import { createRouter, createWebHistory } from 'vue-router'
import { useAuthStore } from '@/stores/auth'
import { PIRIVOICE_WEB_ORIGIN } from '@/constants/pirivoice'
import { shouldBounceTopLevel, bounceUrl } from '@/lib/hostGuard'
import { isEmbedded, sendToParent, notifyReady, notifyRoute } from '@/services/hostBridge'
import { getAppChoice } from '@/lib/appChoice'
import {
  clearSavedRoute,
  getSavedRoute,
  markRestoredBoot,
  resolveBootRoute,
  saveRoute,
} from '@/lib/routeMemory'
import { standRoutes } from '@/router/stand'
import { eventRouteMeta } from '@/constants/nav'
import DashboardLayout from '@/layouts/DashboardLayout.vue'
import EventWorkspaceLayout from '@/layouts/EventWorkspaceLayout.vue'
import StudioFullscreenLayout from '@/layouts/StudioFullscreenLayout.vue'
import { getStunt } from '@/services/stunts'

function getHomeRoute(): { name: string } {
  // ให้ /app-entry เป็นผู้ตัดสิน (จำ choice / ครั้งแรก → launcher)
  return { name: 'app-entry' }
}

const router = createRouter({
  history: createWebHistory(import.meta.env.BASE_URL),
  routes: [
    {
      // 🔗 SSO callback — PIRIvoice redirect มาที่นี่พร้อม ticket (Zero-Click)
      path: '/auth/sso-callback',
      name: 'sso-callback',
      component: () => import('@/views/auth/SsoCallback.vue'),
      meta: { requiresAuth: false },
    },
    {
      path: '/admin',
      component: DashboardLayout,
      meta: { requiresAuth: true },
      redirect: { name: 'admin-home' },
      children: [
        {
          path: 'home',
          name: 'admin-home',
          component: () => import('@/views/admin/AdminHome.vue'),
          meta: { requiresAuth: true },
        },
        {
          path: 'stunts/upload/:eventId',
          name: 'stunt-upload',
          redirect: (to) => ({ name: 'event-stunt-upload', params: to.params, query: to.query, hash: to.hash }),
        },
        {
          // 🔀 Legacy redirect → Event Workspace (ที่นั่ง & รายชื่อ · แท็บจัดที่นั่ง)
          path: 'staff-seats',
          name: 'staff-seats',
          component: () => import('@/views/admin/LegacyRouteRedirect.vue'),
          meta: { requiresAuth: true, requiresPermission: 'VIEW_ROSTERS', redirectTarget: 'roster-seats' },
        },
        {
          // 🔀 Legacy redirect → Event Workspace (ที่นั่ง & รายชื่อ · แท็บตำแหน่ง/ฝ่ายรายห้อง)
          path: 'students',
          name: 'admin-students',
          component: () => import('@/views/admin/LegacyRouteRedirect.vue'),
          meta: { requiresAuth: true, requiresPermission: 'VIEW_ROSTERS', redirectTarget: 'roster-rooms' },
        },
        {
          // 🔀 Legacy redirect → Event Workspace (ส่งออกไฟล์) — ต้องอยู่ก่อน 'positions'
          path: 'positions/export',
          name: 'admin-positions-export',
          component: () => import('@/views/admin/LegacyRouteRedirect.vue'),
          meta: { requiresAuth: true, requiresPermission: 'EXPORT', redirectTarget: 'exports' },
        },
        {
          // 📍 จัดการตำแหน่ง/ฝ่าย + สมาชิกรายงาน
          path: 'positions',
          name: 'admin-positions',
          component: () => import('@/views/admin/PositionManager.vue'),
          meta: { requiresAuth: true, requiresPermission: 'VIEW_ROSTERS' },
        },
        {
          // 👕 ชุดไซส์เสื้อ (หลายชุดตามร้าน)
          path: 'shirt-sizes',
          name: 'admin-shirt-sizes',
          component: () => import('@/views/admin/ShirtSizeManager.vue'),
          meta: { requiresAuth: true, requiresPermission: 'VIEW_ROSTERS' },
        },
        {
          // 📝 ลงชื่อที่นั่ง — หน้าเต็ม (แทน popup)
          path: 'staff-seats/assign/:eventId/:standId/:rowIndex/:colIndex',
          name: 'staff-seat-assign',
          redirect: (to) => ({ name: 'event-roster-assign', params: to.params, query: to.query, hash: to.hash }),
        },
        {
          path: 'users',
          name: 'admin-users',
          component: () => import('@/views/admin/UserManagement.vue'),
          meta: { requiresAuth: true, requiresPermission: 'MANAGE_USERS' },
        },
        {
          // ➕ เพิ่มผู้ใช้จาก PIRIvoice — หน้าเต็ม (ไม่ใช่ modal) ค้นหาชัด ไม่โดนกรอบบีบ
          path: 'users/new',
          name: 'admin-users-new',
          component: () => import('@/views/admin/UserCreateView.vue'),
          meta: { requiresAuth: true, requiresPermission: 'MANAGE_USERS' },
        },
        {
          path: 'audit',
          name: 'admin-audit',
          component: () => import('@/views/admin/AuditLogView.vue'),
          meta: { requiresAuth: true, requiresPermission: 'VIEW_AUDIT_LOG' },
        },
      ],
    },
    {
      // 🗂 งาน (event) — single-shell แยกจาก DashboardLayout (ไม่ซ้อนกัน) · หน้า Studio ยังเป็น sibling อิสระ
      path: '/admin/events/:eventId',
      component: EventWorkspaceLayout,
      meta: { requiresAuth: true },
      children: [
        {
          path: '',
          name: 'event-overview',
          component: () => import('@/views/admin/EventOverview.vue'),
          meta: eventRouteMeta('event-overview'),
        },
        {
          path: 'stands',
          name: 'event-stands',
          component: () => import('@/views/admin/StandConfigurator.vue'),
          meta: eventRouteMeta('event-stands'),
        },
        {
          path: 'palettes',
          name: 'event-palettes',
          component: () => import('@/views/admin/PaletteManager.vue'),
          meta: eventRouteMeta('event-palettes'),
        },
        {
          path: 'stunts',
          name: 'event-stunts',
          component: () => import('@/views/admin/StuntManager.vue'),
          meta: eventRouteMeta('event-stunts'),
        },
        {
          path: 'stunts/upload',
          name: 'event-stunt-upload',
          component: () => import('@/views/admin/StuntUploadWizard.vue'),
          meta: { requiresAuth: true, requiresPermission: 'MANAGE_STUNTS' },
        },
        {
          path: 'stunts/:stuntId/convert',
          name: 'event-stunt-convert',
          component: () => import('@/views/admin/ImageConverter.vue'),
          meta: { requiresAuth: true, requiresPermission: 'MANAGE_STUNTS' },
        },
        {
          path: 'more',
          name: 'event-more',
          component: () => import('@/views/admin/EventMoreView.vue'),
          meta: { requiresAuth: true },
        },
        {
          // เครื่องมือจัดการที่นั่ง/ตำแหน่ง/ไซส์แบบเดิม (ยังใช้ต่อได้)
          path: 'roster',
          name: 'event-roster-legacy',
          component: () => import('@/views/admin/EventRosterHub.vue'),
          meta: eventRouteMeta('event-roster'),
        },
        {
          path: 'people',
          name: 'event-roster',
          component: () => import('@/views/admin/PixelRosterView.vue'),
          meta: eventRouteMeta('event-roster'),
        },
        {
          path: 'checkin',
          name: 'event-checkin',
          component: () => import('@/views/admin/PixelCheckinListView.vue'),
          meta: eventRouteMeta('event-checkin'),
        },
        {
          path: 'checkin/:roundId(\\d+)',
          name: 'event-checkin-round',
          component: () => import('@/views/admin/PixelCheckinView.vue'),
          meta: eventRouteMeta('event-checkin'),
        },
        {
          path: 'roster/assign/:standId/:rowIndex/:colIndex',
          name: 'event-roster-assign',
          component: () => import('@/views/staff/SeatAssignPage.vue'),
          meta: { requiresAuth: true, requiresPermission: 'MANAGE_ROSTERS' },
        },
        {
          path: 'live',
          name: 'event-live',
          component: () => import('@/views/admin/LiveControl.vue'),
          meta: eventRouteMeta('event-live'),
        },
        {
          // Legacy Help Desk URL — merged into the single งานช่วยเหลือ workspace.
          path: 'field-issues',
          name: 'event-field-issues',
          redirect: (to) => ({
            name: 'event-field',
            params: to.params,
            query: to.query,
            hash: to.hash,
          }),
          meta: { requiresAuth: true },
        },
        {
          path: 'field',
          name: 'event-field',
          component: () => import('@/views/staff/FieldDeskView.vue'),
          meta: eventRouteMeta('event-field'),
        },
        {
          path: 'readiness',
          name: 'event-readiness',
          component: () => import('@/views/admin/StudentReadiness.vue'),
          meta: eventRouteMeta('event-readiness'),
        },
        {
          path: 'attendance',
          name: 'event-attendance',
          component: () => import('@/views/admin/AttendanceView.vue'),
          meta: eventRouteMeta('event-attendance'),
        },
        {
          path: 'attendance/:roundId',
          name: 'event-attendance-round',
          component: () => import('@/views/admin/AttendanceRoundView.vue'),
          meta: {
            requiresAuth: true,
            requiresPermissionAny: ['CONTROL_LIVE', 'VIEW_ROSTERS'],
          },
        },
        {
          path: 'seat-viewer',
          name: 'event-seat-viewer',
          component: () => import('@/views/admin/AdminSeatViewer.vue'),
          meta: eventRouteMeta('event-seat-viewer'),
        },
        {
          path: 'exports',
          name: 'event-exports',
          component: () => import('@/views/admin/ExportCenter.vue'),
          meta: eventRouteMeta('event-exports'),
        },
        {
          path: 'settings',
          name: 'event-settings',
          component: () => import('@/views/admin/EventSettingsView.vue'),
          meta: eventRouteMeta('event-settings'),
        },
      ],
    },
    {
      // 🏟️ พรีวิว 3D ของงาน — เต็มหน้าจอ (ไม่อยู่ใน max-w-5xl shell)
      path: '/admin/events/:eventId/stadium',
      component: StudioFullscreenLayout,
      meta: eventRouteMeta('event-stadium'),
      children: [
        {
          path: '',
          name: 'event-stadium',
          component: () => import('@/views/admin/StadiumPreview.vue'),
          meta: eventRouteMeta('event-stadium'),
        },
      ],
    },
    {
      // 🎨 เครื่องมือวาด — เต็มหน้าจอ (ไม่อยู่ใน max-w-5xl shell)
      path: '/admin/stunts/:stuntId',
      component: StudioFullscreenLayout,
      meta: { requiresAuth: true, requiresPermission: 'MANAGE_STUNTS' },
      children: [
        {
          path: 'studio',
          name: 'stunt-studio',
          component: () => import('@/views/admin/PixelStudio.vue'),
          meta: { requiresAuth: true, requiresPermission: 'MANAGE_STUNTS' },
        },
        {
          path: 'convert',
          name: 'stunt-convert',
          component: () => import('@/views/admin/ImageConverter.vue'),
          meta: { requiresAuth: true, requiresPermission: 'MANAGE_STUNTS' },
          async beforeEnter(to) {
            const stuntId = Number(to.params.stuntId)
            if (!Number.isSafeInteger(stuntId) || stuntId <= 0) return true
            try {
              const scene = await getStunt(stuntId, true)
              return {
                name: 'event-stunt-convert', params: { eventId: scene.event_id, stuntId },
                query: to.query, hash: to.hash, replace: true,
              }
            } catch {
              return true
            }
          },
        },
      ],
    },
    // 🎭 ระบบแสตนเชียร์ — namespace /stand/** แยกจาก Pixel โดยสิ้นเชิง
    ...standRoutes,
    {
      // 🚪 ทางเข้า — เข้าฝั่งที่จำไว้ หรือ launcher ครั้งแรก
      path: '/',
      name: 'app-entry',
      component: () => import('@/views/AppEntry.vue'),
      meta: { requiresAuth: true },
    },
    {
      // 🧭 App picker (Pixel / Stand) — เปิดได้ตลอดจากเมนู
      path: '/launcher',
      name: 'launcher',
      component: () => import('@/views/launcher/AppLauncher.vue'),
      meta: { requiresAuth: true },
    },
    {
      // โหมดนักเรียน — slug เป็น optional เพื่อให้เปิด `/e` แล้วกลับไปงานล่าสุดจาก localStorage
      path: '/e/:slug?',
      name: 'viewer',
      component: () => import('@/views/viewer/StudentViewer.vue'),
      meta: { requiresAuth: false },
    },
    {
      path: '/:pathMatch(.*)*',
      name: 'not-found',
      redirect: () => getHomeRoute(),
    },
  ],
})

let bootRestoreChecked = false

router.beforeEach(async (to, from) => {
  // 🚫 Top-Level Bounce — เปิดโดเมน Pixel ตรง ๆ (ไม่อยู่ใน iframe) → ตีกลับไป PIRIvoice SSO เสมอ
  if (shouldBounceTopLevel()) {
    window.location.replace(bounceUrl(to.fullPath, PIRIVOICE_WEB_ORIGIN))
    return false
  }

  const authStore = useAuthStore()

  // 📱 viewer (student) — ต้องล็อกอินผ่าน SSO (PIRIvoice) ไม่ใช่ local login
  if (to.name === 'viewer' && !authStore.isAuthenticated) {
    try {
      await authStore.bootstrap()
    } catch (e) {
      // network error (refresh ไม่ถึง server เช่น ออฟไลน์กลางสนาม) → ไม่ redirect SSO
      // ปล่อยให้ StudentViewer fallback ไป cache (localStorage) แทน
      if ((e as { status?: number }).status === undefined) {
        return true
      }
    }
    if (!authStore.isAuthenticated) {
      // ถ้าอยู่ใน iframe → บอก parent (PIRIvoice) ให้ re-auth ที่ top แทน (กัน iframe inception)
      if (sendToParent({ type: 'PIXEL_REAUTH', next: to.fullPath })) return false
      window.location.replace(
        `${PIRIVOICE_WEB_ORIGIN}/app/sso/pixel?next=${encodeURIComponent(to.fullPath)}`,
      )
      return false
    }
  }

  if (to.meta.requiresAuth && !authStore.isAuthenticated) {
    // เปิดหน้าแรกไม่มี access token ใน memory → ลอง silent refresh (refresh cookie httpOnly)
    try {
      await authStore.bootstrap()
    } catch {
      /* ignore — refresh fail → re-auth */
    }
    if (!authStore.isAuthenticated) {
      if (sendToParent({ type: 'PIXEL_REAUTH', next: to.fullPath })) return false
      window.location.replace(
        `${PIRIVOICE_WEB_ORIGIN}/app/sso/pixel?next=${encodeURIComponent(to.fullPath)}`,
      )
      return false
    }
  }

  if (authStore.isAuthenticated && !authStore.user) {
    try {
      await authStore.loadMe()
    } catch {
      /* ignore — user null → ตกไป route พื้นฐาน */
    }
  }

  // 🏠 Smart Landing — student ไม่เข้าฝั่ง admin → ไป viewer (โพยตัวเอง) เสมอ
  // route ที่ meta.standViewer === true (/stand/e/:slug) อนุญาตให้นักเรียนเข้าถึงได้ตรง
  const isViewerRoute = to.name === 'viewer' || to.meta.standViewer === true
  if (authStore.isAuthenticated && authStore.role === 'student' && !isViewerRoute) {
    return { name: 'viewer' }
  }

  // 🧭 ครั้งแรกที่ยังไม่เคยเลือกแอป — หน้า home ของ Pixel/Stand ให้ไปหน้าเลือกก่อน
  if (
    authStore.isAuthenticated &&
    authStore.role !== 'student' &&
    (to.name === 'admin-home' || to.name === 'stand-home') &&
    getAppChoice(authStore.user?.id) === null
  ) {
    return { name: 'launcher' }
  }

  // 🔁 กู้คืนหน้าล่าสุดเมื่อ iframe ถูก F5 (เฉพาะตอนบูตรอบแรกและไม่ใช่หน้าสาธารณะ)
  if (!bootRestoreChecked && !from.name && authStore.isAuthenticated && authStore.role !== 'student') {
    bootRestoreChecked = true
    const restored = resolveBootRoute({
      embedded: isEmbedded(),
      toName: to.name,
      fromName: from.name,
      role: authStore.role,
      choice: getAppChoice(authStore.user?.id),
      savedPath: getSavedRoute(),
    })
    if (restored && restored !== to.fullPath) {
      markRestoredBoot(true)
      return restored
    }
  } else {
    bootRestoreChecked = true
  }

  const needPermission = to.meta.requiresPermission as string | undefined
  const needAny = to.meta.requiresPermissionAny as string[] | undefined
  const missingPermission =
    !!needPermission && authStore.isAuthenticated && !authStore.hasPermission(needPermission)
  const missingAny =
    !!needAny?.length
    && authStore.isAuthenticated
    && !needAny.some((permission) => authStore.hasPermission(permission))
  if (missingPermission || missingAny) {
    clearSavedRoute()
    if (to.path.startsWith('/admin/')) return { name: 'admin-home' }
    return getHomeRoute()
  }

  return true
})

// 📡 บอก PIRIvoice ว่า Pixel พร้อมแล้ว 1 ครั้ง + sync route ปัจจุบัน
let readySent = false
router.afterEach((to) => {
  const auth = useAuthStore()
  if (!auth.isAuthenticated) return
  if (to.name !== 'sso-callback' && to.name !== 'viewer' && to.meta.standViewer !== true) {
    saveRoute(to.fullPath)
  }
  notifyRoute(to.fullPath)
  if (!readySent) {
    readySent = true
    notifyReady()
  }
})

router.afterEach((to, from, failure) => {
  if (!failure && typeof to.name === 'string' && (!from.name || to.path !== from.path)) {
    reportPageVisit(to.name, accessToken.value)
  }
})

export default router
