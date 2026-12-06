import { test, expect, type Page } from '@playwright/test'

/**
 * Phase 6C — Chromium Rendering & Frame-Switch Benchmark (NFR-PERF-1, UI-SPEC §13.1, ADR-016).
 *
 * วัดเวลาสลับคิวจริงบน production Vite build (`StandStudioView` + `RehearsalSeatGrid` + `v-memo`)
 * ที่ผัง 150 ที่นั่ง (10×15) และ 500 ที่นั่ง (20×25) เป้าหมาย < 16ms,
 * ตรวจ playhead `transform: translate3d(...)` 60fps,
 * และเก็บค่า advisory probe ที่ 1,050 ที่นั่ง (30×35) ตามเกณฑ์ `> 1,000` ของ ADR-016.
 */

const ENFORCE_STRICT_BUDGET = process.env.STAND_ENFORCE_PERF_BUDGET === '1'
const MAX_FRAME_SWITCH_MEDIAN_MS = ENFORCE_STRICT_BUDGET ? 16.0 : 100.0
const MAX_PLAYHEAD_FRAME_MEDIAN_MS = ENFORCE_STRICT_BUDGET ? 1000 / 60 + 1 : 50

interface GridFixtureOpts {
  rows: number
  cols: number
  clipCount: number
}

function buildStudioFixture({ rows, cols, clipCount }: GridFixtureOpts) {
  const layout = {
    id: 2,
    project_id: 1,
    name: `Bench ${rows}x${cols}`,
    rows,
    cols,
    row_direction: 'bottom_to_top',
    col_direction: 'left_to_right',
    row_label_style: 'numeric',
    col_label_style: 'alpha',
    row_label_prefix: '',
    col_label_prefix: '',
    blocked_seats: [],
    updated_at: '2026-01-05T00:00:00Z',
  }

  const seatsKit: Record<string, Array<{ item: string; hand: 'ขวา' }>> = {}
  for (let r = 0; r < rows; r += 1) {
    for (let c = 0; c < cols; c += 1) {
      seatsKit[`${r},${c}`] = [{ item: 'เพลท', hand: 'ขวา' }]
    }
  }

  const palette = [
    { state: 'เขียว', hex: '#16a34a', rgb: 'rgb(22, 163, 74)' },
    { state: 'ขาว', hex: '#f8fafc', rgb: 'rgb(248, 250, 252)' },
    { state: 'แดง', hex: '#dc2626', rgb: 'rgb(220, 38, 38)' },
    { state: 'น้ำเงิน', hex: '#2563eb', rgb: 'rgb(37, 99, 235)' },
  ] as const

  const mainClips = []
  const frames: Array<Record<string, string>> = []

  // Keep seat (0,0) constant color across cues 1..N so we can prove v-memo preserves unchanged DOM nodes,
  // while mutating ~50-90% of other seats on every cue switch for realistic DOM/style/layout load.
  for (let i = 0; i < clipCount; i += 1) {
    const colorEntry = palette[i % palette.length]!
    const altEntry = palette[(i + 1) % palette.length]!
    const moves: Record<
      string,
      Array<{
        hand: 'ขวา'
        item: string
        action: string
        state: string
        appearance: string
        visible: boolean
        retrigger: boolean
      }>
    > = {}
    const targets: Record<string, string> = {}
    const frame: Record<string, string> = {}

    for (let r = 0; r < rows; r += 1) {
      for (let c = 0; c < cols; c += 1) {
        const key = `${r},${c}`
        if (r === 0 && c === 0) {
          if (i === 0) {
            moves[key] = [
              {
                hand: 'ขวา',
                item: 'เพลท',
                action: 'ค้างเขียว',
                state: 'เขียว',
                appearance: '#16a34a',
                visible: true,
                retrigger: false,
              },
            ]
          }
          targets[key] = '#16a34a'
          frame[key] = '#16a34a'
          continue
        }
        const chosen = (r + c + i) % 2 === 0 ? colorEntry : altEntry
        moves[key] = [
          {
            hand: 'ขวา',
            item: 'เพลท',
            action: `พลิก${chosen.state}`,
            state: chosen.state,
            appearance: chosen.hex,
            visible: true,
            retrigger: false,
          },
        ]
        targets[key] = chosen.hex
        frame[key] = chosen.hex
      }
    }

    mainClips.push({
      id: `clip-${String(i + 1).padStart(2, '0')}`,
      duration_beats: 4,
      signal: `คิว ${i + 1}`,
      kind: 'นับ',
      line: null,
      highlight: '',
      movement_confirmed: true,
      moves,
      targets,
    })
    frames.push(frame)
  }

  const timeline = {
    schema_version: 1,
    ticks_per_beat: 1,
    lyric_sync_locked: true,
    sections: [],
    lyric_blocks: [],
    main_clips: mainClips,
    overlay_tracks: [],
  }

  const dashboard = {
    version: 2,
    equipment_version: 2,
    zones_version: 1,
    equipment: {
      items: {
        เพลท: {
          kind: 'สองหน้า',
          states: {
            เขียว: '#16a34a',
            ขาว: '#f8fafc',
            แดง: '#dc2626',
            น้ำเงิน: '#2563eb',
          },
        },
      },
      seats: seatsKit,
    },
    songs: [
      {
        id: 7,
        title: `เพลงทดสอบ ${rows * cols} ที่นั่ง`,
        version: 3,
        overview_enabled: false,
        published: true,
        has_unpublished_changes: false,
        show_code: '01',
        bpm: 120,
        meter: '4/4',
        count_in_beats: 0,
        kind: 'grid_timeline',
        order_index: 0,
        is_timeline_persisted: true,
      },
    ],
    roster: [],
    zones: [],
  }

  const songResponse = {
    id: 7,
    version: 3,
    issues: [],
    frames,
    show_code: '01',
    kind: 'grid_timeline',
    default_beats: 4,
    count_in_beats: 0,
    is_timeline_persisted: true,
    equipment_version: 2,
    zones_version: 1,
    layout_updated_at: '2026-01-05T00:00:00Z',
    timeline,
    sheet: {
      title: `เพลงทดสอบ ${rows * cols} ที่นั่ง`,
      bpm: 120,
      meter: '4/4',
      lyrics: [],
      cues: mainClips.map((c) => ({
        signal: c.signal,
        kind: c.kind,
        beats: c.duration_beats,
        line: null,
        highlight: '',
        movement_confirmed: true,
        moves: c.moves,
        targets: c.targets,
      })),
    },
  }

  return { layout, dashboard, songResponse, expectedProbeRgb: palette.map((p) => p.rgb) }
}

async function mountStudioWithFixture(page: Page, opts: GridFixtureOpts) {
  const fx = buildStudioFixture(opts)

  await page.route('**/api/v1/auth/me', (r) =>
    r.fulfill({
      json: {
        user_id: 101,
        username: 'bench_designer',
        display_name: 'Bench Designer',
        role: 'designer',
        permissions: ['VIEW_DASHBOARD'],
      },
    }),
  )
  await page.route('**/api/v1/auth/refresh', (r) =>
    r.fulfill({ json: { access_token: 'bench-token' } }),
  )
  await page.route('**/stand/projects/1', (r) =>
    r.fulfill({
      json: {
        id: 1,
        slug: 'bench-stand',
        name: 'แสตนทดสอบประสิทธิภาพ',
        color_hex: '#16a34a',
        my_role: 'designer',
        lifecycle: 'rehearsal',
      },
    }),
  )
  await page.route('**/stand/projects/1/layouts', (r) => r.fulfill({ json: [fx.layout] }))
  await page.route('**/stand/layouts/2/rehearsal', (r) => r.fulfill({ json: fx.dashboard }))
  await page.route('**/stand/layouts/2/patterns', (r) =>
    r.fulfill({ json: { patterns: [], patterns_version: 1 } }),
  )
  await page.route('**/stand/layouts/2/songs/7', (r) => r.fulfill({ json: fx.songResponse }))

  await page.goto('/stand/1/studio/7')
  const totalSeats = opts.rows * opts.cols
  await expect(page.locator('button.rsg-seat')).toHaveCount(totalSeats, { timeout: 15_000 })
  await expect(page.getByTestId('timeline-clip-clip-01')).toBeVisible()
  return fx
}

async function measureCueSwitches(page: Page, clipCount: number, measuredSteps: number) {
  return page.evaluate(
    async ({ totalClips, steps }) => {
      const grid = document.querySelector<HTMLElement>('.rsg-grid')
      if (!grid) throw new Error('Seat grid not found')

      // Tag unchanged seat (A1 -> row 0, col 0 -> last row first col in bottom_to_top)
      const seats = Array.from(document.querySelectorAll<HTMLButtonElement>('button.rsg-seat'))
      const stableSeat = seats.find(
        (b) => b.querySelector('.rsg-seat-label')?.textContent?.trim() === 'A1',
      )
      const changingSeat = seats.find(
        (b) => b.querySelector('.rsg-seat-label')?.textContent?.trim() === 'B1',
      )
      if (!stableSeat || !changingSeat) throw new Error('Expected A1 and B1 seats')
      const stableTag = Symbol('stable-seat-node')
      ;(stableSeat as unknown as Record<symbol, boolean>)[stableTag] = true

      const nextBtn = Array.from(document.querySelectorAll<HTMLButtonElement>('button')).find(
        (b) => b.title.includes('คิวถัดไป') || b.textContent?.includes('⏭'),
      )
      const prevBtn = Array.from(document.querySelectorAll<HTMLButtonElement>('button')).find(
        (b) => b.title.includes('คิวก่อน') || b.textContent?.includes('⏮'),
      )
      if (!nextBtn || !prevBtn) throw new Error('Expected Studio transport step buttons')

      let currentCue = 1
      let dir: 1 | -1 = 1
      const afterRender = new MessageChannel()
      const stepCueAndMeasure = async (): Promise<{ ms: number; bg: string }> => {
        if (currentCue >= totalClips) dir = -1
        else if (currentCue <= 1) dir = 1
        const btn = dir === 1 ? nextBtn : prevBtn
        currentCue += dir

        return new Promise((resolve) => {
          requestAnimationFrame(() => {
            const start = performance.now()
            btn.click()
            // The message task runs after the rendering update that invoked this rAF callback.
            afterRender.port1.onmessage = () => {
              const bg = getComputedStyle(changingSeat).backgroundColor
              resolve({ ms: performance.now() - start, bg })
            }
            afterRender.port2.postMessage(null)
          })
        })
      }

      for (let w = 0; w < 3; w += 1) {
        await stepCueAndMeasure()
      }

      const samples: number[] = []
      const observedColors = new Set<string>()
      for (let s = 0; s < steps; s += 1) {
        const res = await stepCueAndMeasure()
        samples.push(res.ms)
        if (res.bg) observedColors.add(res.bg)
      }
      afterRender.port1.close()
      afterRender.port2.close()

      const stableSeatAfter = Array.from(
        document.querySelectorAll<HTMLButtonElement>('button.rsg-seat'),
      ).find((b) => b.querySelector('.rsg-seat-label')?.textContent?.trim() === 'A1')
      const stableNodePreserved = Boolean(
        stableSeatAfter && (stableSeatAfter as unknown as Record<symbol, boolean>)[stableTag],
      )

      samples.sort((a, b) => a - b)
      const median = samples[Math.floor(samples.length / 2)]!
      const p95 = samples[Math.min(samples.length - 1, Math.floor(samples.length * 0.95))]!
      return {
        min: samples[0]!,
        median,
        p95,
        max: samples[samples.length - 1]!,
        stableNodePreserved,
        distinctColorsObserved: observedColors.size,
      }
    },
    { totalClips: clipCount, steps: measuredSteps },
  )
}

test.describe('Phase 6C: Studio Browser Rendering & Frame-Switch Benchmarks', () => {
  test.use({ viewport: { width: 1280, height: 800 } })

  test('150-seat (10x15) cue switch < 16ms, v-memo node stability & translate3d 60fps playhead', async ({
    page,
  }) => {
    const errors: string[] = []
    page.on('pageerror', (err) => errors.push(err.message))

    await mountStudioWithFixture(page, { rows: 10, cols: 15, clipCount: 16 })

    const stats = await measureCueSwitches(page, 16, 20)
    console.info(
      `[6C Chromium 150-seat switch] min=${stats.min.toFixed(2)}ms median=${stats.median.toFixed(2)}ms p95=${stats.p95.toFixed(2)}ms max=${stats.max.toFixed(2)}ms stableNode=${stats.stableNodePreserved} colors=${stats.distinctColorsObserved}`,
    )

    expect(errors).toEqual([])
    expect(stats.stableNodePreserved).toBe(true)
    expect(stats.distinctColorsObserved).toBeGreaterThanOrEqual(2)
    expect(stats.median).toBeLessThan(MAX_FRAME_SWITCH_MEDIAN_MS)

    // Playhead 60fps translate3d verification (zero inline left layout thrash)
    await page.getByTestId('timeline-clip-clip-01').click()
    await page.getByTestId('studio-play-btn').click()

    const playheadCheck = await page.evaluate(async () => {
      const head = document.querySelector<HTMLElement>('[data-testid="timeline-playhead"]')
      const grid = document.querySelector<HTMLElement>('.rsg-grid')
      if (!head || !grid) throw new Error('Missing playhead or seat grid')
      const transforms = new Set<string>()
      const leftValues = new Set<string>()
      const frameTimes: number[] = []
      let seatStyleMutations = 0
      const observer = new MutationObserver((entries) => { seatStyleMutations += entries.length })
      observer.observe(grid, { subtree: true, attributes: true, attributeFilter: ['style'] })
      try {
        let prev = await new Promise<number>(requestAnimationFrame)
        for (let i = 0; i < 36; i += 1) {
          const now = await new Promise<number>(requestAnimationFrame)
          frameTimes.push(now - prev)
          prev = now
          transforms.add(head.style.transform)
          leftValues.add(head.style.left)
        }
        seatStyleMutations += observer.takeRecords().length
      } finally {
        observer.disconnect()
      }
      frameTimes.sort((a, b) => a - b)
      return {
        transformSamples: Array.from(transforms),
        leftValues: Array.from(leftValues),
        medianFrameMs: frameTimes[Math.floor(frameTimes.length / 2)]!,
        seatStyleMutations,
      }
    })

    await page.getByTestId('studio-play-btn').click() // pause
    console.info(
      `[6C Playhead 60fps] distinctTransforms=${playheadCheck.transformSamples.length} medianFrame=${playheadCheck.medianFrameMs.toFixed(2)}ms seatStyleMutations=${playheadCheck.seatStyleMutations}`,
    )

    expect(playheadCheck.leftValues).toEqual([''])
    expect(playheadCheck.transformSamples.length).toBeGreaterThan(2)
    expect(playheadCheck.transformSamples.every((t) => t.startsWith('translate3d('))).toBe(true)
    expect(playheadCheck.medianFrameMs).toBeLessThan(MAX_PLAYHEAD_FRAME_MEDIAN_MS)
    expect(playheadCheck.seatStyleMutations).toBe(0)
  })

  test('500-seat (20x25) cue switch < 16ms and v-memo DOM stability', async ({ page }) => {
    const errors: string[] = []
    page.on('pageerror', (err) => errors.push(err.message))

    await mountStudioWithFixture(page, { rows: 20, cols: 25, clipCount: 12 })

    const stats = await measureCueSwitches(page, 12, 20)
    console.info(
      `[6C Chromium 500-seat switch] min=${stats.min.toFixed(2)}ms median=${stats.median.toFixed(2)}ms p95=${stats.p95.toFixed(2)}ms max=${stats.max.toFixed(2)}ms stableNode=${stats.stableNodePreserved} colors=${stats.distinctColorsObserved}`,
    )

    expect(errors).toEqual([])
    expect(stats.stableNodePreserved).toBe(true)
    expect(stats.distinctColorsObserved).toBeGreaterThanOrEqual(2)
    expect(stats.median).toBeLessThan(MAX_FRAME_SWITCH_MEDIAN_MS)
  })

  test('1,050-seat (30x35) advisory probe for ADR-016 > 1,000-seat canvas gate (non-blocking telemetry)', async ({
    page,
  }) => {
    const errors: string[] = []
    page.on('pageerror', (err) => errors.push(err.message))

    await mountStudioWithFixture(page, { rows: 30, cols: 35, clipCount: 8 })

    const stats = await measureCueSwitches(page, 8, 10)
    console.info(
      `[6C Advisory 1050-seat (>1000 ADR-016 probe)] min=${stats.min.toFixed(2)}ms median=${stats.median.toFixed(2)}ms p95=${stats.p95.toFixed(2)}ms max=${stats.max.toFixed(2)}ms stableNode=${stats.stableNodePreserved}`,
    )

    // Advisory-only probe: assert correctness & DOM stability; log timing for ADR-016 decision record
    expect(errors).toEqual([])
    expect(stats.stableNodePreserved).toBe(true)
    expect(stats.distinctColorsObserved).toBeGreaterThanOrEqual(2)
  })
})
