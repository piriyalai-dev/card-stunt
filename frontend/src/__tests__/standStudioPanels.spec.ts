import { createApp, defineComponent, h, nextTick, reactive, type App } from 'vue'
import { afterEach, describe, expect, it } from 'vitest'

import StudioAssetBin, { type StudioMovePreset } from '@/components/stand/studio/StudioAssetBin.vue'
import StudioInspector from '@/components/stand/studio/StudioInspector.vue'
import StudioTimeline from '@/components/stand/studio/StudioTimeline.vue'
import type { StudioEditorMode } from '@/composables/stand/useStudioEditor'
import { computeBaseClipRanges, updateBaseClipMeta } from '@/lib/stand/studioOps'
import type {
  BaseStateClip,
  CompiledIssue,
  CompiledTimeline,
  CompilerMoveInput,
  LyricTimelineBlock,
  OverlayClip,
  OverlayTrack,
  SongSectionMarker,
  TimelineSourceDoc,
} from '@/lib/stand/timelineCompiler'
import type { Dashboard } from '@/services/stand/rehearsal'
import type { StandLayout } from '@/types/stand'

const mountedApps: Array<{ app: App<Element>; host: HTMLDivElement }> = []

afterEach(() => {
  while (mountedApps.length) {
    const item = mountedApps.pop()!
    item.app.unmount()
    item.host.remove()
  }
})

function mountComponent(renderFn: () => ReturnType<typeof h>): HTMLDivElement {
  const host = document.createElement('div')
  document.body.appendChild(host)
  const app = createApp(defineComponent({ setup: () => renderFn }))
  app.mount(host)
  mountedApps.push({ app, host })
  return host
}

function getEl<T extends HTMLElement>(host: ParentNode, selector: string): T {
  const el = host.querySelector<T>(selector)
  if (!el) throw new Error(`Element not found: ${selector}`)
  return el
}

function makeLayout(): StandLayout {
  return {
    id: 1,
    project_id: 10,
    name: 'อัฒจันทร์หลัก',
    rows: 2,
    cols: 3,
    col_direction: 'left_to_right',
    row_direction: 'bottom_to_top',
    row_label_style: 'numeric',
    col_label_style: 'alpha',
    row_label_prefix: '',
    col_label_prefix: '',
    seat_aspect_ratio: 1,
    blocked_seats: [],
    order_index: 0,
    created_at: '2026-12-05T00:00:00Z',
    updated_at: '2026-12-05T00:00:00Z',
  }
}

function makeDashboard(): Dashboard {
  return {
    version: 1,
    equipment_version: 2,
    zones_version: 3,
    equipment: {
      items: {
        ป้ายแดงขาว: {
          kind: 'สองหน้า',
          states: {
            แดง: '#ef4444',
            ขาว: '#ffffff',
          },
        },
      },
      seats: {
        '0,0': [{ item: 'ป้ายแดงขาว', hand: 'ขวา' }],
        '0,1': [{ item: 'ป้ายแดงขาว', hand: 'ขวา' }],
      },
    },
    songs: [],
    roster: [],
    zones: [
      {
        id: 42,
        name: 'แถวหน้า',
        color_hex: '#60a5fa',
        cells: [
          { row: 0, col: 0 },
          { row: 0, col: 1 },
          { row: 0, col: 2 },
        ],
      },
    ],
  }
}

function makeClip(overrides: Partial<BaseStateClip> = {}): BaseStateClip {
  return {
    id: 'clip-1',
    duration_beats: 8,
    signal: 'คิว 1',
    kind: 'นับ',
    line: null,
    highlight: '',
    movement_confirmed: true,
    moves: {},
    targets: {},
    ...overrides,
  }
}

function makeDoc(overrides: Partial<TimelineSourceDoc> = {}): TimelineSourceDoc {
  return {
    schema_version: 1,
    ticks_per_beat: 1,
    main_clips: [
      makeClip({ id: 'clip-1', duration_beats: 8, signal: 'คิว 1' }),
      makeClip({ id: 'clip-2', duration_beats: 8, signal: 'คิว 1' }),
    ],
    lyric_blocks: [
      {
        id: 'lyric-1',
        start_beat: 2,
        duration_beats: 4,
        kind: 'คำร้อง',
        line_no: 1,
        text: 'พิริยาลัย',
        highlight: 'พิริ',
      },
    ],
    lyric_sync_locked: true,
    overlay_tracks: [],
    sections: [],
    ...overrides,
  }
}

function makeCompiled(overrides: Partial<CompiledTimeline> = {}): CompiledTimeline {
  return {
    total_beats: 16,
    total_ms: 8000,
    pre_roll_ms: 0,
    cues: [],
    frames: [],
    issues: [],
    truncated_issues_count: 0,
    has_errors: false,
    ...overrides,
  }
}

describe('StudioTimeline', () => {
  it('switches between NLE Timeline and Quick Step Table and edits shared main_clips', async () => {
    const state = reactive({
      doc: makeDoc(),
      editorMode: 'timeline' as StudioEditorMode,
      playheadBeat: 3,
      selectedClipId: 'clip-1',
    })
    const metaUpdates: Array<{ clipId: string; patch: Record<string, unknown> }> = []

    const host = mountComponent(() =>
      h(StudioTimeline, {
        doc: state.doc,
        clipRanges: computeBaseClipRanges(state.doc.main_clips),
        compiled: makeCompiled(),
        bpm: 120,
        meter: '4/4',
        countInBeats: 0,
        totalBeats: 16,
        totalMs: 8000,
        playheadBeat: state.playheadBeat,
        selectedClipId: state.selectedClipId,
        selectedLyricBlockId: '',
        editorMode: state.editorMode,
        'onUpdate:editorMode': (mode: StudioEditorMode) => {
          state.editorMode = mode
        },
        onUpdateClipMeta: (
          clipId: string,
          patch: Partial<Pick<BaseStateClip, 'duration_beats' | 'signal' | 'kind'>>,
        ) => {
          metaUpdates.push({ clipId, patch })
          state.doc = updateBaseClipMeta(state.doc, clipId, patch)
        },
      }),
    )

    expect(host.querySelector('[data-testid="timeline-nle-view"]')).not.toBeNull()

    // Switch to Quick Step Table
    getEl<HTMLButtonElement>(host, '[data-testid="timeline-mode-table"]').click()
    await nextTick()
    expect(state.editorMode).toBe('quick-table')
    expect(host.querySelector('[data-testid="timeline-quick-table"]')).not.toBeNull()

    // Edit signal and duration inline in Quick Step Table
    const signalInput = getEl<HTMLInputElement>(host, '[data-testid="quick-table-signal-clip-1"]')
    signalInput.value = 'ขึ้นมือพร้อมกัน'
    signalInput.dispatchEvent(new Event('input', { bubbles: true }))

    const durInput = getEl<HTMLInputElement>(host, '[data-testid="quick-table-duration-clip-1"]')
    durInput.value = '12'
    durInput.dispatchEvent(new Event('change', { bubbles: true }))
    await nextTick()

    expect(metaUpdates).toEqual([
      { clipId: 'clip-1', patch: { signal: 'ขึ้นมือพร้อมกัน' } },
      { clipId: 'clip-1', patch: { duration_beats: 12 } },
    ])
    expect(state.doc.main_clips[0]?.signal).toBe('ขึ้นมือพร้อมกัน')
    expect(state.doc.main_clips[0]?.duration_beats).toBe(12)

    // Switch back to NLE Timeline and verify shared main_clips reflects the edits
    getEl<HTMLButtonElement>(host, '[data-testid="timeline-mode-nle"]').click()
    await nextTick()
    expect(getEl(host, '[data-testid="timeline-clip-clip-1"]').textContent).toContain(
      'ขึ้นมือพร้อมกัน',
    )
    expect(getEl(host, '[data-testid="timeline-clip-clip-1"]').textContent).toContain('12♩')
  })

  it('positions .stl-playhead using transform translate3d only (never inline left)', async () => {
    const state = reactive({
      doc: makeDoc(),
      playheadBeat: 2,
    })

    const host = mountComponent(() =>
      h(StudioTimeline, {
        doc: state.doc,
        clipRanges: computeBaseClipRanges(state.doc.main_clips),
        compiled: makeCompiled(),
        bpm: 120,
        meter: '4/4',
        countInBeats: 4,
        totalBeats: 16,
        totalMs: 8000,
        playheadBeat: state.playheadBeat,
        selectedClipId: 'clip-1',
        selectedLyricBlockId: '',
        editorMode: 'timeline',
      }),
    )

    const playhead = getEl<HTMLDivElement>(host, '[data-testid="timeline-playhead"]')
    // (playheadBeat 2 + countInBeats 4) * default pxPerBeat 28 = 168px
    expect(playhead.style.transform).toBe('translate3d(168px, 0, 0)')
    expect(playhead.style.left).toBe('')

    state.playheadBeat = 5.5
    await nextTick()
    expect(playhead.style.transform).toBe('translate3d(266px, 0, 0)')
    expect(playhead.style.left).toBe('')
  })

  it('handles split at playhead and merge (both allowed and rejected per ADR-019 #5)', async () => {
    const state = reactive({
      doc: makeDoc(),
      playheadBeat: 3,
      selectedClipId: 'clip-1',
    })
    const splits: Array<[string, number]> = []
    const merges: string[] = []
    const mergeRejects: Array<{ clipId: string; reason: string }> = []

    const host = mountComponent(() =>
      h(StudioTimeline, {
        doc: state.doc,
        clipRanges: computeBaseClipRanges(state.doc.main_clips),
        compiled: makeCompiled(),
        bpm: 120,
        meter: '4/4',
        countInBeats: 0,
        totalBeats: 16,
        totalMs: 8000,
        playheadBeat: state.playheadBeat,
        selectedClipId: state.selectedClipId,
        selectedLyricBlockId: '',
        editorMode: 'timeline',
        onSplitClip: (clipId: string, splitBeat: number) => {
          splits.push([clipId, splitBeat])
        },
        onMergeNextClip: (clipId: string) => {
          merges.push(clipId)
        },
        onMergeRejected: (payload: { clipId: string; reason: string }) => {
          mergeRejects.push(payload)
        },
      }),
    )

    // Split clip-1 at playheadBeat = 3
    getEl<HTMLButtonElement>(host, '[data-testid="timeline-split-clip"]').click()
    await nextTick()
    expect(splits).toEqual([['clip-1', 3]])

    // Merge clip-1 + clip-2 (allowed: clip-2 has no moves & matching meta/targets)
    getEl<HTMLButtonElement>(host, '[data-testid="timeline-merge-clip"]').click()
    await nextTick()
    expect(merges).toEqual(['clip-1'])
    expect(host.querySelector('[data-testid="timeline-action-feedback"]')).toBeNull()

    // Now make clip-2 contain an authored move -> merge MUST be rejected with Thai feedback
    state.doc = makeDoc({
      main_clips: [
        makeClip({ id: 'clip-1', duration_beats: 8, signal: 'คิว 1' }),
        makeClip({
          id: 'clip-2',
          duration_beats: 8,
          signal: 'คิว 1',
          moves: {
            '0,0': [
              {
                action: 'ยก',
                hand: 'ขวา',
                item: 'ป้ายแดงขาว',
                state: 'แดง',
                appearance: '#ef4444',
                visible: true,
                retrigger: false,
              },
            ],
          },
        }),
      ],
    })
    await nextTick()

    getEl<HTMLButtonElement>(host, '[data-testid="timeline-merge-clip"]').click()
    await nextTick()
    expect(merges).toHaveLength(1)
    expect(mergeRejects).toHaveLength(1)
    expect(getEl(host, '[data-testid="timeline-action-feedback"]').textContent).toContain(
      'ไม่สามารถรวมคิวได้',
    )
  })

  it('coalesces clip right-edge drag trim into a transaction and supports Esc cancel', async () => {
    const doc = makeDoc()
    const events: string[] = []
    const trims: Array<[string, number]> = []

    const host = mountComponent(() =>
      h(StudioTimeline, {
        doc,
        clipRanges: computeBaseClipRanges(doc.main_clips),
        compiled: makeCompiled(),
        bpm: 120,
        meter: '4/4',
        countInBeats: 0,
        totalBeats: 16,
        totalMs: 8000,
        playheadBeat: 0,
        selectedClipId: 'clip-1',
        selectedLyricBlockId: '',
        editorMode: 'timeline',
        onBeginTransaction: () => {
          events.push('begin')
        },
        onTrimClip: (clipId: string, nextDur: number) => {
          trims.push([clipId, nextDur])
        },
        onCommitTransaction: () => {
          events.push('commit')
        },
        onCancelTransaction: () => {
          events.push('cancel')
        },
      }),
    )

    const trimHandle = getEl<HTMLDivElement>(host, '[data-testid="timeline-clip-trim-clip-1"]')

    // Commit path: pointerdown -> pointermove (+56px = +2 beats at 28px/beat) -> pointerup
    trimHandle.dispatchEvent(
      new MouseEvent('pointerdown', { bubbles: true, cancelable: true, button: 0, clientX: 100 }),
    )
    window.dispatchEvent(new MouseEvent('pointermove', { clientX: 156 }))
    window.dispatchEvent(new MouseEvent('pointerup'))
    await nextTick()

    expect(trims).toEqual([['clip-1', 10]])
    expect(events).toEqual(['begin', 'commit'])

    // Cancel path: pointerdown -> pointermove -> Escape keydown
    trimHandle.dispatchEvent(
      new MouseEvent('pointerdown', { bubbles: true, cancelable: true, button: 0, clientX: 100 }),
    )
    window.dispatchEvent(new MouseEvent('pointermove', { clientX: 184 }))
    window.dispatchEvent(new KeyboardEvent('keydown', { key: 'Escape', cancelable: true }))
    await nextTick()

    expect(events).toEqual(['begin', 'commit', 'begin', 'cancel'])
  })

  it('renders interactive overlay_tracks lanes, blocks splitting Wave clips, cancels drag on pointercancel, and supports Rolling Trim & Sections', async () => {
    const waveClip: OverlayClip = {
      id: 'ov-wave',
      start_beat: 0,
      duration_beats: 6,
      label: 'เวฟแถวบน',
      target: { type: 'global', zone_id: null, seats: [] },
      move: {
        action: 'ยก',
        hand: 'ขวา',
        item: 'ป้ายแดงขาว',
        state: 'แดง',
        appearance: '#ef4444',
        visible: true,
        retrigger: false,
      },
      wave: {
        direction: 'left_to_right',
        step_beats: 1,
        hold_mode: 'until_clip_end',
        hold_beats: null,
      },
      is_continuation: false,
    }
    const contClip: OverlayClip = {
      ...waveClip,
      id: 'ov-cont',
      start_beat: 8,
      duration_beats: 4,
      label: 'ต่อเนื่อง',
      wave: null,
      is_continuation: true,
    }
    const track: OverlayTrack = {
      id: 'ov-1',
      name: 'แทร็กเวฟ',
      order_index: 0,
      default_target: { type: 'global', zone_id: null, seats: [] },
      muted: false,
      sync_locked: true,
      clips: [waveClip, contClip],
    }
    const section: SongSectionMarker = {
      id: 'sec-1',
      label: 'Intro',
      start_beat: 0,
      duration_beats: 8,
      color_key: 'amber',
    }
    const doc = makeDoc({
      overlay_tracks: [track],
      sections: [section],
    })

    const state = reactive({
      editMode: 'normal' as 'normal' | 'ripple' | 'rolling',
      selectedOverlayTrackId: 'ov-1',
      selectedOverlayClipId: 'ov-wave',
    })
    const events: string[] = []
    const rollingCalls: Array<[string, number]> = []
    let splitOverlayCalls = 0
    let muteToggles = 0
    let lyricSyncToggles = 0

    const host = mountComponent(() =>
      h(StudioTimeline, {
        doc,
        clipRanges: computeBaseClipRanges(doc.main_clips),
        compiled: makeCompiled(),
        bpm: 120,
        meter: '4/4',
        countInBeats: 0,
        totalBeats: 16,
        totalMs: 8000,
        playheadBeat: 3,
        selectedClipId: 'clip-1',
        selectedLyricBlockId: '',
        selectedOverlayTrackId: state.selectedOverlayTrackId,
        selectedOverlayClipId: state.selectedOverlayClipId,
        editorMode: 'timeline',
        editMode: state.editMode,
        onToggleOverlayMute: () => {
          muteToggles += 1
        },
        onToggleLyricSyncLock: () => {
          lyricSyncToggles += 1
        },
        onSplitOverlayClip: () => {
          splitOverlayCalls += 1
        },
        onRollingTrim: (leftId: string, delta: number) => {
          rollingCalls.push([leftId, delta])
        },
        onBeginTransaction: () => {
          events.push('begin')
        },
        onCommitTransaction: () => {
          events.push('commit')
        },
        onCancelTransaction: () => {
          events.push('cancel')
        },
      }),
    )

    // Interactive overlay track & badges rendered (old read-only placeholder gone)
    expect(host.querySelector('[data-testid="timeline-overlay-readonly"]')).toBeNull()
    expect(getEl(host, '[data-testid="timeline-overlay-track-ov-1"]').textContent).toContain('แทร็กเวฟ')
    expect(getEl(host, '[data-testid="timeline-overlay-clip-ov-wave"]').textContent).toContain('⚡')
    expect(getEl(host, '[data-testid="timeline-overlay-clip-ov-cont"]').textContent).toContain('↳')
    expect(getEl(host, '[data-testid="timeline-section-sec-1"]').textContent).toContain('Intro')

    // Mute & lyric Sync-Lock toggles emit cleanly
    getEl<HTMLButtonElement>(host, '[data-testid="timeline-overlay-mute-ov-1"]').click()
    getEl<HTMLButtonElement>(host, '[data-testid="timeline-lyric-synclock"]').click()
    expect(muteToggles).toBe(1)
    expect(lyricSyncToggles).toBe(1)

    // Splitting a Wave clip shows Thai rejection feedback and does NOT emit split-overlay-clip
    getEl<HTMLButtonElement>(host, '[data-testid="timeline-split-clip"]').click()
    await nextTick()
    expect(splitOverlayCalls).toBe(0)
    expect(getEl(host, '[data-testid="timeline-action-feedback"]').textContent).toContain('Bake Wave')

    // pointercancel during overlay clip drag cancels transaction cleanly
    const ovClipEl = getEl<HTMLDivElement>(host, '[data-testid="timeline-overlay-clip-ov-cont"]')
    ovClipEl.dispatchEvent(
      new MouseEvent('pointerdown', { bubbles: true, cancelable: true, button: 0, clientX: 100 }),
    )
    window.dispatchEvent(new MouseEvent('pointermove', { clientX: 156 }))
    window.dispatchEvent(new Event('pointercancel'))
    await nextTick()
    expect(events).toEqual(['begin', 'cancel'])

    // Rolling Trim mode renders boundary handle and emits rolling-trim on drag
    state.editMode = 'rolling'
    await nextTick()
    const rollHandle = getEl<HTMLDivElement>(host, '[data-testid="timeline-rolling-handle-clip-1"]')
    rollHandle.dispatchEvent(
      new MouseEvent('pointerdown', { bubbles: true, cancelable: true, button: 0, clientX: 100 }),
    )
    window.dispatchEvent(new MouseEvent('pointermove', { clientX: 240 }))
    window.dispatchEvent(new MouseEvent('pointermove', { clientX: 156 }))
    window.dispatchEvent(new MouseEvent('pointerup'))
    await nextTick()
    expect(rollingCalls).toEqual([['clip-1', 5], ['clip-1', 2]])
    expect(events).toEqual(['begin', 'cancel', 'begin', 'commit'])
  })
})

describe('StudioInspector', () => {
  it('switches between BaseStateClip form and LyricTimelineBlock form', async () => {
    const clip = makeClip({ id: 'clip-1', signal: 'นับ 1-8', duration_beats: 8 })
    const lyricBlock: LyricTimelineBlock = {
      id: 'lyric-1',
      start_beat: 4,
      duration_beats: 4,
      kind: 'คำร้อง',
      line_no: 1,
      text: 'พิริยาลัย',
      highlight: 'พิริ',
    }
    const state = reactive({
      selectedLyricBlock: null as LyricTimelineBlock | null,
    })
    const clipUpdates: Array<[string, Record<string, unknown>]> = []
    const lyricUpdates: Array<[string, Record<string, unknown>]> = []
    const deletedLyrics: string[] = []

    const host = mountComponent(() =>
      h(StudioInspector, {
        layout: makeLayout(),
        dashboard: makeDashboard(),
        lyrics: ['พิริยาลัยเกริกไกร'],
        selectedClip: clip,
        selectedClipIndex: 0,
        selectedLyricBlock: state.selectedLyricBlock,
        selectedSeats: ['0,0'],
        compiled: makeCompiled(),
        onUpdateClipMeta: (clipId: string, patch: Record<string, unknown>) => {
          clipUpdates.push([clipId, patch])
        },
        onUpdateLyric: (blockId: string, patch: Record<string, unknown>) => {
          lyricUpdates.push([blockId, patch])
        },
        onDeleteLyric: (blockId: string) => {
          deletedLyrics.push(blockId)
        },
      }),
    )

    expect(host.querySelector('[data-testid="inspector-clip-form"]')).not.toBeNull()
    expect(host.querySelector('[data-testid="inspector-lyric-form"]')).toBeNull()

    const signalEl = getEl<HTMLInputElement>(host, '[data-testid="inspector-clip-signal"]')
    signalEl.value = 'ขึ้นป้ายแดง'
    signalEl.dispatchEvent(new Event('input', { bubbles: true }))
    expect(clipUpdates).toEqual([['clip-1', { signal: 'ขึ้นป้ายแดง' }]])

    // Select lyric block -> switches to LyricTimelineBlock form
    state.selectedLyricBlock = lyricBlock
    await nextTick()
    expect(host.querySelector('[data-testid="inspector-lyric-form"]')).not.toBeNull()
    expect(host.querySelector('[data-testid="inspector-clip-form"]')).toBeNull()

    const lyricTextEl = getEl<HTMLInputElement>(host, '[data-testid="inspector-lyric-text"]')
    lyricTextEl.value = 'เกริกไกร'
    lyricTextEl.dispatchEvent(new Event('input', { bubbles: true }))
    expect(lyricUpdates).toEqual([['lyric-1', { text: 'เกริกไกร' }]])

    getEl<HTMLButtonElement>(host, '[data-testid="inspector-lyric-delete"]').click()
    expect(deletedLyrics).toEqual(['lyric-1'])
  })

  it('lists errors & warnings separately, displays truncated_issues_count, emits jump-to-issue, and enforces readOnly', async () => {
    const errIssue: CompiledIssue = {
      severity: 'error',
      code: 'SEAT_MISSING_ITEM',
      slice_index: 0,
      beat: 4,
      seat: '0,1',
      track_ids: ['main'],
      message: 'ที่นั่ง 0,1 ไม่มีอุปกรณ์ ป้ายแดงขาว',
    }
    const warnIssue: CompiledIssue = {
      severity: 'warning',
      code: 'BAR_ALIGNMENT_WARNING',
      slice_index: 1,
      beat: 8,
      seat: null,
      track_ids: ['main'],
      message: 'ความยาวไม่ลงตัวกับห้องเพลง',
    }
    const jumped: CompiledIssue[] = []

    const host = mountComponent(() =>
      h(StudioInspector, {
        layout: makeLayout(),
        dashboard: makeDashboard(),
        lyrics: ['บรรทัด 1'],
        selectedClip: makeClip(),
        selectedClipIndex: 0,
        selectedLyricBlock: null,
        selectedSeats: ['0,0'],
        compiled: makeCompiled({
          issues: [errIssue, warnIssue],
          truncated_issues_count: 14,
          has_errors: true,
        }),
        readOnly: true,
        onJumpToIssue: (issue: CompiledIssue) => {
          jumped.push(issue)
        },
      }),
    )

    expect(getEl(host, '[data-testid="inspector-error-count"]').textContent).toContain('1')
    expect(getEl(host, '[data-testid="inspector-warn-count"]').textContent).toContain('1')
    expect(getEl(host, '[data-testid="inspector-truncated-badge"]').textContent).toContain(
      '+14 รายการที่ถูกตัดแสดง',
    )

    // Inputs and edit buttons are disabled when readOnly = true
    const signalEl = getEl<HTMLInputElement>(host, '[data-testid="inspector-clip-signal"]')
    const applyBtn = getEl<HTMLButtonElement>(host, '[data-testid="inspector-apply-move"]')
    expect(signalEl.disabled).toBe(true)
    expect(applyBtn.disabled).toBe(true)

    // Clicking an issue still jumps to beat & seat even in readOnly mode
    getEl<HTMLButtonElement>(host, '[data-testid="inspector-issue-error-0"]').click()
    await nextTick()
    expect(jumped).toEqual([errIssue])
  })

  it('edits OverlayClip (Bake Wave, continuation clear, wave split disabled) and SongSectionMarker in StudioInspector', async () => {
    const track: OverlayTrack = {
      id: 't1',
      name: 'แทร็กเวฟหลัก',
      order_index: 0,
      default_target: { type: 'global', zone_id: null, seats: [] },
      muted: false,
      sync_locked: true,
      clips: [],
    }
    const waveClip: OverlayClip = {
      id: 'o1',
      start_beat: 0,
      duration_beats: 8,
      label: 'เวฟ 1',
      target: { type: 'global', zone_id: null, seats: [] },
      move: {
        action: 'ยก',
        hand: 'ขวา',
        item: 'ป้ายแดงขาว',
        state: 'แดง',
        appearance: '#ef4444',
        visible: true,
        retrigger: false,
      },
      wave: {
        direction: 'left_to_right',
        step_beats: 1,
        hold_mode: 'until_clip_end',
        hold_beats: null,
      },
      is_continuation: true,
    }
    const section: SongSectionMarker = {
      id: 'sec-1',
      label: 'Intro',
      start_beat: 0,
      duration_beats: 8,
      color_key: 'amber',
    }
    const state = reactive({
      selectedOverlayTrack: track as OverlayTrack | null,
      selectedOverlayClip: waveClip as OverlayClip | null,
      selectedSection: null as SongSectionMarker | null,
    })
    const baked: Array<[string, string]> = []
    const overlayUpdates: Array<[string, string, Record<string, unknown>]> = []
    const sectionUpdates: Array<[string, Record<string, unknown>]> = []

    const host = mountComponent(() =>
      h(StudioInspector, {
        layout: makeLayout(),
        dashboard: makeDashboard(),
        lyrics: [],
        selectedClip: makeClip(),
        selectedClipIndex: 0,
        selectedLyricBlock: null,
        selectedOverlayTrack: state.selectedOverlayTrack,
        selectedOverlayClip: state.selectedOverlayClip,
        selectedSection: state.selectedSection,
        overlayTracks: [track],
        selectedSeats: ['0,0'],
        compiled: makeCompiled({
          issues: [
            {
              severity: 'error',
              code: 'HAND_CONFLICT',
              slice_index: 0,
              beat: 0,
              seat: '0,0',
              track_ids: ['t1'],
              message: 'มือชนกัน',
            },
          ],
          has_errors: true,
        }),
        onBakeWaveClip: (tid: string, cid: string) => {
          baked.push([tid, cid])
        },
        onUpdateOverlayClip: (tid: string, cid: string, patch: Record<string, unknown>) => {
          overlayUpdates.push([tid, cid, patch])
        },
        onUpdateSection: (sid: string, patch: Record<string, unknown>) => {
          sectionUpdates.push([sid, patch])
        },
      }),
    )

    // Overlay form active, split disabled on Wave clip, Bake Wave emits cleanly
    expect(host.querySelector('[data-testid="inspector-overlay-form"]')).not.toBeNull()
    expect(getEl<HTMLButtonElement>(host, '[data-testid="inspector-split-overlay"]').disabled).toBe(true)
    getEl<HTMLButtonElement>(host, '[data-testid="inspector-bake-wave"]').click()
    expect(baked).toEqual([['t1', 'o1']])

    // Clearing continuation emits is_continuation: false
    getEl<HTMLButtonElement>(host, '[data-testid="inspector-clear-continuation"]').click()
    expect(overlayUpdates).toEqual([['t1', 'o1', { is_continuation: false }]])

    // Issue displays human-readable track name
    expect(getEl(host, '[data-testid="inspector-issue-error-0"]').textContent).toContain('แทร็กเวฟหลัก')

    // Switch to Section Marker form
    state.selectedOverlayTrack = null
    state.selectedOverlayClip = null
    state.selectedSection = section
    await nextTick()
    expect(host.querySelector('[data-testid="inspector-section-form"]')).not.toBeNull()
    const secLabel = getEl<HTMLInputElement>(host, '[data-testid="inspector-section-label"]')
    secLabel.value = 'Hook'
    secLabel.dispatchEvent(new Event('input', { bubbles: true }))
    expect(sectionUpdates).toEqual([['sec-1', { label: 'Hook' }]])
  })
})

describe('StudioAssetBin', () => {
  it('emits select-zone-seats for zone chips, apply-preset-move for equipment, and lyric actions', async () => {
    const presets: StudioMovePreset[] = []
    const appliedMoves: CompilerMoveInput[] = []
    const zoneSelections: Array<[string[], number]> = []
    const addedLyrics: Array<[number, string]> = []
    const boundLyrics: Array<[number, string]> = []

    const host = mountComponent(() =>
      h(StudioAssetBin, {
        dashboard: makeDashboard(),
        lyrics: ['บรรทัดแรกของเพลง', 'บรรทัดที่สอง'],
        selectedSeatCount: 2,
        hasSelectedClip: true,
        readOnly: false,
        onSelectPreset: (preset: StudioMovePreset) => {
          presets.push(preset)
        },
        onApplyPresetMove: (move: CompilerMoveInput) => {
          appliedMoves.push(move)
        },
        onSelectZoneSeats: (seatKeys: string[], zoneId: number) => {
          zoneSelections.push([seatKeys, zoneId])
        },
        onAddLyricBlock: (lineNo: number, text: string) => {
          addedLyrics.push([lineNo, text])
        },
        onBindLyricToClip: (lineNo: number, text: string) => {
          boundLyrics.push([lineNo, text])
        },
      }),
    )

    // Equipment tab: pick hand & apply equipment state
    getEl<HTMLButtonElement>(host, '[data-testid="asset-hand-ขวา"]').click()
    getEl<HTMLButtonElement>(host, '[data-testid="asset-apply-ป้ายแดงขาว-แดง"]').click()
    await nextTick()

    expect(presets.length).toBeGreaterThanOrEqual(2)
    expect(appliedMoves).toEqual([
      {
        action: 'ยก',
        hand: 'ขวา',
        item: 'ป้ายแดงขาว',
        state: 'แดง',
        appearance: '',
        visible: true,
        retrigger: false,
      },
    ])

    // Zones tab: click zone 42 -> emits seat keys of that zone
    getEl<HTMLButtonElement>(host, '[data-testid="asset-tab-zones"]').click()
    await nextTick()
    getEl<HTMLButtonElement>(host, '[data-testid="asset-zone-42"]').click()
    expect(zoneSelections).toEqual([[['0,0', '0,1', '0,2'], 42]])

    // Lyrics tab: add lyric block & bind to clip
    getEl<HTMLButtonElement>(host, '[data-testid="asset-tab-lyrics"]').click()
    await nextTick()
    getEl<HTMLButtonElement>(host, '[data-testid="asset-lyric-add-1"]').click()
    getEl<HTMLButtonElement>(host, '[data-testid="asset-lyric-bind-2"]').click()

    expect(addedLyrics).toEqual([[1, 'บรรทัดแรกของเพลง']])
    expect(boundLyrics).toEqual([[2, 'บรรทัดที่สอง']])
  })
})
