import { describe, expect, it } from 'vitest'
import type { StandLayout } from '@/types/stand'
import {
  describe as describeMove,
  extractIssueSeats,
  highlightLyricParts,
  parseRosterCsv,
  swatch,
} from '@/services/stand/rehearsal'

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
})
