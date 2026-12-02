import type { RouteLocationRaw } from 'vue-router'

export interface AppRouteMeta {
  requiresAuth?: boolean
  requiresPermission?: string
  headerBack?: RouteLocationRaw | false
  headerTitle?: string
  /** route ของระบบแสตน (namespace /stand/**) */
  stand?: boolean
  /** route viewer ของ stand — student ผ่านได้ (Phase 5) */
  standViewer?: boolean
}

declare module 'vue-router' {
  // eslint-disable-next-line @typescript-eslint/no-empty-object-type
  interface RouteMeta extends AppRouteMeta {}
}
