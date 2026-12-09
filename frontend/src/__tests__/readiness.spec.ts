import { describe, expect, it } from 'vitest'
import {
  canSeeReadiness,
  findSeat,
  formatAgeMs,
  isManualCue,
  standCueMap,
  standStatusMap,
} from '@/lib/readiness'
import { mergeReadiness } from '@/services/readiness'
import { reasonLabel } from '@/constants/readiness'
import type { EventReadiness, ReadinessSeat, ReadinessStand } from '@/types/presence'

function seat(overrides: Partial<ReadinessSeat> = {}): ReadinessSeat {
  return {
    row_index: 0,
    col_index: 0,
    row_label: 'A',
    seat_label: '1',
    student_name: 'นักเรียน',
    student_code: '10001',
    state: 'healthy',
    reason: null,
    ever_connected: true,
    last_verified_ms: 1000,
    last_http_ms: 1000,
    next_state_at_ms: null,
    cue: {
      state: 'synced',
      received_seq: 5,
      applied_seq: 5,
      live_displayed: true,
      ack_stunt_id: 7,
      ack_age_ms: 50,
    },
    network: {
      visibility: 'visible',
      mode: 'focus',
      cache_ok: true,
      srtt_ms: 100,
      jitter_ms: 10,
    },
    sessions: [
      {
        sid_short: 'abcd1234',
        primary: true,
        visibility: 'visible',
        mode: 'focus',
        cue_state: 'synced',
        last_verified_ms: 1000,
      },
    ],
    ...overrides,
  }
}

function stand(seats: ReadinessSeat[]): ReadinessStand {
  return {
    id: 1,
    name: 'โซนกลาง',
    rows: 2,
    cols: 2,
    sub_rows: 5,
    sub_cols: 5,
    row_direction: 'bottom_to_top',
    col_direction: 'left_to_right',
    row_label_style: 'alpha',
    col_label_style: 'numeric',
    row_label_prefix: '',
    col_label_prefix: '',
    blocked_seats: [{ row: 0, col: 1 }],
    seats,
  }
}

function readiness(): EventReadiness {
  return {
    event_id: 1,
    slug: 'sport69',
    generated_ms: 1000,
    data_age_ms: 20,
    presence_enabled: true,
    presence_available: true,
    cue_ack_enabled: true,
    live: {
      live_seq: 5,
      current_stunt_id: 7,
      current_index: 0,
      total: 2,
      is_active: true,
      published_version: 3,
    },
    summary: {
      seats_total: 3,
      blocked: 1,
      assigned: 1,
      empty: 2,
      unmapped: 0,
      healthy: 1,
      degraded: 0,
      unreachable: 0,
      unknown: 0,
      unassigned_identities: 0,
      cue: { synced: 1, received_not_applied: 0, stale: 0, none: 0 },
    },
    stands: [stand([seat()])],
  }
}

describe('readiness helpers', () => {
  it('map statuses/cues by logical row,col', () => {
    const s = stand([seat(), seat({ row_index: 1, col_index: 1, state: 'unreachable' })])
    expect(standStatusMap(s)).toEqual({ '0,0': 'healthy', '1,1': 'unreachable' })
    expect(standCueMap(s)).toEqual({ '0,0': 'synced', '1,1': 'synced' })
  })

  it('findSeat returns the matching seat or null', () => {
    const s = stand([seat()])
    expect(findSeat(s, 0, 0)?.student_name).toBe('นักเรียน')
    expect(findSeat(s, 1, 1)).toBeNull()
    expect(findSeat(null, 0, 0)).toBeNull()
  })

  it('แยก manual ออกจาก received_not_applied', () => {
    const manual = seat({
      cue: {
        state: 'received_not_applied',
        received_seq: 5,
        applied_seq: 5,
        live_displayed: false,
        ack_stunt_id: null,
        ack_age_ms: 10,
      },
    })
    expect(isManualCue(manual, 5)).toBe(true)
    expect(isManualCue(seat(), 5)).toBe(false)
  })

  it('nav permission OR', () => {
    expect(canSeeReadiness((p) => p === 'CONTROL_LIVE')).toBe(true)
    expect(canSeeReadiness((p) => p === 'VIEW_ROSTERS')).toBe(true)
    expect(canSeeReadiness(() => false)).toBe(false)
  })

  it('hidden wording ไม่กล่าวอ้างว่าล็อกแน่นอน', () => {
    expect(reasonLabel('hidden')).toContain('หน้าจอไม่แสดง')
    expect(reasonLabel('unknown_reason_xyz')).toBe('unknown_reason_xyz')
  })

  it('formatAgeMs', () => {
    expect(formatAgeMs(null)).toBe('—')
    expect(formatAgeMs(500)).toBe('เมื่อสักครู่')
    expect(formatAgeMs(5_000)).toBe('5 วิที่แล้ว')
    expect(formatAgeMs(65_000)).toBe('1 นาทีที่แล้ว')
  })
})

describe('mergeReadiness', () => {
  const now = 10_000

  it('304 คงข้อมูลเดิมและอัปเดตเวลาที่ poll สำเร็จ', () => {
    const data = readiness()
    const next = mergeReadiness(
      { data, receivedAt: 1_000 },
      { data: null, notModified: true, etag: '"old"' },
      now,
    )
    expect(next.data).toBe(data)
    expect(next.receivedAt).toBe(now)
  })

  it('200 แทนข้อมูลใหม่', () => {
    const fresh = readiness()
    fresh.summary.healthy = 2
    const next = mergeReadiness(
      { data: readiness(), receivedAt: 1_000 },
      { data: fresh, notModified: false, etag: '"new"' },
      now,
    )
    expect(next.data).toBe(fresh)
    expect(next.data?.summary.healthy).toBe(2)
    expect(next.receivedAt).toBe(now)
  })
})
