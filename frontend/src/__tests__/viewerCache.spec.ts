import { describe, expect, it } from 'vitest'
import { seatCacheComplete } from '@/services/publicCache'
import type { PublicSeat } from '@/types/public'

function makeSeat(overrides: Partial<PublicSeat> = {}): PublicSeat {
  return {
    slug: 'sport69',
    name: 'กีฬาสี 69',
    event_date: null,
    published_version: 3,
    stand_id: 1,
    row_index: 0,
    col_index: 0,
    row_label: 'A',
    seat_label: '1',
    student: null,
    palettes: [
      {
        id: 1,
        name: 'ชุดสี 1',
        colors: [
          { id: 10, code: '01', name_th: 'แดงสด', hex: '#B91C1C', text_color: '#FFFFFF' },
        ],
      },
    ],
    stunts: [
      { id: 101, code: 'S1', title: 'ฉาก 1', notes: null, side: 'A', plate: [[10]] },
    ],
    ...overrides,
  }
}

const manifest = { published_version: 3, stunt_count: 1 }

describe('seatCacheComplete', () => {
  it('ยอมรับ cache ที่ครบและ version ตรง', () => {
    expect(seatCacheComplete(makeSeat(), manifest)).toBe(true)
  })

  it('ไม่ครบเมื่อไม่มี seat หรือ manifest', () => {
    expect(seatCacheComplete(null, manifest)).toBe(false)
    expect(seatCacheComplete(makeSeat(), null)).toBe(false)
  })

  it('ไม่ครบเมื่อ published_version ไม่ตรง', () => {
    expect(seatCacheComplete(makeSeat(), { ...manifest, published_version: 2 })).toBe(false)
  })

  it('ไม่ครบเมื่อจำนวนฉากไม่ตรง manifest', () => {
    expect(seatCacheComplete(makeSeat(), { ...manifest, stunt_count: 2 })).toBe(false)
  })

  it('ไม่ครบเมื่อ plate หาย (undefined) แต่ยอมรับ null = ฉากว่างโดยเจตนา', () => {
    const missing = makeSeat({
      stunts: [
        {
          id: 101,
          code: 'S1',
          title: 'ฉาก 1',
          notes: null,
          side: 'A',
          plate: undefined as unknown as null,
        },
      ],
    })
    expect(seatCacheComplete(missing, manifest)).toBe(false)

    const empty = makeSeat({
      stunts: [{ id: 101, code: 'S1', title: 'ฉาก 1', notes: null, side: 'A', plate: null }],
    })
    expect(seatCacheComplete(empty, manifest)).toBe(true)
  })

  it('ไม่ครบเมื่อ plate อ้างสีที่ไม่มีในชุดสี', () => {
    const badColor = makeSeat({
      stunts: [{ id: 101, code: 'S1', title: 'ฉาก 1', notes: null, side: 'A', plate: [[99]] }],
    })
    expect(seatCacheComplete(badColor, manifest)).toBe(false)
  })

  it('ไม่ครบเมื่อไม่มีฉากเลย', () => {
    expect(
      seatCacheComplete(makeSeat({ stunts: [] }), { published_version: 3, stunt_count: 0 }),
    ).toBe(false)
  })
})
