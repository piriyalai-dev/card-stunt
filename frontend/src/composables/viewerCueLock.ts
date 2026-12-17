import { computed, onUnmounted, provide, reactive, watch, type InjectionKey } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { fetchMyEvents, subscribeLive } from '@/services/publicApi'
import { useAuthStore } from '@/stores/auth'
import type { LiveState } from '@/types/public'

interface ViewerCueLock {
  stateFor: (slug: string) => LiveState | undefined
  update: (slug: string, state: LiveState) => void
  remove: (slug: string) => void
}

export const viewerCueLockKey: InjectionKey<ViewerCueLock> = Symbol('viewerCueLock')

export function provideViewerCueLock(): void {
  const auth = useAuthStore()
  const route = useRoute()
  const router = useRouter()
  const states = reactive(new Map<string, LiveState>())
  const streams = new Map<string, () => void>()
  const viewerSlug = computed(() =>
    route.name === 'viewer' ? String(route.params.slug ?? '') : '',
  )
  const studentId = computed(() => auth.role === 'student' && auth.isAuthenticated ? auth.user?.id : undefined)
  const lockedSlug = computed(() => {
    if (states.get(viewerSlug.value)?.viewer_locked) return viewerSlug.value
    return [...states.entries()].find(([, state]) => state.viewer_locked)?.[0]
  })

  function update(slug: string, state: LiveState): void {
    if (state.viewer_locked === undefined) return
    if ((state.live_seq ?? 0) < (states.get(slug)?.live_seq ?? 0)) return
    states.set(slug, state)
  }

  provide(viewerCueLockKey, {
    stateFor: (slug) => states.get(slug),
    update,
    remove: (slug) => { states.delete(slug) },
  })

  const removeGuard = router.beforeEach((to, from) => {
    const locked = lockedSlug.value
    if (!locked || (to.name === 'viewer' && to.params.slug === locked)) return
    if (from.name === 'viewer' && from.params.slug === locked) return false
    return { name: 'viewer', params: { slug: locked }, replace: true }
  })

  watch([lockedSlug, viewerSlug], ([locked, current]) => {
    if (locked && locked !== current) {
      void router.replace({ name: 'viewer', params: { slug: locked } })
    }
  })

  let openSlugs: string[] = []
  let discovery: AbortController | undefined

  function syncStreams(): void {
    const wanted = new Set(openSlugs.filter((slug) => slug !== viewerSlug.value))
    for (const [slug, stop] of streams) {
      if (wanted.has(slug)) continue
      stop()
      streams.delete(slug)
    }
    for (const slug of wanted) {
      if (streams.has(slug)) continue
      streams.set(slug, subscribeLive(slug, {
        onState: (state) => update(slug, state),
        onSync: ({ live }) => update(slug, live),
      }, true))
    }
  }

  async function discoverEvents(): Promise<void> {
    if (!studentId.value || discovery) return
    const request = new AbortController()
    discovery = request
    try {
      const events = await fetchMyEvents(request.signal)
      if (request.signal.aborted) return
      openSlugs = events.filter((event) => event.is_open).map((event) => event.slug)
      for (const slug of states.keys()) {
        if (!openSlugs.includes(slug) && slug !== viewerSlug.value) states.delete(slug)
      }
      syncStreams()
    } catch {
      // Keep the last known lock while waiting for connectivity.
    } finally {
      if (discovery === request) discovery = undefined
    }
  }

  watch(() => auth.user?.id, () => states.clear(), { flush: 'sync' })
  watch(studentId, () => {
    discovery?.abort()
    discovery = undefined
    openSlugs = []
    syncStreams()
    void discoverEvents()
  }, { immediate: true })
  watch(viewerSlug, syncStreams)
  const refreshTimer = window.setInterval(() => void discoverEvents(), 60_000)
  const reconnect = () => void discoverEvents()
  window.addEventListener('online', reconnect)

  onUnmounted(() => {
    removeGuard()
    discovery?.abort()
    for (const stop of streams.values()) stop()
    window.clearInterval(refreshTimer)
    window.removeEventListener('online', reconnect)
  })
}
