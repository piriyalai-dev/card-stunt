import { computed, ref } from 'vue'
import type { StandLayout, StandProject } from '@/types/stand'
import { createLayout, listLayouts } from '@/services/stand/layouts'
import { getProject } from '@/services/stand/projects'
import { fetchDashboard, type Dashboard } from '@/services/stand/rehearsal'

const loadedProjectId = ref<number | null>(null)
const project = ref<StandProject | null>(null)
const layouts = ref<StandLayout[]>([])
const layoutId = ref<number>(0)
const dashboard = ref<Dashboard | null>(null)
const busy = ref(false)
const statusMsg = ref('')
const errorMsg = ref('')

export function useRehearsalWorkspace(projectId: number) {
  const layout = computed(() => layouts.value.find((l) => l.id === layoutId.value) ?? null)

  function clearFeedback() {
    statusMsg.value = ''
    errorMsg.value = ''
  }

  async function runAction(fn: () => Promise<void>, successMessage?: string) {
    if (busy.value) return
    busy.value = true
    clearFeedback()
    try {
      await fn()
      if (successMessage) statusMsg.value = successMessage
    } catch (err) {
      errorMsg.value = (err as Error).message || 'เกิดข้อผิดพลาด'
    } finally {
      busy.value = false
    }
  }

  async function refreshDashboard() {
    if (!layoutId.value) {
      dashboard.value = null
      return
    }
    dashboard.value = await fetchDashboard(layoutId.value)
  }

  async function selectLayout(id: number) {
    layoutId.value = id
    dashboard.value = null
    await refreshDashboard()
  }

  async function ensureLoaded(force = false) {
    if (!force && loadedProjectId.value === projectId && project.value) {
      if (layoutId.value && !dashboard.value) {
        await refreshDashboard()
      }
      return
    }
    loadedProjectId.value = projectId
    project.value = await getProject(projectId)
    layouts.value = await listLayouts(projectId)
    const first = layouts.value[0]
    if (first) {
      if (!layouts.value.some((l) => l.id === layoutId.value)) {
        layoutId.value = first.id
      }
      await refreshDashboard()
    } else {
      layoutId.value = 0
      dashboard.value = null
    }
  }

  async function addLayout(payload: { name: string; rows: number; cols: number }) {
    const created = await createLayout(projectId, payload)
    layouts.value = [...layouts.value, created]
    await selectLayout(created.id)
    return created
  }

  function setProject(next: StandProject) {
    project.value = next
  }

  return {
    project,
    layouts,
    layoutId,
    layout,
    dashboard,
    busy,
    statusMsg,
    errorMsg,
    clearFeedback,
    runAction,
    refreshDashboard,
    selectLayout,
    ensureLoaded,
    addLayout,
    setProject,
  }
}
