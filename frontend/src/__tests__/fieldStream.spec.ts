import { describe, expect, it, vi } from 'vitest'
import { handleFieldSseEvent, parseSseEvent } from '@/services/field'
import type { FieldStreamHandlers } from '@/services/field'
import type { FieldSnapshot } from '@/types/domain'

function handlers() {
  return {
    onSnapshot: vi.fn<(payload: FieldSnapshot) => void>(),
    onReadySummary: vi.fn<(payload: FieldSnapshot) => void>(),
    onIssueChanged: vi.fn<(payload: { case: string; revision: number }) => void>(),
  } satisfies FieldStreamHandlers
}

const snapshot = {
  event_id: 1,
  state: 'open',
  run: 'r1',
  dispatch: 'd2',
  ordinal: 2,
  run_revision: 3,
  release: 'p1',
  collect: true,
  required: 297,
  ready: 272,
  unready: 25,
  cases: null,
  rev: 8,
  as_of: '2026-12-18T00:00:00+00:00',
}

describe('field stream parse + route', () => {
  it('routes snapshot → onSnapshot', () => {
    const h = handlers()
    const ev = parseSseEvent(`event: snapshot\ndata: ${JSON.stringify(snapshot)}`)
    expect(ev).not.toBeNull()
    handleFieldSseEvent(ev!, h)
    expect(h.onSnapshot).toHaveBeenCalledWith(snapshot)
    expect(h.onReadySummary).not.toHaveBeenCalled()
    expect(h.onIssueChanged).not.toHaveBeenCalled()
  })

  it('routes ready.summary → onReadySummary', () => {
    const h = handlers()
    const ev = parseSseEvent(`event: ready.summary\ndata: ${JSON.stringify(snapshot)}`)
    handleFieldSseEvent(ev!, h)
    expect(h.onReadySummary).toHaveBeenCalledWith(snapshot)
    expect(h.onSnapshot).not.toHaveBeenCalled()
  })

  it('routes issue.changed → onIssueChanged (only when case present)', () => {
    const h = handlers()
    const ev = parseSseEvent(`event: issue.changed\ndata: ${JSON.stringify({ case: 'h7', revision: 2 })}`)
    handleFieldSseEvent(ev!, h)
    expect(h.onIssueChanged).toHaveBeenCalledWith({ case: 'h7', revision: 2 })

    const h2 = handlers()
    const noCase = parseSseEvent(`event: issue.changed\ndata: ${JSON.stringify({ revision: 2 })}`)
    handleFieldSseEvent(noCase!, h2)
    expect(h2.onIssueChanged).not.toHaveBeenCalled()
  })

  it('ignores keepalive and unknown events', () => {
    expect(parseSseEvent(': keepalive\n\n')).toBeNull()
    const h = handlers()
    const ev = parseSseEvent(`event: other\ndata: {}`)
    handleFieldSseEvent(ev!, h)
    expect(h.onSnapshot).not.toHaveBeenCalled()
    expect(h.onReadySummary).not.toHaveBeenCalled()
    expect(h.onIssueChanged).not.toHaveBeenCalled()
  })

  it('returns null for malformed payloads', () => {
    expect(parseSseEvent('event: snapshot\ndata: {broken')).toBeNull()
    expect(parseSseEvent('event: snapshot')).toBeNull()
  })
})
