import api from './api'
import type { BadgeExportRequest } from '@/types/domain'

/** สร้าง PDF ป้ายชื่อ Pixel Crew (A4 แนวนอน, 1 คน/หน้า) — คืน Blob */
export async function exportBadgesPdf(
  eventId: number,
  body: BadgeExportRequest,
): Promise<Blob> {
  return (await api.post(
    `/api/v1/events/${eventId}/badges/pdf`,
    body,
    { responseType: 'blob', noCache: true },
  )) as unknown as Blob
}
