import { describe, expect, it } from 'vitest'
import { judgeToStudentHands, mirrorPlate, seatStudentView } from '@/lib/perspective'

describe('perspective flip', () => {
  it('mirrors a plate horizontally', () => {
    expect(mirrorPlate([[1, 2], [3, 4]])).toEqual([[2, 1], [4, 3]])
  })

  it('handles null cells', () => {
    expect(seatStudentView([[1, null, 3]])).toEqual([[3, null, 1]])
  })

  it('swaps left/right hands', () => {
    const r = judgeToStudentHands('red', 'green')
    expect(r.studentRight).toBe('red')
    expect(r.studentLeft).toBe('green')
  })
})
