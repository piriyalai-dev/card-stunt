import api from './api'
import type { ExportFormat, ExportJob, PdfColorMode } from '@/types/domain'

const BASE = '/api/v1'

export async function listExports(eventId: number): Promise<ExportJob[]> {
  return (await api.get(`${BASE}/events/${eventId}/exports`)) as unknown as ExportJob[]
}

export async function createExport(
  eventId: number,
  body: {
    format: ExportFormat
    stand_id?: number | null
    scope?: 'event' | 'stand'
    /** format="sheet" หรือ "pdf": โค้ดตามลำดับที่ต้องพิมพ์ */
    stunt_ids?: number[]
    pdf_color_mode?: PdfColorMode
  },
): Promise<ExportJob> {
  // ลิงก์ QR ในใบพิมพ์ใช้ origin ปัจจุบัน (fallback PUBLIC_WEB_ORIGIN ที่ backend)
  const payload = body.format === 'pdf' || body.format === 'sheet'
    ? { ...body, viewer_origin: window.location.origin }
    : body
  return (await api.post(`${BASE}/events/${eventId}/exports`, payload)) as unknown as ExportJob
}

export async function getExport(jobId: number): Promise<ExportJob> {
  // สถานะต้องสด — ห้าม cache (poll ทุก 2 วิ)
  return (await api.get(`${BASE}/exports/${jobId}`, { noCache: true })) as unknown as ExportJob
}

export async function retryExport(jobId: number): Promise<ExportJob> {
  return (await api.post(`${BASE}/exports/${jobId}/retry`)) as unknown as ExportJob
}

export async function openExportDownload(jobId: number, signal: AbortSignal): Promise<void> {
  const { path } = (await api.post(`${BASE}/exports/${jobId}/download-link`, null, {
    signal,
    timeout: 20_000,
  })) as unknown as { path: string }

  signal.throwIfAborted()
  const link = document.createElement('a')
  link.href = api.getUri({ url: path })
  link.download = ''
  document.body.appendChild(link)
  link.click()
  link.remove()
}

/** บันทึก Blob เป็นไฟล์ผ่าน <a download> — ใช้ร่วมกันทั้ง export */
export function saveBlob(blob: Blob, filename: string): void {
  const url = URL.createObjectURL(blob)
  const link = document.createElement('a')
  link.href = url
  link.download = filename
  document.body.appendChild(link)
  link.click()
  link.remove()
  setTimeout(() => URL.revokeObjectURL(url), 1000)
}
