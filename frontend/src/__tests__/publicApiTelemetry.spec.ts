import { afterEach, describe, expect, it, vi } from 'vitest'
import { sendCueAck } from '@/services/publicApi'

const payload = {
  sid: 'sid-12345678',
  ptoken: 'token-12345678',
  received_seq: 5,
  applied_seq: 5,
  stunt_id: 7,
  applied: true,
  mode: 'focus' as const,
  cache_ok: true,
}

function mockStatus(status: number, headers: Record<string, string> = {}): void {
  vi.stubGlobal('fetch', vi.fn().mockResolvedValue(
    new Response(null, { status, headers }),
  ))
}

afterEach(() => {
  vi.unstubAllGlobals()
})

describe('sendCueAck telemetry result', () => {
  it('treats 204/409/422 as recorded or terminal (no retry)', async () => {
    for (const status of [204, 409, 422]) {
      mockStatus(status)
      expect(await sendCueAck('sport69', payload)).toEqual({ ok: true, retryAfterMs: 0 })
    }
  })

  it('returns Retry-After for event ACK budget exhaustion', async () => {
    mockStatus(429, { 'Retry-After': '2' })
    expect(await sendCueAck('sport69', payload)).toEqual({ ok: false, retryAfterMs: 2000 })
  })

  it('defaults to 1s retry when Retry-After is missing', async () => {
    mockStatus(429)
    expect(await sendCueAck('sport69', payload)).toEqual({ ok: false, retryAfterMs: 1000 })
  })

  it('keeps other failures retryable on the next cue/probe', async () => {
    mockStatus(503)
    expect(await sendCueAck('sport69', payload)).toEqual({ ok: false, retryAfterMs: 0 })
  })
})
