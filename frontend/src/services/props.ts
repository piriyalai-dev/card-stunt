import api from './api'
import type { Prop, PropCreate, PropUpdate } from '@/types/domain'

const EVENT_BASE = (eventId: number) => `/api/v1/events/${eventId}/props`
const BASE = '/api/v1/props'

export async function listProps(eventId: number): Promise<Prop[]> {
  return (await api.get(EVENT_BASE(eventId))) as unknown as Prop[]
}

export async function createProp(eventId: number, body: PropCreate): Promise<Prop> {
  return (await api.post(EVENT_BASE(eventId), body)) as unknown as Prop
}

export async function updateProp(propId: number, body: PropUpdate): Promise<Prop> {
  return (await api.patch(`${BASE}/${propId}`, body)) as unknown as Prop
}

export async function deleteProp(propId: number, replacementPropId?: number | null): Promise<void> {
  await api.request({
    method: 'delete',
    url: `${BASE}/${propId}`,
    data: { replacement_prop_id: replacementPropId ?? null },
  })
}

export async function reorderProps(eventId: number, order: number[]): Promise<void> {
  await api.patch(`${EVENT_BASE(eventId)}/reorder`, { order })
}
