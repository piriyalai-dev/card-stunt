"""PIRIvoice student records indexed by account ID and student code."""
import asyncio

from core.natural_sort import natural_key
from services import pirivoice_client, sso_service


def _student_grade_maps(grades: list[dict]) -> tuple[dict[int, dict], dict[str, dict]]:
    """รวมนักเรียนทุกชั้นเป็น map — ใช้ uid ก่อน fallback student_code"""
    by_user: dict[int, dict] = {}
    by_code: dict[str, dict] = {}
    for grade in grades:
        for room in grade.get("rooms", []):
            room_code = str(room.get("room_code") or "")
            for student in room.get("students", []):
                item = dict(student)
                if item.get("room_code") is None and room_code:
                    item["room_code"] = room_code
                uid = item.get("pirivoice_user_id")
                if uid is not None:
                    by_user[int(uid)] = item
                code = sso_service.normalize_student_code(item.get("student_id"))
                if code:
                    by_code[code] = item
    return by_user, by_code


async def load_student_grade_maps() -> tuple[list[str], dict[int, dict], dict[str, dict]]:
    levels_data = await pirivoice_client.client.get_levels()
    levels = sorted(
        {
            str(level).strip()
            for level in (levels_data.get("levels") or [])
            if str(level).strip()
        },
        key=natural_key,
    )
    grades = list(await asyncio.gather(
        *(pirivoice_client.client.get_grade(level) for level in levels),
    ))
    by_user, by_code = _student_grade_maps(grades)
    return levels, by_user, by_code
