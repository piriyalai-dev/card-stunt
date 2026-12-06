/**
 * Pure helpers สำหรับ Live Conductor, Student Review timing และ A4 Printing (Phase 5)
 * ยึดสูตรเวลาจาก TIMELINE-SPEC §1.2 (integer half-up boundary-difference) และ legacy fallback
 */

import { beatToMs } from '@/lib/stand/timelineCompiler'
import { StandApiError } from '@/services/stand/api'
import type {
  LiveState,
  PublishedReleaseSnapshot,
  TimingMode,
} from '@/services/stand/rehearsal'
import type { StandLayout } from '@/types/stand'

export const PRACTICE_SPEED_OPTIONS = [0.5, 0.75, 1.0, 1.15] as const
export type PracticeSpeed = (typeof PRACTICE_SPEED_OPTIONS)[number]

/** คำนวณบีตเริ่มต้นสะสมของแต่ละคิว (0-based) เพื่อใช้กับสูตร boundary-difference. */
export function computeCueStartBeats(cues: readonly { beats: number }[]): number[] {
  const starts: number[] = []
  let cursor = 0
  for (const cue of cues) {
    starts.push(cursor)
    const b = Number.isFinite(cue.beats) && cue.beats > 0 ? Math.trunc(cue.beats) : 1
    cursor += b
  }
  return starts
}

/**
 * คำนวณความยาวคิว (ms) ตาม timing_mode ของ release และความเร็วเล่น (playbackRate)
 * - integer_beat_v1: beatToMs(endBeat, bpm) - beatToMs(startBeat, bpm) แล้วหารด้วย playbackRate
 * - legacy: (60_000 * beats) / (bpm * playbackRate)
 */
export function computeCueDurationMs(
  cues: readonly { beats: number }[],
  cueIndex: number,
  bpm: number,
  timingMode: TimingMode = 'legacy',
  playbackRate = 1,
): number {
  if (cueIndex < 0 || cueIndex >= cues.length) return 0
  const safeBpm = Number.isFinite(bpm) && bpm > 0 ? Math.round(bpm) : 120
  const safeRate = Number.isFinite(playbackRate) && playbackRate > 0 ? playbackRate : 1
  const rawBeats = cues[cueIndex]!.beats
  const beats = Number.isFinite(rawBeats) && rawBeats > 0 ? Math.trunc(rawBeats) : 1

  if (timingMode === 'integer_beat_v1') {
    let startBeat = 0
    for (let i = 0; i < cueIndex; i += 1) {
      const prevBeats = cues[i]!.beats
      startBeat += Number.isFinite(prevBeats) && prevBeats > 0 ? Math.trunc(prevBeats) : 1
    }
    const baseMs = beatToMs(startBeat + beats, safeBpm) - beatToMs(startBeat, safeBpm)
    return Math.max(100, Math.round(baseMs / safeRate))
  }

  return Math.max(100, Math.round((60_000 * beats) / (safeBpm * safeRate)))
}

/**
 * แปลง PublishedReleaseSnapshot.layout_meta เป็น StandLayout สำหรับเรนเดอร์ RehearsalSeatGrid
 * โดยไม่เดา blocked_seats จาก live layout เมื่อ snapshot เป็น 030 (blocked_seats === null)
 */
export function buildSnapshotLayout(
  snapshot: PublishedReleaseSnapshot,
  fallbackLayout?: StandLayout | null,
): StandLayout {
  const meta = snapshot.layout_meta
  return {
    id: snapshot.layout_id,
    project_id: fallbackLayout?.project_id ?? 0,
    name: fallbackLayout?.name ?? `ผัง #${snapshot.layout_id}`,
    rows: meta.rows,
    cols: meta.cols,
    row_direction: meta.row_direction,
    col_direction: meta.col_direction,
    row_label_style: meta.row_label_style,
    col_label_style: meta.col_label_style,
    row_label_prefix: meta.row_label_prefix,
    col_label_prefix: meta.col_label_prefix,
    seat_aspect_ratio: fallbackLayout?.seat_aspect_ratio ?? 1,
    blocked_seats: Array.isArray(meta.blocked_seats)
      ? meta.blocked_seats.map((b) => ({ row: b.row, col: b.col }))
      : [],
    order_index: fallbackLayout?.order_index ?? 0,
    created_at: fallbackLayout?.created_at ?? '',
    updated_at: fallbackLayout?.updated_at ?? '',
  }
}

/** แปลงมิลลิวินาทีเป็นรูปแบบ MM:SS สำหรับใบคิวพี่กลองและหน้าคุมสด. */
export function formatMsMmSs(ms: number): string {
  const safeMs = Number.isFinite(ms) && ms > 0 ? ms : 0
  const totalSec = Math.floor(safeMs / 1000)
  const mins = Math.floor(totalSec / 60)
  const secs = totalSec % 60
  return `${String(mins).padStart(2, '0')}:${String(secs).padStart(2, '0')}`
}

/** ตรวจว่า userId ปัจจุบันคือผู้กำกับที่กำลังคุมซ้อมสดอยู่ (active และยังไม่ stale). */
export function isLiveController(
  live: LiveState | null | undefined,
  userId: number | null | undefined,
): boolean {
  return Boolean(
    live &&
      live.is_active &&
      !live.is_stale &&
      userId != null &&
      live.controller_id === userId,
  )
}

/** ดึง error code ระดับโดเมน (ERR-STAND-*) จากข้อผิดพลาดของ API. */
export function extractStandErrorCode(err: unknown): string | undefined {
  if (err instanceof StandApiError) return err.code
  if (err && typeof err === 'object' && 'code' in err) {
    const code = (err as { code?: unknown }).code
    if (typeof code === 'string' && code.length > 0) return code
  }
  return undefined
}
