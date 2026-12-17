import { createApp, nextTick, ref } from 'vue'
import { afterEach, describe, expect, it } from 'vitest'
import StandStatusMap from '@/components/StandStatusMap.vue'
import {
  buildColGroups,
  buildOverviewTicks,
  describeStandOrientation,
  summarizeAttendanceSnapshot,
  visualToLogical,
  type StandMapCellData,
  type StandMapGeometry,
} from '@/lib/standMap'
import type { AttendanceMember } from '@/types/attendance'
import type { ReadinessSeatState } from '@/types/presence'

const stand9x33: StandMapGeometry = {
  id: 11,
  name: 'แสตนเหนือ',
  rows: 9,
  cols: 33,
  row_direction: 'bottom_to_top',
  col_direction: 'left_to_right',
  row_label_style: 'alpha',
  col_label_style: 'numeric',
  row_label_prefix: '',
  col_label_prefix: '',
  blocked_seats: [{ row: 0, col: 0 }],
}

describe('standMap helpers & StandStatusMap component', () => {
  const cleanups: Array<() => void> = []

  afterEach(() => {
    while (cleanups.length) cleanups.pop()?.()
    document.body.innerHTML = ''
  })

  it('แบ่ง 33 หลักเป็น 3 กลุ่มและวางเลขแกนตามทิศจริง', () => {
    const groups = buildColGroups(stand9x33)
    expect(groups.map((g) => g.label)).toEqual(['1–11', '12–22', '23–33'])
    expect(groups[1]?.colIndices[0]).toBe(11)
    expect(groups[1]?.colIndices[groups[1].colIndices.length - 1]).toBe(21)

    const ticks = buildOverviewTicks(stand9x33).filter((t) => t.show)
    expect(ticks.map((t) => t.label)).toEqual(['1', '6', '11', '17', '23', '28', '33'])
    expect(describeStandOrientation(stand9x33)).toBe('มองจากสนาม · A ล่าง · 1 ซ้าย')

    const flipped: StandMapGeometry = {
      ...stand9x33,
      row_direction: 'top_to_bottom',
      col_direction: 'right_to_left',
    }
    expect(buildColGroups(flipped).map((g) => g.label)).toEqual(['33–23', '22–12', '11–1'])
    expect(describeStandOrientation(flipped)).toBe('มองจากสนาม · A บน · 33 ซ้าย')
    expect(visualToLogical(0, 0, flipped)).toEqual({ row: 0, col: 32 })
  })

  it('summarizeAttendanceSnapshot นับผู้ผิดปกติเป็นสัดส่วนย่อยของผู้ที่พบการเข้าเว็บเท่านั้น (QA4 297/287/131)', () => {
    const members: AttendanceMember[] = Array.from({ length: 297 }, (_, idx) => ({
      roster_id: idx + 1,
      stand_id: 11,
      row_index: Math.floor(idx / 33),
      col_index: idx % 33,
      row_label: String.fromCharCode(65 + Math.floor(idx / 33)),
      seat_label: String((idx % 33) + 1),
      student_name: `นักเรียน ${idx + 1}`,
      student_code: String(10000 + idx),
      first_seen_at: idx < 287 ? '2026-12-15T08:31:00+07:00' : null,
      last_seen_at: idx < 287 ? '2026-12-15T09:15:00+07:00' : null,
      round_network: idx < 131 ? 'degraded' : idx < 287 ? 'healthy' : null,
    }))
    const states = new Map<number, ReadinessSeatState>()
    for (const m of members) {
      // แม้สมมติว่าคนที่ยังไม่พบการเข้าเว็บมีค่า stale หลงมา ก็ต้องไม่ถูกนับใน abnormalInPresent
      states.set(m.roster_id, m.first_seen_at ? (m.round_network ?? 'unknown') : 'degraded')
    }

    const summary = summarizeAttendanceSnapshot(members, states)
    expect(summary).toEqual({
      total: 297,
      present: 287,
      missing: 10,
      abnormalInPresent: 131,
    })
  })

  it('StandStatusMap ไม่มีปุ่มซูมบนหน้าปกติ และสลับกลุ่มหลัก/หลัก/แถวได้', async () => {
    const cells: Record<string, StandMapCellData> = {
      '4,16': {
        state: 'healthy',
        statusText: 'เชื่อมต่อดี',
        studentName: 'นักเรียน E17',
      },
      '1,8': {
        state: 'degraded',
        statusText: 'ไม่เสถียร',
        studentName: 'นักเรียน B9',
        alert: true,
      },
    }
    const clicked: Array<{ row: number; col: number }> = []
    const selected = ref<{ row: number; col: number } | null>({ row: 1, col: 8 })

    const host = document.createElement('div')
    document.body.appendChild(host)
    const app = createApp(StandStatusMap, {
      stand: stand9x33,
      cells,
      legend: [
        { state: 'healthy', label: 'เชื่อมต่อดี' },
        { state: 'degraded', label: 'ไม่เสถียร' },
      ],
      selected: selected.value,
      onSeatClick: (seat: { row: number; col: number }) => clicked.push(seat),
    })
    app.mount(host)
    cleanups.push(() => app.unmount())
    await nextTick()

    const text = host.textContent ?? ''
    expect(text).not.toContain('ย่อช่อง')
    expect(text).not.toContain('ขยายช่อง')
    expect(text).not.toContain('พอดีจอ')
    expect(text).not.toContain('เต็มจอ')

    expect(host.querySelector('[role="img"]')?.getAttribute('aria-label')).toContain('A ล่าง · 1 ซ้าย')

    // เริ่มต้น selected อยู่ที่ B9 (col 8 -> กลุ่ม 1–11)
    const b9Btn = Array.from(host.querySelectorAll('button')).find((b) =>
      b.textContent?.includes('B9'),
    )
    expect(b9Btn?.getAttribute('aria-current')).toBe('true')

    // กดกลุ่ม 12–22 เพื่อไปหลัก 12
    const group12Btn = Array.from(host.querySelectorAll('button')).find(
      (b) => b.textContent?.trim() === '12–22',
    )
    group12Btn?.click()
    await nextTick()
    const select = host.querySelector('select[aria-label="เลือกหลัก"]') as HTMLSelectElement
    expect(select.value).toBe('11')

    // เลือกหลัก 17 (colIndex 16) แล้วคลิกแถว E17
    select.value = '16'
    select.dispatchEvent(new Event('change'))
    await nextTick()

    const e17Btn = Array.from(host.querySelectorAll('button')).find((b) =>
      b.textContent?.includes('E17'),
    )
    expect(e17Btn).toBeDefined()
    e17Btn?.click()
    expect(clicked).toEqual([{ row: 4, col: 16 }])
  })
})
