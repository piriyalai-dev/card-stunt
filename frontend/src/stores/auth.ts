import { defineStore } from 'pinia'
import { ref, computed } from 'vue'
import * as authService from '@/services/auth'
import { accessToken } from '@/services/token'
import { clearQueryCache } from '@/services/queryCache'
import { PIRIVOICE_WEB_ORIGIN } from '@/constants/pirivoice'
import { sendToParent } from '@/services/hostBridge'
import { clearSavedRoute } from '@/lib/routeMemory'
import type { AuthUser } from '@/types/auth'

export const useAuthStore = defineStore('auth', () => {
  const user = ref<AuthUser | null>(null)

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
      // ล้าง localStorage cache ของ viewer (pixelstand:v2:*) + draft
      if (typeof localStorage !== 'undefined') {
        Object.keys(localStorage)
          .filter((k) => k.startsWith('pixelstand:v2:'))
          .forEach((k) => localStorage.removeItem(k))
      }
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
    hasPermission,
    logout,
  }
})
