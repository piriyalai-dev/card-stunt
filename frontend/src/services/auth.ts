import api from './api'
import type { AuthUser } from '@/types/auth'

export async function refresh(): Promise<{ access_token: string; user: AuthUser }> {
  // อาศัย httpOnly refresh cookie (withCredentials) — ไม่ต้องส่ง token
  return (await api.post('/api/v1/auth/refresh')) as { access_token: string; user: AuthUser }
}

export async function logout(): Promise<{ status: string }> {
  return (await api.post('/api/v1/auth/logout')) as { status: string }
}

export async function fetchMe(): Promise<AuthUser> {
  // ห้าม cache — เป็นตัวตนผู้ใช้; Pinia ถือ state ล่าสุดไว้อยู่แล้ว
  return (await api.get('/api/v1/auth/me', { noCache: true })) as AuthUser
}

export async function ssoExchange(ticket: string): Promise<{ access_token: string; user: AuthUser }> {
  // แลก ticket จาก PIRIvoice → access token + user (Zero-Click SSO)
  return (await api.post('/api/v1/auth/sso/exchange', { ticket })) as {
    access_token: string
    user: AuthUser
  }
}
