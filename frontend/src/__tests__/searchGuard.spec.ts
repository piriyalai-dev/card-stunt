import { describe, expect, it } from 'vitest'
import { canSearchPirivoice } from '@/lib/searchGuard'

describe('canSearchPirivoice (anti-dump — พิมพ์ ≥2 ตัวอักษร)', () => {
  it('ว่าง → false', () => {
    expect(canSearchPirivoice('')).toBe(false)
  })

  it('1 ตัวอักษร → false', () => {
    expect(canSearchPirivoice('a')).toBe(false)
  })

  it('ช่องว่างนำหน้า 1 ตัว → false', () => {
    expect(canSearchPirivoice('  a  ')).toBe(false)
  })

  it('2 ตัวอักษร → true', () => {
    expect(canSearchPirivoice('ab')).toBe(true)
  })

  it('ช่องว่างนำหน้า 2 ตัว → true', () => {
    expect(canSearchPirivoice('  ab  ')).toBe(true)
  })
})
