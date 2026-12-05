"""Pure domain helpers for resolving seat instructions, equipment and overview frames."""

from models.stand.rehearsal_schemas import (
    Cue,
    Equipment,
    Hand,
    Holding,
    Item,
    Move,
    Sheet,
)

__all__ = [
    "Cue",
    "Equipment",
    "Hand",
    "Holding",
    "Item",
    "Move",
    "Sheet",
    "seat_keys",
    "seat_label",
    "seat_equipment_summary",
    "validate_kit",
    "resolve",
    "suggest_target_matches",
    "seat_sheet",
]


def seat_keys(layout: dict) -> set[str]:
    blocked = {(b["row"], b["col"]) for b in layout["blocked_seats"]}
    return {
        f"{r},{c}"
        for r in range(layout["rows"])
        for c in range(layout["cols"])
        if (r, c) not in blocked
    }


def seat_label(seat: dict) -> str:
    def axis(index: int, style: str) -> str:
        if style == "numeric":
            return str(index + 1)
        letters = ""
        n = index + 1
        while n:
            n, digit = divmod(n - 1, 26)
            letters = chr(65 + digit) + letters
        return letters

    return (
        seat["col_label_prefix"]
        + axis(seat["col_index"], seat["col_label_style"])
        + seat["row_label_prefix"]
        + axis(seat["row_index"], seat["row_label_style"])
    )


def seat_equipment_summary(kit: Equipment, key: str) -> list[dict]:
    """รายการอุปกรณ์ที่นั่ง key ถืออยู่ พร้อมชนิดและสีแต่ละหน้า."""
    out = []
    for holding in kit.seats.get(key, []):
        item = kit.items.get(holding.item)
        if not item:
            continue
        out.append(
            {
                "item": holding.item,
                "hand": holding.hand,
                "kind": item.kind,
                "states": dict(item.states),
            }
        )
    return out


def validate_kit(kit: Equipment, seats: set[str]) -> None:
    if kit.seats.keys() - seats:
        raise ValueError("พบที่นั่งที่ถูกปิดหรืออยู่นอกผัง")
    for name, item in kit.items.items():
        expected = 1 if item.kind == "หน้าเดียว" else 2
        if (
            not name.strip()
            or len(item.states) != expected
            or not all(k.strip() and v.strip() for k, v in item.states.items())
        ):
            raise ValueError(f"ตรวจหน้าและสีของ {name}")
    for key, holdings in kit.seats.items():
        pairs = {(h.item, h.hand) for h in holdings}
        if len(pairs) != len(holdings) or any(h.item not in kit.items for h in holdings):
            raise ValueError(f"ตรวจรายการอุปกรณ์ที่ {key}")


def resolve(sheet: Sheet, kit: Equipment, seats: set[str]) -> tuple[list[dict[str, str]], list[str]]:
    hands: dict[str, dict[str, str]] = {}
    colors: dict[str, str] = {}
    frames: list[dict[str, str]] = []
    problems: list[str] = []
    for i, cue in enumerate(sheet.cues, 1):
        if not cue.movement_confirmed:
            problems.append(f"คิว {i} ยังไม่ได้ตรวจท่าจากต้นฉบับ")
        if cue.line and cue.line > len(sheet.lyrics):
            raise ValueError(f"คิว {i} อ้างวรรคที่ไม่มี")
        if (cue.moves.keys() | cue.targets.keys()) - seats:
            raise ValueError(f"คิว {i} มีที่นั่งนอกผัง")
        for key, moves in cue.moves.items():
            if len({m.hand for m in moves}) != len(moves) or (
                len(moves) > 1 and any(m.hand == "สองมือ" for m in moves)
            ):
                problems.append(f"คิว {i} ที่นั่ง {key} มีคำสั่งมือซ้อนกัน")
            for m in moves:
                value = m.appearance
                item = kit.items.get(m.item)
                if m.item and (
                    not item
                    or m.state not in item.states
                    or not any(
                        h.item == m.item and h.hand == m.hand
                        for h in kit.seats.get(key, [])
                    )
                ):
                    problems.append(f"คิว {i} ที่นั่ง {key} ตรวจ {m.item} มือ{m.hand}")
                    continue
                if m.item and item:
                    value = item.states[m.state]
                visible = hands.setdefault(key, {})
                if m.hand == "สองมือ":
                    visible.clear()
                else:
                    visible.pop("สองมือ", None)
                visible[m.hand] = value if m.visible else ""
                # Audience sees the student's right hand on the left.
                colors[key] = " / ".join(
                    dict.fromkeys(
                        visible[h] for h in ("ขวา", "สองมือ", "ซ้าย") if visible.get(h)
                    )
                )
        for key, target in cue.targets.items():
            if target != colors.get(key):
                problems.append(f"คิว {i} ที่นั่ง {key} ต้องการ {target}")
        frames.append(dict(colors))
    return frames, problems


def suggest_target_matches(
    sheet: Sheet, kit: Equipment, seats: set[str]
) -> list[dict[str, list[dict]]]:
    """ต่อแต่ละคิว คืนรายการตัวเลือก move ที่ทำสีเป้าหมายได้สำหรับที่นั่งที่มี target."""
    suggestions: list[dict[str, list[dict]]] = []
    for cue in sheet.cues:
        cue_map: dict[str, list[dict]] = {}
        for key, target in cue.targets.items():
            if key not in seats or not target:
                continue
            options: list[dict] = []
            for holding in kit.seats.get(key, []):
                item = kit.items.get(holding.item)
                if not item:
                    continue
                for face, color_val in item.states.items():
                    if color_val == target:
                        options.append(
                            {
                                "hand": holding.hand,
                                "item": holding.item,
                                "state": face,
                                "action": "แสดง",
                                "appearance": color_val,
                                "visible": True,
                            }
                        )
            cue_map[key] = options
        suggestions.append(cue_map)
    return suggestions


def seat_sheet(release: dict, key: str, equipment: list[dict] | None = None) -> dict:
    cues = []
    held: dict[str, dict] = {}
    for cue in release["sheet"]["cues"]:
        moves = cue["moves"].get(key, [])
        for move in moves:
            if move["hand"] == "สองมือ":
                held.clear()
            else:
                held.pop("สองมือ", None)
            held[move["hand"]] = move
        cues.append(
            {k: cue[k] for k in ("signal", "kind", "beats", "line", "highlight")}
            | {"moves": moves, "held": list(held.values())}
        )
    next_move = None
    for ordinal in range(len(cues) - 1, -1, -1):
        cues[ordinal]["until"] = next_move
        if cues[ordinal]["moves"]:
            next_move = ordinal + 1
    out = {**release["sheet"], "cues": cues}
    if equipment is not None:
        out["equipment"] = equipment
    return out
