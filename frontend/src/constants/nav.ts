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
        key: 'seat-viewer',
        label: 'ดูโพยรายที่นั่ง',
        icon: 'bi-eye',
        to: { name: 'admin-seat-viewer' },
        permission: 'VIEW_STUNTS',
      },
      {
        key: 'students',
        label: 'จัดการนักเรียน',
        icon: 'bi-person-lines-fill',
        to: { name: 'admin-students' },
        permission: 'VIEW_ROSTERS',
      },
      {
        key: 'positions',
        label: 'จัดการตำแหน่ง',
        icon: 'bi-tags',
        to: { name: 'admin-positions' },
        permission: 'VIEW_ROSTERS',
      },
      {
        key: 'positions-export',
        label: 'Export ตำแหน่ง',
        icon: 'bi-file-earmark-excel',
        to: { name: 'admin-positions-export' },
        permission: 'EXPORT',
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
  'admin-seat-viewer': 'ดูโพยรายที่นั่ง',
  'admin-students': 'จัดการนักเรียน',
  'admin-positions': 'จัดการตำแหน่ง',
  'admin-positions-export': 'Export ตำแหน่ง',
  'event-overview': 'ภาพรวมงาน',
  'event-stands': 'ตั้งค่าแสตน',
  'event-palettes': 'ชุดสี',
  'event-stunts': 'ฉาก (Stunts)',
  'event-live': 'คิวสดวันแข่ง',
  'event-exports': 'รายชื่อ & Export',
  'event-settings': 'ตั้งค่างาน',
  'stunt-studio': 'Pixel Studio',
  'stunt-convert': 'แปลงรูปเป็นพิกเซล',
  'admin-users': 'จัดการผู้ใช้',
  'admin-audit': 'บันทึกการใช้งาน',
}
