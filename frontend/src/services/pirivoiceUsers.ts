import api from './api'
import type {
  PirivoiceGrade,
  PirivoiceUserSearchItem,
  UserOut,
  UserRole,
} from '@/types/domain'

/** ค้นผู้ใช้ PIRIvoice (search proxy) — scope students|all */
export async function searchPirivoiceUsers(
  q: string,
  scope: 'students' | 'all' = 'students',
  limit = 15,
): Promise<PirivoiceUserSearchItem[]> {
  const res = await api.get('/api/v1/pirivoice-users/search', {
    params: { q, scope, limit },
  })
  return (res as unknown as { items: PirivoiceUserSearchItem[] }).items
}

/** ระดับชั้นที่มีนักเรียน active ปีปัจจุบัน (จาก PIRIvoice) */
export async function listLevels(): Promise<string[]> {
  const res = await api.get('/api/v1/pirivoice-users/levels')
  return (res as unknown as { levels: string[] }).levels
}

/** ห้อง + รายชื่อนักเรียนของระดับชั้น (จาก PIRIvoice) */
export async function listGrade(level: string): Promise<PirivoiceGrade> {
  return (await api.get('/api/v1/pirivoice-users/grade', {
    params: { level },
  })) as unknown as PirivoiceGrade
}

/** Pre-provision user จาก PIRIvoice + ตั้ง role (admin/designer/staff) */
export async function provisionUser(pirivoice_user_id: number, role: UserRole): Promise<UserOut> {
  return (await api.post('/api/v1/users/from-pirivoice', { pirivoice_user_id, role })) as unknown as UserOut
}
