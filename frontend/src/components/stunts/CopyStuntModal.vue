<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import AppModal from '@/components/ui/AppModal.vue'
import StuntThumb from '@/components/StuntThumb.vue'
import { errorMessage } from '@/lib/format'
import { listEvents } from '@/services/events'
import { copyStunt, getMediaUrls, listStunts } from '@/services/stunts'
import type { EventOut, StandOut, StuntOut } from '@/types/domain'

const props = defineProps<{ eventId: number; stands: StandOut[]; defaultCode: string }>()
const emit = defineEmits<{ copied: [scene: StuntOut]; convert: [scene: StuntOut, standId: number, code: string] }>()
const open = defineModel<boolean>({ required: true })
const projects = ref<EventOut[]>([])
const scenes = ref<StuntOut[]>([])
const projectId = ref<number | null>(null)
const sceneId = ref<number | null>(null)
const standId = ref<number | null>(null)
const code = ref('')
const thumbnail = ref<string | null>(null)
const loadingProjects = ref(false)
const loadingScenes = ref(false)
const projectError = ref('')
const sceneError = ref('')
const copyError = ref('')
const saving = ref(false)
const scene = computed(() => scenes.value.find(item => item.id === sceneId.value))
const matchingStand = computed(() => props.stands.find(item => item.id === standId.value))
const gridMismatch = computed(() => Boolean(scene.value?.has_grid && matchingStand.value && (
  scene.value.grid_width !== matchingStand.value.grid_width || scene.value.grid_height !== matchingStand.value.grid_height
)))

watch(open, async (shown, _, onCleanup) => {
  if (!shown) return
  let current = true
  onCleanup(() => { current = false })
  projectId.value = null
  sceneId.value = null
  projects.value = []
  standId.value = props.stands[0]?.id ?? null
  code.value = props.defaultCode
  projectError.value = ''
  copyError.value = ''
  loadingProjects.value = true
  try {
    const result = await listEvents()
    if (current) projects.value = result.filter(event => event.id !== props.eventId)
  } catch (err) {
    if (current) projectError.value = errorMessage(err)
  } finally {
    if (current) loadingProjects.value = false
  }
})

watch(projectId, async (id, _, onCleanup) => {
  scenes.value = []
  sceneId.value = null
  copyError.value = ''
  sceneError.value = ''
  loadingScenes.value = id !== null
  if (id === null) return
  let current = true
  onCleanup(() => { current = false })
  try {
    const result = await listStunts(id, true)
    if (current) scenes.value = result.filter(item => item.has_grid || item.reference_image_path)
  } catch (err) {
    if (current) sceneError.value = errorMessage(err)
  } finally {
    if (current) loadingScenes.value = false
  }
})

watch(scene, async (item, _, onCleanup) => {
  copyError.value = ''
  thumbnail.value = null
  if (!item?.reference_image_path) return
  let current = true
  onCleanup(() => { current = false })
  try {
    const media = await getMediaUrls(item.id)
    if (current) thumbnail.value = media.thumbnail_url ?? media.reference_url
  } catch {
    // The source preview is optional. Copy is validated by the server.
  }
})

function convertSource(): void {
  if (!scene.value || !standId.value) return
  open.value = false
  emit('convert', scene.value, standId.value, code.value)
}

async function submit(): Promise<void> {
  if (!projectId.value || !sceneId.value || !standId.value || saving.value || gridMismatch.value) return
  saving.value = true
  copyError.value = ''
  try {
    const copy = await copyStunt(props.eventId, {
      source_event_id: projectId.value, source_stunt_id: sceneId.value, stand_id: standId.value,
      code: code.value.trim() || undefined,
    })
    open.value = false
    emit('copied', copy)
  } catch (err) {
    copyError.value = errorMessage(err)
  } finally {
    saving.value = false
  }
}
</script>

<template>
  <AppModal :model-value="open" title="คัดลอกฉากจากโครงการอื่น"
    :close-on-backdrop="!saving" @update:model-value="!saving && (open = $event)">
    <form class="stack copy-form" @submit.prevent="submit">
      <section class="card copy-card">
        <label class="copy-field">
          โครงการต้นทาง
          <select v-model="projectId" :disabled="loadingProjects || saving">
            <option :value="null">{{ loadingProjects ? 'กำลังโหลดโครงการ…' : 'เลือกโครงการ' }}</option>
            <option v-for="project in projects" :key="project.id" :value="project.id">{{ project.name }}</option>
          </select>
        </label>
        <p v-if="projectError" role="alert" class="notice errorNotice">{{ projectError }}</p>
        <p v-else-if="!loadingProjects && !projects.length" class="note">ยังไม่มีโครงการอื่นให้เลือก</p>

        <template v-if="projectId !== null">
          <label class="copy-field">
            ฉากต้นทาง
            <select v-model="sceneId" :disabled="loadingScenes || saving">
              <option :value="null">{{ loadingScenes ? 'กำลังโหลดฉาก…' : 'เลือกฉาก' }}</option>
              <option v-for="item in scenes" :key="item.id" :value="item.id">
                {{ item.code }} · {{ item.title }} · ด้าน {{ item.side }}
              </option>
            </select>
          </label>
          <p v-if="sceneError" role="alert" class="notice errorNotice">{{ sceneError }}</p>
          <p v-else-if="!loadingScenes && !scenes.length" class="note">โครงการนี้ยังไม่มีฉากที่มีรูปหรือผลแปลง</p>
        </template>
      </section>

      <section v-if="scene" class="card copy-card copy-dest">
        <StuntThumb class="copy-preview" :code="scene.code" :preview-url="scene.preview_url" :fallback-url="thumbnail" />
        <div class="copy-grid">
          <label class="copy-field">
            แสตนปลายทาง
            <select v-model="standId" :disabled="saving">
              <option v-for="stand in stands" :key="stand.id" :value="stand.id">
                {{ stand.name }} · {{ stand.grid_width }}×{{ stand.grid_height }}
              </option>
            </select>
          </label>
          <label class="copy-field">
            รหัสฉากใหม่
            <input v-model="code" maxlength="50" :disabled="saving" />
          </label>
        </div>
        <p v-if="gridMismatch" role="status" class="notice">
          ตารางสีต้นทางขนาด {{ scene.grid_width }}×{{ scene.grid_height }} กรุณาเลือกแสตนที่มีขนาดตรงกัน
        </p>
        <p v-if="copyError" role="alert" class="notice errorNotice">{{ copyError }}</p>
        <div class="copy-footer">
          <p class="note copy-hint">คัดลอกเป็นฉากร่างในโครงการนี้</p>
          <div class="copy-buttons">
            <button v-if="scene.reference_image_path || scene.preview_url" type="button"
              :disabled="saving || !standId" @click="convertSource">นำภาพไปแปลงใหม่</button>
            <button type="submit" class="primary" :disabled="gridMismatch || !standId || saving"
              :aria-busy="saving || undefined">
              <i v-if="saving" class="bi bi-arrow-repeat animate-spin" aria-hidden="true" />
              คัดลอกฉาก
            </button>
          </div>
        </div>
      </section>
    </form>
  </AppModal>
</template>

<style scoped>
.copy-form {
  padding: 0 0 4px;
}
.copy-card {
  display: grid;
  gap: 12px;
}
.copy-card .notice,
.copy-card .note {
  margin: 0;
}
.copy-card .notice.errorNotice {
  background: #fdecee;
  color: var(--red);
}
.copy-field {
  display: grid;
  gap: 6px;
  font-size: 14px;
  font-weight: 600;
  color: var(--ink);
}
.copy-field select,
.copy-field input {
  width: 100%;
  font-size: 16px;
  font-weight: 400;
}
.copy-preview {
  width: 100%;
  height: 140px;
  border-radius: 10px;
}
.copy-grid {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 12px;
}
.copy-footer {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
}
.copy-hint {
  margin: 0;
}
.copy-buttons {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  margin-left: auto;
}
.copy-buttons > button {
  flex: 1 1 auto;
}
@media (max-width: 480px) {
  .copy-grid {
    grid-template-columns: 1fr;
  }
  .copy-buttons {
    width: 100%;
  }
}
</style>
