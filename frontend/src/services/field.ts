/**
 * 🚩 Staff field control — help cases (issues) + live invalidation (B3-4)
 *
 * ใช้ axios instance เดิม (`api`) สำหรับ REST; SSE ใช้ fetch + Bearer ตรง ๆ
 * (เหมือน `publicApi.subscribeLive`) เพราะ EventSource แนบ Authorization header ไม่ได้
 */
import api from './api'
import { accessToken } from './token'
import { apiBase } from './publicApi'
import type { FieldGrant, FieldGuardStatus, FieldRunState, FieldSeatMap, FieldSnapshot } from '@/types/domain'

export type IssueCategory = 'lost' | 'torn' | 'no_page' | 'mismatch' | 'other' | 'no_access'
export type IssueStatus = 'waiting' | 'claimed' | 'resolved' | 'cancelled'
export type IssueAction = 'claim' | 'transfer' | 'resolve' | 'cancel' | 'note'

export interface IssueSeat {
  stand_id: number
  row: number
  col: number
  student_name?: string | null
  student_code?: string | null
}

export interface StaffIssue {
  case: string
  status: IssueStatus
  revision: number
  category: IssueCategory
  owner: number | null
  assignee: number | null
  recorded_by: number
  assignee_name: string | null
  seat: IssueSeat | null
  opened_at: string | null
  ended_at: string | null
  viewed_stunt: number | null
  mine: boolean
  as_of: string
}

export interface IssueListResult {
  items: StaffIssue[]
  next_cursor: string | null
  can_manage: boolean
  as_of: string
}

export function newRequestId(): string {
  if (typeof crypto !== 'undefined' && typeof crypto.randomUUID === 'function') {
    return crypto.randomUUID()
  }
  return 'xxxxxxxx-xxxx-4xxx-yxxx-xxxxxxxxxxxx'.replace(/[xy]/g, (c) => {
    const r = (Math.random() * 16) | 0
    return (c === 'x' ? r : (r & 0x3) | 0x8).toString(16)
  })
}

export async function listFieldIssues(
  eventId: number,
  opts: { mine?: boolean; cursor?: string | null } = {},
): Promise<IssueListResult> {
  const params = new URLSearchParams()
  if (opts.mine) params.set('mine', 'true')
  if (opts.cursor) params.set('cursor', opts.cursor)
  const qs = params.toString()
  return (await api.get(
    `/api/v1/events/${eventId}/field/issues${qs ? `?${qs}` : ''}`,
    { noCache: true },
  )) as unknown as IssueListResult
}

export async function transitionFieldIssue(
  eventId: number,
  caseId: string,
  body: {
    action: IssueAction
    expected_revision: number
    request_id: string
    assignee_id?: number | null
    reason?: string | null
    note?: string | null
  },
): Promise<StaffIssue> {
  return (await api.patch(
    `/api/v1/events/${eventId}/field/issues/${caseId}`,
    body,
  )) as unknown as StaffIssue
}

export async function createFieldIssueProxy(
  eventId: number,
  body: {
    category: IssueCategory
    stand_id?: number | null
    row?: number | null
    col?: number | null
    assignment_id?: string | null
    viewed_stunt?: number | null
    request_id: string
  },
): Promise<StaffIssue> {
  return (await api.post(
    `/api/v1/events/${eventId}/field/issues/proxy`,
    body,
  )) as unknown as StaffIssue
}

/** GET /events/{id}/field/snapshot — ยอด D/R/U + cases ของการส่งปัจจุบัน (conductor อ่านอย่างเดียว) */
export async function fetchFieldSnapshot(eventId: number): Promise<FieldSnapshot> {
  return (await api.get(
    `/api/v1/events/${eventId}/field/snapshot`,
    { noCache: true },
  )) as unknown as FieldSnapshot
}

/** GET /events/{id}/field/map — per-seat projection สำหรับผังแสตน 3 ชั้น */
export async function fetchFieldMap(eventId: number): Promise<FieldSeatMap> {
  return (await api.get(
    `/api/v1/events/${eventId}/field/map`,
    { noCache: true },
  )) as unknown as FieldSeatMap
}

// ── Pilot setup (admin, B4): enroll + grants + run lifecycle ──────────

/** POST /events/{id}/field/enroll — legacy → closed (MANAGE_EVENTS) */
export async function enrollFieldEvent(eventId: number): Promise<FieldGuardStatus> {
  return (await api.post(
    `/api/v1/events/${eventId}/field/enroll`,
  )) as unknown as FieldGuardStatus
}

export async function listFieldGrants(eventId: number): Promise<FieldGrant[]> {
  const res = (await api.get(
    `/api/v1/events/${eventId}/field/grants`,
    { noCache: true },
  )) as unknown as { items: FieldGrant[] }
  return res.items ?? []
}

export async function createFieldGrant(
  eventId: number,
  body: {
    user_id: number
    scope: string
    stand_id?: number | null
    zone_name?: string | null
    expires_at?: string | null
  },
): Promise<FieldGrant> {
  return (await api.post(
    `/api/v1/events/${eventId}/field/grants`,
    body,
  )) as unknown as FieldGrant
}

export async function revokeFieldGrant(eventId: number, grantId: number): Promise<void> {
  await api.delete(`/api/v1/events/${eventId}/field/grants/${grantId}`)
}

export async function fetchFieldRunState(eventId: number): Promise<FieldRunState> {
  return (await api.get(
    `/api/v1/events/${eventId}/field/runs/current`,
    { noCache: true },
  )) as unknown as FieldRunState
}

export async function startFieldRun(
  eventId: number,
  body: {
    request_id: string
    expected_revision: number
    release_id: string | null
    queue_revision: number
    collect: boolean
    help: boolean
  },
): Promise<FieldRunState> {
  return (await api.post(
    `/api/v1/events/${eventId}/field/runs`,
    body,
  )) as unknown as FieldRunState
}

export async function endFieldRun(
  eventId: number,
  runId: string,
  body: {
    request_id: string
    expected_revision: number
    release_id: string
    queue_revision: number
    action: 'end'
  },
): Promise<FieldRunState> {
  return (await api.patch(
    `/api/v1/events/${eventId}/field/runs/${runId}`,
    body,
  )) as unknown as FieldRunState
}

export async function configureFieldRun(
  eventId: number,
  runId: string,
  body: {
    request_id: string
    expected_revision: number
    release_id: string
    queue_revision: number
    action: 'configure'
    collect: boolean
    help: boolean
  },
): Promise<FieldRunState> {
  return (await api.patch(
    `/api/v1/events/${eventId}/field/runs/${runId}`,
    body,
  )) as unknown as FieldRunState
}

export interface FieldStreamHandlers {
  onSnapshot?: (payload: FieldSnapshot) => void
  onReadySummary?: (payload: FieldSnapshot) => void
  onIssueChanged?: (payload: { case: string; revision: number }) => void
  onError?: () => void
}

export interface SseEvent {
  event: string
  data: unknown
}

export function parseSseEvent(frame: string): SseEvent | null {
  let eventName = 'message'
  const dataLines: string[] = []
  for (const raw of frame.split('\n')) {
    const line = raw.endsWith('\r') ? raw.slice(0, -1) : raw
    if (line.startsWith(':')) continue
    if (line.startsWith('event:')) {
      eventName = line.slice(6).trim()
      continue
    }
    if (line.startsWith('data:')) dataLines.push(line.slice(5).replace(/^ /, ''))
  }
  if (!dataLines.length) return null
  try {
    return { event: eventName, data: JSON.parse(dataLines.join('\n')) }
  } catch {
    return null
  }
}

/** แยกสัญญาณ field stream ไปยัง handler ที่ตรงกัน — แยกเป็น pure function เพื่อให้ test ได้ */
export function handleFieldSseEvent(ev: SseEvent, handlers: FieldStreamHandlers): void {
  if (ev.event === 'snapshot') {
    handlers.onSnapshot?.(ev.data as FieldSnapshot)
  } else if (ev.event === 'ready.summary') {
    handlers.onReadySummary?.(ev.data as FieldSnapshot)
  } else if (ev.event === 'issue.changed') {
    const data = ev.data as { case?: string; revision?: number }
    if (data.case) handlers.onIssueChanged?.({ case: data.case, revision: data.revision ?? 0 })
  }
}

export function subscribeFieldStream(
  eventId: number,
  handlers: FieldStreamHandlers = {},
): () => void {
  if (typeof window === 'undefined') return () => {}
  const controller = new AbortController()
  let stopped = false
  let retry = 0
  let timer: number | null = null

  async function connect(): Promise<void> {
    const t = accessToken.value
    if (!t) {
      schedule()
      return
    }
    try {
      const res = await fetch(
        `${apiBase()}/api/v1/events/${eventId}/field/stream`,
        {
          headers: { Accept: 'text/event-stream', Authorization: `Bearer ${t}` },
          signal: controller.signal,
          cache: 'no-store',
        },
      )
      if (!res.ok || !res.body) {
        schedule()
        return
      }
      retry = 0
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
          const ev = parseSseEvent(frame)
          if (ev) handleFieldSseEvent(ev, handlers)
        }
      }
      schedule()
    } catch {
      if (stopped || controller.signal.aborted) return
      schedule()
    }
  }

  function schedule(): void {
    if (stopped) return
    handlers.onError?.()
    const delay = Math.min(3000 * 2 ** retry, 20000) + Math.random() * 3000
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

/** Help Desk เดิม — เหลือเฉพาะการแจ้งเตือนเรื่องเปลี่ยน (backward-compat wrapper). */
export function subscribeFieldIssues(
  eventId: number,
  handlers: {
    onIssueChanged?: (payload: { case: string; revision: number }) => void
    onError?: () => void
  } = {},
): () => void {
  return subscribeFieldStream(eventId, {
    onIssueChanged: handlers.onIssueChanged,
    onError: handlers.onError,
  })
}
