import api from './api'
import type { CheeringLiveState, LiveAdminState } from '@/types/domain'

const BASE = '/api/v1'

export async function getLive(eventId: number): Promise<LiveAdminState> {
  return (await api.get(`${BASE}/events/${eventId}/live`, { noCache: true })) as unknown as LiveAdminState
}

export async function advanceLive(
  eventId: number,
  action: 'next' | 'prev' | 'goto',
  stuntId?: number,
): Promise<LiveAdminState> {
  return (await api.post(`${BASE}/events/${eventId}/live/advance`, {
    action,
    ...(stuntId !== undefined ? { stunt_id: stuntId } : {}),
  })) as unknown as LiveAdminState
}

export async function setCheeringLive(
  eventId: number,
  body: { section_id: number | null; frame_index: number; is_active: boolean },
): Promise<CheeringLiveState> {
  return (await api.post(`${BASE}/events/${eventId}/cheering-live`, body)) as unknown as CheeringLiveState
}

export async function getCheeringLive(eventId: number): Promise<CheeringLiveState> {
  return (await api.get(`${BASE}/events/${eventId}/cheering-live`, { noCache: true })) as unknown as CheeringLiveState
}
