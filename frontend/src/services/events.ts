import api from './api'
import type {
  EventCreate, EventOut, EventUpdate, FieldGuardStatus, PublishReview, PublishReleaseBody,
  PublishReleaseResult,
} from '@/types/domain'

const BASE = '/api/v1/events'

export async function listEvents(): Promise<EventOut[]> {
  return (await api.get(BASE)) as unknown as EventOut[]
}

export async function getEvent(eventId: number, fresh = false): Promise<EventOut> {
  return (await api.get(`${BASE}/${eventId}`, { noCache: fresh })) as unknown as EventOut
}

export async function createEvent(body: EventCreate): Promise<EventOut> {
  return (await api.post(BASE, body)) as unknown as EventOut
}

export async function updateEvent(eventId: number, body: EventUpdate): Promise<EventOut> {
  return (await api.patch(`${BASE}/${eventId}`, body)) as unknown as EventOut
}

export async function deleteEvent(eventId: number): Promise<void> {
  await api.delete(`${BASE}/${eventId}`)
}

export async function getFieldStatus(eventId: number): Promise<FieldGuardStatus> {
  return (await api.get(`${BASE}/${eventId}/field/status`, { noCache: true })) as unknown as FieldGuardStatus
}

export async function getPublishReview(eventId: number): Promise<PublishReview> {
  return (await api.get(`${BASE}/${eventId}/publish-review`, { noCache: true })) as unknown as PublishReview
}

export async function publishRelease(
  eventId: number, body: PublishReleaseBody,
): Promise<PublishReleaseResult> {
  return (await api.post(`${BASE}/${eventId}/releases`, body)) as unknown as PublishReleaseResult
}

export async function duplicateEvent(
  eventId: number,
  body: { name: string; slug?: string | null },
): Promise<EventOut> {
  return (await api.post(`${BASE}/${eventId}/duplicate`, body)) as unknown as EventOut
}
