import { describe, expect, it, vi } from 'vitest'
import { parseSseFrame } from '@/services/publicApi'
import type {
  LiveHandlers,
  LiveStateKind,
  PresenceHello,
  PresenceProbe,
  PresenceSync,
} from '@/services/publicApi'
import type { LiveState, OwnChangedPayload } from '@/types/public'

function handlers() {
  return {
    onState: vi.fn<(state: LiveState, kind?: LiveStateKind) => void>(),
    onHello: vi.fn<(hello: PresenceHello) => void>(),
    onProbe: vi.fn<(probe: PresenceProbe) => void>(),
    onSync: vi.fn<(sync: PresenceSync) => void>(),
    onOwnChanged: vi.fn<(payload: OwnChangedPayload) => void>(),
  } satisfies LiveHandlers
}

const state = {
  current_stunt_id: 7,
  current_index: 1,
  total: 3,
  published_version: 2,
  is_active: true,
  live_seq: 4,
}

describe('parseSseFrame', () => {
  it('parses snapshot/live with kind', () => {
    const h = handlers()
    parseSseFrame(`event: snapshot\ndata: ${JSON.stringify(state)}`, h)
    expect(h.onState).toHaveBeenLastCalledWith(state, 'snapshot')
    parseSseFrame(`event: live\ndata: ${JSON.stringify(state)}`, h)
    expect(h.onState).toHaveBeenLastCalledWith(state, 'live')
  })

  it('parses hello/probe/sync comment frames without calling onState', () => {
    const h = handlers()
    parseSseFrame(': hello {"sid":"s1","ptoken":"t1","interval_ms":20000,"ack_enabled":true,"sync_seconds":20}', h)
    expect(h.onHello).toHaveBeenCalledTimes(1)
    expect(h.onHello.mock.calls[0]?.[0]).toMatchObject({ sid: 's1', ack_enabled: true })

    parseSseFrame(`: probe ${JSON.stringify({ sid: 's1', n: 'n1', issued_ms: 1, expires_ms: 2, ptoken: 't1', interval_ms: 20000, live: state })}`, h)
    expect(h.onProbe).toHaveBeenCalledTimes(1)
    expect(h.onProbe.mock.calls[0]?.[0]).toMatchObject({ sid: 's1', n: 'n1' })
    expect(h.onState).not.toHaveBeenCalled()

    parseSseFrame(`: sync ${JSON.stringify({ live: state })}`, h)
    expect(h.onSync).toHaveBeenCalledTimes(1)
    expect(h.onState).not.toHaveBeenCalled()
  })

  it('routes own.changed frames to onOwnChanged only', () => {
    const h = handlers()
    parseSseFrame(`event: own.changed\ndata: ${JSON.stringify({ dispatch: 'd2', assignment: 'a4', ready: true, revision: 1 })}`, h)
    expect(h.onOwnChanged).toHaveBeenCalledTimes(1)
    expect(h.onOwnChanged.mock.calls[0]?.[0]).toMatchObject({ dispatch: 'd2', ready: true, revision: 1 })
    expect(h.onState).not.toHaveBeenCalled()
  })

  it('ignores keepalive and malformed payloads', () => {
    const h = handlers()
    parseSseFrame(': keepalive', h)
    parseSseFrame('event: live\ndata: {broken', h)
    parseSseFrame(': probe {broken', h)
    expect(h.onState).not.toHaveBeenCalled()
    expect(h.onProbe).not.toHaveBeenCalled()
  })
})
