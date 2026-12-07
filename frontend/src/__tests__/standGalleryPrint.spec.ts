import { createApp, nextTick } from 'vue'
import { createPinia, setActivePinia } from 'pinia'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { createMemoryHistory, createRouter } from 'vue-router'

import { syncSharedProject } from '@/composables/stand/useRehearsalWorkspace'
import { StandApiError } from '@/services/stand/api'
import type {
  Dashboard,
  PublishedReleaseSnapshot,
  RowSheetResponse,
  SongResponse,
  StudentReviewSheet,
} from '@/services/stand/rehearsal'
import { useAuthStore } from '@/stores/auth'
import type { StandLayout, StandProject } from '@/types/stand'
import GalleryView from '@/views/stand/GalleryView.vue'

const getProjectMock = vi.fn<() => Promise<StandProject>>()
const listLayoutsMock = vi.fn<() => Promise<StandLayout[]>>()
const fetchDashboardMock = vi.fn<() => Promise<Dashboard>>()
const fetchSongMock = vi.fn<(lid: number, sid: number) => Promise<SongResponse>>()
const fetchPublishedReleaseMock =
  vi.fn<(lid: number, sid: number) => Promise<PublishedReleaseSnapshot>>()
const fetchSeatPreviewMock =
  vi.fn<(lid: number, sid: number, seat: string, source?: 'draft' | 'published') => Promise<StudentReviewSheet>>()
const fetchRowSheetMock =
  vi.fn<(lid: number, source?: 'published' | 'draft') => Promise<RowSheetResponse>>()

vi.mock('@/services/stand/projects', () => ({
  getProject: () => getProjectMock(),
}))
vi.mock('@/services/stand/layouts', () => ({
  listLayouts: () => listLayoutsMock(),
  createLayout: vi.fn<() => Promise<StandLayout>>(),
}))
vi.mock('@/services/stand/rehearsal', async (importOriginal) => {
  const orig = await importOriginal<typeof import('@/services/stand/rehearsal')>()
  return {
    ...orig,
    fetchDashboard: () => fetchDashboardMock(),
    fetchSong: (lid: number, sid: number) => fetchSongMock(lid, sid),
    fetchPublishedRelease: (lid: number, sid: number) => fetchPublishedReleaseMock(lid, sid),
    fetchSeatPreview: (lid: number, sid: number, seat: string, source?: 'draft' | 'published') =>
      fetchSeatPreviewMock(lid, sid, seat, source),
    fetchRowSheet: (lid: number, source?: 'published' | 'draft') => fetchRowSheetMock(lid, source),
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
  song_count: 2,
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
      show_code: '01',
      release_id: REL_1,
    },
    {
      id: 2,
      title: 'เพลงยังไม่เผยแพร่',
      version: 1,
      overview_enabled: false,
      published: false,
      show_code: '02',
      release_id: null,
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
    rows: 2,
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
    title: 'เพลงเปิด',
    bpm: 120,
    meter: '4/4',
    lyrics: ['พิริยาลัย'],
    cues: [
      { signal: 'ยกมือ', kind: 'คำร้อง', beats: 4, line: 1, highlight: 'พิริ', moves: {}, targets: {} },
    ],
  },
  frames: [{ '0,0': '#00ff00' }],
}

const baseSeatPreview: StudentReviewSheet = {
  title: 'เพลงเปิด',
  bpm: 120,
  meter: '4/4',
  lyrics: ['พิริยาลัย'],
  count_in_beats: 4,
  timing_mode: 'integer_beat_v1',
  release_id: REL_1,
  equipment: [{ item: 'เพลท', hand: 'ขวา', kind: 'สองหน้า', states: { หน้า: '#00ff00' } }],
  cues: [
    {
      signal: 'ยกมือ',
      kind: 'คำร้อง',
      beats: 4,
      line: 1,
      highlight: 'พิริ',
      moves: [{ hand: 'ขวา', item: 'เพลท', action: 'ยก', state: 'หน้า' }],
      held: [],
      until: null,
    },
  ],
}

function makeRowSheet(source: 'published' | 'draft'): RowSheetResponse {
  return {
    layout_meta: baseSnapshot.layout_meta,
    source,
    generated_at: '2026-12-06T09:00:00Z',
    rows: [
      {
        row_index: 1,
        row_label: '2',
        seats: [
          {
            seat_key: '1,0',
            seat_label: 'A2',
            member: { id: 2, fullname: 'สุดา ใจดี', nickname: 'ดา', student_code: '67002' },
            equipment: [{ item: 'เพลท', hand: 'ขวา', kind: 'สองหน้า', states: { หน้า: '#00ff00' } }],
          },
        ],
      },
      {
        row_index: 0,
        row_label: '1',
        seats: [
          {
            seat_key: '0,0',
            seat_label: 'A1',
            member: { id: 1, fullname: 'สมชาย ใจดี', nickname: 'ชาย', student_code: '67001' },
            equipment: [],
          },
        ],
      },
    ],
    songs: [
      {
        song_id: 1,
        show_code: '01',
        title: source === 'draft' ? 'เพลงเปิด (ร่าง)' : 'เพลงเปิด',
        bpm: 120,
        meter: '4/4',
        count_in_beats: 4,
        release_id: source === 'published' ? REL_1 : null,
        is_published: source === 'published',
        layout_meta: baseSnapshot.layout_meta,
        cues: [
          {
            index: 0,
            start_ms: 0,
            duration_ms: 2000,
            beats: 4,
            kind: 'คำร้อง',
            signal: 'พิริยาลัย',
            line: 1,
            highlight: 'พิริ',
            row_summary: { '0': ['#00ff00'], '1': ['#ffffff'] },
          },
          {
            index: 1,
            start_ms: 2000,
            duration_ms: 2000,
            beats: 4,
            kind: 'กลองเปลี่ยนเพลง',
            signal: 'ตึง ตึง ตึง 4',
            line: null,
            highlight: '',
            row_summary: { '0': ['#ff0000'] },
          },
        ],
      },
    ],
  }
}

async function flushUi(): Promise<void> {
  for (let i = 0; i < 8; i += 1) {
    await Promise.resolve()
    await nextTick()
  }
}

let activeUnmount: (() => void) | null = null

async function mountGallery() {
  const pinia = createPinia()
  setActivePinia(pinia)
  const auth = useAuthStore()
  auth.setUser({
    id: 1,
    username: 'head1',
    display_name: 'หัวหน้า',
    role: 'admin',
    is_admin: true,
    permissions: [],
    must_change_password: false,
  })

  const router = createRouter({
    history: createMemoryHistory(),
    routes: [{ path: '/stand/:projectId/gallery', name: 'stand-gallery', component: GalleryView }],
  })
  await router.push('/stand/10/gallery')
  await router.isReady()

  const host = document.createElement('div')
  document.body.appendChild(host)
  const app = createApp(GalleryView)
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

describe('GalleryView Phase 5 — 3-Mode Inspection & A4 Printing', () => {
  beforeEach(() => {
    syncSharedProject(null)
    vi.clearAllMocks()

    getProjectMock.mockResolvedValue(baseProject)
    listLayoutsMock.mockResolvedValue([baseLayout])
    fetchDashboardMock.mockResolvedValue(baseDashboard)
    fetchPublishedReleaseMock.mockResolvedValue(baseSnapshot)
    fetchSongMock.mockResolvedValue({
      id: 1,
      version: 2,
      issues: [],
      frames: [{ '0,0': '#00ff00' }],
      sheet: baseSnapshot.sheet,
    })
    fetchSeatPreviewMock.mockResolvedValue(baseSeatPreview)
    fetchRowSheetMock.mockImplementation(async (_lid, src) =>
      makeRowSheet(src === 'draft' ? 'draft' : 'published'),
    )
  })

  afterEach(() => {
    activeUnmount?.()
    activeUnmount = null
  })

  it('defaults to published source, supports Mode 1 seat preview, and handles unpublished song cleanly', async () => {
    const printSpy = vi.spyOn(window, 'print').mockImplementation(() => {})
    const host = await mountGallery()

    expect(fetchPublishedReleaseMock).toHaveBeenCalledWith(101, 1)
    expect(host.querySelector('[data-testid="gallery-draft-banner"]')).toBeNull()

    // Click seat A1 -> loads fetchSeatPreview(..., 'published')
    const seatA1 = Array.from(host.querySelectorAll<HTMLButtonElement>('button.rsg-seat')).find(
      (b) => (b.textContent ?? '').includes('A1'),
    )!
    seatA1.dispatchEvent(new Event('pointerdown', { bubbles: true, cancelable: true }))
    await flushUi()
    expect(fetchSeatPreviewMock).toHaveBeenCalledWith(101, 1, '0,0', 'published')
    expect(host.textContent ?? '').toContain('ที่นั่ง A1 · เพลงเปิด')

    findButton(host, 'พิมพ์ใบเพลงที่นั่งนี้').click()
    expect(printSpy).toHaveBeenCalledTimes(1)

    // Selecting unpublished song 2 in published mode shows helpful notice (not unhandled error)
    fetchPublishedReleaseMock.mockRejectedValueOnce(new StandApiError('not found', 404))
    const songSelect = host.querySelector<HTMLSelectElement>(
      'select[aria-label="เลือกเพลงตรวจรายที่นั่ง"]',
    )!
    songSelect.value = '2'
    songSelect.dispatchEvent(new Event('change'))
    await flushUi()
    expect(host.textContent ?? '').toContain('เพลงนี้ยังไม่ถูกเผยแพร่')
    printSpy.mockRestore()
  })

  it('refreshes the printable seat sheet when the source changes on another tab', async () => {
    fetchSeatPreviewMock.mockImplementation(async (_lid, _sid, _seat, source) => ({
      ...baseSeatPreview,
      title: source === 'draft' ? 'Draft seat sheet' : 'Published seat sheet',
    }))
    const host = await mountGallery()
    host.querySelector<HTMLButtonElement>('[data-testid="gallery-source-draft"]')!.click()
    await flushUi()
    findButton(host, 'A1').dispatchEvent(new Event('pointerdown', { bubbles: true, cancelable: true }))
    await flushUi()
    expect(host.querySelector('.gv-printable')?.textContent).toContain('Draft seat sheet')
    expect(host.querySelector('[data-testid="gallery-draft-banner"]')).not.toBeNull()

    findButton(host, 'ใบเช็กแถวพี่สตาฟ').click()
    await flushUi()
    host.querySelector<HTMLButtonElement>('[data-testid="gallery-source-published"]')!.click()
    await flushUi()
    findButton(host, 'รายที่นั่งมุมน้อง').click()
    await flushUi()

    expect(fetchSeatPreviewMock).toHaveBeenLastCalledWith(101, 1, '0,0', 'published')
    expect(host.querySelector('.gv-printable')?.textContent).toContain('Published seat sheet')
    expect(host.querySelector('[data-testid="gallery-draft-banner"]')).toBeNull()
  })

  it('renders Mode 2 row check sheet and Mode 3 conductor setlist with published/draft banner and drum filter', async () => {
    const host = await mountGallery()

    // Switch to Mode 2 (ใบเช็กแถวพี่สตาฟ)
    findButton(host, 'ใบเช็กแถวพี่สตาฟ').click()
    await flushUi()
    expect(fetchRowSheetMock).toHaveBeenCalledWith(101, 'published')
    expect(host.textContent ?? '').toContain('แถว 2')
    expect(host.textContent ?? '').toContain('สุดา ใจดี')
    expect(host.querySelector('[data-testid="gallery-draft-banner"]')).toBeNull()

    // Switch to Mode 3 (ใบคิวพี่กลองและต้นเสียงทั้งโชว์) -> reuses loaded published row-sheet
    findButton(host, 'ใบคิวพี่กลองและต้นเสียงทั้งโชว์').click()
    await flushUi()
    expect(fetchRowSheetMock).toHaveBeenCalledTimes(1)
    expect(host.textContent ?? '').toContain('นับเข้า 4 บีต')
    expect(host.textContent ?? '').toContain('ตึง ตึง ตึง 4')

    // Enable drum-only filter -> keeps กลองเปลี่ยนเพลง and hides คำร้อง
    const drumCheckbox = Array.from(host.querySelectorAll<HTMLInputElement>('input[type="checkbox"]')).find(
      (input) => (input.parentElement?.textContent ?? '').includes('เฉพาะคิวกลองและเปลี่ยนเพลง'),
    )!
    drumCheckbox.checked = true
    drumCheckbox.dispatchEvent(new Event('change'))
    await flushUi()
    expect(host.textContent ?? '').toContain('ตึง ตึง ตึง 4')
    expect(host.textContent ?? '').not.toContain('บรรทัด 1')

    // Switch to draft -> calls fetchRowSheet(101, 'draft') and renders prominent DRAFT banner
    host.querySelector<HTMLButtonElement>('[data-testid="gallery-source-draft"]')!.click()
    await flushUi()
    expect(fetchRowSheetMock).toHaveBeenLastCalledWith(101, 'draft')
    const draftBanner = host.querySelector('[data-testid="gallery-draft-banner"]')
    expect(draftBanner).not.toBeNull()
    expect(draftBanner?.textContent ?? '').toContain('DRAFT — ยังไม่เผยแพร่')
    expect(host.textContent ?? '').toContain('เพลงเปิด (ร่าง)')
  })

  it('surfaces row-sheet API errors distinctly from empty state and supports retry', async () => {
    fetchRowSheetMock.mockRejectedValueOnce(new Error('เซิร์ฟเวอร์ขัดข้องชั่วคราว'))
    const host = await mountGallery()

    findButton(host, 'ใบเช็กแถวพี่สตาฟ').click()
    await flushUi()
    expect(host.textContent ?? '').toContain('เซิร์ฟเวอร์ขัดข้องชั่วคราว')
    expect(host.textContent ?? '').not.toContain('ไม่มีแถวที่นั่งในผังนี้')

    findButton(host, 'ลองใหม่').click()
    await flushUi()
    expect(host.textContent ?? '').toContain('แถว 2')
  })

  it('explains pre-031 published song without release_id and offers row/conductor options (BUG-ST-09)', async () => {
    fetchDashboardMock.mockResolvedValue({
      ...baseDashboard,
      songs: [
        {
          id: 1,
          title: 'เพลงเก่า pre-031',
          version: 2,
          overview_enabled: false,
          published: true,
          show_code: '01',
          release_id: null,
        },
      ],
    })
    fetchPublishedReleaseMock.mockRejectedValue(new StandApiError('missing release_id', 404))
    const host = await mountGallery()

    expect(host.textContent ?? '').toContain('เผยแพร่ไว้ก่อนระบบ Release ID (pre-031)')
    expect(host.textContent ?? '').toContain('ดูใบเช็กแถวพี่สตาฟ (เผยแพร่)')

    // Draft row compilation failure surfaces guidance and resets on switch back to published
    findButton(host, 'ดูใบเช็กแถวพี่สตาฟ (เผยแพร่)').click()
    await flushUi()
    fetchRowSheetMock.mockRejectedValueOnce(new Error('คิวเพลงร่าง B ไม่สมบูรณ์'))
    host.querySelector<HTMLButtonElement>('[data-testid="gallery-source-draft"]')!.click()
    await flushUi()
    expect(host.textContent ?? '').toContain('คิวเพลงร่าง B ไม่สมบูรณ์')
    expect(host.textContent ?? '').toContain('ไปแก้ไขเพลงฉบับร่าง')

    findButton(host, 'ดูฉบับเผยแพร่ (Published)').click()
    await flushUi()
    expect(host.textContent ?? '').toContain('แถว 2')
    expect(host.querySelector('[data-testid="gallery-draft-banner"]')).toBeNull()
  })
})
