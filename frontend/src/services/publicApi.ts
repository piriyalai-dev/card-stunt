/**
 * 🌐 Viewer API — ใช้ `fetch` ตรง ๆ **ไม่ใช่ axios instance ของ admin**
 *
 * เหตุผล: `services/api.ts` มี interceptor 401 ที่พาไป re-auth + cache SWR ที่ผูกกับ token
 * ⇒ ใช้ fetch ตรง ๆ กับ endpoint viewer (ต้องล็อกอินด้วย Bearer) เพื่อคุม offline fallback
 *    เอง ไม่ให้ interceptor เด้งผู้ชมออกกลางสนาม
 */
import type { CheeringLiveState } from '@/types/domain'
import type { LiveState, MyCues, MyEvent, PublicSeat, PublicVersion, Showcase } from '@/types/public'
import { accessToken } from './token'
import {
  cacheKeys,
  readCache,
  removeCache,
  writeCache,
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

/** โพยที่นั่งของตัวเอง (login บังคับ) — 403 NOT_IN_ROSTER ถ้าไม่มีชื่อในงาน */
export function fetchMySeat(slug: string, signal?: AbortSignal): Promise<PublicSeat> {
  return getJson(`/api/v1/viewer/events/${encodeURIComponent(slug)}/my-seat`, signal)
}

/** event ที่มีชื่อของตัวเอง (Smart Landing /e) */
export function fetchMyEvents(signal?: AbortSignal): Promise<MyEvent[]> {
  return getJson('/api/v1/viewer/my-events', signal)
}

/** คิวเฉพาะที่นั่ง (โหมดแสตนเชียร์) — seat-scoped, เฉพาะ section ที่เผยแพร่ */
export function fetchMyCues(slug: string, signal?: AbortSignal): Promise<MyCues> {
  return getJson(`/api/v1/viewer/events/${encodeURIComponent(slug)}/my-cues`, signal)
}

/** แกลเลอรี/แอนิเมชันรวมหลังจบงาน — เปิดเมื่อผู้ดูแลตั้ง showcase_enabled */
export function fetchShowcase(slug: string, signal?: AbortSignal): Promise<Showcase> {
  return getJson(`/api/v1/viewer/events/${encodeURIComponent(slug)}/showcase`, signal)
}

/** published_version ของ event (viewer) — ใช้ polling แบบเงียบ ๆ */
export function fetchVersion(slug: string, signal?: AbortSignal): Promise<PublicVersion> {
  return getJson(`/api/v1/viewer/events/${encodeURIComponent(slug)}/version`, signal)
}

// ── offline-first loaders ──────────────────────────────────────────

export interface LoadResult<T> {
  data: T
  offline: boolean
  saved_at: number
}

/** คิวเฉพาะที่นั่ง (cheering) — offline-first: cache เมื่อโหลดสำเร็จ, fallback cache ตอนออฟไลน์ */
export async function loadMyCues(slug: string, signal?: AbortSignal): Promise<LoadResult<MyCues>> {
  const key = cacheKeys.myCues(slug)
  try {
    const data = await fetchMyCues(slug, signal)
    const entry = writeCache(key, data)
    return { data, offline: false, saved_at: entry.saved_at }
  } catch (error) {
    if (error instanceof PublicApiError && error.status === 403) {
      removeCache(key)
      throw error
    }
    const cached = readCache<MyCues>(key)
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
    // 403 NOT_IN_ROSTER → ลบ cache ของงานนั้นทิ้งทันที (ถูกถอดชื่อแล้ว — ห้ามโชว์โพยเก่า)
    if (error instanceof PublicApiError && error.status === 403) {
      removeCache(key)
      throw error
    }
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

// ── live sync (SSE — authenticated fetch + backoff/jitter) ─────────

export interface LiveHandlers {
  onState: (state: LiveState) => void
  onOpen?: () => void
  onError?: () => void
}

export interface CheeringLiveHandlers {
  onState: (state: CheeringLiveState) => void
  onOpen?: () => void
  onError?: () => void
}

function parseCheeringFrame(frame: string, handlers: CheeringLiveHandlers): void {
  const dataLines: string[] = []
  for (const raw of frame.split('\n')) {
    const line = raw.endsWith('\r') ? raw.slice(0, -1) : raw
    if (line.startsWith(':')) continue
    if (line.startsWith('data:')) dataLines.push(line.slice(5).replace(/^ /, ''))
  }
  if (!dataLines.length) return
  try {
    handlers.onState(JSON.parse(dataLines.join('\n')) as CheeringLiveState)
  } catch {
    /* ignore */
  }
}

/** SSE คุมซ้อม cheering — สตาฟเปลี่ยน section/frame แล้ว viewer กระโดดตาม */
export function subscribeCheeringLive(slug: string, handlers: CheeringLiveHandlers): () => void {
  if (typeof window === 'undefined') return () => {}
  const controller = new AbortController()
  let stopped = false
  let retry = 0
  let timer: number | null = null

  async function connect(): Promise<void> {
    const t = accessToken.value
    if (!t) {
      scheduleRetry()
      return
    }
    try {
      const res = await fetch(`${apiBase()}/api/v1/viewer/events/${encodeURIComponent(slug)}/cheering-live`, {
        method: 'GET',
        headers: { Accept: 'text/event-stream', Authorization: `Bearer ${t}` },
        signal: controller.signal,
        cache: 'no-store',
      })
      if (res.status === 401) {
        const ok = await tryRefreshToken()
        if (ok) {
          scheduleRetry()
          return
        }
        stopped = true
        handlers.onError?.()
        return
      }
      if (!res.ok || !res.body) {
        scheduleRetry()
        return
      }
      retry = 0
      handlers.onOpen?.()
      const reader = res.body.getReader()
      const decoder = new TextDecoder('utf-8')
      let buf = ''
      while (!stopped) {
        const { done, value } = await reader.read()
        if (done) break
        buf += decoder.decode(value, { stream: true })
        let idx: number
        while ((idx = buf.indexOf('\n\n')) !== -1) {
          const frame = buf.slice(0, idx)
          buf = buf.slice(idx + 2)
          parseCheeringFrame(frame, handlers)
        }
      }
      scheduleRetry()
    } catch {
      if (stopped || controller.signal.aborted) return
      scheduleRetry()
    }
  }

  function scheduleRetry(): void {
    if (stopped) return
    const base = Math.min(BACKOFF_MIN * 2 ** retry, BACKOFF_MAX)
    const jitter = Math.random() * 3000
    const delay = Math.max(BACKOFF_MIN, Math.min(BACKOFF_MAX, base + jitter))
    retry += 1
    timer = window.setTimeout(() => void connect(), delay)
  }

  void connect()
  return () => {
    stopped = true
    if (timer) window.clearTimeout(timer)
    controller.abort()
  }
}

function parseSseFrame(frame: string, handlers: LiveHandlers): void {
  const dataLines: string[] = []
  for (const raw of frame.split('\n')) {
    const line = raw.endsWith('\r') ? raw.slice(0, -1) : raw
    if (line.startsWith(':')) continue // comment / keepalive
    if (line.startsWith('data:')) dataLines.push(line.slice(5).replace(/^ /, ''))
  }
  if (!dataLines.length) return
  try {
    handlers.onState(JSON.parse(dataLines.join('\n')) as LiveState)
  } catch {
    /* payload เพี้ยน — ข้าม */
  }
}

const BACKOFF_MIN = 3000
const BACKOFF_MAX = 20000

/**
 * เปิด authenticated SSE (`fetch` + ReadableStream) — ไม่ใช้ EventSource เพราะต้องแนบ
 * `Authorization: Bearer` · ต่อใหม่เองด้วย exponential backoff + random jitter (3–20 วิ)
 */
export function subscribeLive(slug: string, handlers: LiveHandlers): () => void {
  if (typeof window === 'undefined') return () => {}

  const controller = new AbortController()
  let stopped = false
  let retry = 0
  let timer: number | null = null

  async function connect(): Promise<void> {
    const t = accessToken.value
    if (!t) {
      scheduleRetry()
      return
    }
    try {
      const res = await fetch(
        `${apiBase()}/api/v1/viewer/events/${encodeURIComponent(slug)}/live`,
        {
          method: 'GET',
          headers: { Accept: 'text/event-stream', Authorization: `Bearer ${t}` },
          signal: controller.signal,
          cache: 'no-store',
        },
      )
      if (res.status === 401) {
        const ok = await tryRefreshToken()
        if (ok) {
          scheduleRetry()
          return
        }
        stopped = true
        handlers.onError?.()
        return
      }
      if (!res.ok || !res.body) {
        scheduleRetry()
        return
      }

      retry = 0
      handlers.onOpen?.()

      const reader = res.body.getReader()
      const decoder = new TextDecoder('utf-8')
      let buf = ''
      while (!stopped) {
        const { done, value } = await reader.read()
        if (done) break
        buf += decoder.decode(value, { stream: true })
        let idx: number
        while ((idx = buf.indexOf('\n\n')) !== -1) {
          const frame = buf.slice(0, idx)
          buf = buf.slice(idx + 2)
          parseSseFrame(frame, handlers)
        }
      }
      scheduleRetry()
    } catch {
      if (stopped || controller.signal.aborted) return
      scheduleRetry()
    }
  }

  function scheduleRetry(): void {
    if (stopped) return
    const base = Math.min(BACKOFF_MIN * 2 ** retry, BACKOFF_MAX)
    const jitter = Math.random() * 3000
    const delay = Math.max(BACKOFF_MIN, Math.min(BACKOFF_MAX, base + jitter))
    retry += 1
    timer = window.setTimeout(() => void connect(), delay)
  }

  void connect()

  return () => {
    stopped = true
    if (timer) window.clearTimeout(timer)
    controller.abort()
  }
}
