import { beforeEach, describe, expect, it } from 'vitest'
import {
  clearSavedRoute,
  getSavedRoute,
  resolveBootRoute,
  safeRestorableRoute,
  saveRoute,
} from '@/lib/routeMemory'

describe('routeMemory', () => {
  beforeEach(() => {
    sessionStorage.clear()
  })

  it('safeRestorableRoute ยอมรับเฉพาะ /admin/* และ /stand/* ที่ปลอดภัย', () => {
    expect(safeRestorableRoute('/admin/events/1/live')).toBe('/admin/events/1/live')
    expect(safeRestorableRoute('/stand/12/songs')).toBe('/stand/12/songs')
    expect(safeRestorableRoute('/stand/12/live')).toBe('/stand/12/live')
    expect(safeRestorableRoute('/stand/e/green')).toBeNull()
    expect(safeRestorableRoute('/stand/e/green?song=1')).toBeNull()
    expect(safeRestorableRoute('/e/sport69')).toBeNull()
    expect(safeRestorableRoute('/')).toBeNull()
    expect(safeRestorableRoute('//evil.example/admin/home')).toBeNull()
    expect(safeRestorableRoute('/admin/\\evil')).toBeNull()
    expect(safeRestorableRoute('https://evil.example')).toBeNull()
  })

  it('saveRoute / getSavedRoute / clearSavedRoute ทำงานกับ sessionStorage', () => {
    saveRoute('/admin/events/5/roster')
    expect(getSavedRoute()).toBe('/admin/events/5/roster')

    saveRoute('/e/public-slug')
    expect(getSavedRoute()).toBe('/admin/events/5/roster')

    saveRoute('/stand/e/green')
    expect(getSavedRoute()).toBe('/admin/events/5/roster')

    clearSavedRoute()
    expect(getSavedRoute()).toBeNull()
  })

  it('resolveBootRoute กู้คืน route เฉพาะตอนเปิด iframe ครั้งแรกและตรงกับ choice', () => {
    expect(
      resolveBootRoute({
        embedded: true,
        toName: 'admin-home',
        fromName: undefined,
        role: 'admin',
        choice: 'pixel',
        savedPath: '/admin/events/2/live',
      }),
    ).toBe('/admin/events/2/live')

    // ไม่ใช่ embedded → ไม่ override
    expect(
      resolveBootRoute({
        embedded: false,
        toName: 'admin-home',
        fromName: undefined,
        role: 'admin',
        choice: 'pixel',
        savedPath: '/admin/events/2/live',
      }),
    ).toBeNull()

    // กำลังกดนำทางภายในแอป (มี fromName) → ไม่ override
    expect(
      resolveBootRoute({
        embedded: true,
        toName: 'admin-home',
        fromName: 'event-live',
        role: 'admin',
        choice: 'pixel',
        savedPath: '/admin/events/2/live',
      }),
    ).toBeNull()

    // student → ไม่ restore route admin
    expect(
      resolveBootRoute({
        embedded: true,
        toName: 'app-entry',
        fromName: undefined,
        role: 'student',
        choice: 'pixel',
        savedPath: '/admin/events/2/live',
      }),
    ).toBeNull()

    // สลับ choice เป็น stand → ไม่ restore path ของ pixel
    expect(
      resolveBootRoute({
        embedded: true,
        toName: 'stand-home',
        fromName: undefined,
        role: 'admin',
        choice: 'stand',
        savedPath: '/admin/events/2/live',
      }),
    ).toBeNull()
  })
})
