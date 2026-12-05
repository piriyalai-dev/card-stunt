import { describe, expect, it } from 'vitest'
import type { StandLayout } from '@/types/stand'
import {
  buildLyricLineMap,
  describe as describeMove,
  extractIssueSeats,
  highlightLyricParts,
  parseRosterCsv,
  swatch,
} from '@/services/stand/rehearsal'
import { computeStandPermissions } from '@/composables/stand/useRehearsalWorkspace'

const mockLayout = {
  id: 1,
  project_id: 1,
  name: 'Main',
  rows: 10,
  cols: 15,
  row_direction: 'bottom_to_top',
  col_direction: 'left_to_right',
  row_label_style: 'numeric',
  col_label_style: 'alpha',
  row_label_prefix: '',
  col_label_prefix: '',
  seat_aspect_ratio: 1,
  blocked_seats: [],
  order_index: 0,
  created_at: '',
  updated_at: '',
} as StandLayout

describe('rehearsal helpers', () => {
  it('highlights matching signal words in lyric line', () => {
    const parts = highlightLyricParts('สวัสดีครับ พวกเราสีเขียว', 'สีเขียว#1')
    expect(parts).toEqual([
      { text: 'สวัสดีครับ พวกเรา', highlighted: false },
      { text: 'สีเขียว', highlighted: true },
    ])
  })

  it('extracts issue seat keys for a specific cue number', () => {
    const issues = [
      'คิว 1 ที่นั่ง 0,0 ต้องการ #00ff00',
      'คิว 1 ที่นั่ง 2,4 ตรวจ เพลท มือซ้าย',
      'คิว 2 ที่นั่ง 1,1 ต้องการ #ffffff',
    ]
    expect(Array.from(extractIssueSeats(issues, 1))).toEqual(['0,0', '2,4'])
    expect(Array.from(extractIssueSeats(issues, 2))).toEqual(['1,1'])
  })

  it('parses roster CSV with human seat labels', () => {
    const csv = 'code,name,nickname,seat\n67001,สมชาย ใจดี,ชาย,A1\n67002,สมหญิง รักเรียน,หญิง,B2\n'
    const rows = parseRosterCsv(csv, mockLayout)
    expect(rows).toEqual([
      { code: '67001', name: 'สมชาย ใจดี', nickname: 'ชาย', seat: '0,0' },
      { code: '67002', name: 'สมหญิง รักเรียน', nickname: 'หญิง', seat: '1,1' },
    ])
  })

  it('generates dual-color swatch and reverses for student perspective', () => {
    expect(swatch('#ff0000 / #00ff00', false)).toEqual({
      backgroundImage: 'linear-gradient(to right,#ff0000 50%,#00ff00 50%)',
    })
    expect(swatch('#ff0000 / #00ff00', true)).toEqual({
      backgroundImage: 'linear-gradient(to right,#00ff00 50%,#ff0000 50%)',
    })
  })

  it('describes hand moves clearly in Thai', () => {
    expect(
      describeMove({ action: 'พลิก', hand: 'ขวา', item: 'เพลท', state: 'หน้า' }),
    ).toBe('พลิก · มือขวา · เพลท · หน้า')
  })

  it('builds identity, permutation, insertion, and deletion lyric_line_map accurately', () => {
    // 1. Edit in-place (identity)
    expect(
      buildLyricLineMap(2, [
        { origLine: 1, text: 'A (edited)' },
        { origLine: 2, text: 'B' },
      ]),
    ).toEqual({
      lyrics: ['A (edited)', 'B'],
      lyricLineMap: { 1: 1, 2: 2 },
      removedOrigLines: [],
    })

    // 2. Reorder ["A", "B"] -> ["B", "A"]
    expect(
      buildLyricLineMap(2, [
        { origLine: 2, text: 'B' },
        { origLine: 1, text: 'A' },
      ]),
    ).toEqual({
      lyrics: ['B', 'A'],
      lyricLineMap: { 1: 2, 2: 1 },
      removedOrigLines: [],
    })

    // 3. Insert middle line + delete original line 2
    expect(
      buildLyricLineMap(3, [
        { origLine: 1, text: 'L1' },
        { origLine: null, text: 'NEW' },
        { origLine: 3, text: 'L3' },
      ]),
    ).toEqual({
      lyrics: ['L1', 'NEW', 'L3'],
      lyricLineMap: { 1: 1, 2: null, 3: 3 },
      removedOrigLines: [2],
    })
  })

  it.each([
    // preparation
    { role: 'head', isAdmin: false, lifecycle: 'preparation', edit: true, design: true, roster: true, live: true },
    { role: 'designer', isAdmin: false, lifecycle: 'preparation', edit: true, design: true, roster: true, live: true },
    { role: 'staff', isAdmin: false, lifecycle: 'preparation', edit: true, design: false, roster: false, live: true },
    { role: 'student', isAdmin: false, lifecycle: 'preparation', edit: false, design: false, roster: false, live: false },
    // rehearsal
    { role: 'head', isAdmin: false, lifecycle: 'rehearsal', edit: true, design: true, roster: true, live: true },
    { role: 'designer', isAdmin: false, lifecycle: 'rehearsal', edit: true, design: true, roster: true, live: true },
    { role: 'staff', isAdmin: false, lifecycle: 'rehearsal', edit: true, design: false, roster: false, live: true },
    { role: 'student', isAdmin: false, lifecycle: 'rehearsal', edit: false, design: false, roster: false, live: false },
    // lockdown
    { role: 'head', isAdmin: false, lifecycle: 'lockdown', edit: true, design: true, roster: true, live: true },
    { role: 'designer', isAdmin: false, lifecycle: 'lockdown', edit: true, design: true, roster: true, live: true },
    { role: 'staff', isAdmin: false, lifecycle: 'lockdown', edit: false, design: false, roster: false, live: true },
    { role: 'student', isAdmin: false, lifecycle: 'lockdown', edit: false, design: false, roster: false, live: false },
    // showcase
    { role: 'head', isAdmin: false, lifecycle: 'showcase', edit: true, design: true, roster: true, live: true },
    { role: 'designer', isAdmin: false, lifecycle: 'showcase', edit: false, design: false, roster: false, live: false },
    { role: 'staff', isAdmin: false, lifecycle: 'showcase', edit: false, design: false, roster: false, live: false },
    { role: 'student', isAdmin: true, lifecycle: 'showcase', edit: true, design: true, roster: true, live: true },
  ])(
    'computes Role × Lifecycle permissions for $role (admin=$isAdmin) in $lifecycle',
    ({ role, isAdmin, lifecycle, edit, design, roster, live }) => {
      const perms = computeStandPermissions({ isAdmin, role, lifecycle })
      expect(perms.canEditRehearsal).toBe(edit)
      expect(perms.canManageDesign).toBe(design)
      expect(perms.canManageRoster).toBe(roster)
      expect(perms.canRunLive).toBe(live)
    },
  )
})
