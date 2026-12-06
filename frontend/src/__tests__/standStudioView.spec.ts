import { createApp, defineComponent, h, nextTick } from 'vue'
import { createPinia, setActivePinia } from 'pinia'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { createMemoryHistory, createRouter } from 'vue-router'

import App from '@/App.vue'
import StandStudioView from '@/views/stand/StandStudioView.vue'
import { syncSharedProject } from '@/composables/stand/useRehearsalWorkspace'
import { useAuthStore } from '@/stores/auth'
import { writeStudioDraft } from '@/services/stand/studioDraftCache'
import { syncActiveStandUser } from '@/services/stand/reviewCache'
import type { StandLayout, StandProject } from '@/types/stand'
import type {
  Dashboard,
  PatternsResponse,
  PublishResponse,
  SavedPattern,
  SongResponse,
} from '@/services/stand/rehearsal'
import type { TimelineSourceDoc } from '@/lib/stand/timelineCompiler'

const getProjectMock = vi.fn<(projectId: number) => Promise<StandProject>>()
const listLayoutsMock = vi.fn<(projectId: number) => Promise<StandLayout[]>>()
const getLayoutMock = vi.fn<(layoutId: number) => Promise<StandLayout>>()
const fetchDashboardMock = vi.fn<(layoutId: number) => Promise<Dashboard>>()
const fetchSongMock = vi.fn<(layoutId: number, songId: number) => Promise<SongResponse>>()
const saveSongMock = vi.fn<(...args: unknown[]) => Promise<SongResponse & { id: number }>>()
const publishSongMock = vi.fn<(...args: unknown[]) => Promise<PublishResponse>>()
const fetchPatternsMock = vi.fn<(layoutId: number) => Promise<PatternsResponse>>()
const savePatternsMock = vi.fn<
  (layoutId: number, version: number, patterns: SavedPattern[]) => Promise<PatternsResponse>
>()

vi.mock('@/services/stand/projects', () => ({
  getProject: (projectId: number) => getProjectMock(projectId),
}))
vi.mock('@/services/stand/layouts', () => ({
  listLayouts: (projectId: number) => listLayoutsMock(projectId),
  getLayout: (layoutId: number) => getLayoutMock(layoutId),
  createLayout: vi.fn<() => Promise<StandLayout>>(),
}))
vi.mock('@/services/stand/rehearsal', async (importOriginal) => {
  const orig = await importOriginal<typeof import('@/services/stand/rehearsal')>()
  return {
    ...orig,
    fetchDashboard: (layoutId: number) => fetchDashboardMock(layoutId),
    fetchSong: (layoutId: number, songId: number) => fetchSongMock(layoutId, songId),
    saveSong: (...args: unknown[]) => saveSongMock(...args),
    publishSong: (...args: unknown[]) => publishSongMock(...args),
    fetchPatterns: (layoutId: number) => fetchPatternsMock(layoutId),
    savePatterns: (layoutId: number, version: number, patterns: SavedPattern[]) =>
      savePatternsMock(layoutId, version, patterns),
  }
})

const baseProject: StandProject = {
  id: 10,
  name: 'สีแดง',
  slug: 'house-10',
  house_name: null,
  color_hex: '#e11d48',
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
  frame_count: 1,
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
  blocked_seats: [],
  order_index: 0,
  created_at: '2026-01-01T00:00:00Z',
  updated_at: '2026-01-05T12:00:00Z',
}

const baseDashboard: Dashboard = {
  version: 4,
  equipment_version: 4,
  zones_version: 2,
  equipment: {
    items: {
      ป้ายสี: { kind: 'หน้าเดียว', states: { แดง: '#ef4444', ขาว: '#f8fafc' } },
    },
    seats: {
      '0,0': [{ item: 'ป้ายสี', hand: 'ซ้าย' }],
    },
  },
  songs: [
    {
      id: 7,
      title: 'เพลงเปิดสนาม',
      version: 3,
      overview_enabled: false,
      published: true,
      has_unpublished_changes: false,
      show_code: '01',
      bpm: 120,
      meter: '4/4',
      count_in_beats: 0,
      kind: 'grid_timeline',
      order_index: 0,
      is_timeline_persisted: false,
    },
  ],
  roster: [],
  zones: [
    {
      id: 1,
      name: 'แถวหน้า',
      color_hex: '#3b82f6',
      cells: [{ row: 0, col: 0 }],
    },
  ],
}

const sampleTimeline: TimelineSourceDoc = {
  schema_version: 1,
  ticks_per_beat: 1,
  lyric_sync_locked: true,
  sections: [],
  lyric_blocks: [],
  main_clips: [
    {
      id: 'c1',
      duration_beats: 8,
      signal: 'นับ 1-8',
      kind: 'นับ',
      line: null,
      highlight: '',
      movement_confirmed: true,
      moves: {},
      targets: {},
    },
  ],
  overlay_tracks: [],
}

const hydratedLegacySong: SongResponse = {
  id: 7,
  version: 3,
  issues: [],
  frames: [{}],
  show_code: '01',
  kind: 'grid_timeline',
  default_beats: 8,
  count_in_beats: 0,
  is_timeline_persisted: false,
  timeline_upgrade_blocker: null,
  equipment_version: 4,
  zones_version: 2,
  layout_updated_at: '2026-01-05T12:00:00Z',
  timeline: sampleTimeline,
  sheet: {
    title: 'เพลงเปิดสนาม',
    bpm: 120,
    meter: '4/4',
    lyrics: ['เฮ้ เฮ้'],
    cues: [
      {
        signal: 'นับ 1-8',
        kind: 'นับ',
        beats: 8,
        line: null,
        highlight: '',
        moves: {},
        targets: {},
      },
    ],
  },
}

const DummySongsView = defineComponent({
  name: 'DummySongsView',
  render: () => h('div', { 'data-testid': 'dummy-songs-view' }, 'Songs Page'),
})

async function flushUi(): Promise<void> {
  for (let i = 0; i < 6; i += 1) {
    await Promise.resolve()
    await nextTick()
  }
  await new Promise((resolve) => setTimeout(resolve, 0))
  await nextTick()
}

let activeUnmount: (() => void) | null = null

async function mountStudio(opts: {
  path?: string
  userRole?: string
  isAdmin?: boolean
} = {}) {
  const pinia = createPinia()
  setActivePinia(pinia)
  const auth = useAuthStore()
  auth.setUser({
    id: 42,
    username: 'staff1',
    role: opts.userRole ?? 'admin',
    display_name: 'หัวหน้าสตาฟ',
    is_admin: opts.isAdmin ?? true,
    permissions: [],
    must_change_password: false,
  })

  const router = createRouter({
    history: createMemoryHistory(),
    routes: [
      {
        path: '/stand/:projectId/studio/:songId',
        name: 'stand-studio',
        component: StandStudioView,
      },
      {
        path: '/stand/:projectId/songs',
        name: 'stand-songs',
        component: DummySongsView,
      },
    ],
  })

  await router.push(opts.path ?? '/stand/10/studio/7?layout=101')
  await router.isReady()

  const host = document.createElement('div')
  document.body.appendChild(host)
  const app = createApp(App)
  app.use(pinia)
  app.use(router)
  app.mount(host)
  activeUnmount = () => {
    app.unmount()
    host.remove()
  }
  await flushUi()
  return { host, router }
}

describe('StandStudioView (Subphase 3E)', () => {
  beforeEach(() => {
    syncSharedProject(null)
    localStorage.clear()
    vi.clearAllMocks()

    getProjectMock.mockResolvedValue(baseProject)
    listLayoutsMock.mockResolvedValue([baseLayout])
    getLayoutMock.mockResolvedValue(baseLayout)
    fetchDashboardMock.mockResolvedValue(baseDashboard)
    fetchSongMock.mockResolvedValue(hydratedLegacySong)
    fetchPatternsMock.mockResolvedValue({ patterns: [], patterns_version: 1 })
    savePatternsMock.mockImplementation(async (_layoutId, version, patterns) => ({
      patterns,
      patterns_version: version + 1,
    }))
    saveSongMock.mockResolvedValue({
      ...hydratedLegacySong,
      id: 7,
      version: 4,
      is_timeline_persisted: true,
    })
    publishSongMock.mockResolvedValue({
      published: true,
      release_id: 'rel-99',
      warnings: [],
    })
  })

  afterEach(() => {
    activeUnmount?.()
    activeUnmount = null
    localStorage.clear()
  })

  it('renders under .stand-root .stand-studio-dark with 4 panels, toggles sidebars with [ and ], and resolves layout on deep-link', async () => {
    const secondLayout: StandLayout = { ...baseLayout, id: 202, name: 'Secondary' }
    listLayoutsMock.mockResolvedValue([baseLayout, secondLayout])
    fetchDashboardMock
      .mockResolvedValueOnce({ ...baseDashboard, songs: [] })
      .mockResolvedValueOnce(baseDashboard)

    // Deep-link without ?layout= forces fallback scan to layout 202
    const { host } = await mountStudio({ path: '/stand/10/studio/7' })

    expect(host.querySelector('.stand-root .stand-studio-dark')).not.toBeNull()
    expect(host.querySelector('[data-testid="studio-left-panel"]')).not.toBeNull()
    expect(host.querySelector('[data-testid="studio-program-monitor"]')).not.toBeNull()
    expect(host.querySelector('[data-testid="studio-right-panel"]')).not.toBeNull()
    expect(host.querySelector('[data-testid="studio-bottom-panel"]')).not.toBeNull()
    expect(host.querySelector('.rsg-root')).not.toBeNull()
    expect(fetchSongMock).toHaveBeenCalledWith(202, 7)

    // Toggle left & right panels using keyboard shortcuts [ and ]
    window.dispatchEvent(new KeyboardEvent('keydown', { key: '[' }))
    await nextTick()
    expect(host.querySelector('[data-testid="studio-left-panel"]')).toBeNull()

    window.dispatchEvent(new KeyboardEvent('keydown', { key: ']' }))
    await nextTick()
    expect(host.querySelector('[data-testid="studio-right-panel"]')).toBeNull()

    window.dispatchEvent(new KeyboardEvent('keydown', { key: '[' }))
    await nextTick()
    expect(host.querySelector('[data-testid="studio-left-panel"]')).not.toBeNull()
  })

  it('shows hydrated legacy banner without writing on load, then saves with timeline + empty sheet.cues and publishes with 4 dependency revisions', async () => {
    const { host } = await mountStudio()

    expect(host.querySelector('[data-testid="hydrated-legacy-banner"]')).not.toBeNull()
    expect(saveSongMock).not.toHaveBeenCalled()

    // Edit title to mark dirty
    const titleInput = host.querySelector<HTMLInputElement>('[data-testid="studio-title-input"]')!
    titleInput.value = 'เพลงเปิดสนาม (Studio)'
    titleInput.dispatchEvent(new Event('input', { bubbles: true }))
    await nextTick()

    expect(host.querySelector('[data-testid="studio-save-status"]')?.textContent).toContain('ยังไม่บันทึก')

    // Save draft
    host.querySelector<HTMLButtonElement>('[data-testid="studio-save-btn"]')!.click()
    await flushUi()

    expect(saveSongMock).toHaveBeenCalledTimes(1)
    expect(saveSongMock).toHaveBeenCalledWith(
      101,
      7,
      expect.objectContaining({
        version: 3,
        sheet: expect.objectContaining({
          title: 'เพลงเปิดสนาม (Studio)',
          cues: [],
        }),
        timeline: expect.objectContaining({ schema_version: 1 }),
      }),
    )

    // Publish draft
    host.querySelector<HTMLButtonElement>('[data-testid="studio-publish-btn"]')!.click()
    await flushUi()

    expect(publishSongMock).toHaveBeenCalledTimes(1)
    expect(publishSongMock).toHaveBeenCalledWith(101, 7, 4, {
      equipment_version: 4,
      zones_version: 2,
      layout_updated_at: '2026-01-05T12:00:00Z',
    })
  })

  it('shows oversized legacy blocker banner, disables save/publish, and navigates to Songbook ?legacySong= drawer fallback', async () => {
    fetchSongMock.mockResolvedValue({
      ...hydratedLegacySong,
      timeline: null,
      timeline_upgrade_blocker: {
        code: 'ERR-STAND-TIMELINE-LIMIT-EXCEEDED',
        message: 'เพลงมี 260 คิว เกินเพดาน 256 คลิปของ Studio v1',
      },
    })

    const { host, router } = await mountStudio()

    const banner = host.querySelector('[data-testid="oversized-legacy-banner"]')
    expect(banner).not.toBeNull()
    expect(banner?.textContent).toContain('เกินเพดาน 256 คลิป')

    const saveBtn = host.querySelector<HTMLButtonElement>('[data-testid="studio-save-btn"]')!
    const publishBtn = host.querySelector<HTMLButtonElement>('[data-testid="studio-publish-btn"]')!
    expect(saveBtn.disabled).toBe(true)
    expect(publishBtn.disabled).toBe(true)

    host.querySelector<HTMLButtonElement>('[data-testid="goto-legacy-drawer-btn"]')!.click()
    await flushUi()

    expect(router.currentRoute.value.name).toBe('stand-songs')
    expect(router.currentRoute.value.query).toEqual({
      legacySong: '7',
      layout: '101',
    })
  })

  it('displays crash-recovery banner with dependency drift warning and restores draft on click', async () => {
    syncActiveStandUser(42)
    writeStudioDraft({
      userId: 42,
      projectId: 10,
      layoutId: 101,
      songId: 7,
      baseSongVersion: 3,
      baseEquipmentVersion: 1, // server is 4 => drift!
      baseZonesVersion: 2,
      title: 'ชื่อที่กู้คืนจากเครื่อง',
      bpm: 128,
      meter: '4/4',
      countInBeats: 0,
      lyrics: ['เฮ้ เฮ้'],
      timeline: {
        ...sampleTimeline,
        main_clips: [
          {
            ...sampleTimeline.main_clips[0]!,
            signal: 'สัญญาณที่กู้คืน',
          },
        ],
      },
    })

    const { host } = await mountStudio()

    const banner = host.querySelector('[data-testid="crash-recovery-banner"]')
    expect(banner).not.toBeNull()
    expect(banner?.textContent).toContain('อุปกรณ์เปลี่ยนจาก v1 เป็น v4')

    host.querySelector<HTMLButtonElement>('[data-testid="apply-recovery-btn"]')!.click()
    await flushUi()

    expect(host.querySelector('[data-testid="crash-recovery-banner"]')).toBeNull()
    const titleInput = host.querySelector<HTMLInputElement>('[data-testid="studio-title-input"]')!
    expect(titleInput.value).toBe('ชื่อที่กู้คืนจากเครื่อง')
    expect(host.querySelector('[data-testid="conflict-drift-banner"]')).not.toBeNull()
  })

  it('finds a newly created song on the real route remount using a refreshed dashboard', async () => {
    fetchDashboardMock
      .mockResolvedValueOnce({ ...baseDashboard, songs: [] })
      .mockResolvedValueOnce({
        ...baseDashboard,
        songs: [{ ...baseDashboard.songs[0]!, id: 17, version: 1, is_timeline_persisted: true }],
      })
    const created = { ...hydratedLegacySong, id: 17, version: 1, is_timeline_persisted: true }
    fetchSongMock.mockResolvedValue(created)
    saveSongMock.mockResolvedValueOnce(created)

    const { host, router } = await mountStudio({ path: '/stand/10/studio/0?layout=101' })
    host.querySelector<HTMLButtonElement>('[data-testid="studio-save-btn"]')!.click()
    await vi.waitFor(() => {
      expect(router.currentRoute.value.params.songId).toBe('17')
      expect(host.querySelector('[data-testid="studio-save-status"]')?.textContent).toContain('บันทึกแล้ว v1')
      expect(host.querySelector('[data-testid="studio-program-monitor"]')).not.toBeNull()
    })
    expect(saveSongMock.mock.calls[0]?.slice(0, 2)).toEqual([101, 0])
    expect(fetchSongMock).toHaveBeenLastCalledWith(101, 17)
  })

  it('blocks Save, Publish and the Save shortcut if the existing song fails to load', async () => {
    fetchSongMock.mockRejectedValueOnce(new Error('Song fetch failed'))
    const { host } = await mountStudio()

    expect(host.textContent).toContain('Song fetch failed')
    expect(host.querySelector('[data-testid="studio-program-monitor"]')).toBeNull()
    expect(host.querySelector<HTMLButtonElement>('[data-testid="studio-save-btn"]')!.disabled).toBe(true)
    expect(host.querySelector<HTMLButtonElement>('[data-testid="studio-publish-btn"]')!.disabled).toBe(true)
    window.dispatchEvent(new KeyboardEvent('keydown', { key: 's', ctrlKey: true }))
    await flushUi()
    expect(saveSongMock).not.toHaveBeenCalled()
    expect(publishSongMock).not.toHaveBeenCalled()
  })

  it('enforces read-only mode when lifecycle is lockdown and role is staff', async () => {
    getProjectMock.mockResolvedValue({
      ...baseProject,
      lifecycle: 'lockdown',
      my_role: 'staff',
    })

    const { host } = await mountStudio({ userRole: 'staff', isAdmin: false })

    expect(host.querySelector('[data-testid="studio-save-status"]')?.textContent).toContain('อ่านอย่างเดียว')
    expect(host.querySelector('[data-testid="studio-title-input"]')).toBeNull()
    expect(host.querySelector<HTMLButtonElement>('[data-testid="studio-save-btn"]')!.disabled).toBe(true)
    expect(host.querySelector<HTMLButtonElement>('[data-testid="studio-publish-btn"]')!.disabled).toBe(true)
  })

  it('blocks leaving when dirty via onBeforeRouteLeave modal and allows leaving after confirmation', async () => {
    const { host, router } = await mountStudio()

    const titleInput = host.querySelector<HTMLInputElement>('[data-testid="studio-title-input"]')!
    titleInput.value = 'แก้ไขค้างไว้'
    titleInput.dispatchEvent(new Event('input', { bubbles: true }))
    await nextTick()

    // Try navigating back to Songbook
    host.querySelector<HTMLButtonElement>('[data-testid="studio-back-btn"]')!.click()
    await flushUi()

    expect(router.currentRoute.value.name).toBe('stand-studio')
    expect(host.querySelector('[data-testid="dirty-leave-modal"]')).not.toBeNull()

    // Confirm leave without saving
    host.querySelector<HTMLButtonElement>('[data-testid="confirm-leave-btn"]')!.click()
    await flushUi()

    expect(router.currentRoute.value.name).toBe('stand-songs')
    expect(host.querySelector('[data-testid="dummy-songs-view"]')).not.toBeNull()
  })

  it('Phase 4: opens Wave Generator modal, creates wave overlay clip, bakes wave, and reverts Bake Wave in 1 Undo step', async () => {
    const { host } = await mountStudio()

    // Open Wave Generator modal from Timeline toolbar
    host.querySelector<HTMLButtonElement>('[data-testid="timeline-open-wave-modal"]')!.click()
    await nextTick()
    expect(host.querySelector('[data-testid="wave-generator-modal"]')).not.toBeNull()

    // Choose global target (2x2 left_to_right => 2 wave groups) and submit
    host.querySelector<HTMLButtonElement>('[data-testid="wave-target-global"]')!.click()
    await nextTick()
    host.querySelector<HTMLButtonElement>('[data-testid="wave-submit-btn"]')!.click()
    await flushUi()

    expect(host.querySelector('[data-testid="wave-generator-modal"]')).toBeNull()
    expect(host.querySelector('[data-testid="inspector-overlay-form"]')).not.toBeNull()
    expect(host.querySelectorAll('[data-testid^="timeline-overlay-clip-"]')).toHaveLength(1)

    // Click Bake Wave in Inspector -> expands into 2 non-wave overlay clips
    host.querySelector<HTMLButtonElement>('[data-testid="inspector-bake-wave"]')!.click()
    await flushUi()
    expect(host.querySelectorAll('[data-testid^="timeline-overlay-clip-"]').length).toBe(2)

    // 1 Undo step reverts back to the single unbaked wave clip
    host.querySelector<HTMLButtonElement>('[data-testid="studio-undo-btn"]')!.click()
    await flushUi()
    const restoredClips = host.querySelectorAll<HTMLElement>('[data-testid^="timeline-overlay-clip-"]')
    expect(restoredClips).toHaveLength(1)
    restoredClips[0]!.click()
    await flushUi()
    expect(host.querySelector('[data-testid="inspector-bake-wave"]')).not.toBeNull()
  })

  it('Phase 4: saves and renames a pattern with OCC, syncs the layout revision, and Copy-on-Applies it', async () => {
    const updatedLayout: StandLayout = {
      ...baseLayout,
      updated_at: '2026-01-05T12:05:00Z',
    }
    getLayoutMock.mockResolvedValue(updatedLayout)
    fetchSongMock.mockResolvedValue({
      ...hydratedLegacySong,
      timeline: {
        ...sampleTimeline,
        main_clips: [
          {
            ...sampleTimeline.main_clips[0]!,
            moves: {
              '0,0': [
                {
                  hand: 'ซ้าย',
                  item: 'ป้ายสี',
                  action: 'ยก',
                  state: 'แดง',
                  appearance: '#ef4444',
                  visible: true,
                  retrigger: false,
                },
              ],
            },
          },
        ],
      },
    })

    const { host } = await mountStudio()
    expect(fetchPatternsMock).toHaveBeenCalledWith(101)

    // Click "+ บันทึกแพทเทิร์น" shortcut in Inspector -> opens Patterns tab with prefilled name
    host.querySelector<HTMLButtonElement>('[data-testid="inspector-save-pattern"]')!.click()
    await flushUi()
    const nameInput = host.querySelector<HTMLInputElement>('[data-testid="pattern-name-input"]')!
    expect(nameInput.value).toBe('นับ 1-8')

    nameInput.value = 'เปิดแดงซ้าย'
    nameInput.dispatchEvent(new Event('input', { bubbles: true }))
    await nextTick()
    host.querySelector<HTMLButtonElement>('[data-testid="pattern-save-btn"]')!.click()
    await flushUi()

    expect(savePatternsMock).toHaveBeenCalledTimes(1)
    expect(savePatternsMock.mock.calls[0]?.[0]).toBe(101)
    expect(savePatternsMock.mock.calls[0]?.[1]).toBe(1)
    expect(savePatternsMock.mock.calls[0]?.[2]).toHaveLength(1)
    expect(getLayoutMock).toHaveBeenCalledWith(101)

    const saved = savePatternsMock.mock.calls[0]![2][0]!
    host.querySelector<HTMLButtonElement>(`[data-testid="pattern-rename-${saved.id}"]`)!.click()
    await nextTick()
    const renameInput = host.querySelector<HTMLInputElement>(`[data-testid="pattern-rename-input-${saved.id}"]`)!
    expect(renameInput.value).toBe(saved.name)
    renameInput.value = 'ชื่อท่าเปิดใหม่'
    renameInput.dispatchEvent(new Event('input', { bubbles: true }))
    await nextTick()
    renameInput.form!.dispatchEvent(new Event('submit', { bubbles: true, cancelable: true }))
    await flushUi()
    expect(savePatternsMock).toHaveBeenLastCalledWith(101, 2, [{ ...saved, name: 'ชื่อท่าเปิดใหม่' }])
    expect(host.querySelector(`[data-testid="pattern-card-${saved.id}"]`)?.textContent).toContain('ชื่อท่าเปิดใหม่')
    expect(host.querySelector(`[data-testid="pattern-rename-input-${saved.id}"]`)).toBeNull()

    // Add a second clip and Copy-on-Apply (replace) the saved pattern
    host.querySelector<HTMLButtonElement>('[data-testid="timeline-add-clip"]')!.click()
    await flushUi()
    const applyBtn = host.querySelector<HTMLButtonElement>('[data-testid^="pattern-apply-replace-"]')!
    applyBtn.click()
    await flushUi()

    // Save + Publish should use the re-synced layout_updated_at (2026-01-05T12:05:00Z) without drift error!
    host.querySelector<HTMLButtonElement>('[data-testid="studio-save-btn"]')!.click()
    await flushUi()
    host.querySelector<HTMLButtonElement>('[data-testid="studio-publish-btn"]')!.click()
    await flushUi()

    expect(publishSongMock).toHaveBeenCalledWith(101, 7, 4, {
      equipment_version: 4,
      zones_version: 2,
      layout_updated_at: '2026-01-05T12:05:00Z',
    })
  })

  it('Phase 4: adds Section marker, edits it in Inspector, and toggles Ripple / Rolling edit modes', async () => {
    const { host } = await mountStudio()

    // Add Section marker from Timeline toolbar
    host.querySelector<HTMLButtonElement>('[data-testid="timeline-add-section"]')!.click()
    await flushUi()
    expect(host.querySelector('[data-testid="inspector-section-form"]')).not.toBeNull()

    const secLabelInput = host.querySelector<HTMLInputElement>('[data-testid="inspector-section-label"]')!
    secLabelInput.value = 'ฮุค 1'
    secLabelInput.dispatchEvent(new Event('input', { bubbles: true }))
    await flushUi()
    expect(host.querySelector('[data-testid="timeline-sections-row"]')?.textContent).toContain('ฮุค 1')

    // Switch edit mode to Ripple and Rolling
    host.querySelector<HTMLButtonElement>('[data-testid="timeline-edit-mode-ripple"]')!.click()
    await nextTick()
    expect(
      host.querySelector<HTMLButtonElement>('[data-testid="timeline-edit-mode-ripple"]')?.getAttribute('aria-pressed'),
    ).toBe('true')

    host.querySelector<HTMLButtonElement>('[data-testid="timeline-edit-mode-rolling"]')!.click()
    await nextTick()
    expect(
      host.querySelector<HTMLButtonElement>('[data-testid="timeline-edit-mode-rolling"]')?.getAttribute('aria-pressed'),
    ).toBe('true')
  })
})
