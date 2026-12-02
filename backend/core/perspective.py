"""
🪞 Perspective — กลับด้านมุมมองกรรมการ (judge / front view) ↔ มุมมองนักเรียน (first-person)

หลักการ (blueprint §3.2):
- คนออกแบบวาดผังจากมุมกรรมการ (standing in front of the stand, looking at students)
- นักเรียนนั่งหันหลังให้แสตน หันหน้าเข้าหากรรมการ ⇒ **ซ้ายของกรรมการ = ขวาของนักเรียน**
- ระบบจึงต้อง mirror เพลท/มือซ้าย-ขวาให้อัตโนมัติเมื่อเรนเดอร์ให้เด็ก

ทำไมไม่ขึ้นกับ row_direction/col_direction:
- `extract_plate` (core/grid) คืนเพลทใน **audience orientation** แล้ว
  (คอลัมน์ 0 = ซ้ายสุดที่กรรมการเห็น) เสมอ ไม่ว่า direction จะเป็นอะไร
  ⇒ การ mirror ซ้าย-ขวาภายในเพลทจึงเป็นการ mirror แนวนอนคงที่ ไม่ต้องใช้ direction
- ฟังก์ชันนี้ทดสอบแล้วว่าให้ผลเหมือนกันทั้ง 4 ทิศ (ดู test_perspective.py)
"""
from typing import Dict, List, Optional


def mirror_plate(plate: List[List[Optional[int]]]) -> List[List[Optional[int]]]:
    """mirror เพลทแนวนอน (ซ้าย↔ขวา) — คืนเพลทแบบมุมมองนักเรียน (first-person)."""
    return [list(reversed(row)) for row in plate]


def judge_to_student_hands(judge_left, judge_right) -> Dict[str, object]:
    """แปลงมือซ้าย/ขวาจากมุมกรรมการ → มุมนักเรียน.

    judge_left (สิ่งที่กรรมการเห็นทางซ้ายของที่นั่ง) = มือขวาของนักเรียน
    judge_right = มือซ้ายของนักเรียน
    """
    return {"student_left": judge_right, "student_right": judge_left}


def student_cue_slots(judge_left, judge_right) -> Dict[str, object]:
    """alias ชื่อที่สื่อความหมายกับหน้าจอซ้อม — เหมือน judge_to_student_hands."""
    return judge_to_student_hands(judge_left, judge_right)


def seat_student_view(plate: List[List[Optional[int]]]) -> List[List[Optional[int]]]:
    """เพลทของที่นั่ง ณ มุมมองนักเรียน (mirror แนวนอน)."""
    return mirror_plate(plate)


def is_mirrored() -> bool:
    """นักเรียนหันหน้าเข้าหาคุณ (กรรมการ) เสมอในบริบทแสตนเชียร์ ⇒ ต้อง mirror."""
    return True
