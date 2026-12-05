<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { useRoute } from 'vue-router'
import LayoutBar from '@/components/stand/LayoutBar.vue'
import LifecycleBadge from '@/components/stand/LifecycleBadge.vue'
import StageButton from '@/components/stand/StageButton.vue'
import StagePanel from '@/components/stand/StagePanel.vue'
import { useRehearsalWorkspace } from '@/composables/stand/useRehearsalWorkspace'
import { addMember, updateProject } from '@/services/stand/projects'
import { importGreenBundle } from '@/services/stand/rehearsal'
import { useAuthStore } from '@/stores/auth'
import type { StandLifecycle, StandMemberRole } from '@/types/stand'

const route = useRoute()
const projectId = Number(route.params.projectId)
const auth = useAuthStore()
const ws = useRehearsalWorkspace(projectId)

const layoutForm = ref({ name: 'แสตนใหม่', rows: 10, cols: 15 })
const memberId = ref<number | undefined>()
const memberRole = ref<StandMemberRole>('staff')

// Green stand importer
const pilotOnly = ref(true)
const files = ref<Record<string, string>>({})
const importReport = ref('')
const dryRunPassed = ref(false)

const isHead = computed(
  () => auth.isAdmin || ws.project.value?.my_role === 'head',
)
const sharePath = computed(() => (ws.project.value ? `/stand/e/${ws.project.value.slug}` : ''))
const shareFullUrl = computed(() =>
  typeof window !== 'undefined' && sharePath.value
    ? window.location.origin + sharePath.value
    : sharePath.value,
)

onMounted(() => void ws.runAction(() => ws.ensureLoaded()))

async function changeLifecycle(next: StandLifecycle) {
  const updated = await updateProject(projectId, { lifecycle: next })
  ws.setProject(updated)
  ws.statusMsg.value = `เปลี่ยนสถานะเป็น ${next} แล้ว`
}

async function handleAddMember() {
  if (!memberId.value) throw new Error('กรุณาระบุเลขบัญชีผู้ใช้')
  await addMember(projectId, { user_id: memberId.value, role: memberRole.value })
  memberId.value = undefined
  ws.statusMsg.value = 'เพิ่มสมาชิกทีมงานแล้ว'
}

function clearImportReport() {
  dryRunPassed.value = false
  importReport.value = ''
}

async function readGreenFiles(e: Event) {
  files.value = {}
  clearImportReport()
  for (const f of Array.from((e.target as HTMLInputElement).files || [])) {
    files.value[f.name.split('.')[0]!] = await f.text()
  }
}

async function runGreenImport(commit: boolean) {
  if (!ws.layout.value) return
  const r = await importGreenBundle(ws.layout.value.id, files.value, {
    commit,
    pilot: pilotOnly.value,
  })
  importReport.value = `เพลงใหม่ ${r.new_songs} (ทั้งหมดในชุด ${r.songs}) · คิว ${r.cues} · รายชื่อ ${r.seats}`
  dryRunPassed.value = !commit
  if (commit) {
    await ws.refreshDashboard()
    ws.statusMsg.value = 'นำเข้าชุดแสตนเขียวเรียบร้อย'
  }
}

async function copyShareLink() {
  if (!shareFullUrl.value || typeof navigator === 'undefined' || !navigator.clipboard) return
  await navigator.clipboard.writeText(shareFullUrl.value)
  ws.statusMsg.value = 'คัดลอกลิงก์สำหรับเด็กแล้ว'
}
</script>

<template>
  <div class="set-page">
    <LayoutBar
      :layouts="ws.layouts.value"
      :layout-id="ws.layoutId.value"
      :busy="ws.busy.value"
      :status-msg="ws.statusMsg.value"
      :error-msg="ws.errorMsg.value"
      @select-layout="(id) => ws.runAction(() => ws.selectLayout(id))"
      @create-layout="(p) => ws.runAction(() => ws.addLayout(p).then(() => {}))"
    />

    <template v-if="ws.project.value">
      <StagePanel
        title="สถานะการเปิดให้เด็กทบทวน (Lifecycle)"
        meta="โหมด preparation/lockdown จะปิดการเข้าถึงของเด็กทั้งหมด · rehearsal เปิดเฉพาะเพลงที่เผยแพร่"
      >
        <div class="set-row">
          <LifecycleBadge :lifecycle="ws.project.value.lifecycle" />
          <template v-if="isHead">
            <StageButton
              variant="outline"
              size="sm"
              :disabled="ws.busy.value"
              @click="
                ws.runAction(() =>
                  changeLifecycle(
                    ws.project.value!.lifecycle === 'rehearsal' ? 'lockdown' : 'rehearsal',
                  ),
                )
              "
            >
              {{ ws.project.value.lifecycle === 'rehearsal' ? 'ปิดช่วงทบทวน (Lockdown)' : 'เปิดช่วงทบทวน (Rehearsal)' }}
            </StageButton>
            <StageButton
              variant="ghost"
              size="sm"
              :disabled="ws.busy.value"
              @click="ws.runAction(() => changeLifecycle('preparation'))"
            >
              กลับไปเตรียมงาน
            </StageButton>
          </template>
        </div>

        <div class="set-share">
          <span>ลิงก์หน้าทบทวนสำหรับเด็ก:</span>
          <a :href="sharePath" class="set-link">{{ sharePath }}</a>
          <StageButton variant="outline" size="sm" @click="copyShareLink">คัดลอกลิงก์</StageButton>
        </div>
      </StagePanel>

      <div class="set-grid">
        <StagePanel v-if="isHead" title="เพิ่มสมาชิกทีมงาน">
          <div class="set-form">
            <label class="set-field">
              <span>เลขบัญชีผู้ใช้ (User ID)</span>
              <input v-model.number="memberId" type="number" min="1" />
            </label>
            <label class="set-field">
              <span>หน้าที่</span>
              <select v-model="memberRole">
                <option value="designer">นักออกแบบและจัดรายชื่อ</option>
                <option value="staff">สตาฟ</option>
                <option value="head">หัวหน้า</option>
              </select>
            </label>
            <StageButton :disabled="ws.busy.value" @click="ws.runAction(handleAddMember)">
              เพิ่มสมาชิก
            </StageButton>
          </div>
        </StagePanel>

        <StagePanel title="เพิ่มผังแสตนย่อยใหม่">
          <div class="set-form">
            <label class="set-field">
              <span>ชื่อผัง</span>
              <input v-model="layoutForm.name" type="text" />
            </label>
            <label class="set-field set-short">
              <span>แถว</span>
              <input v-model.number="layoutForm.rows" type="number" min="1" max="100" />
            </label>
            <label class="set-field set-short">
              <span>หลัก</span>
              <input v-model.number="layoutForm.cols" type="number" min="1" max="100" />
            </label>
            <StageButton
              :disabled="ws.busy.value"
              @click="
                ws.runAction(async () => {
                  await ws.addLayout({ ...layoutForm })
                  ws.statusMsg.value = 'สร้างผังใหม่แล้ว'
                })
              "
            >
              สร้างผัง
            </StageButton>
          </div>
        </StagePanel>
      </div>

      <StagePanel
        v-if="ws.layout.value"
        title="นำเข้าชุดแสตนเขียว (CSV / JSON)"
        meta="เลือก songs.csv, frames.csv, grids.csv, lyrics.csv (และ students.json ถ้าต้องการรายชื่อ) · เพลงที่เคยนำเข้าแล้วจะถูกข้ามอัตโนมัติ"
      >
        <div class="set-import">
          <label class="set-check">
            <input v-model="pilotOnly" type="checkbox" @change="clearImportReport" />
            นำเข้าเฉพาะเพลงนำร่อง (song_id=1 "ขึ้นมือ G") ก่อน
          </label>
          <div class="set-row">
            <input
              type="file"
              multiple
              accept=".csv,.json"
              @change="(e) => ws.runAction(() => readGreenFiles(e))"
            />
            <StageButton
              variant="outline"
              :disabled="ws.busy.value"
              @click="ws.runAction(() => runGreenImport(false))"
            >
              1. ตรวจข้อมูล (Dry-run)
            </StageButton>
            <StageButton
              v-if="dryRunPassed"
              :disabled="ws.busy.value"
              @click="ws.runAction(() => runGreenImport(true))"
            >
              2. ยืนยันนำเข้า
            </StageButton>
          </div>
          <p v-if="importReport" class="set-report">{{ importReport }}</p>
        </div>
      </StagePanel>
    </template>
  </div>
</template>

<style scoped>
.set-page {
  display: grid;
  gap: 14px;
}
.set-grid {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(300px, 1fr));
  gap: 14px;
}
.set-row {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 8px;
}
.set-share {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 8px;
  margin-top: 12px;
  padding-top: 10px;
  border-top: 1px solid var(--st-line);
  font-size: 13px;
}
.set-link {
  font-family: 'JetBrains Mono', monospace;
  color: var(--st-accent);
  text-decoration: underline;
}
.set-form {
  display: flex;
  flex-wrap: wrap;
  align-items: flex-end;
  gap: 8px;
}
.set-field {
  display: grid;
  gap: 4px;
  font-size: 12px;
  color: var(--st-text-2);
}
.set-field input,
.set-field select {
  padding: 6px 10px;
  font-size: 13px;
}
.set-short input {
  width: 80px;
}
.set-import {
  display: grid;
  gap: 10px;
}
.set-check {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  font-size: 13px;
}
.set-report {
  font-size: 13px;
  font-weight: 600;
  color: var(--st-info);
  margin: 0;
}
</style>
