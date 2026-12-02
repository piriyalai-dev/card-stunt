/**
 * 🧭 ความจำ "เข้าฝั่งไหน" ของผู้ใช้ (Pixel / Stand)
 * เก็บต่อ user id · ถ้าอ่าน/เขียนไม่ได้ (private mode) ให้ทำงานต่อได้โดยไม่พัง
 */

export type AppChoice = 'pixel' | 'stand'

const BASE_KEY = 'pixelstand:app-choice:v1'

function storageKey(userId?: number | null): string {
  return userId ? `${BASE_KEY}:${userId}` : BASE_KEY
}

export function getAppChoice(userId?: number | null): AppChoice | null {
  try {
    const raw = localStorage.getItem(storageKey(userId))
    return raw === 'pixel' || raw === 'stand' ? raw : null
  } catch {
    return null
  }
}

export function setAppChoice(choice: AppChoice, userId?: number | null): void {
  try {
    localStorage.setItem(storageKey(userId), choice)
  } catch {
    /* private mode / storage ถูกบล็อก — ไม่เป็นไร */
  }
}

export function clearAppChoice(userId?: number | null): void {
  try {
    localStorage.removeItem(storageKey(userId))
  } catch {
    /* ignore */
  }
}

export function homeRouteName(
  choice: AppChoice | null,
): 'admin-home' | 'stand-home' | 'app-entry' {
  if (choice === 'pixel') return 'admin-home'
  if (choice === 'stand') return 'stand-home'
  return 'app-entry'
}

export function shouldShowLauncher(
  role: string | null | undefined,
  choice: AppChoice | null,
): boolean {
  return !!role && role !== 'student' && choice === null
}
