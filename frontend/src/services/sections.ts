import api from './api'
import type { SectionCreate, SectionOut, SectionUpdate } from '@/types/domain'

const EVENT_BASE = (eventId: number) => `/api/v1/events/${eventId}/sections`
const BASE = '/api/v1/sections'

export async function listSections(eventId: number): Promise<SectionOut[]> {
  return (await api.get(EVENT_BASE(eventId))) as unknown as SectionOut[]
}

export async function getSection(sectionId: number): Promise<SectionOut> {
  return (await api.get(`${BASE}/${sectionId}`)) as unknown as SectionOut
}

export async function createSection(eventId: number, body: SectionCreate): Promise<SectionOut> {
  return (await api.post(EVENT_BASE(eventId), body)) as unknown as SectionOut
}

export async function updateSection(sectionId: number, body: SectionUpdate): Promise<SectionOut> {
  return (await api.patch(`${BASE}/${sectionId}`, body)) as unknown as SectionOut
}

export async function deleteSection(sectionId: number): Promise<void> {
  await api.delete(`${BASE}/${sectionId}`)
}

export async function reorderSections(eventId: number, order: number[]): Promise<void> {
  await api.patch(`${EVENT_BASE(eventId)}/reorder`, { order })
}

export async function uploadAudio(sectionId: number, file: File): Promise<SectionOut> {
  const fd = new FormData()
  fd.append('file', file)
  return (await api.post(`${BASE}/${sectionId}/audio`, fd, {
    headers: { 'Content-Type': 'multipart/form-data' },
  })) as unknown as SectionOut
}

export async function getAudioUrl(sectionId: number): Promise<{ audio_url: string | null }> {
  return (await api.get(`${BASE}/${sectionId}/audio-url`)) as unknown as { audio_url: string | null }
}
