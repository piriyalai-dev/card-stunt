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
  await page.route('**/stand/layouts/2/songs/0', (r) => {
    moves = r.request().postDataJSON().sheet.cues[0].moves
    return r.fulfill({ json: { id: 1, version: 1, issues: [], frames: [{}] } })
  })
  await page.route('**/stand/layouts/2/songs/1/publish?version=1', (r) =>
    r.fulfill({ json: { published: true } }),
  )
  await page.goto('/stand/1/songs')
  await page.getByLabel('ชื่อเพลง').fill('ขึ้นมือ')
  await page.getByRole('button', { name: 'เพิ่มคิว' }).click()
  await page.getByLabel('สัญญาณเริ่ม').fill('ฝั่งซ้าย')
  await page.getByRole('button', { name: 'ฝั่งซ้ายของพี่', exact: true }).click()
  await page.getByRole('button', { name: 'ใส่ท่าให้ที่เลือก' }).click()
  await page.getByRole('button', { name: 'บันทึกและเผยแพร่' }).click()
  await expect(page.getByRole('status')).toHaveText('เผยแพร่แล้ว')
  expect(Object.keys(moves)).toEqual(['0,0'])
})
