import { computed, ref } from 'vue'
import type { StandLayout, StandProject } from '@/types/stand'
import { createLayout, listLayouts } from '@/services/stand/layouts'
import { getProject } from '@/services/stand/projects'
import { fetchDashboard, type Dashboard } from '@/services/stand/rehearsal'
import { useAuthStore } from '@/stores/auth'

export interface StandPermissionFlags {
  isHead: boolean
  canEditRehearsal: boolean
  canManageDesign: boolean
  canManageRoster: boolean
  canRunLive: boolean
}

/**
 * Role × Lifecycle Write Matrix ตาม API-SPEC §2.2
 * - preparation / rehearsal: head, designer, staff แก้ซ้อม/live ได้; head, designer แก้ design/roster ได้
 * - lockdown: staff อ่าน + live เท่านั้น (แก้ซ้อมไม่ได้); head, designer แก้ได้ทั้งหมด
 * - showcase: เฉพาะ head / system admin เท่านั้น
 */
export function computeStandPermissions(opts: {
  isAdmin: boolean
  role: string | null | undefined
  lifecycle: string | null | undefined
}): StandPermissionFlags {
  const isHead = opts.isAdmin || opts.role === 'head'
  const isDesigner = isHead || opts.role === 'designer'
  const isStaff = isDesigner || opts.role === 'staff'
  const lifecycle = opts.lifecycle ?? 'preparation'

  if (lifecycle === 'showcase') {
    return {
      isHead,
      canEditRehearsal: isHead,
      canManageDesign: isHead,
      canManageRoster: isHead,
      canRunLive: isHead,
    }
  }
  if (lifecycle === 'lockdown') {
    return {
      isHead,
      canEditRehearsal: isDesigner,
      canManageDesign: isDesigner,
      canManageRoster: isDesigner,
      canRunLive: isStaff,
    }
  }
  // preparation | rehearsal
  return {
    isHead,
    canEditRehearsal: isStaff,
    canManageDesign: isDesigner,
    canManageRoster: isDesigner,
    canRunLive: isStaff,
  }
}

function createWorkspace(projectId: number) {
  return {
    projectId,
    loaded: false,
    project: ref<StandProject | null>(null),
    layouts: ref<StandLayout[]>([]),
    layoutId: ref(0),
    dashboard: ref<Dashboard | null>(null),
    busy: ref(false),
    statusMsg: ref(''),
    errorMsg: ref(''),
  }
}

let activeWorkspace: ReturnType<typeof createWorkspace> | null = null

function workspaceFor(projectId: number) {
  if (activeWorkspace?.projectId !== projectId) {
    activeWorkspace = createWorkspace(projectId)
  }
  return activeWorkspace
}

/** Shared project ref สำหรับซิงก์ LifecycleBadge ใน StandShell ทันทีเมื่อ SettingsView เปลี่ยนสถานะ */
export const sharedStandProject = ref<StandProject | null>(null)

export function syncSharedProject(next: StandProject | null): void {
  if (next) {
    workspaceFor(next.id).project.value = next
  } else {
    activeWorkspace = null
  }
  sharedStandProject.value = next
}

export function useRehearsalWorkspace(projectId: number) {
  const workspace = workspaceFor(projectId)
  const { project, layouts, layoutId, dashboard, busy, statusMsg, errorMsg } = workspace
  const auth = useAuthStore()
  const layout = computed(() => layouts.value.find((l) => l.id === layoutId.value) ?? null)

  const permissions = computed<StandPermissionFlags>(() =>
    computeStandPermissions({
      isAdmin: auth.isAdmin,
      role: project.value?.my_role,
      lifecycle: project.value?.lifecycle,
    }),
  )
  const isHead = computed(() => permissions.value.isHead)
  const canEditRehearsal = computed(() => permissions.value.canEditRehearsal)
  const canManageDesign = computed(() => permissions.value.canManageDesign)
  const canManageRoster = computed(() => permissions.value.canManageRoster)
  const canRunLive = computed(() => permissions.value.canRunLive)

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
    const id = layoutId.value
    if (!id) {
      dashboard.value = null
      return
    }
    const next = await fetchDashboard(id)
    if (layoutId.value === id) dashboard.value = next
  }

  async function refreshLayouts() {
    const next = await listLayouts(projectId)
    layouts.value = next
    if (!next.some((l) => l.id === layoutId.value)) {
      layoutId.value = next[0]?.id ?? 0
    }
  }

  function replaceLayout(updated: StandLayout) {
    const exists = layouts.value.some((l) => l.id === updated.id)
    layouts.value = exists
      ? layouts.value.map((l) => (l.id === updated.id ? updated : l))
      : [...layouts.value, updated]
  }

  async function selectLayout(id: number) {
    layoutId.value = id
    dashboard.value = null
    await refreshDashboard()
  }

  async function ensureLoaded(force = false, preferredLayoutId = 0) {
    if (!force && workspace.loaded) {
      if (
        preferredLayoutId > 0 &&
        layouts.value.some((l) => l.id === preferredLayoutId) &&
        layoutId.value !== preferredLayoutId
      ) {
        layoutId.value = preferredLayoutId
        await refreshDashboard()
        return
      }
      if (layoutId.value && !dashboard.value) {
        await refreshDashboard()
      }
      return
    }
    if (force || !project.value) setProject(await getProject(projectId))
    layouts.value = await listLayouts(projectId)
    workspace.loaded = true
    const first = layouts.value[0]
    if (first) {
      if (preferredLayoutId > 0 && layouts.value.some((l) => l.id === preferredLayoutId)) {
        layoutId.value = preferredLayoutId
      } else if (!layouts.value.some((l) => l.id === layoutId.value)) {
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
    if (workspace === activeWorkspace) sharedStandProject.value = next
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
    isHead,
    canEditRehearsal,
    canManageDesign,
    canManageRoster,
    canRunLive,
    clearFeedback,
    runAction,
    refreshDashboard,
    refreshLayouts,
    replaceLayout,
    selectLayout,
    ensureLoaded,
    addLayout,
    setProject,
  }
}
