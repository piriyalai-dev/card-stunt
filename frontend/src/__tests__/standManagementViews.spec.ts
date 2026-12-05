import { createApp, nextTick, type Component } from 'vue'
import { createPinia, setActivePinia } from 'pinia'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { createMemoryHistory, createRouter } from 'vue-router'

import AnalyticsView from '@/views/stand/AnalyticsView.vue'
import BadgesView from '@/views/stand/BadgesView.vue'
import SettingsView from '@/views/stand/SettingsView.vue'
import { useAuthStore } from '@/stores/auth'
import { syncSharedProject } from '@/composables/stand/useRehearsalWorkspace'
import type { StandLayout, StandLifecycle, StandMemberRole, StandProject } from '@/types/stand'
import type { Dashboard, GreenImportResult, SwapHistoryPage } from '@/services/stand/rehearsal'

const getProjectMock = vi.fn<() => Promise<StandProject>>()
const updateProjectMock = vi.fn<(...args: unknown[]) => Promise<StandProject>>()
const listLayoutsMock = vi.fn<() => Promise<StandLayout[]>>()
const fetchDashboardMock = vi.fn<() => Promise<Dashboard>>()
const saveEquipmentMock = vi.fn<(...args: unknown[]) => Promise<number>>()
const fetchSwapHistoryMock = vi.fn<(...args: unknown[]) => Promise<SwapHistoryPage>>()
const importGreenBundleMock = vi.fn<(...args: unknown[]) => Promise<GreenImportResult>>()
const qrToDataUrlMock = vi.fn<(text: string, opts?: unknown) => Promise<string>>()

vi.mock('qrcode', () => ({
  default: {
    toDataURL: (text: string, opts?: unknown) => qrToDataUrlMock(text, opts),
  },
}))
vi.mock('@/services/stand/projects', () => ({
  getProject: (...args: unknown[]) => getProjectMock(...(args as [])),
  updateProject: (...args: unknown[]) => updateProjectMock(...args),
  addMember: vi.fn<() => Promise<unknown>>(),
}))
vi.mock('@/services/stand/layouts', () => ({
  listLayouts: (...args: unknown[]) => listLayoutsMock(...(args as [])),
  createLayout: vi.fn<() => Promise<StandLayout>>(),
}))
vi.mock('@/services/stand/rehearsal', async (importOriginal) => {
  const orig = await importOriginal<typeof import('@/services/stand/rehearsal')>()
  return {
    ...orig,
    fetchDashboard: (...args: unknown[]) => fetchDashboardMock(...(args as [])),
    saveEquipment: (...args: unknown[]) => saveEquipmentMock(...args),
    fetchSwapHistory: (...args: unknown[]) => fetchSwapHistoryMock(...args),
    importGreenBundle: (...args: unknown[]) => importGreenBundleMock(...args),
    assignSeat: vi.fn<() => Promise<{ assigned: boolean }>>(),
    unassignSeat: vi.fn<() => Promise<{ unassigned: boolean }>>(),
    swapSeats: vi.fn<() => Promise<{ swapped: boolean; batch_id: number }>>(),
    bulkImportRoster: vi.fn<() => Promise<{ imported: number }>>(),
  }
})

function makeProject(
  lifecycle: StandLifecycle = 'rehearsal',
  myRole: StandMemberRole = 'head',
): StandProject {
  return {
    id: 10,
    name: 'สีเขียว',
    slug: 'house-10',
    house_name: null,
    color_hex: '#15803d',
    academic_year: '2569',
    lifecycle,
    celebration_message: null,
    watermark_enabled: true,
    viewer_access_start: null,
    viewer_access_end: null,
    version: 1,
    created_at: '2026-01-01T00:00:00Z',
    updated_at: '2026-01-01T00:00:00Z',
    song_count: 1,
    frame_count: 1,
    my_role: myRole,
  }
}

const baseLayout: StandLayout = {
  id: 101,
  project_id: 10,
  name: 'Main',
  rows: 2,
  cols: 2,
  row_direction: 'bottom_to_top',
  col_direction: 'left_to_right',
  row_label_style: 'numeric',
  col_label_style: 'alpha',
  row_label_prefix: '',
  col_label_prefix: '',
  seat_aspect_ratio: 1,
  blocked_seats: [],
  order_index: 0,
  created_at: '2026-01-01T00:00:00Z',
  updated_at: '2026-01-01T00:00:00Z',
}

const baseDashboard: Dashboard = {
  version: 4,
  equipment_version: 9,
  zones_version: 1,
  equipment: {
    items: {
      เพลท: { kind: 'สองหน้า', states: { หน้า: '#00ff00', หลัง: '#ffffff' } },
      พู่: { kind: 'หน้าเดียว', states: { ถือ: '#ffff00' } },
    },
    seats: {
      '0,0': [{ item: 'เพลท', hand: 'ซ้าย' }],
      '0,1': [{ item: 'เพลท', hand: 'ซ้าย' }],
      '1,0': [{ item: 'เพลท', hand: 'ซ้าย' }],
    },
  },
  songs: [],
  roster: [
    {
      id: 1,
      fullname: 'สมชาย ใจดี',
      nickname: 'ชาย',
      student_code: '67001',
      row_index: 0,
      col_index: 0,
    },
  ],
  zones: [],
}

async function flushUi(): Promise<void> {
  for (let i = 0; i < 6; i += 1) {
    await Promise.resolve()
    await nextTick()
  }
}

let activeUnmount: (() => void) | null = null

async function mountView(
  viewComponent: Component,
  routePath: string,
  opts?: { isAdmin?: boolean },
) {
  const pinia = createPinia()
  setActivePinia(pinia)
  const auth = useAuthStore()
  auth.setUser({
    id: 1,
    username: 'user1',
    role: opts?.isAdmin === false ? 'staff' : 'admin',
    display_name: 'ผู้ใช้',
    is_admin: opts?.isAdmin ?? true,
    permissions: [],
    must_change_password: false,
  })

  const router = createRouter({
    history: createMemoryHistory(),
    routes: [
      { path: '/stand/:projectId/analytics', name: 'stand-analytics', component: AnalyticsView },
      { path: '/stand/:projectId/badges', name: 'stand-badges', component: BadgesView },
      { path: '/stand/:projectId/settings', name: 'stand-settings', component: SettingsView },
    ],
  })
  await router.push(routePath)
  await router.isReady()

  const host = document.createElement('div')
  document.body.appendChild(host)
  const app = createApp(viewComponent)
  app.use(pinia)
  app.use(router)
  app.mount(host)
  activeUnmount = () => {
    app.unmount()
    host.remove()
  }
  await flushUi()
  return host
}

function findButton(host: HTMLElement, textPart: string): HTMLButtonElement {
  const btn = Array.from(host.querySelectorAll('button')).find((b) =>
    (b.textContent ?? '').includes(textPart),
  )
  if (!btn) throw new Error(`Button containing "${textPart}" not found`)
  return btn
}

describe('Phase 2F Management Views — Analytics, Badges, Settings', () => {
  beforeEach(() => {
    syncSharedProject(null)
    vi.clearAllMocks()

    getProjectMock.mockResolvedValue(makeProject('rehearsal', 'head'))
    listLayoutsMock.mockResolvedValue([baseLayout])
    fetchDashboardMock.mockResolvedValue(baseDashboard)
    saveEquipmentMock.mockResolvedValue(10)
    qrToDataUrlMock.mockResolvedValue('data:image/png;base64,FAKEQR')
    fetchSwapHistoryMock.mockResolvedValue({
      items: [
        {
          batch_id: 21,
          reason: 'ปรับความสูง',
          actor_name: 'พี่เอ',
          created_at: '2026-01-03T08:00:00Z',
          moves: [
            {
              roster_member_id: 1,
              fullname: 'สมชาย ใจดี',
              nickname: 'ชาย',
              to_row: 0,
              to_col: 1,
              to_seat: '0,1',
            },
          ],
        },
      ],
      next_cursor: 20,
    })
    importGreenBundleMock.mockResolvedValue({
      songs: 2,
      new_songs: 1,
      cues: 3,
      seats: 0,
      deleted_song_exists: [{ song_id: 9, title: 'เพลงในถังขยะ', show_code: '05' }],
    })
  })

  afterEach(() => {
    activeUnmount?.()
    activeUnmount = null
  })

  it('AnalyticsView manages equipment catalog CRUD, blocks in-use delete, and calculates Buffer % with Math.ceil', async () => {
    const host = await mountView(AnalyticsView, '/stand/10/analytics')

    // 3 seats hold เพลท; default 10% buffer -> ceil(3 * 1.1) = 4 (+1)
    expect(host.textContent ?? '').toContain('4 ชิ้น')
    expect(host.textContent ?? '').toContain('ใช้งานจริง 3 ชิ้น · เผื่อสำรอง +1 ชิ้น')

    // Change buffer to 0% -> ceil(3 * 1.0) = 3; change to 25% -> ceil(3 * 1.25) = 4
    const bufNum = host.querySelector<HTMLInputElement>('input[aria-label="เปอร์เซ็นต์เผื่อสำรอง"]')!
    bufNum.value = '0'
    bufNum.dispatchEvent(new Event('input', { bubbles: true }))
    await flushUi()
    expect(host.textContent ?? '').toContain('ใช้งานจริง 3 ชิ้น · เผื่อสำรอง +0 ชิ้น')

    bufNum.value = '25'
    bufNum.dispatchEvent(new Event('input', { bubbles: true }))
    await flushUi()
    expect(host.textContent ?? '').toContain('ใช้งานจริง 3 ชิ้น · เผื่อสำรอง +1 ชิ้น')

    // Deleting in-use item "เพลท" is blocked with Thai error
    host.querySelector<HTMLButtonElement>('button[aria-label="ลบอุปกรณ์ เพลท"]')!.click()
    await flushUi()
    expect(host.textContent ?? '').toContain('ยังมีที่นั่งถือ "เพลท" อยู่')
    expect(saveEquipmentMock).not.toHaveBeenCalled()

    // Deleting unused item "พู่" calls saveEquipment with equipment_version=9
    host.querySelector<HTMLButtonElement>('button[aria-label="ลบอุปกรณ์ พู่"]')!.click()
    await flushUi()
    expect(saveEquipmentMock).toHaveBeenCalledWith(101, 9, expect.any(Object))

    // Creating new equipment item saves via saveEquipment
    const nameInput = host.querySelector<HTMLInputElement>('input[placeholder*="เพลทเขียว-ขาว"]')!
    nameInput.value = 'ธงโบก'
    nameInput.dispatchEvent(new Event('input', { bubbles: true }))
    findButton(host, 'บันทึกชนิดอุปกรณ์').click()
    await flushUi()
    expect(saveEquipmentMock).toHaveBeenCalledTimes(2)
  })

  it('BadgesView loads swap-history with cursor pagination, generates PII-free /stand/e/{slug} QR, and gates staff role', async () => {
    // 1. Head role sees full controls, swap history, cursor load-more, and PII-free QR
    const host = await mountView(BadgesView, '/stand/10/badges', { isAdmin: true })
    expect(fetchSwapHistoryMock).toHaveBeenCalledWith(101, { limit: 20, cursor: undefined })
    expect(host.textContent ?? '').toContain('ปรับความสูง')
    expect(host.textContent ?? '').toContain('พี่เอ')

    // QR URL must strictly be /stand/e/house-10 without query token or PII
    expect(qrToDataUrlMock).toHaveBeenCalledWith(
      expect.stringMatching(/\/stand\/e\/house-10$/),
      expect.any(Object),
    )
    const calledQrUrl = qrToDataUrlMock.mock.calls[0]![0]
    expect(calledQrUrl).not.toContain('?')
    expect(calledQrUrl).not.toContain('67001')

    // Cursor pagination loads page 2
    fetchSwapHistoryMock.mockResolvedValueOnce({
      items: [
        {
          batch_id: 19,
          reason: 'สลับรอบแรก',
          actor_name: 'พี่บี',
          created_at: '2026-01-02T08:00:00Z',
          moves: [],
        },
      ],
      next_cursor: null,
    })
    findButton(host, 'โหลดประวัติเพิ่มเติม').click()
    await flushUi()
    expect(fetchSwapHistoryMock).toHaveBeenLastCalledWith(101, { limit: 20, cursor: 20 })
    expect(host.textContent ?? '').toContain('สลับรอบแรก')

    activeUnmount?.()
    activeUnmount = null

    // 2. Staff role cannot see roster assignment/swap/unassign controls
    syncSharedProject(null)
    getProjectMock.mockResolvedValue(makeProject('rehearsal', 'staff'))
    const staffHost = await mountView(BadgesView, '/stand/10/badges', { isAdmin: false })
    expect(staffHost.textContent ?? '').not.toContain('บันทึกที่นั่ง')
    expect(staffHost.textContent ?? '').not.toContain('นำเข้ารายชื่อจาก CSV')
    expect(staffHost.textContent ?? '').toContain('ประวัติการสลับที่นั่ง')
    expect(staffHost.textContent ?? '').toContain('พิมพ์ป้าย A4')
  })

  it.each<{ lifecycle: StandLifecycle; expectedLabels: string[] }>([
    { lifecycle: 'preparation', expectedLabels: ['เปิดช่วงทบทวน (ซ้อม)'] },
    { lifecycle: 'rehearsal', expectedLabels: ['ปิดช่วงทบทวน (ล็อก)'] },
    {
      lifecycle: 'lockdown',
      expectedLabels: ['เปิดช่วงทบทวนอีกครั้ง (ซ้อม)', 'เปิดโหมดหลังจบงาน (Showcase)'],
    },
    { lifecycle: 'showcase', expectedLabels: ['กลับสู่ช่วงซ้อม'] },
  ])(
    'SettingsView renders only legal LIFECYCLE_ALLOWED buttons for $lifecycle (never preparation)',
    async ({ lifecycle, expectedLabels }) => {
      getProjectMock.mockResolvedValue(makeProject(lifecycle, 'head'))
      const host = await mountView(SettingsView, '/stand/10/settings')
      const text = host.textContent ?? ''
      expect(text).not.toContain('กลับไปเตรียมงาน')
      for (const lbl of expectedLabels) {
        expect(text).toContain(lbl)
      }
    },
  )

  it('SettingsView reports deleted_song_exists collision warning on Green import', async () => {
    const host = await mountView(SettingsView, '/stand/10/settings')
    findButton(host, '1. ตรวจข้อมูล (Dry-run)').click()
    await flushUi()
    expect(host.textContent ?? '').toContain('พบเพลงที่อยู่ในถังขยะชนกับชุดนำเข้า')
    expect(host.textContent ?? '').toContain('[05] เพลงในถังขยะ')
  })
})
