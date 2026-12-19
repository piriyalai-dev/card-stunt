import { expect, test } from '@playwright/test'
import { mockAdminApi } from './fixtures'
import type { AttendanceDetail, AttendanceNetworkHistory, AttendanceRound } from '../src/types/attendance'

test('attendance opens a round, inspects the 2-level stand map, and keeps the stopped round snapshot isolated', async ({ page }) => {
  await mockAdminApi(page)
  const opened = '2026-12-14T09:00:00Z'
  const arrived = '2026-12-14T09:01:00Z'
  const ended = '2026-12-14T10:00:00Z'
  const rounds: AttendanceRound[] = []
  let active: AttendanceRound | undefined
  let firstRoundHasArrival = false
  let nextRoundId = 1
  let readinessCallsAfterStop = 0

  await page.route('**/api/v1/events/1/readiness', route => {
    if (rounds.some(r => r.id === 1 && r.ended_at !== null) && !active) {
      readinessCallsAfterStop += 1
    }
    return route.fulfill({
      json: {
        event_id: 1,
        presence_available: true,
        stands: [{
          seats: [{
            roster_id: 11,
            state: 'degraded',
            reason: 'high_rtt',
            network: { srtt_ms: 920 },
          }],
        }],
      },
    })
  })
  await page.route('**/api/v1/events/1/attendance/rounds**', async (route) => {
    const path = new URL(route.request().url()).pathname.split('/rounds')[1]
    if (!path && route.request().method() === 'POST') {
      active = { id: nextRoundId++, started_at: opened, ended_at: null }
      rounds.unshift(active)
      return route.fulfill({ status: 201, json: active })
    }
    if (!path) {
      return route.fulfill({
        json: {
          active_round_id: active?.id ?? null, items: rounds, next_before: null, presence_enabled: true,
        },
      })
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
          round_network: null,
        },
        {
          roster_id: 13, stand_id: 10, row_index: 19, col_index: 19, row_label: 'T', seat_label: '20',
          student_name: 'นักเรียนท้ายแสตน', student_code: '10003', first_seen_at: null, last_seen_at: null,
          round_network: null,
        },
      ],
    }
    return route.fulfill({ json: attendance })
  })

  await page.goto('/admin/events/1')
  await page.getByRole('navigation', { name: 'เมนูงาน' }).getByRole('button', { name: 'เพิ่มเติม', exact: true }).click()
  await page.getByRole('button', { name: /เอกสารและรายงาน/ }).click()
  await page.getByRole('dialog').getByRole('link', { name: /สถิติการเข้าใช้งาน/ }).click()
  await expect(page.getByText('ยังไม่มีรอบสถิติ')).toBeVisible()
  await page.getByRole('button', { name: 'เริ่มเก็บสถิติ' }).click()

  const memberRow = page.getByRole('row').filter({ hasText: 'นักเรียน ก' })
  await expect(memberRow).toContainText('ยังไม่พบการเข้าเว็บ')
  firstRoundHasArrival = true
  await expect(memberRow).toContainText('พบการเข้าเว็บ')

  // หน้าปกติต้องไม่มีปุ่ม zoom/fullscreen 4 ปุ่มเรียงกัน
  await expect(page.getByRole('button', { name: /ย่อช่อง|ขยายช่อง|พอดีจอ|เปิดเต็มจอ/ })).toHaveCount(0)

  // เปิดแผง "เปิดผังรอบนี้" และใช้งานผัง 2 ระดับ (เลือกกลุ่มหลัก + หลัก + รายการ >=48px)
  const openMapBtn = page.getByRole('button', { name: 'เปิดผังรอบนี้' })
  await openMapBtn.click()
  const full = page.getByRole('dialog', { name: 'ผังรอบนี้ แสตนกลาง' })
  await expect(full).toBeVisible()

  // เลือกหลัก 20 ในกลุ่มท้ายแล้วแตะแถว T20 (นักเรียนท้ายแสตน)
  await full.getByLabel('เลือกหลัก').selectOption('19')
  await full.getByRole('button', { name: /T20.*นักเรียนท้ายแสตน/ }).click()
  const lastSeat = page.getByRole('dialog', { name: /นักเรียนท้ายแสตน/ })
  await expect(lastSeat).toBeVisible()
  await lastSeat.getByRole('button', { name: 'ปิด', exact: true }).click()

  // กลับไปหลัก 1 แล้วเปิดประวัตินักเรียน ก -> กด Escape ปิดเฉพาะ modal ประวัติ
  await full.getByLabel('เลือกหลัก').selectOption('0')
  await full.getByRole('button', { name: /A1.*นักเรียน ก/ }).click()
  const history = page.getByRole('dialog', { name: /นักเรียน ก/ })
  await expect(history).toContainText('นักเรียน ก')
  await expect(history).toContainText(/ping สูง.*920 ms/)
  await expect(history.getByRole('cell', { name: '42 ms' })).toBeVisible()
  await page.keyboard.press('Escape')
  await expect(history).toHaveCount(0)
  await expect(full).toBeVisible()

  // ปิดแผงผังรอบแล้วคืน focus กลับปุ่ม "เปิดผังรอบนี้"
  await full.getByRole('button', { name: 'ปิดแผง' }).click()
  await expect(full).toHaveCount(0)
  await expect(openMapBtn).toBeFocused()

  await page.getByLabel('กรองสถานะการเข้า').selectOption('missing')
  await expect(memberRow).toHaveCount(0)
  await expect(page.getByRole('row').filter({ hasText: 'นักเรียน ข' })).toBeVisible()
  await page.getByLabel('กรองสถานะการเข้า').selectOption('all')

  // หยุดรอบ -> แสดง "สิ้นสุดแล้ว" และไม่นำค่าสด (degraded) มาทับ snapshot (healthy)
  await page.getByRole('button', { name: 'หยุดรอบที่กำลังเปิด' }).click()
  await page.getByRole('button', { name: 'ยืนยันหยุดรอบ' }).click()
  await expect(page.getByText('สิ้นสุดแล้ว', { exact: true })).toBeVisible()
  await expect(memberRow).not.toContainText('พบค่าผิดปกติ')

  await page.getByRole('link', { name: 'กลับรายการรอบ' }).click()
  const finishedRound = page.getByRole('link', { name: /สิ้นสุดแล้ว/ })
  await expect(finishedRound).toBeVisible()
  await page.getByRole('button', { name: 'เริ่มเก็บสถิติ' }).click()
  await expect(memberRow).toContainText('ยังไม่พบการเข้าเว็บ')
  await expect(page.getByRole('menuitem', { name: 'ลบรอบสถิติ' })).toHaveCount(0)
  const menu = page.getByRole('button', { name: 'ตัวเลือกรอบสถิติ' })
  await menu.click()
  await page.getByRole('menuitem', { name: 'ลบรอบสถิติ' }).click()
  const confirm = page.getByRole('dialog', { name: 'ลบรอบสถิติ' })
  await expect(confirm).toContainText('การเก็บสถิติของรอบนี้จะหยุดทันที')
  await confirm.getByRole('button', { name: 'ยกเลิก' }).click()
  await expect(confirm).toHaveCount(0)
  await expect(page).toHaveURL(/attendance\/2$/)

  await menu.click()
  await page.getByRole('menuitem', { name: 'ลบรอบสถิติ' }).click()
  await confirm.getByRole('button', { name: 'ยืนยันลบรอบ' }).click()
  await expect(page).toHaveURL(/attendance$/)
  await expect(page.getByRole('link', { name: /กำลังเก็บสถิติ/ })).toHaveCount(0)

  const callsBeforeFinishedOpen = readinessCallsAfterStop
  await finishedRound.click()
  await expect(page).toHaveURL(/attendance\/1$/)
  await expect(memberRow).toContainText('พบการเข้าเว็บ')
  expect(readinessCallsAfterStop).toBe(callsBeforeFinishedOpen)

  const download = page.waitForEvent('download')
  await page.getByRole('button', { name: 'ส่งออก Excel' }).click()
  expect((await download).suggestedFilename()).toBe('attendance-1-round-1.xlsx')
})
