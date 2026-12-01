"""Perspective flip — judge view ↔ student first-person."""
from core.grid import StandGeometry, extract_plate, seat_base
from core.perspective import judge_to_student_hands, mirror_plate, seat_student_view


def test_mirror_plate_horizontal():
    plate = [[1, 2], [3, 4]]
    assert mirror_plate(plate) == [[2, 1], [4, 3]]


def test_mirror_plate_with_none():
    plate = [[1, None, 3]]
    assert seat_student_view(plate) == [[3, None, 1]]


def test_hands_swap():
    r = judge_to_student_hands("red_judge_left", "green_judge_right")
    assert r["student_right"] == "red_judge_left"
    assert r["student_left"] == "green_judge_right"


def test_direction_independent_plate():
    """extract_plate คืน audience orientation ⇒ mirror ให้ผลเหมือนกันทั้ง 4 ทิศ."""
    grid = [None] * (2 * 2 * 2 * 2)  # 2 seats × 2 seats, plate 2×2
    # เขียนเพลทของ seat (0,0) เป็น [[1,2],[3,4]] แบบ row-major ใน audience
    # seat (0,0) อยู่ที่ base ตามทิศ — เขียนค่าผ่าน seat_base เพื่อความชัวร์
    for row_dir in ("bottom_to_top", "top_to_bottom"):
        for col_dir in ("left_to_right", "right_to_left"):
            g = StandGeometry(rows=2, cols=2, sub_rows=2, sub_cols=2,
                              row_direction=row_dir, col_direction=col_dir)
            # สร้าง grid ใหม่ต่อทิศ — วางเพลทเฉพาะ seat (0,0)
            flat = [None] * g.total_cells
            br, bc = seat_base(0, 0, g)
            flat[br * g.grid_width + bc] = 1
            flat[br * g.grid_width + bc + 1] = 2
            flat[(br + 1) * g.grid_width + bc] = 3
            flat[(br + 1) * g.grid_width + bc + 1] = 4
            plate = extract_plate(flat, g, 0, 0)
            assert plate == [[1, 2], [3, 4]]
            assert seat_student_view(plate) == [[2, 1], [4, 3]]
