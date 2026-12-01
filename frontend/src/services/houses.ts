import api from './api'
import type { House, HouseMember, HouseRole } from '@/types/domain'

const BASE = '/api/v1/houses'

export async function listHouses(): Promise<House[]> {
  return (await api.get(BASE)) as unknown as House[]
}

export async function createHouse(body: { name: string; slug?: string; color_hex?: string | null }): Promise<House> {
  return (await api.post(BASE, body)) as unknown as House
}

export async function updateHouse(
  houseId: number,
  body: { name?: string; slug?: string; color_hex?: string | null },
): Promise<House> {
  return (await api.patch(`${BASE}/${houseId}`, body)) as unknown as House
}

export async function deleteHouse(houseId: number): Promise<void> {
  await api.delete(`${BASE}/${houseId}`)
}

export async function listMembers(houseId: number): Promise<HouseMember[]> {
  return (await api.get(`${BASE}/${houseId}/members`)) as unknown as HouseMember[]
}

export async function addMember(houseId: number, userId: number, role: HouseRole): Promise<HouseMember> {
  return (await api.post(`${BASE}/${houseId}/members`, { user_id: userId, role })) as unknown as HouseMember
}

export async function updateMember(houseId: number, userId: number, role: HouseRole): Promise<HouseMember> {
  return (await api.patch(`${BASE}/${houseId}/members/${userId}`, { role })) as unknown as HouseMember
}

export async function removeMember(houseId: number, userId: number): Promise<void> {
  await api.delete(`${BASE}/${houseId}/members/${userId}`)
}
