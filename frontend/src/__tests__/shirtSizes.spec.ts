import { describe, expect, it } from 'vitest'
import {
  buildShirtSizeIndex,
  countFilledSizes,
  formatSizeLabel,
  matchesSeatedFilter,
  resolveShirtSize,
} from '@/lib/shirtSizes'
import {
  buildPositionExportCategories,
  DEFAULT_EXPORT_FIELD_IDS,
} from '@/constants/positionExportFields'
import type { PirivoiceRosterStudent } from '@/types/domain'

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

describe('shirt size helpers', () => {
  it('buildShirtSizeIndex indexes both user id and student code', () => {
    const index = buildShirtSizeIndex([
      {
        pirivoice_user_id: 1001, student_code: '1001', student_name: 'สมชาย',
        classroom: 'ม.4/1', size_id: 91,
      },
      {
        pirivoice_user_id: null, student_code: '2002', student_name: 'สมหญิง',
        classroom: 'ม.4/2', size_id: 92,
      },
    ])
    expect(index.byUser.get(1001)).toBe(91)
    expect(index.byCode.get('1001')).toBe(91)
    expect(index.byCode.get('2002')).toBe(92)
  })

  it('resolveShirtSize prefers user id then falls back to student_id', () => {
    const index = buildShirtSizeIndex([
      {
        pirivoice_user_id: 1001, student_code: '1001', student_name: 'สมชาย',
        classroom: 'ม.4/1', size_id: 91,
      },
      {
        pirivoice_user_id: null, student_code: '2002', student_name: 'สมหญิง',
        classroom: 'ม.4/2', size_id: 92,
      },
    ])
    expect(resolveShirtSize(student(), index)).toBe(91)
    // ไม่มี uid → fallback student_id
    expect(resolveShirtSize(student({ pirivoice_user_id: null }), index)).toBe(91)
    // uid ไม่ตรงแต่ student_id ตรง
    expect(resolveShirtSize(student({ pirivoice_user_id: 9999, student_id: '2002' }), index)).toBe(92)
    expect(resolveShirtSize(student({ pirivoice_user_id: 9999, student_id: 'nope' }), index)).toBeNull()
  })

  it('matchesSeatedFilter only hides students without a seat when enabled', () => {
    expect(matchesSeatedFilter(null, false)).toBe(true)
    expect(matchesSeatedFilter('A1', false)).toBe(true)
    expect(matchesSeatedFilter('A1', true)).toBe(true)
    expect(matchesSeatedFilter(null, true)).toBe(false)
  })

  it('countFilledSizes counts students with a resolved size', () => {
    const index = buildShirtSizeIndex([
      {
        pirivoice_user_id: 1001, student_code: '1001', student_name: 'สมชาย',
        classroom: 'ม.4/1', size_id: 91,
      },
    ])
    expect(countFilledSizes([
      student(),
      student({ pirivoice_user_id: 1002, student_id: '1002' }),
    ], index)).toBe(1)
  })

  it('formatSizeLabel includes the numeric size when present', () => {
    expect(formatSizeLabel({ label: 'M', size_value: '38' })).toBe('M (38)')
    expect(formatSizeLabel({ label: 'M', size_value: null })).toBe('M')
    expect(formatSizeLabel({ label: 'M', size_value: '' })).toBe('M')
  })

  it('export form exposes the shirt size field and selects it by default', () => {
    const categories = buildPositionExportCategories()
    const fields = categories.flatMap((category) => category.fields)
    expect(fields.some((field) => field.id === 'shirt_size')).toBe(true)
    expect(DEFAULT_EXPORT_FIELD_IDS).toContain('shirt_size')
  })
})
