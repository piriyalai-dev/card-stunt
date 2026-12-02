import api from './api'
import type {
  ActionClip,
  ActionClipCreate,
  ActionClipUpdate,
  ActionTrack,
  Frame,
  FrameCreate,
  FrameUpdate,
  LyricClip,
} from '@/types/domain'

const BASE = '/api/v1'

// ── frames ─────────────────────────────────────────────────────────
export async function listFrames(sectionId: number): Promise<Frame[]> {
  return (await api.get(`${BASE}/sections/${sectionId}/frames`)) as unknown as Frame[]
}

export async function createFrame(sectionId: number, body: FrameCreate): Promise<Frame> {
  return (await api.post(`${BASE}/sections/${sectionId}/frames`, body)) as unknown as Frame
}

export async function updateFrame(frameId: number, body: FrameUpdate): Promise<Frame> {
  return (await api.patch(`${BASE}/frames/${frameId}`, body)) as unknown as Frame
}

export async function deleteFrame(frameId: number): Promise<void> {
  await api.delete(`${BASE}/frames/${frameId}`)
}

export async function reorderFrames(sectionId: number, order: number[]): Promise<void> {
  await api.patch(`${BASE}/sections/${sectionId}/frames/reorder`, { order })
}

// ── action tracks ──────────────────────────────────────────────────
export async function listTracks(sectionId: number): Promise<ActionTrack[]> {
  return (await api.get(`${BASE}/sections/${sectionId}/tracks`)) as unknown as ActionTrack[]
}

export async function createTrack(sectionId: number, body: { name: string; order_index?: number }): Promise<ActionTrack> {
  return (await api.post(`${BASE}/sections/${sectionId}/tracks`, body)) as unknown as ActionTrack
}

export async function deleteTrack(trackId: number): Promise<void> {
  await api.delete(`${BASE}/tracks/${trackId}`)
}

// ── action clips ───────────────────────────────────────────────────
export async function listClips(trackId: number): Promise<ActionClip[]> {
  return (await api.get(`${BASE}/tracks/${trackId}/clips`)) as unknown as ActionClip[]
}

export async function createClip(trackId: number, body: ActionClipCreate): Promise<ActionClip> {
  return (await api.post(`${BASE}/tracks/${trackId}/clips`, body)) as unknown as ActionClip
}

export async function updateClip(clipId: number, body: ActionClipUpdate): Promise<ActionClip> {
  return (await api.patch(`${BASE}/clips/${clipId}`, body)) as unknown as ActionClip
}

export async function deleteClip(clipId: number): Promise<void> {
  await api.delete(`${BASE}/clips/${clipId}`)
}

// ── lyric clips ────────────────────────────────────────────────────
export async function listLyrics(sectionId: number): Promise<LyricClip[]> {
  return (await api.get(`${BASE}/sections/${sectionId}/lyrics`)) as unknown as LyricClip[]
}

export async function createLyric(
  sectionId: number,
  body: { text: string; kind?: string; start_ms?: number; duration_ms?: number; order_index?: number },
): Promise<LyricClip> {
  return (await api.post(`${BASE}/sections/${sectionId}/lyrics`, body)) as unknown as LyricClip
}

export async function updateLyric(
  lyricId: number,
  body: { text?: string; kind?: string; start_ms?: number; duration_ms?: number; order_index?: number },
): Promise<LyricClip> {
  return (await api.patch(`${BASE}/lyrics/${lyricId}`, body)) as unknown as LyricClip
}

export async function deleteLyric(lyricId: number): Promise<void> {
  await api.delete(`${BASE}/lyrics/${lyricId}`)
}
