import fs from 'node:fs'
import path from 'node:path'
import { createApp, defineComponent, h, nextTick, reactive, type App } from 'vue'
import { afterEach, describe, expect, it } from 'vitest'

import RehearsalSeatGrid from '@/components/stand/RehearsalSeatGrid.vue'
import type { DashboardZone } from '@/services/stand/rehearsal'
import type { StandLayout } from '@/types/stand'

const mountedApps: Array<{ app: App<Element>; host: HTMLDivElement }> = []

afterEach(() => {
  while (mountedApps.length) {
    const item = mountedApps.pop()!
    item.app.unmount()
    item.host.remove()
  }
})

function makeLayout(overrides: Partial<StandLayout> = {}): StandLayout {
  return {
    id: 1,
    project_id: 10,
    name: 'Main',
    rows: 2,
    cols: 2,
    row_direction: 'bottom_to_top',
    col_direction: 'left_to_right',
    row_label_style: 'numeric',
    col_label_style: 'alpha',
    row_label_prefix: '',
    col_label_prefix: '',
    seat_aspect_ratio: 1,
    blocked_seats: [{ row: 1, col: 1 }],
    order_index: 0,
    created_at: '2026-01-01T00:00:00Z',
    updated_at: '2026-01-01T00:00:00Z',
    ...overrides,
  }
}

interface GridState {
  layout: StandLayout
  modelValue: string[]
  reverse: boolean
  colors: Record<string, string>
  onionColors: Record<string, string>
  issueSeats: Set<string>
  badges: Record<string, string>
  zones: DashboardZone[]
  showZoneOverlay: boolean
  allowBlockedSelect: boolean
  focusSeat: string
  compact: boolean
}

function mountGrid(initial: Partial<GridState> = {}) {
  const state = reactive<GridState>({
    layout: makeLayout(),
    modelValue: [],
    reverse: false,
    colors: {},
    onionColors: {},
    issueSeats: new Set<string>(),
    badges: {},
    zones: [],
    showZoneOverlay: false,
    allowBlockedSelect: false,
    focusSeat: '',
    compact: false,
    ...initial,
  })

  const Wrapper = defineComponent({
    setup() {
      return () =>
        h(RehearsalSeatGrid, {
          layout: state.layout,
          modelValue: state.modelValue,
          reverse: state.reverse,
          colors: state.colors,
          onionColors: state.onionColors,
          issueSeats: state.issueSeats,
          badges: state.badges,
          zones: state.zones,
          showZoneOverlay: state.showZoneOverlay,
          allowBlockedSelect: state.allowBlockedSelect,
          focusSeat: state.focusSeat,
          compact: state.compact,
          'onUpdate:modelValue': (next: string[]) => {
            state.modelValue = next
          },
          'onUpdate:reverse': (next: boolean) => {
            state.reverse = next
          },
        })
    },
  })

  const host = document.createElement('div')
  document.body.appendChild(host)
  const app = createApp(Wrapper)
  app.mount(host)
  mountedApps.push({ app, host })

  const seatButton = (labelText: string): HTMLButtonElement => {
    const found = Array.from(host.querySelectorAll<HTMLButtonElement>('button.rsg-seat')).find(
      (btn) => btn.querySelector('.rsg-seat-label')?.textContent?.trim() === labelText,
    )
    if (!found) throw new Error(`Seat button "${labelText}" not found`)
    return found
  }

  return { state, host, seatButton }
}

describe('RehearsalSeatGrid (Phase 3A: v-memo, onionColors, showZoneOverlay & dark theme)', () => {
  it('preserves backward-compatible rendering when optional Studio props are omitted', () => {
    const host = document.createElement('div')
    document.body.appendChild(host)
    const app = createApp(
      defineComponent({
        setup() {
          return () =>
            h(RehearsalSeatGrid, {
              layout: makeLayout(),
              modelValue: ['0,0'],
            })
        },
      }),
    )
    app.mount(host)
    mountedApps.push({ app, host })

    const seats = host.querySelectorAll<HTMLButtonElement>('button.rsg-seat')
    expect(seats).toHaveLength(4)
    expect(host.querySelectorAll('.rsg-onion')).toHaveLength(0)
    expect(host.querySelectorAll('.rsg-zone-frame')).toHaveLength(0)

    const blockedBtn = host.querySelector<HTMLButtonElement>('button.rsg-seat--blocked')
    expect(blockedBtn).not.toBeNull()
    expect(blockedBtn?.disabled).toBe(true)
  })

  it('renders onionColors on uncolored seats, hides beneath active colors, and updates with reverse', async () => {
    const { state, seatButton } = mountGrid({
      onionColors: { '0,0': '#ff0000 / #0000ff' },
    })

    let a1 = seatButton('A1')
    let onion = a1.querySelector<HTMLElement>('.rsg-onion')
    expect(onion).not.toBeNull()
    expect(onion?.style.backgroundImage).toContain('rgb(255, 0, 0) 50%')

    // Toggle reverse -> dual-color onion swatch flips left/right AND gridColumn flips through v-memo
    expect(a1.style.gridColumn).toBe('2')
    state.reverse = true
    await nextTick()
    a1 = seatButton('A1')
    expect(a1.style.gridColumn).toBe('3')
    onion = a1.querySelector<HTMLElement>('.rsg-onion')
    expect(onion).not.toBeNull()
    expect(onion?.style.backgroundImage).toContain('rgb(0, 0, 255) 50%')

    // Setting an active color on A1 replaces the onion layer cleanly
    state.colors = { '0,0': '#00ff00' }
    await nextTick()
    a1 = seatButton('A1')
    expect(a1.style.backgroundColor).toBe('rgb(0, 255, 0)')
    expect(a1.querySelector('.rsg-onion')).toBeNull()

    // Clearing active color reveals onion layer again; clearing onionColors removes it
    state.colors = {}
    await nextTick()
    expect(seatButton('A1').querySelector('.rsg-onion')).not.toBeNull()

    state.onionColors = {}
    await nextTick()
    expect(seatButton('A1').querySelector('.rsg-onion')).toBeNull()
  })

  it.each(['#00ff00', ''])(
    'clears a two-color swatch when reversing the grid and changing the seat color to %j',
    async (nextColor) => {
      const { state, seatButton } = mountGrid({ colors: { '0,0': '#ff0000 / #0000ff' } })
      const seat = seatButton('A1')
      expect(seat.style.backgroundImage).toContain('linear-gradient')

      state.reverse = true
      state.colors = { '0,0': nextColor }
      await nextTick()

      expect(seatButton('A1')).toBe(seat)
      expect(seat.style.backgroundImage).toBe('')
      expect(seat.style.backgroundColor).toBe(nextColor ? 'rgb(0, 255, 0)' : '')
    },
  )

  it('toggles showZoneOverlay with zone color_hex, fallback color, and tooltip title', async () => {
    const { state, seatButton } = mountGrid({
      zones: [
        { id: 1, name: 'แถวล่าง', cells: [{ row: 0, col: 0 }], color_hex: '#22c55e' },
        { id: 2, name: 'โซนไร้สี', cells: [{ row: 0, col: 1 }], color_hex: null },
      ],
      showZoneOverlay: false,
    })

    expect(seatButton('A1').querySelector('.rsg-zone-frame')).toBeNull()
    expect(seatButton('B1').querySelector('.rsg-zone-frame')).toBeNull()

    state.showZoneOverlay = true
    await nextTick()

    const a1Frame = seatButton('A1').querySelector<HTMLElement>('.rsg-zone-frame')
    const b1Frame = seatButton('B1').querySelector<HTMLElement>('.rsg-zone-frame')
    expect(a1Frame).not.toBeNull()
    expect(a1Frame?.style.borderColor).toBe('rgb(34, 197, 94)')
    expect(seatButton('A1').title).toContain('แถวล่าง')

    expect(b1Frame).not.toBeNull()
    expect(b1Frame?.style.borderColor).toBe('rgb(96, 165, 250)')
    expect(seatButton('B1').title).toContain('โซนไร้สี')

    state.showZoneOverlay = false
    await nextTick()
    expect(seatButton('A1').querySelector('.rsg-zone-frame')).toBeNull()
    expect(seatButton('A1').title).not.toContain('แถวล่าง')
  })

  it('updates every reactive v-memo dependency accurately while keeping unaffected seat nodes stable', async () => {
    const { state, seatButton } = mountGrid()
    const stableA2 = seatButton('A2')

    // 1. Selection update
    state.modelValue = ['0,0']
    await nextTick()
    expect(seatButton('A1').classList.contains('rsg-seat--selected')).toBe(true)
    expect(seatButton('A1').getAttribute('aria-pressed')).toBe('true')
    expect(seatButton('A2')).toBe(stableA2)

    // 2. Issue dot update
    state.issueSeats = new Set(['0,0'])
    await nextTick()
    expect(seatButton('A1').classList.contains('rsg-seat--issue')).toBe(true)
    expect(seatButton('A1').querySelector('.rsg-issue-dot')).not.toBeNull()

    // 3. Badge update
    state.badges = { '0,0': 'ป้ายเขียว' }
    await nextTick()
    expect(seatButton('A1').querySelector('.rsg-seat-badge')?.textContent).toBe('ป้ายเขียว')

    // 4. Focus seat dims siblings and highlights target
    state.focusSeat = '0,0'
    await nextTick()
    expect(seatButton('A1').classList.contains('rsg-seat--focused')).toBe(true)
    expect(seatButton('A2').classList.contains('rsg-seat--dimmed')).toBe(true)

    state.focusSeat = ''
    await nextTick()
    expect(seatButton('A2').classList.contains('rsg-seat--dimmed')).toBe(false)

    // 5. allowBlockedSelect unlocks blocked seat B2 (row 1, col 1)
    expect(seatButton('B2').disabled).toBe(true)
    state.allowBlockedSelect = true
    await nextTick()
    expect(seatButton('B2').disabled).toBe(false)
    expect(seatButton('B2').classList.contains('rsg-seat--blocked-selectable')).toBe(true)

    // 6. Layout label prefix change re-renders memoized label
    state.layout = makeLayout({ col_label_prefix: 'S' })
    await nextTick()
    expect(seatButton('SA1').querySelector('.rsg-seat-label')?.textContent).toBe('SA1')
  })

  it('defines all canonical .stand-studio-dark tokens scoped strictly under .stand-root in stand.css', () => {
    const cssPath = path.resolve(import.meta.dirname, '../styles/stand.css')
    const css = fs.readFileSync(cssPath, 'utf8')

    expect(css).toContain('.stand-root .stand-studio-dark {')
    const requiredTokens = [
      '--st-bg: #1b1e25;',
      '--st-panel: #272b34;',
      '--st-panel-2: #191c22;',
      '--st-hover: #303641;',
      '--st-line: #424956;',
      '--st-line-strong: #76808f;',
      '--st-text: #f0f2f5;',
      '--st-text-2: #aeb6c5;',
      '--st-text-3: #aeb6c5;',
      '--st-white: #f0f2f5;',
      '--st-brand: #a92132;',
      '--st-brand-hover: #b8283b;',
      '--st-brand-soft: #422b36;',
      '--st-brand-text: #d13b4e;',
      '--st-brand-ink: #ffffff;',
      '--st-accent: #a92132;',
      '--st-accent-ink: #ffffff;',
      '--st-selection: #77a9ff;',
      '--st-selection-soft: #233753;',
      '--st-ok: #9be3bd;',
      '--st-warn: #ffd08a;',
      '--st-danger: #ff9da9;',
      '--st-info: #77a9ff;',
      '--st-draft: #aeb6c5;',
      '--st-staff: #ffd08a;',
      '--st-published: #9be3bd;',
    ]
    for (const token of requiredTokens) {
      expect(css).toContain(token)
    }
    // Must never define unscoped :root or body rules in stand.css (ADR-012/015)
    expect(css).not.toMatch(/(^|\n)\s*(:root|body)\s*\{/)
  })

  it('preserves compact data-white edge attributes across seat selection and reverse flips', async () => {
    const { state, seatButton } = mountGrid({
      compact: true,
      colors: {
        '0,0': '#f8fafc',
        '0,1': '#f8fafc / #dc2626',
      },
    })

    expect(seatButton('A1').dataset.white).toBe('all')
    expect(seatButton('B1').dataset.white).toBe('l')

    // Selecting A1 updates :class without wiping data-white
    state.modelValue = ['0,0']
    await nextTick()
    expect(seatButton('A1').classList.contains('rsg-seat--selected')).toBe(true)
    expect(seatButton('A1').dataset.white).toBe('all')

    // Reversing perspective flips the white edge of dual-hand seat B1
    state.reverse = true
    await nextTick()
    expect(seatButton('B1').dataset.white).toBe('r')

    // Clearing color removes data-white
    state.colors = {}
    await nextTick()
    expect(seatButton('A1').dataset.white).toBeUndefined()
  })
})
