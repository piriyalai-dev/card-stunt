import api from './api'
import type {
  EventShirtSizeState,
  ShirtSizeCreate,
  ShirtSizeOut,
  ShirtSizeSetCreate,
  ShirtSizeSetOut,
  ShirtSizeSetUpdate,
  ShirtSizeSummary,
  ShirtSizeUpdate,
  StudentShirtSizeUpdate,
} from '@/types/domain'

const BASE = '/api/v1'

// ── catalog (global) ───────────────────────────────────────────────

export async function listShirtSizeSets(): Promise<ShirtSizeSetOut[]> {
  return (await api.get(`${BASE}/shirt-size-sets`, {
    noCache: true,
  })) as unknown as ShirtSizeSetOut[]
}

export async function createShirtSizeSet(
  body: ShirtSizeSetCreate,
): Promise<ShirtSizeSetOut> {
  return (await api.post(
    `${BASE}/shirt-size-sets`, body,
  )) as unknown as ShirtSizeSetOut
}

export async function updateShirtSizeSet(
  setId: number,
  body: ShirtSizeSetUpdate,
): Promise<ShirtSizeSetOut> {
  return (await api.patch(
    `${BASE}/shirt-size-sets/${setId}`, body,
  )) as unknown as ShirtSizeSetOut
}

export async function deleteShirtSizeSet(setId: number): Promise<void> {
  await api.delete(`${BASE}/shirt-size-sets/${setId}`)
}

export async function createShirtSize(
  setId: number,
  body: ShirtSizeCreate,
): Promise<ShirtSizeOut> {
  return (await api.post(
    `${BASE}/shirt-size-sets/${setId}/sizes`, body,
  )) as unknown as ShirtSizeOut
}

export async function updateShirtSize(
  sizeId: number,
  body: ShirtSizeUpdate,
): Promise<ShirtSizeOut> {
  return (await api.patch(
    `${BASE}/shirt-sizes/${sizeId}`, body,
  )) as unknown as ShirtSizeOut
}

export async function deleteShirtSize(sizeId: number): Promise<void> {
  await api.delete(`${BASE}/shirt-sizes/${sizeId}`)
}

// ── event-scoped ───────────────────────────────────────────────────

/** ชุดไซส์ที่ event ใช้งาน + entry ทั้งหมด (ใช้ merge กับรายชื่อ PIRIvoice) */
export async function fetchEventShirtSizes(
  eventId: number,
): Promise<EventShirtSizeState> {
  return (await api.get(`${BASE}/events/${eventId}/shirt-sizes`, {
    noCache: true,
  })) as unknown as EventShirtSizeState
}

/** เปลี่ยนชุดไซส์ของ event — clearExisting=true จะล้างไซส์เดิมทั้งหมด */
export async function updateEventShirtSizeSettings(
  eventId: number,
  setId: number,
  clearExisting = false,
): Promise<EventShirtSizeState> {
  return (await api.put(
    `${BASE}/events/${eventId}/shirt-sizes/settings`,
    { set_id: setId, clear_existing: clearExisting },
  )) as unknown as EventShirtSizeState
}

/** ตั้ง/ล้างไซส์ของนักเรียน 1 คน (size_id = null คือล้าง) */
export async function setStudentShirtSize(
  eventId: number,
  body: StudentShirtSizeUpdate,
): Promise<{
  pirivoice_user_id: number | null
  student_code: string | null
  student_name: string
  classroom: string | null
  size_id: number | null
}> {
  return (await api.put(
    `${BASE}/events/${eventId}/shirt-sizes/entry`, body,
  )) as unknown as {
    pirivoice_user_id: number | null
    student_code: string | null
    student_name: string
    classroom: string | null
    size_id: number | null
  }
}

/** สรุปไซส์ทั้งระดับชั้น (เรียก PIRIvoice ฝั่ง backend) */
export async function fetchShirtSizeSummary(
  eventId: number,
  level: string,
): Promise<ShirtSizeSummary> {
  return (await api.get(`${BASE}/events/${eventId}/shirt-sizes/summary`, {
    params: { level },
    noCache: true,
  })) as unknown as ShirtSizeSummary
}

/** Excel ไซส์เสื้อทั้งงาน (1 ชีท = 1 แถวที่นั่ง + สรุปรวม) — คืน Blob */
export async function exportShirtSizesXlsx(eventId: number): Promise<Blob> {
  return (await api.post(
    `${BASE}/events/${eventId}/shirt-sizes/export`,
    {},
    { responseType: 'blob', noCache: true },
  )) as unknown as Blob
}
