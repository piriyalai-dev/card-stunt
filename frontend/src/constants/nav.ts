// 🗺️ แผนที่เมนูฝั่ง admin — ที่เดียวที่ประกาศ "มีอะไรในเมนูบ้าง"
// การกรองสิทธิ์ (hasPermission) อยู่ที่ MainLayout

export interface NavItem {
  key: string
  label: string
  icon: string
  to: { name: string }
  permission?: string
}

export interface NavGroup {
  key: string
  label: string
  items: NavItem[]
}

export const NAV_GROUPS: NavGroup[] = [
  {
    key: 'overview',
    label: 'ภาพรวม',
    items: [
      { key: 'home', label: 'แดชบอร์ด', icon: 'bi-grid-1x2', to: { name: 'admin-home' } },
    ],
  },
  // หน้างาน (stands / palettes / stunts) ผูกกับ event ⇒ อยู่ในแท็บของ EventWorkspace
  // ไม่ใช่เมนูถาวร · กลุ่ม "ควบคุม" (live / rosters) จะมา Phase 5
  {
    key: 'system',
    label: 'ระบบ',
    items: [
      {
        key: 'users',
        label: 'จัดการผู้ใช้',
        icon: 'bi-people',
        to: { name: 'admin-users' },
        permission: 'MANAGE_USERS',
      },
      {
        key: 'staff-seats',
        label: 'จัดการที่นั่งแสตน',
        icon: 'bi-person-check',
        to: { name: 'staff-seats' },
        permission: 'VIEW_ROSTERS',
      },
      {
        key: 'audit',
        label: 'บันทึกการใช้งาน',
        icon: 'bi-clock-history',
        to: { name: 'admin-audit' },
        permission: 'VIEW_AUDIT_LOG',
      },
    ],
  },
]

/** ชื่อหน้าสำหรับหัวแถบ — route ใหม่ต้องเพิ่มชื่อที่นี่ */
export const routeTitles: Record<string, string> = {
  'admin-home': 'แดชบอร์ด',
  'staff-seats': 'จัดการที่นั่งแสตน',
  'staff-seat-assign': 'ลงชื่อที่นั่ง',
  'event-overview': 'ภาพรวมงาน',
  'event-stands': 'ตั้งค่าแสตน',
  'event-palettes': 'ชุดสี',
  'event-stunts': 'ฉาก (Stunts)',
  'event-live': 'คิวสดวันแข่ง',
  'event-exports': 'รายชื่อ & Export',
  'stunt-studio': 'Pixel Studio',
  'stunt-convert': 'แปลงรูปเป็นพิกเซล',
  'admin-users': 'จัดการผู้ใช้',
  'admin-audit': 'บันทึกการใช้งาน',
}
