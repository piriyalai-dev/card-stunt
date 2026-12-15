import { expect, test } from '@playwright/test'
import { mockAdminApi } from './fixtures'
import type { AttendanceDetail, AttendanceNetworkHistory, AttendanceRound } from '../src/types/attendance'

test('attendance opens a round, inspects the stand, and keeps the stopped round available', async ({ page }) => {
  await mockAdminApi(page)
  const opened = '2026-12-14T09:00:00Z'
  const arrived = '2026-12-14T09:01:00Z'
  const ended = '2026-12-14T10:00:00Z'
  const rounds: AttendanceRound[] = []
  let active: AttendanceRound | undefined
  let firstRoundHasArrival = false
  let nextRoundId = 1

  await page.route('**/api/v1/events/1/readiness', route => route.fulfill({ json: {
    event_id: 1, presence_available: true, stands: [{ seats: [{
      roster_id: 11, state: 'degraded', reason: 'high_rtt', network: { srtt_ms: 920 },
    }] }],
  } }))
  await page.route('**/api/v1/events/1/attendance/rounds**', async (route) => {
    const path = new URL(route.request().url()).pathname.split('/rounds')[1]
    if (!path && route.request().method() === 'POST') {
      active = { id: nextRoundId++, started_at: opened, ended_at: null }
      rounds.unshift(active)
      return route.fulfill({ status: 201, json: active })
    }
    if (!path) {
      return route.fulfill({ json: {
        active_round_id: active?.id ?? null, items: rounds, next_before: null, presence_enabled: true,
      } })
    }
    const round = rounds.find(item => item.id === Number(path?.split('/')[1]))
    if (!round) return route.fulfill({ status: 404 })
    if (route.request().method() === 'DELETE') {
      rounds.splice(rounds.indexOf(round), 1)
      if (active?.id === round.id) active = undefined
      return route.fulfill({ status: 204 })
    }
    if (path?.endsWith('/stop')) {
      round.ended_at = ended
      active = undefined
      return route.fulfill({ json: round })
    }
    if (path?.endsWith('/export')) {
      return route.fulfill({
        body: 'workbook',
        contentType: 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
      })
    }
    if (path?.endsWith('/network')) {
      const history: AttendanceNetworkHistory = {
        sample_count: 1, avg_rtt_ms: 42, max_rtt_ms: 42, late_count: 0, next_before: null,
        items: [{
          id: 1, observed_at: arrived, rtt_ms: 42, srtt_ms: 42,
          jitter_ms: 5, late: false, visibility: 'visible', cache_ok: true,
        }],
      }
      return route.fulfill({ json: history })
    }
    const attendance: AttendanceDetail = {
      ...round,
      presence_enabled: true,
      stands: [{
        id: 10, name: 'แสตนกลาง', rows: 20, cols: 20, row_direction: 'top_to_bottom',
        col_direction: 'left_to_right', row_label_style: 'alpha', col_label_style: 'numeric',
        row_label_prefix: '', col_label_prefix: '', blocked_seats: [],
      }],
      members: [
        {
          roster_id: 11, stand_id: 10, row_index: 0, col_index: 0, row_label: 'A', seat_label: '1',
          student_name: 'นักเรียน ก', student_code: '10001',
          first_seen_at: round.id === 1 && firstRoundHasArrival ? arrived : null,
          last_seen_at: round.id === 1 && firstRoundHasArrival ? arrived : null,
          round_network: round.ended_at ? 'healthy' : null,
        },
        {
          roster_id: 12, stand_id: 10, row_index: 0, col_index: 1, row_label: 'A', seat_label: '2',
          student_name: 'นักเรียน ข', student_code: '10002', first_seen_at: null, last_seen_at: null,
        },
        {
          roster_id: 13, stand_id: 10, row_index: 19, col_index: 19, row_label: 'T', seat_label: '20',
          student_name: 'นักเรียนท้ายแสตน', student_code: '10003', first_seen_at: null, last_seen_at: null,
        },
      ],
    }
    return route.fulfill({ json: attendance })
  })

  await page.goto('/admin/events/1')
  await page.getByRole('button', { name: 'เมนูเพิ่มเติม' }).click()
  await page.getByRole('menuitem', { name: 'เช็กชื่อนักเรียน' }).click()
  await expect(page.getByText('ยังไม่มีรอบเช็กชื่อ')).toBeVisible()
  await page.getByRole('button', { name: 'เพิ่มรอบเช็กชื่อ' }).click()

  const memberRow = page.getByRole('row').filter({ hasText: 'นักเรียน ก' })
  await expect(memberRow).toContainText('ยังไม่พบการเข้า')
  firstRoundHasArrival = true
  await expect(memberRow).toContainText('เข้าแล้ว')

  const map = page.getByLabel('ผังเช็กชื่อ แสตนกลาง')
  const full = page.getByRole('dialog', { name: 'ผังเต็มจอ แสตนกลาง' })
  await page.getByRole('button', { name: 'เปิดเต็มจอ แสตนกลาง' }).click()
  await expect(full).toBeVisible()
  const viewport = full.getByRole('region', { name: 'พื้นที่เลื่อนผังที่นั่ง' })
  await expect(map).toHaveCSS('width', '938px')
  await full.getByRole('button', { name: 'ขยายช่อง' }).click()
  await expect(map).toHaveCSS('width', '1178px')
  const scroll = await viewport.evaluate(element => {
    element.scrollTo(element.scrollWidth, element.scrollHeight)
    const { scrollLeft, scrollTop } = element
    return { scrollLeft, scrollTop }
  })
  expect(scroll.scrollLeft).toBeGreaterThan(0)
  expect(scroll.scrollTop).toBeGreaterThan(0)
  const scrolledMap = (await map.boundingBox())!
  await page.touchscreen.tap(scrolledMap.x + 46 + 19.5 * 56, scrolledMap.y + 26 + 19.5 * 56)
  const lastSeat = page.getByRole('dialog', { name: /นักเรียนท้ายแสตน/ })
  await expect(lastSeat).toBeVisible()
  await lastSeat.getByRole('button', { name: 'ปิด', exact: true }).click()
  await viewport.evaluate(element => element.scrollTo(0, 0))
  await expect.poll(() => map.evaluate((el: HTMLCanvasElement) => {
    const ctx = el.getContext('2d')!
    const { a, d } = ctx.getTransform()
    return [...ctx.getImageData(Math.round(54 * a), Math.round(34 * d), 1, 1).data]
  })).toEqual([166, 99, 19, 255])
  await map.tap({ position: { x: 55, y: 35 } })
  const history = page.getByRole('dialog', { name: /นักเรียน ก/ })
  await expect(history).toContainText('นักเรียน ก')
  await expect(history).toContainText(/ping สูง.*920 ms/)
  await expect(history.getByRole('cell', { name: '42 ms' })).toBeVisible()
  await page.keyboard.press('Escape')
  await expect(history).toHaveCount(0)
  await expect(full).toBeVisible()
  const fit = full.getByRole('button', { name: 'พอดีจอ' })
  const zoomOut = full.getByRole('button', { name: 'ย่อช่อง' })
  const fitsWithoutScrolling = () => viewport.evaluate(element =>
    element.scrollWidth === element.clientWidth && element.scrollHeight === element.clientHeight,
  )
  await fit.click()
  await expect(fit).toHaveAttribute('aria-pressed', 'true')
  await expect.poll(fitsWithoutScrolling).toBe(true)
  await zoomOut.click()
  await expect(fit).toHaveAttribute('aria-pressed', 'false')
  await expect.poll(async () => (await map.boundingBox())!.width).toBeLessThan(58 + 20 * 28)

  const portrait = page.viewportSize()!
  const deviceScaleFactor = await page.evaluate(() => window.devicePixelRatio)
  const device = await page.context().newCDPSession(page)
  // Rotate the emulated screen without trying to resize Chromium's fullscreen window.
  await device.send('Emulation.setDeviceMetricsOverride', {
    width: portrait.height, height: portrait.width, deviceScaleFactor, mobile: true,
    screenOrientation: { type: 'landscapePrimary', angle: 90 },
  })
  await expect(full).toBeVisible()
  await expect(fit).toHaveAttribute('aria-pressed', 'true')
  await expect.poll(fitsWithoutScrolling).toBe(true)

  await device.send('Emulation.setDeviceMetricsOverride', {
    ...portrait, deviceScaleFactor, mobile: true,
    screenOrientation: { type: 'portraitPrimary', angle: 0 },
  })
  await expect(full).toBeVisible()
  await expect.poll(fitsWithoutScrolling).toBe(true)
  await full.getByRole('button', { name: 'ออกจากเต็มจอ' }).click()
  await expect(full).toHaveCount(0)
  await expect(page.getByRole('button', { name: 'เปิดเต็มจอ แสตนกลาง' })).toBeFocused()

  await page.getByLabel('กรองสถานะการเข้า').selectOption('missing')
  await expect(memberRow).toHaveCount(0)
  await expect(page.getByRole('row').filter({ hasText: 'นักเรียน ข' })).toBeVisible()
  await page.getByLabel('กรองสถานะการเข้า').selectOption('all')

  await page.getByRole('button', { name: 'หยุดรอบที่กำลังเปิด' }).click()
  await page.getByRole('button', { name: 'ยืนยันหยุดรอบ' }).click()
  await expect(page.getByText(/สิ้นสุด/)).toBeVisible()
  await page.getByRole('link', { name: 'กลับรายการรอบ' }).click()
  const finishedRound = page.getByRole('link', { name: /จบรอบ/ })
  await expect(finishedRound).toBeVisible()
  await page.getByRole('button', { name: 'เพิ่มรอบเช็กชื่อ' }).click()
  await expect(memberRow).toContainText('ยังไม่พบการเข้า')
  await expect(page.getByRole('menuitem', { name: 'ลบรอบเช็กชื่อ' })).toHaveCount(0)
  const menu = page.getByRole('button', { name: 'ตัวเลือกรอบเช็กชื่อ' })
  await menu.click()
  await page.getByRole('menuitem', { name: 'ลบรอบเช็กชื่อ' }).click()
  const confirm = page.getByRole('dialog', { name: 'ลบรอบเช็กชื่อ' })
  await expect(confirm).toContainText('การเช็กชื่อของรอบนี้จะหยุดทันที')
  await confirm.getByRole('button', { name: 'ยกเลิก' }).click()
  await expect(confirm).toHaveCount(0)
  await expect(page).toHaveURL(/attendance\/2$/)

  await menu.click()
  await page.getByRole('menuitem', { name: 'ลบรอบเช็กชื่อ' }).click()
  await confirm.getByRole('button', { name: 'ยืนยันลบรอบ' }).click()
  await expect(page).toHaveURL(/attendance$/)
  await expect(page.getByRole('link', { name: /กำลังเช็กชื่อ/ })).toHaveCount(0)
  await finishedRound.click()
  await expect(page).toHaveURL(/attendance\/1$/)
  await expect(memberRow).toContainText('เข้าแล้ว')
  const download = page.waitForEvent('download')
  await page.getByRole('button', { name: 'ส่งออก Excel' }).click()
  expect((await download).suggestedFilename()).toBe('attendance-1-round-1.xlsx')
})
