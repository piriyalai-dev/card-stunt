import api from './api'
import type {
  PositionCreate,
  PositionMemberOut,
  PositionOut,
  PositionStateOut,
  PositionSwapResult,
  PositionUpdate,
} from '@/types/domain'

const BASE = '/api/v1'

/** รายการตำแหน่ง global (ไม่ผูก event) */
export async function listPositions(): Promise<PositionOut[]> {
  return (await api.get(`${BASE}/positions`, { noCache: true })) as unknown as PositionOut[]
}

/** รายการตำแหน่ง + จำนวนสมาชิกของ event */
export async function listEventPositions(eventId: number): Promise<PositionOut[]> {
  return (await api.get(`${BASE}/events/${eventId}/positions`, {
    noCache: true,
  })) as unknown as PositionOut[]
}

export async function createPosition(body: PositionCreate): Promise<PositionOut> {
  return (await api.post(`${BASE}/positions`, body)) as unknown as PositionOut
}

export async function updatePosition(positionId: number, body: PositionUpdate): Promise<PositionOut> {
  return (await api.patch(`${BASE}/positions/${positionId}`, body)) as unknown as PositionOut
}

export async function deletePosition(positionId: number): Promise<void> {
  await api.delete(`${BASE}/positions/${positionId}`)
}

/** assignments + seated ของ event (ใช้ merge กับรายชื่อ PIRIvoice) */
export async function fetchPositionState(eventId: number): Promise<PositionStateOut> {
  return (await api.get(`${BASE}/events/${eventId}/positions/state`, {
    noCache: true,
  })) as unknown as PositionStateOut
}

export async function listPositionMembers(
  eventId: number,
  positionId: number,
  q?: string,
): Promise<PositionMemberOut[]> {
  return (await api.get(`${BASE}/events/${eventId}/positions/${positionId}/members`, {
    params: q ? { q } : undefined,
    noCache: true,
  })) as unknown as PositionMemberOut[]
}

export async function addPositionMember(
  eventId: number,
  positionId: number,
  pirivoiceUserId: number,
): Promise<PositionMemberOut> {
  return (await api.post(`${BASE}/events/${eventId}/positions/${positionId}/members`, {
    pirivoice_user_id: pirivoiceUserId,
  })) as unknown as PositionMemberOut
}

export async function removePositionMember(
  eventId: number,
  positionId: number,
  pirivoiceUserId: number,
): Promise<void> {
  await api.delete(
    `${BASE}/events/${eventId}/positions/${positionId}/members/${pirivoiceUserId}`,
  )
}

/** replace ตำแหน่งของนักเรียน 1 คน (หลายตำแหน่งได้) */
export async function setStudentPositions(
  eventId: number,
  pirivoiceUserId: number,
  positionIds: number[],
): Promise<{ pirivoice_user_id: number; position_ids: number[] }> {
  return (await api.put(`${BASE}/events/${eventId}/students/${pirivoiceUserId}/positions`, {
    position_ids: positionIds,
  })) as unknown as { pirivoice_user_id: number; position_ids: number[] }
}

/** สลับคนสำรอง ↔ คนขึ้นนั่ง */
export async function swapReserveSeated(
  eventId: number,
  seatedUserId: number,
  reserveUserId: number,
): Promise<PositionSwapResult> {
  return (await api.post(`${BASE}/events/${eventId}/positions/swap`, {
    seated_user_id: seatedUserId,
    reserve_user_id: reserveUserId,
  })) as unknown as PositionSwapResult
}

/** สร้าง Excel (ชีตสรุป + ชีตต่อห้อง) — คืน Blob */
export async function exportPositionsXlsx(
  eventId: number,
  level: string,
  fields: string[],
): Promise<Blob> {
  return (await api.post(
    `${BASE}/events/${eventId}/positions/export`,
    { level, fields },
    { responseType: 'blob', noCache: true },
  )) as unknown as Blob
}

export async function exportSeatChecklistXlsx(eventId: number, standId: number): Promise<Blob> {
  return (await api.post(
    `${BASE}/events/${eventId}/positions/export-seat-checklist`,
    null,
    { params: { stand_id: standId }, responseType: 'blob', noCache: true },
  )) as unknown as Blob
}
