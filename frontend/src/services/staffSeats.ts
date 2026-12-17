import api from './api'
import { getEvent } from './events'
import type { AdminSeatView } from '@/types/public'

const BASE = '/api/v1/events'

export interface RowSummary {
  row_index: number
  row_label: string
  total_seats: number
  blocked_count: number
  assigned_count: number
}

export interface RowSeatRoster {
  id: number
  pirivoice_user_id: number | null
  student_code: string | null
  student_name: string
  classroom: string | null
  note: string | null
}

export interface RowSeat {
  col_index: number
  seat_label: string
  is_blocked: boolean
  roster: RowSeatRoster | null
}

export interface AssignSeatResult {
  row_index: number
  col_index: number
  stand_id: number
  roster: RowSeatRoster | null
}

export interface ColSummary {
  col_index: number
  col_label: string
  total_seats: number
  blocked_count: number
  assigned_count: number
}

export interface ColSeat {
  row_index: number
  seat_label: string
  is_blocked: boolean
  roster: RowSeatRoster | null
}

export async function fetchRowsSummary(eventId: number, standId: number): Promise<RowSummary[]> {
  return (await api.get(`${BASE}/${eventId}/stands/${standId}/rows-summary`)) as unknown as RowSummary[]
}

export async function fetchRowSeats(eventId: number, standId: number, rowIndex: number): Promise<RowSeat[]> {
  return (await api.get(`${BASE}/${eventId}/stands/${standId}/rows/${rowIndex}`)) as unknown as RowSeat[]
}

export async function fetchColsSummary(eventId: number, standId: number): Promise<ColSummary[]> {
  return (await api.get(`${BASE}/${eventId}/stands/${standId}/cols-summary`, { noCache: true })) as unknown as ColSummary[]
}

export async function fetchColSeats(eventId: number, standId: number, colIndex: number): Promise<ColSeat[]> {
  return (await api.get(`${BASE}/${eventId}/stands/${standId}/cols/${colIndex}`, { noCache: true })) as unknown as ColSeat[]
}

/** Read fresh seat inputs between matching event versions, never across a write. */
export async function readSeatSnapshot<T>(eventId: number, read: () => Promise<T>) {
  const ev = await getEvent(eventId, true)
  const data = await read()
  if ((await getEvent(eventId, true)).version !== ev.version) {
    throw new Error('ข้อมูลที่นั่งเปลี่ยนระหว่างโหลด กรุณาลองใหม่')
  }
  return { ev, data }
}

export async function fetchVersionedColumn(eventId: number, standId: number, colIndex: number) {
  const { ev, data } = await readSeatSnapshot(eventId, () => fetchColSeats(eventId, standId, colIndex))
  return { seats: data, version: ev.version }
}

export async function assignSeat(
  eventId: number,
  standId: number,
  rowIndex: number,
  colIndex: number,
  body: {
    pirivoice_user_id: number
    conflict_mode?: 'reject' | 'move' | 'swap'
    note?: string | null
    /** roster id ที่คาดว่าจะอยู่ที่นั่งเป้าหมาย (null = คาดว่าว่าง) */
    expected_occupant_roster_id?: number | null
    /** events.version ที่ผู้ใช้เห็นก่อนยืนยัน */
    expected_version?: number
  },
): Promise<AssignSeatResult> {
  return (await api.put(`${BASE}/${eventId}/stands/${standId}/seats/${rowIndex}/${colIndex}`, body)) as unknown as AssignSeatResult
}

export async function unassignSeat(
  eventId: number,
  standId: number,
  rowIndex: number,
  colIndex: number,
  opts: { expected_occupant_roster_id: number; expected_version: number },
): Promise<void> {
  await api.delete(
    `${BASE}/${eventId}/stands/${standId}/seats/${rowIndex}/${colIndex}`,
    { params: opts },
  )
}

export async function fetchAdminSeatView(
  eventId: number,
  standId: number,
  rowIndex: number,
  colIndex: number,
  includeUnpublished = false,
): Promise<AdminSeatView> {
  return (await api.get(`${BASE}/${eventId}/stands/${standId}/seats/${rowIndex}/${colIndex}/viewer`, {
    params: { include_unpublished: includeUnpublished },
  })) as unknown as AdminSeatView
}
