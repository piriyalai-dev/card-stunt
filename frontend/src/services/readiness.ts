import type { AxiosResponse } from 'axios'
import api from './api'
import type { EventReadiness } from '@/types/presence'

export interface ReadinessResult {
  data: EventReadiness | null
  notModified: boolean
  etag: string | null
}

/**
 * GET readiness พร้อม ETag — 304 = ข้อมูลไม่เปลี่ยน (service ต้องเห็น status เอง
 * จึงใช้ `rawResponse` ซึ่ง interceptor จะไม่ unwrap `response.data`).
 */
export async function fetchReadiness(
  eventId: number,
  etag: string | null,
  signal?: AbortSignal,
): Promise<ReadinessResult> {
  const headers: Record<string, string> = {}
  if (etag) headers['If-None-Match'] = etag
  const response = (await api.get(`/api/v1/events/${eventId}/readiness`, {
    noCache: true,
    rawResponse: true,
    headers,
    signal,
    validateStatus: (status) => status === 200 || status === 304,
  })) as unknown as AxiosResponse<EventReadiness>

  if (response.status === 304) return { data: null, notModified: true, etag }
  return {
    data: response.data,
    notModified: false,
    etag: response.headers.etag ?? null,
  }
}

export interface ReadinessSnapshot {
  data: EventReadiness | null
  /** เวลาที่ poll สำเร็จล่าสุด (200 หรือ 304) — ใช้ตัดสินความสดของ dashboard */
  receivedAt: number
}

/** On-demand pulse — ให้ generator ส่ง probe รอบถัดไป (ไม่ bypass budget) */
export async function pulseReadiness(eventId: number): Promise<void> {
  await api.post(`/api/v1/events/${eventId}/presence/pulse`)
}

/** 304 = คงข้อมูลเดิม แต่ถือว่า poll สำเร็จ (freshness ของ dashboard ไม่ตก) */
export function mergeReadiness(
  previous: ReadinessSnapshot,
  result: ReadinessResult,
  now: number,
): ReadinessSnapshot {
  if (result.notModified) return { data: previous.data, receivedAt: now }
  return { data: result.data, receivedAt: now }
}
