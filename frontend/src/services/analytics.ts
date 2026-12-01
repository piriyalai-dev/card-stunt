import api from './api'
import type { EventAnalytics } from '@/types/domain'

export async function getAnalytics(eventId: number): Promise<EventAnalytics> {
  return (await api.get(`/api/v1/events/${eventId}/analytics`)) as unknown as EventAnalytics
}
