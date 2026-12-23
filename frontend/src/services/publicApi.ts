/**
 * 🌐 Viewer API — ใช้ `fetch` ตรง ๆ **ไม่ใช่ axios instance ของ admin**
 *
 * เหตุผล: `services/api.ts` มี interceptor 401 ที่พาไป re-auth + cache SWR ที่ผูกกับ token
 * ⇒ ใช้ fetch ตรง ๆ กับ endpoint viewer (ต้องล็อกอินด้วย Bearer) เพื่อคุม offline fallback
 *    เอง ไม่ให้ interceptor เด้งผู้ชมออกกลางสนาม
 */
import type {
  FieldReadyResult, FieldSelf, HelpCase, LiveState, MyEvent, OwnChangedPayload, PublicSeat,
  PublicVersion,
} from '@/types/public'
import { accessToken } from './token'
import {
  cacheKeys,
  readCache,
  readSeatManifest,
  removeCache,
  seatCacheComplete,
  writeCache,
  writeSeatManifest,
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

async function getJson<T>(
  path: string, signal?: AbortSignal, onResponse?: (response: Response) => void,
): Promise<T> {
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
  onResponse?.(response)
  return (await response.json()) as T
}

// ── fetch ───────────────────────────────────────────────────────────

let renderReportingEnabled = false
let lastReportAt = 0

export function reportDisplayedCodeCard() {
  if (!renderReportingEnabled || !accessToken.value || Date.now() - lastReportAt < 10000) return
  lastReportAt = Date.now()
  const controller = new AbortController()
  const timer = window.setTimeout(() => controller.abort(), 2000)
  void fetch(`${apiBase()}/api/v1/viewer/ops-card-rendered`, {
    method: 'POST', headers: authHeaders(), signal: controller.signal, cache: 'no-store',
  }).catch(() => undefined).finally(() => window.clearTimeout(timer))
}

/** โพยที่นั่งของตัวเอง (login บังคับ) — 403 NOT_IN_ROSTER ถ้าไม่มีชื่อในงาน */
export function fetchMySeat(slug: string, signal?: AbortSignal): Promise<PublicSeat> {
  return getJson(`/api/v1/viewer/events/${encodeURIComponent(slug)}/my-seat`, signal, (response) => {
    renderReportingEnabled = response.headers.get('X-Pixel-Ops-Render') === '1'
  })
}

/** event ที่มีชื่อของตัวเอง (Smart Landing /e) */
export function fetchMyEvents(signal?: AbortSignal): Promise<MyEvent[]> {
  return getJson('/api/v1/viewer/my-events', signal)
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
  /** ข้อมูลออฟไลน์ครบทุกฉากและตรง published_version หรือไม่ (ออนไลน์ = true) */
  cache_complete: boolean
}

export async function loadMySeat(slug: string, signal?: AbortSignal): Promise<LoadResult<PublicSeat>> {
  const key = cacheKeys.mySeat(slug)
  try {
    const data = await fetchMySeat(slug, signal)
    if (signal?.aborted) throw signal.reason
    const entry = writeCache(key, data)
    // manifest ต้องเขียนคู่กับ seat เสมอ — ใช้ตัดสิน completeness ตอนเปิดออฟไลน์
    writeSeatManifest(slug, data)
    return { data, offline: false, saved_at: entry.saved_at, cache_complete: true }
  } catch (error) {
    if (signal?.aborted) throw error
    // เมื่อ API ไม่อนุญาตหรือหาโพยไม่พบ ให้ล้างแคชของกิจกรรมทันที (รวม manifest)
    if (error instanceof PublicApiError && (error.status === 403 || error.status === 404)) {
      removeCache(key)
      removeCache(cacheKeys.meta(slug))
      throw error
    }
    const cached = readCache<PublicSeat>(key)
    if (cached) {
      return {
        data: cached.data,
        offline: true,
        saved_at: cached.saved_at,
        cache_complete: seatCacheComplete(cached.data, readSeatManifest(slug)),
      }
    }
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

export interface PresenceHello {
  sid: string
  ptoken: string
  ptoken_exp_ms?: number
  interval_ms: number
  probe_interval_ms?: number
  warn_after_ms?: number
  offline_after_ms?: number
  ack_enabled: boolean
  ack_min_interval_ms?: number
  sync_seconds: number
}

export interface PresenceProbe {
  sid: string
  n: string
  issued_ms: number
  expires_ms: number
  ptoken: string
  ptoken_exp_ms?: number
  interval_ms: number
  probe_interval_ms?: number
  warn_after_ms?: number
  offline_after_ms?: number
  live: LiveState
}

export interface PresenceSync {
  live: LiveState
}

export type LiveStateKind = 'snapshot' | 'live' | 'sync'

export interface LiveHandlers {
  onState: (state: LiveState, kind?: LiveStateKind) => void
  onOpen?: () => void
  onError?: () => void
  onForbidden?: (status: number) => void
  onHello?: (hello: PresenceHello) => void
  onProbe?: (probe: PresenceProbe) => void
  onSync?: (sync: PresenceSync) => void
  onOwnChanged?: (payload: OwnChangedPayload) => void
}

function parseJson<T>(raw: string): T | null {
  try {
    return JSON.parse(raw) as T
  } catch {
    return null
  }
}

function parseComment(line: string, handlers: LiveHandlers): void {
  // `: hello {...}` / `: probe {...}` / `: sync {...}` / `: keepalive`
  const body = line.slice(1).trimStart()
  if (body.startsWith('hello ')) {
    const parsed = parseJson<PresenceHello>(body.slice(6))
    if (parsed) handlers.onHello?.(parsed)
    return
  }
  if (body.startsWith('probe ')) {
    const parsed = parseJson<PresenceProbe>(body.slice(6))
    if (parsed) handlers.onProbe?.(parsed)
    return
  }
  if (body.startsWith('sync ')) {
    const parsed = parseJson<PresenceSync>(body.slice(5))
    if (parsed) handlers.onSync?.(parsed)
  }
}

export function parseSseFrame(frame: string, handlers: LiveHandlers): void {
  const dataLines: string[] = []
  let eventName = 'message'
  for (const raw of frame.split('\n')) {
    const line = raw.endsWith('\r') ? raw.slice(0, -1) : raw
    if (line.startsWith(':')) {
      parseComment(line, handlers)
      continue
    }
    if (line.startsWith('event:')) {
      eventName = line.slice(6).trim()
      continue
    }
    if (line.startsWith('data:')) dataLines.push(line.slice(5).replace(/^ /, ''))
  }
  if (!dataLines.length) return
  if (eventName === 'own.changed') {
    const own = parseJson<OwnChangedPayload>(dataLines.join('\n'))
    if (own) handlers.onOwnChanged?.(own)
    return
  }
  const state = parseJson<LiveState>(dataLines.join('\n'))
  if (!state) return
  const kind: LiveStateKind =
    eventName === 'snapshot' ? 'snapshot' : eventName === 'sync' ? 'sync' : 'live'
  handlers.onState(state, kind)
}

const BACKOFF_MIN = 3000
const BACKOFF_MAX = 20000

/**
 * เปิด authenticated SSE (`fetch` + ReadableStream) — ไม่ใช้ EventSource เพราะต้องแนบ
 * `Authorization: Bearer` · ต่อใหม่เองด้วย exponential backoff + random jitter (3–20 วิ)
 */
export function subscribeLive(slug: string, handlers: LiveHandlers, watchOnly = false): () => void {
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
        `${apiBase()}/api/v1/viewer/events/${encodeURIComponent(slug)}/live${watchOnly ? '?watch_only=true' : ''}`,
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
      if (res.status === 403 || res.status === 404) {
        removeCache(cacheKeys.mySeat(slug))
        removeCache(cacheKeys.meta(slug))
        stopped = true
        handlers.onForbidden?.(res.status)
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
    handlers.onError?.()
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

// ── presence pong / cue ack (fire-and-forget; ห้าม block ลูปอ่าน SSE) ──

export interface PresencePongPayload {
  sid: string
  ptoken: string
  n: string
  visibility: 'visible' | 'hidden'
  mode: 'focus' | 'list'
  cache_ok: boolean
}

export interface CueAckPayload {
  sid: string
  ptoken: string
  received_seq: number
  applied_seq: number
  stunt_id: number | null
  applied: boolean
  mode: 'focus' | 'list'
  cache_ok: boolean
}

export interface TelemetryResult {
  ok: boolean
  retryAfterMs: number
}

async function postViewerTelemetryResult(path: string, body: unknown): Promise<TelemetryResult> {
  try {
    const res = await fetch(`${apiBase()}${path}`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json', ...authHeaders() },
      body: JSON.stringify(body),
      keepalive: true,
      cache: 'no-store',
    })
    // 204 = บันทึกแล้ว · 409/422 = validation ไม่ผ่าน (อย่า retry)
    if (res.ok || res.status === 409 || res.status === 422) {
      return { ok: true, retryAfterMs: 0 }
    }
    // 429 = event ACK budget หมด — ไม่ได้บันทึก ให้ client เก็บ pending ไว้ retry
    if (res.status === 429) {
      const raw = Number(res.headers.get('Retry-After'))
      const retryAfterMs = Number.isFinite(raw) && raw > 0 ? raw * 1000 : 1000
      return { ok: false, retryAfterMs }
    }
    // 401/503/network = ยังไม่บันทึก → ให้รอบ probe/cue ถัดไปลองใหม่
    return { ok: false, retryAfterMs: 0 }
  } catch {
    /* telemetry ห้ามทำให้ผู้ชมพัง — รอบถัดไปค่อยวัดใหม่ */
    return { ok: false, retryAfterMs: 0 }
  }
}

async function postViewerTelemetry(path: string, body: unknown): Promise<boolean> {
  return (await postViewerTelemetryResult(path, body)).ok
}

export function sendPresencePong(slug: string, payload: PresencePongPayload): Promise<boolean> {
  return postViewerTelemetry(
    `/api/v1/viewer/events/${encodeURIComponent(slug)}/presence/pong`,
    payload,
  )
}

export function sendCueAck(slug: string, payload: CueAckPayload): Promise<TelemetryResult> {
  return postViewerTelemetryResult(
    `/api/v1/viewer/events/${encodeURIComponent(slug)}/cue-ack`,
    payload,
  )
}


// ── pilot field ready (member only) ────────────────────────────────

/** GET field/self — null เมื่องานนี้ไม่ได้เปิดโหมดสนาม (404) */
export async function fetchFieldSelf(slug: string, signal?: AbortSignal): Promise<FieldSelf | null> {
  try {
    const response = await fetch(
      `${apiBase()}/api/v1/viewer/events/${encodeURIComponent(slug)}/field/self`,
      { signal, headers: { Accept: 'application/json', ...authHeaders() }, cache: 'no-store' },
    )
    if (response.status === 401) {
      const ok = await tryRefreshToken()
      if (!ok) throw new PublicApiError('หมดเซสชัน', 401)
      const retry = await fetch(
        `${apiBase()}/api/v1/viewer/events/${encodeURIComponent(slug)}/field/self`,
        { signal, headers: { Accept: 'application/json', ...authHeaders() }, cache: 'no-store' },
      )
      if (retry.status === 404) return null
      if (!retry.ok) throw await parseError(retry)
      return (await retry.json()) as FieldSelf
    }
    if (response.status === 404) return null
    if (!response.ok) throw await parseError(response)
    return (await response.json()) as FieldSelf
  } catch (error) {
    if (error instanceof PublicApiError) throw error
    if (error instanceof Error && error.name === 'AbortError') throw error
    throw new PublicApiError('เชื่อมต่อเซิร์ฟเวอร์ไม่ได้')
  }
}

export type FieldReadyResponse =
  | { ok: true; data: FieldReadyResult }
  | { ok: false; status: number; message: string }

export async function putFieldReady(
  slug: string,
  payload: {
    dispatch: string
    assignment: string
    release: string
    ready: boolean
    expected_revision: number
    request_id: string
  },
): Promise<FieldReadyResponse> {
  const url = `${apiBase()}/api/v1/viewer/events/${encodeURIComponent(slug)}/field/ready`
  async function send(): Promise<Response> {
    return fetch(url, {
      method: 'PUT',
      headers: { 'Content-Type': 'application/json', Accept: 'application/json', ...authHeaders() },
      body: JSON.stringify(payload),
      cache: 'no-store',
    })
  }
  try {
    let response = await send()
    if (response.status === 401) {
      const ok = await tryRefreshToken()
      if (ok) response = await send()
    }
    if (response.ok) {
      return { ok: true, data: (await response.json()) as FieldReadyResult }
    }
    let message = 'ส่งคำขอยืนยันไม่สำเร็จ'
    try {
      const body = (await response.json()) as { detail?: unknown }
      if (typeof body.detail === 'string') message = body.detail
      else if (body.detail && typeof body.detail === 'object') {
        const d = body.detail as { message?: string; code?: string }
        if (d.message) message = d.message
      }
    } catch {
      /* non-json */
    }
    return { ok: false, status: response.status, message }
  } catch {
    return { ok: false, status: 0, message: 'เชื่อมต่อเซิร์ฟเวอร์ไม่ได้' }
  }
}

// ── pilot field help cases (member only) ────────────────────────────

export type IssueResult =
  | { ok: true; data: HelpCase & { mine: boolean } }
  | { ok: false; status: number; message: string }

async function sendIssue(
  method: 'POST' | 'PATCH',
  url: string,
  payload: Record<string, unknown>,
): Promise<IssueResult> {
  async function send(): Promise<Response> {
    return fetch(url, {
      method,
      headers: { 'Content-Type': 'application/json', Accept: 'application/json', ...authHeaders() },
      body: JSON.stringify(payload),
      cache: 'no-store',
    })
  }
  try {
    let response = await send()
    if (response.status === 401) {
      const ok = await tryRefreshToken()
      if (ok) response = await send()
    }
    if (response.ok) {
      return { ok: true, data: (await response.json()) as HelpCase & { mine: boolean } }
    }
    let message = 'ดำเนินการเรื่องช่วยเหลือไม่สำเร็จ'
    try {
      const body = (await response.json()) as { detail?: unknown }
      if (typeof body.detail === 'string') message = body.detail
      else if (body.detail && typeof body.detail === 'object') {
        const d = body.detail as { message?: string }
        if (d.message) message = d.message
      }
    } catch {
      /* non-json */
    }
    return { ok: false, status: response.status, message }
  } catch {
    return { ok: false, status: 0, message: 'เชื่อมต่อเซิร์ฟเวอร์ไม่ได้' }
  }
}

export function createFieldIssue(
  slug: string,
  payload: { category: string; request_id: string },
): Promise<IssueResult> {
  return sendIssue(
    'POST',
    `${apiBase()}/api/v1/viewer/events/${encodeURIComponent(slug)}/field/issues`,
    payload,
  )
}

export function transitionFieldIssue(
  slug: string,
  caseId: string,
  payload: { action: 'cancel' | 'note'; expected_revision: number; request_id: string; note?: string },
): Promise<IssueResult> {
  return sendIssue(
    'PATCH',
    `${apiBase()}/api/v1/viewer/events/${encodeURIComponent(slug)}/field/issues/${encodeURIComponent(caseId)}`,
    payload,
  )
}

export async function fetchFieldIssues(
  slug: string,
  signal?: AbortSignal,
): Promise<HelpCase[]> {
  try {
    const response = await fetch(
      `${apiBase()}/api/v1/viewer/events/${encodeURIComponent(slug)}/field/issues`,
      { signal, headers: { Accept: 'application/json', ...authHeaders() }, cache: 'no-store' },
    )
    if (response.status === 401) {
      const ok = await tryRefreshToken()
      if (!ok) throw new PublicApiError('หมดเซสชัน', 401)
      const retry = await fetch(
        `${apiBase()}/api/v1/viewer/events/${encodeURIComponent(slug)}/field/issues`,
        { signal, headers: { Accept: 'application/json', ...authHeaders() }, cache: 'no-store' },
      )
      if (!retry.ok) throw await parseError(retry)
      return ((await retry.json()) as { cases: HelpCase[] }).cases
    }
    if (!response.ok) throw await parseError(response)
    return ((await response.json()) as { cases: HelpCase[] }).cases
  } catch (error) {
    if (error instanceof PublicApiError) throw error
    if (error instanceof Error && error.name === 'AbortError') throw error
    throw new PublicApiError('เชื่อมต่อเซิร์ฟเวอร์ไม่ได้')
  }
}
