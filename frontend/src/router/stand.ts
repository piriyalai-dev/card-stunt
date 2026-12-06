import type { RouteRecordRaw } from 'vue-router'

/**
 * เส้นทางของระบบแสตนเชียร์ (ADR-001, ADR-012)
 * namespace `/stand/**` แยกจาก Pixel (`/admin/**`) โดยสิ้นเชิง
 */
export const standRoutes: RouteRecordRaw[] = [
  {
    path: '/stand/e/:slug',
    name: 'stand-review',
    component: () => import('@/views/stand/SeatReview.vue'),
    meta: { requiresAuth: true, standViewer: true },
  },
  {
    path: '/stand/:projectId/studio/:songId',
    name: 'stand-studio',
    component: () => import('@/views/stand/StandStudioView.vue'),
    meta: { requiresAuth: true, stand: true },
  },
  {
    path: '/stand/:projectId/live',
    name: 'stand-live',
    component: () => import('@/views/stand/LiveConductorView.vue'),
    meta: { requiresAuth: true, stand: true },
  },
  {
    path: '/stand',
    component: () => import('@/layouts/stand/StandShell.vue'),
    meta: { requiresAuth: true, stand: true },
    children: [
      {
        path: '',
        name: 'stand-home',
        component: () => import('@/views/stand/ProjectHome.vue'),
        meta: { requiresAuth: true, stand: true },
      },
      {
        path: ':projectId',
        redirect: (to) => ({
          name: 'stand-stand',
          params: { projectId: to.params.projectId },
        }),
      },
      {
        path: ':projectId/stand',
        name: 'stand-stand',
        component: () => import('@/views/stand/StandView.vue'),
        meta: { requiresAuth: true, stand: true },
      },
      {
        path: ':projectId/songs',
        name: 'stand-songs',
        component: () => import('@/views/stand/SongbookView.vue'),
        meta: { requiresAuth: true, stand: true },
      },
      {
        path: ':projectId/gallery',
        name: 'stand-gallery',
        component: () => import('@/views/stand/GalleryView.vue'),
        meta: { requiresAuth: true, stand: true },
      },
      {
        path: ':projectId/analytics',
        name: 'stand-analytics',
        component: () => import('@/views/stand/AnalyticsView.vue'),
        meta: { requiresAuth: true, stand: true },
      },
      {
        path: ':projectId/badges',
        name: 'stand-badges',
        component: () => import('@/views/stand/BadgesView.vue'),
        meta: { requiresAuth: true, stand: true },
      },
      {
        path: ':projectId/settings',
        name: 'stand-settings',
        component: () => import('@/views/stand/SettingsView.vue'),
        meta: { requiresAuth: true, stand: true },
      },
    ],
  },
]
