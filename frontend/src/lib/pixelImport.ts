import type { ColorOut, StuntOut } from '@/types/domain'

export function pendingImportKey(sceneId: number) {
  return `pixelstand:pending-import:${sceneId}`
}

export function paletteSignature(colors: readonly ColorOut[]) {
  return JSON.stringify(colors.map(({ id, hex }) => [id, hex]).sort(([a], [b]) => Number(a) - Number(b)))
}

export interface PixelImportContext {
  eventId: number
  stuntId: number
  standId: number
  side: StuntOut['side']
  paletteId: number
  paletteSignature: string
}
