import { describe, expect, it } from 'vitest'
import { nextStuntCode } from '@/lib/stuntCode'

describe('nextStuntCode', () => {
  it('คืน CODE_01 เมื่อยังไม่มีฉาก', () => {
    expect(nextStuntCode([])).toBe('CODE_01')
  })

  it('นับเฉพาะ CODE_XX แล้วบวก 1 จากค่าสูงสุด', () => {
    expect(
      nextStuntCode([
        { code: 'TEST_01' },
        { code: 'CODE_01' },
        { code: 'JOKE_01' },
      ]),
    ).toBe('CODE_02')
  })

  it('ไม่ชนเมื่อมีช่องว่างระหว่างเลข (เช่น ลบ CODE_02 ออก)', () => {
    expect(
      nextStuntCode([
        { code: 'CODE_01' },
        { code: 'CODE_03' },
      ]),
    ).toBe('CODE_04')
  })

  it('รองรับเลขตั้งแต่ 100 ขึ้นไป (CODE_99 -> CODE_100)', () => {
    expect(nextStuntCode([{ code: 'CODE_99' }])).toBe('CODE_100')
  })

  it('ไม่นับรหัสที่มีคำต่อท้ายเช่น CODE_01-copy', () => {
    expect(
      nextStuntCode([
        { code: 'CODE_01' },
        { code: 'CODE_01-copy' },
      ]),
    ).toBe('CODE_02')
  })
})
