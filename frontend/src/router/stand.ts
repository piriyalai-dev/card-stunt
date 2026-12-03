import type { RouteRecordRaw } from 'vue-router'

/**
 * 🎭 Route tree ของระบบแสตน — merge เข้า router/index.ts
 * namespace `/stand/**` แยกจาก Pixel (`/admin/**`) โดยสิ้นเชิง
 */
export const standRoutes: RouteRecordRaw[] = [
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

// future (Phase 2+): stand-studio (/stand/studio/:songId), stand-live, stand-cinema,
// stand-viewer (/stand/e/:slug), stand-showcase (/stand/showcase/:slug)
