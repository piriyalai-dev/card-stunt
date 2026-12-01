// 🗺️ แผนที่เมนูฝั่ง admin — ที่เดียวที่ประกาศ "มีอะไรในเมนูบ้าง"
// การกรองสิทธิ์ (hasPermission) อยู่ที่ DashboardLayout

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
  // หน้างาน (stands / palettes / stunts / live / exports / settings) ผูกกับ event
  // ⇒ อยู่ใน Bottom Nav / Sidebar ของ EventWorkspaceLayout ไม่ใช่เมนูถาวร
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
        key: 'houses',
        label: 'จัดการคณะสี',
        icon: 'bi-flag',
        to: { name: 'admin-houses' },
        permission: 'MANAGE_EVENTS',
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
  'event-overview': 'ภาพรวมงาน',
  'event-stands': 'ตั้งค่าแสตน',
  'event-palettes': 'ชุดสี',
  'event-stunts': 'ฉาก (Stunts)',
  'event-sections': 'ใบเพลง (Sections)',
  'event-props': 'คลังอุปกรณ์ (Props)',
  'event-actions': 'คลังท่าทาง (Actions)',
  'event-analytics': 'วิเคราะห์ & โลจิสติกส์',
  'event-conductor': 'คุมแสตน (Conductor)',
  'section-studio': 'Timeline Studio',
  'event-live': 'คิวสดวันแข่ง',
  'event-exports': 'รายชื่อ & Export',
  'event-settings': 'ตั้งค่างาน',
  'stunt-studio': 'Pixel Studio',
  'stunt-convert': 'แปลงรูปเป็นพิกเซล',
  'admin-users': 'จัดการผู้ใช้',
  'admin-audit': 'บันทึกการใช้งาน',
  'admin-houses': 'จัดการคณะสี',
}
