const CODE_PATTERN = /^CODE_(\d+)$/

/** หารหัสฉากถัดไปในรูปแบบ CODE_01..CODE_99, CODE_100 จากค่ามากสุดที่มีอยู่ */
export function nextStuntCode(stunts: ReadonlyArray<{ code: string }>): string {
  let max = 0
  for (const stunt of stunts) {
    const match = CODE_PATTERN.exec(stunt.code.trim())
    if (!match) continue
    const num = Number.parseInt(match[1]!, 10)
    if (Number.isSafeInteger(num) && num > max) max = num
  }
  return `CODE_${String(max + 1).padStart(2, '0')}`
}
