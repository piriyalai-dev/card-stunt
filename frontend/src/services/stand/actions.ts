import standApi from './api'
import type { StandAction } from '@/types/stand'

export interface ActionCreatePayload {
  name: string
  icon?: string | null
  description?: string | null
  order_index?: number
}

export type ActionUpdatePayload = Partial<ActionCreatePayload>

export async function listActions(projectId: number): Promise<StandAction[]> {
  return (await standApi.get(
    `/projects/${projectId}/actions`,
  )) as unknown as StandAction[]
}

export async function createAction(
  projectId: number,
  payload: ActionCreatePayload,
): Promise<StandAction> {
  return (await standApi.post(
    `/projects/${projectId}/actions`,
    payload,
  )) as unknown as StandAction
}

export async function updateAction(
  actionId: number,
  payload: ActionUpdatePayload,
): Promise<StandAction> {
  return (await standApi.patch(
    `/actions/${actionId}`,
    payload,
  )) as unknown as StandAction
}

export async function deleteAction(actionId: number): Promise<void> {
  await standApi.delete(`/actions/${actionId}`)
}
