import { ref } from 'vue'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import type { StandLayout } from '@/types/stand'
import type {
  Dashboard,
  fetchDashboard as FetchDashboardFn,
  fetchSong as FetchSongFn,
  publishSong as PublishSongFn,
  saveSong as SaveSongFn,
  SongResponse,
} from '@/services/stand/rehearsal'
import type { AudioContextLike } from '@/lib/stand/metronome'
import type { TimelineSourceDoc } from '@/lib/stand/timelineCompiler'
import { StandApiError } from '@/services/stand/api'
import { readStudioDraft, studioDraftKey, writeStudioDraft } from '@/services/stand/studioDraftCache'
import { MAX_UNDO_STEPS, useStudioEditor } from '@/composables/stand/useStudioEditor'

const mockFetchDashboard = vi.fn<typeof FetchDashboardFn>()
const mockGetLayout = vi.fn<(layoutId: number) => Promise<StandLayout>>()
const mockFetchSong = vi.fn<typeof FetchSongFn>()
const mockSaveSong = vi.fn<typeof SaveSongFn>()
const mockPublishSong = vi.fn<typeof PublishSongFn>()

vi.mock('@/services/stand/layouts', () => ({
  getLayout: (id: number) => mockGetLayout(id),
}))

vi.mock('@/services/stand/rehearsal', async (importOriginal) => {
  const actual = await importOriginal<typeof import('@/services/stand/rehearsal')>()
  return {
    ...actual,
    fetchDashboard: (id: number) => mockFetchDashboard(id),
    fetchSong: (...args: Parameters<typeof FetchSongFn>) => mockFetchSong(...args),
    saveSong: (...args: Parameters<typeof SaveSongFn>) => mockSaveSong(...args),
    publishSong: (...args: Parameters<typeof PublishSongFn>) => mockPublishSong(...args),
  }
})

const sampleLayout: StandLayout = {
  id: 21,
  project_id: 7,
  name: 'อัฒจันทร์หลัก',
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
  updated_at: '2026-01-01T12:00:00Z',
}

const sampleDashboard: Dashboard = {
  version: 5,
  equipment_version: 3,
  zones_version: 2,
  equipment: {
    items: {
      เพลท: {
        kind: 'สองหน้า',
        states: {
          แดง: '#ff0000',
          ขาว: '#ffffff',
        },
      },
    },
    seats: {
      '0,0': [{ item: 'เพลท', hand: 'ขวา' }],
      '0,1': [{ item: 'เพลท', hand: 'ขวา' }],
    },
  },
  songs: [
    {
      id: 99,
      title: 'เพลงเชียร์ 1',
      version: 4,
      overview_enabled: true,
      published: true,
      has_unpublished_changes: false,
      is_timeline_persisted: false,
    },
  ],
  roster: [],
  zones: [
    {
      id: 10,
      name: 'โซนซ้าย',
      cells: [{ row: 0, col: 0 }],
      color_hex: '#2563eb',
    },
  ],
}

function makeTimelineDoc(): TimelineSourceDoc {
  return {
    schema_version: 1,
    ticks_per_beat: 1,
    main_clips: [
      {
        id: 'c1',
        duration_beats: 4,
        signal: 'คิวเปิด',
        kind: 'นับ',
        line: null,
        highlight: '',
        movement_confirmed: true,
        moves: {
          '0,0': [
            {
              action: 'ยก',
              hand: 'ขวา',
              item: 'เพลท',
              state: 'แดง',
              appearance: '#ff0000',
              visible: true,
              retrigger: false,
            },
          ],
        },
        targets: { '0,0': '#ff0000' },
      },
      {
        id: 'c2',
        duration_beats: 4,
        signal: 'คิวเปลี่ยนสี',
        kind: 'คำร้อง',
        line: 1,
        highlight: 'เฮ้',
        movement_confirmed: true,
        moves: {
          '0,0': [
            {
              action: 'พลิก',
              hand: 'ขวา',
              item: 'เพลท',
              state: 'ขาว',
              appearance: '#ffffff',
              visible: true,
              retrigger: false,
            },
          ],
        },
        targets: { '0,0': '#ffffff' },
      },
    ],
    lyric_blocks: [
      {
        id: 'lb1',
        start_beat: 4,
        duration_beats: 4,
        kind: 'คำร้อง',
        line_no: 1,
        text: 'เฮ้ สู้ๆ',
        highlight: 'เฮ้',
      },
    ],
    lyric_sync_locked: true,
    overlay_tracks: [],
    sections: [],
  }
}

function makeSongResponse(overrides: Partial<SongResponse> = {}): SongResponse {
  return {
    id: 99,
    version: 4,
    sheet: {
      title: 'เพลงเชียร์ 1',
      bpm: 120,
      meter: '4/4',
      lyrics: ['เฮ้ สู้ๆ'],
      cues: [],
    },
    issues: [],
    frames: [],
    equipment_version: 3,
    zones_version: 2,
    layout_updated_at: '2026-01-01T12:00:00Z',
    default_beats: 8,
    count_in_beats: 4,
    is_timeline_persisted: false,
    timeline: makeTimelineDoc(),
    timeline_upgrade_blocker: null,
    ...overrides,
  }
}

function makeFakeAudioContext(): { ctx: AudioContextLike; closed: () => boolean } {
  let isClosed = false
  let state: AudioContextState = 'running'
  const ctx: AudioContextLike = {
    get currentTime() {
      return 1.0
    },
    get state() {
      return state
    },
    destination: {},
    createOscillator: () => ({
      type: 'triangle',
      frequency: {
        setValueAtTime: vi.fn<(value: number, startTime: number) => void>(),
        exponentialRampToValueAtTime: vi.fn<(value: number, endTime: number) => void>(),
      },
      connect: vi.fn<(destination: unknown) => void>(),
      start: vi.fn<(when?: number) => void>(),
      stop: vi.fn<(when?: number) => void>(),
    }),
    createGain: () => ({
      gain: {
        setValueAtTime: vi.fn<(value: number, startTime: number) => void>(),
        exponentialRampToValueAtTime: vi.fn<(value: number, endTime: number) => void>(),
      },
      connect: vi.fn<(destination: unknown) => void>(),
    }),
    resume: vi.fn<() => Promise<void>>(async () => {
      state = 'running'
    }),
    close: vi.fn<() => Promise<void>>(async () => {
      isClosed = true
      state = 'closed'
    }),
  }
  return { ctx, closed: () => isClosed }
}

describe('useStudioEditor (Phase 3C)', () => {
  beforeEach(() => {
    vi.useFakeTimers()
    localStorage.clear()
    mockGetLayout.mockReset()
    mockFetchDashboard.mockReset()
    mockFetchSong.mockReset()
    mockSaveSong.mockReset()
    mockPublishSong.mockReset()
  })

  afterEach(() => {
    vi.useRealTimers()
    vi.restoreAllMocks()
  })

  it('loads hydrated legacy song purely (compiles preview without issuing PUT)', async () => {
    mockFetchSong.mockResolvedValueOnce(makeSongResponse({ is_timeline_persisted: false }))

    const editor = useStudioEditor({
      projectId: () => 7,
      userId: () => 42,
      canEdit: () => true,
    })

    await editor.loadExistingSong(sampleLayout, sampleDashboard, 99)

    expect(mockFetchSong).toHaveBeenCalledWith(21, 99)
    expect(mockSaveSong).not.toHaveBeenCalled()
    expect(editor.isTimelinePersisted.value).toBe(false)
    expect(editor.isBlockedLegacy.value).toBe(false)
    expect(editor.compileFatalError.value).toBe('')
    expect(editor.compiled.value?.cues).toHaveLength(2)
    expect(editor.currentFrameColors.value['0,0']).toBe('#ff0000')
    expect(editor.reviewedRevisions.value).toEqual({
      equipmentVersion: 3,
      zonesVersion: 2,
      layoutUpdatedAt: '2026-01-01T12:00:00Z',
    })

    // Onion skin exposes previous frame colors when moving to cue 2
    editor.onionSkin.value = true
    editor.seekBeat(4)
    expect(editor.currentFrameColors.value['0,0']).toBe('#ffffff')
    expect(editor.previousFrameColors.value['0,0']).toBe('#ff0000')

    editor.dispose()
  })

  it('blocks Studio editing and API writes for oversized / non-convertible legacy songs', async () => {
    mockFetchSong.mockResolvedValueOnce(
      makeSongResponse({
        is_timeline_persisted: false,
        timeline: null,
        timeline_upgrade_blocker: {
          code: 'ERR-STAND-TIMELINE-LIMIT-EXCEEDED',
          message: 'เพลงมีคิวมากกว่า 256 คิว กรุณาแก้ผ่านตัวแก้คิวแบบเดิม',
        },
      }),
    )

    const editor = useStudioEditor({
      projectId: () => 7,
      userId: () => 42,
      canEdit: () => true,
    })

    await editor.loadExistingSong(sampleLayout, sampleDashboard, 99)

    expect(editor.isBlockedLegacy.value).toBe(true)
    expect(editor.readOnly.value).toBe(true)
    expect(editor.canPublish.value).toBe(false)
    expect(editor.setTitle('เปลี่ยนชื่อไม่ได้')).toBe(false)
    expect(await editor.saveDraft()).toBe(false)
    expect(await editor.publishDraft()).toBe(false)
    expect(mockSaveSong).not.toHaveBeenCalled()
    expect(mockPublishSong).not.toHaveBeenCalled()

    editor.dispose()
  })

  it('enforces 50-step Undo/Redo cap and coalesces drag transactions with Esc cancel', async () => {
    mockFetchSong.mockResolvedValueOnce(makeSongResponse())
    const editor = useStudioEditor({
      projectId: () => 7,
      userId: () => 42,
      canEdit: () => true,
    })
    await editor.loadExistingSong(sampleLayout, sampleDashboard, 99)

    // Push 55 distinct title mutations -> cap at MAX_UNDO_STEPS (50)
    for (let i = 1; i <= 55; i += 1) {
      editor.setTitle(`เพลงรุ่น ${i}`)
    }
    expect(editor.undoCount.value).toBe(MAX_UNDO_STEPS)
    expect(editor.title.value).toBe('เพลงรุ่น 55')

    for (let i = 0; i < MAX_UNDO_STEPS; i += 1) {
      expect(editor.undo()).toBe(true)
    }
    expect(editor.undoCount.value).toBe(0)
    expect(editor.title.value).toBe('เพลงรุ่น 5')
    expect(editor.redoCount.value).toBe(MAX_UNDO_STEPS)

    expect(editor.redo()).toBe(true)
    expect(editor.title.value).toBe('เพลงรุ่น 6')

    // Drag transaction: 10 trim updates coalesce into exactly 1 Undo step
    const undoBeforeDrag = editor.undoCount.value
    editor.beginTransaction()
    for (let beats = 5; beats <= 14; beats += 1) {
      editor.trimClip('c1', beats)
    }
    expect(editor.doc.value.main_clips[0]!.duration_beats).toBe(14)
    expect(editor.undoCount.value).toBe(undoBeforeDrag)
    expect(editor.commitTransaction()).toBe(true)
    expect(editor.undoCount.value).toBe(undoBeforeDrag + 1)

    // Undo once reverts all 10 drag mutations back to 4 beats
    expect(editor.undo()).toBe(true)
    expect(editor.doc.value.main_clips[0]!.duration_beats).toBe(4)

    // Esc cancel during drag restores pre-drag state without adding an Undo step
    const undoBeforeCancel = editor.undoCount.value
    editor.beginTransaction()
    editor.trimClip('c1', 20)
    expect(editor.doc.value.main_clips[0]!.duration_beats).toBe(20)
    expect(editor.cancelTransaction()).toBe(true)
    expect(editor.doc.value.main_clips[0]!.duration_beats).toBe(4)
    expect(editor.undoCount.value).toBe(undoBeforeCancel)

    editor.dispose()
  })

  it('debounces crash-recovery draft at 1.5s, detects dependency drift on reload, applies recovery, and clears after save', async () => {
    const nowMs = 1_700_000_000_000
    mockFetchSong.mockResolvedValueOnce(makeSongResponse())

    const editor = useStudioEditor({
      projectId: () => 7,
      userId: () => 42,
      canEdit: () => true,
      now: () => nowMs,
    })
    await editor.loadExistingSong(sampleLayout, sampleDashboard, 99)

    editor.setTitle('เพลงเชียร์ฉบับกู้คืน')
    expect(localStorage.getItem(studioDraftKey(42, 99))).toBeNull()

    // Before 1.5s debounce -> still not written
    vi.advanceTimersByTime(1_000)
    expect(localStorage.getItem(studioDraftKey(42, 99))).toBeNull()

    // At 1.5s -> written with base versions
    vi.advanceTimersByTime(500)
    const savedLocal = readStudioDraft(42, 99, nowMs)
    expect(savedLocal).not.toBeNull()
    expect(savedLocal?.title).toBe('เพลงเชียร์ฉบับกู้คืน')
    expect(savedLocal?.baseSongVersion).toBe(4)
    expect(savedLocal?.baseEquipmentVersion).toBe(3)
    expect(savedLocal?.baseZonesVersion).toBe(2)

    // Reload when server equipment_version bumped 3 -> 4 (dependency drift)
    mockFetchSong.mockResolvedValueOnce(makeSongResponse({ equipment_version: 4 }))
    await editor.loadExistingSong(sampleLayout, { ...sampleDashboard, equipment_version: 4 }, 99)

    // Must NOT overwrite server title automatically
    expect(editor.title.value).toBe('เพลงเชียร์ 1')
    expect(editor.recoveryState.value?.status).toBe('recoverable_with_drift')
    expect(editor.recoveryState.value?.driftDetails.length).toBeGreaterThan(0)

    // Apply recovery -> restores title and raises drift notice
    expect(editor.applyRecoveryDraft()).toBe(true)
    expect(editor.title.value).toBe('เพลงเชียร์ฉบับกู้คืน')
    expect(editor.dirty.value).toBe(true)
    expect(editor.dependencyDriftNotice.value).toContain('v3')
    expect(editor.dependencyDriftNotice.value).toContain('v4')

    // Saving successfully clears localStorage recovery draft
    mockSaveSong.mockResolvedValueOnce({
      id: 99,
      version: 5,
      issues: [],
      frames: [],
      is_timeline_persisted: true,
      sheet: { title: 'เพลงเชียร์ฉบับกู้คืน', bpm: 120, meter: '4/4', lyrics: ['เฮ้ สู้ๆ'], cues: [] },
    })
    expect(await editor.saveDraft()).toBe(true)
    expect(editor.saveStatus.value).toBe('saved')
    expect(editor.dirty.value).toBe(false)
    expect(readStudioDraft(42, 99, nowMs)).toBeNull()

    // Verify wire payload sent sheet.cues=[] and timeline doc
    const [, , payload] = mockSaveSong.mock.calls[0]!
    expect(payload.sheet.cues).toEqual([])
    expect(payload.timeline?.schema_version).toBe(1)

    editor.dispose()
  })

  it('reloads the inputs for the visible preview before a manual publish retry', async () => {
    mockFetchSong.mockResolvedValueOnce(makeSongResponse({ is_timeline_persisted: true }))
    const editor = useStudioEditor({
      projectId: () => 7,
      userId: () => 42,
      canEdit: () => true,
    })
    await editor.loadExistingSong(sampleLayout, sampleDashboard, 99)
    expect(editor.currentFrameColors.value).toEqual({ '0,0': '#ff0000' })

    const updatedLayout = { ...sampleLayout, updated_at: '2026-01-02T12:00:00.000001Z' }
    mockGetLayout.mockResolvedValueOnce(updatedLayout)
    mockFetchDashboard.mockResolvedValueOnce({
      ...sampleDashboard,
      equipment_version: 5,
      zones_version: 3,
      equipment: {
        ...sampleDashboard.equipment,
        items: { เพลท: { kind: 'สองหน้า', states: { แดง: '#00ff00', ขาว: '#ffffff' } } },
      },
    })
    const updatedTimeline = makeTimelineDoc()
    updatedTimeline.main_clips[0]!.targets = { '0,0': '#00ff00' }
    mockFetchSong.mockResolvedValueOnce(makeSongResponse({
      is_timeline_persisted: true,
      timeline: updatedTimeline,
      equipment_version: 5,
      zones_version: 3,
      layout_updated_at: '2026-01-02T12:00:00.000001+00:00',
    }))
    mockPublishSong.mockRejectedValueOnce(new StandApiError(
      'อุปกรณ์มีการเปลี่ยนแปลง', 409, 'ERR-STAND-VERSION-CONFLICT',
    ))

    expect(await editor.publishDraft()).toBe(false)
    expect(mockPublishSong).toHaveBeenCalledTimes(1)
    expect(editor.currentFrameColors.value).toEqual({ '0,0': '#00ff00' })
    expect(editor.dependencyDriftNotice.value).toContain('ตรวจทาน')

    mockPublishSong.mockResolvedValueOnce({ published: true, release_id: 'rel-retry' })
    expect(await editor.publishDraft()).toBe(true)
    expect(mockPublishSong).toHaveBeenLastCalledWith(21, 99, 4, {
      equipment_version: 5,
      zones_version: 3,
      layout_updated_at: '2026-01-02T12:00:00.000001+00:00',
    })
    editor.dispose()
  })

  it('keeps publishing blocked when the returned song and preview input revisions differ', async () => {
    mockFetchSong.mockResolvedValue(makeSongResponse({
      is_timeline_persisted: true,
      layout_updated_at: '2026-01-01T12:00:00.000001Z',
    }))
    const editor = useStudioEditor({ projectId: () => 7, userId: () => 42, canEdit: () => true })
    await editor.loadExistingSong(sampleLayout, sampleDashboard, 99)
    expect(editor.reviewedRevisions.value).toBeNull()
    expect(editor.canPublish.value).toBe(false)
    expect(await editor.publishDraft()).toBe(false)
    expect(mockPublishSong).not.toHaveBeenCalled()
    editor.dispose()
  })

  it('freezes document edits until an in-flight save finishes and then allows further edits', async () => {
    mockFetchSong.mockResolvedValueOnce(makeSongResponse({ is_timeline_persisted: true }))
    const editor = useStudioEditor({ projectId: () => 7, userId: () => 42, canEdit: () => true })
    await editor.loadExistingSong(sampleLayout, sampleDashboard, 99)
    editor.setTitle('Sent title')
    let finish!: (value: SongResponse & { id: number }) => void
    mockSaveSong.mockReturnValueOnce(new Promise((resolve) => { finish = resolve }))

    const saving = editor.saveDraft()
    expect(editor.readOnly.value).toBe(true)
    expect(editor.setTitle('Later title')).toBe(false)
    expect(await editor.saveDraft()).toBe(false)
    expect(await editor.publishDraft()).toBe(false)
    finish({ ...makeSongResponse({ version: 5 }), id: 99 })

    expect(await saving).toBe(true)
    expect(mockSaveSong.mock.calls[0]?.[2].sheet.title).toBe('Sent title')
    expect(editor.title.value).toBe('Sent title')
    expect(editor.setTitle('Later title')).toBe(true)
    expect(editor.dirty.value).toBe(true)
    editor.dispose()
  })

  it('drops the prior document and does not write recovery under a new account after a failed save', async () => {
    const user = ref(42)
    mockFetchSong.mockResolvedValueOnce(makeSongResponse({ is_timeline_persisted: true }))
    const editor = useStudioEditor({ projectId: () => 7, userId: () => user.value, canEdit: () => true })
    await editor.loadExistingSong(sampleLayout, sampleDashboard, 99)
    editor.setTitle('Private draft')
    mockSaveSong.mockImplementationOnce(async () => {
      user.value = 43
      throw new StandApiError('Session changed', 401)
    })

    expect(await editor.saveDraft()).toBe(false)
    vi.advanceTimersByTime(1500)
    expect(localStorage.getItem(studioDraftKey(43, 99))).toBeNull()
    expect(editor.title.value).toBe('')
    expect(editor.layout.value).toBeNull()
    expect(await editor.saveDraft()).toBe(false)
    expect(mockSaveSong).toHaveBeenCalledTimes(1)
    editor.dispose()
  })

  it('does not restore an older local draft over the newer server version', async () => {
    writeStudioDraft({
      userId: 42, projectId: 7, layoutId: 21, songId: 99,
      baseSongVersion: 3, baseEquipmentVersion: 3, baseZonesVersion: 2,
      title: 'Old recovery title', bpm: 120, meter: '4/4', countInBeats: 0, lyrics: [],
      timeline: makeTimelineDoc(),
    })
    mockFetchSong.mockResolvedValueOnce(makeSongResponse({ is_timeline_persisted: true }))
    const editor = useStudioEditor({ projectId: () => 7, userId: () => 42, canEdit: () => true })
    await editor.loadExistingSong(sampleLayout, sampleDashboard, 99)
    expect(editor.recoveryState.value?.status).toBe('stale_song_version')
    expect(editor.applyRecoveryDraft()).toBe(false)
    expect(editor.title.value).toBe(makeSongResponse().sheet.title)
    expect(editor.dirty.value).toBe(false)
    editor.discardRecoveryDraft()
    expect(localStorage.getItem(studioDraftKey(42, 99))).toBeNull()
    editor.dispose()
  })

  it('saves an existing 48-beat count-in unchanged', async () => {
    mockFetchSong.mockResolvedValueOnce(makeSongResponse({ count_in_beats: 48 }))
    mockSaveSong.mockResolvedValueOnce({ ...makeSongResponse({ version: 5 }), id: 99 })
    const editor = useStudioEditor({ projectId: () => 7, userId: () => 42, canEdit: () => true })
    await editor.loadExistingSong(sampleLayout, sampleDashboard, 99)
    editor.setTitle('Only the title changed')
    expect(await editor.saveDraft()).toBe(true)
    expect(mockSaveSong.mock.calls[0]?.[2].count_in_beats).toBe(48)
    editor.dispose()
  })

  it('publishes cleanly with non-blocking BAR_ALIGNMENT_WARNING and reports live-song 409', async () => {
    mockFetchSong.mockResolvedValueOnce(makeSongResponse({ is_timeline_persisted: true }))
    const editor = useStudioEditor({
      projectId: () => 7,
      userId: () => 42,
      canEdit: () => true,
    })
    await editor.loadExistingSong(sampleLayout, sampleDashboard, 99)

    mockPublishSong.mockResolvedValueOnce({
      published: true,
      release_id: 'rel-1',
      warnings: [
        {
          severity: 'warning',
          code: 'BAR_ALIGNMENT_WARNING',
          slice_index: null,
          beat: 6,
          seat: null,
          track_ids: [],
          message: 'ความยาวรวม 6 บีต ไม่ลงตัวกับห้อง 4/4',
        },
      ],
    })

    expect(await editor.publishDraft()).toBe(true)
    expect(editor.publishWarnings.value).toHaveLength(1)
    expect(editor.publishWarnings.value[0]?.code).toBe('BAR_ALIGNMENT_WARNING')
    expect(editor.hasPublishedRelease.value).toBe(true)

    // Live song active conflict
    mockPublishSong.mockRejectedValueOnce(
      new StandApiError('เพลงกำลังใช้งานในโหมดซ้อมสด', 409, 'ERR-STAND-LIVE-SONG-ACTIVE'),
    )
    expect(await editor.publishDraft()).toBe(false)
    expect(editor.errorMsg.value).toContain('ซ้อมสด')

    editor.dispose()
  })

  it('preserves local draft and sets accurate saveStatus on 503 and 409 save errors', async () => {
    const nowMs = 1_700_000_000_000
    mockFetchSong.mockResolvedValueOnce(makeSongResponse({ is_timeline_persisted: true }))
    const editor = useStudioEditor({
      projectId: () => 7,
      userId: () => 42,
      canEdit: () => true,
      now: () => nowMs,
    })
    await editor.loadExistingSong(sampleLayout, sampleDashboard, 99)

    editor.setTitle('แก้ไขก่อนชน 503')

    // 503 feature flag disabled
    mockSaveSong.mockRejectedValueOnce(
      new StandApiError(
        'ระบบยังไม่เปิดบันทึก Studio v1',
        503,
        'ERR-STAND-V1-WRITES-DISABLED',
      ),
    )
    expect(await editor.saveDraft()).toBe(false)
    expect(editor.dirty.value).toBe(true)
    expect(editor.saveStatus.value).toBe('dirty')
    expect(editor.errorMsg.value).toContain('Studio v1')
    expect(readStudioDraft(42, 99, nowMs)?.title).toBe('แก้ไขก่อนชน 503')

    // 409 OCC version conflict
    mockSaveSong.mockRejectedValueOnce(
      new StandApiError('เวอร์ชันเพลงไม่ตรงกับเซิร์ฟเวอร์', 409, 'ERR-STAND-VERSION-CONFLICT'),
    )
    expect(await editor.saveDraft()).toBe(false)
    expect(editor.dirty.value).toBe(true)
    expect(editor.saveStatus.value).toBe('conflict')
    expect(readStudioDraft(42, 99, nowMs)?.title).toBe('แก้ไขก่อนชน 503')

    editor.dispose()
  })

  it('creates new song with creation_key, fetches reviewedRevisions after create, and cleans up playback/metronome on dispose', async () => {
    let clockMs = 10_000
    const fakeAudio = makeFakeAudioContext()
    const rafCallbacks: FrameRequestCallback[] = []
    vi.stubGlobal('requestAnimationFrame', (cb: FrameRequestCallback) => {
      rafCallbacks.push(cb)
      return rafCallbacks.length
    })
    vi.stubGlobal('cancelAnimationFrame', vi.fn<(handle: number) => void>())

    const editor = useStudioEditor({
      projectId: () => 7,
      userId: () => 42,
      canEdit: () => true,
      now: () => clockMs,
      idFactory: () => 'gen-id-1',
      createAudioContext: () => fakeAudio.ctx,
    })
    editor.initNewSong(sampleLayout, sampleDashboard)
    expect(editor.songId.value).toBe(0)
    expect(editor.creationKey.value).toBe('gen-id-1')

    // Start playback with metronome enabled -> advances playheadBeat by elapsed ms * bpm / 60000
    editor.setMetronomeEnabled(true)
    editor.play()
    expect(editor.isPlaying.value).toBe(true)
    clockMs += 500 // at 120 BPM -> +1 beat
    rafCallbacks.shift()?.(clockMs)
    expect(editor.playheadBeat.value).toBeCloseTo(1, 3)

    // Save new song -> fetches reviewedRevisions via fetchSong
    mockSaveSong.mockResolvedValueOnce({
      id: 105,
      version: 1,
      issues: [],
      frames: [],
      is_timeline_persisted: true,
      sheet: { title: 'เพลงใหม่', bpm: 120, meter: '4/4', lyrics: [], cues: [] },
    })
    mockFetchSong.mockResolvedValueOnce(
      makeSongResponse({ id: 105, version: 1, equipment_version: 3, zones_version: 2 }),
    )
    expect(await editor.saveDraft()).toBe(true)
    expect(editor.songId.value).toBe(105)
    expect(mockFetchSong).toHaveBeenCalledWith(21, 105)
    expect(editor.reviewedRevisions.value?.equipmentVersion).toBe(3)

    editor.dispose()
    expect(editor.isPlaying.value).toBe(false)
    expect(fakeAudio.closed()).toBe(true)
  })
})
