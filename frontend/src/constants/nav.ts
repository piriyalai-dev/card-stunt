import type { RouteMeta } from 'vue-router'

// 🗺️ แผนที่เมนูฝั่ง admin — แหล่งข้อมูลเดียวสำหรับ sidebar / bottom nav / เมนูเพิ่มเติม
// การกรองสิทธิ์ (hasPermission) ใช้ฟังก์ชันชุดเดียวกันทุก viewport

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

export type PermissionChecker = (permission: string) => boolean

export function filterGlobalNavGroups(hasPermission: PermissionChecker): NavGroup[] {
  return NAV_GROUPS.map((group) => ({
    ...group,
    items: group.items.filter((item) => !item.permission || hasPermission(item.permission)),
  })).filter((group) => group.items.length > 0)
}

export type EventSidebarGroupKey = 'root' | 'prepare' | 'design' | 'settings'
export type EventMoreSectionKey = 'documents' | 'settings'

export interface EventNavItem {
  name: string
  desktopLabel: string
  mobileLabel: string
  /** ชื่อเข้าถึงเฉพาะกรณีป้ายสั้นต่างจากชื่อเต็ม (เช่น ที่นั่ง -> คนและที่นั่ง) */
  accessibleLabel?: string
  description?: string
  icon: string
  permission: string | null
  /** ผ่านถ้ามีสิทธิ์ใดก็ได้ในรายการ (ใช้กับ readiness/attendance ที่รับ CONTROL_LIVE หรือ VIEW_ROSTERS) */
  permissionAny?: string[]
  sidebarGroup: EventSidebarGroupKey
  sidebarOrder: number
  bottomNavOrder?: number
  moreSection?: EventMoreSectionKey
  moreOrder?: number
}

export interface EventNavGroup {
  key: EventSidebarGroupKey
  label: string
  items: EventNavItem[]
}

export interface EventMoreSection {
  key: EventMoreSectionKey
  label: string
  items: EventNavItem[]
}

const EVENT_SIDEBAR_GROUP_LABELS: Record<EventSidebarGroupKey, string> = {
  root: '',
  prepare: 'เตรียมผังและสี',
  design: 'ออกแบบและควบคุมโชว์',
  settings: 'เอกสารและตั้งค่า',
}

const EVENT_MORE_SECTION_LABELS: Record<EventMoreSectionKey, string> = {
  documents: 'เอกสารและตรวจโพย',
  settings: 'การตั้งค่าและสนาม',
}

export const EVENT_NAV_ITEMS: EventNavItem[] = [
  {
    name: 'event-overview',
    desktopLabel: 'ภาพรวมกิจกรรม',
    mobileLabel: 'ภาพรวม',
    icon: 'bi-house-door',
    permission: null,
    sidebarGroup: 'root',
    sidebarOrder: 1,
    bottomNavOrder: 1,
  },
  {
    name: 'event-stands',
    desktopLabel: 'ผังแสตนและเพลท 5×5',
    mobileLabel: 'ตั้งค่าแสตน',
    description: 'ขนาดแสตน ช่องปิด และแกนพิกัด',
    icon: 'bi-grid-3x3-gap',
    permission: 'MANAGE_STANDS',
    sidebarGroup: 'prepare',
    sidebarOrder: 1,
    moreSection: 'settings',
    moreOrder: 1,
  },
  {
    name: 'event-palettes',
    desktopLabel: 'ชุดสีแผ่นป้าย Side A / B',
    mobileLabel: 'ชุดสี',
    description: 'สีประจำด้าน A / B และรหัสสี',
    icon: 'bi-palette',
    permission: 'MANAGE_PALETTES',
    sidebarGroup: 'prepare',
    sidebarOrder: 2,
    moreSection: 'documents',
    moreOrder: 3,
  },
  {
    name: 'event-roster',
    desktopLabel: 'จัดที่นั่งและห้องเรียน',
    mobileLabel: 'คนและที่นั่ง',
    accessibleLabel: 'คนและที่นั่ง',
    icon: 'bi-person-check',
    permission: 'VIEW_ROSTERS',
    sidebarGroup: 'prepare',
    sidebarOrder: 3,
    bottomNavOrder: 3,
  },
  {
    name: 'event-stunts',
    desktopLabel: 'ฉากแปรอักษร',
    mobileLabel: 'ฉาก',
    icon: 'bi-easel2',
    permission: 'MANAGE_STUNTS',
    sidebarGroup: 'design',
    sidebarOrder: 1,
    bottomNavOrder: 2,
  },
  {
    name: 'event-live',
    desktopLabel: 'ควบคุมคิวสด',
    mobileLabel: 'คิวสด',
    icon: 'bi-broadcast',
    permission: 'CONTROL_LIVE',
    sidebarGroup: 'design',
    sidebarOrder: 2,
    bottomNavOrder: 4,
  },
  {
    name: 'event-field',
    desktopLabel: 'งานช่วยเหลือ',
    mobileLabel: 'งานช่วยเหลือ',
    description: 'รับ · โอน · ปิดเรื่องหน้างาน · ผังแสตน',
    icon: 'bi-headset',
    permission: null,
    permissionAny: ['CONTROL_LIVE', 'VIEW_ROSTERS'],
    sidebarGroup: 'design',
    sidebarOrder: 3,
    moreSection: 'settings',
    moreOrder: 5,
  },
  {
    name: 'event-readiness',
    desktopLabel: 'ตรวจความพร้อมนักเรียน',
    mobileLabel: 'การเชื่อมต่อ',
    description: 'ตรวจความพร้อมนักเรียนและสัญญาณสด',
    icon: 'bi-clipboard2-pulse',
    permission: null,
    permissionAny: ['CONTROL_LIVE', 'VIEW_ROSTERS'],
    sidebarGroup: 'design',
    sidebarOrder: 4,
    moreSection: 'settings',
    moreOrder: 2,
  },
  {
    name: 'event-attendance',
    desktopLabel: 'สถิติการเข้าใช้งาน',
    mobileLabel: 'สถิติการเข้าใช้งาน',
    description: 'การเข้าเว็บและผลรอบย้อนหลัง',
    icon: 'bi-clipboard-check',
    permission: null,
    permissionAny: ['CONTROL_LIVE', 'VIEW_ROSTERS'],
    sidebarGroup: 'design',
    sidebarOrder: 5,
    moreSection: 'settings',
    moreOrder: 3,
  },
  {
    name: 'event-seat-viewer',
    desktopLabel: 'ตรวจป้ายรายที่นั่ง',
    mobileLabel: 'ตรวจโพยรายที่นั่ง',
    description: 'ดูอย่างเดียว ไม่กระทบสถิติผู้ชม',
    icon: 'bi-eye',
    permission: 'VIEW_STUNTS',
    sidebarGroup: 'design',
    sidebarOrder: 6,
    moreSection: 'documents',
    moreOrder: 2,
  },
  {
    name: 'event-stadium',
    desktopLabel: 'มุมมองสนาม 3D',
    mobileLabel: 'พรีวิว 3D',
    description: 'จำลองมุมกล้องและคลื่นแสตน',
    icon: 'bi-badge-3d',
    permission: 'VIEW_STUNTS',
    sidebarGroup: 'design',
    sidebarOrder: 7,
    moreSection: 'documents',
    moreOrder: 4,
  },
  {
    name: 'event-exports',
    desktopLabel: 'ส่งออกเอกสาร',
    mobileLabel: 'พิมพ์และส่งออก',
    description: 'ใบโค้ด · รายงาน · ประวัติไฟล์',
    icon: 'bi-file-earmark-arrow-down',
    permission: 'EXPORT',
    sidebarGroup: 'settings',
    sidebarOrder: 1,
    moreSection: 'documents',
    moreOrder: 1,
  },
  {
    name: 'event-settings',
    desktopLabel: 'ตั้งค่ากิจกรรม',
    mobileLabel: 'ตั้งค่างาน',
    description: 'วันงาน สิทธิ์ผู้ชม และความปลอดภัย',
    icon: 'bi-gear',
    permission: 'MANAGE_EVENTS',
    sidebarGroup: 'settings',
    sidebarOrder: 2,
    moreSection: 'settings',
    moreOrder: 4,
  },
]

export function hasEventNavAccess(
  item: Pick<EventNavItem, 'permission' | 'permissionAny'>,
  hasPermission: PermissionChecker,
): boolean {
  if (item.permission && !hasPermission(item.permission)) return false
  if (item.permissionAny?.length && !item.permissionAny.some((perm) => hasPermission(perm))) {
    return false
  }
  return true
}

export function getEventSidebarGroups(hasPermission: PermissionChecker): EventNavGroup[] {
  const order: EventSidebarGroupKey[] = ['root', 'prepare', 'design', 'settings']
  return order
    .map((key) => ({
      key,
      label: EVENT_SIDEBAR_GROUP_LABELS[key],
      items: EVENT_NAV_ITEMS.filter(
        (item) => item.sidebarGroup === key && hasEventNavAccess(item, hasPermission),
      ).sort((a, b) => a.sidebarOrder - b.sidebarOrder),
    }))
    .filter((group) => group.items.length > 0)
}

export function getEventBottomNavItems(
  hasPermission: PermissionChecker,
  role?: string | null,
): EventNavItem[] {
  const items = EVENT_NAV_ITEMS.filter(
    (item) => item.bottomNavOrder !== undefined && hasEventNavAccess(item, hasPermission),
  ).sort((a, b) => (a.bottomNavOrder ?? 0) - (b.bottomNavOrder ?? 0))
  // Staff get direct access to help requests in the second slot. Admin and
  // designer keep the Stunts slot exactly as before.
  if (role === 'staff') {
    const field = EVENT_NAV_ITEMS.find((item) => item.name === 'event-field')
    if (field && hasEventNavAccess(field, hasPermission)) {
      const staffItem: EventNavItem = {
        ...field,
        mobileLabel: 'ขอความช่วยเหลือ',
        accessibleLabel: 'ขอความช่วยเหลือ',
        bottomNavOrder: 2,
      }
      const stuntsIndex = items.findIndex((item) => item.name === 'event-stunts')
      if (stuntsIndex >= 0) items[stuntsIndex] = staffItem
      else items.push(staffItem)
      items.sort((a, b) => (a.bottomNavOrder ?? 0) - (b.bottomNavOrder ?? 0))
    }
  }
  return items
}

export function getEventMoreSections(hasPermission: PermissionChecker): EventMoreSection[] {
  const order: EventMoreSectionKey[] = ['documents', 'settings']
  return order
    .map((key) => ({
      key,
      label: EVENT_MORE_SECTION_LABELS[key],
      items: EVENT_NAV_ITEMS.filter(
        (item) => item.moreSection === key && hasEventNavAccess(item, hasPermission),
      ).sort((a, b) => (a.moreOrder ?? 0) - (b.moreOrder ?? 0)),
    }))
    .filter((section) => section.items.length > 0)
}

export function resolveEventWorkspaceParent(routeName: unknown): string | undefined {
  if (typeof routeName !== 'string') return undefined
  if (routeName === 'event-stunt-upload' || routeName === 'event-stunt-convert') return 'event-stunts'
  if (routeName === 'event-roster-assign') return 'event-roster'
  if (routeName === 'event-attendance-round') return 'event-attendance'
  return routeName
}

const EVENT_MORE_ROUTE_NAMES = new Set(
  EVENT_NAV_ITEMS.filter((item) => item.moreSection !== undefined).map((item) => item.name),
)

export function isEventMoreRoute(routeName: unknown): boolean {
  const parent = resolveEventWorkspaceParent(routeName)
  return parent !== undefined && EVENT_MORE_ROUTE_NAMES.has(parent)
}

export interface EventRouteMeta extends RouteMeta {
  requiresAuth: true
  requiresPermission?: string
  requiresPermissionAny?: string[]
}

export function eventRouteMeta(routeName: string): EventRouteMeta {
  const item = EVENT_NAV_ITEMS.find((entry) => entry.name === routeName)
  if (!item) return { requiresAuth: true }
  return {
    requiresAuth: true,
    ...(item.permission ? { requiresPermission: item.permission } : {}),
    ...(item.permissionAny?.length ? { requiresPermissionAny: [...item.permissionAny] } : {}),
  }
}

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
  'event-field': 'งานช่วยเหลือ',
  'event-attendance': 'สถิติการเข้าใช้งาน',
  'event-checkin': 'เช็กชื่อสนาม',
  'event-checkin-round': 'เช็กชื่อสนาม',
  'event-more': 'เพิ่มเติม',
  'event-attendance-round': 'รายละเอียดรอบสถิติ',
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
