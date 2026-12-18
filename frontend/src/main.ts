import { createApp } from 'vue'
import { createPinia } from 'pinia'
import './assets/main.css'
import './styles/stand.css'
import './styles/pixel-reference.css'

import App from './App.vue'
import router from './router'

const app = createApp(App)

app.use(createPinia())
app.use(router)

app.mount('#app')

// 🧹 Self-destruct PWA — ลบ service worker เก่าที่เคยแคชไว้ (Pixel ไม่เป็น standalone PWA อีกต่อไป)
if ('serviceWorker' in navigator) {
  navigator.serviceWorker.getRegistrations().then((regs) => {
    regs.forEach((r) => r.unregister())
  })
}
