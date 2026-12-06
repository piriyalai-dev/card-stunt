"""Authoritative Python Compiler สำหรับ TimelineSourceDoc v1 (TIMELINE-SPEC.md, ADR-016/018/019).

Pure domain module — ห้ามเข้าถึง DB/HTTP; ผลลัพธ์ต้องตรงกับ TypeScript Preview Compiler
แบบ canonical JSON 100% ผ่าน backend/tests/fixtures/stand_timeline_golden.json
"""

from __future__ import annotations

from bisect import bisect_left
from dataclasses import dataclass

from core.stand.errors import invalid
from core.stand.rehearsal import seat_keys
from models.stand.rehearsal_schemas import Cue, Equipment, Hand, Move, Sheet
from models.stand.timeline_schemas import (
    BaseStateClip,
    CompiledCue,
    CompiledIssue,
    CompiledTimeline,
    OverlayClip,
    TimelineSourceDoc,
    TimelineUpgradeBlocker,
)

# เพดานเอกสารและการขยายตัว (TIMELINE-SPEC §7.2)
MAX_LYRIC_LINES = 200
MAX_LYRIC_LINE_CHARS = 500
MAX_MAIN_CLIPS = 256
MAX_TOTAL_BEATS = 4_096
MAX_OVERLAY_TRACKS = 16
MAX_CLIPS_PER_TRACK = 128
MAX_TOTAL_OVERLAY_CLIPS = 512
MAX_LYRIC_BLOCKS = 256
MAX_SECTIONS = 32
MAX_EQUIPMENT_ITEMS = 64
MAX_SAVED_PATTERNS = 64
MAX_COMPILED_SLICES = 1_024
MAX_WORK_OPS = 250_000
MAX_ISSUES_RETURNED = 200
MAX_FRAME_BEATS = 128
MAX_RELEASE_BYTES = 4 * 1024 * 1024  # 4 MiB

_HAND_ORDER: tuple[Hand, ...] = ("ซ้าย", "ขวา", "สองมือ")
_COLOR_HAND_ORDER: tuple[Hand, ...] = ("ขวา", "สองมือ", "ซ้าย")


def beat_to_ms(beat: int, bpm: int) -> int:
    """Integer half-up boundary math จาก beat = 0 (TIMELINE-SPEC §1.2)."""
    if bpm <= 0:
        raise ValueError("bpm ต้องมากกว่า 0")
    return (beat * 60_000 + bpm // 2) // bpm


def beats_per_bar(meter: str) -> int:
    head = meter.split("/", 1)[0]
    val = int(head)
    if val <= 0:
        raise ValueError("สัดส่วนจังหวะไม่ถูกต้อง")
    return val


def _seat_sort_key(seat: str) -> tuple[int, int]:
    r_str, c_str = seat.split(",", 1)
    return int(r_str), int(c_str)


def _issue_sort_key(issue: CompiledIssue) -> tuple:
    if issue.seat and "," in issue.seat:
        row, col = _seat_sort_key(issue.seat)
    else:
        row, col = -1, -1
    return (
        0 if issue.severity == "error" else 1,
        -1 if issue.slice_index is None else issue.slice_index,
        -1 if issue.beat is None else issue.beat,
        row,
        col,
        issue.code,
        tuple(issue.track_ids),
        issue.message,
    )


def _finalize_issues(issues: list[CompiledIssue]) -> tuple[list[CompiledIssue], int, bool]:
    """เรียง issues แบบ deterministic, ประเมิน has_errors ก่อนตัดรายการ, cap ที่ 200."""
    sorted_issues = sorted(issues, key=_issue_sort_key)
    has_errors = any(i.severity == "error" for i in sorted_issues)
    if len(sorted_issues) > MAX_ISSUES_RETURNED:
        truncated = len(sorted_issues) - MAX_ISSUES_RETURNED
        return sorted_issues[:MAX_ISSUES_RETURNED], truncated, has_errors
    return sorted_issues, 0, has_errors


def _is_empty_slot(move: Move | None) -> bool:
    return (
        move is None
        or (
            move.item == ""
            and move.state == ""
            and move.appearance == ""
            and move.visible is False
        )
    )


def _same_held_state(a: Move, b: Move) -> bool:
    return (
        a.item == b.item
        and a.state == b.state
        and a.appearance == b.appearance
        and a.visible == b.visible
    )


def _apply_move(held: dict[Hand, Move], move: Move) -> None:
    if move.hand == "สองมือ":
        held.clear()
    else:
        held.pop("สองมือ", None)
    if _is_empty_slot(move):
        held.pop(move.hand, None)
    else:
        held[move.hand] = move


def _seat_color(held: dict[Hand, Move]) -> str:
    colors: list[str] = []
    for h in _COLOR_HAND_ORDER:
        m = held.get(h)
        if m and m.visible and m.appearance and m.appearance not in colors:
            colors.append(m.appearance)
    return " / ".join(colors)


_SYNTH_HIDE_LEFT = Move.model_construct(
    action="เก็บท่า",
    hand="ซ้าย",
    item="",
    state="",
    appearance="",
    visible=False,
    retrigger=False,
)
_SYNTH_HIDE_RIGHT = Move.model_construct(
    action="เก็บท่า",
    hand="ขวา",
    item="",
    state="",
    appearance="",
    visible=False,
    retrigger=False,
)
_SYNTH_HIDE_TWO = Move.model_construct(
    action="เก็บท่า",
    hand="สองมือ",
    item="",
    state="",
    appearance="",
    visible=False,
    retrigger=False,
)


def _synthetic_hide(hand: Hand) -> Move:
    if hand == "ซ้าย":
        return _SYNTH_HIDE_LEFT
    if hand == "ขวา":
        return _SYNTH_HIDE_RIGHT
    return _SYNTH_HIDE_TWO


def _synthetic_restore(move: Move, *, from_overlay: bool) -> Move:
    return Move.model_construct(
        action="กลับท่าเสริม" if from_overlay else "กลับท่าหลัก",
        hand=move.hand,
        item=move.item,
        state=move.state,
        appearance=move.appearance,
        visible=move.visible,
        retrigger=False,
    )


def _apply_move_slots(slots: list[Move | None], move: Move) -> None:
    empty = (
        move.item == ""
        and move.state == ""
        and move.appearance == ""
        and move.visible is False
    )
    hand = move.hand
    if hand == "สองมือ":
        slots[0] = None
        slots[1] = None
        slots[2] = None if empty else move
    elif hand == "ซ้าย":
        slots[2] = None
        slots[0] = None if empty else move
    else:
        slots[2] = None
        slots[1] = None if empty else move


def _seat_color_slots(slots: list[Move | None]) -> str:
    # _COLOR_HAND_ORDER = ("ขวา", "สองมือ", "ซ้าย") -> indices 1, 2, 0
    r = slots[1]
    t = slots[2]
    l = slots[0]
    c1 = r.appearance if (r is not None and r.visible and r.appearance) else ""
    c2 = t.appearance if (t is not None and t.visible and t.appearance) else ""
    c3 = l.appearance if (l is not None and l.visible and l.appearance) else ""
    if not c1 and not c2 and not c3:
        return ""
    out = c1
    if c2 and c2 != c1:
        out = f"{out} / {c2}" if out else c2
    if c3 and c3 != c1 and c3 != c2:
        out = f"{out} / {c3}" if out else c3
    return out


def _should_keep_authored_slots(prev: list[Move | None], edge: Move) -> bool:
    if edge.item == "" or edge.retrigger:
        return True
    hand = edge.hand
    prev_m = prev[0] if hand == "ซ้าย" else (prev[1] if hand == "ขวา" else prev[2])
    if prev_m is None:
        return True
    if (
        prev_m.item != edge.item
        or prev_m.state != edge.state
        or prev_m.appearance != edge.appearance
        or prev_m.visible != edge.visible
    ):
        return True
    return prev_m.action != edge.action


def validate_timeline_limits(
    doc: TimelineSourceDoc,
    lyrics: list[str],
    kit: Equipment,
) -> None:
    """ตรวจเพดานเอกสารระดับ input ตาม TIMELINE-SPEC §7.2 (คืน 422 ERR-STAND-TIMELINE-LIMIT-EXCEEDED)."""
    if len(lyrics) > MAX_LYRIC_LINES or any(len(line) > MAX_LYRIC_LINE_CHARS for line in lyrics):
        raise invalid(
            "ERR-STAND-TIMELINE-LIMIT-EXCEEDED",
            f"เนื้อร้องเกินเพดาน ({MAX_LYRIC_LINES} บรรทัด / {MAX_LYRIC_LINE_CHARS} ตัวอักษรต่อบรรทัด)",
        )
    if len(doc.main_clips) > MAX_MAIN_CLIPS:
        raise invalid(
            "ERR-STAND-TIMELINE-LIMIT-EXCEEDED",
            f"จำนวนคลิปหลักเกินเพดาน {MAX_MAIN_CLIPS} คลิป",
        )
    total_beats = sum(c.duration_beats for c in doc.main_clips)
    if total_beats > MAX_TOTAL_BEATS:
        raise invalid(
            "ERR-STAND-TIMELINE-LIMIT-EXCEEDED",
            f"ความยาวรวม {total_beats} บีต เกินเพดาน {MAX_TOTAL_BEATS} บีต",
        )
    if len(doc.overlay_tracks) > MAX_OVERLAY_TRACKS:
        raise invalid(
            "ERR-STAND-TIMELINE-LIMIT-EXCEEDED",
            f"จำนวนแทร็กท่าเสริมเกินเพดาน {MAX_OVERLAY_TRACKS} แทร็ก",
        )
    total_overlay_clips = 0
    for track in doc.overlay_tracks:
        if len(track.clips) > MAX_CLIPS_PER_TRACK:
            raise invalid(
                "ERR-STAND-TIMELINE-LIMIT-EXCEEDED",
                f"แทร็ก '{track.name}' มีคลิปเกินเพดาน {MAX_CLIPS_PER_TRACK} คลิป",
            )
        total_overlay_clips += len(track.clips)
    if total_overlay_clips > MAX_TOTAL_OVERLAY_CLIPS:
        raise invalid(
            "ERR-STAND-TIMELINE-LIMIT-EXCEEDED",
            f"จำนวนคลิปท่าเสริมรวมเกินเพดาน {MAX_TOTAL_OVERLAY_CLIPS} คลิป",
        )
    if len(doc.lyric_blocks) > MAX_LYRIC_BLOCKS:
        raise invalid(
            "ERR-STAND-TIMELINE-LIMIT-EXCEEDED",
            f"จำนวนบล็อกคำร้องเกินเพดาน {MAX_LYRIC_BLOCKS} บล็อก",
        )
    if len(doc.sections) > MAX_SECTIONS:
        raise invalid(
            "ERR-STAND-TIMELINE-LIMIT-EXCEEDED",
            f"จำนวนมาร์กเกอร์ท่อนเพลงเกินเพดาน {MAX_SECTIONS} มาร์กเกอร์",
        )
    if len(kit.items) > MAX_EQUIPMENT_ITEMS:
        raise invalid(
            "ERR-STAND-TIMELINE-LIMIT-EXCEEDED",
            f"จำนวนชนิดอุปกรณ์เกินเพดาน {MAX_EQUIPMENT_ITEMS} ชนิดสำหรับคอมไพล์ v1",
        )


def validate_timeline_references(
    doc: TimelineSourceDoc,
    valid_seats: set[str],
    valid_zone_ids: set[int],
    lyric_count: int,
) -> None:
    """Hard validation (422) ตาม TIMELINE-SPEC §4.2 #6 และ §7.1."""
    seen_ids: set[str] = set()

    def _register_id(entity_id: str, label: str) -> None:
        if entity_id in seen_ids:
            raise invalid("ERR-STAND-REHEARSAL-INVALID", f"พบ ID ซ้ำในเอกสารไทม์ไลน์: {label} ({entity_id})")
        seen_ids.add(entity_id)

    for idx, clip in enumerate(doc.main_clips, 1):
        _register_id(clip.id, f"main_clip[{idx}]")
        if clip.line is not None and clip.line > lyric_count:
            raise invalid("ERR-STAND-REHEARSAL-INVALID", f"คลิปหลัก {idx} อ้างบรรทัดคำร้องที่ไม่มี ({clip.line})")
        if not (clip.moves.keys() <= valid_seats and clip.targets.keys() <= valid_seats):
            raise invalid("ERR-STAND-CLIP-TARGET-INVALID", f"คลิปหลัก {idx} มีที่นั่งนอกผังหรือถูกบล็อก")

    for idx, block in enumerate(doc.lyric_blocks, 1):
        _register_id(block.id, f"lyric_block[{idx}]")
        if block.line_no is not None and block.line_no > lyric_count:
            raise invalid("ERR-STAND-REHEARSAL-INVALID", f"บล็อกคำร้อง {idx} อ้างบรรทัดที่ไม่มี ({block.line_no})")

    for idx, section in enumerate(doc.sections, 1):
        _register_id(section.id, f"section[{idx}]")

    def _check_selector(selector, context: str) -> None:
        if selector.type == "zone":
            if selector.zone_id not in valid_zone_ids:
                raise invalid("ERR-STAND-CLIP-TARGET-INVALID", f"{context} อ้างโซนที่ไม่มีในผัง ({selector.zone_id})")
        elif selector.type == "seats":
            if set(selector.seats) - valid_seats:
                raise invalid("ERR-STAND-CLIP-TARGET-INVALID", f"{context} มีที่นั่งนอกผังหรือถูกบล็อก")

    for track in doc.overlay_tracks:
        _register_id(track.id, f"overlay_track({track.name})")
        _check_selector(track.default_target, f"แทร็ก '{track.name}' default_target")
        ordered_clips = sorted(track.clips, key=lambda c: (c.start_beat, c.id))
        prev_clip: OverlayClip | None = None
        for clip in ordered_clips:
            _register_id(clip.id, f"overlay_clip({track.name})")
            _check_selector(clip.target, f"คลิป '{clip.id}' ในแทร็ก '{track.name}'")
            if clip.is_continuation:
                if (
                    prev_clip is None
                    or prev_clip.start_beat + prev_clip.duration_beats != clip.start_beat
                    or prev_clip.wave is not None
                    or clip.wave is not None
                    or prev_clip.target != clip.target
                    or prev_clip.move != clip.move
                ):
                    raise invalid(
                        "ERR-STAND-REHEARSAL-INVALID",
                        f"คลิป continuation '{clip.id}' ไม่ตรงเงื่อนไขต่อจากคลิปก่อนหน้าบนแทร็ก '{track.name}'",
                    )
            prev_clip = clip


def hydrate_legacy_sheet_to_timeline(
    song_id: int,
    sheet: Sheet,
    *,
    kit: Equipment | None = None,
    default_beats: int = 16,
) -> tuple[TimelineSourceDoc | None, TimelineUpgradeBlocker | None]:
    """Pure read-time projection จาก 030 Sheet -> TimelineSourceDoc v1 (TIMELINE-SPEC §6 #2–#3).

    - ไม่เขียน DB และให้ clip ID เชิงกำหนดแน่นอน legacy-clip-{song_id}-{i}
    - ตั้ง retrigger=True บนทุก authored move ของ 030 เพื่อรักษาทุกขอบคำสั่งเดิม
    - หากเกินเพดาน NLE ให้คืน (None, TimelineUpgradeBlocker) โดยไม่ตัดข้อมูล
    """
    clips: list[BaseStateClip] = []
    for i, cue in enumerate(sheet.cues):
        beats = int(cue.beats or default_beats)
        if beats < 1 or beats > 512:
            return None, TimelineUpgradeBlocker(
                code="ERR-STAND-TIMELINE-LIMIT-EXCEEDED",
                message=f"คิวที่ {i + 1} มีจำนวนบีต ({beats}) นอกช่วงที่ Studio v1 รองรับ (1–512)",
            )
        hydrated_moves: dict[str, list[Move]] = {}
        for seat in sorted(cue.moves.keys(), key=_seat_sort_key):
            hydrated_moves[seat] = [
                m.model_copy(update={"retrigger": True}) for m in cue.moves[seat]
            ]
        hydrated_targets = {
            seat: cue.targets[seat] for seat in sorted(cue.targets.keys(), key=_seat_sort_key)
        }
        clips.append(
            BaseStateClip(
                id=f"legacy-clip-{song_id}-{i}",
                duration_beats=beats,
                signal=cue.signal,
                kind=cue.kind,
                line=cue.line,
                highlight=cue.highlight,
                movement_confirmed=cue.movement_confirmed,
                moves=hydrated_moves,
                targets=hydrated_targets,
            )
        )

    doc = TimelineSourceDoc(main_clips=clips)
    try:
        validate_timeline_limits(doc, sheet.lyrics, kit or Equipment())
    except Exception as exc:
        code = getattr(exc, "code", "ERR-STAND-TIMELINE-LIMIT-EXCEEDED")
        message = getattr(exc, "message", str(exc))
        return None, TimelineUpgradeBlocker(code=code, message=message)
    return doc, None


@dataclass(frozen=True)
class _OverlayInterval:
    track_order: int
    track_id: str
    clip_id: str
    start_beat: int
    end_beat: int
    seats: tuple[str, ...]
    move: Move
    is_continuation: bool


def _resolve_validated_move_indexed(
    move: Move,
    seat: str,
    kit_item_states: dict[str, dict[str, str]],
    seat_holdings: dict[str, set[tuple[str, str]]],
) -> Move | None:
    """Fast-path move validation using pre-indexed kit tables (identical semantics to _resolve_validated_move)."""
    if not move.item:
        return move
    states = kit_item_states.get(move.item)
    if states is None or move.state not in states:
        return None
    holdings = seat_holdings.get(seat)
    if not holdings or (move.item, move.hand) not in holdings:
        return None
    resolved_appearance = states[move.state]
    if resolved_appearance == move.appearance:
        return move
    return move.model_copy(update={"appearance": resolved_appearance})


def _resolve_validated_move(
    move: Move,
    seat: str,
    kit: Equipment,
) -> Move | None:
    """ตรวจอุปกรณ์/หน้า/มือของ move (กฎเดียวกับ rehearsal.py:114-126); คืน move ที่เติม appearance แล้ว หรือ None หากผิด."""
    if not move.item:
        return move
    item = kit.items.get(move.item)
    if (
        not item
        or move.state not in item.states
        or not any(
            h.item == move.item and h.hand == move.hand
            for h in kit.seats.get(seat, [])
        )
    ):
        return None
    resolved_appearance = item.states[move.state]
    if resolved_appearance == move.appearance:
        return move
    return move.model_copy(update={"appearance": resolved_appearance})


def _collect_overlap_errors(doc: TimelineSourceDoc) -> list[CompiledIssue]:
    issues: list[CompiledIssue] = []

    # 1. LyricTimelineBlock overlap
    ordered_lyrics = sorted(doc.lyric_blocks, key=lambda b: (b.start_beat, b.id))
    for i in range(len(ordered_lyrics)):
        a = ordered_lyrics[i]
        a_end = a.start_beat + a.duration_beats
        for j in range(i + 1, len(ordered_lyrics)):
            b = ordered_lyrics[j]
            b_end = b.start_beat + b.duration_beats
            if a.start_beat < b_end and b.start_beat < a_end:
                issues.append(
                    CompiledIssue(
                        severity="error",
                        code="LYRIC_OVERLAP",
                        beat=max(a.start_beat, b.start_beat),
                        message=f"บล็อกคำร้อง '{a.id}' และ '{b.id}' ซ้อนทับกันที่บีต {max(a.start_beat, b.start_beat)}",
                    )
                )

    # 2. Within-track OverlayClip overlap (skip muted tracks)
    for track in sorted(doc.overlay_tracks, key=lambda t: (t.order_index, t.id)):
        if track.muted:
            continue
        ordered = sorted(track.clips, key=lambda c: (c.start_beat, c.id))
        for i in range(len(ordered)):
            a = ordered[i]
            a_end = a.start_beat + a.duration_beats
            for j in range(i + 1, len(ordered)):
                b = ordered[j]
                b_end = b.start_beat + b.duration_beats
                if a.start_beat < b_end and b.start_beat < a_end:
                    issues.append(
                        CompiledIssue(
                            severity="error",
                            code="TRACK_OVERLAP",
                            beat=max(a.start_beat, b.start_beat),
                            track_ids=[track.id],
                            message=f"คลิป '{a.id}' และ '{b.id}' บนแทร็ก '{track.name}' ซ้อนทับกัน",
                        )
                    )
    return issues


def _normalize_zone_seats(raw_cells: list) -> list[str]:
    out: list[str] = []
    for cell in raw_cells:
        if isinstance(cell, dict):
            out.append(f"{int(cell['row'])},{int(cell['col'])}")
        elif isinstance(cell, str):
            out.append(cell)
        elif isinstance(cell, (list, tuple)) and len(cell) == 2:
            out.append(f"{int(cell[0])},{int(cell[1])}")
    return out


def _expand_wave_groups(
    clip: OverlayClip,
    target_seats: list[str],
    layout: dict,
) -> list[tuple[int, int, list[str]]]:
    """คืนรายการ (sub_start, raw_end, group_seats) ตาม TIMELINE-SPEC §5.2."""
    clip_end = clip.start_beat + clip.duration_beats
    if clip.wave is None:
        return [(clip.start_beat, clip_end, target_seats)]

    rows = int(layout["rows"])
    cols = int(layout["cols"])
    col_ltr = layout.get("col_direction", "left_to_right") == "left_to_right"
    row_btt = layout.get("row_direction", "bottom_to_top") == "bottom_to_top"

    coords: list[tuple[str, int, int]] = []
    for s in target_seats:
        r, c = _seat_sort_key(s)
        vx = c if col_ltr else (cols - 1 - c)
        vy = r if row_btt else (rows - 1 - r)
        coords.append((s, vx, vy))

    direction = clip.wave.direction
    if direction in ("center_out", "edges_in"):
        vxs = [vx for _, vx, _ in coords]
        mid2 = min(vxs) + max(vxs)
    else:
        mid2 = 0

    ranked: dict[int, list[str]] = {}
    for s, vx, vy in coords:
        if direction == "left_to_right":
            rank = vx
        elif direction == "right_to_left":
            rank = -vx
        elif direction == "bottom_to_top":
            rank = vy
        elif direction == "top_to_bottom":
            rank = -vy
        elif direction == "center_out":
            rank = abs(2 * vx - mid2)
        else:  # edges_in
            rank = -abs(2 * vx - mid2)
        ranked.setdefault(rank, []).append(s)

    groups: list[tuple[int, int, list[str]]] = []
    for g, rank in enumerate(sorted(ranked.keys())):
        sub_start = clip.start_beat + g * clip.wave.step_beats
        if clip.wave.hold_mode == "until_clip_end":
            raw_end = clip_end
        else:
            raw_end = min(clip_end, sub_start + int(clip.wave.hold_beats or 1))
        groups.append((sub_start, raw_end, ranked[rank]))
    return groups


def compile_timeline(
    doc: TimelineSourceDoc,
    *,
    bpm: int,
    meter: str,
    count_in_beats: int = 0,
    lyrics: list[str] | None = None,
    layout: dict,
    zones_by_id: dict[int, list] | None = None,
    kit: Equipment | None = None,
) -> CompiledTimeline:
    """คอมไพล์ TimelineSourceDoc v1 แบบกำหนดแน่นอนตาม TIMELINE-SPEC §4–§7."""
    lyric_list = lyrics or []
    equipment = kit or Equipment()
    zones_map = zones_by_id or {}

    validate_timeline_limits(doc, lyric_list, equipment)
    valid_seats = seat_keys(layout)
    validate_timeline_references(doc, valid_seats, set(zones_map.keys()), len(lyric_list))

    pre_roll_ms = beat_to_ms(count_in_beats, bpm)

    if not doc.main_clips:
        issues, truncated, has_errors = _finalize_issues(
            [
                CompiledIssue(
                    severity="error",
                    code="EMPTY_TIMELINE",
                    beat=0,
                    message="เพลงยังไม่มีคลิปบนไทม์ไลน์หลัก",
                )
            ]
        )
        return CompiledTimeline(
            total_beats=0,
            total_ms=0,
            pre_roll_ms=pre_roll_ms,
            cues=[],
            frames=[],
            issues=issues,
            truncated_issues_count=truncated,
            has_errors=has_errors,
        )

    total_beats = sum(c.duration_beats for c in doc.main_clips)
    total_ms = beat_to_ms(total_beats, bpm)

    # Overlap pre-check (ADR-019): ถ้าพบ overlap คืน preview ว่าง + issues ทันที
    overlap_errors = _collect_overlap_errors(doc)
    if overlap_errors:
        issues, truncated, has_errors = _finalize_issues(overlap_errors)
        return CompiledTimeline(
            total_beats=total_beats,
            total_ms=total_ms,
            pre_roll_ms=pre_roll_ms,
            cues=[],
            frames=[],
            issues=issues,
            truncated_issues_count=truncated,
            has_errors=has_errors,
        )

    issues_all: list[CompiledIssue] = []

    # Bar alignment warning (non-blocking, TIMELINE-SPEC §5.5)
    bpb = beats_per_bar(meter)
    if total_beats % bpb != 0:
        issues_all.append(
            CompiledIssue(
                severity="warning",
                code="BAR_ALIGNMENT_WARNING",
                beat=total_beats,
                message=f"ความยาวรวม {total_beats} บีต ไม่ลงตัวกับห้อง {meter} ({bpb} บีต/ห้อง)",
            )
        )

    rows_count = int(layout["rows"])
    cols_count = int(layout["cols"])
    active_seats = [
        k
        for r in range(rows_count)
        for c in range(cols_count)
        if (k := f"{r},{c}") in valid_seats
    ]
    seat_rank = {s: idx for idx, s in enumerate(active_seats)}
    work_ops = 0

    kit_item_states: dict[str, dict[str, str]] = {
        name: item.states for name, item in equipment.items.items()
    }
    seat_holdings: dict[str, set[tuple[str, str]]] = {
        seat: {(h.item, h.hand) for h in hs} for seat, hs in equipment.seats.items()
    }

    # 1. Pre-resolve overlays with Budget Component (1) BEFORE resolving/expanding wave
    intervals: list[_OverlayInterval] = []
    for track in sorted(doc.overlay_tracks, key=lambda t: (t.order_index, t.id)):
        if track.muted:
            if track.clips:
                issues_all.append(
                    CompiledIssue(
                        severity="warning",
                        code="TRACK_MUTED",
                        track_ids=[track.id],
                        message=f"แทร็ก '{track.name}' ถูกปิดเสียงและไม่ร่วมในผลคอมไพล์",
                    )
                )
            continue

        for clip in sorted(track.clips, key=lambda c: (c.start_beat, c.id)):
            clip_end = clip.start_beat + clip.duration_beats
            if clip.start_beat >= total_beats:
                issues_all.append(
                    CompiledIssue(
                        severity="error",
                        code="CLIP_OUT_OF_RANGE",
                        beat=clip.start_beat,
                        track_ids=[track.id],
                        message=f"คลิป '{clip.id}' อยู่นอกความยาวเพลง ({total_beats} บีต)",
                    )
                )
                continue
            if clip_end > total_beats:
                issues_all.append(
                    CompiledIssue(
                        severity="warning",
                        code="CLIP_TRUNCATED",
                        beat=total_beats,
                        track_ids=[track.id],
                        message=f"คลิป '{clip.id}' ยื่นเกินความยาวเพลงและถูกตัดที่บีต {total_beats}",
                    )
                )

            # Budget Component (1): candidate seats before filtering / wave expansion
            if clip.target.type == "global":
                candidate_count = rows_count * cols_count
            elif clip.target.type == "zone":
                candidate_count = len(zones_map.get(int(clip.target.zone_id or 0), []))
            else:
                candidate_count = len(clip.target.seats)
            work_ops += candidate_count
            if work_ops > MAX_WORK_OPS:
                raise invalid(
                    "ERR-STAND-TIMELINE-LIMIT-EXCEEDED",
                    f"ปริมาณงานคอมไพล์เกินเพดาน {MAX_WORK_OPS} seat operations",
                )

            if clip.target.type == "global":
                resolved_seats = active_seats
            elif clip.target.type == "zone":
                raw_zone_seats = _normalize_zone_seats(zones_map.get(int(clip.target.zone_id or 0), []))
                resolved_seats = sorted(set(raw_zone_seats) & valid_seats, key=seat_rank.__getitem__)
            else:
                resolved_seats = sorted(set(clip.target.seats) & valid_seats, key=seat_rank.__getitem__)

            if not resolved_seats:
                issues_all.append(
                    CompiledIssue(
                        severity="warning",
                        code="EMPTY_TARGET",
                        beat=clip.start_beat,
                        track_ids=[track.id],
                        message=f"คลิป '{clip.id}' ไม่มีที่นั่งเป้าหมายที่ใช้งานได้",
                    )
                )
                continue

            groups = _expand_wave_groups(clip, resolved_seats, layout)
            if clip.wave is not None and clip.duration_beats <= (len(groups) - 1) * clip.wave.step_beats:
                issues_all.append(
                    CompiledIssue(
                        severity="warning",
                        code="WAVE_TOO_SHORT",
                        beat=clip.start_beat,
                        track_ids=[track.id],
                        message=f"คลิปเวฟ '{clip.id}' สั้นเกินไปสำหรับ {len(groups)} กลุ่ม",
                    )
                )

            for sub_start, raw_end, group_seats in groups:
                clamped_start = max(0, min(sub_start, total_beats))
                clamped_end = max(0, min(raw_end, total_beats))
                # ADR-019: discard empty/inverted intervals BEFORE cut collection or evaluation
                if clamped_start >= clamped_end:
                    continue
                intervals.append(
                    _OverlayInterval(
                        track_order=track.order_index,
                        track_id=track.id,
                        clip_id=clip.id,
                        start_beat=clamped_start,
                        end_beat=clamped_end,
                        seats=tuple(sorted(group_seats, key=seat_rank.__getitem__)),
                        move=clip.move,
                        is_continuation=clip.is_continuation,
                    )
                )

    # 2. Pre-process LyricTimelineBlocks (truncate/out-of-range)
    surviving_lyrics: list[tuple[int, int, object]] = []
    for block in sorted(doc.lyric_blocks, key=lambda b: (b.start_beat, b.id)):
        block_end = block.start_beat + block.duration_beats
        if block.start_beat >= total_beats:
            issues_all.append(
                CompiledIssue(
                    severity="error",
                    code="CLIP_OUT_OF_RANGE",
                    beat=block.start_beat,
                    message=f"บล็อกคำร้อง '{block.id}' อยู่นอกความยาวเพลง ({total_beats} บีต)",
                )
            )
            continue
        if block_end > total_beats:
            issues_all.append(
                CompiledIssue(
                    severity="warning",
                    code="CLIP_TRUNCATED",
                    beat=total_beats,
                    message=f"บล็อกคำร้อง '{block.id}' ยื่นเกินความยาวเพลงและถูกตัดที่บีต {total_beats}",
                )
            )
        clamped_end = min(block_end, total_beats)
        if block.start_beat < clamped_end:
            surviving_lyrics.append((block.start_beat, clamped_end, block))

    # 3. Collect exact cut points & auto-chunk (> 128 beats)
    cut_points: set[int] = {0, total_beats}
    base_spans: list[tuple[int, int, BaseStateClip]] = []
    cursor = 0
    for clip in doc.main_clips:
        start = cursor
        end = cursor + clip.duration_beats
        base_spans.append((start, end, clip))
        cut_points.add(start)
        cut_points.add(end)
        cursor = end

    for iv in intervals:
        cut_points.add(iv.start_beat)
        cut_points.add(iv.end_beat)
    for lb_start, lb_end, _ in surviving_lyrics:
        cut_points.add(lb_start)
        cut_points.add(lb_end)

    sorted_cuts = sorted(cut_points)
    slices: list[tuple[int, int]] = []
    for i in range(len(sorted_cuts) - 1):
        seg_start = sorted_cuts[i]
        seg_end = sorted_cuts[i + 1]
        pos = seg_start
        while pos < seg_end:
            nxt = min(seg_end, pos + MAX_FRAME_BEATS)
            slices.append((pos, nxt))
            pos = nxt

    if len(slices) > MAX_COMPILED_SLICES:
        raise invalid(
            "ERR-STAND-TIMELINE-LIMIT-EXCEEDED",
            f"จำนวนช่วงหลังคอมไพล์ ({len(slices)}) เกินเพดาน {MAX_COMPILED_SLICES} ช่วง",
        )

    # 4. Budget Components (2) & (3) BEFORE materializing frames/cues
    work_ops += len(active_seats) * len(slices)
    if work_ops > MAX_WORK_OPS:
        raise invalid(
            "ERR-STAND-TIMELINE-LIMIT-EXCEEDED",
            f"ปริมาณงานคอมไพล์เกินเพดาน {MAX_WORK_OPS} seat operations",
        )

    slice_starts = [s[0] for s in slices]
    for iv in intervals:
        lo = bisect_left(slice_starts, iv.start_beat)
        hi = bisect_left(slice_starts, iv.end_beat)
        work_ops += len(iv.seats) * max(0, hi - lo)
        if work_ops > MAX_WORK_OPS:
            raise invalid(
                "ERR-STAND-TIMELINE-LIMIT-EXCEEDED",
                f"ปริมาณงานคอมไพล์เกินเพดาน {MAX_WORK_OPS} seat operations",
            )

    # 5. Two-register reducer evaluation per slice (3-slot lists indexed by seat_idx: 0=ซ้าย, 1=ขวา, 2=สองมือ)
    seat_count = len(active_seats)
    base_held: list[list[Move | None]] = [[None, None, None] for _ in range(seat_count)]
    effective_held: list[list[Move | None]] = [[None, None, None] for _ in range(seat_count)]
    current_color_arr: list[str] = [""] * seat_count
    last_frame_colors: dict[str, str] = {}
    prev_overlay_indices: list[int] = []
    seat_holdings_by_idx: list[set[tuple[str, str]] | None] = [
        seat_holdings.get(s) for s in active_seats
    ]

    # Pre-sort base_clip.targets once per clip in deterministic (row, col) order
    sorted_targets_by_clip: list[tuple[list[tuple[int, str, str]], dict[str, str]]] = []
    for _, _, clip in base_spans:
        if not clip.targets:
            sorted_targets_by_clip.append(([], {}))
        else:
            ordered_s = sorted(clip.targets, key=seat_rank.__getitem__)
            t_map = {s: clip.targets[s] for s in ordered_s}
            t_list = [(seat_rank[s], s, t_map[s]) for s in ordered_s]
            sorted_targets_by_clip.append((t_list, t_map))

    # Index intervals descending by precedence (order_index, id) for fast winner resolution
    intervals_by_precedence = sorted(
        intervals,
        key=lambda iv: (iv.track_order, iv.track_id, iv.clip_id),
        reverse=True,
    )
    interval_seat_pairs: list[list[tuple[int, str]]] = [
        [(seat_rank[s], s) for s in iv.seats] for iv in intervals_by_precedence
    ]

    cues_out: list[CompiledCue] = []
    frames_out: list[dict[str, str]] = []

    base_idx = 0
    lyric_idx = 0
    last_target_base_idx = -1
    last_target_clean = False
    last_target_had_overlay = False
    get_rank = seat_rank.__getitem__
    resolve_item_states = kit_item_states.get

    for slice_idx, (s_start, s_end) in enumerate(slices):
        while base_idx + 1 < len(base_spans) and base_spans[base_idx][1] <= s_start:
            base_idx += 1
        b_start, _b_end, base_clip = base_spans[base_idx]
        is_base_start = s_start == b_start

        while lyric_idx < len(surviving_lyrics) and surviving_lyrics[lyric_idx][1] <= s_start:
            lyric_idx += 1
        active_lyric = None
        if lyric_idx < len(surviving_lyrics):
            lb_s, lb_e, lb_obj = surviving_lyrics[lyric_idx]
            if lb_s <= s_start < lb_e:
                active_lyric = lb_obj

        if is_base_start and not base_clip.movement_confirmed:
            issues_all.append(
                CompiledIssue(
                    severity="error",
                    code="MOVEMENT_UNCONFIRMED",
                    slice_index=slice_idx,
                    beat=s_start,
                    message=f"คลิปหลัก '{base_clip.id}' ยังไม่ได้ตรวจท่าจากต้นฉบับ",
                )
            )

        # Build per-seat winning overlays & hand conflicts
        # winners[s_idx] -> list[tuple[Move, bool] | None] (len 3: 0=ซ้าย, 1=ขวา, 2=สองมือ)
        winners_by_seat: dict[int, list[tuple[Move, bool] | None]] = {}
        winner_track_by_seat_hand: dict[tuple[int, int], str] = {}
        overlay_covered_set: set[int] = set()

        for iv_idx, iv in enumerate(intervals_by_precedence):
            if not (iv.start_beat <= s_start < iv.end_beat):
                continue
            is_iv_edge = (s_start == iv.start_beat) and (not iv.is_continuation)
            iv_move = iv.move
            iv_item = iv_move.item
            iv_states = resolve_item_states(iv_item) if iv_item else None
            iv_state_ok = (not iv_item) or (iv_states is not None and iv_move.state in iv_states)
            iv_resolved_move: Move | None = None
            if iv_state_ok:
                if not iv_item:
                    iv_resolved_move = iv_move
                else:
                    assert iv_states is not None
                    app = iv_states[iv_move.state]
                    iv_resolved_move = (
                        iv_move if app == iv_move.appearance else iv_move.model_copy(update={"appearance": app})
                    )
            iv_hand = iv_move.hand
            iv_hand_idx = 0 if iv_hand == "ซ้าย" else (1 if iv_hand == "ขวา" else 2)
            iv_pair_key = (iv_item, iv_hand)

            for s_idx, seat in interval_seat_pairs[iv_idx]:
                if iv_resolved_move is None:
                    resolved_ov = None
                elif not iv_item:
                    resolved_ov = iv_resolved_move
                else:
                    holdings = seat_holdings_by_idx[s_idx]
                    resolved_ov = (
                        iv_resolved_move if (holdings is not None and iv_pair_key in holdings) else None
                    )
                if resolved_ov is None:
                    if s_start == iv.start_beat:
                        issues_all.append(
                            CompiledIssue(
                                severity="error",
                                code="EQUIPMENT_MISMATCH",
                                slice_index=slice_idx,
                                beat=s_start,
                                seat=seat,
                                track_ids=[iv.track_id],
                                message=f"ที่นั่ง {seat} ไม่มีอุปกรณ์ {iv_move.item} ({iv_move.state}) ในมือ{iv_move.hand}",
                            )
                        )
                    continue

                seat_winners = winners_by_seat.get(s_idx)
                if seat_winners is None:
                    seat_winners = [None, None, None]
                    winners_by_seat[s_idx] = seat_winners

                conflict_tracks: list[str] = []
                if iv_hand_idx == 2:
                    for eh in (0, 1, 2):
                        if seat_winners[eh] is not None:
                            conflict_tracks.append(winner_track_by_seat_hand[(s_idx, eh)])
                else:
                    if seat_winners[iv_hand_idx] is not None:
                        conflict_tracks.append(winner_track_by_seat_hand[(s_idx, iv_hand_idx)])
                    if seat_winners[2] is not None:
                        conflict_tracks.append(winner_track_by_seat_hand[(s_idx, 2)])

                if conflict_tracks:
                    for wt in sorted(set(conflict_tracks)):
                        pair = sorted([wt, iv.track_id])
                        issues_all.append(
                            CompiledIssue(
                                severity="error",
                                code="HAND_CONFLICT",
                                slice_index=slice_idx,
                                beat=s_start,
                                seat=seat,
                                track_ids=pair,
                                message=f"ที่นั่ง {seat} มือ{iv_hand} ชนกันระหว่างแทร็ก {pair[0]} และ {pair[1]}",
                            )
                        )
                    continue

                seat_winners[iv_hand_idx] = (resolved_ov, is_iv_edge)
                winner_track_by_seat_hand[(s_idx, iv_hand_idx)] = iv.track_id
                overlay_covered_set.add(s_idx)

        # Evaluate only touched seats in deterministic (row, col) index order
        emitted_moves_slice: dict[str, list[Move]] = {}
        base_moves = base_clip.moves if is_base_start else None
        if base_moves or winners_by_seat or prev_overlay_indices:
            if base_moves is not None and len(base_moves) == seat_count:
                dirty_indices: range | list[int] = range(seat_count)
            else:
                dirty_idx_set: set[int] = set(prev_overlay_indices)
                if base_moves:
                    for s in base_moves:
                        dirty_idx_set.add(get_rank(s))
                if winners_by_seat:
                    dirty_idx_set.update(winners_by_seat.keys())
                dirty_indices = sorted(dirty_idx_set)
        else:
            dirty_indices = ()

        color_changed = False

        for s_idx in dirty_indices:
            seat = active_seats[s_idx]
            seat_base = base_held[s_idx]
            prev = effective_held[s_idx]

            # Step A: Update base_held at BaseStateClip start
            base_edge_0: Move | None = None
            base_edge_1: Move | None = None
            base_edge_2: Move | None = None
            raw_moves = base_moves.get(seat) if base_moves else None
            if raw_moves is not None:
                if len(raw_moves) == 1:
                    raw_m = raw_moves[0]
                    if not raw_m.item:
                        resolved_b: Move | None = raw_m
                    else:
                        st_map = resolve_item_states(raw_m.item)
                        holdings = seat_holdings_by_idx[s_idx]
                        if (
                            st_map is None
                            or raw_m.state not in st_map
                            or holdings is None
                            or (raw_m.item, raw_m.hand) not in holdings
                        ):
                            resolved_b = None
                        else:
                            app = st_map[raw_m.state]
                            resolved_b = (
                                raw_m
                                if app == raw_m.appearance
                                else raw_m.model_copy(update={"appearance": app})
                            )
                    if resolved_b is None:
                        issues_all.append(
                            CompiledIssue(
                                severity="error",
                                code="EQUIPMENT_MISMATCH",
                                slice_index=slice_idx,
                                beat=s_start,
                                seat=seat,
                                message=f"ที่นั่ง {seat} ไม่มีอุปกรณ์ {raw_m.item} ({raw_m.state}) ในมือ{raw_m.hand}",
                            )
                        )
                    else:
                        _apply_move_slots(seat_base, resolved_b)
                        rh = resolved_b.hand
                        if rh == "ซ้าย":
                            base_edge_0 = resolved_b
                        elif rh == "ขวา":
                            base_edge_1 = resolved_b
                        else:
                            base_edge_2 = resolved_b
                else:
                    hands_in_base = [m.hand for m in raw_moves]
                    if len(set(hands_in_base)) != len(hands_in_base) or ("สองมือ" in hands_in_base):
                        issues_all.append(
                            CompiledIssue(
                                severity="error",
                                code="HAND_DUPLICATE",
                                slice_index=slice_idx,
                                beat=s_start,
                                seat=seat,
                                message=f"ที่นั่ง {seat} มีคำสั่งมือซ้ำหรือใช้สองมือร่วมกับมือเดี่ยว",
                            )
                        )
                    else:
                        holdings = seat_holdings_by_idx[s_idx]
                        for raw_m in raw_moves:
                            if not raw_m.item:
                                resolved_b = raw_m
                            else:
                                st_map = resolve_item_states(raw_m.item)
                                if (
                                    st_map is None
                                    or raw_m.state not in st_map
                                    or holdings is None
                                    or (raw_m.item, raw_m.hand) not in holdings
                                ):
                                    resolved_b = None
                                else:
                                    app = st_map[raw_m.state]
                                    resolved_b = (
                                        raw_m
                                        if app == raw_m.appearance
                                        else raw_m.model_copy(update={"appearance": app})
                                    )
                            if resolved_b is None:
                                issues_all.append(
                                    CompiledIssue(
                                        severity="error",
                                        code="EQUIPMENT_MISMATCH",
                                        slice_index=slice_idx,
                                        beat=s_start,
                                        seat=seat,
                                        message=f"ที่นั่ง {seat} ไม่มีอุปกรณ์ {raw_m.item} ({raw_m.state}) ในมือ{raw_m.hand}",
                                    )
                                )
                                continue
                            _apply_move_slots(seat_base, resolved_b)
                            rh = resolved_b.hand
                            if rh == "ซ้าย":
                                base_edge_0 = resolved_b
                            elif rh == "ขวา":
                                base_edge_1 = resolved_b
                            else:
                                base_edge_2 = resolved_b

            # Step B: Compute desired slots + overlay source flags + visible authored edges
            d0 = seat_base[0]
            d1 = seat_base[1]
            d2 = seat_base[2]
            src0_ov = False
            src1_ov = False
            src2_ov = False
            ve0 = base_edge_0
            ve1 = base_edge_1
            ve2 = base_edge_2

            seat_ov = winners_by_seat.get(s_idx)
            if seat_ov is not None:
                ov0 = seat_ov[0]
                ov1 = seat_ov[1]
                ov2 = seat_ov[2]
                ov_has_two = ov2 is not None
                if ov_has_two or ov0 is not None:
                    ve0 = None
                if ov_has_two or ov1 is not None:
                    ve1 = None
                ve2 = None

                if ov0 is not None:
                    ov_m, is_ov_e = ov0
                    d2 = None
                    src2_ov = False
                    if _is_empty_slot(ov_m):
                        d0 = None
                        src0_ov = False
                    else:
                        d0 = ov_m
                        src0_ov = True
                    if is_ov_e:
                        ve0 = ov_m
                if ov1 is not None:
                    ov_m, is_ov_e = ov1
                    d2 = None
                    src2_ov = False
                    if _is_empty_slot(ov_m):
                        d1 = None
                        src1_ov = False
                    else:
                        d1 = ov_m
                        src1_ov = True
                    if is_ov_e:
                        ve1 = ov_m
                if ov2 is not None:
                    ov_m, is_ov_e = ov2
                    d0 = None
                    d1 = None
                    src0_ov = False
                    src1_ov = False
                    if _is_empty_slot(ov_m):
                        d2 = None
                        src2_ov = False
                    else:
                        d2 = ov_m
                        src2_ov = True
                    if is_ov_e:
                        ve2 = ov_m

            # Step C: Compute minimal emitted_moves replaying prev -> desired
            seat_emitted: list[Move] = []
            p0, p1, p2 = prev[0], prev[1], prev[2]

            if d2 is not None:
                state_changed = (
                    p0 is not None
                    or p1 is not None
                    or p2 is None
                    or p2.item != d2.item
                    or p2.state != d2.state
                    or p2.appearance != d2.appearance
                    or p2.visible != d2.visible
                )
                if ve2 is not None and (state_changed or _should_keep_authored_slots(prev, ve2)):
                    seat_emitted.append(ve2)
                elif state_changed:
                    seat_emitted.append(_synthetic_restore(d2, from_overlay=src2_ov))
            elif d0 is None and d1 is None:
                if ve2 is not None and _should_keep_authored_slots(prev, ve2):
                    seat_emitted.append(ve2)
                elif p2 is not None:
                    sl = ve0 is not None and _should_keep_authored_slots(prev, ve0)
                    sr = ve1 is not None and _should_keep_authored_slots(prev, ve1)
                    if sl:
                        assert ve0 is not None
                        seat_emitted.append(ve0)
                    if sr:
                        assert ve1 is not None
                        seat_emitted.append(ve1)
                    if not sl and not sr:
                        seat_emitted.append(_SYNTH_HIDE_TWO)
                else:
                    if ve0 is not None and _should_keep_authored_slots(prev, ve0):
                        seat_emitted.append(ve0)
                    elif p0 is not None:
                        seat_emitted.append(_SYNTH_HIDE_LEFT)
                    if ve1 is not None and _should_keep_authored_slots(prev, ve1):
                        seat_emitted.append(ve1)
                    elif p1 is not None:
                        seat_emitted.append(_SYNTH_HIDE_RIGHT)
            else:
                had_two = p2 is not None
                # Left (0)
                if d0 is not None:
                    sc0 = (
                        had_two
                        or p0 is None
                        or p0.item != d0.item
                        or p0.state != d0.state
                        or p0.appearance != d0.appearance
                        or p0.visible != d0.visible
                    )
                    if ve0 is not None and (sc0 or _should_keep_authored_slots(prev, ve0)):
                        seat_emitted.append(ve0)
                    elif sc0:
                        seat_emitted.append(_synthetic_restore(d0, from_overlay=src0_ov))
                elif ve0 is not None and _should_keep_authored_slots(prev, ve0):
                    seat_emitted.append(ve0)
                elif p0 is not None:
                    seat_emitted.append(_SYNTH_HIDE_LEFT)
                # Right (1)
                if d1 is not None:
                    sc1 = (
                        had_two
                        or p1 is None
                        or p1.item != d1.item
                        or p1.state != d1.state
                        or p1.appearance != d1.appearance
                        or p1.visible != d1.visible
                    )
                    if ve1 is not None and (sc1 or _should_keep_authored_slots(prev, ve1)):
                        seat_emitted.append(ve1)
                    elif sc1:
                        seat_emitted.append(_synthetic_restore(d1, from_overlay=src1_ov))
                elif ve1 is not None and _should_keep_authored_slots(prev, ve1):
                    seat_emitted.append(ve1)
                elif p1 is not None:
                    seat_emitted.append(_SYNTH_HIDE_RIGHT)

            # Step D: Replay seat_emitted onto effective_held[s_idx]
            if seat_emitted:
                for em in seat_emitted:
                    _apply_move_slots(prev, em)
                emitted_moves_slice[seat] = seat_emitted
                color = _seat_color_slots(prev)
                if current_color_arr[s_idx] != color:
                    current_color_arr[s_idx] = color
                    color_changed = True

        prev_overlay_indices = list(overlay_covered_set)
        if color_changed:
            last_frame_colors = {
                active_seats[i]: c
                for i, c in enumerate(current_color_arr)
                if c
            }
        frame_colors = last_frame_colors

        # Step E: Check BaseStateClip.targets ONLY on seats NOT covered by active overlay
        clip_target_list, clip_target_map = sorted_targets_by_clip[base_idx]
        has_overlay = bool(overlay_covered_set)
        if clip_target_list:
            if (
                base_idx == last_target_base_idx
                and not color_changed
                and not has_overlay
                and not last_target_had_overlay
                and last_target_clean
            ):
                pass
            else:
                issues_before = len(issues_all)
                if has_overlay:
                    for s_idx, seat, target_color in clip_target_list:
                        if s_idx in overlay_covered_set:
                            continue
                        if target_color != (current_color_arr[s_idx] or None):
                            issues_all.append(
                                CompiledIssue(
                                    severity="error",
                                    code="TARGET_MISMATCH",
                                    slice_index=slice_idx,
                                    beat=s_start,
                                    seat=seat,
                                    message=f"คิวที่ {slice_idx + 1} ที่นั่ง {seat} ต้องการสี {target_color}",
                                )
                            )
                else:
                    for s_idx, seat, target_color in clip_target_list:
                        if target_color != (current_color_arr[s_idx] or None):
                            issues_all.append(
                                CompiledIssue(
                                    severity="error",
                                    code="TARGET_MISMATCH",
                                    slice_index=slice_idx,
                                    beat=s_start,
                                    seat=seat,
                                    message=f"คิวที่ {slice_idx + 1} ที่นั่ง {seat} ต้องการสี {target_color}",
                                )
                            )
                last_target_base_idx = base_idx
                last_target_clean = len(issues_all) == issues_before
                last_target_had_overlay = has_overlay
        else:
            last_target_base_idx = base_idx
            last_target_clean = True
            last_target_had_overlay = has_overlay

        # Lyric/signal resolution (TIMELINE-SPEC §5.3)
        if active_lyric is not None:
            sig = active_lyric.text or base_clip.signal
            sig_kind = active_lyric.kind
            sig_line = active_lyric.line_no
            sig_highlight = active_lyric.highlight
        else:
            sig = base_clip.signal
            sig_kind = base_clip.kind
            sig_line = base_clip.line
            sig_highlight = base_clip.highlight

        start_ms = beat_to_ms(s_start, bpm)
        end_ms = beat_to_ms(s_end, bpm)

        cues_out.append(
            CompiledCue.model_construct(
                start_beat=s_start,
                duration_beats=s_end - s_start,
                start_ms=start_ms,
                duration_ms=end_ms - start_ms,
                signal=sig,
                kind=sig_kind,
                line=sig_line,
                highlight=sig_highlight,
                movement_confirmed=base_clip.movement_confirmed,
                moves=emitted_moves_slice,
                targets=clip_target_map,
            )
        )
        frames_out.append(frame_colors)

    issues, truncated, has_errors = _finalize_issues(issues_all)
    return CompiledTimeline.model_construct(
        total_beats=total_beats,
        total_ms=total_ms,
        pre_roll_ms=pre_roll_ms,
        cues=cues_out,
        frames=frames_out,
        issues=issues,
        truncated_issues_count=truncated,
        has_errors=has_errors,
    )


def project_compiled_to_sheet(
    title: str,
    bpm: int,
    meter: str,
    lyrics: list[str],
    compiled: CompiledTimeline,
) -> Sheet:
    """แปลง CompiledTimeline เป็น 030-compatible Sheet (duration_beats -> beats)."""
    return Sheet(
        title=title,
        bpm=bpm,
        meter=meter,
        lyrics=list(lyrics),
        cues=[
            Cue(
                signal=c.signal,
                kind=c.kind,
                beats=c.duration_beats,
                line=c.line,
                highlight=c.highlight,
                movement_confirmed=c.movement_confirmed,
                moves=c.moves,
                targets=c.targets,
            )
            for c in compiled.cues
        ],
    )
