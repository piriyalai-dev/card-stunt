import { describe, expect, it } from 'vitest'

import {
  addOverlayClip,
  addOverlayTrack,
  addSectionMarker,
  applyPatternToBaseClip,
  applyRippleToInterval,
  bakeWaveOverlayClip,
  createPatternFromBaseClip,
  deleteOverlayClip,
  deleteOverlayTrack,
  deleteSectionMarker,
  moveOverlayClip,
  moveSectionMarker,
  reconcileTrackContinuations,
  reorderOverlayTrack,
  rippleAddBaseClip,
  rippleDeleteBaseClip,
  rippleTrimBaseClip,
  rollingTrimBaseClips,
  setLyricSyncLocked,
  splitOverlayClipAtBeat,
  trimOverlayClip,
  trimOverlayClipLeft,
  trimSectionMarker,
  updateOverlayClip,
  updateOverlayTrack,
  updateSectionMarker,
} from '@/lib/stand/studioAdvancedOps'
import {
  addBaseClip,
  addLyricBlock,
  applyMoveToBaseClip,
  createInitialStudioDoc,
  paintTargetsOnBaseClip,
} from '@/lib/stand/studioOps'
import {
  MAX_OVERLAY_TRACKS,
  MAX_SECTIONS,
  compileTimeline,
  type CompilerEquipment,
  type CompilerLayout,
  type TimelineSourceDoc,
  type ZoneCellInput,
} from '@/lib/stand/timelineCompiler'

const layout2x4: CompilerLayout = {
  rows: 2,
  cols: 4,
  row_direction: 'bottom_to_top',
  col_direction: 'left_to_right',
  blocked_seats: [],
}

const sampleKit: CompilerEquipment = {
  items: {
    ป้ายใหญ่: { kind: 'หน้าเดียว', states: { แดง: '#ef4444' } },
    พู่ซ้าย: { kind: 'หน้าเดียว', states: { เหลือง: '#facc15' } },
    พู่ขวา: { kind: 'หน้าเดียว', states: { น้ำเงิน: '#3b82f6' } },
    เพลท: { kind: 'สองหน้า', states: { เขียว: '#22c55e', ขาว: '#ffffff' } },
  },
  seats: {
    '0,0': [
      { item: 'ป้ายใหญ่', hand: 'สองมือ' },
      { item: 'พู่ซ้าย', hand: 'ซ้าย' },
      { item: 'พู่ขวา', hand: 'ขวา' },
      { item: 'เพลท', hand: 'ขวา' },
    ],
    '0,1': [{ item: 'เพลท', hand: 'ขวา' }],
    '0,2': [{ item: 'เพลท', hand: 'ขวา' }],
    '0,3': [{ item: 'เพลท', hand: 'ขวา' }],
  },
}

function makeIdFactory(prefix = 'id'): () => string {
  let seq = 0
  return () => `${prefix}-${++seq}`
}

describe('studioAdvancedOps (Phase 4B Pure Advanced NLE Operations)', () => {
  it('supports overlay track/clip CRUD and verifies temporary single-hand interruption + two-hand restoration via compileTimeline', () => {
    const id = makeIdFactory('ov')
    let doc = createInitialStudioDoc(8, id)
    const baseClipId = doc.main_clips[0]!.id
    doc = applyMoveToBaseClip(doc, baseClipId, ['0,0'], {
      action: 'ชูสองมือ',
      hand: 'สองมือ',
      item: 'ป้ายใหญ่',
      state: 'แดง',
      visible: true,
    })

    const addedTrack = addOverlayTrack(
      doc,
      { name: 'โซนพู่ซ้าย', default_target: { type: 'seats', zone_id: null, seats: ['0,0'] } },
      id,
    )
    expect(addedTrack.ok).toBe(true)
    if (!addedTrack.ok) return
    doc = addedTrack.doc
    const trackId = addedTrack.affectedId

    const addedClip = addOverlayClip(
      doc,
      trackId,
      {
        start_beat: 2,
        duration_beats: 3,
        label: 'ชูพู่ซ้าย',
        move: { action: 'ยกพู่', hand: 'ซ้าย', item: 'พู่ซ้าย', state: 'เหลือง', visible: true },
      },
      id,
    )
    expect(addedClip.ok).toBe(true)
    if (!addedClip.ok) return
    doc = addedClip.doc

    const compiled = compileTimeline(doc, {
      bpm: 120,
      meter: '4/4',
      layout: layout2x4,
      kit: sampleKit,
    })
    expect(compiled.has_errors).toBe(false)
    // Slice 0 [0,2): two-hand red; Slice 1 [2,5): left yellow; Slice 2 [5,8): restored two-hand red!
    expect(compiled.frames).toEqual([
      { '0,0': '#ef4444' },
      { '0,0': '#facc15' },
      { '0,0': '#ef4444' },
    ])
    expect(compiled.cues[2]!.moves['0,0']).toEqual([
      expect.objectContaining({
        hand: 'สองมือ',
        action: 'กลับท่าหลัก',
        item: 'ป้ายใหญ่',
        state: 'แดง',
      }),
    ])

    // Track update & delete
    const updatedTrack = updateOverlayTrack(doc, trackId, { muted: true, name: 'ปิดชั่วคราว' })
    expect(updatedTrack.ok).toBe(true)
    if (!updatedTrack.ok) return
    expect(updatedTrack.doc.overlay_tracks[0]!.muted).toBe(true)

    const deletedTrackDoc = deleteOverlayTrack(updatedTrack.doc, trackId)
    expect(deletedTrackDoc.overlay_tracks).toHaveLength(0)
  })

  it('splits retrigger=true overlay with is_continuation=true (no double-fire) and auto-reconciles broken continuations', () => {
    const id = makeIdFactory('cont')
    let doc = createInitialStudioDoc(8, id)
    const tr = addOverlayTrack(doc, { name: 'ตบมือ' }, id)
    if (!tr.ok) throw new Error(tr.reason)
    doc = tr.doc
    const trackId = tr.affectedId

    const cl = addOverlayClip(
      doc,
      trackId,
      {
        start_beat: 0,
        duration_beats: 6,
        target: { type: 'seats', zone_id: null, seats: ['0,0'] },
        move: {
          action: 'ยกซ้ำ',
          hand: 'ขวา',
          item: 'เพลท',
          state: 'เขียว',
          visible: true,
          retrigger: true,
        },
      },
      id,
    )
    if (!cl.ok) throw new Error(cl.reason)
    doc = cl.doc
    const firstClipId = cl.affectedId

    // Split at beat 3 -> second half gets is_continuation = true
    const splitRes = splitOverlayClipAtBeat(doc, trackId, firstClipId, 3, id)
    expect(splitRes.ok).toBe(true)
    if (!splitRes.ok) return
    const splitDoc = splitRes.doc
    const secondClipId = splitRes.affectedId

    const trackAfterSplit = splitDoc.overlay_tracks[0]!
    expect(trackAfterSplit.clips).toHaveLength(2)
    expect(trackAfterSplit.clips[0]!.duration_beats).toBe(3)
    expect(trackAfterSplit.clips[0]!.is_continuation).toBe(false)
    expect(trackAfterSplit.clips[1]!.start_beat).toBe(3)
    expect(trackAfterSplit.clips[1]!.duration_beats).toBe(3)
    expect(trackAfterSplit.clips[1]!.is_continuation).toBe(true)

    // Compiler does NOT double-fire at beat 3 despite retrigger=true
    const compiled = compileTimeline(splitDoc, {
      bpm: 120,
      meter: '4/4',
      layout: layout2x4,
      kit: sampleKit,
    })
    expect(compiled.has_errors).toBe(false)
    expect(compiled.cues[0]!.moves['0,0']).toHaveLength(1) // beat 0 emits
    expect(compiled.cues[1]!.moves).toEqual({}) // beat 3 continuation does NOT re-emit!

    // (a) Moving second clip creates gap -> is_continuation auto-cleared -> compiles without 422
    const movedDoc = moveOverlayClip(splitDoc, trackId, secondClipId, 4)
    expect(movedDoc.overlay_tracks[0]!.clips[1]!.is_continuation).toBe(false)
    expect(() =>
      compileTimeline(movedDoc, { bpm: 120, meter: '4/4', layout: layout2x4, kit: sampleKit }),
    ).not.toThrow()

    // (b) Trimming first clip shorter creates gap -> second clip is_continuation auto-cleared
    const trimmedDoc = trimOverlayClip(splitDoc, trackId, firstClipId, 2)
    expect(trimmedDoc.overlay_tracks[0]!.clips[1]!.is_continuation).toBe(false)

    // (c) Left-edge trimming second clip keeps endBeat=6 and clears is_continuation
    const leftTrimmed = trimOverlayClipLeft(splitDoc, trackId, secondClipId, 4)
    const leftClip = leftTrimmed.overlay_tracks[0]!.clips.find((c) => c.id === secondClipId)!
    expect(leftClip.start_beat).toBe(4)
    expect(leftClip.duration_beats).toBe(2)
    expect(leftClip.is_continuation).toBe(false)

    // (d) Editing move on second clip clears is_continuation and reports clearedContinuationIds
    const editedRes = updateOverlayClip(splitDoc, trackId, secondClipId, {
      move: { action: 'พลิก', hand: 'ขวา', item: 'เพลท', state: 'ขาว', visible: true, retrigger: true },
    })
    expect(editedRes.ok).toBe(true)
    if (!editedRes.ok) return
    expect(editedRes.clearedContinuationIds).toEqual([secondClipId])
    expect(editedRes.doc.overlay_tracks[0]!.clips[1]!.is_continuation).toBe(false)

    // (e) Deleting predecessor clears is_continuation -> compiles cleanly without 422
    const deletedPred = deleteOverlayClip(splitDoc, trackId, firstClipId)
    expect(deletedPred.overlay_tracks[0]!.clips[0]!.is_continuation).toBe(false)
    expect(() =>
      compileTimeline(deletedPred, { bpm: 120, meter: '4/4', layout: layout2x4, kit: sampleKit }),
    ).not.toThrow()

    // Direct reconcileTrackContinuations sanity on an invalid standalone continuation
    const invalidTrack = {
      ...splitDoc.overlay_tracks[0]!,
      clips: [splitDoc.overlay_tracks[0]!.clips[1]!],
    }
    const reconciled = reconcileTrackContinuations(invalidTrack)
    expect(reconciled.clearedIds).toEqual([secondClipId])
    expect(reconciled.track.clips[0]!.is_continuation).toBe(false)
  })

  it('blocks splitting Wave clips directly and bakes Waves into minimum non-overlapping tracks with exact compile equivalence and precedence preservation', () => {
    const id = makeIdFactory('wave')
    const reversedLayout: CompilerLayout = {
      rows: 1,
      cols: 6,
      row_direction: 'bottom_to_top',
      col_direction: 'right_to_left',
      blocked_seats: [],
    }
    const waveKit: CompilerEquipment = {
      items: {
        เพลท: { kind: 'สองหน้า', states: { เขียว: '#22c55e', ขาว: '#ffffff' } },
      },
      seats: {
        '0,0': [{ item: 'เพลท', hand: 'ขวา' }],
        '0,2': [{ item: 'เพลท', hand: 'ขวา' }],
        '0,4': [{ item: 'เพลท', hand: 'ขวา' }],
        '0,5': [{ item: 'เพลท', hand: 'ขวา' }],
      },
    }
    const zonesById: Record<number, ZoneCellInput[]> = {
      7: [
        { row: 0, col: 0 },
        { row: 0, col: 2 },
        { row: 0, col: 4 },
      ],
    }

    let doc = createInitialStudioDoc(8, id)
    // Add lower track (order 0), wave track (order 1), upper track (order 2)
    const lowTr = addOverlayTrack(doc, { name: 'แทร็กล่าง' }, id)
    if (!lowTr.ok) throw new Error(lowTr.reason)
    doc = lowTr.doc

    const midTr = addOverlayTrack(doc, { name: 'แทร็กเวฟ' }, id)
    if (!midTr.ok) throw new Error(midTr.reason)
    doc = midTr.doc
    const waveTrackId = midTr.affectedId

    const highTr = addOverlayTrack(doc, { name: 'แทร็กบน' }, id)
    if (!highTr.ok) throw new Error(highTr.reason)
    doc = highTr.doc

    // Add wave clip (center_out fixed_beats=2, step=1 -> 2 overlapping groups: [0,2) and [1,3))
    const waveAdded = addOverlayClip(
      doc,
      waveTrackId,
      {
        start_beat: 0,
        duration_beats: 6,
        label: 'เวฟกลางออกข้าง',
        target: { type: 'zone', zone_id: 7, seats: [] },
        move: { action: 'ยก', hand: 'ขวา', item: 'เพลท', state: 'เขียว', visible: true },
        wave: {
          direction: 'center_out',
          step_beats: 1,
          hold_mode: 'fixed_beats',
          hold_beats: 2,
        },
      },
      id,
    )
    if (!waveAdded.ok) throw new Error(waveAdded.reason)
    doc = waveAdded.doc
    const waveClipId = waveAdded.affectedId

    // Splitting a wave clip directly MUST be rejected without mutating doc
    const splitBlocked = splitOverlayClipAtBeat(doc, waveTrackId, waveClipId, 2, id)
    expect(splitBlocked).toEqual({
      ok: false,
      reason: expect.stringContaining('Bake Wave'),
    })

    const compiledBeforeBake = compileTimeline(doc, {
      bpm: 120,
      meter: '4/4',
      layout: reversedLayout,
      zones_by_id: zonesById,
      kit: waveKit,
    })

    // Bake Wave -> needs 2 non-overlapping tracks (lane 0 reuses waveTrack + 1 new sibling)
    const baked = bakeWaveOverlayClip(
      doc,
      waveTrackId,
      waveClipId,
      { layout: reversedLayout, zonesById },
      id,
    )
    expect(baked.ok).toBe(true)
    if (!baked.ok) return

    expect(baked.affectedTrackIds).toHaveLength(2)
    expect(baked.createdClipIds).toHaveLength(2)
    expect(baked.droppedEmptyGroups).toBe(0)
    expect(baked.doc.overlay_tracks).toHaveLength(4)

    // Precedence check: lower track (0) < baked lanes (1, 2) < upper track (3)
    const orderById = Object.fromEntries(baked.doc.overlay_tracks.map((t) => [t.id, t.order_index]))
    expect(orderById[lowTr.affectedId]).toBe(0)
    expect(orderById[baked.affectedTrackIds[0]!]).toBe(1)
    expect(orderById[baked.affectedTrackIds[1]!]).toBe(2)
    expect(orderById[highTr.affectedId]).toBe(3)

    // Compile equivalence: cues and frames before and after Bake Wave match 100%!
    const compiledAfterBake = compileTimeline(baked.doc, {
      bpm: 120,
      meter: '4/4',
      layout: reversedLayout,
      zones_by_id: zonesById,
      kit: waveKit,
    })
    expect(compiledAfterBake.has_errors).toBe(false)
    expect(compiledAfterBake.cues).toEqual(compiledBeforeBake.cues)
    expect(compiledAfterBake.frames).toEqual(compiledBeforeBake.frames)

    // Domino wave (until_clip_end) across 4 seats needs 4 tracks; reject BEFORE mutating when > 16
    let fullDoc = createInitialStudioDoc(8, id)
    for (let i = 0; i < MAX_OVERLAY_TRACKS - 2; i += 1) {
      const r = addOverlayTrack(fullDoc, { name: `T${i + 1}` }, id)
      if (!r.ok) throw new Error(r.reason)
      fullDoc = r.doc
    }
    const targetTrackId = fullDoc.overlay_tracks[0]!.id
    const domino = addOverlayClip(
      fullDoc,
      targetTrackId,
      {
        start_beat: 0,
        duration_beats: 8,
        target: { type: 'seats', zone_id: null, seats: ['0,0', '0,2', '0,4', '0,5'] },
        move: { action: 'ยก', hand: 'ขวา', item: 'เพลท', state: 'ขาว', visible: true },
        wave: {
          direction: 'left_to_right',
          step_beats: 1,
          hold_mode: 'until_clip_end',
          hold_beats: null,
        },
      },
      id,
    )
    if (!domino.ok) throw new Error(domino.reason)
    fullDoc = domino.doc
    // 14 tracks exist; domino needs +3 extra tracks = 17 > MAX_OVERLAY_TRACKS (16) -> REJECT!
    const overflowBake = bakeWaveOverlayClip(
      fullDoc,
      targetTrackId,
      domino.affectedId,
      { layout: reversedLayout },
      id,
    )
    expect(overflowBake).toEqual({
      ok: false,
      reason: expect.stringContaining('16'),
    })
    expect(fullDoc.overlay_tracks).toHaveLength(14)
  })

  it('detects cross-zone HAND_CONFLICT and updates preview winner when reordering track precedence', () => {
    const id = makeIdFactory('hc')
    let doc = createInitialStudioDoc(4, id)
    const tA = addOverlayTrack(doc, { name: 'แทร็กเขียว' }, id)
    const tB = tA.ok ? addOverlayTrack(tA.doc, { name: 'แทร็กขาว' }, id) : tA
    if (!tA.ok || !tB.ok) throw new Error('track add failed')
    doc = tB.doc

    const cA = addOverlayClip(
      doc,
      tA.affectedId,
      {
        start_beat: 0,
        duration_beats: 4,
        target: { type: 'seats', zone_id: null, seats: ['0,0'] },
        move: { action: 'ยก', hand: 'ขวา', item: 'เพลท', state: 'เขียว', visible: true },
      },
      id,
    )
    if (!cA.ok) throw new Error(cA.reason)
    const cB = addOverlayClip(
      cA.doc,
      tB.affectedId,
      {
        start_beat: 0,
        duration_beats: 4,
        target: { type: 'seats', zone_id: null, seats: ['0,0'] },
        move: { action: 'ยก', hand: 'ขวา', item: 'เพลท', state: 'ขาว', visible: true },
      },
      id,
    )
    if (!cB.ok) throw new Error(cB.reason)
    doc = cB.doc

    // Initially tB (order 1) > tA (order 0) -> white wins preview + HAND_CONFLICT error
    const before = compileTimeline(doc, { bpm: 120, meter: '4/4', layout: layout2x4, kit: sampleKit })
    expect(before.has_errors).toBe(true)
    expect(before.issues.some((i) => i.code === 'HAND_CONFLICT')).toBe(true)
    expect(before.frames[0]).toEqual({ '0,0': '#ffffff' })

    // Reorder tA above tB -> green wins preview!
    const reordered = reorderOverlayTrack(doc, tA.affectedId, 1)
    const after = compileTimeline(reordered, {
      bpm: 120,
      meter: '4/4',
      layout: layout2x4,
      kit: sampleKit,
    })
    expect(after.issues.some((i) => i.code === 'HAND_CONFLICT')).toBe(true)
    expect(after.frames[0]).toEqual({ '0,0': '#22c55e' })
  })

  it('applies exact Ripple Edit interval rules (TIMELINE-SPEC §5.6), Sync-Lock immunity, and continuation cleanup', () => {
    // Unit-check all 3 interval math cases
    expect(applyRippleToInterval(0, 4, 4, 8, -4)).toEqual({ start_beat: 0, duration_beats: 4 }) // before
    expect(applyRippleToInterval(8, 4, 4, 8, -4)).toEqual({ start_beat: 4, duration_beats: 4 }) // after
    expect(applyRippleToInterval(5, 2, 4, 8, -4)).toBeNull() // fully inside deleted [4,8) -> dropped
    expect(applyRippleToInterval(2, 4, 4, 8, -4)).toEqual({ start_beat: 2, duration_beats: 2 }) // overlaps left
    expect(applyRippleToInterval(6, 4, 4, 8, -4)).toEqual({ start_beat: 4, duration_beats: 2 }) // overlaps right
    expect(applyRippleToInterval(2, 10, 4, 8, -4)).toEqual({ start_beat: 2, duration_beats: 6 }) // spans entire
    expect(applyRippleToInterval(2, 8, 0, 4, 3)).toEqual({ start_beat: 2, duration_beats: 11 }) // expand straddling

    const id = makeIdFactory('rip')
    let doc = createInitialStudioDoc(4, id) // c1 [0,4)
    const c1Id = doc.main_clips[0]!.id
    const c2 = addBaseClip(doc, { duration_beats: 4, signal: 'คิว 2' }, id) // c2 [4,8)
    doc = c2.doc
    const c3 = addBaseClip(doc, { duration_beats: 4, signal: 'คิว 3' }, id) // c3 [8,12)
    doc = c3.doc

    // Add synced lyric after c1 (at beat 8) + synced section spanning [4,12)
    doc = addLyricBlock(doc, { start_beat: 8, duration_beats: 4, text: 'หลัง' }, id).doc
    const sec = addSectionMarker(doc, { label: 'กลาง', start_beat: 4, duration_beats: 8 }, id)
    if (!sec.ok) throw new Error(sec.reason)
    doc = sec.doc

    // Synced track (sync_locked=true) with split continuation [0,4) + [4,8)
    const trSync = addOverlayTrack(doc, { name: 'ซิงก์', sync_locked: true }, id)
    if (!trSync.ok) throw new Error(trSync.reason)
    doc = trSync.doc
    const ovMove = { action: 'ยก', hand: 'ขวา' as const, item: 'เพลท', state: 'เขียว', visible: true }
    const oc = addOverlayClip(
      doc,
      trSync.affectedId,
      {
        start_beat: 0,
        duration_beats: 8,
        target: { type: 'seats', zone_id: null, seats: ['0,0'] },
        move: ovMove,
      },
      id,
    )
    if (!oc.ok) throw new Error(oc.reason)
    const splitOc = splitOverlayClipAtBeat(oc.doc, trSync.affectedId, oc.affectedId, 4, id)
    if (!splitOc.ok) throw new Error(splitOc.reason)
    doc = splitOc.doc

    // Unlocked track (sync_locked=false) at beat 8 -> must NEVER move during Ripple
    const trFree = addOverlayTrack(doc, { name: 'อิสระ', sync_locked: false }, id)
    if (!trFree.ok) throw new Error(trFree.reason)
    doc = trFree.doc
    const freeClip = addOverlayClip(
      doc,
      trFree.affectedId,
      {
        start_beat: 8,
        duration_beats: 2,
        target: { type: 'seats', zone_id: null, seats: ['0,1'] },
        move: ovMove,
      },
      id,
    )
    if (!freeClip.ok) throw new Error(freeClip.reason)
    doc = freeClip.doc

    // 1. Ripple Delete c1 [0,4) -> deletes synced clip [0,4), shifts continuation [4,8) -> [0,4) AND clears is_continuation!
    const afterDelete = rippleDeleteBaseClip(doc, c1Id)
    expect(afterDelete.lyric_blocks[0]!.start_beat).toBe(4) // shifted 8 -> 4
    expect(afterDelete.sections[0]!.start_beat).toBe(0) // shifted 4 -> 0
    expect(afterDelete.overlay_tracks[0]!.clips).toHaveLength(1)
    expect(afterDelete.overlay_tracks[0]!.clips[0]!.start_beat).toBe(0)
    expect(afterDelete.overlay_tracks[0]!.clips[0]!.is_continuation).toBe(false) // auto-reconciled!
    expect(afterDelete.overlay_tracks[1]!.clips[0]!.start_beat).toBe(8) // unlocked track untouched!
    expect(() =>
      compileTimeline(afterDelete, { bpm: 120, meter: '4/4', layout: layout2x4, kit: sampleKit }),
    ).not.toThrow()

    // 2. Ripple Trim expand c2 from 4 -> 6 (+2) with lyric_sync_locked=false
    const unlockedLyricsDoc = setLyricSyncLocked(afterDelete, false)
    const afterExpand = rippleTrimBaseClip(unlockedLyricsDoc, c2.clipId, 6)
    expect(afterExpand.lyric_blocks[0]!.start_beat).toBe(4) // lyric_sync_locked=false -> stayed!
    expect(afterExpand.sections[0]!.duration_beats).toBe(10) // straddled [0,8) expanded by +2

    // 3. Ripple Insert after c2 (+4 beats) shifts blocks after pivot
    const afterInsert = rippleAddBaseClip(
      afterDelete,
      { insertAfterId: c2.clipId, duration_beats: 4, signal: 'แทรก' },
      id,
    )
    expect(afterInsert.doc.lyric_blocks[0]!.start_beat).toBe(8) // shifted 4 -> 8
  })

  it('performs Rolling Trim keeping total_beats invariant and leaving all other tracks untouched', () => {
    const id = makeIdFactory('roll')
    let doc = createInitialStudioDoc(8, id)
    const c1Id = doc.main_clips[0]!.id
    const c2 = addBaseClip(doc, { duration_beats: 8, signal: 'คิว 2' }, id)
    doc = c2.doc
    doc = addLyricBlock(doc, { start_beat: 8, duration_beats: 4, text: 'คงที่' }, id).doc
    const sec = addSectionMarker(doc, { label: 'Hook', start_beat: 8, duration_beats: 8 }, id)
    if (!sec.ok) throw new Error(sec.reason)
    doc = sec.doc

    // Shift boundary +3: left 8->11, right 8->5, total still 16
    const rolled = rollingTrimBaseClips(doc, c1Id, 3)
    expect(rolled.main_clips[0]!.duration_beats).toBe(11)
    expect(rolled.main_clips[1]!.duration_beats).toBe(5)
    expect(rolled.lyric_blocks[0]!.start_beat).toBe(8)
    expect(rolled.sections[0]!.start_beat).toBe(8)

    // Extreme shift +999 clamps right clip to 1 beat (total still 16!)
    const clamped = rollingTrimBaseClips(rolled, c1Id, 999)
    expect(clamped.main_clips[0]!.duration_beats).toBe(15)
    expect(clamped.main_clips[1]!.duration_beats).toBe(1)

    // Extreme shift -999 clamps left clip to 1 beat (total still 16!)
    const clampedLeft = rollingTrimBaseClips(clamped, c1Id, -999)
    expect(clampedLeft.main_clips[0]!.duration_beats).toBe(1)
    expect(clampedLeft.main_clips[1]!.duration_beats).toBe(15)
  })

  it('manages SongSectionMarkers up to 32 cap without slicing or altering compiled cues/frames', () => {
    const id = makeIdFactory('sec')
    let doc = createInitialStudioDoc(16, id)
    const baseCompiled = compileTimeline(doc, {
      bpm: 120,
      meter: '4/4',
      layout: layout2x4,
      kit: sampleKit,
    })

    for (let i = 0; i < MAX_SECTIONS; i += 1) {
      const res = addSectionMarker(
        doc,
        { label: `ท่อน ${i + 1}`, start_beat: i, duration_beats: 2, color_key: 'amber' },
        id,
      )
      expect(res.ok).toBe(true)
      if (!res.ok) return
      doc = res.doc
    }
    expect(doc.sections).toHaveLength(MAX_SECTIONS)
    // 33rd rejected
    expect(addSectionMarker(doc, { label: 'เกิน' }, id).ok).toBe(false)

    // Update, move, trim, delete
    const firstId = doc.sections[0]!.id
    doc = updateSectionMarker(doc, firstId, { label: 'Intro', color_key: 'blue' })
    doc = moveSectionMarker(doc, firstId, 2)
    doc = trimSectionMarker(doc, firstId, 6)
    expect(doc.sections[0]).toMatchObject({
      label: 'Intro',
      start_beat: 2,
      duration_beats: 6,
      color_key: 'blue',
    })

    // Sections NEVER create cut points or alter compiled output (TIMELINE-SPEC §5.1)
    const withSectionsCompiled = compileTimeline(doc, {
      bpm: 120,
      meter: '4/4',
      layout: layout2x4,
      kit: sampleKit,
    })
    expect(withSectionsCompiled).toEqual(baseCompiled)

    doc = deleteSectionMarker(doc, firstId)
    expect(doc.sections).toHaveLength(MAX_SECTIONS - 1)
  })

  it('snapshots SavedPattern filtered to active seats and applies Copy-on-Apply independently (replace & merge)', () => {
    const id = makeIdFactory('pat')
    let doc: TimelineSourceDoc = createInitialStudioDoc(4, id)
    const c1Id = doc.main_clips[0]!.id
    doc = applyMoveToBaseClip(doc, c1Id, ['0,0', '0,1'], {
      action: 'ยก',
      hand: 'ขวา',
      item: 'เพลท',
      state: 'เขียว',
      visible: true,
    })
    doc = paintTargetsOnBaseClip(doc, c1Id, ['0,0', '0,1'], '#22c55e')
    const c2 = addBaseClip(doc, { duration_beats: 4, signal: 'คิว 2' }, id)
    doc = applyMoveToBaseClip(c2.doc, c2.clipId, ['0,2'], {
      action: 'ยก',
      hand: 'ขวา',
      item: 'เพลท',
      state: 'ขาว',
      visible: true,
    })

    // Filter validSeats excluding 0,1 (simulating blocked seat)
    const validSeats = new Set(['0,0', '0,2', '0,3'])
    const created = createPatternFromBaseClip(
      doc,
      c1Id,
      { name: 'เปิดเขียว', category: 'ต้นเพลง', kit: sampleKit, validSeats },
      id,
      '2026-12-06T00:00:00Z',
    )
    expect(created.ok).toBe(true)
    if (!created.ok) return

    const pattern = created.pattern
    expect(Object.keys(pattern.moves)).toEqual(['0,0'])
    expect(Object.keys(pattern.targets)).toEqual(['0,0'])
    expect(pattern.moves['0,0']![0]!.retrigger).toBe(false)

    // Apply in 'merge' mode onto c2 -> preserves 0,2 while stamping 0,0
    const merged = applyPatternToBaseClip(doc, c2.clipId, pattern, { mode: 'merge', validSeats })
    expect(merged.ok).toBe(true)
    if (!merged.ok) return
    expect(Object.keys(merged.doc.main_clips[1]!.moves).sort()).toEqual(['0,0', '0,2'])

    // Apply in 'replace' mode onto c2 -> replaces with pattern snapshot only
    const replaced = applyPatternToBaseClip(doc, c2.clipId, pattern, { mode: 'replace', validSeats })
    expect(replaced.ok).toBe(true)
    if (!replaced.ok) return
    expect(Object.keys(replaced.doc.main_clips[1]!.moves)).toEqual(['0,0'])
    expect(replaced.doc.main_clips[1]!.targets).toEqual({ '0,0': '#22c55e' })

    // Copy-on-Apply independence: mutating pattern after apply MUST NOT affect clip!
    pattern.moves['0,0']![0]!.state = 'ขาว'
    pattern.targets['0,0'] = '#ffffff'
    expect(replaced.doc.main_clips[1]!.moves['0,0']![0]!.state).toBe('เขียว')
    expect(replaced.doc.main_clips[1]!.targets['0,0']).toBe('#22c55e')
  })
})
