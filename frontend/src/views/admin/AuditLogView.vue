<script setup lang="ts">
/**
 * 🕵️ บันทึกการใช้งาน (admin — VIEW_AUDIT_LOG)
 *
 * รายการ audit_logs — กรองตาม action / service / status / entity + ค้นหาข้อความ
 * โหลดเพิ่มแบบ cursor (สร้างเวลา DESC)
 */
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import PixelIcon from '@/components/pixel/PixelIcon.vue'
import PixelTitle from '@/components/pixel/PixelTitle.vue'
import { errorMessage, formatDateTime } from '@/lib/format'
import * as auditService from '@/services/audit'
import type { AuditLogOptions, AuditLogOut } from '@/types/domain'

const items = ref<AuditLogOut[]>([])
const options = ref<AuditLogOptions>({ actions: [], statuses: [], entity_types: [], service_names: [] })
const loading = ref(true)
const loadingMore = ref(false)
const error = ref('')
const nextCursor = ref<string | null>(null)
const hasMore = ref(false)
let loadSequence = 0
let searchTimer: number | undefined

// filters
const q = ref('')
const action = ref('')
const serviceName = ref('')
const status = ref('')
const entityType = ref('')

// tone map for the reference `.pill` (success = green, error = red, other = neutral)
const STATUS_BADGE: Record<string, string> = {
  success: 'yes',
  error: 'error',
}

function statusClass(s: string): string {
  return STATUS_BADGE[s] ?? ''
}

function statusLabel(s: string): string {
  return s === 'success' ? 'สำเร็จ' : s === 'error' ? 'ล้มเหลว' : s
}

/** แสดง diff ของค่าเก่า/ใหม่ — บีบ JSON ให้อ่านได้ใน 1–2 บรรทัด */
function jsonText(v: unknown): string {
  if (v === null || v === undefined) return ''
  try {
    return typeof v === 'string' ? v : JSON.stringify(v)
  } catch {
    return String(v)
  }
}

const hasFilters = computed(
  () => !!(q.value || action.value || serviceName.value || status.value || entityType.value),
)

async function load(reset = true): Promise<void> {
  if (!reset && (loading.value || loadingMore.value || !nextCursor.value)) return
  const sequence = ++loadSequence
  if (reset) {
    loading.value = true
    nextCursor.value = null
    hasMore.value = false
    loadingMore.value = false
  } else {
    loadingMore.value = true
  }
  error.value = ''
  try {
    const page = await auditService.listAuditLogs({
      q: q.value.trim() || undefined,
      action: action.value || undefined,
      service_name: serviceName.value || undefined,
      status: status.value || undefined,
      entity_type: entityType.value || undefined,
      cursor: nextCursor.value ?? undefined,
    })
    if (sequence !== loadSequence) return
    items.value = reset ? page.items : [...items.value, ...page.items]
    nextCursor.value = page.next_cursor
    hasMore.value = page.has_more
  } catch (e) {
    if (sequence === loadSequence) error.value = errorMessage(e)
  } finally {
    if (sequence === loadSequence) {
      loading.value = false
      loadingMore.value = false
    }
  }
}

async function loadOptions(): Promise<void> {
  try {
    options.value = await auditService.getAuditOptions()
  } catch {
    /* options เป็นของเสริม — โหลดไม่ได้ก็ยังกรองผ่านช่องค้นหาได้ */
  }
}

watch(q, () => {
  loadSequence += 1
  window.clearTimeout(searchTimer)
  loading.value = true
  hasMore.value = false
  searchTimer = window.setTimeout(() => void load(), 300)
}, { flush: 'sync' })

watch([action, serviceName, status, entityType], () => {
  window.clearTimeout(searchTimer)
  void load()
}, { flush: 'sync' })

onBeforeUnmount(() => {
  loadSequence += 1
  window.clearTimeout(searchTimer)
})

onMounted(() => {
  void loadOptions()
  void load(true)
})
</script>

<template>
  <div class="pixel-ref audit-page">
    <PixelTitle title="บันทึกการใช้งาน" />
    <p class="page-desc">ทุกการสร้าง/แก้ไข/ลบ — กรองและค้นหาย้อนหลังได้</p>

    <!-- filters -->
    <section class="card filterCard">
      <div class="filters">
        <label class="search">
          <PixelIcon name="search" />
          <input
            v-model="q"
            type="search"
            placeholder="ค้นหา actor / entity / endpoint…"
          />
        </label>
        <div class="filterSelects">
          <select v-model="action">
            <option value="">ทุก action</option>
            <option v-for="a in options.actions" :key="a" :value="a">{{ a }}</option>
          </select>
          <select v-model="serviceName">
            <option value="">ทุก service</option>
            <option v-for="s in options.service_names" :key="s" :value="s">{{ s }}</option>
          </select>
          <select v-model="status">
            <option value="">ทุกสถานะ</option>
            <option v-for="s in options.statuses" :key="s" :value="s">{{ statusLabel(s) }}</option>
          </select>
          <select v-model="entityType">
            <option value="">ทุกชนิดข้อมูล</option>
            <option v-for="t in options.entity_types" :key="t" :value="t">{{ t }}</option>
          </select>
        </div>
      </div>
    </section>

    <!-- logs -->
    <section class="card logsCard">
      <p v-if="error && items.length" class="notice error" role="alert">{{ error }}</p>

      <div v-if="loading && !items.length" class="empty">กำลังโหลด…</div>

      <p v-else-if="error && !items.length" class="empty error">{{ error }}</p>

      <p v-else-if="items.length === 0" class="empty">
        {{ hasFilters ? 'ไม่มีรายการที่ตรงกับตัวกรอง' : 'ยังไม่มีบันทึก' }}
      </p>

      <ul v-else class="logList" :aria-busy="loading">
        <li v-for="log in items" :key="log.id" class="entry logRow">
          <span class="pill statusPill" :class="statusClass(log.status)">
            {{ statusLabel(log.status) }}
          </span>
          <div class="grow logMain">
            <p class="logAction">
              <span class="actionName">{{ log.action }}</span>
              <span v-if="log.entity_type" class="muted"> · {{ log.entity_type }}#{{ log.entity_id }}</span>
            </p>
            <p class="logMeta">
              {{ log.service_name }} · {{ log.actor_identifier }} · {{ formatDateTime(log.created_at) }}
              <span v-if="log.execution_time_ms != null"> · {{ log.execution_time_ms }} ms</span>
            </p>
            <p v-if="log.error_detail" class="logError">{{ log.error_detail }}</p>
            <div
              v-if="jsonText(log.new_values) || jsonText(log.old_values)"
              class="jsonDiff"
            >
              <div v-if="jsonText(log.old_values)">− {{ jsonText(log.old_values) }}</div>
              <div v-if="jsonText(log.new_values)">+ {{ jsonText(log.new_values) }}</div>
            </div>
          </div>
        </li>
      </ul>

      <div v-if="hasMore" class="loadMore">
        <button
          type="button"
          :disabled="loadingMore"
          :aria-busy="loadingMore || undefined"
          @click="load(false)"
        >
          โหลดเพิ่มเติม
        </button>
      </div>
    </section>
  </div>
</template>

<style scoped>
.audit-page {
  min-width: 0;
}
.page-desc {
  margin: -8px 0 14px;
  font-size: 14px;
  color: var(--muted);
}
.filterCard {
  margin-bottom: 14px;
}
.filters {
  display: grid;
  gap: 8px;
}
.filterCard .search input {
  flex: 1;
  min-width: 0;
}
.filterSelects {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 8px;
}
.filterSelects select {
  width: 100%;
  min-width: 0;
}
@media (min-width: 1024px) {
  .filterSelects {
    grid-template-columns: repeat(4, minmax(0, 1fr));
  }
}
@media (max-width: 600px) {
  .filterSelects select {
    padding: 8px 10px;
  }
}
.audit-page .notice.error {
  background: #fdecee;
  color: var(--red);
}
.audit-page .empty.error {
  color: var(--red);
}
.logList {
  display: block;
  margin: 0;
  padding: 0;
  list-style: none;
}
.audit-page .logRow {
  align-items: flex-start;
  gap: 10px;
}
.audit-page .statusPill {
  flex: none;
  margin-top: 1px;
}
.audit-page .pill.error {
  background: #fdecee;
  color: var(--red);
}
.logMain {
  min-width: 0;
}
.logAction {
  font-size: 15px;
  line-height: 1.45;
  color: var(--ink);
  overflow-wrap: anywhere;
}
.actionName {
  font-weight: 700;
}
.logMeta {
  margin-top: 2px;
  font-size: 13px;
  line-height: 1.5;
  color: var(--muted);
  overflow-wrap: anywhere;
}
.logError {
  margin-top: 4px;
  font-size: 13px;
  line-height: 1.45;
  color: var(--red);
  overflow-wrap: anywhere;
}
.jsonDiff {
  display: grid;
  gap: 4px;
  margin-top: 6px;
  font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace;
  font-size: 11px;
  line-height: 1.5;
  color: var(--muted);
  min-width: 0;
}
.jsonDiff > div {
  max-width: 100%;
  padding: 4px 8px;
  border: 1px solid #eef1f4;
  border-radius: 6px;
  background: #f6f7f9;
  overflow-wrap: anywhere;
  word-break: break-word;
}
.loadMore {
  display: flex;
  justify-content: center;
  margin-top: 12px;
}
@media (max-width: 600px) {
  .audit-page .logRow {
    gap: 9px;
  }
}
</style>
