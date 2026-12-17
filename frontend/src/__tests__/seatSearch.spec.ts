import { describe, expect, it } from 'vitest'
import { resolveSeatCoordinate, searchStandSeats } from '@/lib/seatSearch'
import type { RosterOut, StandOut } from '@/types/domain'

function makeStand(overrides: Partial<StandOut> = {}): StandOut {
  return {
    id: 11,
    event_id: 1,
    name: 'โซนกลาง',
    rows: 9,
    cols: 33,
    sub_rows: 5,
    sub_cols: 5,
    seat_aspect_ratio: 1,
    row_direction: 'bottom_to_top',
    col_direction: 'left_to_right',
    row_label_style: 'alpha',
    col_label_style: 'numeric',
    row_label_prefix: '',
    col_label_prefix: '',
    blocked_seats: [{ row: 0, col: 2 }],
    zones: [],
    grid_width: 165,
    grid_height: 45,
    created_at: '2026-01-01T00:00:00Z',
    updated_at: '2026-01-01T00:00:00Z',
    ...overrides,
  }
}

function makeRoster(overrides: Partial<RosterOut> = {}): RosterOut {
  return {
    id: 1,
    event_id: 1,
    stand_id: 11,
    row_index: 4,
    col_index: 16,
    row_label: 'E',
    seat_label: '17',
    student_code: '69001',
    student_name: 'สมชาย ทดสอบ',
    pirivoice_user_id: 1001,
    classroom: 'ม.5/1',
    note: null,
    created_at: '2026-01-01T00:00:00Z',
    updated_at: '2026-01-01T00:00:00Z',
    ...overrides,
  }
}

describe('resolveSeatCoordinate', () => {
  it('แปลงพิกัดตรงตัวเช่น E17 และ A1 เป็น 0-based index ได้ถูกต้อง', () => {
    const stand = makeStand()
    expect(resolveSeatCoordinate('E17', stand)).toEqual({
      rowIndex: 4,
      colIndex: 16,
      rowLabel: 'E',
      colLabel: '17',
      code: 'E17',
    })
    expect(resolveSeatCoordinate('a1', stand)).toEqual({
      rowIndex: 0,
      colIndex: 0,
      rowLabel: 'A',
      colLabel: '1',
      code: 'A1',
    })
  })

  it('แปลงเลขนำหน้าศูนย์ A01 -> A1 เฉพาะ alpha × numeric ที่ไม่มี prefix เท่านั้น', () => {
    const plain = makeStand()
    expect(resolveSeatCoordinate('A01', plain)).toMatchObject({
      rowIndex: 0,
      colIndex: 0,
      code: 'A1',
    })
    expect(resolveSeatCoordinate('E09', plain)).toMatchObject({
      rowIndex: 4,
      colIndex: 8,
      code: 'E9',
    })

    // มี prefix ต้องไม่ตัด 0 นำหน้าเอง (เช่น S01 กับ 01 ต่างความหมายได้)
    const withPrefix = makeStand({ col_label_prefix: 'S' })
    expect(resolveSeatCoordinate('AS01', withPrefix)).toBeNull()

    // ถ้าไม่ใช่อัตรา alpha × numeric (เช่น numeric × numeric) ต้องไม่เดาตัด 0
    const numericRows = makeStand({ row_label_style: 'numeric', col_label_style: 'numeric' })
    expect(resolveSeatCoordinate('A01', numericRows)).toBeNull()
  })
})

describe('searchStandSeats', () => {
  it('เจอทั้งที่นั่งที่มีคนนั่ง ที่นั่งว่าง และช่องปิด', () => {
    const stand = makeStand()
    const rosters = [makeRoster()]

    // พิกัดว่าง A02 -> A2
    const vacant = searchStandSeats('A02', [stand], rosters)
    expect(vacant[0]).toMatchObject({
      seatCode: 'A2',
      rowIndex: 0,
      colIndex: 1,
      isBlocked: false,
      roster: null,
    })

    // ช่องปิด A3 (blocked row 0, col 2)
    const blocked = searchStandSeats('A3', [stand], rosters)
    expect(blocked[0]).toMatchObject({
      seatCode: 'A3',
      rowIndex: 0,
      colIndex: 2,
      isBlocked: true,
    })

    // ชื่อนักเรียนและพิกัดที่มีคนนั่ง E17
    const byName = searchStandSeats('สมชาย', [stand], rosters)
    expect(byName).toHaveLength(1)
    expect(byName[0]?.seatCode).toBe('E17')
    expect(byName[0]?.roster?.student_code).toBe('69001')
  })

  it('ไม่ตัดศูนย์นำหน้าในขั้นค้นหา roster บนแสตนที่มี prefix หรือไม่ใช่ alpha × numeric', () => {
    // A01 ต้องไม่ถูกตัดเป็น A1 แล้วไปแมตช์ PA1 บนแสตนที่มี prefix แถว
    const prefixed = makeStand({ id: 12, row_label_prefix: 'P' })
    const prefixedRoster = makeRoster({ id: 2, stand_id: 12, row_index: 0, col_index: 0, row_label: 'PA', seat_label: '1' })
    const prefixedHits = searchStandSeats('A01', [prefixed], [prefixedRoster])
    expect(prefixedHits.some((h) => h.seatCode.includes('A1'))).toBe(false)

    // numeric × numeric ต้องไม่เดาตัด 0 (A01 ไม่ใช่พิกัด)
    const numericRows = makeStand({ id: 13, row_label_style: 'numeric', col_label_style: 'numeric' })
    const numericRoster = makeRoster({ id: 3, stand_id: 13, row_index: 0, col_index: 0, row_label: 'A', seat_label: '1' })
    const numericHits = searchStandSeats('A01', [numericRows], [numericRoster])
    expect(numericHits).toHaveLength(0)

    // แสตนปกติยังตัด 0 ได้ในขั้น roster (A01 → A1) และต้องได้พิกัดเดียว ไม่รวม A10..A19
    const plain = makeStand({ id: 14 })
    const plainRoster = makeRoster({ id: 4, stand_id: 14, row_index: 0, col_index: 0, row_label: 'A', seat_label: '1' })
    const plainRosterA10 = makeRoster({ id: 5, stand_id: 14, row_index: 0, col_index: 9, row_label: 'A', seat_label: '10' })
    const plainHits = searchStandSeats('A01', [plain], [plainRoster, plainRosterA10])
    expect(plainHits).toHaveLength(1)
    expect(plainHits[0]).toMatchObject({ seatCode: 'A1', roster: { id: 4 } })
    // partial search ปกติ (A1) ยังคืนหลายผลได้ตามเดิม
    const partialHits = searchStandSeats('A1', [plain], [plainRoster, plainRosterA10])
    expect(partialHits.length).toBeGreaterThan(1)
  })
})
