import api from './api'
import type { PirivoiceUserSearchItem, UserOut, UserRole } from '@/types/domain'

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

/** Pre-provision user จาก PIRIvoice + ตั้ง role (admin/designer/staff) */
export async function provisionUser(pirivoice_user_id: number, role: UserRole): Promise<UserOut> {
  return (await api.post('/api/v1/users/from-pirivoice', { pirivoice_user_id, role })) as unknown as UserOut
}
