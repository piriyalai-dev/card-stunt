const activityEnabled = import.meta.env.VITE_OPS_ACTIVITY_HISTORY === 'true'

const base = (import.meta.env.VITE_API_BASE_URL || 'http://localhost:8000').replace(/\/+$/, '')
const pagePath = '/api/v1/ops/activity/page'

function authorization(token: string | null): Record<string, string> {
  return token ? { Authorization: `Bearer ${token}` } : {}
}

export function reportPageVisit(route: string, token: string | null) {
  if (!activityEnabled || !/^[a-z0-9-]{1,64}$/.test(route)) return
  const request = new AbortController()
  const timer = window.setTimeout(() => request.abort(), 2000)
  void fetch(base + pagePath, {
    method: 'POST',
    headers: { ...authorization(token), 'Content-Type': 'application/json' },
    body: JSON.stringify({ route }),
    cache: 'no-store',
    keepalive: true,
    signal: request.signal,
  }).catch(() => undefined).finally(() => window.clearTimeout(timer))
}
