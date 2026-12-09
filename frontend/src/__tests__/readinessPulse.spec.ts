import { beforeEach, describe, expect, it, vi } from 'vitest'

const { post } = vi.hoisted(() => ({ post: vi.fn<() => Promise<unknown>>() }))
vi.mock('@/services/api', () => ({ default: { post } }))

import { pulseReadiness } from '@/services/readiness'

describe('pulseReadiness', () => {
  beforeEach(() => {
    post.mockReset()
    post.mockResolvedValue({})
  })

  it('POSTs the event pulse endpoint', async () => {
    await pulseReadiness(7)
    expect(post).toHaveBeenCalledWith('/api/v1/events/7/presence/pulse')
  })
})
