<!-- eslint-disable vue/multi-word-component-names -- ชื่อตาม spec (หน้า SSO callback) -->
<script setup lang="ts">
import { onMounted, ref } from 'vue';
import { useRoute, useRouter } from 'vue-router';
import { useAuthStore } from '@/stores/auth';

const route = useRoute();
const router = useRouter();
const authStore = useAuthStore();

const state = ref<'loading' | 'error'>('loading');
const errorMessage = ref('');

// ปลายทางใน Pixel — รับเฉพาะ relative path ปลอดภัย (กัน open redirect)
function safeNext(raw: unknown): string {
  const v = Array.isArray(raw) ? raw[0] : raw;
  if (typeof v !== 'string') return '/';
  if (!v.startsWith('/') || v.startsWith('//') || v.includes('\\')) return '/';
  return v;
}

async function exchange() {
  state.value = 'loading';
  errorMessage.value = '';
  const ticket = route.query.ticket;
  if (!ticket || typeof ticket !== 'string') {
    state.value = 'error';
    errorMessage.value = 'ไม่มี ticket — เข้าผ่านเมนู "แปรอักษร" ของ PIRIvoice ใหม่';
    return;
  }
  try {
    // ⚠️ ลบ ticket ออกจาก address bar ทันที (กัน leak ผ่าน history/referrer/log)
    window.history.replaceState({}, '', '/auth/sso-callback');
    await authStore.ssoLogin(ticket);
    router.replace(safeNext(route.query.next));
  } catch (e) {
    state.value = 'error';
    errorMessage.value =
      typeof e === 'string' ? e : e instanceof Error ? e.message : 'ไม่สามารถเชื่อมต่อได้';
  }
}

onMounted(exchange);
</script>

<template>
  <div class="flex min-h-screen flex-col items-center justify-center px-6 py-12 text-center">
    <template v-if="state === 'loading'">
      <i class="bi bi-arrow-repeat animate-spin text-5xl text-brand"></i>
      <p class="mt-5 text-lg font-bold text-stone-900">กำลังเข้าสู่ระบบแปรอักษร…</p>
      <p class="mt-1 text-sm text-stone-500">กรุณารอสักครู่</p>
    </template>

    <template v-else>
      <i class="bi bi-exclamation-triangle-fill text-5xl text-amber-500"></i>
      <p class="mt-5 text-lg font-bold text-stone-900">เข้าสู่ระบบไม่สำเร็จ</p>
      <p class="mt-1 max-w-sm text-sm text-stone-500">{{ errorMessage }}</p>
      <button
        type="button"
        class="mt-6 rounded-xl bg-brand px-5 py-2.5 text-sm font-bold text-white transition-colors hover:bg-brand-strong"
        @click="exchange"
      >
        ลองใหม่
      </button>
    </template>
  </div>
</template>
