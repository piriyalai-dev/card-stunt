<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { useRoute } from 'vue-router'
import LayoutBar from '@/components/stand/LayoutBar.vue'
import LifecycleBadge from '@/components/stand/LifecycleBadge.vue'
import StageButton from '@/components/stand/StageButton.vue'
import StagePanel from '@/components/stand/StagePanel.vue'
import { useRehearsalWorkspace } from '@/composables/stand/useRehearsalWorkspace'
import { addMember, updateProject } from '@/services/stand/projects'
import {
  importGreenBundle,
  type DeletedSongCollision,
} from '@/services/stand/rehearsal'
import type { StandLifecycle, StandMemberRole } from '@/types/stand'

interface LifecycleTransitionOption {
  next: StandLifecycle
  label: string
  variant: 'solid' | 'outline'
  headOnly?: boolean
}

const LIFECYCLE_THAI: Record<StandLifecycle, string> = {
  preparation: 'เตรียมงาน',
  rehearsal: 'เปิดช่วงทบทวน (ซ้อม)',
  lockdown: 'ปิดช่วงทบทวน (ล็อก)',
  showcase: 'หลังจบงาน (Showcase)',
}

// ตรงตาม LIFECYCLE_ALLOWED ใน backend/core/stand/constants.py 100% (ไม่มี transition กลับไป preparation)
const LIFECYCLE_TRANSITIONS: Record<StandLifecycle, LifecycleTransitionOption[]> = {
  preparation: [{ next: 'rehearsal', label: 'เปิดช่วงทบทวน (ซ้อม)', variant: 'solid' }],
  rehearsal: [{ next: 'lockdown', label: 'ปิดช่วงทบทวน (ล็อก)', variant: 'outline' }],
  lockdown: [
    { next: 'rehearsal', label: 'เปิดช่วงทบทวนอีกครั้ง (ซ้อม)', variant: 'outline' },
    { next: 'showcase', label: 'เปิดโหมดหลังจบงาน (Showcase)', variant: 'solid' },
  ],
  showcase: [{ next: 'rehearsal', label: 'กลับสู่ช่วงซ้อม', variant: 'outline', headOnly: true }],
}

const route = useRoute()
const projectId = Number(route.params.projectId)
const ws = useRehearsalWorkspace(projectId)

const layoutForm = ref({ name: 'แสตนใหม่', rows: 10, cols: 15 })
const memberId = ref<number | undefined>()
const memberRole = ref<StandMemberRole>('staff')

// Green stand importer
const pilotOnly = ref(true)
const files = ref<Record<string, string>>({})
const importReport = ref('')
const deletedSongCollisions = ref<DeletedSongCollision[]>([])
const dryRunPassed = ref(false)

const isHead = computed(() => ws.isHead.value)
const sharePath = computed(() => (ws.project.value ? `/stand/e/${ws.project.value.slug}` : ''))
const shareFullUrl = computed(() =>
  typeof window !== 'undefined' && sharePath.value
    ? window.location.origin + sharePath.value
    : sharePath.value,
)

const availableTransitions = computed<LifecycleTransitionOption[]>(() => {
  const current = ws.project.value?.lifecycle
  if (!current || !isHead.value) return []
  return LIFECYCLE_TRANSITIONS[current].filter((opt) => !opt.headOnly || isHead.value)
})

onMounted(() => void ws.runAction(() => ws.ensureLoaded()))

async function changeLifecycle(next: StandLifecycle) {
  const updated = await updateProject(projectId, { lifecycle: next })
  ws.setProject(updated)
  ws.statusMsg.value = `เปลี่ยนสถานะเป็น "${LIFECYCLE_THAI[next]}" แล้ว`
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
  deletedSongCollisions.value = []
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
  deletedSongCollisions.value = r.deleted_song_exists ?? []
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
      :can-create-layout="ws.canManageDesign.value"
      @select-layout="(id) => ws.runAction(() => ws.selectLayout(id))"
      @create-layout="(p) => ws.runAction(() => ws.addLayout(p).then(() => {}))"
    />

    <template v-if="ws.project.value">
      <StagePanel
        title="สถานะการเปิดให้เด็กทบทวน (Lifecycle)"
        meta="โหมดเตรียมงาน/ล็อกจะปิดการเข้าถึงของเด็กทั้งหมด · ซ้อมและหลังจบงานเปิดเฉพาะเพลงที่เผยแพร่"
      >
        <div class="set-row">
          <LifecycleBadge :lifecycle="ws.project.value.lifecycle" />
          <template v-if="availableTransitions.length">
            <StageButton
              v-for="opt in availableTransitions"
              :key="opt.next"
              :variant="opt.variant"
              size="sm"
              :disabled="ws.busy.value"
              @click="ws.runAction(() => changeLifecycle(opt.next))"
            >
              {{ opt.label }}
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

        <StagePanel v-if="ws.canManageDesign.value && ws.layouts.value.length > 0" title="เพิ่มผังแสตนย่อยใหม่">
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
          <div v-if="deletedSongCollisions.length" class="set-collision">
            <strong>
              พบเพลงที่อยู่ในถังขยะชนกับชุดนำเข้า ({{ deletedSongCollisions.length }} เพลง):
            </strong>
            <ul>
              <li v-for="(c, i) in deletedSongCollisions" :key="i">
                {{ c.show_code ? `[${c.show_code}] ` : '' }}{{ c.title || `song_id=${c.song_id}` }}
                — หากต้องการใช้ต่อ กรุณากู้คืนจากถังขยะในแท็บใบเพลง
              </li>
            </ul>
          </div>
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
.set-collision {
  padding: 10px 12px;
  border-radius: 8px;
  background: var(--st-warn-soft);
  color: var(--st-warn);
  border: 1px solid color-mix(in srgb, var(--st-warn) 35%, var(--st-line));
  font-size: 12px;
}
.set-collision ul {
  margin: 6px 0 0;
  padding-left: 18px;
}
</style>
