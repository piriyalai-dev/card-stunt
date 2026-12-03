// 🎭 ชนิดข้อมูลของระบบแสตน — ตรงกับ backend models/stand/*

export type StandLifecycle = 'preparation' | 'rehearsal' | 'lockdown' | 'showcase'
export type StandMemberRole = 'head' | 'designer' | 'staff' | 'student'

export interface StandProject {
  id: number
  slug: string
  name: string
  house_name: string | null
  color_hex: string | null
  academic_year: string | null
  lifecycle: StandLifecycle
  celebration_message: string | null
  watermark_enabled: boolean
  viewer_access_start: string | null
  viewer_access_end: string | null
  version: number
  created_at: string
  updated_at: string
  song_count: number
  frame_count: number
  my_role: StandMemberRole | null
}

export interface StandProjectCreate {
  name: string
  slug?: string | null
  house_name?: string | null
  color_hex?: string | null
  academic_year?: string | null
}

export interface StandProjectUpdate {
  name?: string
  house_name?: string | null
  color_hex?: string | null
  academic_year?: string | null
  celebration_message?: string | null
  watermark_enabled?: boolean
  viewer_access_start?: string | null
  viewer_access_end?: string | null
  lifecycle?: StandLifecycle
}

export interface StandMember {
  project_id: number
  user_id: number
  role: StandMemberRole
  username: string | null
  display_name: string | null
  assigned_by: number | null
  created_at: string
  updated_at: string
}

export interface StandLayout {
  id: number
  project_id: number
  name: string
  rows: number
  cols: number
  row_direction: 'bottom_to_top' | 'top_to_bottom'
  col_direction: 'left_to_right' | 'right_to_left'
  row_label_style: 'numeric' | 'alpha'
  col_label_style: 'numeric' | 'alpha'
  row_label_prefix: string
  col_label_prefix: string
  seat_aspect_ratio: number
  blocked_seats: Array<{ row: number; col: number }>
  order_index: number
  created_at: string
  updated_at: string
}

export interface StandZone {
  id: number
  layout_id: number
  name: string
  cells: Array<{ row: number; col: number }>
  color_hex: string | null
  order_index: number
  created_at: string
  updated_at: string
}

export interface StandProp {
  id: number
  project_id: number
  name: string
  short: string | null
  color_hex: string | null
  icon: string | null
  kind: string
  hold_type: 'single' | 'pair'
  is_default: boolean
  order_index: number
  created_at: string
  updated_at: string
}

export interface StandAction {
  id: number
  project_id: number
  name: string
  icon: string | null
  description: string | null
  order_index: number
  created_at: string
  updated_at: string
}
