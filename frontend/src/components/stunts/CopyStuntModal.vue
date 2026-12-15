<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import AppButton from '@/components/ui/AppButton.vue'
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
    <form class="space-y-4" @submit.prevent="submit">
      <label class="block text-sm font-semibold">
        โครงการต้นทาง
        <select v-model="projectId" class="field mt-1" :disabled="loadingProjects || saving">
          <option :value="null">{{ loadingProjects ? 'กำลังโหลดโครงการ…' : 'เลือกโครงการ' }}</option>
          <option v-for="project in projects" :key="project.id" :value="project.id">{{ project.name }}</option>
        </select>
      </label>
      <p v-if="projectError" role="alert" class="text-sm text-danger">{{ projectError }}</p>
      <p v-else-if="!loadingProjects && !projects.length" class="text-sm text-ink-2">ยังไม่มีโครงการอื่นให้เลือก</p>

      <template v-if="projectId !== null">
        <label class="block text-sm font-semibold">
          ฉากต้นทาง
          <select v-model="sceneId" class="field mt-1" :disabled="loadingScenes || saving">
            <option :value="null">{{ loadingScenes ? 'กำลังโหลดฉาก…' : 'เลือกฉาก' }}</option>
            <option v-for="item in scenes" :key="item.id" :value="item.id">
              {{ item.code }} · {{ item.title }} · ด้าน {{ item.side }}
            </option>
          </select>
        </label>
        <p v-if="sceneError" role="alert" class="text-sm text-danger">{{ sceneError }}</p>
        <p v-else-if="!loadingScenes && !scenes.length" class="text-sm text-ink-2">โครงการนี้ยังไม่มีฉากที่มีรูปหรือผลแปลง</p>
      </template>

      <template v-if="scene">
        <StuntThumb class="h-28 w-full" :code="scene.code" :preview-url="scene.preview_url" :fallback-url="thumbnail" />
        <div class="grid gap-3 sm:grid-cols-2">
          <label class="block text-sm font-semibold">
            แสตนปลายทาง
            <select v-model="standId" class="field mt-1" :disabled="saving">
              <option v-for="stand in stands" :key="stand.id" :value="stand.id">
                {{ stand.name }} · {{ stand.grid_width }}×{{ stand.grid_height }}
              </option>
            </select>
          </label>
          <label class="block text-sm font-semibold">
            รหัสฉากใหม่
            <input v-model="code" class="field mt-1" maxlength="50" :disabled="saving" />
          </label>
        </div>
        <p v-if="gridMismatch" role="status" class="text-sm text-warn">
          ตารางสีต้นทางขนาด {{ scene.grid_width }}×{{ scene.grid_height }} กรุณาเลือกแสตนที่มีขนาดตรงกัน
        </p>
        <p v-if="copyError" role="alert" class="text-sm text-danger">{{ copyError }}</p>
        <div class="flex flex-wrap items-center justify-between gap-2">
          <p class="text-sm text-ink-2">คัดลอกเป็นฉากร่างในโครงการนี้</p>
          <div class="flex flex-wrap gap-2">
            <AppButton v-if="scene.reference_image_path || scene.preview_url" variant="secondary"
              :disabled="saving || !standId" @click="convertSource">นำภาพไปแปลงใหม่</AppButton>
            <AppButton type="submit" :disabled="gridMismatch || !standId" :loading="saving">คัดลอกฉาก</AppButton>
          </div>
        </div>
      </template>
    </form>
  </AppModal>
</template>
