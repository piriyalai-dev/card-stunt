/**
 * User-Scoped Crash-Recovery Draft Cache สำหรับ Stand Studio MVP (Phase 3B, ADR-017/018/019).
 *
 * - ใช้ prefix `stand:studio:draft:` เดียวกับ `reviewCache.ts` เพื่อให้ `stores/auth.ts`
 *   ล้างร่างทั้งหมดทันทีตอน `logout()` หรือสลับบัญชีผู้ใช้ (`purgeAllStandClientCaches`)
 * - บันทึกเฉพาะใน localStorage (ไม่ทับ DB อัตโนมัติ) พร้อม `{baseSongVersion, baseEquipmentVersion, baseZonesVersion}`
 *   และ Hard TTL 12 ชั่วโมง
 */

import type { TimelineSourceDoc } from '@/lib/stand/timelineCompiler'
import { REVIEW_CACHE_TTL_MS, STUDIO_DRAFT_PREFIX } from '@/services/stand/reviewCache'

export interface StudioRecoveryDraft {
  savedAt: number
  expiresAt: number
  userId: number
  projectId: number
  layoutId: number
  songId: number
  baseSongVersion: number
  baseEquipmentVersion: number
  baseZonesVersion: number
  title: string
  bpm: number
  meter: string
  countInBeats: number
  lyrics: string[]
  timeline: TimelineSourceDoc
}

export type StudioRecoveryDraftInput = Omit<StudioRecoveryDraft, 'savedAt' | 'expiresAt'>

export type StudioDraftStatus =
  | 'recoverable'
  | 'recoverable_with_drift'
  | 'stale_song_version'
  | 'mismatch_layout'

function getStorage(storage?: Storage | null): Storage | null {
  if (storage !== undefined) return storage
  return typeof localStorage !== 'undefined' ? localStorage : null
}

/** คีย์มาตรฐานตาม ADR-017 & UI-SPEC §11: `stand:studio:draft:v1:u{userId}:s{songId}` */
export function studioDraftKey(userId: number, songId: number): string {
  return `${STUDIO_DRAFT_PREFIX}v1:u${userId}:s${songId}`
}

export function writeStudioDraft(
  draft: StudioRecoveryDraftInput,
  now: number = Date.now(),
  storage?: Storage | null,
): StudioRecoveryDraft {
  const entry: StudioRecoveryDraft = {
    ...draft,
    savedAt: now,
    expiresAt: now + REVIEW_CACHE_TTL_MS,
  }
  const store = getStorage(storage)
  if (!store) return entry
  try {
    store.setItem(studioDraftKey(draft.userId, draft.songId), JSON.stringify(entry))
  } catch {
    // ignore storage quota errors
  }
  return entry
}

function isValidDraftShape(raw: unknown): raw is StudioRecoveryDraft {
  if (!raw || typeof raw !== 'object') return false
  const obj = raw as Partial<StudioRecoveryDraft>
  return (
    typeof obj.savedAt === 'number' &&
    typeof obj.expiresAt === 'number' &&
    typeof obj.userId === 'number' &&
    typeof obj.projectId === 'number' &&
    typeof obj.layoutId === 'number' &&
    typeof obj.songId === 'number' &&
    typeof obj.baseSongVersion === 'number' &&
    typeof obj.baseEquipmentVersion === 'number' &&
    typeof obj.baseZonesVersion === 'number' &&
    typeof obj.title === 'string' &&
    typeof obj.bpm === 'number' &&
    typeof obj.meter === 'string' &&
    typeof obj.countInBeats === 'number' &&
    Array.isArray(obj.lyrics) &&
    Boolean(obj.timeline) &&
    typeof obj.timeline === 'object' &&
    obj.timeline?.schema_version === 1 &&
    Array.isArray(obj.timeline?.main_clips)
  )
}

export function readStudioDraft(
  userId: number,
  songId: number,
  now: number = Date.now(),
  storage?: Storage | null,
): StudioRecoveryDraft | null {
  const store = getStorage(storage)
  if (!store) return null
  const key = studioDraftKey(userId, songId)
  try {
    const raw = store.getItem(key)
    if (!raw) return null
    const parsed: unknown = JSON.parse(raw)
    if (
      !isValidDraftShape(parsed) ||
      parsed.userId !== userId ||
      parsed.songId !== songId ||
      now >= parsed.expiresAt
    ) {
      store.removeItem(key)
      return null
    }
    return parsed
  } catch {
    store.removeItem(key)
    return null
  }
}

export function clearStudioDraft(
  userId: number,
  songId: number,
  storage?: Storage | null,
): void {
  const store = getStorage(storage)
  if (!store) return
  store.removeItem(studioDraftKey(userId, songId))
}

/**
 * จำแนกสถานะฉบับร่างกู้คืนเทียบกับเวอร์ชันปัจจุบันบนเซิร์ฟเวอร์ (Finding #8, UI-SPEC §11)
 */
export function classifyStudioDraft(
  draft: StudioRecoveryDraft,
  server: {
    layoutId: number
    version: number
    equipmentVersion: number
    zonesVersion: number
  },
): StudioDraftStatus {
  if (draft.layoutId !== server.layoutId) return 'mismatch_layout'
  if (draft.baseSongVersion !== server.version) return 'stale_song_version'
  if (
    draft.baseEquipmentVersion !== server.equipmentVersion ||
    draft.baseZonesVersion !== server.zonesVersion
  ) {
    return 'recoverable_with_drift'
  }
  return 'recoverable'
}
