import { createApp, nextTick } from 'vue'
import { createPinia, setActivePinia } from 'pinia'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { createMemoryHistory, createRouter } from 'vue-router'

import StandView from '@/views/stand/StandView.vue'
import { useAuthStore } from '@/stores/auth'
import { syncSharedProject } from '@/composables/stand/useRehearsalWorkspace'
import type { StandLayout, StandProject } from '@/types/stand'
import type { Dashboard, SongResponse } from '@/services/stand/rehearsal'

const getProjectMock = vi.fn<() => Promise<StandProject>>()
const listLayoutsMock = vi.fn<() => Promise<StandLayout[]>>()
const createZoneMock = vi.fn<() => Promise<unknown>>()
const deleteZoneMock = vi.fn<() => Promise<void>>()
const setBlockedSeatsMock = vi.fn<() => Promise<StandLayout>>()
const fetchDashboardMock = vi.fn<() => Promise<Dashboard>>()
const fetchSongMock = vi.fn<() => Promise<SongResponse>>()
const saveEquipmentMock = vi.fn<() => Promise<number>>()

vi.mock('@/services/stand/projects', () => ({
  getProject: (...args: unknown[]) => getProjectMock(...(args as [])),
}))
vi.mock('@/services/stand/layouts', () => ({
  listLayouts: (...args: unknown[]) => listLayoutsMock(...(args as [])),
  createLayout: vi.fn<() => Promise<StandLayout>>(),
  createZone: (...args: unknown[]) => createZoneMock(...(args as [])),
  updateZone: vi.fn<() => Promise<unknown>>(),
  deleteZone: (...args: unknown[]) => deleteZoneMock(...(args as [])),
  setBlockedSeats: (...args: unknown[]) => setBlockedSeatsMock(...(args as [])),
}))
vi.mock('@/services/stand/rehearsal', async (importOriginal) => {
  const orig = await importOriginal<typeof import('@/services/stand/rehearsal')>()
  return {
    ...orig,
    fetchDashboard: (...args: unknown[]) => fetchDashboardMock(...(args as [])),
    fetchSong: (...args: unknown[]) => fetchSongMock(...(args as [])),
    saveEquipment: (...args: unknown[]) => saveEquipmentMock(...(args as [])),
  }
})

const baseProject: StandProject = {
  id: 10,
  name: 'สีเขียว',
  slug: 'house-10',
  house_name: null,
  color_hex: '#15803d',
  academic_year: '2569',
  lifecycle: 'rehearsal',
  celebration_message: null,
  watermark_enabled: true,
  viewer_access_start: null,
  viewer_access_end: null,
  version: 1,
  created_at: '2026-01-01T00:00:00Z',
  updated_at: '2026-01-01T00:00:00Z',
  song_count: 1,
  frame_count: 2,
  my_role: 'head',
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
  blocked_seats: [{ row: 1, col: 1 }],
  order_index: 0,
  created_at: '2026-01-01T00:00:00Z',
  updated_at: '2026-01-01T00:00:00Z',
}

const baseDashboard: Dashboard = {
  version: 5,
  equipment_version: 7,
  zones_version: 2,
  equipment: {
    items: {
      เพลท: { kind: 'สองหน้า', states: { หน้า: '#00ff00', หลัง: '#ffffff' } },
    },
    seats: {
      '0,0': [{ item: 'เพลท', hand: 'ซ้าย' }],
    },
  },
  songs: [
    {
      id: 1,
      title: 'เพลงเปิด',
      version: 2,
      overview_enabled: false,
      published: true,
      has_unpublished_changes: true,
      show_code: '01',
    },
  ],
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
  zones: [{ id: 50, name: 'แถวหน้า', cells: [{ row: 0, col: 0 }], color_hex: '#2563eb' }],
}

const baseSong: SongResponse = {
  id: 1,
  version: 2,
  issues: [],
  frames: [{ '0,0': '#00ff00' }, { '0,0': '#ffffff' }],
  sheet: {
    title: 'เพลงเปิด',
    bpm: 120,
    meter: '4/4',
    lyrics: [],
    cues: [
      {
        signal: 'เริ่ม',
        kind: 'นับ',
        beats: 4,
        line: null,
        highlight: '',
        moves: { '0,0': [{ action: 'ยก', hand: 'ซ้าย', item: 'เพลท', state: 'หน้า' }] },
        targets: {},
      },
      {
        signal: 'พลิก',
        kind: 'นับ',
        beats: 4,
        line: null,
        highlight: '',
        moves: { '0,0': [{ action: 'พลิก', hand: 'ซ้าย', item: 'เพลท', state: 'หลัง' }] },
        targets: {},
      },
    ],
  },
}

async function flushUi(): Promise<void> {
  for (let i = 0; i < 6; i += 1) {
    await Promise.resolve()
    await nextTick()
  }
}

let activeUnmount: (() => void) | null = null

async function mountStandView(initialPath = '/stand/10/stand') {
  const pinia = createPinia()
  setActivePinia(pinia)
  const auth = useAuthStore()
  auth.setUser({
    id: 1,
    username: 'head1',
    role: 'admin',
    display_name: 'หัวหน้า',
    is_admin: true,
    permissions: [],
    must_change_password: false,
  })

  const router = createRouter({
    history: createMemoryHistory(),
    routes: [
      { path: '/stand/:projectId/stand', name: 'stand-stand', component: StandView },
      { path: '/stand/:projectId/live', name: 'stand-live', component: { template: '<div />' } },
      { path: '/stand/:projectId/songs', name: 'stand-songs', component: { template: '<div />' } },
      { path: '/stand/:projectId/badges', name: 'stand-badges', component: { template: '<div />' } },
      {
        path: '/stand/:projectId/analytics',
        name: 'stand-analytics',
        component: { template: '<div />' },
      },
      {
        path: '/stand/:projectId/settings',
        name: 'stand-settings',
        component: { template: '<div />' },
      },
      {
        path: '/stand/:projectId/studio/:songId',
        name: 'stand-studio',
        component: { template: '<div />' },
      },
    ],
  })
  await router.push(initialPath)
  await router.isReady()

  const host = document.createElement('div')
  document.body.appendChild(host)
  const app = createApp(StandView)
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

describe('StandView — Overview Dashboard & Separated Operational Modes', () => {
  beforeEach(() => {
    syncSharedProject(null)
    vi.clearAllMocks()

    getProjectMock.mockResolvedValue(baseProject)
    listLayoutsMock.mockResolvedValue([baseLayout])
    fetchDashboardMock.mockResolvedValue(baseDashboard)
    fetchSongMock.mockResolvedValue(baseSong)
    saveEquipmentMock.mockResolvedValue(8)
    createZoneMock.mockResolvedValue({ id: 51, name: 'ปีกขวา', cells: [], color_hex: '#2563eb' })
    deleteZoneMock.mockResolvedValue(undefined)
    setBlockedSeatsMock.mockResolvedValue({ ...baseLayout, blocked_seats: [] })
  })

  afterEach(() => {
    activeUnmount?.()
    activeUnmount = null
  })

  it('renders actionable overview dashboard and checklist without full editable grid by default', async () => {
    const host = await mountStandView()
    const text = host.textContent ?? ''
    expect(text).toContain('ภาพรวมงาน')
    expect(text).toContain('ขั้นตอนถัดไปที่แนะนำ')
    expect(text).toContain('รายการเตรียมความพร้อม')
    expect(text).toContain('1 / 1 เพลง')
    expect(text).toContain('1 เพลงมีร่างใหม่')
    expect(text).toContain('1 / 3 ที่นั่ง')
    expect(text).toContain('ปิดกั้น 1 ที่นั่ง')
    expect(text).toContain('คลังมี 1 ชนิดอุปกรณ์')
    expect(host.querySelector('button.rsg-seat')).toBeNull()
    const liveLink = host.querySelector<HTMLAnchorElement>('a[href*="/stand/10/live"]')
    expect(liveLink).not.toBeNull()
    expect(liveLink?.textContent ?? '').toContain('คุมซ้อมสด')
    expect(liveLink?.getAttribute('href')).toContain('layoutId=101')
  })

  it('renders dedicated rehearsal mode with playback and NOW/NEXT cues when ?mode=preview', async () => {
    const host = await mountStandView('/stand/10/stand?mode=preview')
    const text = host.textContent ?? ''
    expect(text).toContain('ตรวจสอบและซ้อม')
    expect(text).toContain('ฉบับเผยแพร่ (ทางการ)')
    expect(text).toContain('ฉบับร่าง (ตรวจสอบ)')
    expect(fetchSongMock).toHaveBeenCalledWith(101, 1)
    expect(text).toContain('คิว 1 / 2')
    findButton(host, '▶ เล่น').click()
    await flushUi()
    expect(host.textContent ?? '').toContain('⏸ หยุด')
  })

  it('paints equipment using equipment_version in ?mode=equipment', async () => {
    const host = await mountStandView('/stand/10/stand?mode=equipment')

    const seatA1 = Array.from(host.querySelectorAll<HTMLButtonElement>('button.rsg-seat')).find((b) =>
      (b.textContent ?? '').includes('A1'),
    )!
    seatA1.dispatchEvent(new Event('pointerdown', { bubbles: true, cancelable: true }))
    await flushUi()

    findButton(host, 'แจกให้ที่เลือก').click()
    await flushUi()

    expect(saveEquipmentMock).toHaveBeenCalledTimes(1)
    expect(saveEquipmentMock).toHaveBeenCalledWith(101, 7, expect.any(Object))
  })

  it('supports zone create/delete, blocked seats toggle, and surfaces API errors in ?mode=zones', async () => {
    const host = await mountStandView('/stand/10/stand?mode=zones')
    expect(host.textContent ?? '').toContain('ผังแสตน โซน & ที่นั่งปิดกั้น')

    const blockedSeatBtn = host.querySelector<HTMLButtonElement>('button.rsg-seat--blocked')!
    expect(blockedSeatBtn.disabled).toBe(false)
    blockedSeatBtn.dispatchEvent(new Event('pointerdown', { bubbles: true, cancelable: true }))
    await flushUi()

    findButton(host, 'ปลดบล็อกที่นั่งที่เลือก').click()
    await flushUi()
    expect(setBlockedSeatsMock).toHaveBeenCalledWith(101, [])

    const nameInput = host.querySelector<HTMLInputElement>('input[placeholder*="โซนหน้า"]')!
    nameInput.value = 'ปีกขวา'
    nameInput.dispatchEvent(new Event('input', { bubbles: true }))
    await flushUi()

    findButton(host, 'สร้างโซน').click()
    await flushUi()
    expect(createZoneMock).toHaveBeenCalledWith(101, expect.objectContaining({ name: 'ปีกขวา' }))

    deleteZoneMock.mockRejectedValueOnce(new Error('ERR-STAND-ZONE-IN-USE: โซนถูกใช้อยู่ในเพลง'))
    const delBtn = host.querySelector<HTMLButtonElement>('button[aria-label="ลบโซน แถวหน้า"]')!
    delBtn.click()
    await flushUi()
    expect(host.textContent ?? '').toContain('ERR-STAND-ZONE-IN-USE')
  })
})
