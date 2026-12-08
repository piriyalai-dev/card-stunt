import { ref } from 'vue'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import type { StandLayout } from '@/types/stand'
import type {
  Dashboard,
  fetchDashboard as FetchDashboardFn,
  fetchPatterns as FetchPatternsFn,
  fetchSong as FetchSongFn,
  PatternsResponse,
  publishSong as PublishSongFn,
  savePatterns as SavePatternsFn,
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
const mockFetchPatterns = vi.fn<typeof FetchPatternsFn>()
const mockSavePatterns = vi.fn<typeof SavePatternsFn>()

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
    fetchPatterns: (...args: Parameters<typeof FetchPatternsFn>) => mockFetchPatterns(...args),
    savePatterns: (...args: Parameters<typeof SavePatternsFn>) => mockSavePatterns(...args),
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

function makeFakeAudioContext(): {
  ctx: AudioContextLike
  closed: () => boolean
  scheduledFreqs: Array<{ freq: number; time: number }>
  advanceTime: (deltaSec: number) => void
} {
  let isClosed = false
  let state: AudioContextState = 'running'
  let currentTime = 1.0
  const scheduledFreqs: Array<{ freq: number; time: number }> = []
  const ctx: AudioContextLike = {
    get currentTime() {
      return currentTime
    },
    get state() {
      return state
    },
    destination: {},
    createOscillator: () => ({
      type: 'triangle',
      frequency: {
        setValueAtTime: vi.fn<(value: number, startTime: number) => void>((value, startTime) => {
          scheduledFreqs.push({ freq: value, time: startTime })
        }),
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
  return {
    ctx,
    closed: () => isClosed,
    scheduledFreqs,
    advanceTime: (deltaSec: number) => {
      currentTime += deltaSec
    },
  }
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
    mockFetchPatterns.mockReset()
    mockSavePatterns.mockReset()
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

  it('creates a wave track+clip in 1 Undo step, bakes Wave cleanly, and undoes/redoes back to the single wave', async () => {
    let seq = 0
    mockFetchSong.mockResolvedValueOnce(makeSongResponse({ is_timeline_persisted: true }))
    const editor = useStudioEditor({
      projectId: () => 7,
      userId: () => 42,
      canEdit: () => true,
      idFactory: () => `w-${++seq}`,
    })
    await editor.loadExistingSong(sampleLayout, sampleDashboard, 99)

    // Create new track + wave clip in ONE Undo step
    const created = editor.createWaveClipAction({
      trackId: null,
      newTrackName: 'เวฟเปิดโชว์',
      clip: {
        start_beat: 0,
        duration_beats: 6,
        label: 'เวฟซ้ายไปขวา',
        target: { type: 'global', zone_id: null, seats: [] },
        move: { action: 'ยก', hand: 'ขวา', item: 'เพลท', state: 'ขาว', visible: true },
        wave: {
          direction: 'left_to_right',
          step_beats: 1,
          hold_mode: 'until_clip_end',
          hold_beats: null,
        },
      },
    })
    expect(created.ok).toBe(true)
    expect(editor.undoCount.value).toBe(1)
    expect(editor.doc.value.overlay_tracks).toHaveLength(1)
    expect(editor.selectedOverlayClip.value?.wave?.direction).toBe('left_to_right')

    const waveTrackId = editor.selectedOverlayTrackId.value
    const waveClipId = editor.selectedOverlayClipId.value

    // Attempting to split Wave clip directly is rejected without adding undo step
    const splitBlocked = editor.splitOverlayClipAction(waveTrackId, waveClipId, 3)
    expect(splitBlocked).toEqual({
      ok: false,
      reason: expect.stringContaining('Bake Wave'),
    })
    expect(editor.undoCount.value).toBe(1)

    // Bake Wave -> 2 seats (0,0 & 0,1) with until_clip_end -> 2 non-overlapping tracks in 1 Undo step
    const baked = editor.bakeWaveClipAction(waveTrackId, waveClipId)
    expect(baked.ok).toBe(true)
    expect(editor.undoCount.value).toBe(2)
    expect(editor.doc.value.overlay_tracks).toHaveLength(2)
    expect(editor.selectedOverlayClip.value?.wave).toBeNull()

    // Undo restores single Wave clip; Undo again removes track+clip completely!
    expect(editor.undo()).toBe(true)
    expect(editor.doc.value.overlay_tracks).toHaveLength(1)
    expect(editor.doc.value.overlay_tracks[0]!.clips[0]!.wave).not.toBeNull()

    expect(editor.redo()).toBe(true)
    expect(editor.doc.value.overlay_tracks).toHaveLength(2)

    expect(editor.undo()).toBe(true)
    expect(editor.undo()).toBe(true)
    expect(editor.doc.value.overlay_tracks).toHaveLength(0)

    editor.dispose()
  })

  it('splits non-wave overlays with is_continuation=true and manages sections with Undo/Redo', async () => {
    let seq = 0
    mockFetchSong.mockResolvedValueOnce(makeSongResponse({ is_timeline_persisted: true }))
    const editor = useStudioEditor({
      projectId: () => 7,
      userId: () => 42,
      canEdit: () => true,
      idFactory: () => `ov-${++seq}`,
    })
    await editor.loadExistingSong(sampleLayout, sampleDashboard, 99)

    const tr = editor.addOverlayTrackAction({ name: 'แทร็กโบก' })
    expect(tr.ok).toBe(true)
    const trackId = tr.ok ? tr.affectedId : ''

    const clip = editor.addOverlayClipAction(trackId, {
      start_beat: 0,
      duration_beats: 6,
      target: { type: 'seats', zone_id: null, seats: ['0,0'] },
      move: { action: 'โบก', hand: 'ขวา', item: 'เพลท', state: 'ขาว', visible: true, retrigger: true },
    })
    expect(clip.ok).toBe(true)
    const clipId = clip.ok ? clip.affectedId : ''

    const split = editor.splitOverlayClipAction(trackId, clipId, 3)
    expect(split.ok).toBe(true)
    expect(editor.selectedOverlayClip.value?.is_continuation).toBe(true)
    expect(editor.compiled.value?.has_errors).toBe(false)

    // Add, update, and delete section marker (mutually exclusive selection)
    const sec = editor.addSectionAction({ label: 'Intro', start_beat: 0, duration_beats: 4, color_key: 'amber' })
    expect(sec.ok).toBe(true)
    const secId = sec.ok ? sec.affectedId : ''
    expect(editor.selectedSectionId.value).toBe(secId)
    expect(editor.selectedOverlayClipId.value).toBe('')

    expect(editor.updateSectionAction(secId, { label: 'Verse 1', color_key: 'blue' })).toBe(true)
    expect(editor.selectedSection.value?.label).toBe('Verse 1')

    expect(editor.deleteSectionAction(secId)).toBe(true)
    expect(editor.doc.value.sections).toHaveLength(0)
    expect(editor.selectedSectionId.value).toBe('')

    expect(editor.undo()).toBe(true)
    expect(editor.doc.value.sections).toHaveLength(1)

    editor.dispose()
  })

  it('supports Ripple Edit mode (with Sync-Lock + Undo restoration) and Rolling Trim', async () => {
    let seq = 0
    mockFetchSong.mockResolvedValueOnce(makeSongResponse({ is_timeline_persisted: true }))
    const editor = useStudioEditor({
      projectId: () => 7,
      userId: () => 42,
      canEdit: () => true,
      idFactory: () => `rip-${++seq}`,
    })
    await editor.loadExistingSong(sampleLayout, sampleDashboard, 99)

    // Add synced track [0,4) + unlocked track [4,8)
    const trSync = editor.addOverlayTrackAction({ name: 'ซิงก์', sync_locked: true })
    const trFree = editor.addOverlayTrackAction({ name: 'อิสระ', sync_locked: false })
    const syncId = trSync.ok ? trSync.affectedId : ''
    const freeId = trFree.ok ? trFree.affectedId : ''
    editor.addOverlayClipAction(syncId, {
      start_beat: 0,
      duration_beats: 4,
      target: { type: 'seats', zone_id: null, seats: ['0,0'] },
      move: { action: 'ยก', hand: 'ขวา', item: 'เพลท', state: 'ขาว', visible: true },
    })
    editor.addOverlayClipAction(freeId, {
      start_beat: 4,
      duration_beats: 4,
      target: { type: 'seats', zone_id: null, seats: ['0,1'] },
      move: { action: 'ยก', hand: 'ขวา', item: 'เพลท', state: 'ขาว', visible: true },
    })

    // Switch to Ripple mode and delete c1 [0,4) -> deletes synced [0,4), shifts synced lyric 4->0, keeps unlocked track at 4!
    editor.setEditMode('ripple')
    expect(editor.deleteClip('c1')).toBe(true)
    expect(editor.doc.value.overlay_tracks[0]!.clips).toHaveLength(0)
    expect(editor.doc.value.overlay_tracks[1]!.clips[0]!.start_beat).toBe(4)
    expect(editor.doc.value.lyric_blocks[0]!.start_beat).toBe(0)

    // Undo restores both c1 and the deleted synced overlay clip in 1 step!
    expect(editor.undo()).toBe(true)
    expect(editor.doc.value.main_clips).toHaveLength(2)
    expect(editor.doc.value.overlay_tracks[0]!.clips).toHaveLength(1)
    expect(editor.doc.value.lyric_blocks[0]!.start_beat).toBe(4)

    // Rolling Trim shifts c1/c2 boundary keeping totalBeats = 8 and leaving other tracks untouched
    editor.setEditMode('rolling')
    expect(editor.rollingTrimClips('c1', 2)).toBe(true)
    expect(editor.doc.value.main_clips[0]!.duration_beats).toBe(6)
    expect(editor.doc.value.main_clips[1]!.duration_beats).toBe(2)
    expect(editor.totalBeats.value).toBe(8)
    expect(editor.doc.value.lyric_blocks[0]!.start_beat).toBe(4)

    editor.dispose()
  })

  it('restores synced content when a Ripple trim returns to the original duration', async () => {
    const timeline = makeTimelineDoc()
    timeline.lyric_blocks[0]!.start_beat = 2
    timeline.lyric_blocks[0]!.duration_beats = 2
    mockFetchSong.mockResolvedValueOnce(makeSongResponse({ timeline }))
    const editor = useStudioEditor({ projectId: () => 7, userId: () => 42, canEdit: () => true })
    await editor.loadExistingSong(sampleLayout, sampleDashboard, 99)
    editor.setEditMode('ripple')

    editor.beginTransaction()
    editor.trimClip('c1', 2)
    expect(editor.doc.value.lyric_blocks).toEqual([])
    editor.trimClip('c1', 4)
    expect(editor.commitTransaction()).toBe(false)
    expect(editor.doc.value).toEqual(timeline)
    expect(editor.dirty.value).toBe(false)
    expect(editor.undoCount.value).toBe(0)
    editor.dispose()
  })

  it.each(['move', 'trim right', 'trim left'])('keeps the continuation after overlay %s returns to its starting position', async (operation) => {
    mockFetchSong.mockResolvedValueOnce(makeSongResponse())
    const editor = useStudioEditor({ projectId: () => 7, userId: () => 42, canEdit: () => true })
    await editor.loadExistingSong(sampleLayout, sampleDashboard, 99)
    const track = editor.addOverlayTrackAction()
    if (!track.ok) throw new Error(track.reason)
    const clip = editor.addOverlayClipAction(track.affectedId, {
      start_beat: 0,
      duration_beats: 8,
      move: { action: 'ยก', hand: 'ขวา', retrigger: true },
    })
    if (!clip.ok) throw new Error(clip.reason)
    const continuation = editor.splitOverlayClipAction(track.affectedId, clip.affectedId, 4)
    if (!continuation.ok) throw new Error(continuation.reason)
    const original = editor.doc.value
    const secondClip = () => editor.doc.value.overlay_tracks[0]!.clips[1]!
    const drag = (returning: boolean) => {
      if (operation === 'move') editor.moveOverlayClipAction(track.affectedId, clip.affectedId, returning ? 0 : 1)
      else if (operation === 'trim right') editor.trimOverlayClipAction(track.affectedId, clip.affectedId, returning ? 4 : 3)
      else editor.trimOverlayClipLeftAction(track.affectedId, continuation.affectedId, returning ? 4 : 5)
    }

    editor.beginTransaction()
    drag(false)
    expect(secondClip().is_continuation).toBe(false)
    drag(true)
    expect(editor.commitTransaction()).toBe(false)
    expect(editor.doc.value).toEqual(original)
    expect(secondClip().is_continuation).toBe(true)
    editor.dispose()
  })

  it('applies Rolling Trim relative to the original boundary after overshooting the limit', async () => {
    mockFetchSong.mockResolvedValueOnce(makeSongResponse())
    const editor = useStudioEditor({ projectId: () => 7, userId: () => 42, canEdit: () => true })
    await editor.loadExistingSong(sampleLayout, sampleDashboard, 99)
    const durations = () => editor.doc.value.main_clips.map((clip) => clip.duration_beats)
    editor.setEditMode('rolling')

    editor.beginTransaction()
    editor.rollingTrimClips('c1', 6)
    expect(durations()).toEqual([7, 1])
    editor.rollingTrimClips('c1', 5)
    expect(durations()).toEqual([7, 1])
    editor.rollingTrimClips('c1', 2)
    expect(durations()).toEqual([6, 2])
    expect(editor.commitTransaction()).toBe(true)
    expect(editor.undo()).toBe(true)
    expect(durations()).toEqual([4, 4])
    editor.dispose()
  })

  it('ripples a duplicate past locked lyrics and overlays in one undo step', async () => {
    mockFetchSong.mockResolvedValueOnce(makeSongResponse())
    const editor = useStudioEditor({ projectId: () => 7, userId: () => 42, canEdit: () => true })
    await editor.loadExistingSong(sampleLayout, sampleDashboard, 99)
    for (const sync_locked of [true, false]) {
      const track = editor.addOverlayTrackAction({ sync_locked })
      if (!track.ok) throw new Error(track.reason)
      editor.addOverlayClipAction(track.affectedId, {
        start_beat: 4, duration_beats: 2, move: { action: 'ยก', hand: 'ขวา' },
      })
    }
    const original = editor.doc.value
    editor.setEditMode('ripple')

    const duplicate = editor.duplicateClip('c1')
    if (!duplicate.ok) throw new Error(duplicate.reason)
    expect(editor.doc.value.main_clips.map(({ id }) => id)).toEqual(['c1', duplicate.affectedId, 'c2'])
    expect(editor.doc.value.lyric_blocks[0]!.start_beat).toBe(8)
    expect(editor.doc.value.overlay_tracks.map(({ clips }) => clips[0]!.start_beat)).toEqual([8, 4])
    expect(editor.undo()).toBe(true)
    expect(editor.doc.value).toEqual(original)
    editor.dispose()
  })

  it('requires a successful library read before replacing patterns, even with a current dashboard version', async () => {
    mockFetchSong.mockResolvedValueOnce(makeSongResponse())
    const editor = useStudioEditor({ projectId: () => 7, userId: () => 42, canEdit: () => true })
    await editor.loadExistingSong(sampleLayout, { ...sampleDashboard, patterns_version: 3 }, 99)
    const existing = {
      id: 'existing', name: 'Existing', category: 'Intro', moves: {}, targets: { '0,0': '#ff0000' },
      created_at: sampleLayout.created_at,
    }

    let failRead!: (error: Error) => void
    mockFetchPatterns.mockReturnValueOnce(new Promise((_resolve, reject) => { failRead = reject }))
    const pendingRead = editor.loadPatterns()
    expect(await editor.savePatternFromClip('c1', 'New')).toBe(false)
    expect(mockSavePatterns).not.toHaveBeenCalled()
    failRead(new Error('Library unavailable'))
    expect(await pendingRead).toBe(false)
    expect(await editor.savePatternFromClip('c1', 'New')).toBe(false)
    expect(mockSavePatterns).not.toHaveBeenCalled()

    mockFetchPatterns.mockResolvedValueOnce({ patterns: [existing], patterns_version: 3 })
    mockSavePatterns.mockImplementationOnce(async (_layoutId, version, patterns) => ({ patterns, patterns_version: version + 1 }))
    mockGetLayout.mockResolvedValueOnce(sampleLayout)
    expect(await editor.loadPatterns()).toBe(true)
    expect(await editor.savePatternFromClip('c1', 'New')).toBe(true)
    expect(mockSavePatterns).toHaveBeenCalledWith(21, 3, [existing, expect.objectContaining({ name: 'New' })])
    editor.dispose()
  })

  it('keeps Publish blocked after a successful pattern PUT until the layout revision is refreshed', async () => {
    mockFetchSong.mockResolvedValueOnce(makeSongResponse({ is_timeline_persisted: true }))
    const editor = useStudioEditor({ projectId: () => 7, userId: () => 42, canEdit: () => true })
    await editor.loadExistingSong(sampleLayout, sampleDashboard, 99)
    mockFetchPatterns.mockResolvedValueOnce({ patterns: [], patterns_version: 1 })
    await editor.loadPatterns()
    expect(editor.canPublish.value).toBe(true)
    mockSavePatterns.mockImplementationOnce(async (_layoutId, _version, patterns) => ({ patterns, patterns_version: 2 }))
    const freshLayout = { ...sampleLayout, updated_at: '2026-01-01T13:00:00Z' }
    let finishRefresh!: (value: StandLayout) => void
    mockGetLayout.mockReturnValueOnce(new Promise((resolve) => { finishRefresh = resolve }))

    const pendingSave = editor.savePatternFromClip('c1', 'New')
    await Promise.resolve()
    await Promise.resolve()
    expect(mockGetLayout).toHaveBeenCalledWith(sampleLayout.id)
    expect(await editor.publishDraft()).toBe(false)
    expect(mockPublishSong).not.toHaveBeenCalled()
    finishRefresh(freshLayout)
    expect(await pendingSave).toBe(true)
    mockPublishSong.mockResolvedValueOnce({ published: true })
    expect(await editor.publishDraft()).toBe(true)
    expect(mockPublishSong).toHaveBeenCalledWith(21, 99, 4, expect.objectContaining({ layout_updated_at: freshLayout.updated_at }))

    mockSavePatterns.mockImplementationOnce(async (_layoutId, _version, patterns) => ({ patterns, patterns_version: 3 }))
    mockGetLayout.mockRejectedValueOnce(new Error('Layout unavailable'))
    expect(await editor.savePatternFromClip('c1', 'Another')).toBe(true)
    expect(editor.canPublish.value).toBe(false)
    expect(editor.reviewedRevisions.value).toBeNull()
    editor.dispose()
  })

  it('handles savedPatterns OCC, Copy-on-Apply, safe layout.updated_at sync vs geometry drift, and account switch invalidation', async () => {
    const activeUserId = ref<number | null>(42)
    let seq = 0
    mockFetchSong.mockResolvedValueOnce(makeSongResponse({ is_timeline_persisted: true }))
    const editor = useStudioEditor({
      projectId: () => 7,
      userId: () => activeUserId.value,
      canEdit: () => true,
      idFactory: () => `pat-${++seq}`,
      now: () => Date.parse('2026-12-06T00:00:00Z'),
    })
    await editor.loadExistingSong(sampleLayout, sampleDashboard, 99)

    // 1. Load patterns
    mockFetchPatterns.mockResolvedValueOnce({ patterns: [], patterns_version: 1 })
    expect(await editor.loadPatterns()).toBe(true)
    expect(editor.patternsVersion.value).toBe(1)

    // 2. Save pattern from c1 -> backend bumps layout.updated_at with identical geometry -> safe sync!
    const refreshedTimestamp = '2026-12-06T01:00:00Z'
    mockSavePatterns.mockImplementationOnce(async (_lid, _ver, pats) => ({
      patterns: pats,
      patterns_version: 2,
    }))
    mockGetLayout.mockResolvedValueOnce({ ...sampleLayout, updated_at: refreshedTimestamp })

    expect(await editor.savePatternFromClip('c1', 'เปิดแดง', 'เริ่ม')).toBe(true)
    expect(editor.patternsVersion.value).toBe(2)
    expect(editor.savedPatterns.value).toHaveLength(1)
    expect(editor.reviewedRevisions.value?.layoutUpdatedAt).toBe(refreshedTimestamp)
    expect(editor.reviewedRevisions.value?.equipmentVersion).toBe(3)
    expect(editor.canPublish.value).toBe(true)

    // Publish succeeds with the synced layout_updated_at (no spurious 409!)
    mockPublishSong.mockResolvedValueOnce({ published: true, release_id: 'rel-pat', warnings: [] })
    expect(await editor.publishDraft()).toBe(true)
    expect(mockPublishSong).toHaveBeenCalledWith(21, 99, 4, {
      equipment_version: 3,
      zones_version: 2,
      layout_updated_at: refreshedTimestamp,
    })

    // 3. Copy-on-Apply pattern onto c2 + Undo
    const pat = editor.savedPatterns.value[0]!
    expect(editor.applyPatternToClip('c2', pat, 'replace').ok).toBe(true)
    expect(editor.doc.value.main_clips[1]!.targets).toEqual({ '0,0': '#ff0000' })
    expect(editor.undo()).toBe(true)
    expect(editor.doc.value.main_clips[1]!.targets).toEqual({ '0,0': '#ffffff' })

    // 4. 409 OCC conflict on rename -> reloads latest patterns automatically
    mockSavePatterns.mockRejectedValueOnce(
      new StandApiError('คลังแพทเทิร์นถูกแก้ไขจากอีกเครื่อง', 409, 'ERR-STAND-VERSION-CONFLICT'),
    )
    mockFetchPatterns.mockResolvedValueOnce({ patterns: [pat], patterns_version: 5 })
    expect(await editor.renameSavedPattern(pat.id, 'ชื่อใหม่')).toBe(false)
    expect(editor.patternsError.value).toContain('อีกเครื่อง')
    await Promise.resolve()
    expect(editor.patternsVersion.value).toBe(5)

    // 5. Concurrent layout geometry change during deleteSavedPattern -> clears reviewedRevisions & flags drift (ADR-019 #8)!
    mockSavePatterns.mockResolvedValueOnce({ patterns: [], patterns_version: 6 })
    mockGetLayout.mockResolvedValueOnce({
      ...sampleLayout,
      blocked_seats: [{ row: 0, col: 1 }],
      updated_at: '2026-12-06T02:00:00Z',
    })
    expect(await editor.deleteSavedPattern(pat.id)).toBe(true)
    expect(editor.reviewedRevisions.value).toBeNull()
    expect(editor.dependencyDriftNotice.value).toContain('ผังแสตนมีการเปลี่ยนแปลง')
    expect(editor.canPublish.value).toBe(false)

    // 6. Account switch mid-flight discards late pattern response and clears pattern state
    let resolveLate!: (val: PatternsResponse) => void
    mockFetchPatterns.mockReturnValueOnce(
      new Promise((resolve) => {
        resolveLate = resolve
      }),
    )
    const pendingLoad = editor.loadPatterns(21)
    activeUserId.value = 99
    resolveLate({ patterns: [pat], patterns_version: 9 })
    expect(await pendingLoad).toBe(false)
    expect(editor.savedPatterns.value).toEqual([])

    editor.dispose()
  })

  it('jumpToIssue selects the conflicting OverlayClip on cross-zone HAND_CONFLICT', async () => {
    let seq = 0
    mockFetchSong.mockResolvedValueOnce(makeSongResponse({ is_timeline_persisted: true }))
    const editor = useStudioEditor({
      projectId: () => 7,
      userId: () => 42,
      canEdit: () => true,
      idFactory: () => `hc-${++seq}`,
    })
    await editor.loadExistingSong(sampleLayout, sampleDashboard, 99)

    const t1 = editor.addOverlayTrackAction({ name: 'แทร็ก 1' })
    const t2 = editor.addOverlayTrackAction({ name: 'แทร็ก 2' })
    const t1Id = t1.ok ? t1.affectedId : ''
    const t2Id = t2.ok ? t2.affectedId : ''
    const c1 = editor.addOverlayClipAction(t1Id, {
      start_beat: 2,
      duration_beats: 4,
      target: { type: 'seats', zone_id: null, seats: ['0,0'] },
      move: { action: 'ยก', hand: 'ขวา', item: 'เพลท', state: 'แดง', visible: true },
    })
    editor.addOverlayClipAction(t2Id, {
      start_beat: 2,
      duration_beats: 4,
      target: { type: 'seats', zone_id: null, seats: ['0,0'] },
      move: { action: 'ยก', hand: 'ขวา', item: 'เพลท', state: 'ขาว', visible: true },
    })

    const conflictIssue = editor.errorIssues.value.find((i) => i.code === 'HAND_CONFLICT')
    expect(conflictIssue).toBeDefined()
    expect(editor.canPublish.value).toBe(false)

    editor.selectClip('c1', true)
    expect(editor.selectedOverlayClipId.value).toBe('')

    editor.jumpToIssue(conflictIssue!)
    expect(editor.playheadBeat.value).toBe(2)
    expect(editor.selectedSeats.value.has('0,0')).toBe(true)
    expect(editor.selectedOverlayClipId.value).toBe(c1.ok ? c1.affectedId : '')

    editor.dispose()
  })

  it('plays metronome on the timeline bar basis from non-zero beat, mid-playback toggle, and seek', async () => {
    const clockMs = 10_000
    const fakeAudio = makeFakeAudioContext()
    vi.stubGlobal('requestAnimationFrame', vi.fn<() => number>(() => 1))
    vi.stubGlobal('cancelAnimationFrame', vi.fn<(handle: number) => void>())

    const editor = useStudioEditor({
      projectId: () => 7,
      userId: () => 42,
      canEdit: () => true,
      now: () => clockMs,
      idFactory: () => 'metro-id-1',
      createAudioContext: () => fakeAudio.ctx,
    })
    editor.initNewSong(sampleLayout, sampleDashboard)
    editor.setMeter('4/4')
    editor.setBpm(120) // 0.5s per beat

    // Starting on beat 3 of bar 1 (playheadBeat = 2) -> beat 2 normal (550 Hz), beat 3 normal (550 Hz), beat 4 primary (1000 Hz)
    editor.seekBeat(2)
    editor.setMetronomeEnabled(true)
    editor.play()
    expect(fakeAudio.scheduledFreqs.map((f) => f.freq)).toEqual([550])

    fakeAudio.advanceTime(0.5)
    vi.advanceTimersByTime(25)
    fakeAudio.advanceTime(0.5)
    vi.advanceTimersByTime(25)
    expect(fakeAudio.scheduledFreqs.map((f) => f.freq)).toEqual([550, 550, 1000])

    // Seeking to beat 0 during playback immediately re-syncs metronome to bar 1 beat 1 (1000 Hz)
    fakeAudio.scheduledFreqs.length = 0
    editor.seekBeat(0)
    expect(fakeAudio.scheduledFreqs.map((f) => f.freq)).toEqual([1000])

    // Enabling metronome mid-playback at beat 1.25 waits 0.75 beats for beat 2 (550 Hz)
    editor.setMetronomeEnabled(false)
    fakeAudio.scheduledFreqs.length = 0
    editor.seekBeat(1.25)
    editor.setMetronomeEnabled(true)
    expect(fakeAudio.scheduledFreqs).toHaveLength(0)
    fakeAudio.advanceTime(0.35)
    vi.advanceTimersByTime(25)
    expect(fakeAudio.scheduledFreqs).toHaveLength(1)
    expect(fakeAudio.scheduledFreqs[0]!.freq).toBe(550)
    expect(fakeAudio.scheduledFreqs[0]!.time).toBeCloseTo(2.0 + 0.375, 5)

    editor.dispose()
  })
})
