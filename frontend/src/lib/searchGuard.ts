// 🔍 PirivoiceUserSearchInput — กันยิง API ตอนพิมพ์ไม่ครบ (anti-dump ฝั่ง frontend)
// แยกเป็น pure function เพื่อให้ทดสอบได้

/** พิมพ์ ≥2 ตัวอักษรถึงจะยิง search ไป PIRIvoice (ตัดช่องว่าง) */
export function canSearchPirivoice(q: string): boolean {
  return q.trim().length >= 2
}
