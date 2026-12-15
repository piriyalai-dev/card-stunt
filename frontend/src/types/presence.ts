// 🎯 Types for the admin Student Readiness page (Phase 4)
// ตรงกับ backend `models/presence_schemas.py` (EventReadinessOut)

export type ReadinessSeatState = 'healthy' | 'degraded' | 'unreachable' | 'unknown'
export type ReadinessCueState = 'synced' | 'received_not_applied' | 'stale' | 'none'
export type SeatMapStatus = ReadinessSeatState | 'empty'

export interface ReadinessCue {
  state: ReadinessCueState
  received_seq: number
  applied_seq: number
  live_displayed: boolean
  ack_stunt_id: number | null
  ack_age_ms: number | null
}

export interface ReadinessNetwork {
  visibility: 'visible' | 'hidden' | null
  mode: 'focus' | 'list' | null
  cache_ok: boolean | null
  srtt_ms: number | null
  jitter_ms: number | null
}

export interface ReadinessSession {
  sid_short: string
  primary: boolean
  visibility: 'visible' | 'hidden' | null
  mode: 'focus' | 'list' | null
  cue_state: ReadinessCueState
  last_verified_ms: number | null
}

export interface ReadinessSeat {
  roster_id?: number
  row_index: number
  col_index: number
  row_label: string
  seat_label: string
  student_name: string
  student_code: string | null
  state: ReadinessSeatState
  reason: string | null
  ever_connected: boolean
  last_verified_ms: number | null
  last_http_ms: number | null
  next_state_at_ms: number | null
  probe_interval_ms?: number | null
  warn_after_ms?: number | null
  offline_after_ms?: number | null
  cue: ReadinessCue
  network: ReadinessNetwork
  sessions: ReadinessSession[]
}

export interface ReadinessStand {
  id: number
  name: string
  rows: number
  cols: number
  sub_rows: number
  sub_cols: number
  row_direction: 'bottom_to_top' | 'top_to_bottom'
  col_direction: 'left_to_right' | 'right_to_left'
  row_label_style: 'numeric' | 'alpha'
  col_label_style: 'numeric' | 'alpha'
  row_label_prefix: string
  col_label_prefix: string
  blocked_seats: Array<{ row: number; col: number }>
  seats: ReadinessSeat[]
}

export interface ReadinessCueSummary {
  synced: number
  received_not_applied: number
  stale: number
  none: number
}

export interface ReadinessSummary {
  seats_total: number
  blocked: number
  assigned: number
  empty: number
  unmapped: number
  healthy: number
  degraded: number
  unreachable: number
  unknown: number
  unassigned_identities: number
  cue: ReadinessCueSummary
}

export interface ReadinessLive {
  live_seq: number
  current_stunt_id: number | null
  current_index: number | null
  total: number | null
  is_active: boolean
  published_version: number
}

export interface EventReadiness {
  event_id: number
  slug: string
  generated_ms: number
  data_age_ms: number
  presence_enabled: boolean
  presence_available: boolean
  presence_mode?: 'normal' | 'congested'
  cue_ack_enabled: boolean
  live: ReadinessLive
  summary: ReadinessSummary
  stands: ReadinessStand[]
}
