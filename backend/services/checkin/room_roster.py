"""Add active students from the PIRIvoice directory to participating rooms."""

import asyncio
import re
from collections.abc import Iterable
from uuid import NAMESPACE_URL, uuid5

from core.exceptions import ServiceUnavailableError
from services import pirivoice_client
from services.sso_service import normalize_student_code

ROOM_PATTERN = re.compile(r"(?:ม\.?\s*)?([1-6])\s*/\s*([0-9]+)")


def _room_label(value: str | None) -> tuple[int, int] | None:
    match = ROOM_PATTERN.fullmatch((value or "").strip())
    return (int(match[1]), int(match[2])) if match else None


async def load_room_students(rooms: Iterable[str]) -> dict[str, list[dict]]:
    room_labels = {room: label for room in sorted(set(rooms)) if (label := _room_label(room))}
    levels = sorted({label[0] for label in room_labels.values()})
    grades = await asyncio.gather(*(pirivoice_client.client.get_grade(f"ม.{level}") for level in levels))
    directory = {}
    for grade in grades:
        if not isinstance(grade.get("rooms"), list):
            raise ServiceUnavailableError("ทะเบียนรายชื่อห้องจาก PIRIvoice ไม่ครบ")
        for room in grade["rooms"]:
            label = _room_label(room.get("room_code"))
            if label is not None and isinstance(room.get("students"), list):
                directory[label] = room["students"]
    missing = [room for room, label in room_labels.items() if label not in directory]
    if missing:
        raise ServiceUnavailableError("ไม่พบข้อมูลห้องในทะเบียน PIRIvoice: " + ", ".join(missing))
    return {room: directory[label] for room, label in room_labels.items()}


def _directory_key(room: str, code: str | None, number: int | None, name: str) -> str:
    source_id = code or f"{_room_label(room)}:{number or name}"
    return f"classroom:{uuid5(NAMESPACE_URL, 'pixel-checkin:' + source_id)}"


def _student_number(student: dict) -> int | None:
    number = student.get("student_no")
    return number if type(number) is int and number > 0 else None


def apply_student_numbers(existing: list[dict], students: dict[str, list[dict]],
                          users_by_pv: dict[int, int], users_by_code: dict[str, int]) -> None:
    numbers = {}
    for room, people in students.items():
        for student in people:
            number = _student_number(student)
            if number is None:
                continue
            pv = student.get("pirivoice_user_id")
            code = normalize_student_code(student.get("student_id"))
            user = users_by_pv.get(pv) if pv is not None else users_by_code.get(code or "")
            label = _room_label(room)
            numbers[label, "key", _directory_key(room, code, number, "")] = number
            if pv is not None:
                numbers[label, "key", f"person:{pv}"] = number
            if code:
                numbers[label, "code", code] = number
            if user is not None:
                numbers[label, "user", user] = number
    for person in existing:
        label = _room_label(person.get("room"))
        number = (numbers.get((label, "key", person["person_key"]))
                  or numbers.get((label, "code", normalize_student_code(person.get("student_code"))))
                  or numbers.get((label, "user", person.get("user_id"))))
        if number is not None:
            person["student_no"] = number


def additional_people(existing: list[dict], students: dict[str, list[dict]],
                      users_by_pv: dict[int, int], users_by_code: dict[str, int]) -> list[dict]:
    keys = {person["person_key"] for person in existing}
    accounts = {person["user_id"] for person in existing if person.get("user_id") is not None}
    codes = {code for person in existing if (code := normalize_student_code(person.get("student_code")))}
    additions = []
    for room, people in students.items():
        for person in people:
            pv = person.get("pirivoice_user_id")
            code = normalize_student_code(person.get("student_id"))
            number = person.get("student_no")
            name = (person.get("full_name") or " ".join(
                part for part in (person.get("first_name"), person.get("last_name")) if part
            )).strip()
            if not name or (pv is None and code is None and number is None):
                raise ServiceUnavailableError("ทะเบียน PIRIvoice มีรายชื่อที่ระบุตัวตนไม่ครบ")
            directory_key = _directory_key(room, code, number, name)
            key = f"person:{pv}" if pv is not None else directory_key
            user_id = users_by_pv.get(pv) if pv is not None else users_by_code.get(code or "")
            if key in keys or directory_key in keys or (code and code in codes) or (
                user_id is not None and user_id in accounts
            ):
                continue
            keys.add(key)
            if code:
                codes.add(code)
            if user_id is not None:
                accounts.add(user_id)
            additions.append({"person_key": key, "user_id": user_id, "display_name": name,
                              "room": room, "student_no": _student_number(person), "seat_key": None, "is_reserve": False})
    return additions
