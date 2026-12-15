import api from './api'
import type {
  AttendanceDetail,
  AttendanceNetworkHistory,
  AttendanceRound,
  AttendanceRounds,
} from '@/types/attendance'

function roundsPath(eventId: number): string {
  return `/api/v1/events/${eventId}/attendance/rounds`
}

export function fetchAttendanceRounds(
  eventId: number, before: number | null = null, signal?: AbortSignal,
): Promise<AttendanceRounds> {
  return api.get(roundsPath(eventId), { noCache: true, params: { before }, signal })
}

export function fetchAttendanceRound(
  eventId: number, roundId: number, signal?: AbortSignal,
): Promise<AttendanceDetail> {
  return api.get(`${roundsPath(eventId)}/${roundId}`, { noCache: true, signal })
}

export function startAttendanceRound(eventId: number): Promise<AttendanceRound> {
  return api.post(roundsPath(eventId))
}

export function stopAttendanceRound(eventId: number, roundId: number): Promise<AttendanceRound> {
  return api.post(`${roundsPath(eventId)}/${roundId}/stop`)
}

export async function deleteAttendanceRound(eventId: number, roundId: number): Promise<void> {
  await api.delete(`${roundsPath(eventId)}/${roundId}`)
}

export function fetchAttendanceNetwork(
  eventId: number, roundId: number, rosterId: number, before: number | null, signal: AbortSignal,
): Promise<AttendanceNetworkHistory> {
  return api.get(`${roundsPath(eventId)}/${roundId}/members/${rosterId}/network`, {
    noCache: true, params: { before }, signal,
  })
}

export function downloadAttendanceExcel(eventId: number, roundId: number): Promise<Blob> {
  return api.get(`${roundsPath(eventId)}/${roundId}/export`, {
    responseType: 'blob', noCache: true,
  })
}
