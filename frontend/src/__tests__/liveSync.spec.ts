import { describe, expect, it } from 'vitest'
import {
  FINAL_ACK_DELAY_MS,
  computeCueAck,
  cueAckKey,
  nextReceivedSeq,
  shouldApplyLiveState,
  shouldSendFinalAck,
} from '@/lib/liveSync'

describe('shouldApplyLiveState', () => {
  it('snapshot is authoritative when seq >= last applied', () => {
    expect(shouldApplyLiveState('snapshot', 5, 5)).toBe(true)
    expect(shouldApplyLiveState('snapshot', 4, 5)).toBe(false)
  })

  it('live/sync must be strictly newer', () => {
    expect(shouldApplyLiveState('live', 5, 5)).toBe(false)
    expect(shouldApplyLiveState('live', 6, 5)).toBe(true)
    expect(shouldApplyLiveState('sync', 6, 5)).toBe(true)
  })

  it('legacy backend without live_seq keeps old behavior', () => {
    expect(shouldApplyLiveState('live', 0, 99)).toBe(true)
  })

  it('accepts a newer pilot run_revision when live_seq is equal', () => {
    expect(shouldApplyLiveState('live', 5, 5, 3, 2)).toBe(true)
    expect(shouldApplyLiveState('live', 5, 5, 2, 2)).toBe(false)
    expect(shouldApplyLiveState('live', 4, 5, 9, 2)).toBe(false)
  })

  it('accepts equal seq when the pilot dispatch context changed (run ended)', () => {
    expect(shouldApplyLiveState('live', 5, 5, 0, 2, true)).toBe(true)
    expect(shouldApplyLiveState('live', 5, 5, 0, 2, false)).toBe(false)
    expect(shouldApplyLiveState('live', 4, 5, 0, 2, true)).toBe(false)
  })
})

describe('nextReceivedSeq', () => {
  it('never decreases', () => {
    expect(nextReceivedSeq(5, 3)).toBe(5)
    expect(nextReceivedSeq(5, 7)).toBe(7)
    expect(nextReceivedSeq(5, undefined)).toBe(5)
  })
})

const base = {
  receivedSeq: 5,
  liveSeq: 5,
  liveStuntId: 7,
  liveActive: true,
  displayedStuntId: 7 as number | null,
  view: 'focus' as 'focus' | 'list',
  lastAppliedSeq: 5,
}

describe('computeCueAck', () => {
  it('marks synced when the displayed cue is the live cue', () => {
    expect(computeCueAck(base)).toEqual({
      received_seq: 5, applied_seq: 5, stunt_id: 7, applied: true,
    })
  })

  it('does not claim synced in list view or when displaying another cue', () => {
    expect(computeCueAck({ ...base, view: 'list' })).toEqual({
      received_seq: 5, applied_seq: 5, stunt_id: null, applied: false,
    })
    expect(computeCueAck({ ...base, displayedStuntId: 9 })).toEqual({
      received_seq: 5, applied_seq: 5, stunt_id: null, applied: false,
    })
  })

  it('keeps historical applied_seq while received_seq advanced', () => {
    expect(computeCueAck({
      ...base, receivedSeq: 6, liveSeq: 6, lastAppliedSeq: 5, displayedStuntId: 9,
    })).toEqual({
      received_seq: 6, applied_seq: 5, stunt_id: null, applied: false,
    })
  })

  it('same-seq reapplication after returning to the live cue', () => {
    const ack = computeCueAck({ ...base, lastAppliedSeq: 5 })
    expect(ack?.applied).toBe(true)
    expect(cueAckKey(ack!)).toBe('5:5:1:7')
  })

  it('returns null for legacy backend without live_seq', () => {
    expect(computeCueAck({ ...base, liveSeq: 0 })).toBeNull()
  })
})

describe('final ACK', () => {
  it('settles after 500ms and skips keys already acknowledged', () => {
    expect(FINAL_ACK_DELAY_MS).toBe(500)
    expect(shouldSendFinalAck('5:5:1:7', '')).toBe(true)
    expect(shouldSendFinalAck('5:5:1:7', '4:4:1:6')).toBe(true)
    expect(shouldSendFinalAck('5:5:1:7', '5:5:1:7')).toBe(false)
    expect(shouldSendFinalAck('', '')).toBe(false)
  })
})
