import { defineStore } from 'pinia'
import { ref, computed } from 'vue'
import * as authService from '@/services/auth'
import { accessToken } from '@/services/token'
import { clearQueryCache } from '@/services/queryCache'
import { PIRIVOICE_WEB_ORIGIN } from '@/constants/pirivoice'
import { sendToParent } from '@/services/hostBridge'
import { clearSavedRoute } from '@/lib/routeMemory'
import { purgeAllStandClientCaches, syncActiveStandUser } from '@/services/stand/reviewCache'
import type { AuthUser } from '@/types/auth'

export const useAuthStore = defineStore('auth', () => {
  const user = ref<AuthUser | null>(null)
  let pendingRefresh: { token: string; result: Promise<string | null> } | null = null

  const isAuthenticated = computed(() => !!accessToken.value)

  const displayName = computed(() => user.value?.display_name || user.value?.username || '')
  const role = computed(() => user.value?.role ?? null)
  const isAdmin = computed(() => user.value?.is_admin ?? false)
  const permissions = computed(() => user.value?.permissions || [])

  function setToken(token: string | null) {
    accessToken.value = token
  }

  function setUser(u: AuthUser | null) {
    user.value = u
    syncActiveStandUser(u?.id ?? null)
  }

  // 🔗 SSO — แลก ticket (จาก PIRIvoice) เป็น session (Zero-Click)
  async function ssoLogin(ticket: string): Promise<AuthUser> {
    const res = await authService.ssoExchange(ticket)
    clearQueryCache()
    setToken(res.access_token)
    setUser(res.user)
    return res.user
  }

  // เปิดหน้าใหม่ (F5) — ไม่มี access token ใน memory → ขอใหม่จาก refresh cookie (httpOnly)
  async function bootstrap(): Promise<void> {
    if (accessToken.value) {
      if (!user.value) await loadMe()
      return
    }
    const res = await authService.refresh()
    setToken(res.access_token)
    setUser(res.user)
  }

  async function loadMe() {
    if (!accessToken.value) return null
    const me = await authService.fetchMe()
    setUser(me)
    return me
  }

  function refreshAccessToken(token: string): Promise<string | null> {
    if (accessToken.value !== token) return Promise.resolve(null)
    if (pendingRefresh?.token === token) return pendingRefresh.result
    const expectedUserId = user.value?.id
    const apiBase = (import.meta.env.VITE_API_BASE_URL || 'http://localhost:8000').replace(/\/+$/, '')
    const result = (async () => {
      try {
        const response = await fetch(`${apiBase}/api/v1/auth/refresh`, {
          method: 'POST',
          credentials: 'include',
        })
        if (!response.ok) return null
        const session = (await response.json()) as { access_token?: string; user?: AuthUser }
        if (!session.access_token || !session.user?.id || accessToken.value !== token || user.value?.id !== expectedUserId) {
          return null
        }
        const sameUser = expectedUserId === session.user.id
        if (!sameUser) clearQueryCache()
        setToken(session.access_token)
        setUser(session.user)
        return sameUser ? session.access_token : null
      } catch {
        return null
      }
    })()
    pendingRefresh = { token, result }
    void result.finally(() => {
      if (pendingRefresh?.result === result) pendingRefresh = null
    })
    return result
  }

  function hasPermission(perm: string): boolean {
    if (isAdmin.value) return true
    return permissions.value.includes(perm)
  }

  async function logout() {
    try {
      await authService.logout()
    } catch {
      /* ignore — ล้างฝั่ง client ต่อให้ล้ม */
    } finally {
      clearQueryCache()
      clearSavedRoute()
      // ล้าง localStorage cache ของ viewer (pixelstand:v2:*) + Stand caches (stand:review:*, stand:studio:draft:*)
      if (typeof localStorage !== 'undefined') {
        Object.keys(localStorage)
          .filter((k) => k.startsWith('pixelstand:v2:'))
          .forEach((k) => localStorage.removeItem(k))
      }
      purgeAllStandClientCaches()
      setToken(null)
      setUser(null)
    }

    // 🔒 บอก parent (PIRIvoice) ให้ล้าง session ฝั่ง IdP ด้วย (กันบัญชีเดิมล็อกอินกลับอัตโนมัติ)
    if (sendToParent({ type: 'PIXEL_LOGOUT' })) return
    window.location.replace(`${PIRIVOICE_WEB_ORIGIN}/app/sso/logout`)
  }

  return {
    accessToken,
    user,
    isAuthenticated,
    displayName,
    role,
    isAdmin,
    permissions,
    setToken,
    setUser,
    ssoLogin,
    bootstrap,
    loadMe,
    refreshAccessToken,
    hasPermission,
    logout,
  }
})
