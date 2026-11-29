// 🔗 SSO — ต้นทาง PIRIvoice (IdP)
// ⚠️ build arg VITE_PIRIVOICE_ORIGIN: production = https://www.pirivoice.com · staging = https://prsc-test.pirivoice.com
export const PIRIVOICE_ORIGIN = import.meta.env.VITE_PIRIVOICE_ORIGIN || 'https://www.pirivoice.com'
