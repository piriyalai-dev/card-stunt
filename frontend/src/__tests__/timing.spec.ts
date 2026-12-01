import { describe, expect, it } from 'vitest'
import { beatGridLines, beatsPerBar, clampBpm, frameDurationMs, snapToNearest, tapTempo } from '@/lib/timing'

describe('timing', () => {
  it('frameDurationMs matches beats × 60000 / bpm', () => {
    expect(frameDurationMs(4, 120)).toBe(2000)
    expect(frameDurationMs(16, 180)).toBe(5333)
    expect(frameDurationMs(4, 0)).toBe(0)
  })

  it('beatsPerBar parses time signature', () => {
    expect(beatsPerBar('4/4')).toBe(4)
    expect(beatsPerBar('8/8')).toBe(8)
    expect(beatsPerBar('3/4')).toBe(3)
    expect(beatsPerBar('bad')).toBe(4)
  })

  it('beatGridLines accents first beat of each bar', () => {
    // 120bpm → beat 500ms · total 2000ms → beats at 0,500,1000,1500,2000
    const lines = beatGridLines(2000, 120, 4)
    expect(lines.map((l) => l.ms)).toEqual([0, 500, 1000, 1500, 2000])
    expect(lines[0]?.isBar).toBe(true)
    expect(lines[4]?.isBar).toBe(true)
    expect(lines[1]?.isBar).toBe(false)
  })

  it('beatGridLines returns [] for invalid input', () => {
    expect(beatGridLines(0, 120, 4)).toEqual([])
    expect(beatGridLines(2000, 0, 4)).toEqual([])
  })

  it('tapTempo estimates bpm from intervals', () => {
    // taps every 500ms → 120 bpm
    expect(tapTempo([0, 500, 1000, 1500])).toBe(120)
    expect(tapTempo([0])).toBeNull()
    expect(tapTempo([])).toBeNull()
  })

  it('clampBpm clamps to 40–240', () => {
    expect(clampBpm(10)).toBe(40)
    expect(clampBpm(999)).toBe(240)
    expect(clampBpm(133.7)).toBe(134)
  })

  it('snapToNearest snaps within threshold', () => {
    expect(snapToNearest(1010, [1000, 2000], 50)).toBe(1000)
    expect(snapToNearest(1100, [1000, 2000], 50)).toBe(1100)
  })
})
