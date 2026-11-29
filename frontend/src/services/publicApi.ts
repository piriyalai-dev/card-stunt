/**
 * 🌐 Viewer API — ใช้ `fetch` ตรง ๆ **ไม่ใช่ axios instance ของ admin**
 *
 * เหตุผล: `services/api.ts` มี interceptor 401 ที่พาไปหน้า Login + cache SWR ที่ผูกกับ token
 * ⇒ ใช้ fetch ตรง ๆ กับ endpoint viewer (ต้องล็อกอินด้วย Bearer) เพื่อคุม offline fallback
 *    เอง ไม่ให้ interceptor เด้งผู้ชมออกกลางสนาม
 */
import type {
  LiveState,
  MyEvent,
  PublicMeta,
  PublicSeat,
  PublicVersion,
} from '@/types/public'
import { accessToken } from './token'
import {
  cacheKeys,
  readCache,
  writeCache,
  type Cached,
} from './publicCache'

export class PublicApiError extends Error {
  status?: number

  constructor(message: string, status?: number) {
    super(message)
    this.name = 'PublicApiError'
    this.status = status
  }
}

export function apiBase(): string {
  return (import.meta.env.VITE_API_BASE_URL || 'http://localhost:8000').replace(/\/+$/, '')
}

/** แปลง path จาก backend (เช่น signed media URL) เป็น absolute */
export function absoluteApiUrl(path: string | null | undefined): string | null {
  if (!path) return null
  if (/^https?:\/\//.test(path)) return path
  return `${apiBase()}${path.startsWith('/') ? '' : '/'}${path}`
}

async function parseError(response: Response): Promise<PublicApiError> {
  let detail = 'โหลดข้อมูลไม่สำเร็จ'
  try {
    const body = (await response.json()) as { detail?: unknown }
    if (typeof body.detail === 'string') detail = body.detail
  } catch {
    /* body ไม่ใช่ JSON */
  }
  return new PublicApiError(detail, response.status)
}

function authHeaders(): Record<string, string> {
  const t = accessToken.value
  return t ? { Authorization: `Bearer ${t}` } : {}
}

let refreshPromise: Promise<boolean> | null = null

async function tryRefreshToken(): Promise<boolean> {
  if (!refreshPromise) {
    refreshPromise = (async () => {
      try {
        const res = await fetch(`${apiBase()}/api/v1/auth/refresh`, {
          method: 'POST',
          credentials: 'include',
        })
        if (!res.ok) return false
        const data = (await res.json()) as { access_token: string }
        accessToken.value = data.access_token
        return true
      } catch {
        return false
      } finally {
        refreshPromise = null
      }
    })()
  }
  return refreshPromise
}

async function doGet(path: string, signal?: AbortSignal): Promise<Response> {
  return fetch(`${apiBase()}${path}`, {
    signal,
    headers: { Accept: 'application/json', ...authHeaders() },
  })
}

async function getJson<T>(path: string, signal?: AbortSignal): Promise<T> {
  let response: Response
  try {
    response = await doGet(path, signal)
  } catch (error) {
    throw new PublicApiError(
      error instanceof Error && error.name === 'AbortError'
        ? 'ยกเลิกคำขอ'
        : 'เชื่อมต่อเซิร์ฟเวอร์ไม่ได้',
    )
  }

  // access token หมด (15 นาที) → refresh ด้วย cookie (7 วัน) แล้ว retry ครั้งเดียว
  if (response.status === 401) {
    const ok = await tryRefreshToken()
    if (ok) {
      try {
        response = await doGet(path, signal)
      } catch (error) {
        throw new PublicApiError(
          error instanceof Error && error.name === 'AbortError'
            ? 'ยกเลิกคำขอ'
            : 'เชื่อมต่อเซิร์ฟเวอร์ไม่ได้',
        )
      }
    }
  }

  if (!response.ok) throw await parseError(response)
  return (await response.json()) as T
}

// ── fetch ───────────────────────────────────────────────────────────

export function fetchMeta(slug: string, signal?: AbortSignal): Promise<PublicMeta> {
  return getJson(`/api/v1/public/events/${encodeURIComponent(slug)}/meta`, signal)
}

export function fetchVersion(slug: string, signal?: AbortSignal): Promise<PublicVersion> {
  return getJson(`/api/v1/public/events/${encodeURIComponent(slug)}/version`, signal)
}

/** โพยที่นั่งของตัวเอง (login บังคับ) — 403 NOT_IN_ROSTER ถ้าไม่มีชื่อในงาน */
export function fetchMySeat(slug: string, signal?: AbortSignal): Promise<PublicSeat> {
  return getJson(`/api/v1/viewer/events/${encodeURIComponent(slug)}/my-seat`, signal)
}

/** event ที่มีชื่อของตัวเอง (Smart Landing /e) */
export function fetchMyEvents(signal?: AbortSignal): Promise<MyEvent[]> {
  return getJson('/api/v1/viewer/my-events', signal)
}

// ── offline-first loaders ──────────────────────────────────────────

export interface LoadResult<T> {
  data: T
  offline: boolean
  saved_at: number
}

export function cacheMetaPayload(slug: string, data: PublicMeta): Cached<PublicMeta> {
  return writeCache(cacheKeys.meta(slug), data)
}

export async function loadMeta(slug: string, signal?: AbortSignal): Promise<LoadResult<PublicMeta>> {
  const key = cacheKeys.meta(slug)
  try {
    const data = await fetchMeta(slug, signal)
    const entry = cacheMetaPayload(slug, data)
    return { data, offline: false, saved_at: entry.saved_at }
  } catch (error) {
    const cached = readCache<PublicMeta>(key)
    if (cached) return { data: cached.data, offline: true, saved_at: cached.saved_at }
    throw error
  }
}

export async function loadMySeat(slug: string, signal?: AbortSignal): Promise<LoadResult<PublicSeat>> {
  const key = cacheKeys.mySeat(slug)
  try {
    const data = await fetchMySeat(slug, signal)
    const entry = writeCache(key, data)
    return { data, offline: false, saved_at: entry.saved_at }
  } catch (error) {
    const cached = readCache<PublicSeat>(key)
    if (cached) return { data: cached.data, offline: true, saved_at: cached.saved_at }
    throw error
  }
}

/** เช็คเวอร์ชันใหม่แบบเงียบ ๆ — คืน null ถ้าออฟไลน์ (ไม่ใช่ error ที่ต้องแสดง) */
export async function checkVersion(slug: string): Promise<number | null> {
  try {
    const v = await fetchVersion(slug)
    return v.published_version
  } catch {
    return null
  }
}

// ── live sync (SSE) ─────────────────────────────────────────────────

export interface LiveHandlers {
  onState: (state: LiveState) => void
  onOpen?: () => void
  onError?: () => void
}

/** เปิด SSE — คืนฟังก์ชันปิด · EventSource reconnect เองอัตโนมัติ */
export function subscribeLive(slug: string, handlers: LiveHandlers): () => void {
  if (typeof window === 'undefined' || typeof EventSource === 'undefined') return () => {}

  const source = new EventSource(
    `${apiBase()}/api/v1/public/events/${encodeURIComponent(slug)}/live`,
  )
  const onMessage = (event: MessageEvent) => {
    try {
      handlers.onState(JSON.parse(event.data) as LiveState)
    } catch {
      /* payload เพี้ยน — ข้าม */
    }
  }
  source.addEventListener('snapshot', onMessage as EventListener)
  source.addEventListener('live', onMessage as EventListener)
  source.onopen = () => handlers.onOpen?.()
  source.onerror = () => handlers.onError?.()

  return () => source.close()
}
