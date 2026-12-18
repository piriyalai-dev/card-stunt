<script setup lang="ts">
/**
 * 🗺️ ผังแสตน 3 ชั้นสำหรับจอคุม/ทีมเดิน (B4-2)
 *
 * - ชั้น "ความพร้อม" (ready): ยืนยันแล้ว / ยังไม่ยืนยัน / ยกเว้น
 * - ชั้น "เชื่อมต่อ" (connection): reuse `e/readiness` (healthy/degraded/unreachable/unknown)
 * - ชั้น "ขอช่วย" (issues): ที่นั่งที่มีเรื่องค้าง
 *
 * ห่อ `StandStatusMap` (ผังอ่านอย่างเดียว 2 ระดับ + กลุ่มหลัก + legend ข้อความคู่สี) —
 * projection นี้ไม่มีชื่อ/รหัส จึงเหมาะกับผู้คุม/ทีมเดินที่เห็นแค่สถานะ
 */
import { computed } from 'vue'
import StandStatusMap from '@/components/StandStatusMap.vue'
import type { StandLegendItem, StandMapCellData } from '@/lib/standMap'
import type { FieldSeatMap, StandOut } from '@/types/domain'
import type { EventReadiness } from '@/types/presence'

export type FieldMapLayer = 'ready' | 'connection' | 'issues'

const props = defineProps<{
  stand: StandOut
  seatMap: FieldSeatMap | null
  readiness: EventReadiness | null
  layer: FieldMapLayer
}>()

const emit = defineEmits<{ 'seat-click': [seat: { row: number; col: number }] }>()

function key(row: number, col: number): string {
  return `${row},${col}`
}

const readinessStand = computed(() =>
  props.readiness?.stands.find((s) => s.id === props.stand.id) ?? null,
)

const connectionCells = computed<Record<string, StandMapCellData>>(() => {
  const out: Record<string, StandMapCellData> = {}
  for (const seat of readinessStand.value?.seats ?? []) {
    out[key(seat.row_index, seat.col_index)] = { state: seat.state, statusText: seat.state }
  }
  return out
})

const readyCells = computed<Record<string, StandMapCellData>>(() => {
  const out: Record<string, StandMapCellData> = {}
  for (const s of props.seatMap?.seats ?? []) {
    if (s.stand_id !== props.stand.id) continue
    if (s.required && s.ready) {
      out[key(s.row, s.col)] = { state: 'healthy', statusText: 'ยืนยันแล้ว' }
    } else if (s.exception) {
      out[key(s.row, s.col)] = { state: 'degraded', statusText: 'ยกเว้น', note: 'ยกเว้น' }
    } else if (s.required) {
      out[key(s.row, s.col)] = { state: 'unknown', statusText: 'ยังไม่ยืนยัน' }
    } else {
      out[key(s.row, s.col)] = { state: 'empty', statusText: 'ว่าง' }
    }
  }
  return out
})

const issueCells = computed<Record<string, StandMapCellData>>(() => {
  const out: Record<string, StandMapCellData> = {}
  for (const s of props.seatMap?.seats ?? []) {
    if (s.stand_id !== props.stand.id) continue
    if (s.has_issue) {
      out[key(s.row, s.col)] = { state: 'degraded', statusText: 'ขอช่วย', alert: true }
    }
  }
  return out
})

const cells = computed(() => {
  if (props.layer === 'connection') return connectionCells.value
  if (props.layer === 'issues') return issueCells.value
  return readyCells.value
})

const legend = computed<StandLegendItem[]>(() => {
  if (props.layer === 'connection') {
    return [
      { state: 'healthy', label: 'เชื่อมต่อ' },
      { state: 'degraded', label: 'เชื่อมต่อไม่เสถียร' },
      { state: 'unreachable', label: 'ติดต่อไม่ได้' },
      { state: 'unknown', label: 'ไม่ทราบ' },
      { state: 'blocked', label: 'ช่องปิด' },
    ]
  }
  if (props.layer === 'issues') {
    return [
      { state: 'degraded', label: 'ขอช่วย' },
      { state: 'empty', label: 'ไม่มีเรื่อง' },
      { state: 'blocked', label: 'ช่องปิด' },
    ]
  }
  return [
    { state: 'healthy', label: 'ยืนยันแล้ว' },
    { state: 'unknown', label: 'ยังไม่ยืนยัน' },
    { state: 'degraded', label: 'ยกเว้น' },
    { state: 'blocked', label: 'ช่องปิด' },
  ]
})
</script>

<template>
  <StandStatusMap
    :stand="stand"
    :cells="cells"
    :legend="legend"
    :show-detail-trigger="false"
    :empty-text="layer === 'connection' ? 'ไม่ทราบ' : layer === 'issues' ? 'ไม่มีเรื่อง' : 'ว่าง'"
    @seat-click="emit('seat-click', $event)"
  />
</template>
