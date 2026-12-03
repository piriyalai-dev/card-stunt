import { describe, expect, it } from 'vitest'
import { naturalCompare, naturalSortBy } from '@/lib/format'

describe('naturalCompare / naturalSortBy', () => {
  it('เรียงห้องเรียนไทยแบบตัวเลขธรรมชาติ (ม.1/2 มาก่อน ม.1/10)', () => {
    const rooms = ['ม.1/10', 'ม.1/1', 'ม.1/11', 'ม.1/2', 'ม.1/3']
    expect([...rooms].sort(naturalCompare)).toEqual([
      'ม.1/1',
      'ม.1/2',
      'ม.1/3',
      'ม.1/10',
      'ม.1/11',
    ])
  })

  it('เรียงระดับชั้นและห้องข้ามระดับได้ถูกต้อง', () => {
    const rooms = ['ม.4/10', 'ม.1/2', 'ม.4/2', 'ม.1/12', 'ม.2/1']
    expect([...rooms].sort(naturalCompare)).toEqual([
      'ม.1/2',
      'ม.1/12',
      'ม.2/1',
      'ม.4/2',
      'ม.4/10',
    ])
  })

  it('เรียงหลักและรหัสฉากแบบไม่ mutate ต้นฉบับ', () => {
    const cols = [{ label: '10' }, { label: '2' }, { label: '1' }, { label: '33' }]
    const sorted = naturalSortBy(cols, (c) => c.label)
    expect(sorted.map((c) => c.label)).toEqual(['1', '2', '10', '33'])
    expect(cols.map((c) => c.label)).toEqual(['10', '2', '1', '33'])
  })

  it('รองรับค่า null และ undefined อย่างปลอดภัย', () => {
    expect(naturalCompare(null, 'ม.1/1')).toBeLessThan(0)
    expect(naturalCompare(undefined, null)).toBe(0)
  })
})
