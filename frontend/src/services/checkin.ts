import api from './api'

const BASE = '/api/v1'

export type RoomStatus = 'present' | 'absent' | 'leave' | 'activity'
export type SeatResultValue = 'found' | 'recheck' | 'missing'
export type CoverageStatus = 'waiting' | 'confirmed' | 'cancelled' | 'released'
export type CheckinRoundMode = 'standard' | 'reserve_only'

export interface CheckinSummary {
  can_summarize: boolean
  complete: boolean
  blockers: string[]
  result_blockers: string[]
  workflow_blockers: string[]
  room_totals: Record<'present' | 'absent' | 'leave' | 'activity' | 'unchecked', number>
  required_seats: number
  found_real: number
  missing_real: number
  on_stand: number
  must_assign: number
  waiting_arrival: number
  already_replaced: number
  reserves_free: number
  net_shortage: number
  released: boolean
  rooms_total: number
  rooms_submitted: number
  rows_total: number
  rows_submitted: number
  people_total: number
  people_checked: number
  reserves_present: number
  reserves_total: number
}

export interface CheckinRoomResult {
  status: RoomStatus | null
  activity: string | null
  revision: number
  reason: string | null
  recorded_at: string | null
  actor_name: string | null
}

export interface CheckinPerson {
  key: string
  name: string
  room: string
  seat_id: number | null
  is_reserve: boolean
  reserve_zone: string | null
  user_id: number | null
  student_no?: number | null
  room_revision?: number
  room_result: CheckinRoomResult | null
  active_seat_key: string | null
  active_coverage_status: CoverageStatus | null
}

export interface CheckinCoverage {
  id: string
  substitute_key: string
  substitute_name: string
  substitute_room: string | null
  status: CoverageStatus
  version: number
  assigned_by: number
  assigned_by_name: string | null
  assigned_at: string
  confirmed_by: number | null
  confirmed_by_name: string | null
  confirmed_at: string | null
}

export interface CheckinSeat {
  key: string
  label: string
  stand_id: number
  stand_name: string
  row_index: number
  col_index: number
  row_label: string
  col_label: string
  row_key: string
  col_key: string
  zone: string
  required: boolean
  owner_key: string | null
  owner_name: string | null
  owner_room: string
  owner_room_status: RoomStatus | null
  seat_result: SeatResultValue | null
  seat_revision: number
  seat_reason: string | null
  seat_recorded_at: string | null
  seat_actor_name: string | null
  coverage: CheckinCoverage | null
}

export interface CheckinRoom {
  key: string
  submitted: boolean
  submitted_at: string | null
  counts: Record<'present' | 'absent' | 'leave' | 'activity' | 'unchecked', number>
  total: number
}

export interface CheckinRow {
  key: string
  stand_id: number
  stand_name: string
  col_index: number
  col_label: string
  row_index: number
  row_label: string
  label: string
  total: number
  required: number
  counts: Record<'found' | 'missing' | 'recheck' | 'none', number>
  submitted: boolean
  submitted_at: string | null
}

export interface CheckinReserve {
  key: string
  name: string
  room: string
  room_status: RoomStatus | null
  present: boolean
  seat_id: number | null
  active_seat_key: string | null
  active_seat_label: string | null
  active_status: CoverageStatus | null
  available: boolean
}

export interface CheckinConflict {
  seat_key: string
  label: string
  stand_id: number
  row_index: number
  col_index: number
  owner_key: string
  owner_name: string | null
  room: string
  room_status: RoomStatus
  seat_result: SeatResultValue
  type: 'conflict'
}

export interface CheckinHistoryItem {
  id: number
  type: string
  seat_label: string | null
  person_key: string | null
  seat_key: string | null
  actor_name: string | null
  reason: string | null
  old_value: unknown
  new_value: unknown
  coverage_id: string | null
  created_at: string
}

export interface CheckinCoverageHistory {
  id: string
  seat_key: string
  label: string
  owner_name: string | null
  substitute_key: string
  substitute_name: string | null
  status: CoverageStatus
  version: number
  assigned_by_name: string | null
  assigned_at: string
  confirmed_by_name: string | null
  confirmed_at: string | null
  ended_by_name: string | null
  ended_at: string | null
  end_reason: string | null
}

export interface CheckinRoundInfo {
  id: number
  event_id: number
  field_run_id: string | null
  name: string
  state: 'draft' | 'open' | 'closed'
  mode: CheckinRoundMode
  period_key: string
  version: number
  created_by: number
  created_at: string
  opened_at: string | null
  released_at: string | null
  closed_at: string | null
  released_by: number | null
  closed_by: number | null
  meta: {
    stand_count?: number
    rosters?: number
    reserves?: number
    physical_seats?: number
    unowned_seats?: number
    warnings?: Array<{ code: string; message: string; count?: number; ref?: string }>
  }
}

export interface CheckinAccess {
  event: boolean
  rooms: string[]
  rows: string[]
  can_release_round: boolean
  can_manage_coverage: boolean
  scope_keys: Array<{ kind: string; scope_key: string; can_release: boolean }>
}

export interface CheckinRoundDetail {
  round: CheckinRoundInfo
  access: CheckinAccess
  people: CheckinPerson[]
  seats: CheckinSeat[]
  rooms: CheckinRoom[]
  rows: CheckinRow[]
  reserve_pool: CheckinReserve[]
  conflicts: CheckinConflict[]
  coverages: CheckinCoverageHistory[]
  history: CheckinHistoryItem[]
  summary: CheckinSummary | null
}

export interface CheckinRoundListItem {
  id: number
  event_id: number
  field_run_id: string | null
  name: string
  state: 'draft' | 'open' | 'closed'
  mode: CheckinRoundMode
  period_key: string
  version: number
  created_by: number
  created_by_name: string | null
  created_at: string
  opened_at: string | null
  released_at: string | null
  closed_at: string | null
  summary: CheckinSummary | null
}

export function newRequestId(): string {
  if (typeof crypto !== 'undefined' && typeof crypto.randomUUID === 'function') {
    return crypto.randomUUID()
  }
  return 'xxxxxxxx-xxxx-4xxx-yxxx-xxxxxxxxxxxx'.replace(/[xy]/g, (c) => {
    const r = (Math.random() * 16) | 0
    const v = c === 'x' ? r : (r & 0x3) | 0x8
    return v.toString(16)
  })
}

export async function listCheckinRounds(eventId: number): Promise<CheckinRoundListItem[]> {
  return (await api.get(`${BASE}/events/${eventId}/checkin/rounds`, {
    noCache: true,
  })) as unknown as CheckinRoundListItem[]
}

export async function createCheckinRound(
  eventId: number,
  name: string,
  mode: CheckinRoundMode = 'standard',
): Promise<{ id: number; name: string; warnings: Array<{ code: string; message: string }> }> {
  return (await api.post(`${BASE}/events/${eventId}/checkin/rounds`, { name, mode })) as unknown as {
    id: number
    name: string
    warnings: Array<{ code: string; message: string }>
  }
}

export async function getCheckinRound(
  eventId: number,
  roundId: number,
): Promise<CheckinRoundDetail> {
  return (await api.get(`${BASE}/events/${eventId}/checkin/rounds/${roundId}`, {
    noCache: true,
  })) as unknown as CheckinRoundDetail
}

export async function syncCheckinRoomRoster(eventId: number, roundId: number): Promise<{
  added: number
  reopened_rooms: number
}> {
  return (await api.post(`${BASE}/events/${eventId}/checkin/rounds/${roundId}/sync-room-roster`)) as unknown as {
    added: number
    reopened_rooms: number
  }
}

export async function openCheckinRound(eventId: number, roundId: number): Promise<void> {
  await api.post(`${BASE}/events/${eventId}/checkin/rounds/${roundId}/open`)
}

export async function releaseCheckinRound(eventId: number, roundId: number): Promise<void> {
  await api.post(`${BASE}/events/${eventId}/checkin/rounds/${roundId}/release`)
}

export async function skipCheckinRound(
  eventId: number,
  roundId: number,
  requestId: string,
): Promise<void> {
  await api.post(`${BASE}/events/${eventId}/checkin/rounds/${roundId}/skip-checkin`, {
    request_id: requestId,
  })
}

export async function closeCheckinRound(eventId: number, roundId: number): Promise<void> {
  await api.post(`${BASE}/events/${eventId}/checkin/rounds/${roundId}/close`)
}

export async function deleteCheckinRound(eventId: number, roundId: number): Promise<void> {
  await api.delete(`${BASE}/events/${eventId}/checkin/rounds/${roundId}`)
}

export interface CheckinScopeRow {
  user_id: number
  kind: 'event' | 'room' | 'row'
  scope_key: string
  can_release: boolean
  granted_by: number
  username: string | null
  display_name: string | null
}

export interface CheckinStaffOption {
  id: number
  username: string
  display_name: string | null
  role: string
}

export interface CheckinScopeList {
  scopes: CheckinScopeRow[]
  staff: CheckinStaffOption[]
}

export async function grantCheckinScope(
  eventId: number,
  roundId: number,
  body: { user_id: number; kind: 'event' | 'room' | 'row'; scope_key: string; can_release: boolean },
): Promise<void> {
  await api.post(`${BASE}/events/${eventId}/checkin/rounds/${roundId}/scopes`, body)
}

export async function listCheckinScopes(eventId: number, roundId: number): Promise<CheckinScopeList> {
  return (await api.get(
    `${BASE}/events/${eventId}/checkin/rounds/${roundId}/scopes`,
  )) as unknown as CheckinScopeList
}

export async function revokeCheckinScope(
  eventId: number,
  roundId: number,
  params: { user_id: number; kind: 'event' | 'room' | 'row'; scope_key: string },
): Promise<void> {
  await api.delete(`${BASE}/events/${eventId}/checkin/rounds/${roundId}/scopes`, { params })
}

export async function recordRoomResult(
  eventId: number,
  roundId: number,
  body: {
    person_key: string
    status: RoomStatus | 'unchecked'
    activity?: string | null
    expected_revision: number
    offline_replay?: boolean
    request_id: string
    reason?: string | null
  },
): Promise<{ revision: number }> {
  return (await api.post(
    `${BASE}/events/${eventId}/checkin/rounds/${roundId}/results/room`,
    body,
  )) as unknown as { revision: number }
}

export async function recordSeatResult(
  eventId: number,
  roundId: number,
  body: {
    seat_key: string
    result: SeatResultValue | 'unchecked'
    expected_revision: number
    offline_replay?: boolean
    request_id: string
    reason?: string | null
  },
): Promise<{ revision: number }> {
  return (await api.post(
    `${BASE}/events/${eventId}/checkin/rounds/${roundId}/results/seat`,
    body,
  )) as unknown as { revision: number }
}

export async function submitCheckinScope(
  eventId: number,
  roundId: number,
  body: { kind: 'room' | 'row'; scope_key: string; action: 'submit' | 'unlock'; request_id: string },
): Promise<{ submitted: boolean; submitted_at: string | null }> {
  return (await api.post(
    `${BASE}/events/${eventId}/checkin/rounds/${roundId}/submissions`,
    body,
  )) as unknown as { submitted: boolean; submitted_at: string | null }
}

export async function assignCheckinCoverage(
  eventId: number,
  roundId: number,
  body: { seat_key: string; substitute_key: string; expected_version: number; request_id: string },
): Promise<{ id: string }> {
  return (await api.post(
    `${BASE}/events/${eventId}/checkin/rounds/${roundId}/coverages`,
    body,
  )) as unknown as { id: string }
}

export async function transitionCheckinCoverage(
  eventId: number,
  roundId: number,
  coverageId: string,
  body: {
    action: 'confirm' | 'cancel' | 'release'
    expected_version: number
    request_id: string
    reason?: string | null
  },
): Promise<void> {
  await api.post(
    `${BASE}/events/${eventId}/checkin/rounds/${roundId}/coverages/${coverageId}/transition`,
    body,
  )
}

export async function returnCheckinOwner(
  eventId: number,
  roundId: number,
  body: {
    seat_key: string
    expected_revision: number
    expected_version: number
    request_id: string
    reason?: string | null
  },
): Promise<{ revision: number }> {
  return (await api.post(
    `${BASE}/events/${eventId}/checkin/rounds/${roundId}/return-owner`,
    body,
  )) as unknown as { revision: number }
}
