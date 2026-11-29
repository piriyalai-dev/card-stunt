// 🧹 Self-destruct service worker — Pixel ไม่เป็น standalone PWA อีกต่อไป
// ลบ cache เก่าทั้งหมด + unregister ตัวเอง (เครื่องที่เคยแคช SW เก่าไว้จะถูกปลด)
self.addEventListener('install', () => {
  self.skipWaiting()
})

self.addEventListener('activate', (event) => {
  event.waitUntil(
    (async () => {
      const keys = await caches.keys()
      await Promise.all(keys.map((k) => caches.delete(k)))
      await self.registration.unregister()
    })(),
  )
})
