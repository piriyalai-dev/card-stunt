import type { ReadinessStand } from './presence'

export interface AttendanceRound {
  id: number
  started_at: string
  ended_at: string | null
}

export interface AttendanceRounds {
  active_round_id: number | null
  items: AttendanceRound[]
  next_before: number | null
  presence_enabled: boolean
}

export interface AttendanceMember {
  roster_id: number
  stand_id: number
  row_index: number
  col_index: number
  row_label: string | null
  seat_label: string | null
  student_name: string
  student_code: string | null
  first_seen_at: string | null
  last_seen_at: string | null
  round_network?: 'healthy' | 'degraded' | null
}

export interface AttendanceDetail extends AttendanceRound {
  presence_enabled: boolean
  stands: Omit<ReadinessStand, 'seats' | 'sub_rows' | 'sub_cols'>[]
  members: AttendanceMember[]
}

export interface AttendanceSample {
  id: number
  observed_at: string
  rtt_ms: number
  srtt_ms: number
  jitter_ms: number
  late: boolean
  visibility: 'visible' | 'hidden'
  cache_ok: boolean
}

export interface AttendanceNetworkHistory {
  items: AttendanceSample[]
  next_before: number | null
  sample_count: number
  late_count: number
  avg_rtt_ms: number | null
  max_rtt_ms: number | null
}
