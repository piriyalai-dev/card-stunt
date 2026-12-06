// @vitest-environment node
import { createHash } from 'node:crypto'
import { readFileSync } from 'node:fs'
import path from 'node:path'
import { describe, expect, it } from 'vitest'

import {
  TimelineCompilerError,
  compileTimeline,
  type CompiledCue,
  type CompilerEquipment,
  type CompilerLayout,
  type TimelineSourceDocInput,
  type ZoneCellInput,
} from '@/lib/stand/timelineCompiler'

interface BenchmarkFixture {
  schema_version: number
  description: string
  bpm: number
  meter: string
  count_in_beats: number
  lyrics: string[]
  layout: CompilerLayout
  zones_by_id: Record<string, ZoneCellInput[]>
  kit: CompilerEquipment
  doc: TimelineSourceDocInput
  expected_summary: {
    slice_count: number
    total_beats: number
    total_ms: number
    pre_roll_ms: number
    has_errors: boolean
    issue_count: number
    canonical_sha256: string
  }
}

const FIXTURE_PATH = path.resolve(
  import.meta.dirname,
  '../../../backend/tests/fixtures/stand_benchmark_150.json',
)
const ENFORCE_STRICT_BUDGET = process.env.STAND_ENFORCE_PERF_BUDGET === '1'

function canonicalize(value: unknown): unknown {
  if (Array.isArray(value)) return value.map(canonicalize)
  if (value !== null && typeof value === 'object') {
    const out: Record<string, unknown> = {}
    for (const k of Object.keys(value as Record<string, unknown>).sort()) {
      out[k] = canonicalize((value as Record<string, unknown>)[k])
    }
    return out
  }
  return value
}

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
        if (val && !uniqueColors.includes(val)) uniqueColors.push(val)
      }
      if (uniqueColors.length > 0) colors[seat] = uniqueColors.join(' / ')
      else delete colors[seat]
    }
    out.push({ ...colors })
  }
  return out
}

describe('Phase 6B: TypeScript 150-Seat Compiler Benchmark, Parity & Fast-Fail', () => {
  it('compiles shared 10x15 (150-seat) fixture with exact Python SHA-256 parity and measures budget', async () => {
    const fx = JSON.parse(readFileSync(FIXTURE_PATH, 'utf-8')) as BenchmarkFixture
    const opts = {
      bpm: fx.bpm,
      meter: fx.meter,
      count_in_beats: fx.count_in_beats,
      lyrics: fx.lyrics,
      layout: fx.layout,
      zones_by_id: fx.zones_by_id,
      kit: fx.kit,
    }

    // Warmup V8 TurboFan JIT & allow concurrent tier-up to settle (mirrors interactive Studio session)
    for (let i = 0; i < 60; i += 1) {
      compileTimeline(fx.doc, opts)
    }
    await new Promise((resolve) => setTimeout(resolve, 600))
    for (let i = 0; i < 30; i += 1) {
      compileTimeline(fx.doc, opts)
    }

    const samplesMs: number[] = []
    let compiled = compileTimeline(fx.doc, opts)
    for (let i = 0; i < 50; i += 1) {
      const t0 = performance.now()
      compiled = compileTimeline(fx.doc, opts)
      samplesMs.push(performance.now() - t0)
    }

    expect(compiled.has_errors).toBe(false)
    expect(compiled.cues).toHaveLength(fx.expected_summary.slice_count)
    expect(compiled.frames).toHaveLength(fx.expected_summary.slice_count)
    expect(compiled.total_beats).toBe(fx.expected_summary.total_beats)
    expect(compiled.total_ms).toBe(fx.expected_summary.total_ms)
    expect(compiled.pre_roll_ms).toBe(fx.expected_summary.pre_roll_ms)
    expect(compiled.issues).toHaveLength(fx.expected_summary.issue_count)
    expect(replayFramesFromCues(compiled.cues)).toEqual(compiled.frames)

    const canon = JSON.stringify(canonicalize(compiled))
    const sha256 = createHash('sha256').update(canon, 'utf-8').digest('hex')
    expect(sha256).toBe(fx.expected_summary.canonical_sha256)

    const sorted = [...samplesMs].sort((a, b) => a - b)
    const medianMs = sorted[Math.floor(sorted.length / 2)]!
    const p95Ms = sorted[Math.floor(sorted.length * 0.95) - 1]!
    console.info(
      `[6B TS 150-seat compile] slices=${compiled.cues.length} min=${sorted[0]!.toFixed(3)}ms median=${medianMs.toFixed(3)}ms p95=${p95Ms.toFixed(3)}ms max=${sorted[sorted.length - 1]!.toFixed(3)}ms`,
    )

    const maxMedianMs = ENFORCE_STRICT_BUDGET ? 3.0 : 60.0
    expect(medianMs).toBeLessThan(maxMedianMs)
  })

  it('rejects > 1,024 slices and > 250,000 work ops BEFORE materialization (< 50ms)', () => {
    const kitSmall: CompilerEquipment = {
      items: { plate: { kind: 'หน้าเดียว', states: { red: '#ef4444' } } },
      seats: { '0,0': [{ item: 'plate', hand: 'ขวา' }] },
    }
    const layoutSmall: CompilerLayout = {
      rows: 2,
      cols: 2,
      row_direction: 'bottom_to_top',
      col_direction: 'left_to_right',
      blocked_seats: [],
    }

    const tracks = Array.from({ length: 4 }, (_, tIdx) => ({
      id: `tr-${tIdx}`,
      name: `T${tIdx}`,
      order_index: tIdx,
      muted: false,
      sync_locked: true,
      clips: Array.from({ length: 128 }, (__, cIdx) => ({
        id: `ov-${tIdx}-${cIdx}`,
        start_beat: tIdx * 300 + cIdx * 2,
        duration_beats: 1,
        label: 'c',
        target: { type: 'seats' as const, zone_id: null, seats: ['0,0'] },
        move: {
          action: 'ยก',
          hand: 'ขวา' as const,
          item: 'plate',
          state: 'red',
          appearance: '#ef4444',
          visible: true,
          retrigger: false,
        },
        wave: null,
        is_continuation: false,
      })),
    }))

    const docSlices: TimelineSourceDocInput = {
      schema_version: 1,
      ticks_per_beat: 1,
      lyric_sync_locked: true,
      sections: [],
      lyric_blocks: [],
      main_clips: Array.from({ length: 4 }, (_, i) => ({
        id: `mc-${i}`,
        duration_beats: 512,
        signal: `c-${i}`,
      })),
      overlay_tracks: tracks,
    }

    const t0 = performance.now()
    let sliceErr: unknown = null
    try {
      compileTimeline(docSlices, { bpm: 120, meter: '4/4', layout: layoutSmall, kit: kitSmall })
    } catch (e) {
      sliceErr = e
    }
    const sliceElapsed = performance.now() - t0
    expect(sliceErr).toBeInstanceOf(TimelineCompilerError)
    expect((sliceErr as TimelineCompilerError).code).toBe('ERR-STAND-TIMELINE-LIMIT-EXCEEDED')
    expect(sliceElapsed).toBeLessThan(50)

    const layoutLarge: CompilerLayout = {
      rows: 50,
      cols: 50,
      row_direction: 'bottom_to_top',
      col_direction: 'left_to_right',
      blocked_seats: [],
    }
    const docOps: TimelineSourceDocInput = {
      schema_version: 1,
      ticks_per_beat: 1,
      lyric_sync_locked: true,
      sections: [],
      lyric_blocks: [],
      main_clips: Array.from({ length: 110 }, (_, i) => ({
        id: `mc-${i}`,
        duration_beats: 4,
        signal: `c-${i}`,
      })),
      overlay_tracks: [
        {
          id: 'tr-wave',
          name: 'Wave',
          order_index: 0,
          muted: false,
          sync_locked: true,
          clips: [
            {
              id: 'ov-w',
              start_beat: 0,
              duration_beats: 20,
              label: 'w',
              target: { type: 'global', zone_id: null, seats: [] },
              move: {
                action: 'ยก',
                hand: 'ขวา',
                item: 'plate',
                state: 'red',
                appearance: '#ef4444',
                visible: true,
                retrigger: false,
              },
              wave: {
                direction: 'left_to_right',
                step_beats: 1,
                hold_mode: 'fixed_beats',
                hold_beats: 2,
              },
              is_continuation: false,
            },
          ],
        },
      ],
    }

    const t1 = performance.now()
    let opsErr: unknown = null
    try {
      compileTimeline(docOps, { bpm: 120, meter: '4/4', layout: layoutLarge, kit: kitSmall })
    } catch (e) {
      opsErr = e
    }
    const opsElapsed = performance.now() - t1
    expect(opsErr).toBeInstanceOf(TimelineCompilerError)
    expect((opsErr as TimelineCompilerError).code).toBe('ERR-STAND-TIMELINE-LIMIT-EXCEEDED')
    expect(opsElapsed).toBeLessThan(50)
  })
})
