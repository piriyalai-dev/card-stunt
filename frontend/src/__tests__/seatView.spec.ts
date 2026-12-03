import { describe, expect, it } from 'vitest'
import {
  buildColOptions,
  buildRowOptions,
  colorIndex,
  cueView,
  distinctColors,
  dominantColor,
  plateHasContent,
} from '@/lib/seatView'
import type { StandOut } from '@/types/domain'
import type { PublicColor, PublicPalette, PublicSeatStunt } from '@/types/public'

const colors: PublicColor[] = [
  { id: 11, code: '01', name_th: 'แดงสด', hex: '#B91C1C', text_color: '#FFFFFF' },
  { id: 12, code: '02', name_th: 'ขาว', hex: '#FFFFFF', text_color: '#1F2328' },
  { id: 13, code: '03', name_th: 'เหลือง', hex: '#EAB308', text_color: '#1F2328' },
]

const palettes: PublicPalette[] = [{ id: 1, name: 'หลัก', colors }]

const stunt = (overrides: Partial<PublicSeatStunt> = {}): PublicSeatStunt => ({
  id: 5,
  code: 'S1',
  title: 'เปิดตัว',
  notes: null,
  side: 'A',
  plate: [
    [11, 11],
    [12, 11],
  ],
  ...overrides,
})

describe('plate colors', () => {
  const map = colorIndex(palettes)

  it('colorIndex สร้าง map จาก id', () => {
    expect(map.get(11)?.name_th).toBe('แดงสด')
    expect(map.size).toBe(3)
  })

  it('dominantColor นับสีที่มากที่สุดและไม่นับช่องว่าง', () => {
    const d = dominantColor(stunt().plate, map)
    expect(d.colorId).toBe(11)
    expect(d.count).toBe(3)
    expect(d.total).toBe(4)
    expect(d.color?.code).toBe('01')
  })

  it('dominantColor ของเพลทว่างคือ null', () => {
    const d = dominantColor([[null, null], [null, null]], map)
    expect(d.color).toBeNull()
    expect(d.total).toBe(0)
  })

  it('distinctColors เรียงตามที่พบครั้งแรกและข้าม null', () => {
    expect(distinctColors(stunt().plate, map).map((c) => c.id)).toEqual([11, 12])
  })

  it('plateHasContent', () => {
    expect(plateHasContent(stunt().plate)).toBe(true)
    expect(plateHasContent(null)).toBe(false)
  })

  it('cueView พก plate + side + index', () => {
    const s = stunt({ plate: [[13, 13], [13, 13]] })
    const cue = cueView(s, map, 1)
    expect(cue.dominant.colorId).toBe(13)
    expect(cue.stunt.side).toBe('A')
    expect(cue.index).toBe(1)
  })
})

describe('seat dropdown options', () => {
  const stand: StandOut = {
    id: 1,
    event_id: 1,
    name: 'โซนกลาง',
    rows: 3,
    cols: 4,
    sub_rows: 5,
    sub_cols: 5,
    seat_aspect_ratio: 1,
    row_direction: 'bottom_to_top',
    col_direction: 'left_to_right',
    row_label_style: 'alpha',
    col_label_style: 'numeric',
    row_label_prefix: 'R',
    col_label_prefix: '',
    blocked_seats: [{ row: 1, col: 2 }],
    zones: [],
    grid_width: 20,
    grid_height: 15,
    created_at: '',
    updated_at: '',
  }

  it('buildRowOptions สร้างป้ายแถวตามสไตล์และ prefix', () => {
    expect(buildRowOptions(stand)).toEqual([
      { index: 0, label: 'RA' },
      { index: 1, label: 'RB' },
      { index: 2, label: 'RC' },
    ])
  })

  it('buildColOptions ระบุช่องปิดเฉพาะแถวที่ตรงกับ blocked_seats', () => {
    expect(buildColOptions(stand, 0).map((c) => c.isBlocked)).toEqual([false, false, false, false])
    expect(buildColOptions(stand, 1)).toEqual([
      { index: 0, label: '1', isBlocked: false },
      { index: 1, label: '2', isBlocked: false },
      { index: 2, label: '3', isBlocked: true },
      { index: 3, label: '4', isBlocked: false },
    ])
  })
})
