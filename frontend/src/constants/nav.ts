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
      { key: 'home', label: 'งานทั้งหมด', icon: 'bi-grid-1x2', to: { name: 'admin-home' } },
    ],
  },
  // หน้างาน (stands / palettes / stunts / roster / live / seat-viewer / exports / settings) ผูกกับ event
  // ⇒ อยู่ใน Bottom Nav / Sidebar ของ EventWorkspaceLayout ไม่ใช่เมนูถาวร
  {
    key: 'system',
    label: 'ข้อมูลกลางและระบบ',
    items: [
      {
        key: 'positions',
        label: 'ตำแหน่ง & ทะเบียนนักเรียน',
        icon: 'bi-tags',
        to: { name: 'admin-positions' },
        permission: 'VIEW_ROSTERS',
      },
      {
        key: 'shirt-sizes',
        label: 'ชุดไซส์เสื้อ',
        icon: 'bi-rulers',
        to: { name: 'admin-shirt-sizes' },
        permission: 'VIEW_ROSTERS',
      },
      {
        key: 'users',
        label: 'จัดการผู้ใช้',
        icon: 'bi-people',
        to: { name: 'admin-users' },
        permission: 'MANAGE_USERS',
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
  'admin-home': 'งานทั้งหมด',
  'staff-seats': 'จัดการที่นั่งแสตน',
  'staff-seat-assign': 'ลงชื่อที่นั่ง',
  'admin-students': 'ทะเบียนนักเรียนรายห้อง',
  'admin-positions': 'ตำแหน่ง & ทะเบียนนักเรียน',
  'admin-shirt-sizes': 'ชุดไซส์เสื้อ',
  'admin-positions-export': 'Export ตำแหน่ง',
  'event-overview': 'ภาพรวมงาน',
  'event-stands': 'ตั้งค่าแสตน',
  'event-palettes': 'ชุดสี',
  'event-stunts': 'ฉาก (Stunts)',
  'event-roster': 'ที่นั่ง & รายชื่อ',
  'event-live': 'คิวสดวันแข่ง',
  'event-attendance': 'เช็กชื่อนักเรียน',
  'event-attendance-round': 'รายละเอียดรอบเช็กชื่อ',
  'event-readiness': 'ตรวจความพร้อมนักเรียน',
  'event-seat-viewer': 'ดูโพยรายที่นั่ง',
  'event-stadium': 'พรีวิว 3D',
  'event-exports': 'ส่งออกไฟล์',
  'event-settings': 'ตั้งค่างาน',
  'stunt-studio': 'Pixel Studio',
  'stunt-convert': 'แปลงรูปเป็นพิกเซล',
  'admin-users': 'จัดการผู้ใช้',
  'admin-audit': 'บันทึกการใช้งาน',
}
