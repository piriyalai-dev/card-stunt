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
  await page.getByRole('button', { name: '+ สร้างเพลงใหม่ (Legacy)' }).click()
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
  await page.getByLabel('รหัสโชว์ (show_code)').fill('08')
  await page.getByLabel('สัดส่วนจังหวะ').selectOption('6/8')
  await page.getByLabel('นับเข้า (count_in_beats)').fill('6')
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
