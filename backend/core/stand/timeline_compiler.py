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


def _synthetic_hide(hand: Hand) -> Move:
    return Move(
        action="เก็บท่า",
        hand=hand,
        item="",
        state="",
        appearance="",
        visible=False,
        retrigger=False,
    )


def _synthetic_restore(move: Move, *, from_overlay: bool) -> Move:
    return Move(
        action="กลับท่าเสริม" if from_overlay else "กลับท่าหลัก",
        hand=move.hand,
        item=move.item,
        state=move.state,
        appearance=move.appearance,
        visible=move.visible,
        retrigger=False,
    )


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
        bad_seats = (clip.moves.keys() | clip.targets.keys()) - valid_seats
        if bad_seats:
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
    seats: frozenset[str]
    move: Move
    is_continuation: bool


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

    active_seats = sorted(valid_seats, key=_seat_sort_key)
    rows_count = int(layout["rows"])
    cols_count = int(layout["cols"])
    work_ops = 0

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
                resolved_seats = sorted(set(raw_zone_seats) & valid_seats, key=_seat_sort_key)
            else:
                resolved_seats = sorted(set(clip.target.seats) & valid_seats, key=_seat_sort_key)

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
                        seats=frozenset(group_seats),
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

    # 5. Two-register reducer evaluation per slice
    base_held: dict[str, dict[Hand, Move]] = {s: {} for s in active_seats}
    effective_held: dict[str, dict[Hand, Move]] = {s: {} for s in active_seats}

    # Index intervals descending by precedence (order_index, id) for fast winner resolution
    intervals_by_precedence = sorted(
        intervals,
        key=lambda iv: (iv.track_order, iv.track_id, iv.clip_id),
        reverse=True,
    )

    cues_out: list[CompiledCue] = []
    frames_out: list[dict[str, str]] = []

    base_idx = 0
    lyric_idx = 0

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

        # Active intervals covering this slice, already sorted highest precedence first
        active_ivs = [iv for iv in intervals_by_precedence if iv.start_beat <= s_start < iv.end_beat]

        # Build per-seat winning overlays & hand conflicts
        # winners[seat] -> dict[Hand, tuple[Move, bool]]  (resolved_move, is_authored_edge_at_slice)
        winners_by_seat: dict[str, dict[Hand, tuple[Move, bool]]] = {}
        winner_track_by_seat_hand: dict[tuple[str, Hand], str] = {}
        overlay_covered_seats: set[str] = set()

        for iv in active_ivs:
            is_iv_edge = (s_start == iv.start_beat) and (not iv.is_continuation)
            for seat in sorted(iv.seats, key=_seat_sort_key):
                resolved_ov = _resolve_validated_move(iv.move, seat, equipment)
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
                                message=f"ที่นั่ง {seat} ไม่มีอุปกรณ์ {iv.move.item} ({iv.move.state}) ในมือ{iv.move.hand}",
                            )
                        )
                    continue

                seat_winners = winners_by_seat.setdefault(seat, {})
                hand = resolved_ov.hand
                conflict_tracks: list[str] = []
                if hand == "สองมือ":
                    for existing_h in _HAND_ORDER:
                        if existing_h in seat_winners:
                            conflict_tracks.append(winner_track_by_seat_hand[(seat, existing_h)])
                else:
                    if hand in seat_winners:
                        conflict_tracks.append(winner_track_by_seat_hand[(seat, hand)])
                    if "สองมือ" in seat_winners:
                        conflict_tracks.append(winner_track_by_seat_hand[(seat, "สองมือ")])

                if conflict_tracks:
                    # Drop entire losing move & report conflict against winner(s)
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
                                message=f"ที่นั่ง {seat} มือ{hand} ชนกันระหว่างแทร็ก {pair[0]} และ {pair[1]}",
                            )
                        )
                    continue

                seat_winners[hand] = (resolved_ov, is_iv_edge)
                winner_track_by_seat_hand[(seat, hand)] = iv.track_id
                overlay_covered_seats.add(seat)

        # Evaluate each active seat deterministically in (row, col) order
        emitted_moves_slice: dict[str, list[Move]] = {}
        frame_colors: dict[str, str] = {}

        for seat in active_seats:
            # Step A: Update base_held at BaseStateClip start (even if occluded by overlay)
            base_authored_edges: dict[Hand, Move] = {}
            if is_base_start and seat in base_clip.moves:
                raw_moves = base_clip.moves[seat]
                hands_in_base = [m.hand for m in raw_moves]
                if len(set(hands_in_base)) != len(hands_in_base) or (
                    len(raw_moves) > 1 and "สองมือ" in hands_in_base
                ):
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
                    for raw_m in raw_moves:
                        resolved_b = _resolve_validated_move(raw_m, seat, equipment)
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
                        _apply_move(base_held[seat], resolved_b)
                        base_authored_edges[resolved_b.hand] = resolved_b

            # Step B: Compute desired_held + source ('base' | 'overlay') + authored edges visible at this slice
            desired: dict[Hand, Move] = dict(base_held[seat])
            desired_source: dict[Hand, str] = {h: "base" for h in desired}
            visible_edges: dict[Hand, Move] = {}

            seat_ov = winners_by_seat.get(seat, {})
            if not seat_ov:
                visible_edges = dict(base_authored_edges)
            else:
                # Apply winning overlays on top of base_held
                # First keep base authored edges that are NOT occluded by any winning overlay
                ov_has_two = "สองมือ" in seat_ov
                for bh, bm in base_authored_edges.items():
                    if ov_has_two or bh in seat_ov or (bh == "สองมือ" and seat_ov):
                        continue
                    visible_edges[bh] = bm

                for h in _HAND_ORDER:
                    if h not in seat_ov:
                        continue
                    ov_move, is_ov_edge = seat_ov[h]
                    if h == "สองมือ":
                        desired.clear()
                        desired_source.clear()
                    else:
                        desired.pop("สองมือ", None)
                        desired_source.pop("สองมือ", None)
                    if _is_empty_slot(ov_move):
                        desired.pop(h, None)
                        desired_source.pop(h, None)
                    else:
                        desired[h] = ov_move
                        desired_source[h] = "overlay"
                    if is_ov_edge:
                        visible_edges[h] = ov_move

            # Step C: Compute minimal emitted_moves that replay effective_held -> desired
            prev = effective_held[seat]
            seat_emitted: list[Move] = []

            def _should_keep_authored(edge: Move) -> bool:
                # Action-only (item == ""), retrigger=True, or changed state/action MUST emit
                if edge.item == "" or edge.retrigger:
                    return True
                prev_m = prev.get(edge.hand)
                if prev_m is None:
                    return True
                if not _same_held_state(prev_m, edge):
                    return True
                return prev_m.action != edge.action

            if "สองมือ" in desired:
                target_two = desired["สองมือ"]
                edge_two = visible_edges.get("สองมือ")
                prev_two = prev.get("สองมือ")
                state_changed = (
                    set(prev.keys()) != {"สองมือ"}
                    or prev_two is None
                    or not _same_held_state(prev_two, target_two)
                )
                if edge_two is not None and (state_changed or _should_keep_authored(edge_two)):
                    seat_emitted.append(edge_two)
                elif state_changed:
                    seat_emitted.append(
                        _synthetic_restore(
                            target_two,
                            from_overlay=(desired_source.get("สองมือ") == "overlay"),
                        )
                    )
            elif not desired:
                # Desired is completely empty; check for authored hide/action-only edges or clear prev
                if "สองมือ" in visible_edges and _should_keep_authored(visible_edges["สองมือ"]):
                    seat_emitted.append(visible_edges["สองมือ"])
                elif "สองมือ" in prev:
                    # Single synthetic two-hand hide clears two-hand held state
                    single_edges = [
                        visible_edges[h]
                        for h in ("ซ้าย", "ขวา")
                        if h in visible_edges and _should_keep_authored(visible_edges[h])
                    ]
                    if single_edges:
                        seat_emitted.extend(single_edges)
                    else:
                        seat_emitted.append(_synthetic_hide("สองมือ"))
                else:
                    for h in ("ซ้าย", "ขวา"):
                        edge_h = visible_edges.get(h)
                        if edge_h is not None and _should_keep_authored(edge_h):
                            seat_emitted.append(edge_h)
                        elif h in prev:
                            seat_emitted.append(_synthetic_hide(h))
            else:
                # Desired has single hand(s) ("ซ้าย" and/or "ขวา")
                had_two = "สองมือ" in prev
                for h in ("ซ้าย", "ขวา"):
                    if h in desired:
                        target_m = desired[h]
                        edge_m = visible_edges.get(h)
                        prev_m = prev.get(h)
                        state_changed = had_two or prev_m is None or not _same_held_state(prev_m, target_m)
                        if edge_m is not None and (state_changed or _should_keep_authored(edge_m)):
                            seat_emitted.append(edge_m)
                        elif state_changed:
                            seat_emitted.append(
                                _synthetic_restore(
                                    target_m,
                                    from_overlay=(desired_source.get(h) == "overlay"),
                                )
                            )
                    else:
                        # Hand not in desired; hide only if previously held as single hand (two-hand is auto-cleared by emitting the other single hand)
                        edge_m = visible_edges.get(h)
                        if edge_m is not None and _should_keep_authored(edge_m):
                            seat_emitted.append(edge_m)
                        elif h in prev:
                            seat_emitted.append(_synthetic_hide(h))

            # Step D: Replay seat_emitted onto effective_held[seat]
            for em in seat_emitted:
                _apply_move(effective_held[seat], em)

            if seat_emitted:
                emitted_moves_slice[seat] = seat_emitted

            color = _seat_color(effective_held[seat])
            if color:
                frame_colors[seat] = color

        # Step E: Check BaseStateClip.targets ONLY on seats NOT covered by active overlay
        for seat in sorted(base_clip.targets.keys(), key=_seat_sort_key):
            if seat in overlay_covered_seats:
                continue
            target_color = base_clip.targets[seat]
            if target_color != frame_colors.get(seat):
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
            CompiledCue(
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
                targets={
                    s: base_clip.targets[s]
                    for s in sorted(base_clip.targets.keys(), key=_seat_sort_key)
                },
            )
        )
        frames_out.append(frame_colors)

    issues, truncated, has_errors = _finalize_issues(issues_all)
    return CompiledTimeline(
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
