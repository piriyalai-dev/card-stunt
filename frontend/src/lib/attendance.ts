import type { AttendanceMember } from '@/types/attendance'

const dateTime = new Intl.DateTimeFormat('th-TH', {
  dateStyle: 'medium',
  timeStyle: 'medium',
  timeZone: 'Asia/Bangkok',
})

export function attendanceTime(value: string | null): string {
  return value ? dateTime.format(new Date(value)) : '—'
}

export function attendanceSeat(member: AttendanceMember): string {
  return member.row_label && member.seat_label
    ? `${member.row_label}${member.seat_label}`
    : `แถว ${member.row_index + 1} ที่ ${member.col_index + 1}`
}
