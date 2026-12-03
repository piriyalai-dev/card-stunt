import { describe, expect, it } from 'vitest'
import { bounceUrl, shouldBounceTopLevel } from '@/lib/hostGuard'
import { isEmbedded, notifyRoute, sendToParent } from '@/services/hostBridge'

describe('bounceUrl', () => {
  it('สร้าง URL SSO พร้อม next encoded', () => {
    expect(bounceUrl('/admin/events/1', 'https://www.pirivoice.com')).toBe(
      'https://www.pirivoice.com/app/sso/pixel?next=%2Fadmin%2Fevents%2F1',
    )
  })

  it('encode ช่องว่าง/ตัวอักษรพิเศษใน next', () => {
    expect(bounceUrl('/e/sport 69', 'https://www.pirivoice.com')).toBe(
      'https://www.pirivoice.com/app/sso/pixel?next=%2Fe%2Fsport%2069',
    )
  })
})

describe('shouldBounceTopLevel', () => {
  it('ใน jsdom (top-level, ไม่ set VITE_ALLOW_TOP_LEVEL) → bounce', () => {
    expect(shouldBounceTopLevel()).toBe(true)
  })
})

describe('hostBridge', () => {
  it('isEmbedded เป็น false เมื่อ top-level (jsdom)', () => {
    expect(isEmbedded()).toBe(false)
  })

  it('sendToParent คืน false เมื่อไม่ embedded', () => {
    expect(sendToParent({ type: 'PIXEL_READY' })).toBe(false)
    expect(sendToParent({ type: 'PIXEL_EXIT' })).toBe(false)
    expect(sendToParent({ type: 'PIXEL_LOGOUT' })).toBe(false)
    expect(sendToParent({ type: 'PIXEL_REAUTH', next: '/admin' })).toBe(false)
    expect(notifyRoute('/admin/events/1/live')).toBe(false)
  })
})
