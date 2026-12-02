import standApi from './api'
import type { StandLayout, StandZone } from '@/types/stand'

export interface LayoutCreatePayload {
  name: string
  rows: number
  cols: number
  row_direction?: StandLayout['row_direction']
  col_direction?: StandLayout['col_direction']
  row_label_style?: StandLayout['row_label_style']
  col_label_style?: StandLayout['col_label_style']
  row_label_prefix?: string
  col_label_prefix?: string
  seat_aspect_ratio?: number
  order_index?: number
}

export type LayoutUpdatePayload = Partial<Omit<LayoutCreatePayload, 'rows' | 'cols'>>

export async function listLayouts(projectId: number): Promise<StandLayout[]> {
  return (await standApi.get(
    `/projects/${projectId}/layouts`,
  )) as unknown as StandLayout[]
}

export async function createLayout(
  projectId: number,
  payload: LayoutCreatePayload,
): Promise<StandLayout> {
  return (await standApi.post(
    `/projects/${projectId}/layouts`,
    payload,
  )) as unknown as StandLayout
}

export async function getLayout(layoutId: number): Promise<StandLayout> {
  return (await standApi.get(`/layouts/${layoutId}`)) as unknown as StandLayout
}

export async function updateLayout(
  layoutId: number,
  payload: LayoutUpdatePayload,
): Promise<StandLayout> {
  return (await standApi.patch(`/layouts/${layoutId}`, payload)) as unknown as StandLayout
}

export async function resizeLayout(
  layoutId: number,
  payload: { rows: number; cols: number },
): Promise<StandLayout> {
  return (await standApi.post(
    `/layouts/${layoutId}/resize`,
    payload,
  )) as unknown as StandLayout
}

export async function setBlockedSeats(
  layoutId: number,
  seats: Array<{ row: number; col: number }>,
): Promise<StandLayout> {
  return (await standApi.patch(
    `/layouts/${layoutId}/blocked-seats`,
    { seats },
  )) as unknown as StandLayout
}

export async function deleteLayout(layoutId: number): Promise<void> {
  await standApi.delete(`/layouts/${layoutId}`)
}

export async function listZones(layoutId: number): Promise<StandZone[]> {
  return (await standApi.get(
    `/layouts/${layoutId}/zones`,
  )) as unknown as StandZone[]
}

export async function createZone(
  layoutId: number,
  payload: {
    name: string
    cells?: Array<{ row: number; col: number }>
    color_hex?: string | null
    order_index?: number
  },
): Promise<StandZone> {
  return (await standApi.post(
    `/layouts/${layoutId}/zones`,
    payload,
  )) as unknown as StandZone
}

export async function updateZone(
  zoneId: number,
  payload: Partial<{
    name: string
    cells: Array<{ row: number; col: number }>
    color_hex: string | null
    order_index: number
  }>,
): Promise<StandZone> {
  return (await standApi.patch(`/zones/${zoneId}`, payload)) as unknown as StandZone
}

export async function deleteZone(zoneId: number): Promise<void> {
  await standApi.delete(`/zones/${zoneId}`)
}
