import { describe, expect, it } from 'vitest'
import {
  buildAssignmentIndex,
  buildSeatedIndex,
  fieldLabel,
  positionNames,
  positionsForStudent,
  resolveSeat,
  togglePosition,
} from '@/lib/positions'
import type { PirivoiceRosterStudent, PositionOut } from '@/types/domain'

function student(overrides: Partial<PirivoiceRosterStudent> = {}): PirivoiceRosterStudent {
  return {
    pirivoice_user_id: 1001,
    has_account: true,
    student_id: '1001',
    student_no: 1,
    prefix: null,
    first_name: null,
    last_name: null,
    full_name: 'สมชาย ใจดี',
    nickname: null,
    room_code: 'ม.4/1',
    level: 'ม.4',
    class_role: 'student',
    ...overrides,
  }
}

const positions: PositionOut[] = [
  {
    id: 1, name: 'ขึ้นนั่ง', system_key: 'seated', is_system: true, color: null,
    sort_order: 0, note: null, created_at: '', updated_at: '',
  },
  {
    id: 2, name: 'สำรอง', system_key: 'reserve', is_system: true, color: null,
    sort_order: 1, note: null, created_at: '', updated_at: '',
  },
  {
    id: 3, name: 'ฝ่ายดนตรี', system_key: null, is_system: false, color: null,
    sort_order: 2, note: null, created_at: '', updated_at: '',
  },
]

describe('positions helpers', () => {
  it('buildAssignmentIndex groups multiple positions per user', () => {
    const index = buildAssignmentIndex([
      { pirivoice_user_id: 1001, position_id: 2 },
      { pirivoice_user_id: 1001, position_id: 3 },
      { pirivoice_user_id: 1002, position_id: 3 },
    ])
    expect([...positionsForStudent(index, 1001)].sort()).toEqual([2, 3])
    expect([...positionsForStudent(index, 1002)]).toEqual([3])
    expect([...positionsForStudent(index, 9999)]).toEqual([])
    expect([...positionsForStudent(index, null)]).toEqual([])
  })

  it('buildSeatedIndex + resolveSeat prefer user id then fall back to student_code', () => {
    const index = buildSeatedIndex([
      { pirivoice_user_id: 1001, student_code: '1001', seat_label: 'A1', classroom: 'ม.4/1' },
      { pirivoice_user_id: null, student_code: '2002', seat_label: 'B2', classroom: 'ม.4/2' },
    ])
    expect(resolveSeat(student(), index)).toBe('A1')
    // user id ไม่มีในระบบ → fallback student_code
    expect(resolveSeat(student({ pirivoice_user_id: null }), index)).toBe('A1')
    expect(resolveSeat(student({ pirivoice_user_id: 9999, student_id: '2002' }), index)).toBe('B2')
    expect(resolveSeat(student({ pirivoice_user_id: 9999, student_id: 'nope' }), index)).toBeNull()
  })

  it('togglePosition adds/removes and returns sorted unique ids', () => {
    expect(togglePosition([3], 2, true)).toEqual([2, 3])
    expect(togglePosition([2, 3], 3, false)).toEqual([2])
    expect(togglePosition([3, 2, 3], 2, true)).toEqual([2, 3])
  })

  it('positionNames maps ids to names in the positions order', () => {
    expect(positionNames([3, 2], positions)).toEqual(['สำรอง', 'ฝ่ายดนตรี'])
    expect(positionNames([999], positions)).toEqual([])
  })

  it('fieldLabel resolves field ids from export categories', () => {
    const categories = [
      { fields: [{ id: 'full_name', label: 'ชื่อ-นามสกุล' }] },
      { fields: [{ id: 'positions_summary', label: 'ตำแหน่ง/ฝ่าย' }] },
    ]
    expect(fieldLabel('full_name', categories)).toBe('ชื่อ-นามสกุล')
    expect(fieldLabel('positions_summary', categories)).toBe('ตำแหน่ง/ฝ่าย')
    expect(fieldLabel('unknown', categories)).toBe('unknown')
  })
})
