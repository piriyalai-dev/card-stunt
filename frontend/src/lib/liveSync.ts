/**
 * 🔁 Live-state reconciliation helpers (pure — ทดสอบง่าย)
 *
 * - snapshot เป็น authoritative: ใช้ได้เมื่อ seq >= lastApplied
 * - live/sync/probe: ใช้เฉพาะ seq ใหม่กว่า (กันคำสั่งเก่า/ซ้ำ override)
 * - backend เก่าที่ไม่มี live_seq: seq=0 → ใช้พฤติกรรมเดิม (apply ทุกครั้ง)
 * - ACK แยก "เคยแสดง" (applied_seq) จาก "ตอนนี้กำลังแสดงฉากสด" (applied)
 */
import type { LiveStateKind } from '@/services/publicApi'

export function shouldApplyLiveState(
  kind: LiveStateKind,
  seq: number,
  lastAppliedSeq: number,
  runRevision = 0,
  lastRunRevision = 0,
  contextChanged = false,
): boolean {
  if (!Number.isFinite(seq) || seq <= 0) return true
  if (kind === 'snapshot') return seq >= lastAppliedSeq
  if (seq > lastAppliedSeq) return true
  if (seq < lastAppliedSeq) return false
  // Same live_seq but the pilot dispatch was cleared/replaced (e.g. run ended or restarted).
  if (contextChanged) return true
  // Same live_seq but a newer pilot dispatch revision (e.g. restart the same cue).
  return Number.isFinite(runRevision) && runRevision > 0 && runRevision > lastRunRevision
}

export function nextReceivedSeq(current: number, seq: number | undefined): number {
  const value = Number(seq ?? 0)
  return Number.isFinite(value) ? Math.max(current, value) : current
}

export interface CueAckInput {
  receivedSeq: number
  liveSeq: number
  liveStuntId: number | null
  liveActive: boolean
  displayedStuntId: number | null
  view: 'list' | 'focus'
  lastAppliedSeq: number
}

export interface CueAckState {
  received_seq: number
  applied_seq: number
  stunt_id: number | null
  applied: boolean
}

/** สร้าง ACK จาก "ฉากที่กำลังแสดงอยู่จริง" — ไม่ใช่แค่ seq ที่เคย apply */
export function computeCueAck(input: CueAckInput): CueAckState | null {
  if (!Number.isFinite(input.liveSeq) || input.liveSeq <= 0) return null
  const displayed =
    input.view === 'focus' &&
    input.liveActive &&
    input.liveStuntId !== null &&
    input.displayedStuntId === input.liveStuntId
  return {
    received_seq: Math.max(0, input.receivedSeq),
    applied_seq: displayed ? input.liveSeq : Math.max(0, input.lastAppliedSeq),
    stunt_id: displayed ? input.liveStuntId : null,
    applied: displayed,
  }
}

export function cueAckKey(ack: CueAckState): string {
  return `${ack.received_seq}:${ack.applied_seq}:${ack.applied ? 1 : 0}:${ack.stunt_id ?? 0}`
}

/** Final ACK หลังฉากนิ่ง — แยกจาก coalescer `ack_min_interval_ms` */
export const FINAL_ACK_DELAY_MS = 500

export function shouldSendFinalAck(key: string, lastAckKey: string): boolean {
  return Boolean(key) && key !== lastAckKey
}
