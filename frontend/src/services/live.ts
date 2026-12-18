import api from './api'
import type { LiveAdminState } from '@/types/domain'

const BASE = '/api/v1'

export async function getLive(eventId: number): Promise<LiveAdminState> {
  return (await api.get(`${BASE}/events/${eventId}/live`, { noCache: true })) as unknown as LiveAdminState
}

export interface AdvanceGuard {
  request_id: string
  expected_dispatch: string | null
  expected_seq: number
  queue_rev: number
  release: string
  target?: number
  restart?: boolean
}

export async function advanceLive(
  eventId: number,
  action: 'next' | 'prev' | 'goto',
  stuntId?: number,
  guard?: AdvanceGuard,
): Promise<LiveAdminState> {
  return (await api.post(`${BASE}/events/${eventId}/live/advance`, {
    action,
    ...(stuntId !== undefined ? { stunt_id: stuntId } : {}),
    ...guard,
  })) as unknown as LiveAdminState
}

export function setViewerLock(eventId: number, locked: boolean): Promise<LiveAdminState> {
  return api.put<never, LiveAdminState>(`${BASE}/events/${eventId}/live/viewer-lock`, { locked })
}
