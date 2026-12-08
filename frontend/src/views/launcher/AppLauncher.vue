<script setup lang="ts">
import { onMounted } from 'vue'
import { useRouter } from 'vue-router'
import { setAppChoice, type AppChoice } from '@/lib/appChoice'
import { exitToHost } from '@/services/hostBridge'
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

function goBackToPirivoice() {
  exitToHost()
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
          <h1>PIRIvoice Clean Workspace</h1>
          <p>สวัสดี {{ authStore.displayName || '—' }} · เลือกพื้นที่ทำงานที่ต้องการ</p>
        </div>
      </header>

      <div class="launcher-grid">
        <button type="button" class="app-card app-card--stand" @click="choose('stand')">
          <span class="app-icon app-icon--stand">
            <i class="bi bi-music-note-beamed" aria-hidden="true" />
          </span>
          <span class="app-body">
            <span class="app-title">ระบบแสตนเชียร์ (PIRIvoice Stand)</span>
            <span class="app-desc">จัดผังที่นั่ง แจกอุปกรณ์ซ้าย-ขวา ออกแบบท่าเชียร์ตามจังหวะเพลง ซ้อม และพิมพ์ใบคิวรายแถว/รายคน</span>
            <span class="app-tags">ผังแสตน · รายชื่อ · อุปกรณ์ · เพลงและท่าเชียร์ · พิมพ์ A4</span>
          </span>
          <i class="bi bi-arrow-right app-arrow" aria-hidden="true" />
        </button>

        <button type="button" class="app-card app-card--pixel" @click="choose('pixel')">
          <span class="app-icon app-icon--pixel">
            <i class="bi bi-easel2" aria-hidden="true" />
          </span>
          <span class="app-body">
            <span class="app-title">ระบบแปรอักษรแผ่นป้าย (Pixel Stand)</span>
            <span class="app-desc">ออกแบบภาพพิกเซลบนป้าย 5×5 แปลงรูปภาพเป็นรหัสสี ซ้อมเปิดแผ่นป้าย และส่งออกสมุดโค้ดรายที่นั่ง</span>
            <span class="app-tags">ป้าย 5×5 · ชุดสี Side A/B · แปลงรูปภาพ · 3D · ส่งออก</span>
          </span>
          <i class="bi bi-arrow-right app-arrow" aria-hidden="true" />
        </button>
      </div>

      <footer class="launcher-foot">
        <span>สลับแอปได้ตลอดจากเมนูของแต่ละฝั่ง</span>
        <div class="launcher-foot-actions">
          <button type="button" @click="goBackToPirivoice">
            <i class="bi bi-arrow-left" aria-hidden="true" /> กลับสู่ PIRIvoice
          </button>
          <button type="button" @click="logout">ออกจากระบบ</button>
        </div>
      </footer>
    </div>
  </div>
</template>

<style scoped>
.launcher {
  display: grid;
  min-height: 100dvh;
  place-items: center;
  background: #f5f6f8;
  color: #20242c;
  font-family: 'Noto Sans Thai', 'Leelawadee UI', Tahoma, system-ui, sans-serif;
  padding: 24px;
}

.launcher-inner {
  width: 100%;
  max-width: 860px;
}

.launcher-head {
  display: flex;
  align-items: center;
  gap: 14px;
  margin-bottom: 28px;
}

.launcher-mark {
  display: grid;
  height: 44px;
  width: 44px;
  place-items: center;
  border-radius: 10px;
  background: #a92132;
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
  color: #626b78;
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
  border-radius: 10px;
  padding: 20px;
  text-align: left;
  border: 1px solid #dce0e6;
  background: #ffffff;
  color: #20242c;
  cursor: pointer;
  transition: transform 140ms ease, border-color 140ms ease;
}

.app-card:hover {
  transform: translateY(-1px);
  border-color: #a92132;
}

.app-icon {
  display: grid;
  height: 44px;
  width: 44px;
  flex-shrink: 0;
  place-items: center;
  border-radius: 8px;
  font-size: 20px;
}

.app-icon--pixel {
  background: #fcebed;
  color: #a92132;
}

.app-icon--stand {
  background: #fcebed;
  color: #a92132;
}

.app-body {
  display: flex;
  min-width: 0;
  flex: 1;
  flex-direction: column;
  gap: 4px;
}

.app-title {
  font-size: 16px;
  font-weight: 700;
}

.app-desc {
  color: #626b78;
  font-size: 13px;
  line-height: 1.45;
}

.app-tags {
  color: #626b78;
  font-size: 12px;
}

.app-arrow {
  color: #626b78;
  font-size: 18px;
}

.launcher-foot {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  margin-top: 24px;
  color: #626b78;
  font-size: 13px;
}

.launcher-foot-actions {
  display: flex;
  align-items: center;
  gap: 16px;
}

.launcher-foot button {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  min-height: 44px;
  background: none;
  border: 0;
  color: #626b78;
  cursor: pointer;
  font: inherit;
}

.launcher-foot button:hover {
  color: #20242c;
}
</style>
