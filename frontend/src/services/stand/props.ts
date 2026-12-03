import standApi from './api'
import type { StandProp } from '@/types/stand'

export interface PropCreatePayload {
  name: string
  short?: string | null
  color_hex?: string | null
  icon?: string | null
  kind: string
  hold_type: 'single' | 'pair'
  is_default?: boolean
  order_index?: number
}

export type PropUpdatePayload = Partial<Omit<PropCreatePayload, 'name'>> & {
  name?: string
}

export async function listProps(projectId: number): Promise<StandProp[]> {
  return (await standApi.get(`/projects/${projectId}/props`)) as unknown as StandProp[]
}

export async function createProp(
  projectId: number,
  payload: PropCreatePayload,
): Promise<StandProp> {
  return (await standApi.post(
    `/projects/${projectId}/props`,
    payload,
  )) as unknown as StandProp
}

export async function updateProp(
  propId: number,
  payload: PropUpdatePayload,
): Promise<StandProp> {
  return (await standApi.patch(`/props/${propId}`, payload)) as unknown as StandProp
}

export async function deleteProp(
  propId: number,
  replacementPropId?: number | null,
): Promise<void> {
  await standApi.delete(`/props/${propId}`, {
    data: replacementPropId ? { replacement_prop_id: replacementPropId } : {},
  })
}
