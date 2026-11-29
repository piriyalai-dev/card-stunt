import api from './api'

export interface EventMember {
  id: number
  username: string
  display_name: string | null
  role: string
  pirivoice_user_id: number
  member_role: 'designer' | 'staff'
}

export async function listMembers(eventId: number): Promise<EventMember[]> {
  return (await api.get(`/api/v1/events/${eventId}/members`)) as unknown as EventMember[]
}

export async function addMember(
  eventId: number,
  pirivoice_user_id: number,
  role: 'designer' | 'staff',
): Promise<EventMember> {
  return (await api.post(`/api/v1/events/${eventId}/members`, { pirivoice_user_id, role })) as unknown as EventMember
}

export async function removeMember(eventId: number, userId: number): Promise<void> {
  await api.delete(`/api/v1/events/${eventId}/members/${userId}`)
}
