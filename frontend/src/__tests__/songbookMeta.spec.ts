import { createApp, defineComponent, h, nextTick } from 'vue'
import { createPinia, setActivePinia } from 'pinia'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { createMemoryHistory, createRouter } from 'vue-router'

import SongbookView from '@/views/stand/SongbookView.vue'
import { useAuthStore } from '@/stores/auth'
import { syncSharedProject, useRehearsalWorkspace } from '@/composables/stand/useRehearsalWorkspace'
import { StandApiError } from '@/services/stand/api'
import type { StandLayout, StandProject } from '@/types/stand'
import type {
  Dashboard,
  PublishResponse,
  SongMetaResponse,
  SongResponse,
  SongRestoreResponse,
  SongTrashItem,
} from '@/services/stand/rehearsal'

const getProjectMock = vi.fn<() => Promise<StandProject>>()
const listLayoutsMock = vi.fn<(projectId: number) => Promise<StandLayout[]>>()
const fetchDashboardMock = vi.fn<(layoutId: number) => Promise<Dashboard>>()
const fetchSongMock = vi.fn<(layoutId: number, songId: number) => Promise<SongResponse>>()
const patchSongMetaMock = vi.fn<(...args: unknown[]) => Promise<SongMetaResponse>>()
const fetchTrashedSongsMock = vi.fn<() => Promise<SongTrashItem[]>>()
const restoreSongMock = vi.fn<(...args: unknown[]) => Promise<SongRestoreResponse>>()
const saveSongMock = vi.fn<(...args: unknown[]) => Promise<SongResponse & { id: number }>>()
const publishSongMock = vi.fn<(...args: unknown[]) => Promise<PublishResponse>>()

vi.mock('@/services/stand/projects', () => ({
  getProject: (...args: unknown[]) => getProjectMock(...(args as [])),
}))
vi.mock('@/services/stand/layouts', () => ({
  listLayouts: (projectId: number) => listLayoutsMock(projectId),
  createLayout: vi.fn<() => Promise<StandLayout>>(),
}))
vi.mock('@/services/stand/rehearsal', async (importOriginal) => {
  const orig = await importOriginal<typeof import('@/services/stand/rehearsal')>()
  return {
    ...orig,
    fetchDashboard: (layoutId: number) => fetchDashboardMock(layoutId),
    fetchSong: (layoutId: number, songId: number) => fetchSongMock(layoutId, songId),
    patchSongMeta: (...args: unknown[]) => patchSongMetaMock(...args),
    fetchTrashedSongs: (...args: unknown[]) => fetchTrashedSongsMock(...(args as [])),
    restoreSong: (...args: unknown[]) => restoreSongMock(...args),
    saveSong: (...args: unknown[]) => saveSongMock(...args),
    publishSong: (...args: unknown[]) => publishSongMock(...args),
    deleteSong: vi.fn<() => Promise<{ deleted: boolean; id: number; version: number }>>(),
    reorderSongs: vi.fn<() => Promise<{ saved: boolean }>>(),
    setOverviewAccess: vi.fn<() => Promise<{ enabled: boolean }>>(),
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
  updated_at: '2026-01-01T00:00:00Z',
}

const baseDashboard: Dashboard = {
  version: 2,
  equipment_version: 2,
  zones_version: 1,
  equipment: { items: {}, seats: {} },
  songs: [
    {
      id: 7,
      title: 'เพลงเปิด',
      version: 3,
      overview_enabled: false,
      published: false,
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
  zones: [],
}

const baseSong: SongResponse = {
  version: 3,
  issues: [],
  frames: [{}],
  show_code: '01',
  kind: 'grid_timeline',
  subtitle: 'ท่อนแรก',
  notes: 'ตีกลองนำ',
  default_beats: 16,
  count_in_beats: 0,
  is_timeline_persisted: false,
  sheet: {
    title: 'เพลงเปิด',
    bpm: 120,
    meter: '4/4',
    lyrics: ['บรรทัดหนึ่ง', 'บรรทัดสอง'],
    cues: [
      {
        signal: 'เริ่ม',
        kind: 'คำร้อง',
        beats: 8,
        line: 1,
        highlight: '',
        moves: {},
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
  await new Promise((resolve) => setTimeout(resolve, 0))
  await nextTick()
}

let activeUnmount: (() => void) | null = null

const DummyStudioView = defineComponent({
  name: 'DummyStudioView',
  render: () => h('div', { 'data-testid': 'dummy-studio-view' }, 'Studio'),
})

async function mountSongbookWithRouter(initialPath = '/stand/10/songs') {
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
      { path: '/stand/:projectId/songs', name: 'stand-songs', component: SongbookView },
      { path: '/stand/:projectId/studio/:songId', name: 'stand-studio', component: DummyStudioView },
    ],
  })
  await router.push(initialPath)
  await router.isReady()

  const host = document.createElement('div')
  document.body.appendChild(host)
  const app = createApp(SongbookView)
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

async function mountSongbook() {
  const { host } = await mountSongbookWithRouter('/stand/10/songs')
  return host
}

function findButton(host: HTMLElement, textPart: string): HTMLButtonElement {
  const btn = Array.from(host.querySelectorAll('button')).find((b) =>
    (b.textContent ?? '').includes(textPart),
  )
  if (!btn) throw new Error(`Button containing "${textPart}" not found`)
  return btn
}

describe('SongbookView & LegacyCueSheetDrawer (Subphase 2E)', () => {
  beforeEach(() => {
    syncSharedProject(null)
    vi.clearAllMocks()

    getProjectMock.mockResolvedValue(baseProject)
    listLayoutsMock.mockResolvedValue([baseLayout])
    fetchDashboardMock.mockResolvedValue(baseDashboard)
    fetchSongMock.mockResolvedValue(baseSong)
    patchSongMetaMock.mockResolvedValue({
      id: 7,
      version: 4,
      title: 'เพลงเปิด',
      show_code: '09',
      kind: 'grid_timeline',
      subtitle: 'ท่อนแรก',
      notes: 'ตีกลองนำ',
      bpm: 180,
      meter: '6/8',
      default_beats: 16,
      count_in_beats: 4,
      lyrics: ['บรรทัดหนึ่ง', 'บรรทัดสอง'],
      is_timeline_persisted: false,
    })
    fetchTrashedSongsMock.mockResolvedValue([
      {
        id: 88,
        show_code: '99',
        title: 'เพลงเก่าที่ลบ',
        version: 2,
        deleted_at: '2026-01-02T10:00:00Z',
      },
    ])
    restoreSongMock.mockResolvedValue({ restored: true, id: 88, version: 3, status: 'draft' })
    saveSongMock.mockResolvedValue({ ...baseSong, id: 12, version: 1 })
    publishSongMock.mockResolvedValue({ published: true, release_id: 'rel-1', warnings: [] })
  })

  afterEach(() => {
    activeUnmount?.()
    activeUnmount = null
  })

  it('does not render RehearsalSeatGrid on main SongbookView page when drawer is closed', async () => {
    const host = await mountSongbook()
    expect(host.querySelector('.rsg-root')).toBeNull()
    expect(host.textContent ?? '').toContain('เพลงเปิด')
  })

  it('loads the new project’s layout after the shell switches projects', async () => {
    setActivePinia(createPinia())
    syncSharedProject(baseProject)
    const previous = useRehearsalWorkspace(baseProject.id)
    await previous.ensureLoaded(true)

    const nextProject = { ...baseProject, id: baseProject.id + 1 }
    const nextLayout = { ...baseLayout, id: baseLayout.id + 1, project_id: nextProject.id }
    const nextDashboard = { ...baseDashboard, songs: [] }
    getProjectMock.mockResolvedValue(nextProject)
    listLayoutsMock.mockResolvedValue([nextLayout])
    fetchDashboardMock.mockResolvedValue(nextDashboard)

    syncSharedProject(nextProject)
    const current = useRehearsalWorkspace(nextProject.id)
    await current.ensureLoaded()

    expect(listLayoutsMock).toHaveBeenLastCalledWith(nextProject.id)
    expect(fetchDashboardMock).toHaveBeenLastCalledWith(nextLayout.id)
    expect(current.layout.value).toEqual(nextLayout)
    expect(current.dashboard.value).toEqual(nextDashboard)
    expect(previous.layout.value).toEqual(baseLayout)
  })

  it('keeps the selected song’s metadata when an earlier read finishes last', async () => {
    const first = baseDashboard.songs[0]!
    const second = { ...first, id: first.id + 1, title: 'เพลงถัดไป' }
    fetchDashboardMock.mockResolvedValue({ ...baseDashboard, songs: [first, second] })
    const host = await mountSongbook()
    let resolveFirst!: (song: SongResponse) => void
    const delayed = new Promise<SongResponse>((resolve) => { resolveFirst = resolve })
    fetchSongMock.mockReturnValueOnce(delayed).mockResolvedValueOnce({
      ...baseSong,
      sheet: { ...baseSong.sheet, title: second.title },
    })

    const rows = host.querySelectorAll<HTMLElement>('.sb-song-row')
    rows[0]!.click()
    rows[1]!.click()
    await flushUi()
    resolveFirst(baseSong)
    await flushUi()
    findButton(host, 'บันทึกข้อมูลเพลง').click()
    await flushUi()

    expect(patchSongMetaMock).toHaveBeenCalledWith(
      baseLayout.id,
      second.id,
      expect.objectContaining({ title: second.title, version: second.version }),
    )
  })

  it('saves show_code, bpm, meter=6/8, count_in_beats via patchSongMeta and shows 6/8 description', async () => {
    const host = await mountSongbook()

    const showCodeInput = host.querySelector<HTMLInputElement>('input[placeholder*="14-15"]')!
    showCodeInput.value = '09'
    showCodeInput.dispatchEvent(new Event('input', { bubbles: true }))

    const numberInputs = host.querySelectorAll<HTMLInputElement>('input[type="number"]')
    // [0]=default_beats, [1]=bpm, [2]=count_in_beats
    numberInputs[1]!.value = '180'
    numberInputs[1]!.dispatchEvent(new Event('input', { bubbles: true }))
    numberInputs[2]!.value = '4'
    numberInputs[2]!.dispatchEvent(new Event('input', { bubbles: true }))

    const meterSelect = Array.from(host.querySelectorAll<HTMLSelectElement>('select')).find((sel) =>
      Array.from(sel.options).some((opt) => opt.value === '6/8'),
    )!
    meterSelect.value = '6/8'
    meterSelect.dispatchEvent(new Event('change', { bubbles: true }))
    await flushUi()

    expect(host.textContent ?? '').toContain('6 พัลส์/ห้อง')

    findButton(host, 'บันทึกข้อมูลเพลง').click()
    await flushUi()

    expect(patchSongMetaMock).toHaveBeenCalledWith(
      101,
      7,
      expect.objectContaining({
        version: 3,
        show_code: '09',
        bpm: 180,
        meter: '6/8',
        count_in_beats: 4,
      }),
    )
  })

  it('sends permutation lyric_line_map when reordering lyric lines', async () => {
    const host = await mountSongbook()
    const moveDownLine1 = host.querySelector<HTMLButtonElement>('button[aria-label="เลื่อนบรรทัด 1 ลง"]')!
    moveDownLine1.click()
    await flushUi()

    findButton(host, 'บันทึกข้อมูลเพลง').click()
    await flushUi()

    expect(patchSongMetaMock).toHaveBeenCalledWith(
      101,
      7,
      expect.objectContaining({
        lyrics: ['บรรทัดสอง', 'บรรทัดหนึ่ง'],
        lyric_line_map: { 1: 2, 2: 1 },
      }),
    )
  })

  it('handles 422 ERR-STAND-LYRIC-LINE-IN-USE by prompting confirmation and retrying with clear_orphan_line_refs=true', async () => {
    const host = await mountSongbook()
    patchSongMetaMock.mockRejectedValueOnce(
      new StandApiError(
        'บรรทัดคำร้องที่ 1 ถูกอ้างอิงอยู่ในคิว',
        422,
        'ERR-STAND-LYRIC-LINE-IN-USE',
      ),
    )

    const delLine1 = host.querySelector<HTMLButtonElement>('button[aria-label="ลบบรรทัด 1"]')!
    delLine1.click()
    await flushUi()

    findButton(host, 'บันทึกข้อมูลเพลง').click()
    await flushUi()

    expect(host.textContent ?? '').toContain('ยืนยันบันทึกและล้างการอ้างอิงบรรทัดที่ลบ')
    findButton(host, 'ยืนยันบันทึกและล้างการอ้างอิงบรรทัดที่ลบ').click()
    await flushUi()

    expect(patchSongMetaMock).toHaveBeenCalledTimes(2)
    expect(patchSongMetaMock).toHaveBeenLastCalledWith(
      101,
      7,
      expect.objectContaining({
        clear_orphan_line_refs: true,
        lyric_line_map: { 1: null, 2: 1 },
      }),
    )
  })

  it('can reassign a deleted lyric line without clearing its cue reference', async () => {
    const host = await mountSongbook()
    patchSongMetaMock.mockRejectedValueOnce(
      new StandApiError('บรรทัด 1 ถูกอ้างอยู่', 422, 'ERR-STAND-LYRIC-LINE-IN-USE'),
    )
    host.querySelector<HTMLButtonElement>('button[aria-label="ลบบรรทัด 1"]')!.click()
    findButton(host, 'บันทึกข้อมูลเพลง').click()
    await flushUi()

    const replacement = host.querySelector<HTMLSelectElement>('select[aria-label="บรรทัดปลายทางสำหรับบรรทัดเดิม 1"]')!
    expect(replacement).not.toBeNull()
    replacement.value = '1'
    replacement.dispatchEvent(new Event('change', { bubbles: true }))
    await flushUi()
    findButton(host, 'บันทึกและย้ายการอ้างอิง').click()
    await flushUi()

    expect(patchSongMetaMock).toHaveBeenCalledTimes(2)
    expect(patchSongMetaMock).toHaveBeenLastCalledWith(
      baseLayout.id,
      baseDashboard.songs[0]!.id,
      expect.objectContaining({ lyrics: ['บรรทัดสอง'], lyric_line_map: { 1: 1, 2: 1 } }),
    )
    expect(patchSongMetaMock.mock.lastCall?.[2]).not.toHaveProperty('clear_orphan_line_refs')
  })

  it('keeps the publish warning details after refreshing the song', async () => {
    const message = 'ความยาวรวม 5 บีต ไม่ลงตัวกับห้อง 4/4'
    publishSongMock.mockResolvedValue({
      published: true,
      warnings: [{
        severity: 'warning', code: 'BAR_ALIGNMENT_WARNING', beat: 5, message,
        slice_index: null, seat: null, track_ids: [],
      }],
    })
    const host = await mountSongbook()
    findButton(host, 'เผยแพร่เพลงนี้').click()
    await flushUi()

    expect(fetchSongMock).toHaveBeenCalledTimes(2)
    expect(host.querySelector('.sb-warnings')?.textContent ?? '').toContain(message)
  })

  it('opens trash drawer, loads trashed songs, and restores via restoreSong', async () => {
    const host = await mountSongbook()
    findButton(host, 'ถังขยะ').click()
    await flushUi()

    expect(fetchTrashedSongsMock).toHaveBeenCalledWith(101)
    expect(host.textContent ?? '').toContain('เพลงเก่าที่ลบ')

    findButton(host, 'กู้คืน').click()
    await flushUi()
    expect(restoreSongMock).toHaveBeenCalledWith(101, 88, 2)
  })

  it('opens LegacyCueSheetDrawer for creating and publishing a legacy song', async () => {
    const host = await mountSongbook()
    host.querySelector<HTMLButtonElement>('button[aria-label="ตัวเลือกเพิ่มเติม"]')!.click()
    await flushUi()
    findButton(host, 'สร้างเพลงรูปแบบเดิม').click()
    await flushUi()

    expect(host.querySelector('.rsg-root')).not.toBeNull()
    findButton(host, 'เพิ่มคิว').click()
    await flushUi()
    findButton(host, 'บันทึกและเผยแพร่').click()
    await flushUi()

    expect(saveSongMock).toHaveBeenCalledTimes(1)
    expect(publishSongMock).toHaveBeenCalledWith(101, 12, 1)
  })

  it('enables ออกแบบท่าเชียร์ and navigates to /stand/10/studio/7?layout=101 (Subphase 3E)', async () => {
    const { host, router } = await mountSongbookWithRouter('/stand/10/songs')
    const studioBtn = findButton(host, 'ออกแบบท่าเชียร์')
    expect(studioBtn.disabled).toBe(false)

    studioBtn.click()
    await flushUi()

    expect(router.currentRoute.value.fullPath).toBe('/stand/10/studio/7?layout=101')
  })

  it('auto-opens LegacyCueSheetDrawer when navigated with ?legacySong=7 (Subphase 3E)', async () => {
    const { host, router } = await mountSongbookWithRouter('/stand/10/songs?legacySong=7&layout=101')

    expect(host.querySelector('.rsg-root')).not.toBeNull()
    expect(router.currentRoute.value.query.legacySong).toBeUndefined()
  })

  it('protects unsaved song edits across song switches and route leave until discarded (BUG-ST-08)', async () => {
    const first = baseDashboard.songs[0]!
    const second = { ...first, id: first.id + 1, title: 'เพลงสอง' }
    fetchDashboardMock.mockResolvedValue({ ...baseDashboard, songs: [first, second] })
    const { host, router } = await mountSongbookWithRouter('/stand/10/songs')

    const showCodeInput = host.querySelector<HTMLInputElement>('input[placeholder*="14-15"]')!
    showCodeInput.value = '88'
    showCodeInput.dispatchEvent(new Event('input', { bubbles: true }))
    await flushUi()

    // Attempt switching to second song -> confirm bar appears and second song is NOT loaded yet
    const rows = host.querySelectorAll<HTMLElement>('.sb-song-row')
    rows[1]!.click()
    await flushUi()
    expect(host.textContent ?? '').toContain('มีการแก้ไขข้อมูลเพลงที่ยังไม่บันทึก')
    expect(fetchSongMock).toHaveBeenCalledTimes(1)

    // Cancel keeps dirty edits intact
    findButton(host, 'อยู่หน้านี้ต่อ').click()
    await flushUi()
    expect(showCodeInput.value).toBe('88')

    // Route leave is also blocked while dirty
    await router.push('/stand/10/studio/7')
    await flushUi()
    expect(router.currentRoute.value.path).toBe('/stand/10/songs')
    expect(host.textContent ?? '').toContain('มีการแก้ไขข้อมูลเพลงหรือเนื้อร้องที่ยังไม่บันทึก')

    // Explicit discard proceeds to target route
    findButton(host, 'ละทิ้งการแก้ไข').click()
    await flushUi()
    expect(router.currentRoute.value.path).toBe('/stand/10/studio/7')
  })
})
