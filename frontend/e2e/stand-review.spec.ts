import { test, expect } from '@playwright/test'
import { mockPublicApi, authUser } from './fixtures'

test('นักเรียนเปิดใบเพลงรายที่นั่งและเดินคิวที่ใช้ภาพเดิม', async ({ page }) => {
  await mockPublicApi(page)
  const user = { ...authUser, role: 'student', is_admin: false, permissions: [] }
  await page.route('**/auth/refresh', (r) =>
    r.fulfill({ json: { access_token: 'e2e-token', user } }),
  )
  await page.route('**/auth/me', (r) => r.fulfill({ json: user }))
  const move = { hand: 'ขวา', item: 'เพลท', action: 'พลิก', state: 'หน้า' }
  await page.route('**/stand/review/green', (r) =>
    r.fulfill({
      json: {
        name: 'แสตนเขียว',
        seats: { 1: 'A1' },
        songs: [{ id: 1, title: 'ขึ้นมือ G', layout_id: 1, overview_enabled: false }],
      },
    }),
  )
  await page.route('**/stand/review/green/1', (r) =>
    r.fulfill({
      json: {
        title: 'ขึ้นมือ G',
        bpm: 180,
        meter: '4/4',
        lyrics: ['คำร้อง'],
        cues: [
          {
            kind: 'นับ',
            line: 1,
            signal: 'ฝั่งซ้าย',
            highlight: '',
            beats: 8,
            moves: [move],
            held: [move],
            until: null,
          },
          {
            kind: 'นับ',
            line: 1,
            signal: 'ฝั่งขวา',
            highlight: '',
            beats: 8,
            moves: [],
            held: [move],
            until: null,
          },
        ],
      },
    }),
  )
  await page.goto('/stand/e/green')
  await expect(page.getByText('ที่นั่งของฉัน · A1')).toBeVisible()
  await page.getByLabel('ใบเพลง', { exact: true }).selectOption('1')
  await expect(page.getByRole('heading', { name: 'นับ · ฝั่งซ้าย' })).toBeVisible()
  await page.getByRole('button', { name: 'ถัดไป', exact: true }).click()
  await expect(page.getByRole('heading', { name: 'นับ · ฝั่งขวา' })).toBeVisible()
  await expect(page.getByRole('button', { name: 'ดูภาพทั้งแสตน' })).toHaveCount(0)
})

test('สตาฟสร้างคิวฝั่งซ้ายของพี่และเผยแพร่จากหน้าใบเพลง', async ({ page }) => {
  await mockPublicApi(page)
  const layout = {
    id: 2,
    project_id: 1,
    name: 'Main',
    rows: 1,
    cols: 2,
    row_direction: 'bottom_to_top',
    col_direction: 'left_to_right',
    row_label_style: 'numeric',
    col_label_style: 'alpha',
    row_label_prefix: '',
    col_label_prefix: '',
    blocked_seats: [],
  }
  await page.route('**/stand/projects/1', (r) =>
    r.fulfill({ json: { id: 1, name: 'งานทดสอบ', my_role: 'head', lifecycle: 'rehearsal' } }),
  )
  await page.route('**/stand/projects/1/layouts', (r) => r.fulfill({ json: [layout] }))
  await page.route('**/stand/layouts/2/rehearsal', (r) =>
    r.fulfill({ json: { version: 1, equipment: { items: {}, seats: {} }, songs: [], roster: [] } }),
  )
  let moves: Record<string, unknown> = {}
  let savedSheet: Record<string, unknown> | null = null
  await page.route('**/stand/layouts/2/songs/0', (r) => {
    savedSheet = r.request().postDataJSON().sheet
    moves = (savedSheet as { cues: { moves: Record<string, unknown> }[] }).cues[0]!.moves
    return r.fulfill({ json: { id: 1, version: 1, issues: [], frames: [{}] } })
  })
  await page.route('**/stand/layouts/2/songs/1', (r) =>
    r.fulfill({
      json: {
        id: 1,
        version: 1,
        issues: [],
        frames: [{}],
        show_code: null,
        kind: 'grid_timeline',
        subtitle: null,
        notes: null,
        default_beats: 16,
        count_in_beats: 0,
        is_timeline_persisted: false,
        sheet: savedSheet ?? {
          title: 'ขึ้นมือ',
          bpm: 120,
          meter: '4/4',
          lyrics: [],
          cues: [],
        },
      },
    }),
  )
  await page.route('**/stand/layouts/2/songs/1/publish?version=1', (r) =>
    r.fulfill({ json: { published: true, release_id: 'rel-e2e-1', warnings: [] } }),
  )
  await page.goto('/stand/1/songs')
  await page.getByRole('button', { name: 'ตัวเลือกเพิ่มเติม' }).click()
  await page.getByRole('button', { name: 'สร้างเพลงรูปแบบเดิม' }).click()
  const drawer = page.getByRole('dialog', { name: 'ตัวแก้คิว Legacy' })
  await expect(drawer).toBeVisible()
  await drawer.getByLabel('ชื่อเพลง').fill('ขึ้นมือ')
  await drawer.getByRole('button', { name: 'เพิ่มคิว' }).click()
  await drawer.getByLabel('สัญญาณเริ่ม').fill('ฝั่งซ้าย')
  await drawer.getByRole('button', { name: 'ฝั่งซ้ายของพี่', exact: true }).click()
  await drawer.getByRole('button', { name: 'ใส่ท่าให้ที่เลือก' }).click()
  await drawer.getByRole('button', { name: 'บันทึกและเผยแพร่' }).click()
  await expect(drawer.getByText('เผยแพร่แล้ว')).toBeVisible()
  expect(Object.keys(moves)).toEqual(['0,0'])
})

test('Phase 2 Management UI: แก้ meta (6/8 + count_in), กู้คืนจากถังขยะ และตรวจปุ่ม lifecycle ใน SettingsView', async ({
  page,
}) => {
  await mockPublicApi(page)
  const layout = {
    id: 2,
    project_id: 1,
    name: 'Main',
    rows: 1,
    cols: 2,
    row_direction: 'bottom_to_top',
    col_direction: 'left_to_right',
    row_label_style: 'numeric',
    col_label_style: 'alpha',
    row_label_prefix: '',
    col_label_prefix: '',
    blocked_seats: [],
  }
  await page.route('**/stand/projects/1', (r) =>
    r.fulfill({
      json: { id: 1, slug: 'test-1', name: 'งานทดสอบ', my_role: 'head', lifecycle: 'rehearsal' },
    }),
  )
  await page.route('**/stand/projects/1/layouts', (r) => r.fulfill({ json: [layout] }))
  await page.route('**/stand/layouts/2/rehearsal', (r) =>
    r.fulfill({
      json: {
        version: 1,
        equipment_version: 1,
        zones_version: 1,
        equipment: { items: {}, seats: {} },
        songs: [
          {
            id: 5,
            title: 'เพลงเปิด',
            version: 2,
            overview_enabled: false,
            published: false,
            show_code: '01',
            bpm: 120,
            meter: '4/4',
            count_in_beats: 0,
            kind: 'grid_timeline',
            order_index: 0,
            is_timeline_persisted: false,
          },
        ],
        roster: [],
        zones: [],
      },
    }),
  )
  await page.route('**/stand/layouts/2/songs/5', (r) =>
    r.fulfill({
      json: {
        id: 5,
        version: 2,
        issues: [],
        frames: [{}],
        show_code: '01',
        kind: 'grid_timeline',
        subtitle: null,
        notes: null,
        default_beats: 16,
        count_in_beats: 0,
        is_timeline_persisted: false,
        sheet: { title: 'เพลงเปิด', bpm: 120, meter: '4/4', lyrics: ['วรรคหนึ่ง'], cues: [] },
      },
    }),
  )
  let patchedBody: Record<string, unknown> = {}
  await page.route('**/stand/layouts/2/songs/5/meta', (r) => {
    patchedBody = r.request().postDataJSON()
    return r.fulfill({
      json: {
        id: 5,
        version: 3,
        title: 'เพลงเปิด',
        show_code: patchedBody.show_code,
        kind: 'grid_timeline',
        subtitle: null,
        notes: null,
        bpm: 120,
        meter: patchedBody.meter,
        default_beats: 16,
        count_in_beats: patchedBody.count_in_beats,
        lyrics: ['วรรคหนึ่ง'],
        is_timeline_persisted: false,
      },
    })
  })
  let trashed = [
    { id: 9, show_code: '99', title: 'เพลงในถังขยะ', version: 2, deleted_at: '2026-01-01T10:00:00Z' },
  ]
  await page.route('**/stand/layouts/2/songs/trash', (r) => r.fulfill({ json: trashed }))
  await page.route('**/stand/layouts/2/songs/9/restore', (r) => {
    trashed = []
    return r.fulfill({ json: { restored: true, id: 9, version: 3, status: 'draft' } })
  })

  await page.goto('/stand/1/songs')
  await page.getByLabel('รหัสลำดับโชว์').fill('08')
  await page.getByLabel('สัดส่วนจังหวะ').selectOption('6/8')
  await page.getByLabel('จังหวะนับเข้าก่อนเริ่ม').fill('6')
  await page.getByRole('button', { name: 'บันทึกข้อมูลเพลง' }).click()
  await expect(page.getByRole('status')).toHaveText('บันทึกข้อมูลเพลงและจังหวะแล้ว')
  expect(patchedBody).toMatchObject({ show_code: '08', meter: '6/8', count_in_beats: 6 })

  await page.getByRole('button', { name: 'ถังขยะ', exact: true }).click()
  const trashDialog = page.getByRole('dialog', { name: 'ถังขยะเพลง' })
  await expect(trashDialog.getByText('เพลงในถังขยะ')).toBeVisible()
  await trashDialog.getByRole('button', { name: 'กู้คืน' }).click()
  await expect(trashDialog.getByText('ถังขยะว่างเปล่า')).toBeVisible()

  await page.goto('/stand/1/settings')
  await expect(page.getByRole('button', { name: 'ปิดช่วงทบทวน (ล็อก)' })).toBeVisible()
  await expect(page.getByRole('button', { name: 'กลับไปเตรียมงาน' })).toHaveCount(0)
})


test.describe('Phase 1 Cache Security Prerequisite (SeatReview)', () => {
  const sampleMove = { hand: 'ขวา', item: 'เพลท', action: 'พลิก', state: 'หน้า' }
  const makeHome = (seat: string, title = 'ขึ้นมือ G') => ({
    name: 'แสตนเขียว',
    seats: { 1: seat },
    songs: [{ id: 1, title, layout_id: 1, overview_enabled: true }],
  })
  const makeSong = (title = 'ขึ้นมือ G') => ({
    title,
    bpm: 120,
    meter: '4/4',
    lyrics: ['คำร้อง'],
    cues: [
      {
        kind: 'นับ',
        line: 1,
        signal: 'ฝั่งซ้าย',
        highlight: '',
        beats: 4,
        moves: [sampleMove],
        held: [sampleMove],
        until: null,
      },
      {
        kind: 'นับ',
        line: 1,
        signal: 'ฝั่งขวา',
        highlight: '',
        beats: 4,
        moves: [],
        held: [sampleMove],
        until: null,
      },
    ],
  })

  test('ล้างคีย์ stand:review:v1:* เก่าและแยกแคชตาม userId บนเครื่องใช้ร่วมกัน', async ({
    page,
  }) => {
    await mockPublicApi(page)
    let activeUser = { ...authUser, id: 101, role: 'student', is_admin: false, permissions: [] }
    await page.route('**/auth/refresh', (r) =>
      r.fulfill({ json: { access_token: `tok-${activeUser.id}`, user: activeUser } }),
    )
    await page.route('**/auth/me', (r) => r.fulfill({ json: activeUser }))
    await page.route('**/stand/review/green', (r) =>
      r.fulfill({ json: makeHome(activeUser.id === 101 ? 'A1' : 'B2') }),
    )
    await page.route('**/stand/review/green/1', (r) =>
      r.fulfill({ json: makeSong(activeUser.id === 101 ? 'เพลงของคนที่ 1' : 'เพลงของคนที่ 2') }),
    )

    // Pre-seed legacy v1 key before load
    await page.addInitScript(() => {
      localStorage.setItem('stand:review:v1:green:home', JSON.stringify({ savedAt: 1, value: {} }))
    })

    await page.goto('/stand/e/green')
    await expect(page.getByText('ที่นั่งของฉัน · A1')).toBeVisible()
    await page.getByLabel('ใบเพลง', { exact: true }).selectOption('1')
    await expect(page.getByRole('heading', { name: 'เพลงของคนที่ 1' })).toBeVisible()

    const keysAfterU1 = await page.evaluate(() => Object.keys(localStorage))
    expect(keysAfterU1.some((k) => k.startsWith('stand:review:v1:'))).toBe(false)
    expect(keysAfterU1).toContain('stand:review:v2:u101:green:home')
    expect(keysAfterU1).toContain('stand:review:v2:u101:green:song:1')

    // Shared-device switch to User 202 (reload triggers bootstrap -> setUser(202))
    activeUser = { ...authUser, id: 202, role: 'student', is_admin: false, permissions: [] }
    await page.reload()
    await expect(page.getByText('ที่นั่งของฉัน · B2')).toBeVisible()

    const keysAfterU2 = await page.evaluate(() => Object.keys(localStorage))
    expect(keysAfterU2.some((k) => k.includes(':u101:'))).toBe(false)
    expect(keysAfterU2).toContain('stand:review:v2:u202:green:home')
  })

  test('ได้รับ 403 lockdown ระหว่างเปิดแท็บค้าง → ล้างแคช, ล้าง UI/overview และหยุด playback ทันที', async ({
    page,
  }) => {
    await mockPublicApi(page)
    const user = { ...authUser, id: 303, role: 'student', is_admin: false, permissions: [] }
    await page.route('**/auth/refresh', (r) =>
      r.fulfill({ json: { access_token: 'tok-303', user } }),
    )
    await page.route('**/auth/me', (r) => r.fulfill({ json: user }))

    let locked = false
    await page.route('**/stand/review/green', (r) => {
      if (locked) {
        return r.fulfill({
          status: 403,
          json: { detail: { code: 'ERR-STAND-FORBIDDEN', message: 'งานอยู่ในสถานะล็อก' } },
        })
      }
      return r.fulfill({ json: makeHome('A1') })
    })
    await page.route('**/stand/review/green/1?overview=true', (r) =>
      r.fulfill({
        json: {
          release_id: '11111111-1111-4111-8111-111111111111',
          published_version: 1,
          rows: 1,
          cols: 2,
          row_direction: 'bottom_to_top',
          col_direction: 'left_to_right',
          frames: [{ '0,0': '#00ff00' }, { '0,0': '#00ff00' }],
          my_seat: '0,0',
        },
      }),
    )
    await page.route('**/stand/review/green/1', (r) => r.fulfill({ json: makeSong() }))

    await page.goto('/stand/e/green')
    await page.getByLabel('ใบเพลง', { exact: true }).selectOption('1')
    await expect(page.getByRole('heading', { name: 'นับ · ฝั่งซ้าย' })).toBeVisible()
    await page.getByRole('button', { name: 'ดูภาพทั้งแสตน' }).click()
    await expect(page.getByText('ภาพรวมทั้งแสตน')).toBeVisible()
    await page.getByRole('button', { name: 'เล่นตามจังหวะ' }).click()
    await expect(page.getByRole('button', { name: 'หยุด' })).toBeVisible()

    // Server switches to lockdown -> trigger online revalidation
    locked = true
    await page.evaluate(() => window.dispatchEvent(new Event('online')))

    await expect(page.getByText('งานอยู่ในสถานะล็อก')).toBeVisible()
    await expect(page.getByRole('heading', { name: 'นับ · ฝั่งซ้าย' })).toHaveCount(0)
    await expect(page.getByText('ภาพรวมทั้งแสตน')).toHaveCount(0)
    const remainingKeys = await page.evaluate(() =>
      Object.keys(localStorage).filter((k) => k.startsWith('stand:review:v2:u303:green:')),
    )
    expect(remainingKeys).toEqual([])
  })

  test('แคชหมดอายุ 12h ขณะเปิดแท็บค้าง → ล้างข้อมูลและหยุด playback', async ({ page }) => {
    await page.clock.install({ time: new Date('2026-12-05T08:00:00Z') })
    await mockPublicApi(page)
    const user = { ...authUser, id: 404, role: 'student', is_admin: false, permissions: [] }
    await page.route('**/auth/refresh', (r) =>
      r.fulfill({ json: { access_token: 'tok-404', user } }),
    )
    await page.route('**/auth/me', (r) => r.fulfill({ json: user }))
    await page.route('**/stand/review/green', (r) => r.fulfill({ json: makeHome('A1') }))
    await page.route('**/stand/review/green/1', (r) => r.fulfill({ json: makeSong() }))

    await page.goto('/stand/e/green')
    await page.getByLabel('ใบเพลง', { exact: true }).selectOption('1')
    await expect(page.getByRole('heading', { name: 'นับ · ฝั่งซ้าย' })).toBeVisible()

    // Go offline so 60s revalidation won't refresh TTL, then jump past 12h
    await page.context().setOffline(true)
    await page.clock.fastForward(12 * 60 * 60 * 1000 + 30_000)

    await expect(page.getByText('ข้อมูลที่บันทึกไว้หมดอายุแล้ว')).toBeVisible()
    await expect(page.getByRole('heading', { name: 'นับ · ฝั่งซ้าย' })).toHaveCount(0)
    const remaining = await page.evaluate(() =>
      Object.keys(localStorage).filter((k) => k.startsWith('stand:review:v2:u404:green:')),
    )
    expect(remaining).toEqual([])
    await page.context().setOffline(false)
  })

  test('ทิ้ง delayed in-flight response เมื่อเปลี่ยนเพลงหรือสลับหน้าก่อนผลตอบกลับ', async ({
    page,
  }) => {
    await mockPublicApi(page)
    const user = { ...authUser, id: 505, role: 'student', is_admin: false, permissions: [] }
    await page.route('**/auth/refresh', (r) =>
      r.fulfill({ json: { access_token: 'tok-505', user } }),
    )
    await page.route('**/auth/me', (r) => r.fulfill({ json: user }))
    await page.route('**/stand/review/green', (r) =>
      r.fulfill({
        json: {
          name: 'แสตนเขียว',
          seats: { 1: 'A1' },
          songs: [
            { id: 1, title: 'เพลงช้า', layout_id: 1, overview_enabled: false },
            { id: 2, title: 'เพลงเร็ว', layout_id: 1, overview_enabled: false },
          ],
        },
      }),
    )

    let releaseSlowSong!: () => void
    const slowSongPromise = new Promise<void>((resolve) => {
      releaseSlowSong = resolve
    })
    await page.route('**/stand/review/green/1', async (r) => {
      await slowSongPromise
      await r.fulfill({ json: makeSong('เพลงช้า') })
    })
    await page.route('**/stand/review/green/2', (r) => r.fulfill({ json: makeSong('เพลงเร็ว') }))

    await page.goto('/stand/e/green')
    await page.getByLabel('ใบเพลง', { exact: true }).selectOption('1')
    // Switch to song 2 BEFORE song 1 responds
    await page.getByLabel('ใบเพลง', { exact: true }).selectOption('2')
    await expect(page.getByRole('heading', { name: 'เพลงเร็ว' })).toBeVisible()

    // Now let slow song 1 response arrive -> must be discarded!
    const slowRespPromise = page.waitForResponse('**/stand/review/green/1')
    releaseSlowSong()
    await slowRespPromise
    await expect(page.getByRole('heading', { name: 'เพลงเร็ว' })).toBeVisible()
    await expect(page.getByRole('heading', { name: 'เพลงช้า' })).toHaveCount(0)
    const leakedSong1 = await page.evaluate(() =>
      localStorage.getItem('stand:review:v2:u505:green:song:1'),
    )
    expect(leakedSong1).toBeNull()
  })

  test('refresh with a different account never replays the selected song', async ({ page }) => {
    await mockPublicApi(page)
    const first = { ...authUser, id: 601, role: 'student', is_admin: false, permissions: [] }
    const second = { ...first, id: 602 }
    let active = first
    const secondRequests: string[] = []
    await page.route('**/auth/refresh', (r) =>
      r.fulfill({ json: { access_token: `token-${active.id}`, user: active } }),
    )
    await page.route('**/stand/review/green', (r) => r.fulfill({
      json: makeHome(r.request().headers().authorization === 'Bearer token-602' ? 'B1' : 'A1'),
    }))
    await page.route('**/stand/review/green/1', (r) => {
      const bearer = r.request().headers().authorization!
      if (active === second && bearer === 'Bearer token-601') {
        return r.fulfill({ status: 401, json: { detail: 'Expired session' } })
      }
      if (bearer === 'Bearer token-602') secondRequests.push(bearer)
      return r.fulfill({ json: makeSong(bearer === 'Bearer token-602' ? 'Second song' : 'First song') })
    })

    await page.goto('/stand/e/green')
    const chooser = page.getByLabel('ใบเพลง', { exact: true })
    await chooser.selectOption('1')
    await expect(page.getByRole('heading', { name: 'First song' })).toBeVisible()
    active = second
    await page.getByRole('button', { name: 'โหลดล่าสุด' }).click()
    await expect(page.getByText('ที่นั่งของฉัน · B1')).toBeVisible()
    await expect(page.getByRole('heading', { name: 'First song' })).toHaveCount(0)
    expect(secondRequests).toEqual([])
    const keys = await page.evaluate(() => Object.keys(localStorage))
    expect(keys.some((key) => key.startsWith('stand:review:v2:u601:'))).toBe(false)
    await chooser.selectOption('1')
    await expect(page.getByRole('heading', { name: 'Second song' })).toBeVisible()
    expect(secondRequests).toHaveLength(1)
  })

  test('a changed seat and release hide the old sheet while the replacement is pending', async ({ page }) => {
    await mockPublicApi(page)
    const user = { ...authUser, id: 603, role: 'student', is_admin: false, permissions: [] }
    await page.route('**/auth/refresh', (r) =>
      r.fulfill({ json: { access_token: 'seat-token', user } }),
    )
    let moved = false
    let releaseReplacement!: () => void
    const replacement = new Promise<void>((resolve) => { releaseReplacement = resolve })
    await page.route('**/stand/review/green', (r) => {
      const data = makeHome(moved ? 'B1' : 'A1')
      const seatKey = moved ? '0,1' : '0,0'
      const releaseId = moved ? 'new-release' : 'old-release'
      return r.fulfill({ json: {
        ...data, seat_keys: { 1: seatKey },
        songs: [{ ...data.songs[0], release_id: releaseId }],
      } })
    })
    await page.route('**/stand/review/green/1', async (r) => {
      if (moved) await replacement
      return r.fulfill({ json: {
        ...makeSong(moved ? 'New seat sheet' : 'Old seat sheet'),
        layout_id: 1, my_seat_key: moved ? '0,1' : '0,0',
        release_id: moved ? 'new-release' : 'old-release',
      } })
    })
    await page.goto('/stand/e/green')
    await page.getByLabel('ใบเพลง', { exact: true }).selectOption('1')
    await expect(page.getByRole('heading', { name: 'Old seat sheet' })).toBeVisible()
    await page.getByRole('button', { name: 'เล่นตามจังหวะ' }).click()

    moved = true
    const request = page.waitForRequest('**/stand/review/green/1')
    await page.evaluate(() => window.dispatchEvent(new Event('online')))
    await request
    await expect(page.getByText('ที่นั่งของฉัน · B1')).toBeVisible()
    await expect(page.getByRole('heading', { name: 'Old seat sheet' })).toHaveCount(0)
    await expect(page.getByRole('button', { name: 'หยุด' })).toHaveCount(0)
    expect(await page.evaluate(() => localStorage.getItem('stand:review:v2:u603:green:song:1'))).toBeNull()
    releaseReplacement()
    await expect(page.getByRole('heading', { name: 'New seat sheet' })).toBeVisible()
  })

  test('a delayed successful sheet cannot restore state after a terminal denial', async ({ page }) => {
    await mockPublicApi(page)
    const user = { ...authUser, id: 604, role: 'student', is_admin: false, permissions: [] }
    await page.route('**/auth/refresh', (r) =>
      r.fulfill({ json: { access_token: 'revocation-token', user } }),
    )
    let revoked = false
    let releaseSheet!: () => void
    const delayedSheet = new Promise<void>((resolve) => { releaseSheet = resolve })
    await page.route('**/stand/review/green', (r) => revoked
      ? r.fulfill({ status: 403, json: { detail: 'Review revoked' } })
      : r.fulfill({ json: makeHome('A1') }),
    )
    await page.route('**/stand/review/green/1', async (r) => {
      await delayedSheet
      return r.fulfill({ json: makeSong('Revoked sheet') })
    })
    await page.goto('/stand/e/green')
    const request = page.waitForRequest('**/stand/review/green/1')
    await page.getByLabel('ใบเพลง', { exact: true }).selectOption('1')
    await request
    revoked = true
    await page.evaluate(() => window.dispatchEvent(new Event('online')))
    await expect(page.getByRole('status')).toHaveText('Review revoked')

    const response = page.waitForResponse('**/stand/review/green/1')
    releaseSheet()
    await (await response).finished()
    await page.evaluate(() => new Promise<void>((resolve) => {
      requestAnimationFrame(() => requestAnimationFrame(() => resolve()))
    }))
    await expect(page.getByRole('heading', { name: 'Revoked sheet' })).toHaveCount(0)
    expect(await page.evaluate(() => Object.keys(localStorage).filter((k) => k.startsWith('stand:review:')))).toEqual([])
  })

  test('a successful home refresh does not renew an unavailable sheet', async ({ page }) => {
    await page.clock.install({ time: new Date('2026-12-05T08:00:00Z') })
    await mockPublicApi(page)
    const user = { ...authUser, id: 605, role: 'student', is_admin: false, permissions: [] }
    await page.route('**/auth/refresh', (r) =>
      r.fulfill({ json: { access_token: 'expiry-token', user } }),
    )
    let available = true
    await page.route('**/stand/review/green', (r) => r.fulfill({ json: makeHome('A1') }))
    await page.route('**/stand/review/green/1', (r) => available
      ? r.fulfill({ json: makeSong('Original sheet') })
      : r.fulfill({ status: 503, json: { detail: 'Sheet unavailable' } }),
    )
    await page.goto('/stand/e/green')
    await page.getByLabel('ใบเพลง', { exact: true }).selectOption('1')
    const original = page.getByRole('heading', { name: 'Original sheet' })
    await expect(original).toBeVisible()

    available = false
    const refresh = page.waitForResponse((r) => r.url().endsWith('/stand/review/green/1') && r.status() === 503)
    await page.clock.fastForward(11 * 60 * 60 * 1000)
    await refresh
    await expect(original).toBeVisible()
    await page.context().setOffline(true)
    await page.clock.fastForward(61 * 60 * 1000)
    await expect(original).toHaveCount(0)
    expect(await page.evaluate(() => localStorage.getItem('stand:review:v2:u605:green:song:1'))).toBeNull()
  })
})

test.describe('Phase 3 Stand Studio MVP (Mocked E2E)', () => {
  const studioLayout = {
    id: 2,
    project_id: 1,
    name: 'Main',
    rows: 1,
    cols: 2,
    row_direction: 'bottom_to_top',
    col_direction: 'left_to_right',
    row_label_style: 'numeric',
    col_label_style: 'alpha',
    row_label_prefix: '',
    col_label_prefix: '',
    blocked_seats: [],
    updated_at: '2026-01-05T00:00:00Z',
  }

  const baseDashboard = {
    version: 2,
    equipment_version: 2,
    zones_version: 1,
    equipment: {
      items: {
        เพลท: { kind: 'หน้าเดียว', states: { แดง: '#ef4444' } },
      },
      seats: {
        '0,0': [{ item: 'เพลท', hand: 'ซ้าย' }],
      },
    },
    songs: [
      {
        id: 7,
        title: 'เพลงเปิดสนาม',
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
        is_timeline_persisted: false,
      },
      {
        id: 8,
        title: 'เพลง Legacy เกินเพดาน',
        version: 1,
        overview_enabled: false,
        published: false,
        has_unpublished_changes: false,
        show_code: '02',
        bpm: 120,
        meter: '4/4',
        count_in_beats: 0,
        kind: 'grid_timeline',
        order_index: 1,
        is_timeline_persisted: false,
      },
    ],
    roster: [],
    zones: [{ id: 1, name: 'แถวหน้า', color_hex: '#3b82f6', cells: [{ row: 0, col: 0 }] }],
  }

  const hydratedTimeline = {
    schema_version: 1,
    ticks_per_beat: 1,
    lyric_sync_locked: true,
    sections: [],
    lyric_blocks: [],
    main_clips: [
      {
        id: 'clip-1',
        duration_beats: 8,
        signal: 'นับ 1-8',
        kind: 'นับ',
        line: null,
        highlight: '',
        movement_confirmed: true,
        moves: {
          '0,0': [
            {
              hand: 'ซ้าย',
              item: 'เพลท',
              action: 'ยก',
              state: 'แดง',
              appearance: '#ef4444',
              visible: true,
              retrigger: false,
            },
          ],
        },
        targets: {},
      },
    ],
    overlay_tracks: [],
  }

  test('เปิดจาก Songbook → Split ✂ (ไม่สั่งท่าซ้ำ) → Quick Step Table → Undo/Redo → บันทึกและเผยแพร่', async ({
    page,
  }) => {
    await mockPublicApi(page)
    await page.route('**/stand/projects/1', (r) =>
      r.fulfill({
        json: {
          id: 1,
          slug: 'studio-e2e',
          name: 'แสตนทดสอบ',
          color_hex: '#e11d48',
          my_role: 'head',
          lifecycle: 'rehearsal',
        },
      }),
    )
    await page.route('**/stand/projects/1/layouts', (r) => r.fulfill({ json: [studioLayout] }))
    await page.route('**/stand/layouts/2/rehearsal', (r) => r.fulfill({ json: baseDashboard }))
    await page.route('**/stand/layouts/2/patterns', (r) =>
      r.fulfill({ json: { patterns: [], patterns_version: 1 } }),
    )

    let savedPayload: Record<string, unknown> | null = null
    let publishUrl = ''

    await page.route('**/stand/layouts/2/songs/7', (r) => {
      if (r.request().method() === 'PUT') {
        savedPayload = r.request().postDataJSON() as Record<string, unknown>
        return r.fulfill({
          json: {
            id: 7,
            version: 4,
            issues: [],
            frames: [{ '0,0': '#ef4444' }, { '0,0': '#ef4444' }],
            is_timeline_persisted: true,
            equipment_version: 2,
            zones_version: 1,
            layout_updated_at: '2026-01-05T00:00:00Z',
            timeline: savedPayload.timeline,
            sheet: savedPayload.sheet,
          },
        })
      }
      return r.fulfill({
        json: {
          id: 7,
          version: 3,
          issues: [],
          frames: [{ '0,0': '#ef4444' }],
          show_code: '01',
          kind: 'grid_timeline',
          default_beats: 8,
          count_in_beats: 0,
          is_timeline_persisted: false,
          timeline_upgrade_blocker: null,
          equipment_version: 2,
          zones_version: 1,
          layout_updated_at: '2026-01-05T00:00:00Z',
          timeline: hydratedTimeline,
          sheet: {
            title: 'เพลงเปิดสนาม',
            bpm: 120,
            meter: '4/4',
            lyrics: ['เฮ้ เฮ้'],
            cues: [{ signal: 'นับ 1-8', kind: 'นับ', beats: 8, line: null, highlight: '', moves: {}, targets: {} }],
          },
        },
      })
    })

    await page.route('**/stand/layouts/2/songs/7/publish**', (r) => {
      publishUrl = r.request().url()
      return r.fulfill({ json: { published: true, release_id: 'rel-studio-1', warnings: [] } })
    })

    await page.goto('/stand/1/songs')
    await page.getByRole('button', { name: 'ออกแบบท่าเชียร์' }).first().click()

    await expect(page).toHaveURL(/\/stand\/1\/studio\/7\?layout=2/)
    await expect(page.locator('.stand-root .stand-studio-dark')).toBeVisible()
    await expect(page.getByTestId('hydrated-legacy-banner')).toBeVisible()

    // Split clip at midpoint -> second clip must not repeat moves
    await page.getByTestId('timeline-split-clip').click()

    // Switch to Quick Step Table -> verify 2 rows and edit first row signal
    await page.getByTestId('timeline-mode-table').click()
    await expect(page.getByTestId('timeline-quick-table')).toBeVisible()
    const firstSignalInput = page.getByTestId('quick-table-signal-clip-1')
    await firstSignalInput.fill('สัญญาณใหม่')
    await expect(firstSignalInput).toHaveValue('สัญญาณใหม่')

    // Undo restores prior signal, Redo reapplies it
    await page.getByTestId('studio-undo-btn').click()
    await expect(firstSignalInput).toHaveValue('นับ 1-8')
    await page.getByTestId('studio-redo-btn').click()
    await expect(firstSignalInput).toHaveValue('สัญญาณใหม่')

    // Save draft -> PUT sends timeline + empty sheet.cues + split clip has empty moves
    await page.getByTestId('studio-save-btn').click()
    await expect(page.getByTestId('studio-save-status')).toContainText('บันทึกแล้ว v4')
    expect(savedPayload).not.toBeNull()
    const sheet = savedPayload!.sheet as { cues: unknown[] }
    const timeline = savedPayload!.timeline as {
      schema_version: number
      main_clips: Array<{ signal: string; moves: Record<string, unknown> }>
    }
    expect(sheet.cues).toEqual([])
    expect(timeline.schema_version).toBe(1)
    expect(timeline.main_clips).toHaveLength(2)
    expect(timeline.main_clips[0]!.signal).toBe('สัญญาณใหม่')
    expect(timeline.main_clips[1]!.moves).toEqual({})

    // Publish draft -> POST sends version + 3 dependency revisions
    await page.getByTestId('studio-publish-btn').click()
    await expect(page.getByText('เผยแพร่แล้ว')).toBeVisible()
    const parsedUrl = new URL(publishUrl)
    expect(parsedUrl.searchParams.get('version')).toBe('4')
    expect(parsedUrl.searchParams.get('equipment_version')).toBe('2')
    expect(parsedUrl.searchParams.get('zones_version')).toBe('1')
    expect(parsedUrl.searchParams.get('layout_updated_at')).toBe('2026-01-05T00:00:00Z')
  })

  test('Crash-Recovery แจ้งเตือน dependency drift และกู้คืนร่างจาก localStorage ได้', async ({
    page,
  }) => {
    await mockPublicApi(page)
    await page.route('**/stand/projects/1', (r) =>
      r.fulfill({ json: { id: 1, slug: 'studio-e2e', name: 'แสตนทดสอบ', my_role: 'head', lifecycle: 'rehearsal' } }),
    )
    await page.route('**/stand/projects/1/layouts', (r) => r.fulfill({ json: [studioLayout] }))
    await page.route('**/stand/layouts/2/rehearsal', (r) => r.fulfill({ json: baseDashboard }))
    await page.route('**/stand/layouts/2/patterns', (r) =>
      r.fulfill({ json: { patterns: [], patterns_version: 1 } }),
    )
    await page.route('**/stand/layouts/2/songs/7', (r) =>
      r.fulfill({
        json: {
          id: 7,
          version: 3,
          issues: [],
          frames: [{}],
          is_timeline_persisted: true,
          equipment_version: 2,
          zones_version: 1,
          layout_updated_at: '2026-01-05T00:00:00Z',
          timeline: hydratedTimeline,
          sheet: { title: 'เพลงเปิดสนาม', bpm: 120, meter: '4/4', lyrics: [], cues: [] },
        },
      }),
    )

    await page.addInitScript(
      ({ userId, timeline }) => {
        localStorage.setItem('stand:active-user-id', String(userId))
        localStorage.setItem(
          `stand:studio:draft:v1:u${userId}:s7`,
          JSON.stringify({
            savedAt: Date.now(),
            expiresAt: Date.now() + 12 * 60 * 60 * 1000,
            userId,
            projectId: 1,
            layoutId: 2,
            songId: 7,
            baseSongVersion: 3,
            baseEquipmentVersion: 1,
            baseZonesVersion: 1,
            title: 'ร่างกู้คืน Studio',
            bpm: 128,
            meter: '4/4',
            countInBeats: 0,
            lyrics: [],
            timeline,
          }),
        )
      },
      { userId: authUser.id, timeline: hydratedTimeline },
    )

    await page.goto('/stand/1/studio/7?layout=2')
    const recoveryBanner = page.getByTestId('crash-recovery-banner')
    await expect(recoveryBanner).toBeVisible()
    await expect(recoveryBanner).toContainText('อุปกรณ์เปลี่ยนจาก v1 เป็น v2')

    await page.getByTestId('apply-recovery-btn').click()
    await expect(recoveryBanner).toHaveCount(0)
    await expect(page.getByTestId('studio-title-input')).toHaveValue('ร่างกู้คืน Studio')
    await expect(page.getByTestId('conflict-drift-banner')).toBeVisible()
  })

  test('Oversized Legacy Banner ปิดการบันทึกและพาไปเปิด LegacyCueSheetDrawer บน SongbookView', async ({
    page,
  }) => {
    await mockPublicApi(page)
    await page.route('**/stand/projects/1', (r) =>
      r.fulfill({ json: { id: 1, slug: 'studio-e2e', name: 'แสตนทดสอบ', my_role: 'head', lifecycle: 'rehearsal' } }),
    )
    await page.route('**/stand/projects/1/layouts', (r) => r.fulfill({ json: [studioLayout] }))
    await page.route('**/stand/layouts/2/rehearsal', (r) => r.fulfill({ json: baseDashboard }))
    await page.route('**/stand/layouts/2/patterns', (r) =>
      r.fulfill({ json: { patterns: [], patterns_version: 1 } }),
    )
    await page.route('**/stand/layouts/2/songs/8', (r) =>
      r.fulfill({
        json: {
          id: 8,
          version: 1,
          issues: [],
          frames: [{}],
          is_timeline_persisted: false,
          timeline: null,
          timeline_upgrade_blocker: {
            code: 'ERR-STAND-TIMELINE-LIMIT-EXCEEDED',
            message: 'เพลงมี 260 คิว เกินเพดาน 256 คลิปของ Studio v1',
          },
          sheet: {
            title: 'เพลง Legacy เกินเพดาน',
            bpm: 120,
            meter: '4/4',
            lyrics: [],
            cues: [{ signal: 'คิวแรก Legacy', kind: 'นับ', beats: 4, line: null, highlight: '', moves: {}, targets: {} }],
          },
        },
      }),
    )

    await page.goto('/stand/1/studio/8?layout=2')
    await expect(page.getByTestId('oversized-legacy-banner')).toBeVisible()
    await expect(page.getByTestId('oversized-legacy-banner')).toContainText('เกินเพดาน 256 คลิป')
    await expect(page.getByTestId('studio-save-btn')).toBeDisabled()
    await expect(page.getByTestId('studio-publish-btn')).toBeDisabled()

    await page.getByTestId('goto-legacy-drawer-btn').click()
    await expect(page).toHaveURL(/\/stand\/1\/songs/)
    const drawer = page.getByRole('dialog', { name: 'ตัวแก้คิว Legacy' })
    await expect(drawer).toBeVisible()
    await expect(drawer.getByLabel('สัญญาณเริ่ม')).toHaveValue('คิวแรก Legacy')
  })
})

test.describe('Phase 4 Advanced Studio Features (Mocked E2E)', () => {
  test.use({ viewport: { width: 1280, height: 800 } })

  const studioLayout = {
    id: 2,
    project_id: 1,
    name: 'Main',
    rows: 2,
    cols: 3,
    row_direction: 'bottom_to_top',
    col_direction: 'left_to_right',
    row_label_style: 'numeric',
    col_label_style: 'alpha',
    row_label_prefix: '',
    col_label_prefix: '',
    seat_aspect_ratio: 1,
    blocked_seats: [],
    updated_at: '2026-01-05T00:00:00Z',
  }

  const phase4Dashboard = {
    version: 3,
    equipment_version: 3,
    zones_version: 2,
    equipment: {
      items: {
        เพลท: { kind: 'หน้าเดียว', states: { แดง: '#ef4444', น้ำเงิน: '#3b82f6' } },
      },
      seats: {
        '0,0': [{ item: 'เพลท', hand: 'ซ้าย' }, { item: 'เพลท', hand: 'ขวา' }],
        '0,1': [{ item: 'เพลท', hand: 'ซ้าย' }, { item: 'เพลท', hand: 'ขวา' }],
        '0,2': [{ item: 'เพลท', hand: 'ซ้าย' }, { item: 'เพลท', hand: 'ขวา' }],
        '1,0': [{ item: 'เพลท', hand: 'ซ้าย' }, { item: 'เพลท', hand: 'ขวา' }],
        '1,1': [{ item: 'เพลท', hand: 'ซ้าย' }, { item: 'เพลท', hand: 'ขวา' }],
        '1,2': [{ item: 'เพลท', hand: 'ซ้าย' }, { item: 'เพลท', hand: 'ขวา' }],
      },
    },
    songs: [
      {
        id: 7,
        title: 'เพลงเฟส 4',
        version: 2,
        overview_enabled: false,
        published: false,
        has_unpublished_changes: false,
        show_code: '04',
        bpm: 120,
        meter: '4/4',
        count_in_beats: 0,
        kind: 'grid_timeline',
        order_index: 0,
        is_timeline_persisted: true,
      },
    ],
    roster: [],
    zones: [
      {
        id: 1,
        name: 'แถวหน้า',
        color_hex: '#3b82f6',
        cells: [
          { row: 0, col: 0 },
          { row: 0, col: 1 },
          { row: 0, col: 2 },
        ],
      },
    ],
  }

  const baseTimeline = {
    schema_version: 1,
    ticks_per_beat: 1,
    lyric_sync_locked: true,
    sections: [],
    lyric_blocks: [],
    main_clips: [
      {
        id: 'clip-1',
        duration_beats: 16,
        signal: 'นับ 1-16',
        kind: 'นับ',
        line: null,
        highlight: '',
        movement_confirmed: true,
        moves: {
          '0,0': [
            {
              hand: 'ซ้าย',
              item: 'เพลท',
              action: 'ยก',
              state: 'แดง',
              appearance: '#ef4444',
              visible: true,
              retrigger: false,
            },
          ],
        },
        targets: {},
      },
    ],
    overlay_tracks: [],
  }

  test('Wave Generator → บล็อกการแบ่งคลิปเวฟ → Bake Wave → แบ่งคลิป retrigger เป็น continuation → บันทึก', async ({
    page,
  }) => {
    await mockPublicApi(page)
    await page.route('**/stand/projects/1', (r) =>
      r.fulfill({
        json: { id: 1, slug: 'studio-p4', name: 'แสตน P4', my_role: 'head', lifecycle: 'rehearsal' },
      }),
    )
    await page.route('**/stand/projects/1/layouts', (r) => r.fulfill({ json: [studioLayout] }))
    await page.route('**/stand/layouts/2/rehearsal', (r) => r.fulfill({ json: phase4Dashboard }))
    await page.route('**/stand/layouts/2/patterns', (r) =>
      r.fulfill({ json: { patterns: [], patterns_version: 1 } }),
    )

    let savedPayload: Record<string, unknown> | null = null
    await page.route('**/stand/layouts/2/songs/7', (r) => {
      if (r.request().method() === 'PUT') {
        savedPayload = r.request().postDataJSON() as Record<string, unknown>
        return r.fulfill({
          json: {
            id: 7,
            version: 3,
            issues: [],
            frames: [{}],
            is_timeline_persisted: true,
            equipment_version: 3,
            zones_version: 2,
            layout_updated_at: '2026-01-05T00:00:00Z',
            timeline: savedPayload.timeline,
            sheet: savedPayload.sheet,
          },
        })
      }
      return r.fulfill({
        json: {
          id: 7,
          version: 2,
          issues: [],
          frames: [{}],
          show_code: '04',
          kind: 'grid_timeline',
          default_beats: 16,
          count_in_beats: 0,
          is_timeline_persisted: true,
          timeline_upgrade_blocker: null,
          equipment_version: 3,
          zones_version: 2,
          layout_updated_at: '2026-01-05T00:00:00Z',
          timeline: baseTimeline,
          sheet: { title: 'เพลงเฟส 4', bpm: 120, meter: '4/4', lyrics: ['เฮ้'], cues: [] },
        },
      })
    })

    await page.goto('/stand/1/studio/7?layout=2')
    await expect(page.getByTestId('studio-program-monitor')).toBeVisible()

    // 1. Open Wave Generator Modal & configure 3-column wave with retrigger=true
    await page.getByTestId('timeline-open-wave-modal').click()
    await expect(page.getByTestId('wave-generator-modal')).toBeVisible()
    await page.getByTestId('wave-label-input').fill('เวฟเปิดสนาม')
    await page.getByTestId('wave-duration-input').fill('8')
    await page.getByTestId('wave-step-input').fill('2')
    await page.getByTestId('wave-hand-select').selectOption('ขวา')
    await page.getByTestId('wave-generator-modal').getByLabel('สั่งทำท่าซ้ำแม้ถือสีเดิม').check()
    await expect(page.getByTestId('wave-group-count')).toHaveText('3')
    await page.getByTestId('wave-submit-btn').click()

    await expect(page.getByTestId('wave-generator-modal')).toHaveCount(0)
    await expect(page.getByTestId('inspector-overlay-form')).toBeVisible()

    // 2. Attempting to split Wave clip directly is blocked with guidance to Bake Wave
    await page.getByTestId('timeline-split-clip').click()
    await expect(page.getByTestId('timeline-action-feedback')).toContainText('Bake Wave')

    // 3. Click Bake Wave -> expands into 3 non-wave overlay clips
    await page.getByTestId('inspector-bake-wave').click()
    const bakedClips = page.locator('[data-testid^="timeline-overlay-clip-"]')
    await expect(bakedClips).toHaveCount(3)

    // 4. Split the first baked non-wave clip (retrigger=true) -> second half becomes is_continuation=true
    await page.getByTestId('inspector-split-overlay').click()
    await expect(bakedClips).toHaveCount(4)
    await expect(page.getByTestId('inspector-overlay-continuation-badge')).toBeVisible()

    // 5. Save and inspect PUT payload
    await page.getByTestId('studio-save-btn').click()
    await expect(page.getByTestId('studio-save-status')).toContainText('บันทึกแล้ว v3')
    expect(savedPayload).not.toBeNull()
    const tl = savedPayload!.timeline as {
      overlay_tracks: Array<{
        clips: Array<{ wave: unknown; is_continuation: boolean }>
      }>
    }
    const allOverlayClips = tl.overlay_tracks.flatMap((t) => t.clips)
    expect(allOverlayClips).toHaveLength(4)
    expect(allOverlayClips.every((c) => c.wave === null)).toBe(true)
    expect(allOverlayClips.some((c) => c.is_continuation)).toBe(true)
  })

  test('Cross-zone HAND_CONFLICT บล็อกการเผยแพร่ จนกว่าจะปิดเสียงแทร็กหรือสลับมือ', async ({
    page,
  }) => {
    await mockPublicApi(page)
    await page.route('**/stand/projects/1', (r) =>
      r.fulfill({
        json: { id: 1, slug: 'studio-p4', name: 'แสตน P4', my_role: 'head', lifecycle: 'rehearsal' },
      }),
    )
    await page.route('**/stand/projects/1/layouts', (r) => r.fulfill({ json: [studioLayout] }))
    await page.route('**/stand/layouts/2/rehearsal', (r) => r.fulfill({ json: phase4Dashboard }))
    await page.route('**/stand/layouts/2/patterns', (r) =>
      r.fulfill({ json: { patterns: [], patterns_version: 1 } }),
    )

    const conflictingTimeline = {
      ...baseTimeline,
      overlay_tracks: [
        {
          id: 'trk-a',
          name: 'แทร็กแถวหน้า',
          order_index: 1,
          muted: false,
          sync_locked: true,
          default_target: { type: 'zone', zone_id: 1, seats: [] },
          clips: [
            {
              id: 'oc-a',
              start_beat: 0,
              duration_beats: 4,
              label: 'ยกขวา A',
              target: { type: 'zone', zone_id: 1, seats: [] },
              move: {
                action: 'ยก',
                hand: 'ขวา',
                item: 'เพลท',
                state: 'แดง',
                appearance: '#ef4444',
                visible: true,
                retrigger: false,
              },
              wave: null,
              is_continuation: false,
            },
          ],
        },
        {
          id: 'trk-b',
          name: 'แทร็กทั้งแสตน',
          order_index: 0,
          muted: false,
          sync_locked: true,
          default_target: { type: 'global', zone_id: null, seats: [] },
          clips: [
            {
              id: 'oc-b',
              start_beat: 0,
              duration_beats: 4,
              label: 'ยกขวา B',
              target: { type: 'global', zone_id: null, seats: [] },
              move: {
                action: 'โบก',
                hand: 'ขวา',
                item: 'เพลท',
                state: 'น้ำเงิน',
                appearance: '#3b82f6',
                visible: true,
                retrigger: false,
              },
              wave: null,
              is_continuation: false,
            },
          ],
        },
      ],
    }

    await page.route('**/stand/layouts/2/songs/7', (r) =>
      r.fulfill({
        json: {
          id: 7,
          version: 2,
          issues: [],
          frames: [{}],
          show_code: '04',
          kind: 'grid_timeline',
          default_beats: 16,
          count_in_beats: 0,
          is_timeline_persisted: true,
          timeline_upgrade_blocker: null,
          equipment_version: 3,
          zones_version: 2,
          layout_updated_at: '2026-01-05T00:00:00Z',
          timeline: conflictingTimeline,
          sheet: { title: 'เพลงเฟส 4', bpm: 120, meter: '4/4', lyrics: [], cues: [] },
        },
      }),
    )

    let published = false
    await page.route('**/stand/layouts/2/songs/7/publish**', (r) => {
      published = true
      return r.fulfill({ json: { published: true, release_id: 'rel-p4-1', warnings: [] } })
    })

    await page.goto('/stand/1/studio/7?layout=2')
    await expect(page.getByTestId('inspector-issues-section')).toContainText('HAND_CONFLICT')
    await expect(page.getByTestId('studio-publish-btn')).toBeDisabled()

    // Mute track B -> conflict clears and Publish unlocks!
    await page.getByTestId('timeline-overlay-mute-trk-b').click()
    await expect(page.getByTestId('inspector-issues-section')).not.toContainText('HAND_CONFLICT')
    await expect(page.getByTestId('studio-publish-btn')).toBeEnabled()

    // Save + Publish after resolving
    await page.route('**/stand/layouts/2/songs/7', (r) => {
      if (r.request().method() === 'PUT') {
        const body = r.request().postDataJSON() as Record<string, unknown>
        return r.fulfill({
          json: {
            id: 7,
            version: 3,
            issues: [],
            frames: [{}],
            is_timeline_persisted: true,
            equipment_version: 3,
            zones_version: 2,
            layout_updated_at: '2026-01-05T00:00:00Z',
            timeline: body.timeline,
            sheet: body.sheet,
          },
        })
      }
      return r.fallback()
    })
    await page.getByTestId('studio-publish-btn').click()
    await expect(page.getByText('เผยแพร่แล้ว')).toBeVisible()
    expect(published).toBe(true)
  })

  test('Saved Patterns (PUT /patterns OCC) → Copy-on-Apply → Section Marker + Ripple/Rolling Trim with Sync-Lock', async ({
    page,
  }) => {
    await mockPublicApi(page)
    await page.route('**/stand/projects/1', (r) =>
      r.fulfill({
        json: { id: 1, slug: 'studio-p4', name: 'แสตน P4', my_role: 'head', lifecycle: 'rehearsal' },
      }),
    )
    await page.route('**/stand/projects/1/layouts', (r) => r.fulfill({ json: [studioLayout] }))
    let currentLayoutUpdatedAt = studioLayout.updated_at
    await page.route('**/stand/layouts/2', (r) =>
      r.fulfill({ json: { ...studioLayout, updated_at: currentLayoutUpdatedAt } }),
    )
    await page.route('**/stand/layouts/2/rehearsal', (r) => r.fulfill({ json: phase4Dashboard }))

    let patternPutVersion = 0
    let savedPatternsList: Array<Record<string, unknown>> = []
    await page.route('**/stand/layouts/2/patterns', (r) => {
      if (r.request().method() === 'PUT') {
        const body = r.request().postDataJSON() as {
          version: number
          patterns: Array<Record<string, unknown>>
        }
        patternPutVersion = body.version
        savedPatternsList = body.patterns
        currentLayoutUpdatedAt = '2026-01-05T00:10:00Z'
        return r.fulfill({
          json: { patterns: savedPatternsList, patterns_version: body.version + 1 },
        })
      }
      return r.fulfill({ json: { patterns: savedPatternsList, patterns_version: 1 } })
    })

    const timelineWithOverlay = {
      ...baseTimeline,
      overlay_tracks: [
        {
          id: 'trk-sync',
          name: 'แทร็กซิงค์',
          order_index: 0,
          muted: false,
          sync_locked: true,
          default_target: { type: 'global', zone_id: null, seats: [] },
          clips: [
            {
              id: 'oc-sync',
              start_beat: 16,
              duration_beats: 4,
              label: 'ตามคิวหลัก',
              target: { type: 'global', zone_id: null, seats: [] },
              move: {
                action: 'ยก',
                hand: 'ขวา',
                item: 'เพลท',
                state: 'น้ำเงิน',
                appearance: '#3b82f6',
                visible: true,
                retrigger: false,
              },
              wave: null,
              is_continuation: false,
            },
          ],
        },
      ],
    }

    let savedTimeline: Record<string, unknown> | null = null
    let publishUrl = ''
    await page.route('**/stand/layouts/2/songs/7', (r) => {
      if (r.request().method() === 'PUT') {
        const body = r.request().postDataJSON() as { timeline: Record<string, unknown>; sheet: unknown }
        savedTimeline = body.timeline
        return r.fulfill({
          json: {
            id: 7,
            version: 3,
            issues: [],
            frames: [{}],
            is_timeline_persisted: true,
            equipment_version: 3,
            zones_version: 2,
            layout_updated_at: currentLayoutUpdatedAt,
            timeline: body.timeline,
            sheet: body.sheet,
          },
        })
      }
      return r.fulfill({
        json: {
          id: 7,
          version: 2,
          issues: [],
          frames: [{}],
          show_code: '04',
          kind: 'grid_timeline',
          default_beats: 16,
          count_in_beats: 0,
          is_timeline_persisted: true,
          timeline_upgrade_blocker: null,
          equipment_version: 3,
          zones_version: 2,
          layout_updated_at: '2026-01-05T00:00:00Z',
          timeline: timelineWithOverlay,
          sheet: { title: 'เพลงเฟส 4', bpm: 120, meter: '4/4', lyrics: [], cues: [] },
        },
      })
    })
    await page.route('**/stand/layouts/2/songs/7/publish**', (r) => {
      publishUrl = r.request().url()
      return r.fulfill({ json: { published: true, release_id: 'rel-p4-2', warnings: [] } })
    })

    await page.goto('/stand/1/studio/7?layout=2')
    await expect(page.getByTestId('studio-program-monitor')).toBeVisible()

    // 1. Save Pattern via Patterns tab (OCC version 1 -> 2 + layout updated_at sync)
    await page.getByTestId('asset-tab-patterns').click()
    await page.getByTestId('pattern-name-input').fill('ท่าเปิดสีแดง')
    await page.getByTestId('pattern-category-input').fill('เปิดเพลง')
    await page.getByTestId('pattern-save-btn').click()
    await expect(page.getByTestId('patterns-count-badge')).toHaveText('1 / 64')
    expect(patternPutVersion).toBe(1)

    // 2. Add a second BaseStateClip and Copy-on-Apply the saved pattern
    await page.getByTestId('timeline-add-clip').click()
    await page.locator('[data-testid^="pattern-apply-replace-"]').first().click()

    // 3. Add a Section Marker and rename it
    await page.getByTestId('timeline-add-section').click()
    await expect(page.getByTestId('inspector-section-form')).toBeVisible()
    await page.getByTestId('inspector-section-label').fill('ท่อนเปิด')
    await page.getByTestId('inspector-section-label').press('Enter')

    // 4. Switch to Ripple Mode and extend clip-1 from 16 -> 20 beats -> sync-locked overlay shifts 16 -> 20!
    await page.getByTestId('timeline-edit-mode-ripple').click()
    await page.getByTestId('timeline-clip-clip-1').click()
    await page.getByTestId('inspector-clip-duration').fill('20')
    await page.getByTestId('inspector-clip-duration').press('Enter')

    // 5. Switch to Rolling Mode and confirm boundary handle is rendered between clip-1 and clip-2
    await page.getByTestId('timeline-edit-mode-rolling').click()
    await expect(page.getByTestId('timeline-rolling-handle-clip-1')).toBeVisible()

    // 6. Save & Publish -> verify rippled overlay start_beat === 20, section saved, and layout_updated_at synced!
    await page.getByTestId('studio-save-btn').click()
    await expect(page.getByTestId('studio-save-status')).toContainText('บันทึกแล้ว v3')
    expect(savedTimeline).not.toBeNull()
    const tl = savedTimeline as {
      sections: Array<{ label: string }>
      overlay_tracks: Array<{ clips: Array<{ start_beat: number }> }>
      main_clips: Array<{ duration_beats: number; moves: Record<string, unknown> }>
    }
    expect(tl.sections).toHaveLength(1)
    expect(tl.sections[0]!.label).toBe('ท่อนเปิด')
    expect(tl.overlay_tracks[0]!.clips[0]!.start_beat).toBe(20)
    expect(tl.main_clips[1]!.moves['0,0']).toBeTruthy()

    await page.getByTestId('studio-publish-btn').click()
    await expect(page.getByText('เผยแพร่แล้ว')).toBeVisible()
    const parsedUrl = new URL(publishUrl)
    expect(parsedUrl.searchParams.get('layout_updated_at')).toBe('2026-01-05T00:10:00Z')
  })
})

test.describe('Phase 5 — Live Conductor, Student Review Live Upgrade, Finding #2 Overview Recheck & 3-Mode Printing', () => {
  const REL_1 = '11111111-1111-4111-8111-111111111111'
  const REL_2 = '22222222-2222-4222-8222-222222222222'
  const layout = {
    id: 2,
    project_id: 1,
    name: 'Main',
    rows: 1,
    cols: 2,
    row_direction: 'bottom_to_top',
    col_direction: 'left_to_right',
    row_label_style: 'numeric',
    col_label_style: 'alpha',
    row_label_prefix: '',
    col_label_prefix: '',
    blocked_seats: [],
  }

  test('P5-M1: LiveConductorView (.stand-studio-dark), snapshot-first, count-in, takeover 409 & release mismatch reload', async ({
    page,
  }) => {
    await mockPublicApi(page)
    await page.route('**/stand/projects/1', (r) =>
      r.fulfill({ json: { id: 1, slug: 'house-p5', name: 'งานเฟส 5', my_role: 'head', lifecycle: 'rehearsal' } }),
    )
    await page.route('**/stand/projects/1/layouts', (r) => r.fulfill({ json: [layout] }))
    await page.route('**/stand/layouts/2/rehearsal', (r) =>
      r.fulfill({
        json: {
          version: 1,
          equipment_version: 1,
          zones_version: 1,
          patterns_version: 1,
          equipment: { items: {}, seats: {} },
          songs: [
            {
              id: 11,
              title: 'เพลงเปิดโชว์',
              version: 2,
              overview_enabled: false,
              published: true,
              has_unpublished_changes: false,
              show_code: '01',
              release_id: REL_1,
            },
          ],
          roster: [],
          zones: [],
        },
      }),
    )

    let releaseCalls = 0
    await page.route('**/stand/layouts/2/songs/11/release', (r) => {
      releaseCalls += 1
      const isSecond = releaseCalls > 1
      return r.fulfill({
        json: {
          layout_id: 2,
          song_id: 11,
          release_id: isSecond ? REL_2 : REL_1,
          published_version: isSecond ? 3 : 2,
          layout_meta: layout,
          count_in_beats: 4,
          timing_mode: 'integer_beat_v1',
          sheet: {
            title: isSecond ? 'เพลงเปิดโชว์ v2' : 'เพลงเปิดโชว์',
            bpm: 120,
            meter: '4/4',
            lyrics: ['พิริยาลัย'],
            cues: [
              { signal: 'เริ่มยกมือ', kind: 'คำร้อง', beats: 4, line: 1, highlight: 'พิริ', moves: {}, targets: {} },
              { signal: 'พลิกเพลท', kind: 'กลอง', beats: 4, line: null, highlight: '', moves: {}, targets: {} },
            ],
          },
          frames: [{ '0,0': '#00ff00' }, { '0,0': '#ffffff' }],
        },
      })
    })
    await page.route('**/stand/layouts/2/songs/11', (r) =>
      r.fulfill({
        json: {
          id: 11,
          version: 2,
          issues: [],
          frames: [{ '0,0': '#00ff00' }],
          sheet: { title: 'เพลงเปิดโชว์', bpm: 120, meter: '4/4', lyrics: [], cues: [] },
        },
      }),
    )

    let liveState = {
      layout_id: 2,
      is_active: false,
      is_stale: false,
      song_id: null as number | null,
      release_id: null as string | null,
      frame_index: 0,
      mode: 'manual',
      seq: 0,
      controller_id: null as number | null,
      controller_name: null as string | null,
      heartbeat_at: null as string | null,
      updated_at: null as string | null,
    }
    let putCount = 0
    let lastTakeoverFlag = false
    await page.route('**/stand/layouts/2/live', async (r) => {
      if (r.request().method() === 'GET') {
        return r.fulfill({ json: liveState })
      }
      putCount += 1
      const body = r.request().postDataJSON() as {
        song_id: number | null
        expected_release_id: string | null
        frame_index: number
        is_active: boolean
        mode: string
        expected_seq: number
        takeover?: boolean
      }
      if (putCount === 1) {
        liveState = {
          ...liveState,
          is_active: true,
          song_id: 11,
          release_id: REL_1,
          frame_index: 0,
          seq: 3,
          controller_id: 999,
          controller_name: 'พี่บี',
        }
        return r.fulfill({
          status: 409,
          json: {
            detail: { code: 'ERR-STAND-LIVE-CONTROLLED-BY-OTHER', message: 'มีผู้กำกับอื่นคุมอยู่' },
          },
        })
      }
      if (putCount === 3) {
        return r.fulfill({
          status: 409,
          json: {
            detail: { code: 'ERR-STAND-LIVE-RELEASE-MISMATCH', message: 'release เปลี่ยนแล้ว' },
          },
        })
      }
      lastTakeoverFlag = Boolean(body.takeover)
      liveState = {
        ...liveState,
        is_active: body.is_active,
        song_id: body.song_id,
        release_id: body.is_active ? body.expected_release_id : null,
        frame_index: body.frame_index,
        mode: body.mode,
        seq: liveState.seq + 1,
        controller_id: authUser.id,
        controller_name: authUser.display_name,
      }
      return r.fulfill({ json: liveState })
    })
    await page.route('**/stand/layouts/2/live/heartbeat', (r) =>
      r.fulfill({ json: { ok: true, seq: liveState.seq, heartbeat_at: '2026-12-06T09:00:30Z' } }),
    )

    // Navigate via StandView shortcut
    await page.goto('/stand/1/stand')
    await page.getByRole('link', { name: 'คุมซ้อมสด' }).click()
    await expect(page).toHaveURL(/\/stand\/1\/live/)
    await expect(page.locator('.stand-root .stand-studio-dark')).toBeVisible()
    await expect(
      page.getByRole('region', { name: 'คิวปัจจุบัน (NOW)' }).getByText('เริ่มยกมือ'),
    ).toBeVisible()

    // Count-in bar
    await page.getByRole('button', { name: 'เคาะนับเข้า 1-2-3-4' }).click()
    await expect(page.getByTestId('live-countin-bar')).toBeVisible()
    await page.getByRole('button', { name: 'หยุดนับเข้า' }).click()

    // Start live -> hits 409 CONTROLLED-BY-OTHER -> confirm takeover
    await page.getByRole('button', { name: 'เริ่มคุมสด' }).click()
    await expect(page.getByRole('dialog', { name: 'ยืนยันรับช่วงคุมซ้อมสด' })).toBeVisible()
    await page.getByRole('button', { name: 'ยืนยันรับช่วงคุมต่อ' }).click()
    await expect(page.getByTestId('live-status-pill')).toContainText('กำลังคุมสด')
    expect(lastTakeoverFlag).toBe(true)

    // Hold triggers 3rd PUT -> 409 RELEASE-MISMATCH -> reloads snapshot v2
    await page.getByRole('button', { name: '⏸ ค้างท่านี้ (Hold)' }).click()
    await expect(page.getByText('เพลงเปิดโชว์ v2')).toBeVisible()
  })

  test('P5-M2 & P5-M3 (Finding #2 Gate): SeatReview multi-layout live sync, open-overview revocation while live poll stays 200, release reload & practice controls', async ({
    page,
  }) => {
    await page.clock.install({ time: new Date('2026-12-06T09:00:00Z') })
    await mockPublicApi(page)
    const student = { ...authUser, id: 601, role: 'student', is_admin: false, permissions: [] }
    await page.route('**/auth/refresh', (r) =>
      r.fulfill({ json: { access_token: 'tok-601', user: student } }),
    )
    await page.route('**/auth/me', (r) => r.fulfill({ json: student }))

    const move = { hand: 'ขวา', item: 'เพลท', action: 'ยก', state: 'หน้า' }
    let overviewAllowed = true
    let currentRelease = REL_1
    let currentFrame = 0
    let currentSeq = 1
    let livePollCount = 0

    await page.route('**/stand/review/house-live/live**', (r) => {
      livePollCount += 1
      const url = new URL(r.request().url())
      const lid = Number(url.searchParams.get('layout_id') || 10)
      return r.fulfill({
        json: {
          layout_id: lid,
          my_seat_key: lid === 10 ? '0,0' : '1,1',
          is_active: true,
          is_stale: false,
          song_id: lid === 10 ? 1 : 2,
          release_id: lid === 10 ? currentRelease : REL_2,
          frame_index: currentFrame,
          seq: currentSeq,
        },
      })
    })
    await page.route('**/stand/review/house-live', (r) =>
      r.fulfill({
        json: {
          name: 'แสตนซ้อมสด',
          seats: { 10: 'A1', 20: 'B2' },
          seat_keys: { 10: '0,0', 20: '1,1' },
          songs: [
            { id: 1, title: currentRelease === REL_2 ? 'เพลงหนึ่ง v2' : 'เพลงหนึ่ง', layout_id: 10, overview_enabled: overviewAllowed, release_id: currentRelease },
            { id: 2, title: 'เพลงสอง', layout_id: 20, overview_enabled: false, release_id: REL_2 },
          ],
        },
      }),
    )
    await page.route('**/stand/review/house-live/1?overview=true', (r) => {
      if (!overviewAllowed) {
        return r.fulfill({
          status: 403,
          json: { detail: { code: 'ERR-STAND-FORBIDDEN', message: 'ยังไม่มีสิทธิ์ดู' } },
        })
      }
      return r.fulfill({
        json: {
          release_id: currentRelease,
          published_version: 1,
          rows: 1,
          cols: 2,
          row_direction: 'bottom_to_top',
          col_direction: 'left_to_right',
          frames: [{ '0,0': '#00ff00' }, { '0,0': '#ffffff' }],
          my_seat: '0,0',
        },
      })
    })
    await page.route('**/stand/review/house-live/1', (r) =>
      r.fulfill({
        json: {
          title: currentRelease === REL_2 ? 'เพลงหนึ่ง v2' : 'เพลงหนึ่ง',
          bpm: 120,
          meter: '4/4',
          lyrics: ['วรรคหนึ่ง'],
          layout_id: 10,
          my_seat_key: '0,0',
          seat_label: 'A1',
          release_id: currentRelease,
          count_in_beats: 4,
          timing_mode: 'integer_beat_v1',
          cues: [
            { kind: 'คำร้อง', line: 1, signal: 'ยกมือขึ้น', highlight: '', beats: 4, moves: [move], held: [move], until: 2 },
            { kind: 'นับ', line: 1, signal: 'ค้างท่า', highlight: '', beats: 4, moves: [], held: [move], until: null },
          ],
        },
      }),
    )

    await page.goto('/stand/e/house-live')
    await expect(page.getByText('ที่นั่งของฉัน · A1 / B2')).toBeVisible()

    // Enable live follow -> polls ?layout_id=10, disables Auto-BPM, loads song 1
    await page.getByTestId('live-follow-toggle').click()
    await expect(page.getByRole('heading', { name: 'เพลงหนึ่ง' })).toBeVisible()
    await expect(page.getByRole('button', { name: 'เล่นตามจังหวะ' })).toBeDisabled()

    // Open overview while following live cues
    await page.getByRole('button', { name: 'ดูภาพทั้งแสตน' }).click()
    await expect(page.getByTestId('student-overview-panel')).toBeVisible()

    // Finding #2 Gate: server revokes overview_enabled while live poll keeps returning 200!
    overviewAllowed = false
    const pollsBefore = livePollCount
    // Advance across multiple sequential 2s live polls (all 200), then cross the 60s overview recheck boundary
    for (let tick = 0; tick < 4; tick += 1) {
      const nextLivePoll = page.waitForResponse(
        (res) => res.url().includes('/stand/review/house-live/live') && res.status() === 200,
      )
      await page.clock.fastForward(2_100)
      await nextLivePoll
    }
    expect(livePollCount).toBeGreaterThanOrEqual(pollsBefore + 4)

    const overviewRecheck = page.waitForResponse(
      (res) => res.url().includes('/stand/review/house-live/1?overview=true') && res.status() === 403,
    )
    await page.clock.fastForward(54_000)
    await overviewRecheck

    await expect(page.getByTestId('student-overview-panel')).toHaveCount(0)
    await expect(page.getByText('ภาพรวมทั้งแสตนถูกปิดสิทธิ์การเข้าถึงแล้ว')).toBeVisible()
    // Live cues continue syncing
    await expect(page.getByRole('heading', { name: 'เพลงหนึ่ง' })).toBeVisible()

    // Release republish -> reloads song automatically and moves to frame 1
    currentRelease = REL_2
    currentFrame = 1
    currentSeq = 2
    await page.clock.fastForward(2_500)
    await expect(page.getByRole('heading', { name: 'เพลงหนึ่ง v2' })).toBeVisible()
    await expect(page.getByRole('heading', { name: 'นับ · ค้างท่า' })).toBeVisible()

    // Turn off live follow -> test practice speed & changed-only filter
    await page.getByTestId('live-follow-toggle').click()
    await expect(page.getByRole('button', { name: 'เล่นตามจังหวะ' })).toBeEnabled()
    await page.getByRole('button', { name: '0.5x', exact: true }).click()
    await page.getByLabel('กรองเฉพาะคิวที่เปลี่ยน').check()
    await expect(page.locator('.sr-cue-li')).toHaveCount(1)
  })

  test('P5-M4: GalleryView 3-mode A4 printing (published default vs draft banner)', async ({ page }) => {
    await mockPublicApi(page)
    await page.route('**/stand/projects/1', (r) =>
      r.fulfill({ json: { id: 1, slug: 'house-p5', name: 'งานเฟส 5', my_role: 'head', lifecycle: 'rehearsal' } }),
    )
    await page.route('**/stand/projects/1/layouts', (r) => r.fulfill({ json: [layout] }))
    await page.route('**/stand/layouts/2/rehearsal', (r) =>
      r.fulfill({
        json: {
          version: 1,
          equipment_version: 1,
          zones_version: 1,
          patterns_version: 1,
          equipment: { items: {}, seats: {} },
          songs: [
            { id: 11, title: 'เพลงเปิด', version: 2, overview_enabled: false, published: true, show_code: '01', release_id: REL_1 },
          ],
          roster: [],
          zones: [],
        },
      }),
    )
    await page.route('**/stand/layouts/2/songs/11/release', (r) =>
      r.fulfill({
        json: {
          layout_id: 2,
          song_id: 11,
          release_id: REL_1,
          published_version: 2,
          layout_meta: layout,
          count_in_beats: 4,
          timing_mode: 'integer_beat_v1',
          sheet: { title: 'เพลงเปิด', bpm: 120, meter: '4/4', lyrics: ['พิริยาลัย'], cues: [{ signal: 'ยก', kind: 'คำร้อง', beats: 4, line: 1, highlight: 'พิริ', moves: {}, targets: {} }] },
          frames: [{ '0,0': '#00ff00' }],
        },
      }),
    )
    await page.route('**/stand/layouts/2/row-sheet**', (r) => {
      const src = new URL(r.request().url()).searchParams.get('source') || 'published'
      return r.fulfill({
        json: {
          layout_meta: layout,
          source: src,
          generated_at: '2026-12-06T09:00:00Z',
          rows: [
            {
              row_index: 0,
              row_label: '1',
              seats: [
                {
                  seat_key: '0,0',
                  seat_label: 'A1',
                  member: { id: 1, fullname: 'สมชาย ใจดี', nickname: 'ชาย', student_code: '67001' },
                  equipment: [{ item: 'เพลท', hand: 'ขวา', kind: 'สองหน้า', states: { หน้า: '#00ff00' } }],
                },
              ],
            },
          ],
          songs: [
            {
              song_id: 11,
              show_code: '01',
              title: src === 'draft' ? 'เพลงเปิด (ร่าง)' : 'เพลงเปิด',
              bpm: 120,
              meter: '4/4',
              count_in_beats: 4,
              release_id: src === 'published' ? REL_1 : null,
              is_published: src === 'published',
              layout_meta: layout,
              cues: [
                { index: 0, start_ms: 0, duration_ms: 2000, beats: 4, kind: 'กลอง', signal: 'ตึง ตึง 4', line: null, highlight: '', row_summary: { '0': ['#00ff00'] } },
              ],
            },
          ],
        },
      })
    })

    await page.goto('/stand/1/gallery')
    // Mode 2: Row sheet (published default, no draft banner)
    await page.getByRole('button', { name: 'ใบเช็กแถวพี่สตาฟ' }).click()
    await expect(page.getByText('สมชาย ใจดี')).toBeVisible()
    await expect(page.getByTestId('gallery-draft-banner')).toHaveCount(0)

    // Mode 3: Conductor sheet
    await page.getByRole('button', { name: 'ใบคิวพี่กลองและต้นเสียงทั้งโชว์' }).click()
    await expect(page.getByText('ตึง ตึง 4')).toBeVisible()
    await expect(page.getByText('นับเข้า 4 บีต')).toBeVisible()

    // Switch to draft -> prominent DRAFT banner appears
    await page.getByTestId('gallery-source-draft').click()
    await expect(page.getByTestId('gallery-draft-banner')).toContainText('DRAFT — ยังไม่เผยแพร่')
    await expect(page.locator('.gv-printable').getByText('เพลงเปิด (ร่าง)')).toBeVisible()
  })
})
