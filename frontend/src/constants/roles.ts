import type { UserRole } from '@/types/domain'

/**
 * 🪪 ชื่อไทยของบทบาท — ตรงกับ `backend/config/roles.json`
 * (designer/staff ใช้ชื่อจาก roles.json ไม่ใช่คำทับศัพท์ — จุดเดียวที่ประกาศชื่อจริง)
 */
export const ROLE_LABELS: Record<string, string> = {
  admin: 'แอดมิน',
  designer: 'นักออกแบบ',
  staff: 'สตาฟ',
  student: 'นักเรียน',
}

/** บทบาทที่สร้างผ่านหน้าจัดการผู้ใช้ได้ (student เป็น SSO fallback — ตั้งด้วย admin ไม่ได้) */
export const CREATABLE_ROLES: UserRole[] = ['admin', 'designer', 'staff']

/** คำอธิบายสิทธิ์ 1 บรรทัด — ใช้กับ Radio Card ตอนเพิ่มผู้ใช้ */
export const ROLE_DESCRIPTIONS: Record<UserRole, string> = {
  admin: 'จัดการทุกงาน ผู้ใช้ และระบบ',
  designer: 'สร้าง/แก้ไขแสตน ฉาก ชุดสี ใบเพลง · จัดการรายชื่อ/ที่นั่ง · คุมคิว · ส่งออก',
  staff: 'จัดการรายชื่อ/ที่นั่ง คุมคิวสด และส่งออก',
}

export interface RoleOption {
  value: UserRole
  label: string
  description: string
}

/** ตัวเลือก Role สำหรับฟอร์มเพิ่มผู้ใช้ — ลำดับเดียวกับ backend VALID_ROLES */
export const ROLE_OPTIONS: RoleOption[] = CREATABLE_ROLES.map((value) => ({
  value,
  label: ROLE_LABELS[value] ?? value,
  description: ROLE_DESCRIPTIONS[value],
}))

export function roleLabel(code: string | null | undefined): string {
  if (!code) return ''
  return ROLE_LABELS[code] ?? code
}
