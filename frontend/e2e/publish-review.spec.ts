import { expect, test } from '@playwright/test'
import { authUser, eventAdmin, mockAdminApi, stuntsAdmin } from './fixtures'
import type { PublishReview } from '../src/types/domain'

const review: PublishReview = {
  name: eventAdmin.name,
  event_id: eventAdmin.id,
  as_of: eventAdmin.updated_at,
  published_version: 3,
  projected_version: 4,
  public_access_enabled: true,
  viewer_locked: true,
  live_viewer_locked: true,
  viewer_access_start: '2026-12-17T01:00:00Z',
  viewer_access_end: '2026-12-17T09:00:00Z',
  queue_source: 'existing',
  queue_count: 1,
  invalid_queue_count: 0,
  palettes: [
    { side: 'A', name: 'ชุดหลัก', color_count: 2 },
    { side: 'B', name: null, color_count: 0 },
  ],
  scenes: [
    { id: 101, code: 'P24', title: 'ฉากนอกชุด', side: 'A', stand_id: 11, stand_name: 'เหนือ',
      status: 'ready', preview_url: null, queue_number: null },
    { id: 102, code: 'P03', title: 'ฉากแรก', side: 'B', stand_id: 12, stand_name: 'ใต้',
      status: 'published', preview_url: stuntsAdmin[1]!.preview_url, queue_number: 1 },
  ],
  snapshot_digest: 'a'.repeat(64),
  review_revision: 'b'.repeat(64),
  baseline_release_id: null,
  comparison_available: false,
  differences: [],
}
const path = '**/api/v1/events/1/publish-review'

for (const source of ['/admin/events/1', '/admin/events/1/stunts']) {
  test(`ตรวจผลเผยแพร่แบบอ่านอย่างเดียวจาก ${source}`, async ({ page }) => {
    await mockAdminApi(page)
    const writes: string[] = []
    page.on('request', req => {
      if (req.method() !== 'GET' && req.url().includes('/api/v1/') && !req.url().endsWith('/auth/refresh')) {
        writes.push(req.url())
      }
    })
    await page.route('**/api/v1/events/1', r => r.fulfill({ json: { ...eventAdmin, live_is_active: true } }))
    let count = 0
    await page.route(path, r => r.fulfill({ json: { ...review, field_state: count ? 'closed' : 'open', projected_version: 4 + count++ } }))
    await page.goto(source + '?keep=1')
    const trigger = page.getByRole('button', { name: 'ตรวจผลเผยแพร่' })
    const dialog = page.getByRole('dialog', { name: 'ตรวจการเผยแพร่' })
    await trigger.click()
    await expect(dialog).toContainText('ดูผลกระทบเท่านั้น')
    await expect(dialog).toContainText('รอบสนามกำลังเปิด')
    await expect(dialog).toContainText('คาดว่าเป็น v.4')
    await expect(dialog).toContainText('เทียบฉบับเก่าไม่ได้')
    await expect(dialog).toContainText('คิวแรก · P03 · ด้าน B · ฉากแรก · ใต้')
    await expect(dialog).toContainText('ไม่เพิ่มฉากใหม่ให้อัตโนมัติ')
    await expect(dialog).toContainText('ยังล็อกการเข้าดู')
    await expect(dialog).toContainText('บังคับตามคิวสด')
    await expect(dialog).toContainText('ด้าน B · ยังไม่ได้กำหนดชุดสี')
    const outside = dialog.getByRole('listitem').filter({ hasText: 'P24' })
    await expect(outside).toContainText('นอกชุดคิว')
    await expect(outside).toContainText('พร้อมเผยแพร่')
    await expect(dialog.getByRole('img', { name: 'พรีวิวฉาก P03' })).toBeVisible()
    await expect(page.getByRole('button', { name: /ยืนยันเผยแพร่|เผยแพร่ทุกฉาก/ })).toHaveCount(0)
    await page.goBack()
    await expect(dialog).toBeHidden()
    await expect(page).toHaveURL(new RegExp(source + '[?]keep=1$'))
    await expect(trigger).toBeFocused()
    await trigger.click()
    await expect(dialog).toContainText('คาดว่าเป็น v.5')
    await expect(dialog).toContainText('รอบสนามปิดแล้ว')
    await page.keyboard.press('Escape')
    await expect(dialog).toBeHidden()
    await expect(trigger).toBeFocused()
    expect(count).toBe(2)
    expect(writes).toEqual([])
  })
}

test('ตรวจผลเผยแพร่แยกโหลดล้มเหลว งานว่าง คิวว่าง และการถูกถอนสิทธิ์', async ({ page }) => {
  await mockAdminApi(page)
  let calls = 0
  await page.route(path, async r => {
    calls++
    if (calls === 1) return r.fulfill({ status: 500, json: { detail: 'failed' } })
    if (calls === 4) return r.fulfill({ status: 403, json: { detail: 'forbidden' } })
    const scenes = calls === 2 ? [] : review.scenes.map((s, i) => ({ ...s, queue_number: i + 1 }))
    return r.fulfill({ json: {
      ...review, scenes, queue_source: 'library', queue_count: scenes.length,
      published_version: 0, projected_version: scenes.length ? 4 : null,
    } })
  })
  await page.goto('/admin/events/1#publish-review')
  const dialog = page.getByRole('dialog')
  await expect(dialog.getByRole('alert')).toContainText('โหลดผลตรวจไม่ได้')
  await expect(dialog).not.toContainText('ยังไม่มีฉาก')
  await dialog.getByRole('button', { name: 'ลองใหม่' }).click()
  await expect(dialog).toContainText('ยังไม่มีฉากสำหรับเผยแพร่')
  await dialog.getByRole('button', { name: 'ตรวจข้อมูลอีกครั้ง' }).click()
  await expect(dialog).toContainText('จะสร้างตามลำดับคลัง 2 คิว')
  await expect(dialog).toContainText('คิวแรก · P24')
  await dialog.getByRole('button', { name: 'ตรวจข้อมูลอีกครั้ง' }).click()
  await expect(dialog.getByRole('alert')).toContainText('ไม่มีสิทธิ์')
  await expect(dialog).not.toContainText('P24')
  await dialog.getByRole('button', { name: 'ปิด', exact: true }).click()
  await expect(page).toHaveURL(/events\/1$/)
})

test('จอ 320 ขยายตัวอักษร 200% ยังตรวจซ้ำได้จากหน้าฉาก', async ({ page }) => {
  await page.setViewportSize({ width: 320, height: 568 })
  await mockAdminApi(page)
  let calls = 0
  await page.route(path, r => r.fulfill({ json: { ...review, projected_version: 4 + calls++ } }))
  await page.goto('/admin/events/1/stunts')
  await page.evaluate(() => { document.documentElement.style.fontSize = '200%' })
  await page.getByRole('button', { name: 'ตรวจผลเผยแพร่' }).click()
  const dialog = page.getByRole('dialog')
  await expect(dialog).toContainText('คาดว่าเป็น v.4')
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(320)
  await dialog.getByRole('button', { name: 'ตรวจข้อมูลอีกครั้ง' }).click()
  await expect(dialog).toContainText('คาดว่าเป็น v.5')
  await dialog.getByRole('button', { name: 'ปิด', exact: true }).click()
  await expect(dialog).toBeHidden()
})

test('ตรวจผลเผยแพร่แสดงความต่างจากฉบับล่าสุดโดยไม่ส่งคำสั่งเขียน', async ({ page }) => {
  await mockAdminApi(page)
  const writes: string[] = []
  page.on('request', req => {
    if (req.method() !== 'GET' && req.url().includes('/api/v1/') && !req.url().endsWith('/auth/refresh')) {
      writes.push(req.url())
    }
  })
  await page.route(path, r => r.fulfill({ json: {
    ...review,
    baseline_release_id: 'release-3',
    comparison_available: true,
    differences: [
      { kind: 'scene_changed', stunt_id: 102, code: 'P03', title: 'ฉากแรก' },
      { kind: 'queue_changed', stunt_id: null, code: null, title: null },
      { kind: 'palettes_changed', stunt_id: null, code: null, title: null },
    ],
  } }))
  await page.goto('/admin/events/1#publish-review')
  const dialog = page.getByRole('dialog', { name: 'ตรวจการเผยแพร่' })
  await expect(dialog).toContainText('ความต่างจากฉบับเผยแพร่ล่าสุด')
  await expect(dialog).toContainText('เปลี่ยนเนื้อหาฉาก P03 · ฉากแรก')
  await expect(dialog).toContainText('ชุดคิวเปลี่ยน')
  await expect(dialog).toContainText('ชุดสีเปลี่ยน')
  await expect(dialog).not.toContainText('เทียบฉบับเก่าไม่ได้')
  await expect(page.getByRole('button', { name: /ยืนยันเผยแพร่|เผยแพร่ทุกฉาก/ })).toHaveCount(0)
  expect(writes).toEqual([])
})

test('ยืนยันเผยแพร่ส่ง review revision และแสดงผลสำเร็จ', async ({ page }) => {
  await mockAdminApi(page)
  let gets = 0
  await page.route(path, r => r.fulfill({ json: {
    ...review,
    field_state: gets++ === 0 ? 'closed' : 'open',
    review_revision: 'b'.repeat(64),
  } }))
  let posted: Record<string, unknown> | null = null
  await page.route('**/api/v1/events/1/releases', async r => {
    posted = r.request().postDataJSON()
    await r.fulfill({ json: {
      release_id: '11111111-1111-4111-8111-111111111111',
      event_id: 1,
      published_version: 4,
      content_hash: 'c'.repeat(64),
      published_at: '2026-12-17T09:00:00Z',
    } })
  })
  await page.goto('/admin/events/1#publish-review')
  const dialog = page.getByRole('dialog', { name: 'ตรวจการเผยแพร่' })
  await expect(dialog).toContainText('รอบสนามปิดแล้ว')
  const confirm = dialog.getByRole('button', { name: 'ยืนยันเผยแพร่ทั้งงาน' })
  await expect(confirm).toBeVisible()
  await confirm.click()
  await expect(dialog).toContainText('เผยแพร่แล้ว v.4')
  expect(posted).not.toBeNull()
  expect(posted!.expected_review_revision).toBe('b'.repeat(64))
  expect(String(posted!.request_id)).toMatch(/^[0-9a-f-]{36}$/)
  await expect(dialog).toContainText('รอบสนามกำลังเปิด')
  await expect(confirm).toHaveCount(0)
})

test('ยืนยันเผยแพร่ 409 โหลดข้อมูลใหม่และเครือข่ายล้มเหลวใช้ request เดิม', async ({ page }) => {
  await mockAdminApi(page)
  let gets = 0
  await page.route(path, r => r.fulfill({ json: {
    ...review,
    field_state: gets++ === 0 ? 'closed' : 'open',
    review_revision: 'b'.repeat(64),
  } }))
  const requestIds: string[] = []
  let attempts = 0
  await page.route('**/api/v1/events/1/releases', async r => {
    const body = r.request().postDataJSON() as { request_id: string }
    requestIds.push(body.request_id)
    attempts++
    if (attempts === 1) return r.fulfill({ status: 500, json: { detail: 'failed' } })
    if (attempts === 2) return r.fulfill({ status: 409, json: { detail: {
      code: 'RELEASE_CHANGED', message: 'changed', current: {},
    } } })
    return r.fulfill({ json: {} })
  })
  await page.goto('/admin/events/1#publish-review')
  const dialog = page.getByRole('dialog', { name: 'ตรวจการเผยแพร่' })
  const confirm = dialog.getByRole('button', { name: 'ยืนยันเผยแพร่ทั้งงาน' })
  await confirm.click()
  await expect(dialog.getByRole('alert')).toContainText('เผยแพร่ไม่สำเร็จ')
  await confirm.click()
  await expect(dialog).toContainText('รอบสนามกำลังเปิด')
  expect(requestIds).toHaveLength(2)
  expect(requestIds[0]).toBe(requestIds[1])
  await expect(confirm).toHaveCount(0)
})

test('staff ไม่มีทางเข้าตรวจเผยแพร่แม้เปิด hash โดยตรง', async ({ page }) => {
  await mockAdminApi(page)
  const staff = { ...authUser, is_admin: false, role: 'staff', permissions: ['VIEW_EVENTS', 'VIEW_STUNTS', 'CONTROL_LIVE'] }
  await page.route('**/auth/refresh', r => r.fulfill({ json: { access_token: 'staff-token', user: staff } }))
  await page.route('**/auth/me', r => r.fulfill({ json: staff }))
  let requests = 0
  await page.route(path, r => { requests++; return r.fulfill({ json: review }) })
  await page.goto('/admin/events/1#publish-review')
  await expect(page.getByRole('heading', { name: 'เตรียมงาน' })).toBeVisible()
  await expect(page.getByRole('button', { name: 'ตรวจผลเผยแพร่' })).toHaveCount(0)
  await expect(page.getByRole('dialog')).toHaveCount(0)
  expect(requests).toBe(0)
})
