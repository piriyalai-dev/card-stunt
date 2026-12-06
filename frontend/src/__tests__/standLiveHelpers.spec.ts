import { beforeEach, describe, expect, it, vi } from 'vitest'

import {
  PRACTICE_SPEED_OPTIONS,
  buildSnapshotLayout,
  computeCueDurationMs,
  computeCueStartBeats,
  extractStandErrorCode,
  formatMsMmSs,
  isLiveController,
} from '@/lib/stand/liveHelpers'
import standApi, { StandApiError } from '@/services/stand/api'
import {
  fetchLiveState,
  fetchPublishedRelease,
  fetchRowSheet,
  fetchStudentLiveMap,
  fetchStudentLiveState,
  sendLiveHeartbeat,
  updateLiveState,
  type LiveState,
  type PublishedReleaseSnapshot,
} from '@/services/stand/rehearsal'
import type { StandLayout } from '@/types/stand'

function makeSnapshot(
  overrides: Partial<PublishedReleaseSnapshot> = {},
): PublishedReleaseSnapshot {
  return {
    layout_id: 42,
    song_id: 7,
    release_id: '11111111-1111-4111-8111-111111111111',
    published_version: 3,
    layout_meta: {
      rows: 2,
      cols: 3,
      row_direction: 'top_to_bottom',
      col_direction: 'right_to_left',
      row_label_style: 'alpha',
      col_label_style: 'numeric',
      row_label_prefix: 'R',
      col_label_prefix: 'C',
      blocked_seats: [{ row: 0, col: 2 }],
    },
    count_in_beats: 4,
    timing_mode: 'integer_beat_v1',
    sheet: { title: 'Test', bpm: 180, meter: '4/4', lyrics: [], cues: [] },
    frames: [],
    ...overrides,
  }
}

describe('standLiveHelpers — timing, snapshot layout, formatting, controller & error helpers', () => {
  it('computes cumulative cue start beats and preserves integer_beat_v1 split invariance', () => {
    const cues = [{ beats: 1 }, { beats: 1 }, { beats: 1 }]
    expect(computeCueStartBeats(cues)).toEqual([0, 1, 2])

    // 3 beats @ 180 BPM = 1000ms split as 333 + 334 + 333 (TIMELINE-SPEC §1.2)
    const durations = cues.map((_, i) => computeCueDurationMs(cues, i, 180, 'integer_beat_v1', 1))
    expect(durations).toEqual([333, 334, 333])
    expect(durations.reduce((a, b) => a + b, 0)).toBe(1000)

    // Single 3-beat cue matches sum identically
    expect(computeCueDurationMs([{ beats: 3 }], 0, 180, 'integer_beat_v1', 1)).toBe(1000)
  })

  it('scales cue durations across PRACTICE_SPEED_OPTIONS (0.5x..1.15x) for both timing modes', () => {
    expect([...PRACTICE_SPEED_OPTIONS]).toEqual([0.5, 0.75, 1, 1.15])
    const cues = [{ beats: 4 }] // 2000ms @ 120 BPM
    expect(computeCueDurationMs(cues, 0, 120, 'integer_beat_v1', 0.5)).toBe(4000)
    expect(computeCueDurationMs(cues, 0, 120, 'integer_beat_v1', 0.75)).toBe(2667)
    expect(computeCueDurationMs(cues, 0, 120, 'integer_beat_v1', 1.0)).toBe(2000)
    expect(computeCueDurationMs(cues, 0, 120, 'integer_beat_v1', 1.15)).toBe(1739)

    expect(computeCueDurationMs(cues, 0, 120, 'legacy', 0.5)).toBe(4000)
    expect(computeCueDurationMs(cues, 0, 120, 'legacy', 1.15)).toBe(1739)

    // Out-of-bounds cue index returns 0
    expect(computeCueDurationMs(cues, -1, 120, 'integer_beat_v1', 1)).toBe(0)
    expect(computeCueDurationMs(cues, 1, 120, 'integer_beat_v1', 1)).toBe(0)
  })

  it('buildSnapshotLayout uses snapshot layout_meta and never guesses live blocked_seats on 030 null', () => {
    const liveFallback: StandLayout = {
      id: 42,
      project_id: 9,
      name: 'แสตนหลัก',
      rows: 10,
      cols: 15,
      row_direction: 'bottom_to_top',
      col_direction: 'left_to_right',
      row_label_style: 'numeric',
      col_label_style: 'alpha',
      row_label_prefix: '',
      col_label_prefix: '',
      seat_aspect_ratio: 1.2,
      blocked_seats: [{ row: 9, col: 14 }],
      order_index: 1,
      created_at: '2026-01-01T00:00:00Z',
      updated_at: '2026-01-02T00:00:00Z',
    }

    const fromV1 = buildSnapshotLayout(makeSnapshot(), liveFallback)
    expect(fromV1.rows).toBe(2)
    expect(fromV1.cols).toBe(3)
    expect(fromV1.row_direction).toBe('top_to_bottom')
    expect(fromV1.col_direction).toBe('right_to_left')
    expect(fromV1.blocked_seats).toEqual([{ row: 0, col: 2 }])
    expect(fromV1.name).toBe('แสตนหลัก')

    // Legacy 030 snapshot with blocked_seats: null must NOT inherit liveFallback.blocked_seats
    const legacySnapshot = makeSnapshot({
      layout_meta: {
        ...makeSnapshot().layout_meta,
        blocked_seats: null,
      },
    })
    const fromLegacy = buildSnapshotLayout(legacySnapshot, liveFallback)
    expect(fromLegacy.blocked_seats).toEqual([])
  })

  it('formats MM:SS safely and evaluates controller ownership and Stand error codes', () => {
    expect(formatMsMmSs(0)).toBe('00:00')
    expect(formatMsMmSs(-500)).toBe('00:00')
    expect(formatMsMmSs(Number.NaN)).toBe('00:00')
    expect(formatMsMmSs(65_400)).toBe('01:05')
    expect(formatMsMmSs(600_000)).toBe('10:00')

    const activeMine: LiveState = {
      layout_id: 1,
      is_active: true,
      is_stale: false,
      song_id: 5,
      release_id: '11111111-1111-4111-8111-111111111111',
      frame_index: 0,
      mode: 'manual',
      seq: 2,
      controller_id: 10,
      controller_name: 'Head',
      heartbeat_at: '2026-12-06T00:00:00Z',
      updated_at: '2026-12-06T00:00:00Z',
    }
    expect(isLiveController(activeMine, 10)).toBe(true)
    expect(isLiveController(activeMine, 20)).toBe(false)
    expect(isLiveController({ ...activeMine, is_stale: true }, 10)).toBe(false)
    expect(isLiveController({ ...activeMine, is_active: false }, 10)).toBe(false)
    expect(isLiveController(null, 10)).toBe(false)

    expect(extractStandErrorCode(new StandApiError('conflict', 409, 'ERR-STAND-LIVE-SEQ-CONFLICT'))).toBe(
      'ERR-STAND-LIVE-SEQ-CONFLICT',
    )
    expect(extractStandErrorCode({ code: 'ERR-STAND-LIVE-RELEASE-MISMATCH' })).toBe(
      'ERR-STAND-LIVE-RELEASE-MISMATCH',
    )
    expect(extractStandErrorCode(new Error('plain'))).toBeUndefined()
  })
})

describe('rehearsal.ts Phase 5 API client contracts', () => {
  beforeEach(() => {
    vi.restoreAllMocks()
  })

  it('calls exact Phase 5 Live, Release Snapshot, Row-Sheet, and Student Live endpoints', async () => {
    const getSpy = vi.spyOn(standApi, 'get').mockResolvedValue({} as never)
    const putSpy = vi.spyOn(standApi, 'put').mockResolvedValue({} as never)
    const postSpy = vi.spyOn(standApi, 'post').mockResolvedValue({} as never)

    await fetchLiveState(11)
    expect(getSpy).toHaveBeenCalledWith('/layouts/11/live')

    const livePayload = {
      song_id: 5,
      expected_release_id: '11111111-1111-4111-8111-111111111111',
      frame_index: 2,
      is_active: true,
      mode: 'manual' as const,
      expected_seq: 1,
      takeover: true,
    }
    await updateLiveState(11, livePayload)
    expect(putSpy).toHaveBeenCalledWith('/layouts/11/live', livePayload)

    const hbPayload = {
      expected_seq: 2,
      expected_release_id: '11111111-1111-4111-8111-111111111111',
    }
    await sendLiveHeartbeat(11, hbPayload)
    expect(postSpy).toHaveBeenCalledWith('/layouts/11/live/heartbeat', hbPayload)

    await fetchPublishedRelease(11, 5)
    expect(getSpy).toHaveBeenCalledWith('/layouts/11/songs/5/release')

    await fetchRowSheet(11)
    expect(getSpy).toHaveBeenCalledWith('/layouts/11/row-sheet', { params: { source: 'published' } })

    await fetchRowSheet(11, 'draft')
    expect(getSpy).toHaveBeenCalledWith('/layouts/11/row-sheet', { params: { source: 'draft' } })

    await fetchStudentLiveState('green 2569', 11)
    expect(getSpy).toHaveBeenCalledWith('/review/green%202569/live', {
      params: { layout_id: 11 },
    })

    await fetchStudentLiveMap('green 2569')
    expect(getSpy).toHaveBeenCalledWith('/review/green%202569/live')
  })
})
