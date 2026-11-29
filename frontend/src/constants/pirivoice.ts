// 🔗 SSO — ต้นทาง PIRIvoice (IdP)
// ⚠️ build arg VITE_PIRIVOICE_ORIGIN: production = https://www.pirivoice.com · staging = https://prsc-test.pirivoice.com
export const PIRIVOICE_ORIGIN = import.meta.env.VITE_PIRIVOICE_ORIGIN || 'https://www.pirivoice.com'

// 🔗 origin ของเว็บ PIRIvoice — target ของ top-level bounce + postMessage
// ⚠️ build arg VITE_PIRIVOICE_WEB_ORIGIN (แยกจาก VITE_PIRIVOICE_ORIGIN เผื่อ SSO internal อยู่คนละโดเมน)
export const PIRIVOICE_WEB_ORIGIN = import.meta.env.VITE_PIRIVOICE_WEB_ORIGIN || 'https://www.pirivoice.com'

// 🧪 ยอมให้เปิด top-level (ไม่ bounce) — ใช้เฉพาะ E2E test
export const ALLOW_TOP_LEVEL = import.meta.env.VITE_ALLOW_TOP_LEVEL === 'true'
