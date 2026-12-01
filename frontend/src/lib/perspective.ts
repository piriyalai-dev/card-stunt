/**
 * 🪞 Perspective — judge view ↔ student first-person (mirror ซ้าย-ขวา)
 *
 * คนออกแบบวาดจากมุมกรรมการ · นักเรียนหันหน้าเข้าหากรรมการ
 * ⇒ ซ้ายของกรรมการ = ขวาของนักเรียน · mirror เพลทแนวนอนเมื่อเรนเดอร์ให้เด็ก
 *
 * มิเรอร์คงที่ไม่ขึ้นกับ row/col direction เพราะ extract_plate คืน audience orientation แล้ว
 */

export type Plate = Array<Array<number | null>>

export function mirrorPlate(plate: Plate): Plate {
  return plate.map((row) => [...row].reverse())
}

export function seatStudentView(plate: Plate): Plate {
  return mirrorPlate(plate)
}

export interface HandSlots<T = unknown> {
  studentLeft: T
  studentRight: T
}

/** judge_left = มือขวานักเรียน · judge_right = มือซ้ายนักเรียน */
export function judgeToStudentHands<T>(judgeLeft: T, judgeRight: T): HandSlots<T> {
  return { studentLeft: judgeRight, studentRight: judgeLeft }
}
