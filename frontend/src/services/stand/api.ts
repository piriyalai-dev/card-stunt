import axios, { type InternalAxiosRequestConfig } from 'axios'
import { accessToken } from '@/services/token'
import { useAuthStore } from '@/stores/auth'

/**
 * 🎭 axios instance แยกของระบบแสตน — ห้ามใช้ `services/api.ts` / queryCache ของ Pixel
 * baseURL = `<api>/api/v1/stand` · ใช้ access token ตัวเดียวกับระบบ (auth ร่วม)
 */
const API_BASE = (import.meta.env.VITE_API_BASE_URL || 'http://localhost:8000').replace(/\/+$/, '')

export class StandApiError extends Error {
  status?: number
  code?: string

  constructor(message: string, status?: number, code?: string) {
    super(message)
    this.name = 'StandApiError'
    this.status = status
    this.code = code
  }
}

export const standApi = axios.create({
  baseURL: `${API_BASE}/api/v1/stand`,
  withCredentials: true,
  headers: {
    Accept: 'application/json',
    'Content-Type': 'application/json',
  },
})

standApi.interceptors.request.use((config) => {
  if ((config as InternalAxiosRequestConfig & { __retried?: boolean }).__retried &&
      config.headers.Authorization !== `Bearer ${accessToken.value}`) {
    throw new StandApiError('เซสชันเปลี่ยนแล้ว กรุณาลองอีกครั้ง', 401)
  }
  if (accessToken.value) {
    config.headers.Authorization = `Bearer ${accessToken.value}`
  }
  return config
})

standApi.interceptors.response.use(
  // interceptor คืน data ตรง ๆ (ตาม pattern ของ services/api.ts)
  (response) => response.data as unknown as typeof response,
  async (error) => {
    if (error instanceof StandApiError) return Promise.reject(error)
    const response = error.response
    if (response) {
      if (response.status === 401) {
        const config = error.config as
          | (InternalAxiosRequestConfig & { __retried?: boolean })
          | undefined
        const token = accessToken.value
        if (token && config?.headers.Authorization === `Bearer ${token}`) {
          const auth = useAuthStore()
          const renewedToken = config.__retried ? null : await auth.refreshAccessToken(token)
          if (renewedToken) {
            config.__retried = true
            config.headers.Authorization = `Bearer ${renewedToken}`
            return standApi.request(config)
          }
          if (accessToken.value === token) {
            auth.setToken(null)
            auth.setUser(null)
          }
        }
      }

      const detail = response.data?.detail
      let message = 'เกิดข้อผิดพลาดจาก API'
      let code: string | undefined
      if (typeof detail === 'string') {
        message = detail
      } else if (detail && typeof detail === 'object') {
        message = detail.message || message
        code = detail.code
      }
      return Promise.reject(
        new StandApiError(message, response.status, code),
      )
    }
    return Promise.reject(
      new StandApiError('ไม่สามารถเชื่อมต่อกับเซิร์ฟเวอร์ได้'),
    )
  },
)

export default standApi
