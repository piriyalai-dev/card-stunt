<script setup lang="ts">
import { onMounted } from 'vue'
import { useRouter } from 'vue-router'
import { getAppChoice, homeRouteName } from '@/lib/appChoice'
import { useAuthStore } from '@/stores/auth'

/** 🚪 ทางเข้า — พาไป launcher (ครั้งแรก) หรือแอปที่จำไว้ */
const router = useRouter()
const authStore = useAuthStore()

onMounted(() => {
  if (authStore.role === 'student') {
    void router.replace({ name: 'viewer' })
    return
  }

  const choice = getAppChoice(authStore.user?.id)
  if (!choice) {
    void router.replace({ name: 'launcher' })
    return
  }
  void router.replace({ name: homeRouteName(choice) })
})
</script>

<template>
  <div
    style="
      display: grid;
      min-height: 100dvh;
      place-items: center;
      background: #09090b;
      color: #f4f4f5;
      font-family: 'Noto Sans Thai', sans-serif;
    "
  >
    <p>กำลังพาไปแอปของคุณ…</p>
  </div>
</template>
