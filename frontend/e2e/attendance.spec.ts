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

  await page.route('**/api/v1/events/1/attendance/rounds**', async (route) => {
    const path = new URL(route.request().url()).pathname.split('/rounds')[1]
    if (!path && route.request().method() === 'POST') {
      active = { id: rounds.length + 1, started_at: opened, ended_at: null }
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
      stands: [{
        id: 10, name: 'แสตนกลาง', rows: 1, cols: 2, row_direction: 'bottom_to_top',
        col_direction: 'left_to_right', row_label_style: 'alpha', col_label_style: 'numeric',
        row_label_prefix: '', col_label_prefix: '', blocked_seats: [],
      }],
      members: [
        {
          roster_id: 11, stand_id: 10, row_index: 0, col_index: 0, row_label: 'A', seat_label: '1',
          student_name: 'นักเรียน ก', student_code: '10001',
          first_seen_at: round.id === 1 && firstRoundHasArrival ? arrived : null,
          last_seen_at: round.id === 1 && firstRoundHasArrival ? arrived : null,
        },
        {
          roster_id: 12, stand_id: 10, row_index: 0, col_index: 1, row_label: 'A', seat_label: '2',
          student_name: 'นักเรียน ข', student_code: '10002', first_seen_at: null, last_seen_at: null,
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

  await page.getByLabel('ผังเช็กชื่อ แสตนกลาง').click({ position: { x: 54, y: 34 } })
  const history = page.getByRole('dialog')
  await expect(history).toContainText('นักเรียน ก')
  await expect(history.getByRole('cell', { name: '42 ms' })).toBeVisible()
  await page.keyboard.press('Escape')
  await expect(history).toHaveCount(0)

  await page.getByLabel('กรองสถานะการเข้า').selectOption('missing')
  await expect(memberRow).toHaveCount(0)
  await expect(page.getByRole('row').filter({ hasText: 'นักเรียน ข' })).toBeVisible()
  await page.getByLabel('กรองสถานะการเข้า').selectOption('all')

  await page.getByRole('button', { name: 'หยุดรอบที่กำลังเปิด' }).click()
  await page.getByRole('button', { name: 'ยืนยันหยุดรอบ' }).click()
  await expect(page.getByText(/สิ้นสุด/)).toBeVisible()
  await page.getByRole('button', { name: 'เพิ่มรอบเช็กชื่อ' }).click()
  await expect(memberRow).toContainText('ยังไม่พบการเข้า')
  await page.getByLabel('รอบเช็กชื่อ').selectOption('1')
  await expect(memberRow).toContainText('เข้าแล้ว')
  const download = page.waitForEvent('download')
  await page.getByRole('button', { name: 'ส่งออก Excel' }).click()
  expect((await download).suggestedFilename()).toBe('attendance-1-round-1.xlsx')
})
