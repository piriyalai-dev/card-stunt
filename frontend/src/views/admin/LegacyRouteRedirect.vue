<script setup lang="ts">
/**
 * 🔀 Smart Redirect สำหรับ route เก่า (`/admin/staff-seats`, `/admin/students`, `/admin/positions/export`)
 * ส่งผู้ใช้ไปยังหน้าใหม่ใน Event Workspace ของงานที่เลือก (หรือ active/งานแรก) โดยอัตโนมัติ
 * แต่ถ้าระบุ `?event=<id>` เจาะจงแล้วไม่พบงานนั้น ให้กลับหน้างานทั้งหมดเพื่อเลือกใหม่ก่อนเขียน (ห้ามเดาไปงานอื่น)
 */
import { onMounted } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { listEvents } from '@/services/events'

const route = useRoute()
const router = useRouter()

onMounted(async () => {
  const target = route.meta.redirectTarget as 'roster-seats' | 'roster-rooms' | 'exports' | undefined
  try {
    const events = await listEvents()
    const rawEvent = typeof route.query.event === 'string' ? route.query.event.trim() : ''
    let chosen
    if (rawEvent !== '') {
      const qEvent = Number(rawEvent)
      chosen = Number.isInteger(qEvent) && qEvent > 0
        ? events.find((e) => e.id === qEvent)
        : undefined
      if (!chosen) {
        await router.replace({ name: 'admin-home' })
        return
      }
    } else {
      chosen = events.find((e) => e.status === 'active') ?? events[0]
    }
    if (!chosen) {
      await router.replace({ name: 'admin-home' })
      return
    }
    if (target === 'exports') {
      const level = typeof route.query.level === 'string' ? route.query.level : undefined
      await router.replace({
        name: 'event-exports',
        params: { eventId: chosen.id },
        query: level ? { level } : undefined,
      })
      return
    }
    await router.replace({
      name: 'event-roster-legacy',
      params: { eventId: chosen.id },
      query: { tab: target === 'roster-rooms' ? 'rooms' : 'seats' },
    })
  } catch {
    await router.replace({ name: 'admin-home' })
  }
})
</script>

<template>
  <div class="py-12 text-center text-sm text-ink-3">กำลังพาไปยังหน้าจัดการงาน…</div>
</template>
