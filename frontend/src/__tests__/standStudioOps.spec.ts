import { describe, expect, it } from 'vitest'

import {
  addBaseClip,
  addLyricBlock,
  applyMoveToBaseClip,
  clearMovesOnBaseClip,
  clearTargetsOnBaseClip,
  computeBaseClipRanges,
  computeBaseHeldAfterClip,
  createInitialStudioDoc,
  deleteBaseClip,
  deleteLyricBlock,
  duplicateBaseClip,
  findBaseClipAtBeat,
  findSliceIndexAtBeat,
  matchTargetsOnBaseClip,
  mergeBaseClips,
  moveLyricBlock,
  paintTargetsOnBaseClip,
  reorderBaseClip,
  splitBaseClipAtBeat,
  trimBaseClip,
  trimLyricBlock,
  updateBaseClipMeta,
  updateLyricBlock,
} from '@/lib/stand/studioOps'
import { preflightDefaultTiming } from '@/lib/stand/studioTimingPreflight'
import {
  compileTimeline,
  type CompilerEquipment,
  type CompilerLayout,
  type TimelineSourceDoc,
} from '@/lib/stand/timelineCompiler'
import {
  REVIEW_CACHE_TTL_MS,
  purgeAllStandClientCaches,
  syncActiveStandUser,
} from '@/services/stand/reviewCache'
import {
  classifyStudioDraft,
  clearStudioDraft,
  readStudioDraft,
  studioDraftKey,
  writeStudioDraft,
} from '@/services/stand/studioDraftCache'

const sampleLayout: CompilerLayout = {
  rows: 1,
  cols: 2,
  row_direction: 'bottom_to_top',
  col_direction: 'left_to_right',
  blocked_seats: [],
}

const sampleKit: CompilerEquipment = {
  items: {
    เพลท: { kind: 'สองหน้า', states: { เขียว: '#00ff00', ขาว: '#ffffff' } },
    พู่: { kind: 'หน้าเดียว', states: { เขียว: '#00ff00' } },
    ป้ายใหญ่: { kind: 'หน้าเดียว', states: { แดง: '#ff0000' } },
  },
  seats: {
    '0,0': [
      { item: 'เพลท', hand: 'ขวา' },
      { item: 'พู่', hand: 'ซ้าย' },
      { item: 'ป้ายใหญ่', hand: 'สองมือ' },
    ],
    '0,1': [{ item: 'เพลท', hand: 'ขวา' }],
  },
}

function makeMemoryStorage(): Storage {
  const map = new Map<string, string>()
  return {
    get length() {
      return map.size
    },
    clear() {
      map.clear()
    },
    getItem(key: string) {
      return map.get(key) ?? null
    },
    key(index: number) {
      return [...map.keys()][index] ?? null
    },
    removeItem(key: string) {
      map.delete(key)
    },
    setItem(key: string, value: string) {
      map.set(key, value)
    },
  }
}

describe('studioOps (Phase 3B Pure NLE Operations)', () => {
  it('preflights authored timing changes without mutating anchored or locked tracks', () => {
    const first = createInitialStudioDoc(4, () => 'first')
    const doc = addBaseClip(first, { duration_beats: 4 }, () => 'second').doc
    doc.lyric_blocks = [{ id: 'lyric', kind: 'คำร้อง', line_no: null, text: 'พิริยาลัย', highlight: '', start_beat: 1, duration_beats: 3 }]
    doc.sections = [{ id: 'section', label: 'ท่อนสอง', start_beat: 4, duration_beats: 4, color_key: 'blue' }]
    const original = structuredClone(doc)
    const plan = preflightDefaultTiming(doc, { kind: 'trim', clipId: 'first', duration: 2 }, sampleKit, () => 'new')
    expect(plan.requiresReview).toBe(true)
    expect(plan.options.map((option) => option.choice)).toEqual(['normal', 'ripple', 'rolling'])
    expect(plan.options[0]!.effects).toContain('ท่อนเพลง ท่อนสอง · ยังเริ่มที่จังหวะ 5 แต่ตรงกับท่าเชียร์ต่างจากเดิม · เลยจบเพลง 2 จังหวะ')
    expect(plan.options[1]!.doc.lyric_blocks[0]?.duration_beats).toBe(1)
    expect(plan.options[2]!.doc.main_clips.map((clip) => clip.duration_beats)).toEqual([2, 6])
    expect(plan.options[2]!.doc.lyric_blocks).toEqual(doc.lyric_blocks)
    expect(doc).toEqual(original)

    const reorder = preflightDefaultTiming(doc, { kind: 'reorder', clipId: 'first', index: 1 }, sampleKit, () => 'new')
    expect(reorder.requiresReview).toBe(true)
    expect(reorder.options.map((option) => option.choice)).toEqual(['normal'])
    expect(reorder.options[0]!.total).toBe(8)
    expect(reorder.options[0]!.doc.main_clips.map((clip) => clip.id)).toEqual(['second', 'first'])
  })
  it('splits a BaseStateClip without repeating moves and preserves exact total_ms invariance', () => {
    let doc = createInitialStudioDoc(3, () => 'clip-1')
    doc = applyMoveToBaseClip(doc, 'clip-1', ['0,0'], {
      action: 'ยก',
      hand: 'ขวา',
      item: 'เพลท',
      state: 'เขียว',
      appearance: '#00ff00',
      visible: true,
    })
    doc = paintTargetsOnBaseClip(doc, 'clip-1', ['0,0'], '#00ff00')

    const beforeCompiled = compileTimeline(doc, {
      bpm: 180,
      meter: '4/4',
      layout: sampleLayout,
      kit: sampleKit,
    })
    expect(beforeCompiled.total_ms).toBe(1000)

    const res = splitBaseClipAtBeat(doc, 'clip-1', 1, () => 'clip-2')
    expect(res.ok).toBe(true)
    if (!res.ok) return

    expect(res.affectedId).toBe('clip-2')
    expect(res.doc.main_clips).toHaveLength(2)
    expect(res.doc.main_clips[0]!.id).toBe('clip-1')
    expect(res.doc.main_clips[0]!.duration_beats).toBe(1)
    expect(res.doc.main_clips[0]!.moves['0,0']).toHaveLength(1)
    expect(res.doc.main_clips[1]!.id).toBe('clip-2')
    expect(res.doc.main_clips[1]!.duration_beats).toBe(2)
    expect(res.doc.main_clips[1]!.moves).toEqual({})
    expect(res.doc.main_clips[1]!.targets).toEqual({ '0,0': '#00ff00' })

    const afterCompiled = compileTimeline(res.doc, {
      bpm: 180,
      meter: '4/4',
      layout: sampleLayout,
      kit: sampleKit,
    })
    expect(afterCompiled.total_ms).toBe(1000)
    expect(afterCompiled.cues).toHaveLength(2)
    expect(afterCompiled.cues[0]!.moves['0,0']).toHaveLength(1)
    expect(afterCompiled.cues[1]!.moves).toEqual({})
    expect(afterCompiled.frames[1]).toEqual({ '0,0': '#00ff00' })

    // Invalid split boundaries return ok: false
    expect(splitBaseClipAtBeat(doc, 'clip-1', 0).ok).toBe(false)
    expect(splitBaseClipAtBeat(doc, 'clip-1', 3).ok).toBe(false)
    expect(splitBaseClipAtBeat(doc, 'missing', 1).ok).toBe(false)
  })

  it('duplicates a BaseStateClip by snapshotting base_held (no duplicate move adjacent, full picture when moved)', () => {
    let doc = createInitialStudioDoc(4, () => 'c1')
    doc = applyMoveToBaseClip(doc, 'c1', ['0,0'], {
      action: 'ยก',
      hand: 'ขวา',
      item: 'เพลท',
      state: 'เขียว',
      appearance: '#00ff00',
      visible: true,
    })
    doc = paintTargetsOnBaseClip(doc, 'c1', ['0,0'], '#00ff00')

    // Clip 2 holds the plate without authoring new moves
    const added2 = addBaseClip(doc, { duration_beats: 4, signal: 'ค้าง' }, () => 'c2')
    doc = paintTargetsOnBaseClip(added2.doc, 'c2', ['0,0'], '#00ff00')

    // Duplicate clip 2 -> should snapshot the held plate from clip 1 with retrigger: false
    const dup = duplicateBaseClip(doc, 'c2', sampleKit, () => 'c2-copy')
    expect(dup.ok).toBe(true)
    if (!dup.ok) return

    const copyClip = dup.doc.main_clips[2]!
    expect(copyClip.id).toBe('c2-copy')
    expect(copyClip.moves['0,0']).toEqual([
      expect.objectContaining({
        hand: 'ขวา',
        item: 'เพลท',
        state: 'เขียว',
        appearance: '#00ff00',
        retrigger: false,
      }),
    ])

    // Adjacent to c2: Delta Normalization suppresses redundant move
    const adjacentCompiled = compileTimeline(dup.doc, {
      bpm: 120,
      meter: '4/4',
      layout: sampleLayout,
      kit: sampleKit,
    })
    expect(adjacentCompiled.cues[2]!.moves).toEqual({})
    expect(adjacentCompiled.frames[2]).toEqual({ '0,0': '#00ff00' })

    // Insert a hide clip between c2 and c2-copy -> moving copy after hide reproduces full picture!
    const addedHide = addBaseClip(
      dup.doc,
      { duration_beats: 4, signal: 'เก็บ', insertAfterId: 'c2' },
      () => 'c-hide',
    )
    const docWithHide = applyMoveToBaseClip(addedHide.doc, 'c-hide', ['0,0'], {
      action: 'เก็บท่า',
      hand: 'ขวา',
      item: '',
      state: '',
      appearance: '',
      visible: false,
    })
    const movedCompiled = compileTimeline(docWithHide, {
      bpm: 120,
      meter: '4/4',
      layout: sampleLayout,
      kit: sampleKit,
    })
    expect(movedCompiled.frames[2]).toEqual({})
    expect(movedCompiled.cues[3]!.moves['0,0']).toHaveLength(1)
    expect(movedCompiled.frames[3]).toEqual({ '0,0': '#00ff00' })
  })

  it('avoids replaying itemless instructions and restores an exact picture when a duplicate moves', () => {
    const compile = (doc: TimelineSourceDoc) => compileTimeline(doc, {
      bpm: 120, meter: '4/4', layout: sampleLayout,
    })
    const pose = { action: 'Raise', hand: 'ขวา', appearance: '#ffffff' } as const
    let doc = applyMoveToBaseClip(createInitialStudioDoc(4, () => 'source'), 'source', ['0,0'], pose)
    doc = addBaseClip(doc, { duration_beats: 4 }, () => 'other').doc
    doc = applyMoveToBaseClip(doc, 'other', ['0,1'], { ...pose, hand: 'สองมือ' })
    doc = applyMoveToBaseClip(doc, 'other', ['0,0'], { ...pose, hand: 'ซ้าย', appearance: '#ff0000' })
    const duplicate = duplicateBaseClip(doc, 'source', null, () => 'copy')
    if (!duplicate.ok) throw new Error(duplicate.reason)

    const adjacent = compile(duplicate.doc)
    expect(adjacent.frames[1]).toEqual(adjacent.frames[0])
    expect(adjacent.cues[1]?.moves).toEqual({})

    const moved = compile(reorderBaseClip(duplicate.doc, 'copy', 2))
    expect(moved.frames[2]).toEqual(moved.frames[0])
    expect(moved.frames[2]).toEqual({ '0,0': '#ffffff' })
    expect(moved.cues[2]?.moves['0,1']).toEqual([
      expect.objectContaining({ hand: 'สองมือ', visible: false }),
    ])
  })

  it('tracks two-hand vs single-hand transitions accurately in computeBaseHeldAfterClip', () => {
    let doc = createInitialStudioDoc(4, () => 'c1')
    doc = applyMoveToBaseClip(doc, 'c1', ['0,0'], {
      action: 'ชูสองมือ',
      hand: 'สองมือ',
      item: 'ป้ายใหญ่',
      state: 'แดง',
      visible: true,
    })
    const c2 = addBaseClip(doc, { duration_beats: 4, signal: 'เปลี่ยนมือ' }, () => 'c2')
    doc = applyMoveToBaseClip(c2.doc, 'c2', ['0,0'], {
      action: 'ยกขวา',
      hand: 'ขวา',
      item: 'เพลท',
      state: 'ขาว',
      visible: true,
    })

    const heldAt0 = computeBaseHeldAfterClip(doc.main_clips, 0, sampleKit)
    expect(heldAt0.get('0,0')?.['สองมือ']?.appearance).toBe('#ff0000')

    const heldAt1 = computeBaseHeldAfterClip(doc.main_clips, 1, sampleKit)
    expect(heldAt1.get('0,0')?.['สองมือ']).toBeUndefined()
    expect(heldAt1.get('0,0')?.['ขวา']?.appearance).toBe('#ffffff')
  })

  it('enforces strict Merge contract (ADR-019 Finding #5): allows safe merge and rejects all 4 unsafe cases', () => {
    let doc = createInitialStudioDoc(4, () => 'c1')
    doc = applyMoveToBaseClip(doc, 'c1', ['0,0'], {
      action: 'ยก',
      hand: 'ขวา',
      item: 'เพลท',
      state: 'เขียว',
      visible: true,
    })
    doc = paintTargetsOnBaseClip(doc, 'c1', ['0,0'], '#00ff00')

    // Split produces a merge-compatible pair (second has moves={})
    const split = splitBaseClipAtBeat(doc, 'c1', 2, () => 'c2')
    expect(split.ok).toBe(true)
    if (!split.ok) return

    const safeMerge = mergeBaseClips(split.doc, 'c1')
    expect(safeMerge.ok).toBe(true)
    if (!safeMerge.ok) throw new Error('expected safeMerge to succeed')
    expect(safeMerge.affectedId).toBe('c1')
    expect(safeMerge.doc.main_clips).toHaveLength(1)
    expect(safeMerge.doc.main_clips[0]!.duration_beats).toBe(4)

    // (a) Second clip has authored move even on another seat -> REJECT
    const withSecondMove = applyMoveToBaseClip(split.doc, 'c2', ['0,1'], {
      action: 'ยก',
      hand: 'ขวา',
      item: 'เพลท',
      state: 'ขาว',
      visible: true,
    })
    expect(mergeBaseClips(withSecondMove, 'c1').ok).toBe(false)

    // (b) Differing signal metadata -> REJECT
    const diffSignal = updateBaseClipMeta(split.doc, 'c2', { signal: 'สัญญาณใหม่' })
    expect(mergeBaseClips(diffSignal, 'c1').ok).toBe(false)

    // (c) Differing targets -> REJECT
    const diffTargets = paintTargetsOnBaseClip(split.doc, 'c2', ['0,1'], '#ffffff')
    expect(mergeBaseClips(diffTargets, 'c1').ok).toBe(false)

    // (d) Combined duration > 512 -> REJECT
    let tooLong = trimBaseClip(split.doc, 'c1', 300)
    tooLong = trimBaseClip(tooLong, 'c2', 250)
    expect(mergeBaseClips(tooLong, 'c1').ok).toBe(false)
  })

  it('supports trim, reorder, lyric blocks, move/target authoring, target auto-match, and lookup helpers', () => {
    let doc = createInitialStudioDoc(8, () => 'c1')
    const added = addBaseClip(doc, { duration_beats: 4, signal: 'คิว 2' }, () => 'c2')
    doc = added.doc

    expect(computeBaseClipRanges(doc.main_clips).map((r) => [r.startBeat, r.endBeat])).toEqual([
      [0, 8],
      [8, 12],
    ])
    expect(findBaseClipAtBeat(doc.main_clips, 9)?.clip.id).toBe('c2')

    doc = trimBaseClip(doc, 'c1', 16)
    expect(doc.main_clips[0]!.duration_beats).toBe(16)

    doc = reorderBaseClip(doc, 'c2', 0)
    expect(doc.main_clips.map((c) => c.id)).toEqual(['c2', 'c1'])

    // Lyric block ops
    const lb = addLyricBlock(doc, { start_beat: 2, duration_beats: 4, text: 'ท่อน 1' }, () => 'lb1')
    doc = moveLyricBlock(lb.doc, 'lb1', 6)
    doc = trimLyricBlock(doc, 'lb1', 8)
    doc = updateLyricBlock(doc, 'lb1', { highlight: 'ท่อน' })
    expect(doc.lyric_blocks[0]).toMatchObject({
      id: 'lb1',
      start_beat: 6,
      duration_beats: 8,
      text: 'ท่อน 1',
      highlight: 'ท่อน',
    })
    doc = deleteLyricBlock(doc, 'lb1')
    expect(doc.lyric_blocks).toHaveLength(0)

    // Target color matching: 0,0 has BOTH เพลท(เขียว) and พู่(เขียว) -> ambiguous; 0,1 has only เพลท(เขียว) -> auto
    doc = paintTargetsOnBaseClip(doc, 'c2', ['0,0', '0,1'], '#00ff00')
    const matched = matchTargetsOnBaseClip(doc, 'c2', [], sampleKit)
    expect(matched.autoMatched).toBe(1)
    expect(matched.ambiguous).toHaveLength(1)
    expect(matched.ambiguous[0]!.seat).toBe('0,0')
    expect(matched.ambiguous[0]!.options).toHaveLength(2)
    expect(matched.impossible).toBe(0)

    // Clear moves & targets
    doc = clearMovesOnBaseClip(matched.doc, 'c2', ['0,1'])
    expect(doc.main_clips[0]!.moves['0,1']).toBeUndefined()
    doc = clearTargetsOnBaseClip(doc, 'c2', ['0,0'])
    expect(doc.main_clips[0]!.targets['0,0']).toBeUndefined()

    // Slice lookup including count-in pre-roll (< 0 -> 0)
    const compiled = compileTimeline(doc, {
      bpm: 120,
      meter: '4/4',
      count_in_beats: 4,
      layout: sampleLayout,
      kit: sampleKit,
    })
    expect(findSliceIndexAtBeat(compiled, -2)).toBe(0)
    expect(findSliceIndexAtBeat(compiled, 0)).toBe(0)
    expect(findSliceIndexAtBeat(compiled, 5)).toBe(1)
    expect(findSliceIndexAtBeat(null, 0)).toBe(-1)

    doc = deleteBaseClip(doc, 'c2')
    expect(doc.main_clips.map((c) => c.id)).toEqual(['c1'])
  })

  it('preserves pre-existing overlay_tracks, sections, and lyric_sync_locked untouched across Phase 3 ops', () => {
    const docWithPhase4Fields: TimelineSourceDoc = {
      schema_version: 1,
      ticks_per_beat: 1,
      main_clips: [
        {
          id: 'c1',
          duration_beats: 8,
          signal: 'เริ่ม',
          kind: 'นับ',
          line: null,
          highlight: '',
          movement_confirmed: true,
          moves: {},
          targets: {},
        },
      ],
      lyric_blocks: [],
      lyric_sync_locked: false,
      overlay_tracks: [
        {
          id: 'ov-track-1',
          name: 'แทร็กเวฟ',
          order_index: 1,
          default_target: { type: 'global', zone_id: null, seats: [] },
          muted: false,
          sync_locked: true,
          clips: [],
        },
      ],
      sections: [
        { id: 'sec-1', label: 'Intro', start_beat: 0, duration_beats: 8, color_key: 'amber' },
      ],
    }

    const split = splitBaseClipAtBeat(docWithPhase4Fields, 'c1', 4, () => 'c2')
    expect(split.ok).toBe(true)
    if (!split.ok) return
    expect(split.doc.lyric_sync_locked).toBe(false)
    expect(split.doc.overlay_tracks).toEqual(docWithPhase4Fields.overlay_tracks)
    expect(split.doc.sections).toEqual(docWithPhase4Fields.sections)
  })
})

describe('studioDraftCache (Phase 3B User-Scoped Crash-Recovery Draft)', () => {
  it('writes, reads, expires at 12h TTL, clears, and purges on logout/account switch', () => {
    const storage = makeMemoryStorage()
    const now = 1_700_000_000_000
    const timeline = createInitialStudioDoc(8, () => 'c1')

    expect(studioDraftKey(42, 9)).toBe('stand:studio:draft:v1:u42:s9')

    writeStudioDraft(
      {
        userId: 42,
        projectId: 10,
        layoutId: 101,
        songId: 9,
        baseSongVersion: 3,
        baseEquipmentVersion: 5,
        baseZonesVersion: 2,
        title: 'ร่างเพลง',
        bpm: 120,
        meter: '4/4',
        countInBeats: 4,
        lyrics: ['บรรทัด 1'],
        timeline,
      },
      now,
      storage,
    )

    const loaded = readStudioDraft(42, 9, now + 60_000, storage)
    expect(loaded).not.toBeNull()
    expect(loaded?.baseSongVersion).toBe(3)
    expect(loaded?.baseEquipmentVersion).toBe(5)
    expect(loaded?.baseZonesVersion).toBe(2)

    // User isolation: another user cannot read user 42's draft
    expect(readStudioDraft(99, 9, now + 60_000, storage)).toBeNull()

    // Account switch via syncActiveStandUser purges all studio drafts automatically
    syncActiveStandUser(42, storage)
    writeStudioDraft(
      {
        userId: 42,
        projectId: 10,
        layoutId: 101,
        songId: 9,
        baseSongVersion: 3,
        baseEquipmentVersion: 5,
        baseZonesVersion: 2,
        title: 'ร่างเพลง',
        bpm: 120,
        meter: '4/4',
        countInBeats: 4,
        lyrics: [],
        timeline,
      },
      now,
      storage,
    )
    syncActiveStandUser(99, storage)
    expect(readStudioDraft(42, 9, now + 60_000, storage)).toBeNull()

    // Hard 12h TTL expiry deletes draft
    writeStudioDraft(
      {
        userId: 99,
        projectId: 10,
        layoutId: 101,
        songId: 9,
        baseSongVersion: 3,
        baseEquipmentVersion: 5,
        baseZonesVersion: 2,
        title: 'ร่างหมดอายุ',
        bpm: 120,
        meter: '4/4',
        countInBeats: 0,
        lyrics: [],
        timeline,
      },
      now,
      storage,
    )
    expect(readStudioDraft(99, 9, now + REVIEW_CACHE_TTL_MS, storage)).toBeNull()
    expect(storage.getItem(studioDraftKey(99, 9))).toBeNull()

    // purgeAllStandClientCaches + explicit clearStudioDraft
    writeStudioDraft(
      {
        userId: 99,
        projectId: 10,
        layoutId: 101,
        songId: 12,
        baseSongVersion: 1,
        baseEquipmentVersion: 1,
        baseZonesVersion: 1,
        title: 'ร่าง 12',
        bpm: 120,
        meter: '4/4',
        countInBeats: 0,
        lyrics: [],
        timeline,
      },
      now,
      storage,
    )
    clearStudioDraft(99, 12, storage)
    expect(readStudioDraft(99, 12, now + 1000, storage)).toBeNull()

    writeStudioDraft(
      {
        userId: 99,
        projectId: 10,
        layoutId: 101,
        songId: 13,
        baseSongVersion: 1,
        baseEquipmentVersion: 1,
        baseZonesVersion: 1,
        title: 'ร่าง 13',
        bpm: 120,
        meter: '4/4',
        countInBeats: 0,
        lyrics: [],
        timeline,
      },
      now,
      storage,
    )
    purgeAllStandClientCaches(storage)
    expect(readStudioDraft(99, 13, now + 1000, storage)).toBeNull()
  })

  it('classifies recovery draft states including equipment/zones dependency drift (Finding #8)', () => {
    const draft = writeStudioDraft(
      {
        userId: 7,
        projectId: 10,
        layoutId: 101,
        songId: 5,
        baseSongVersion: 4,
        baseEquipmentVersion: 2,
        baseZonesVersion: 3,
        title: 'เพลง 5',
        bpm: 120,
        meter: '4/4',
        countInBeats: 0,
        lyrics: [],
        timeline: createInitialStudioDoc(8, () => 'c1'),
      },
      1_700_000_000_000,
      null,
    )

    expect(
      classifyStudioDraft(draft, { layoutId: 101, version: 4, equipmentVersion: 2, zonesVersion: 3 }),
    ).toBe('recoverable')

    expect(
      classifyStudioDraft(draft, { layoutId: 101, version: 4, equipmentVersion: 9, zonesVersion: 3 }),
    ).toBe('recoverable_with_drift')

    expect(
      classifyStudioDraft(draft, { layoutId: 101, version: 4, equipmentVersion: 2, zonesVersion: 8 }),
    ).toBe('recoverable_with_drift')

    expect(
      classifyStudioDraft(draft, { layoutId: 101, version: 5, equipmentVersion: 2, zonesVersion: 3 }),
    ).toBe('stale_song_version')

    expect(
      classifyStudioDraft(draft, { layoutId: 999, version: 4, equipmentVersion: 2, zonesVersion: 3 }),
    ).toBe('mismatch_layout')
  })
})
