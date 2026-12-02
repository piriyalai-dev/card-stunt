<script setup lang="ts">
import { onMounted } from 'vue'
import { useRouter } from 'vue-router'
import { setAppChoice, type AppChoice } from '@/lib/appChoice'
import { useAuthStore } from '@/stores/auth'

/** 🧭 App launcher — เลือก Pixel หรือ Stand (จำchoice ต่อผู้ใช้) */
const router = useRouter()
const authStore = useAuthStore()

function choose(choice: AppChoice) {
  setAppChoice(choice, authStore.user?.id)
  void router.replace({
    name: choice === 'pixel' ? 'admin-home' : 'stand-home',
  })
}

function logout() {
  void authStore.logout()
}

onMounted(() => {
  if (authStore.role === 'student') {
    void router.replace({ name: 'viewer' })
  }
})
</script>

<template>
  <div class="launcher">
    <div class="launcher-inner">
      <header class="launcher-head">
        <div class="launcher-mark">P</div>
        <div>
          <h1>เลือกแอป</h1>
          <p>สวัสดี {{ authStore.displayName || '—' }} · เลือกฝั่งที่ต้องการทำงาน</p>
        </div>
      </header>

      <div class="launcher-grid">
        <button type="button" class="app-card app-card--pixel" @click="choose('pixel')">
          <span class="app-icon app-icon--pixel">
            <i class="bi bi-easel2" aria-hidden="true" />
          </span>
          <span class="app-body">
            <span class="app-title">Pixel Stand</span>
            <span class="app-desc">แปรอักษร · ตั้งแถว · ฉาก · คิวสด</span>
            <span class="app-tags">ระบบเดิมของงานแปรอักษรกีฬาสี</span>
          </span>
          <i class="bi bi-arrow-right app-arrow" aria-hidden="true" />
        </button>

        <button type="button" class="app-card app-card--stand" @click="choose('stand')">
          <span class="app-icon app-icon--stand">
            <i class="bi bi-music-note-beamed" aria-hidden="true" />
          </span>
          <span class="app-body">
            <span class="app-title">ระบบแสตนเชียร์</span>
            <span class="app-desc">ผังแสตน · ใบเพลง · ฟิล์มเฟรม · คุมซ้อม</span>
            <span class="app-tags">โหมดแสตนเชียร์แยกจาก Pixel</span>
          </span>
          <i class="bi bi-arrow-right app-arrow" aria-hidden="true" />
        </button>
      </div>

      <footer class="launcher-foot">
        <span>สลับแอปได้ตลอดจากเมนูของแต่ละฝั่ง</span>
        <button type="button" @click="logout">ออกจากระบบ</button>
      </footer>
    </div>
  </div>
</template>

<style scoped>
.launcher {
  display: grid;
  min-height: 100dvh;
  place-items: center;
  background: #09090b;
  color: #f4f4f5;
  font-family: 'Noto Sans Thai', sans-serif;
  padding: 24px;
}

.launcher-inner {
  width: 100%;
  max-width: 820px;
}

.launcher-head {
  display: flex;
  align-items: center;
  gap: 14px;
  margin-bottom: 28px;
}

.launcher-mark {
  display: grid;
  height: 46px;
  width: 46px;
  place-items: center;
  border-radius: 12px;
  background: #b91c1c;
  font-weight: 800;
  font-size: 20px;
  color: #fff;
}

.launcher-head h1 {
  margin: 0;
  font-size: 24px;
  font-weight: 700;
}

.launcher-head p {
  margin: 2px 0 0;
  color: #a1a1aa;
  font-size: 14px;
}

.launcher-grid {
  display: grid;
  gap: 16px;
}

@media (min-width: 720px) {
  .launcher-grid {
    grid-template-columns: 1fr 1fr;
  }
}

.app-card {
  display: flex;
  align-items: center;
  gap: 14px;
  border-radius: 14px;
  padding: 22px;
  text-align: left;
  border: 1px solid transparent;
  cursor: pointer;
  transition: transform 140ms ease, border-color 140ms ease;
}

.app-card:hover {
  transform: translateY(-2px);
}

.app-card--pixel {
  background: #f7f7f8;
  color: #1f2328;
  border-color: #e7e7ea;
}

.app-card--pixel:hover {
  border-color: #b91c1c;
}

.app-card--stand {
  background: #121214;
  color: #f4f4f5;
  border-color: #27272a;
}

.app-card--stand:hover {
  border-color: #548235;
}

.app-icon {
  display: grid;
  height: 48px;
  width: 48px;
  flex-shrink: 0;
  place-items: center;
  border-radius: 12px;
  font-size: 22px;
}

.app-icon--pixel {
  background: #fef2f2;
  color: #b91c1c;
}

.app-icon--stand {
  background: rgba(84, 130, 53, 0.18);
  color: #548235;
}

.app-body {
  display: flex;
  min-width: 0;
  flex: 1;
  flex-direction: column;
  gap: 3px;
}

.app-title {
  font-size: 18px;
  font-weight: 700;
}

.app-desc {
  font-size: 14px;
  opacity: 0.85;
}

.app-tags {
  font-size: 12px;
  opacity: 0.6;
}

.app-arrow {
  font-size: 18px;
  opacity: 0.5;
}

.launcher-foot {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  margin-top: 28px;
  color: #71717a;
  font-size: 13px;
}

.launcher-foot button {
  background: none;
  border: 0;
  color: #a1a1aa;
  cursor: pointer;
  font: inherit;
}

.launcher-foot button:hover {
  color: #f4f4f5;
}
</style>
