import { createApp, defineComponent, h, nextTick, reactive, type App } from 'vue'
import { afterEach, describe, expect, it } from 'vitest'

import StudioAssetBin from '@/components/stand/studio/StudioAssetBin.vue'
import StudioWaveModal from '@/components/stand/studio/StudioWaveModal.vue'
import type { CreateWaveClipPayload } from '@/composables/stand/useStudioEditor'
import { MAX_OVERLAY_TRACKS, type OverlayTrack } from '@/lib/stand/timelineCompiler'
import type { Dashboard, SavedPattern } from '@/services/stand/rehearsal'
import type { StandLayout } from '@/types/stand'

const mountedApps: Array<{ app: App<Element>; host: HTMLDivElement }> = []

afterEach(() => {
  while (mountedApps.length) {
    const item = mountedApps.pop()!
    item.app.unmount()
    item.host.remove()
  }
})

function mountComponent(renderFn: () => ReturnType<typeof h>): HTMLDivElement {
  const host = document.createElement('div')
  document.body.appendChild(host)
  const app = createApp(defineComponent({ setup: () => renderFn }))
  app.mount(host)
  mountedApps.push({ app, host })
  return host
}

function getEl<T extends HTMLElement>(host: ParentNode, selector: string): T {
  const el = host.querySelector<T>(selector)
  if (!el) throw new Error(`Element not found: ${selector}`)
  return el
}

function makeReversedLayout(): StandLayout {
  return {
    id: 1,
    project_id: 10,
    name: 'อัฒจันทร์หลัก',
    rows: 1,
    cols: 6,
    col_direction: 'right_to_left',
    row_direction: 'bottom_to_top',
    row_label_style: 'numeric',
    col_label_style: 'alpha',
    row_label_prefix: '',
    col_label_prefix: '',
    seat_aspect_ratio: 1,
    blocked_seats: [{ row: 0, col: 1 }],
    order_index: 0,
    created_at: '2026-12-06T00:00:00Z',
    updated_at: '2026-12-06T00:00:00Z',
  }
}

function makeDashboard(): Dashboard {
  return {
    version: 1,
    equipment_version: 1,
    zones_version: 1,
    patterns_version: 1,
    equipment: {
      items: {
        เพลท: { kind: 'สองหน้า', states: { แดง: '#ef4444', ขาว: '#ffffff' } },
      },
      seats: {
        '0,0': [{ item: 'เพลท', hand: 'ขวา' }],
        '0,2': [{ item: 'เพลท', hand: 'ขวา' }],
        '0,4': [{ item: 'เพลท', hand: 'ขวา' }],
      },
    },
    songs: [],
    roster: [],
    zones: [
      {
        id: 7,
        name: 'โซนกระจาย',
        color_hex: '#60a5fa',
        cells: [
          { row: 0, col: 0 },
          { row: 0, col: 2 },
          { row: 0, col: 4 },
        ],
      },
      {
        id: 8,
        name: 'โซนถูกบล็อกทั้งหมด',
        color_hex: '#f87171',
        cells: [{ row: 0, col: 1 }],
      },
    ],
  }
}

function makePattern(id: string, name: string, category = ''): SavedPattern {
  return {
    id,
    name,
    category,
    moves: {
      '0,0': [
        {
          hand: 'ขวา',
          action: 'ยก',
          item: 'เพลท',
          state: 'แดง',
          appearance: '#ef4444',
          visible: true,
          retrigger: false,
        },
      ],
    },
    targets: { '0,0': '#ef4444' },
    created_at: '2026-12-06T00:00:00Z',
  }
}

describe('StudioWaveModal (Phase 4D)', () => {
  it('previews dense wave groups on reversed layout + sparse zone, toggles fixed_beats vs until_clip_end, and emits valid WaveSpec', async () => {
    const created: CreateWaveClipPayload[] = []
    let closedCount = 0

    const host = mountComponent(() =>
      h(StudioWaveModal, {
        open: true,
        layout: makeReversedLayout(),
        dashboard: makeDashboard(),
        overlayTracks: [],
        selectedSeats: [],
        playheadBeat: 4,
        totalBeats: 16,
        activePreset: { hand: 'ขวา', item: 'เพลท', state: 'แดง', action: 'ยก', visible: true, retrigger: false },
        onCreateWave: (payload: CreateWaveClipPayload) => {
          created.push(payload)
        },
        onClose: () => {
          closedCount += 1
        },
      }),
    )

    // Default picked zone 7 (3 sparse seats: 0,0 / 0,2 / 0,4 -> 3 dense groups for left_to_right)
    expect(getEl(host, '[data-testid="wave-group-count"]').textContent).toBe('3')

    // Switch direction to center_out -> 2 symmetric groups (0,2 center; 0,0 & 0,4 edges)
    const dirSelect = getEl<HTMLSelectElement>(host, '[data-testid="wave-direction-select"]')
    dirSelect.value = 'center_out'
    dirSelect.dispatchEvent(new Event('change', { bubbles: true }))
    await nextTick()
    expect(getEl(host, '[data-testid="wave-group-count"]').textContent).toBe('2')

    // Switch hold_mode to fixed_beats (hold_beats=3) and submit
    const holdSelect = getEl<HTMLSelectElement>(host, '[data-testid="wave-hold-mode-select"]')
    holdSelect.value = 'fixed_beats'
    holdSelect.dispatchEvent(new Event('change', { bubbles: true }))
    await nextTick()

    const holdInput = getEl<HTMLInputElement>(host, '[data-testid="wave-hold-beats-input"]')
    holdInput.value = '3'
    holdInput.dispatchEvent(new Event('input', { bubbles: true }))
    await nextTick()

    getEl<HTMLButtonElement>(host, '[data-testid="wave-submit-btn"]').click()
    await nextTick()

    expect(created).toHaveLength(1)
    expect(created[0]).toMatchObject({
      trackId: null,
      clip: {
        start_beat: 4,
        duration_beats: 8,
        target: { type: 'zone', zone_id: 7, seats: [] },
        move: { hand: 'ขวา', action: 'ยก', item: 'เพลท', state: 'แดง', visible: true, retrigger: false },
        wave: {
          direction: 'center_out',
          step_beats: 1,
          hold_mode: 'fixed_beats',
          hold_beats: 3,
        },
      },
    })

    // Switch back to until_clip_end -> emits hold_beats: null
    holdSelect.value = 'until_clip_end'
    holdSelect.dispatchEvent(new Event('change', { bubbles: true }))
    await nextTick()
    expect(host.querySelector('[data-testid="wave-hold-beats-input"]')).toBeNull()

    getEl<HTMLButtonElement>(host, '[data-testid="wave-submit-btn"]').click()
    await nextTick()
    expect(created[1]?.clip.wave).toEqual({
      direction: 'center_out',
      step_beats: 1,
      hold_mode: 'until_clip_end',
      hold_beats: null,
    })

    // Escape closes modal
    window.dispatchEvent(new KeyboardEvent('keydown', { key: 'Escape', cancelable: true }))
    await nextTick()
    expect(closedCount).toBe(1)
  })

  it('shows WAVE_TOO_SHORT, EMPTY_TARGET, and 16-track limit warnings inline', async () => {
    const sixteenTracks: OverlayTrack[] = Array.from({ length: MAX_OVERLAY_TRACKS }, (_, i) => ({
      id: `tr-${i}`,
      name: `แทร็ก ${i + 1}`,
      order_index: i,
      default_target: { type: 'global', zone_id: null, seats: [] },
      muted: false,
      sync_locked: true,
      clips: [],
    }))

    const host = mountComponent(() =>
      h(StudioWaveModal, {
        open: true,
        layout: makeReversedLayout(),
        dashboard: makeDashboard(),
        overlayTracks: sixteenTracks,
        selectedSeats: [],
        playheadBeat: 0,
        totalBeats: 16,
      }),
    )

    // Shorten duration to 1 beat with 3 groups -> WAVE_TOO_SHORT warning appears
    const durInput = getEl<HTMLInputElement>(host, '[data-testid="wave-duration-input"]')
    durInput.value = '1'
    durInput.dispatchEvent(new Event('input', { bubbles: true }))
    await nextTick()
    expect(host.querySelector('[data-testid="wave-warn-too-short"]')).not.toBeNull()

    // Fit duration button resolves WAVE_TOO_SHORT
    getEl<HTMLButtonElement>(host, '[data-testid="wave-fit-duration-btn"]').click()
    await nextTick()
    expect(host.querySelector('[data-testid="wave-warn-too-short"]')).toBeNull()

    // Select zone 8 (all cells blocked) -> EMPTY_TARGET warning appears
    const zoneSelect = getEl<HTMLSelectElement>(host, '[data-testid="wave-zone-select"]')
    zoneSelect.value = '8'
    zoneSelect.dispatchEvent(new Event('change', { bubbles: true }))
    await nextTick()
    expect(host.querySelector('[data-testid="wave-warn-empty-target"]')).not.toBeNull()

    // Trying to pick __new__ when 16 tracks exist disables submit and shows limit error
    const trackSelect = getEl<HTMLSelectElement>(host, '[data-testid="wave-track-select"]')
    trackSelect.value = '__new__'
    trackSelect.dispatchEvent(new Event('change', { bubbles: true }))
    await nextTick()
    expect(host.querySelector('[data-testid="wave-err-track-limit"]')).not.toBeNull()
    expect(getEl<HTMLButtonElement>(host, '[data-testid="wave-submit-btn"]').disabled).toBe(true)
  })
})

describe('StudioAssetBin — Patterns Tab (Phase 4D)', () => {
  it('separates loading, error (never showing empty), and empty states cleanly', async () => {
    const state = reactive({
      patterns: [] as SavedPattern[],
      patternsLoading: true,
      patternsError: '',
      canMutatePatterns: false,
    })
    let reloads = 0

    const host = mountComponent(() =>
      h(StudioAssetBin, {
        dashboard: makeDashboard(),
        lyrics: [],
        selectedSeatCount: 0,
        hasSelectedClip: true,
        patterns: state.patterns,
        patternsLoading: state.patternsLoading,
        patternsError: state.patternsError,
        canMutatePatterns: state.canMutatePatterns,
        onReloadPatterns: () => {
          reloads += 1
        },
      }),
    )

    getEl<HTMLButtonElement>(host, '[data-testid="asset-tab-patterns"]').click()
    await nextTick()

    // 1. Loading state
    expect(host.querySelector('[data-testid="patterns-loading"]')).not.toBeNull()
    expect(host.querySelector('[data-testid="patterns-empty"]')).toBeNull()
    expect(getEl<HTMLInputElement>(host, '[data-testid="pattern-name-input"]').disabled).toBe(true)

    // 2. Error state (MUST NOT show empty state!)
    state.patternsLoading = false
    state.patternsError = 'เชื่อมต่อเซิร์ฟเวอร์ล้มเหลว'
    await nextTick()
    expect(host.querySelector('[data-testid="patterns-error"]')).not.toBeNull()
    expect(host.querySelector('[data-testid="patterns-empty"]')).toBeNull()
    expect(getEl<HTMLInputElement>(host, '[data-testid="pattern-name-input"]').disabled).toBe(true)
    getEl<HTMLButtonElement>(host, '[data-testid="patterns-reload-btn"]').click()
    expect(reloads).toBe(1)

    // 3. True empty state (!loading && !error && length === 0)
    state.patternsError = ''
    state.canMutatePatterns = true
    await nextTick()
    expect(host.querySelector('[data-testid="patterns-empty"]')).not.toBeNull()
    expect(getEl<HTMLInputElement>(host, '[data-testid="pattern-name-input"]').disabled).toBe(false)
  })

  it('saves, applies (replace & merge), deletes patterns, and enforces 64-pattern limit and readOnly', async () => {
    const saved: Array<[string, string]> = []
    const applied: Array<[string, 'replace' | 'merge']> = []
    const deleted: string[] = []
    const state = reactive({
      patterns: [makePattern('p1', 'เปิดแดง', 'ต้นเพลง'), makePattern('p2', 'จบขาว', 'ท้ายเพลง')],
      readOnly: false,
      maxPatterns: 64,
    })

    const host = mountComponent(() =>
      h(StudioAssetBin, {
        dashboard: makeDashboard(),
        lyrics: [],
        selectedSeatCount: 1,
        hasSelectedClip: true,
        readOnly: state.readOnly,
        patterns: state.patterns,
        maxPatterns: state.maxPatterns,
        onSavePattern: (name: string, category: string) => {
          saved.push([name, category])
        },
        onApplyPattern: (pat: SavedPattern, mode: 'replace' | 'merge') => {
          applied.push([pat.id, mode])
        },
        onDeletePattern: (id: string) => {
          deleted.push(id)
        },
      }),
    )

    getEl<HTMLButtonElement>(host, '[data-testid="asset-tab-patterns"]').click()
    await nextTick()

    // Save pattern
    const nameInput = getEl<HTMLInputElement>(host, '[data-testid="pattern-name-input"]')
    const catInput = getEl<HTMLInputElement>(host, '[data-testid="pattern-category-input"]')
    nameInput.value = 'ลายฮุค'
    nameInput.dispatchEvent(new Event('input', { bubbles: true }))
    catInput.value = 'ฮุค'
    catInput.dispatchEvent(new Event('input', { bubbles: true }))
    await nextTick()

    getEl<HTMLButtonElement>(host, '[data-testid="pattern-save-btn"]').click()
    expect(saved).toEqual([['ลายฮุค', 'ฮุค']])

    // Apply replace & merge + Delete
    getEl<HTMLButtonElement>(host, '[data-testid="pattern-apply-replace-p1"]').click()
    getEl<HTMLButtonElement>(host, '[data-testid="pattern-apply-merge-p2"]').click()
    getEl<HTMLButtonElement>(host, '[data-testid="pattern-delete-p2"]').click()
    expect(applied).toEqual([
      ['p1', 'replace'],
      ['p2', 'merge'],
    ])
    expect(deleted).toEqual(['p2'])

    // Limit reached disables save button
    state.maxPatterns = 2
    await nextTick()
    expect(getEl<HTMLButtonElement>(host, '[data-testid="pattern-save-btn"]').disabled).toBe(true)

    // readOnly disables apply & delete buttons
    state.maxPatterns = 64
    state.readOnly = true
    await nextTick()
    expect(getEl<HTMLButtonElement>(host, '[data-testid="pattern-apply-replace-p1"]').disabled).toBe(true)
    expect(getEl<HTMLButtonElement>(host, '[data-testid="pattern-delete-p1"]').disabled).toBe(true)
  })
})
