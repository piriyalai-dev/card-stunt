import { onBeforeUnmount, onMounted, ref } from 'vue'

/**
 * 📐 ตรวจจับสภาพ shell ที่ต้องปรับ layout เชิงโครงสร้าง:
 * - `isLargeFont`: root font-size >= 24px (เช่น อักษร 200%) -> ให้แถบนำทางเข้าสู่ flow ปกติ ไม่บังแถว
 * - `isShortLandscape`: หน้าจอกว้างปานกลางแต่เตี้ย (เช่น 844×390) -> ย้าย bottom bar เป็น left rail 82px
 */
export function useShellLayout() {
  const isLargeFont = ref(false)
  const isShortLandscape = ref(false)

  let mql: MediaQueryList | undefined
  let observer: MutationObserver | undefined

  function readRootFontScale(): void {
    if (typeof window === 'undefined' || typeof document === 'undefined') return
    const px = Number.parseFloat(window.getComputedStyle(document.documentElement).fontSize)
    isLargeFont.value = Number.isFinite(px) && px >= 24
  }

  function updateShortLandscape(): void {
    isShortLandscape.value = mql?.matches ?? false
  }

  onMounted(() => {
    readRootFontScale()
    if (typeof window !== 'undefined' && typeof window.matchMedia === 'function') {
      mql = window.matchMedia('(min-width: 640px) and (max-width: 1023px) and (max-height: 450px)')
      updateShortLandscape()
      mql.addEventListener('change', updateShortLandscape)
    }
    if (typeof window !== 'undefined') {
      window.addEventListener('resize', readRootFontScale)
    }
    if (typeof MutationObserver !== 'undefined' && typeof document !== 'undefined') {
      observer = new MutationObserver(readRootFontScale)
      observer.observe(document.documentElement, { attributes: true, attributeFilter: ['style', 'class'] })
    }
  })

  onBeforeUnmount(() => {
    mql?.removeEventListener('change', updateShortLandscape)
    if (typeof window !== 'undefined') {
      window.removeEventListener('resize', readRootFontScale)
    }
    observer?.disconnect()
  })

  return { isLargeFont, isShortLandscape }
}
