import { createRouter, createWebHistory } from 'vue-router'
import { useAuthStore } from '@/stores/auth'
import { PIRIVOICE_WEB_ORIGIN } from '@/constants/pirivoice'
import { shouldBounceTopLevel, bounceUrl } from '@/lib/hostGuard'
import { sendToParent, notifyReady } from '@/services/hostBridge'
import { getAppChoice } from '@/lib/appChoice'
import { standRoutes } from '@/router/stand'
import DashboardLayout from '@/layouts/DashboardLayout.vue'
import EventWorkspaceLayout from '@/layouts/EventWorkspaceLayout.vue'
import StudioFullscreenLayout from '@/layouts/StudioFullscreenLayout.vue'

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
          component: () => import('@/views/admin/StuntUploadWizard.vue'),
          meta: { requiresAuth: true, requiresPermission: 'MANAGE_STUNTS' },
        },
        {
          // 👥 จัดการที่นั่งแสตนรายแถว (admin + staff)
          path: 'staff-seats',
          name: 'staff-seats',
          component: () => import('@/views/staff/StaffSeatManager.vue'),
          meta: { requiresAuth: true, requiresPermission: 'VIEW_ROSTERS' },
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
          meta: { requiresAuth: true },
        },
        {
          path: 'stands',
          name: 'event-stands',
          component: () => import('@/views/admin/StandConfigurator.vue'),
          meta: { requiresAuth: true, requiresPermission: 'MANAGE_STANDS' },
        },
        {
          path: 'palettes',
          name: 'event-palettes',
          component: () => import('@/views/admin/PaletteManager.vue'),
          meta: { requiresAuth: true, requiresPermission: 'MANAGE_PALETTES' },
        },
        {
          path: 'stunts',
          name: 'event-stunts',
          component: () => import('@/views/admin/StuntManager.vue'),
          meta: { requiresAuth: true, requiresPermission: 'MANAGE_STUNTS' },
        },
        {
          // 🎵 ใบเพลง (sections) — เฉพาะงานโหมดแสตนเชียร์
          path: 'sections',
          name: 'event-sections',
          component: () => import('@/views/admin/SectionManager.vue'),
          meta: { requiresAuth: true, requiresPermission: 'MANAGE_SECTIONS' },
        },
        {
          // 🧤 คลังอุปกรณ์ (props) — เฉพาะงานโหมดแสตนเชียร์
          path: 'props',
          name: 'event-props',
          component: () => import('@/views/admin/PropManager.vue'),
          meta: { requiresAuth: true, requiresPermission: 'MANAGE_PROPS' },
        },
        {
          // 🤸 คลังท่าทาง (actions) — เฉพาะงานโหมดแสตนเชียร์
          path: 'actions',
          name: 'event-actions',
          component: () => import('@/views/admin/ActionManager.vue'),
          meta: { requiresAuth: true, requiresPermission: 'MANAGE_ACTIONS' },
        },
        {
          // 📊 วิเคราะห์ & โลจิสติกส์ — cheering
          path: 'analytics',
          name: 'event-analytics',
          component: () => import('@/views/admin/EventAnalyticsView.vue'),
          meta: { requiresAuth: true, requiresPermission: 'VIEW_STUNTS' },
        },
        {
          // 🎤 คนคุมหน้าแสตน (Conductor) — cheering
          path: 'conductor',
          name: 'event-conductor',
          component: () => import('@/views/staff/ConductorView.vue'),
          meta: { requiresAuth: true, requiresPermission: 'CONTROL_LIVE' },
        },
        {
          path: 'live',
          name: 'event-live',
          component: () => import('@/views/admin/LiveControl.vue'),
          meta: { requiresAuth: true, requiresPermission: 'CONTROL_LIVE' },
        },
        {
          path: 'exports',
          name: 'event-exports',
          component: () => import('@/views/admin/ExportCenter.vue'),
          meta: { requiresAuth: true, requiresPermission: 'EXPORT' },
        },
        {
          path: 'settings',
          name: 'event-settings',
          component: () => import('@/views/admin/EventSettingsView.vue'),
          meta: { requiresAuth: true, requiresPermission: 'MANAGE_EVENTS' },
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
        },
      ],
    },
    {
      // 🎬 cheering timeline studio — เต็มหน้าจอ
      path: '/admin/sections/:sectionId',
      component: StudioFullscreenLayout,
      meta: { requiresAuth: true, requiresPermission: 'MANAGE_SECTIONS' },
      children: [
        {
          path: 'studio',
          name: 'section-studio',
          component: () => import('@/views/admin/TimelineStudio.vue'),
          meta: { requiresAuth: true, requiresPermission: 'MANAGE_SECTIONS' },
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
      // แกลเลอรีหลังจบงาน (Phase 5.3) — เปิดเมื่อผู้ดูแลตั้ง showcase_enabled
      path: '/showcase/:slug',
      name: 'showcase',
      component: () => import('@/views/viewer/ShowcaseView.vue'),
      meta: { requiresAuth: false },
    },
    {
      path: '/:pathMatch(.*)*',
      name: 'not-found',
      redirect: () => getHomeRoute(),
    },
  ],
})

router.beforeEach(async (to) => {
  // 🚫 Top-Level Bounce — เปิดโดเมน Pixel ตรง ๆ (ไม่อยู่ใน iframe) → ตีกลับไป PIRIvoice SSO เสมอ
  if (shouldBounceTopLevel()) {
    window.location.replace(bounceUrl(to.fullPath, PIRIVOICE_WEB_ORIGIN))
    return false
  }

  const authStore = useAuthStore()

  // 📱 viewer (student) — ต้องล็อกอินผ่าน SSO (PIRIvoice) ไม่ใช่ local login
  if ((to.name === 'viewer' || to.name === 'showcase') && !authStore.isAuthenticated) {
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
  // (Phase 5: route ที่ meta.standViewer จะผ่านได้เมื่อ stand viewer พร้อม)
  const isViewerRoute =
    to.name === 'viewer' || to.name === 'showcase' || to.meta.standViewer === true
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

  const needPermission = to.meta.requiresPermission as string | undefined
  if (needPermission && authStore.isAuthenticated && !authStore.hasPermission(needPermission)) {
    return getHomeRoute()
  }

  return true
})

// 📡 บอก PIRIvoice ว่า Pixel พร้อมแล้ว 1 ครั้ง หลัง navigation แรกสำเร็จ (SSO callback หรือ refresh cookie)
let readySent = false
router.afterEach(() => {
  if (readySent) return
  if (useAuthStore().isAuthenticated) {
    readySent = true
    notifyReady()
  }
})

export default router
