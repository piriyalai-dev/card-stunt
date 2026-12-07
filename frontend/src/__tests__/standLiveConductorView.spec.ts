import { createApp, nextTick } from 'vue'
import { createPinia, setActivePinia } from 'pinia'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { createMemoryHistory, createRouter } from 'vue-router'

import LiveConductorView from '@/views/stand/LiveConductorView.vue'
import { StandApiError } from '@/services/stand/api'
import type {
  Dashboard,
  LiveState,
  LiveUpdatePayload,
  PublishedReleaseSnapshot,
} from '@/services/stand/rehearsal'
import { useAuthStore } from '@/stores/auth'
import type { StandLayout, StandProject } from '@/types/stand'

const getProjectMock = vi.fn<(id: number) => Promise<StandProject>>()
const listLayoutsMock = vi.fn<(id: number) => Promise<StandLayout[]>>()
const fetchDashboardMock = vi.fn<(lid: number) => Promise<Dashboard>>()
const fetchLiveStateMock = vi.fn<(lid: number) => Promise<LiveState>>()
const updateLiveStateMock = vi.fn<(lid: number, payload: LiveUpdatePayload) => Promise<LiveState>>()
const sendLiveHeartbeatMock = vi.fn<() => Promise<{ ok: boolean; seq: number; heartbeat_at: string }>>()
const fetchPublishedReleaseMock =
  vi.fn<(lid: number, sid: number) => Promise<PublishedReleaseSnapshot>>()

vi.mock('@/services/stand/projects', () => ({
  getProject: (id: number) => getProjectMock(id),
}))
vi.mock('@/services/stand/layouts', () => ({
  listLayouts: (id: number) => listLayoutsMock(id),
}))
vi.mock('@/services/stand/rehearsal', async (importOriginal) => {
  const orig = await importOriginal<typeof import('@/services/stand/rehearsal')>()
  return {
    ...orig,
    fetchDashboard: (lid: number) => fetchDashboardMock(lid),
    fetchLiveState: (lid: number) => fetchLiveStateMock(lid),
    updateLiveState: (lid: number, payload: LiveUpdatePayload) => updateLiveStateMock(lid, payload),
    sendLiveHeartbeat: () => sendLiveHeartbeatMock(),
    fetchPublishedRelease: (lid: number, sid: number) => fetchPublishedReleaseMock(lid, sid),
  }
})

const REL_1 = '11111111-1111-4111-8111-111111111111'

const baseProject: StandProject = {
  id: 10,
  slug: 'house-10',
  name: 'แสตนสีเขียว',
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
  rows: 1,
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
  version: 1,
  equipment_version: 1,
  zones_version: 1,
  patterns_version: 1,
  equipment: { items: {}, seats: {} },
  songs: [
    {
      id: 1,
      title: 'เพลงเปิด',
      version: 2,
      overview_enabled: false,
      published: true,
      has_unpublished_changes: false,
      show_code: '01',
      release_id: REL_1,
    },
  ],
  roster: [],
  zones: [],
}

const baseSnapshot: PublishedReleaseSnapshot = {
  layout_id: 101,
  song_id: 1,
  release_id: REL_1,
  published_version: 2,
  layout_meta: {
    rows: 1,
    cols: 2,
    row_direction: 'bottom_to_top',
    col_direction: 'left_to_right',
    row_label_style: 'numeric',
    col_label_style: 'alpha',
    row_label_prefix: '',
    col_label_prefix: '',
    blocked_seats: [],
  },
  count_in_beats: 4,
  timing_mode: 'integer_beat_v1',
  sheet: {
    title: 'เพลงเปิด (Snapshot)',
    bpm: 120,
    meter: '4/4',
    lyrics: ['พิริยาลัย'],
    cues: [
      { signal: 'เริ่มยก', kind: 'คำร้อง', beats: 4, line: 1, highlight: 'พิริ', moves: {}, targets: {} },
      { signal: 'พลิกกลับ', kind: 'กลอง', beats: 4, line: null, highlight: '', moves: {}, targets: {} },
    ],
  },
  frames: [{ '0,0': '#00ff00' }, { '0,0': '#ffffff' }],
}

const inactiveLive: LiveState = {
  layout_id: 101,
  is_active: false,
  is_stale: false,
  song_id: null,
  release_id: null,
  frame_index: 0,
  mode: 'manual',
  seq: 0,
  controller_id: null,
  controller_name: null,
  heartbeat_at: null,
  updated_at: null,
}

async function flushUi(): Promise<void> {
  for (let i = 0; i < 8; i += 1) {
    await Promise.resolve()
    await nextTick()
  }
}

let activeUnmount: (() => void) | null = null

async function mountLiveView(opts?: { isAdmin?: boolean; userId?: number }) {
  const pinia = createPinia()
  setActivePinia(pinia)
  const auth = useAuthStore()
  auth.setUser({
    id: opts?.userId ?? 77,
    username: 'head1',
    display_name: 'หัวหน้า',
    role: opts?.isAdmin === false ? 'staff' : 'admin',
    is_admin: opts?.isAdmin ?? true,
    permissions: [],
    must_change_password: false,
  })

  const router = createRouter({
    history: createMemoryHistory(),
    routes: [
      { path: '/stand/:projectId/live', name: 'stand-live', component: LiveConductorView },
      { path: '/stand/:projectId/stand', name: 'stand-stand', component: { template: '<div />' } },
      { path: '/stand/:projectId/songs', name: 'stand-songs', component: { template: '<div />' } },
    ],
  })
  await router.push('/stand/10/live?layoutId=101')
  await router.isReady()

  const host = document.createElement('div')
  document.body.appendChild(host)
  const app = createApp(LiveConductorView)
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

describe('LiveConductorView (Subphase 5C)', () => {
  beforeEach(() => {
    vi.clearAllMocks()
    getProjectMock.mockResolvedValue(baseProject)
    listLayoutsMock.mockResolvedValue([baseLayout])
    fetchDashboardMock.mockResolvedValue(baseDashboard)
    fetchLiveStateMock.mockResolvedValue(inactiveLive)
    fetchPublishedReleaseMock.mockResolvedValue(baseSnapshot)
    sendLiveHeartbeatMock.mockResolvedValue({ ok: true, seq: 1, heartbeat_at: '2026-12-06T09:00:30Z' })
    updateLiveStateMock.mockResolvedValue({
      ...inactiveLive,
      is_active: true,
      song_id: 1,
      release_id: REL_1,
      frame_index: 0,
      seq: 1,
      controller_id: 77,
      controller_name: 'หัวหน้า',
    })
  })

  afterEach(() => {
    activeUnmount?.()
    activeUnmount = null
  })

  it('renders under .stand-root .stand-studio-dark with NOW/NEXT from snapshot and supports start/keyboard/count-in', async () => {
    const host = await mountLiveView()
    expect(host.querySelector('.stand-root .stand-studio-dark')).not.toBeNull()
    expect(host.textContent ?? '').toContain('เพลงเปิด (Snapshot)')
    expect(host.textContent ?? '').toContain('เริ่มยก')
    expect(host.textContent ?? '').toContain('พลิกกลับ')
    expect(host.querySelectorAll('button.rsg-seat').length).toBeGreaterThanOrEqual(4)

    // Start live
    findButton(host, 'เริ่มคุมสด').click()
    await flushUi()
    expect(updateLiveStateMock).toHaveBeenCalledWith(
      101,
      expect.objectContaining({ is_active: true, song_id: 1, expected_release_id: REL_1 }),
    )
    expect(host.querySelector('[data-testid="live-status-pill"]')?.textContent ?? '').toContain(
      'กำลังคุมสด',
    )

    // Keyboard ArrowRight steps to cue 2
    window.dispatchEvent(new KeyboardEvent('keydown', { key: 'ArrowRight' }))
    await flushUi()
    expect(host.textContent ?? '').toContain('คิว 2 / 2')

    // Count-in bar renders visual beat numbers
    findButton(host, 'เคาะนับเข้า 1-2-3-4').click()
    await flushUi()
    expect(host.querySelector('[data-testid="live-countin-bar"]')).not.toBeNull()
  })

  it('shows takeover dialog on ERR-STAND-LIVE-CONTROLLED-BY-OTHER and confirms takeover=true', async () => {
    updateLiveStateMock
      .mockRejectedValueOnce(
        new StandApiError('other controller', 409, 'ERR-STAND-LIVE-CONTROLLED-BY-OTHER'),
      )
      .mockResolvedValueOnce({
        ...inactiveLive,
        is_active: true,
        song_id: 1,
        release_id: REL_1,
        seq: 5,
        controller_id: 77,
        controller_name: 'หัวหน้า',
      })
    fetchLiveStateMock
      .mockResolvedValueOnce(inactiveLive)
      .mockResolvedValueOnce({
        ...inactiveLive,
        is_active: true,
        song_id: 1,
        release_id: REL_1,
        seq: 4,
        controller_id: 88,
        controller_name: 'พี่เอ',
      })

    const host = await mountLiveView()
    findButton(host, 'เริ่มคุมสด').click()
    await flushUi()

    expect(host.textContent ?? '').toContain('พี่เอ')
    findButton(host, 'ยืนยันรับช่วงคุมต่อ').click()
    await flushUi()

    expect(updateLiveStateMock).toHaveBeenLastCalledWith(
      101,
      expect.objectContaining({ takeover: true, expected_seq: 4 }),
    )
  })

  it('enforces read-only mode in showcase lifecycle for staff role', async () => {
    getProjectMock.mockResolvedValue({ ...baseProject, lifecycle: 'showcase', my_role: 'staff' })
    const host = await mountLiveView({ isAdmin: false, userId: 55 })

    expect(host.textContent ?? '').toContain('สิทธิ์อ่านอย่างเดียว')
    expect(findButton(host, 'เริ่มคุมสด').disabled).toBe(true)
  })

  it('refreshes project student-access warnings across lockdown, window boundaries, and failed refreshes without lifecycle mutation buttons', async () => {
    vi.useFakeTimers()
    try {
      const baseNow = new Date('2026-12-07T10:00:00Z')
      vi.setSystemTime(baseNow)

      // Start in rehearsal with window opening in 10 seconds -> shows future-window warning
      getProjectMock.mockResolvedValue({
        ...baseProject,
        lifecycle: 'rehearsal',
        viewer_access_start: new Date(baseNow.getTime() + 10_000).toISOString(),
        viewer_access_end: new Date(baseNow.getTime() + 60_000).toISOString(),
      })

      const host = await mountLiveView()
      expect(host.querySelector('[data-testid="live-student-access-banner"]')?.textContent ?? '').toContain(
        'ยังไม่ถึงเวลาเปิดให้นักเรียนดูคิวบนมือถือ',
      )
      // Conductor must not expose any lifecycle mutation affordance
      expect(host.textContent ?? '').not.toContain('เปิดช่วงทบทวน')
      expect(host.textContent ?? '').not.toContain('ปิดช่วงทบทวน')

      // Advance past window start -> boundary re-evaluation clears the warning
      await vi.advanceTimersByTimeAsync(11_000)
      await flushUi()
      expect(host.querySelector('[data-testid="live-student-access-banner"]')).toBeNull()

      // Head changes lifecycle to lockdown in another session -> 30s timer picks it up
      getProjectMock.mockResolvedValue({
        ...baseProject,
        lifecycle: 'lockdown',
        viewer_access_start: null,
        viewer_access_end: null,
      })
      await vi.advanceTimersByTimeAsync(30_000)
      await flushUi()
      expect(host.querySelector('[data-testid="live-student-access-banner"]')?.textContent ?? '').toContain(
        'นักเรียนถูกปิดกั้นการดูคิวบนมือถือชั่วคราว',
      )

      // Failed project refresh on reconnect surfaces unknown/verify warning
      getProjectMock.mockRejectedValueOnce(new Error('network down'))
      window.dispatchEvent(new Event('online'))
      await flushUi()
      expect(host.querySelector('[data-testid="live-student-access-banner"]')?.textContent ?? '').toContain(
        'ไม่สามารถตรวจสอบสถานะสิทธิ์เข้าถึงของนักเรียนล่าสุดได้',
      )
    } finally {
      vi.useRealTimers()
    }
  })
})
