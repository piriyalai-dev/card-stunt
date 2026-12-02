import { beforeEach, describe, expect, it, vi } from 'vitest'
import {
  clearAppChoice,
  getAppChoice,
  homeRouteName,
  setAppChoice,
  shouldShowLauncher,
} from '@/lib/appChoice'

describe('appChoice', () => {
  beforeEach(() => {
    localStorage.clear()
  })

  it('returns null when nothing is stored', () => {
    expect(getAppChoice()).toBeNull()
    expect(getAppChoice(42)).toBeNull()
  })

  it('round-trips pixel/stand per user', () => {
    setAppChoice('pixel', 42)
    setAppChoice('stand', 99)

    expect(getAppChoice(42)).toBe('pixel')
    expect(getAppChoice(99)).toBe('stand')
    expect(getAppChoice(7)).toBeNull()
  })

  it('ignores invalid stored values', () => {
    localStorage.setItem('pixelstand:app-choice:v1', 'nope')
    expect(getAppChoice()).toBeNull()
  })

  it('clear removes only the requested user key', () => {
    setAppChoice('pixel', 42)
    setAppChoice('stand', 99)
    clearAppChoice(42)
    expect(getAppChoice(42)).toBeNull()
    expect(getAppChoice(99)).toBe('stand')
  })

  it('maps choice to home route names', () => {
    expect(homeRouteName('pixel')).toBe('admin-home')
    expect(homeRouteName('stand')).toBe('stand-home')
    expect(homeRouteName(null)).toBe('app-entry')
  })

  it('shows launcher only to non-students without a choice', () => {
    expect(shouldShowLauncher('admin', null)).toBe(true)
    expect(shouldShowLauncher('designer', null)).toBe(true)
    expect(shouldShowLauncher('staff', null)).toBe(true)
    expect(shouldShowLauncher('student', null)).toBe(false)
    expect(shouldShowLauncher('admin', 'pixel')).toBe(false)
    expect(shouldShowLauncher(null, null)).toBe(false)
  })

  it('survives storage that throws (private mode)', () => {
    const spy = vi.spyOn(Storage.prototype, 'setItem').mockImplementation(() => {
      throw new Error('blocked')
    })
    expect(() => setAppChoice('pixel', 1)).not.toThrow()
    spy.mockRestore()

    const getSpy = vi.spyOn(Storage.prototype, 'getItem').mockImplementation(() => {
      throw new Error('blocked')
    })
    expect(getAppChoice(1)).toBeNull()
    getSpy.mockRestore()
  })
})
