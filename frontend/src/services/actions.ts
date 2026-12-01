import api from './api'
import type { Action, ActionCreate, ActionUpdate } from '@/types/domain'

const EVENT_BASE = (eventId: number) => `/api/v1/events/${eventId}/actions`
const BASE = '/api/v1/actions'

export async function listActions(eventId: number): Promise<Action[]> {
  return (await api.get(EVENT_BASE(eventId))) as unknown as Action[]
}

export async function createAction(eventId: number, body: ActionCreate): Promise<Action> {
  return (await api.post(EVENT_BASE(eventId), body)) as unknown as Action
}

export async function updateAction(actionId: number, body: ActionUpdate): Promise<Action> {
  return (await api.patch(`${BASE}/${actionId}`, body)) as unknown as Action
}

export async function deleteAction(actionId: number): Promise<void> {
  await api.delete(`${BASE}/${actionId}`)
}

export async function reorderActions(eventId: number, order: number[]): Promise<void> {
  await api.patch(`${EVENT_BASE(eventId)}/reorder`, { order })
}
