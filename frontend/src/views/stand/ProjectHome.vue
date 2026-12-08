<script setup lang="ts">
import { computed, onMounted, reactive, ref } from 'vue'
import { useRouter } from 'vue-router'
import StageButton from '@/components/stand/StageButton.vue'
import StagePanel from '@/components/stand/StagePanel.vue'
import StandProjectCard from '@/components/stand/StandProjectCard.vue'
import * as projectsService from '@/services/stand/projects'
import { useAuthStore } from '@/stores/auth'
import type { StandProject } from '@/types/stand'

/** 🏠 Stand ProjectHome — รายการงานของฉัน + สร้างงานใหม่ */
const authStore = useAuthStore()
const router = useRouter()

const projects = ref<StandProject[]>([])
const loading = ref(true)
const error = ref('')

const showCreate = ref(false)
const saving = ref(false)
const formError = ref('')

const form = reactive({
  name: '',
  slug: '',
  house_name: '',
  color_hex: '',
  academic_year: '',
})

const ACCENT_SWATCHES = ['#A92132', '#15803D', '#2563EB', '#D97706', '#7C3AED', '#0F766E']

const canCreate = computed(() => authStore.role !== 'student')

function errText(value: unknown): string {
  return value instanceof Error ? value.message : 'เกิดข้อผิดพลาด'
}

async function load() {
  loading.value = true
  error.value = ''
  try {
    projects.value = await projectsService.listProjects()
  } catch (cause) {
    error.value = errText(cause)
  } finally {
    loading.value = false
  }
}

function openProject(project: StandProject) {
  void router.push({
    name: 'stand-stand',
    params: { projectId: project.id },
  })
}

function openProjectSongs(project: StandProject) {
  void router.push({
    name: 'stand-songs',
    params: { projectId: project.id },
  })
}

function resetForm() {
  form.name = ''
  form.slug = ''
  form.house_name = ''
  form.color_hex = ''
  form.academic_year = ''
  formError.value = ''
}

async function submitCreate() {
  if (!form.name.trim()) {
    formError.value = 'ต้องใส่ชื่องาน'
    return
  }
  if (form.color_hex && !/^#[0-9A-Fa-f]{6}$/.test(form.color_hex.trim())) {
    formError.value = 'สีต้องอยู่ในรูป #RRGGBB'
    return
  }

  saving.value = true
  formError.value = ''
  try {
    const created = await projectsService.createProject({
      name: form.name.trim(),
      slug: form.slug.trim() || null,
      house_name: form.house_name.trim() || null,
      color_hex: form.color_hex.trim() || null,
      academic_year: form.academic_year.trim() || null,
    })
    showCreate.value = false
    resetForm()
    await router.push({
      name: 'stand-stand',
      params: { projectId: created.id },
    })
  } catch (cause) {
    formError.value = errText(cause)
  } finally {
    saving.value = false
  }
}

onMounted(load)
</script>

<template>
  <div class="st-stack">
    <div class="st-between">
      <div>
        <h1 class="st-title">งานของฉัน</h1>
        <p class="st-subtitle" style="margin-top: 2px">
          เลือกงานแสตนที่ดูแลอยู่ หรือสร้างงานใหม่
        </p>
      </div>
      <StageButton v-if="canCreate" @click="showCreate = !showCreate">
        <i class="bi bi-plus-lg" aria-hidden="true" />
        สร้างงานใหม่
      </StageButton>
    </div>

    <StagePanel v-if="showCreate" title="สร้างงานใหม่">
      <form class="st-stack" @submit.prevent="submitCreate">
        <div class="st-form-row">
          <div>
            <label class="st-label" for="stand-name">ชื่องาน</label>
            <input
              id="stand-name"
              v-model="form.name"
              class="st-field"
              placeholder="เช่น แสตนกีฬาสี 69"
              required
            />
          </div>
          <div>
            <label class="st-label" for="stand-year">ปีการศึกษา</label>
            <input
              id="stand-year"
              v-model="form.academic_year"
              class="st-field"
              placeholder="2569"
            />
          </div>
        </div>

        <div class="st-form-row">
          <div>
            <label class="st-label" for="stand-house">ชื่อคณะสี</label>
            <input
              id="stand-house"
              v-model="form.house_name"
              class="st-field"
              placeholder="เช่น แดง"
            />
          </div>
          <div>
            <label class="st-label" for="stand-color">สีประจำงาน (Accent)</label>
            <div class="st-row" style="flex-wrap: wrap">
              <button
                v-for="hex in ACCENT_SWATCHES"
                :key="hex"
                type="button"
                class="ph-swatch"
                :class="{ 'ph-swatch--active': form.color_hex.toUpperCase() === hex }"
                :style="{ backgroundColor: hex }"
                :aria-label="`เลือกสี ${hex}`"
                @click="form.color_hex = hex"
              />
              <input
                id="stand-color"
                v-model="form.color_hex"
                class="st-field st-mono"
                style="flex: 1; min-width: 110px"
                placeholder="#A92132"
              />
            </div>
          </div>
        </div>

        <div>
          <label class="st-label" for="stand-slug">slug (ไม่บังคับ)</label>
          <input
            id="stand-slug"
            v-model="form.slug"
            class="st-field"
            placeholder="สร้างจากชื่องานถ้าเว้นว่าง"
          />
        </div>

        <p v-if="formError" class="st-error">{{ formError }}</p>

        <div class="st-row">
          <StageButton type="submit" :disabled="saving">
            {{ saving ? 'กำลังสร้าง…' : 'สร้างงาน' }}
          </StageButton>
          <StageButton
            variant="ghost"
            :disabled="saving"
            @click="showCreate = false"
          >
            ยกเลิก
          </StageButton>
        </div>
      </form>
    </StagePanel>

    <div v-if="error" class="st-error">{{ error }}</div>

    <div v-if="loading" class="st-grid">
      <div v-for="n in 3" :key="n" class="st-skeleton" style="height: 132px" />
    </div>

    <div v-else-if="projects.length === 0" class="st-empty">
      <p class="st-empty-title">ยังไม่มีงาน — สร้างงานแรก</p>
      <p style="margin-top: 6px">
        สร้างงานแสตนเพื่อเริ่มตั้งผัง เพลง และรายชื่อของฝ่าย
      </p>
      <StageButton
        v-if="canCreate"
        style="margin-top: 16px"
        @click="showCreate = true"
      >
        สร้างงานแรก
      </StageButton>
    </div>

    <div v-else class="ph-cards">
      <StandProjectCard
        v-for="project in projects"
        :key="project.id"
        :project="project"
        @open="openProject(project)"
        @open-songs="openProjectSongs(project)"
      />
    </div>
  </div>
</template>

<style scoped>
.ph-cards {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(300px, 380px));
  gap: 16px;
}
.ph-swatch {
  width: 28px;
  height: 28px;
  border-radius: 6px;
  border: 2px solid transparent;
  cursor: pointer;
}
.ph-swatch--active {
  border-color: var(--st-selection);
  box-shadow: 0 0 0 2px var(--st-selection-soft);
}
</style>
