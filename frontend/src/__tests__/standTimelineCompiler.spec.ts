// @vitest-environment node
import { readFileSync } from 'node:fs'
import path from 'node:path'
import { describe, expect, it, vi } from 'vitest'
import standApi from '@/services/stand/api'
import {
  fetchPatterns,
  savePatterns,
  type PatternsResponse,
  type SavedPattern,
} from '@/services/stand/rehearsal'

import {
  MAX_CLIPS_PER_TRACK,
  MAX_ISSUES_RETURNED,
  MAX_OVERLAY_TRACKS,
  MAX_SAVED_PATTERNS,
  MAX_SECTIONS,
  MAX_TOTAL_OVERLAY_CLIPS,
  TimelineCompilerError,
  beatToMs,
  compileTimeline,
  expandWaveGroups,
  hydrateLegacySheetToTimeline,
  projectCompiledToSheet,
  resolveOverlayTargetSeats,
  validateTargetSelector,
  validateWaveSpec,
  type CompiledCue,
  type CompiledTimeline,
  type CompilerEquipment,
  type CompilerLayout,
  type CompilerSheetInput,
  type TimelineSourceDocInput,
  type ZoneCellInput,
} from '@/lib/stand/timelineCompiler'

interface GoldenCase {
  id: string
  description: string
  kind: 'hydrate_and_compile' | 'compile'
  song_id?: number
  bpm: number
  meter: string
  count_in_beats?: number
  lyrics?: string[]
  layout: CompilerLayout
  zones_by_id?: Record<string, ZoneCellInput[]>
  kit: CompilerEquipment
  sheet?: CompilerSheetInput
  doc?: TimelineSourceDocInput
  expected_hydrated_clip_ids?: string[]
  expected: CompiledTimeline
}

interface GoldenFile {
  schema_version: number
  cases: GoldenCase[]
}

const GOLDEN_PATH = path.resolve(
  import.meta.dirname,
  '../../../backend/tests/fixtures/stand_timeline_golden.json',
)
const GOLDEN_DATA = JSON.parse(readFileSync(GOLDEN_PATH, 'utf-8')) as GoldenFile
const GOLDEN_CASES = GOLDEN_DATA.cases

function replayFramesFromCues(cues: readonly CompiledCue[]): Record<string, string>[] {
  const hands = new Map<string, Partial<Record<'ซ้าย' | 'ขวา' | 'สองมือ', string>>>()
  const colors: Record<string, string> = {}
  const out: Record<string, string>[] = []

  for (const cue of cues) {
    for (const [seat, moves] of Object.entries(cue.moves)) {
      let vis = hands.get(seat)
      if (!vis) {
        vis = {}
        hands.set(seat, vis)
      }
      for (const m of moves) {
        if (m.hand === 'สองมือ') {
          delete vis['ซ้าย']
          delete vis['ขวา']
          delete vis['สองมือ']
        } else {
          delete vis['สองมือ']
        }
        vis[m.hand] = m.visible ? m.appearance : ''
      }
      const uniqueColors: string[] = []
      for (const h of ['ขวา', 'สองมือ', 'ซ้าย'] as const) {
        const val = vis[h]
        if (val && !uniqueColors.includes(val)) {
          uniqueColors.push(val)
        }
      }
      if (uniqueColors.length > 0) {
        colors[seat] = uniqueColors.join(' / ')
      } else {
        delete colors[seat]
      }
    }
    out.push({ ...colors })
  }
  return out
}

describe('TypeScript Timeline Compiler — Dual-Runtime Golden Parity (18/18)', () => {
  it('reports a mismatch for an explicit empty target on an unpainted seat', () => {
    const compiled = compileTimeline({
      main_clips: [{ id: 'blank', duration_beats: 4, signal: 'Hold', targets: { '0,0': '' } }],
    }, {
      bpm: 120,
      meter: '4/4',
      layout: { rows: 1, cols: 1, row_direction: 'bottom_to_top', col_direction: 'left_to_right', blocked_seats: [] },
    })

    expect(compiled.frames).toEqual([{}])
    expect(compiled.has_errors).toBe(true)
    expect(compiled.issues).toEqual([expect.objectContaining({ code: 'TARGET_MISMATCH', seat: '0,0' })])
  })

  it('loads all 18 shared golden fixtures from backend/tests/fixtures/stand_timeline_golden.json', () => {
    expect(GOLDEN_CASES.length).toBe(18)
  })

  it.each(GOLDEN_CASES.filter((c) => c.kind === 'hydrate_and_compile'))(
    'hydrates deterministically and compiles golden case $id matching Python 100%',
    (goldenCase) => {
      const zonesById: Record<number, ZoneCellInput[]> = {}
      if (goldenCase.zones_by_id) {
        for (const [k, v] of Object.entries(goldenCase.zones_by_id)) {
          zonesById[Number.parseInt(k, 10)] = v
        }
      }

      const hydrated = hydrateLegacySheetToTimeline(goldenCase.song_id!, goldenCase.sheet!, {
        kit: goldenCase.kit,
      })
      expect(hydrated.blocker).toBeNull()
      expect(hydrated.doc).not.toBeNull()
      expect(hydrated.doc!.main_clips.map((c) => c.id)).toEqual(
        goldenCase.expected_hydrated_clip_ids,
      )
      // Pure read-time determinism: calling twice yields identical IDs and payload
      const hydrated2 = hydrateLegacySheetToTimeline(goldenCase.song_id!, goldenCase.sheet!, {
        kit: goldenCase.kit,
      })
      expect(hydrated2.blocker).toBeNull()
      expect(hydrated2.doc).toEqual(hydrated.doc)

      const actual = compileTimeline(hydrated.doc!, {
        bpm: goldenCase.bpm,
        meter: goldenCase.meter,
        count_in_beats: goldenCase.count_in_beats ?? 0,
        lyrics: goldenCase.lyrics ?? [],
        layout: goldenCase.layout,
        zones_by_id: zonesById,
        kit: goldenCase.kit,
      })

      expect(actual).toEqual(goldenCase.expected)
      expect(replayFramesFromCues(actual.cues)).toEqual(actual.frames)
    },
  )

  it.each(GOLDEN_CASES.filter((c) => c.kind === 'compile'))(
    'compiles golden case $id matching Python 100%',
    (goldenCase) => {
      const zonesById: Record<number, ZoneCellInput[]> = {}
      if (goldenCase.zones_by_id) {
        for (const [k, v] of Object.entries(goldenCase.zones_by_id)) {
          zonesById[Number.parseInt(k, 10)] = v
        }
      }

      const actual = compileTimeline(goldenCase.doc!, {
        bpm: goldenCase.bpm,
        meter: goldenCase.meter,
        count_in_beats: goldenCase.count_in_beats ?? 0,
        lyrics: goldenCase.lyrics ?? [],
        layout: goldenCase.layout,
        zones_by_id: zonesById,
        kit: goldenCase.kit,
      })

      expect(actual).toEqual(goldenCase.expected)
      expect(replayFramesFromCues(actual.cues)).toEqual(actual.frames)
    },
  )

  it('computes integer half-up beatToMs with split invariance', () => {
    expect(beatToMs(0, 192)).toBe(0)
    expect(beatToMs(1, 192)).toBe(313)
    expect(beatToMs(3, 180)).toBe(1000)
    const sumSplits =
      beatToMs(1, 180) - beatToMs(0, 180) +
      (beatToMs(2, 180) - beatToMs(1, 180)) +
      (beatToMs(3, 180) - beatToMs(2, 180))
    expect(sumSplits).toBe(1000)
  })

  it.each([
    ['card', 'constructor'],
    ['constructor', 'front'],
  ])('reports EQUIPMENT_MISMATCH for undeclared equipment/state %s/%s', (item, state) => {
    const result = compileTimeline({ main_clips: [{
      id: 'opening', signal: 'เริ่ม', duration_beats: 4,
      moves: { '0,0': [{ hand: 'ขวา', action: 'ยก', item, state }] },
    }] }, {
      bpm: 120,
      meter: '4/4',
      layout: { rows: 1, cols: 1, blocked_seats: [] },
      kit: {
        items: { card: { kind: 'หน้าเดียว', states: { front: '#123456' } } },
        seats: { '0,0': [{ item, hand: 'ขวา' }] },
      },
    })

    expect(result.issues.map((issue) => issue.code)).toEqual(['EQUIPMENT_MISMATCH'])
    expect(result.frames).toEqual([{}])
  })

  it('counts lyric limits in Unicode code points like Python', () => {
    const doc = { main_clips: [{ id: 'opening', signal: 'เริ่ม', duration_beats: 4 }] }
    const options = { bpm: 120, meter: '4/4', layout: { rows: 1, cols: 1, blocked_seats: [] } }

    expect(compileTimeline(doc, { ...options, lyrics: ['😀'.repeat(500)] }).issues).toEqual([])
    expect(() => compileTimeline(doc, { ...options, lyrics: ['😀'.repeat(501)] })).toThrow(
      expect.objectContaining({ code: 'ERR-STAND-TIMELINE-LIMIT-EXCEEDED' }),
    )
  })

  it('validates TargetSelector mutual exclusion and WaveSpec hold_mode', () => {
    expect(() => validateTargetSelector({ type: 'global', zone_id: 1 })).toThrow(
      TimelineCompilerError,
    )
    expect(() => validateTargetSelector({ type: 'zone', zone_id: null })).toThrow(
      TimelineCompilerError,
    )
    expect(() => validateTargetSelector({ type: 'seats', seats: [] })).toThrow(
      TimelineCompilerError,
    )
    expect(() => validateTargetSelector({ type: 'seats', seats: ['0,0', '0,0'] })).toThrow(
      TimelineCompilerError,
    )
    expect(() =>
      validateWaveSpec({ direction: 'left_to_right', hold_mode: 'fixed_beats', hold_beats: null }),
    ).toThrow(TimelineCompilerError)
    expect(() =>
      validateWaveSpec({ direction: 'left_to_right', hold_mode: 'until_clip_end', hold_beats: 4 }),
    ).toThrow(TimelineCompilerError)
  })

  it('rejects invalid is_continuation with 422 TimelineCompilerError', () => {
    const layout: CompilerLayout = { rows: 1, cols: 2, blocked_seats: [] }
    const doc: TimelineSourceDocInput = {
      main_clips: [{ id: 'b1', duration_beats: 8, signal: 'หลัก' }],
      overlay_tracks: [
        {
          id: 't1',
          name: 'เสริม',
          clips: [
            {
              id: 'o1',
              start_beat: 0,
              duration_beats: 2,
              target: { type: 'seats', seats: ['0,0'] },
              move: { action: 'โบก', hand: 'ขวา' },
              is_continuation: true,
            },
          ],
        },
      ],
    }

    let caught: unknown = null
    try {
      compileTimeline(doc, { bpm: 120, meter: '4/4', layout })
    } catch (err) {
      caught = err
    }
    expect(caught).toBeInstanceOf(TimelineCompilerError)
    expect((caught as TimelineCompilerError).statusCode).toBe(422)
  })

  it('returns deterministic empty preview on TRACK_OVERLAP', () => {
    const layout: CompilerLayout = { rows: 1, cols: 2, blocked_seats: [] }
    const doc: TimelineSourceDocInput = {
      main_clips: [{ id: 'b1', duration_beats: 8, signal: 'หลัก' }],
      overlay_tracks: [
        {
          id: 't1',
          name: 'ทับ',
          clips: [
            {
              id: 'o1',
              start_beat: 0,
              duration_beats: 4,
              target: { type: 'seats', seats: ['0,0'] },
              move: { action: 'ยก', hand: 'ขวา' },
            },
            {
              id: 'o2',
              start_beat: 2,
              duration_beats: 4,
              target: { type: 'seats', seats: ['0,1'] },
              move: { action: 'ยก', hand: 'ขวา' },
            },
          ],
        },
      ],
    }
    const compiled = compileTimeline(doc, { bpm: 120, meter: '4/4', layout })
    expect(compiled.cues).toEqual([])
    expect(compiled.frames).toEqual([])
    expect(compiled.has_errors).toBe(true)
    expect(compiled.issues.map((i) => i.code)).toEqual(['TRACK_OVERLAP'])
  })

  it('enforces pre-materialization work budget (Component 1 and Component 2/3)', () => {
    // Component (2): 50x50 = 2500 seats * 101 slices = 252,500 > 250,000
    const largeLayout: CompilerLayout = { rows: 50, cols: 50, blocked_seats: [] }
    const clips = Array.from({ length: 101 }, (_, i) => ({
      id: `c${i}`,
      duration_beats: 1,
      signal: 's',
    }))
    let err1: unknown = null
    try {
      compileTimeline({ main_clips: clips }, { bpm: 120, meter: '4/4', layout: largeLayout })
    } catch (err) {
      err1 = err
    }
    expect(err1).toBeInstanceOf(TimelineCompilerError)
    expect((err1 as TimelineCompilerError).statusCode).toBe(422)
    expect((err1 as TimelineCompilerError).code).toBe('ERR-STAND-TIMELINE-LIMIT-EXCEEDED')

    // Component (1): 100x100 = 10,000 seats x 26 global clips = 260,000 > 250,000
    const hugeLayout: CompilerLayout = { rows: 100, cols: 100, blocked_seats: [] }
    const tracks = Array.from({ length: 13 }, (_, t) => ({
      id: `t${t}`,
      name: `T${t}`,
      order_index: t,
      clips: [0, 1].map((k) => ({
        id: `o${t}_${k}`,
        start_beat: k,
        duration_beats: 1,
        target: { type: 'global' as const },
        move: { action: 'ยก', hand: 'ขวา' as const },
      })),
    }))
    let err2: unknown = null
    try {
      compileTimeline(
        {
          main_clips: [{ id: 'b1', duration_beats: 4, signal: 's' }],
          overlay_tracks: tracks,
        },
        { bpm: 120, meter: '4/4', layout: hugeLayout },
      )
    } catch (err) {
      err2 = err
    }
    expect(err2).toBeInstanceOf(TimelineCompilerError)
    expect((err2 as TimelineCompilerError).statusCode).toBe(422)
    expect((err2 as TimelineCompilerError).code).toBe('ERR-STAND-TIMELINE-LIMIT-EXCEEDED')
  })

  it('caps returned issues at 200 while preserving has_errors=true', () => {
    const layout: CompilerLayout = { rows: 15, cols: 15, blocked_seats: [] }
    const targets: Record<string, string> = {}
    for (let r = 0; r < 15; r += 1) {
      for (let c = 0; c < 15; c += 1) {
        targets[`${r},${c}`] = '#00ff00'
      }
    }
    const compiled = compileTimeline(
      { main_clips: [{ id: 'b1', duration_beats: 4, signal: 's', targets }] },
      { bpm: 120, meter: '4/4', layout },
    )
    expect(compiled.issues).toHaveLength(MAX_ISSUES_RETURNED)
    expect(compiled.truncated_issues_count).toBe(25)
    expect(compiled.has_errors).toBe(true)
  })

  it('returns upgrade blocker without truncating oversized legacy sheet', () => {
    const sheet: CompilerSheetInput = {
      title: 'Oversized',
      bpm: 120,
      meter: '4/4',
      cues: Array.from({ length: 260 }, (_, i) => ({ signal: `c${i}`, beats: 4 })),
    }
    const { doc, blocker } = hydrateLegacySheetToTimeline(99, sheet)
    expect(doc).toBeNull()
    expect(blocker).not.toBeNull()
    expect(blocker!.code).toBe('ERR-STAND-TIMELINE-LIMIT-EXCEEDED')
  })

  it('projects CompiledTimeline back to 030-compatible Sheet', () => {
    const layout: CompilerLayout = { rows: 1, cols: 2, blocked_seats: [] }
    const compiled = compileTimeline(
      { main_clips: [{ id: 'b1', duration_beats: 4, signal: 'เริ่ม' }] },
      { bpm: 120, meter: '4/4', layout },
    )
    const sheet = projectCompiledToSheet('Test', 120, '4/4', ['L1'], compiled)
    expect(sheet.title).toBe('Test')
    expect(sheet.cues).toHaveLength(1)
    expect(sheet.cues[0]!.beats).toBe(4)
    expect(sheet.cues[0]!.signal).toBe('เริ่ม')
  })

  it('exports canonical Phase 4 limits matching TIMELINE-SPEC §7.2', () => {
    expect(MAX_OVERLAY_TRACKS).toBe(16)
    expect(MAX_CLIPS_PER_TRACK).toBe(128)
    expect(MAX_TOTAL_OVERLAY_CLIPS).toBe(512)
    expect(MAX_SECTIONS).toBe(32)
    expect(MAX_SAVED_PATTERNS).toBe(64)
  })

  it('resolves overlay target seats for global, zone, and seats while filtering blocked/out-of-bounds seats', () => {
    const layout: CompilerLayout = {
      rows: 2,
      cols: 3,
      blocked_seats: [{ row: 0, col: 1 }],
    }
    const zonesById: Record<number, ZoneCellInput[]> = {
      10: [
        { row: 1, col: 2 },
        { row: 0, col: 1 }, // blocked -> excluded
        { row: 0, col: 0 },
        { row: 0, col: 0 }, // duplicate -> deduplicated
        { row: 5, col: 0 }, // out-of-bounds -> excluded
      ],
    }

    expect(resolveOverlayTargetSeats({ type: 'global', zone_id: null, seats: [] }, layout, zonesById)).toEqual([
      '0,0',
      '0,2',
      '1,0',
      '1,1',
      '1,2',
    ])

    expect(resolveOverlayTargetSeats({ type: 'zone', zone_id: 10, seats: [] }, layout, zonesById)).toEqual([
      '0,0',
      '1,2',
    ])

    expect(resolveOverlayTargetSeats({ type: 'zone', zone_id: 999, seats: [] }, layout, zonesById)).toEqual([])

    expect(
      resolveOverlayTargetSeats(
        { type: 'seats', zone_id: null, seats: ['1,2', '0,1', '0,0', '9,9', '0,0'] },
        layout,
      ),
    ).toEqual(['0,0', '1,2'])
  })

  it('expands wave groups across all 6 directions, hold modes, reversed layouts, and sparse dense grouping', () => {
    const standardLayout: CompilerLayout = {
      rows: 2,
      cols: 6,
      row_direction: 'bottom_to_top',
      col_direction: 'left_to_right',
      blocked_seats: [],
    }
    const reversedLayout: CompilerLayout = {
      rows: 2,
      cols: 6,
      row_direction: 'top_to_bottom',
      col_direction: 'right_to_left',
      blocked_seats: [],
    }

    // Empty targets -> []
    expect(
      expandWaveGroups({ start_beat: 0, duration_beats: 8, wave: null }, [], standardLayout),
    ).toEqual([])
    expect(
      expandWaveGroups(
        {
          start_beat: 0,
          duration_beats: 8,
          wave: { direction: 'left_to_right', step_beats: 1, hold_mode: 'until_clip_end', hold_beats: null },
        },
        [],
        standardLayout,
      ),
    ).toEqual([])

    // Non-wave returns single full interval
    expect(
      expandWaveGroups({ start_beat: 2, duration_beats: 6, wave: null }, ['0,0', '0,2'], standardLayout),
    ).toEqual([[2, 8, ['0,0', '0,2']]])

    // Sparse seats (cols 0, 2, 5) with left_to_right & right_to_left use dense grouping g = 0,1,2
    const sparseSeats = ['0,0', '0,2', '0,5']
    expect(
      expandWaveGroups(
        {
          start_beat: 4,
          duration_beats: 6,
          wave: { direction: 'left_to_right', step_beats: 2, hold_mode: 'until_clip_end', hold_beats: null },
        },
        sparseSeats,
        standardLayout,
      ),
    ).toEqual([
      [4, 10, ['0,0']],
      [6, 10, ['0,2']],
      [8, 10, ['0,5']],
    ])

    expect(
      expandWaveGroups(
        {
          start_beat: 0,
          duration_beats: 5,
          wave: { direction: 'right_to_left', step_beats: 1, hold_mode: 'fixed_beats', hold_beats: 3 },
        },
        sparseSeats,
        standardLayout,
      ),
    ).toEqual([
      [0, 3, ['0,5']],
      [1, 4, ['0,2']],
      [2, 5, ['0,0']],
    ])

    // Reversed col_direction flips visual left_to_right
    expect(
      expandWaveGroups(
        {
          start_beat: 0,
          duration_beats: 6,
          wave: { direction: 'left_to_right', step_beats: 1, hold_mode: 'until_clip_end', hold_beats: null },
        },
        sparseSeats,
        reversedLayout,
      ),
    ).toEqual([
      [0, 6, ['0,5']],
      [1, 6, ['0,2']],
      [2, 6, ['0,0']],
    ])

    // Vertical directions respect row_direction
    const rowSeats = ['0,0', '1,0']
    expect(
      expandWaveGroups(
        {
          start_beat: 0,
          duration_beats: 4,
          wave: { direction: 'bottom_to_top', step_beats: 1, hold_mode: 'until_clip_end', hold_beats: null },
        },
        rowSeats,
        standardLayout,
      ),
    ).toEqual([
      [0, 4, ['0,0']],
      [1, 4, ['1,0']],
    ])
    expect(
      expandWaveGroups(
        {
          start_beat: 0,
          duration_beats: 4,
          wave: { direction: 'top_to_bottom', step_beats: 1, hold_mode: 'until_clip_end', hold_beats: null },
        },
        rowSeats,
        standardLayout,
      ),
    ).toEqual([
      [0, 4, ['1,0']],
      [1, 4, ['0,0']],
    ])
    // Reversed row_direction (top_to_bottom) flips vy
    expect(
      expandWaveGroups(
        {
          start_beat: 0,
          duration_beats: 4,
          wave: { direction: 'bottom_to_top', step_beats: 1, hold_mode: 'until_clip_end', hold_beats: null },
        },
        rowSeats,
        reversedLayout,
      ),
    ).toEqual([
      [0, 4, ['1,0']],
      [1, 4, ['0,0']],
    ])

    // center_out & edges_in on sparse bounding box (vx = 0, 2, 4 -> mid2 = 4; |2*vx - 4| = 4, 0, 4)
    const symSeats = ['0,0', '0,2', '0,4']
    expect(
      expandWaveGroups(
        {
          start_beat: 0,
          duration_beats: 4,
          wave: { direction: 'center_out', step_beats: 1, hold_mode: 'fixed_beats', hold_beats: 2 },
        },
        symSeats,
        standardLayout,
      ),
    ).toEqual([
      [0, 2, ['0,2']],
      [1, 3, ['0,0', '0,4']],
    ])
    expect(
      expandWaveGroups(
        {
          start_beat: 0,
          duration_beats: 4,
          wave: { direction: 'edges_in', step_beats: 1, hold_mode: 'fixed_beats', hold_beats: 2 },
        },
        symSeats,
        standardLayout,
      ),
    ).toEqual([
      [0, 2, ['0,0', '0,4']],
      [1, 3, ['0,2']],
    ])
  })

  it('calls GET and PUT /layouts/{layout}/patterns with versioned SavedPattern payloads', async () => {
    const samplePattern: SavedPattern = {
      id: 'pat-1',
      name: 'ธงแดงแถวหน้า',
      category: 'เปิดโชว์',
      moves: {
        '0,0': [
          {
            hand: 'ขวา',
            action: 'ยก',
            item: 'ป้าย',
            state: 'แดง',
            appearance: '#ef4444',
            visible: true,
            retrigger: false,
          },
        ],
      },
      targets: { '0,0': '#ef4444' },
      created_at: '2026-12-06T00:00:00Z',
    }
    const response: PatternsResponse = {
      patterns: [samplePattern],
      patterns_version: 2,
    }

    const getSpy = vi.spyOn(standApi, 'get').mockResolvedValueOnce(response)
    const putSpy = vi.spyOn(standApi, 'put').mockResolvedValueOnce(response)
    try {
      const fetched = await fetchPatterns(42)
      expect(getSpy).toHaveBeenCalledWith('/layouts/42/patterns')
      expect(fetched).toEqual(response)

      const saved = await savePatterns(42, 1, [samplePattern])
      expect(putSpy).toHaveBeenCalledWith('/layouts/42/patterns', {
        version: 1,
        patterns: [samplePattern],
      })
      expect(saved).toEqual(response)
    } finally {
      getSpy.mockRestore()
      putSpy.mockRestore()
    }
  })
})
