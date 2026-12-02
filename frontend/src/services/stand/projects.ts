import standApi from './api'
import type {
  StandMember,
  StandMemberRole,
  StandProject,
  StandProjectCreate,
  StandProjectUpdate,
} from '@/types/stand'

export async function listProjects(): Promise<StandProject[]> {
  return (await standApi.get('/projects')) as unknown as StandProject[]
}

export async function createProject(payload: StandProjectCreate): Promise<StandProject> {
  return (await standApi.post('/projects', payload)) as unknown as StandProject
}

export async function getProject(projectId: number): Promise<StandProject> {
  return (await standApi.get(`/projects/${projectId}`)) as unknown as StandProject
}

export async function updateProject(
  projectId: number,
  payload: StandProjectUpdate,
): Promise<StandProject> {
  return (await standApi.patch(`/projects/${projectId}`, payload)) as unknown as StandProject
}

export async function deleteProject(projectId: number): Promise<void> {
  await standApi.delete(`/projects/${projectId}`)
}

export async function listMembers(projectId: number): Promise<StandMember[]> {
  return (await standApi.get(`/projects/${projectId}/members`)) as unknown as StandMember[]
}

export async function addMember(
  projectId: number,
  payload: { user_id: number; role: StandMemberRole },
): Promise<StandMember> {
  return (await standApi.post(
    `/projects/${projectId}/members`,
    payload,
  )) as unknown as StandMember
}

export async function updateMember(
  projectId: number,
  userId: number,
  role: StandMemberRole,
): Promise<StandMember> {
  return (await standApi.patch(
    `/projects/${projectId}/members/${userId}`,
    { role },
  )) as unknown as StandMember
}

export async function removeMember(projectId: number, userId: number): Promise<void> {
  await standApi.delete(`/projects/${projectId}/members/${userId}`)
}
