"""Unit & Golden Fixture tests สำหรับ Authoritative Python Compiler (TIMELINE-SPEC §8, ADR-019)."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from pydantic import ValidationError

from core.stand.errors import StandError
from core.stand.timeline_compiler import (
    MAX_ISSUES_RETURNED,
    beat_to_ms,
    compile_timeline,
    hydrate_legacy_sheet_to_timeline,
    project_compiled_to_sheet,
)
from models.stand.rehearsal_schemas import Cue, Equipment, Move, Sheet
from models.stand.timeline_schemas import (
    BaseStateClip,
    OverlayClip,
    OverlayTrack,
    TargetSelector,
    TimelineSourceDoc,
    WaveSpec,
)

GOLDEN_PATH = Path(__file__).resolve().parent / "fixtures" / "stand_timeline_golden.json"
GOLDEN_DATA = json.loads(GOLDEN_PATH.read_text(encoding="utf-8"))
GOLDEN_CASES = GOLDEN_DATA["cases"]


def test_empty_target_requires_a_rendered_color():
    doc = TimelineSourceDoc(
        main_clips=[BaseStateClip(id="blank", duration_beats=4, signal="Hold", targets={"0,0": ""})]
    )
    compiled = compile_timeline(
        doc,
        bpm=120,
        meter="4/4",
        count_in_beats=0,
        lyrics=[],
        layout={"rows": 1, "cols": 1, "blocked_seats": []},
        zones_by_id={},
        kit=Equipment(),
    )

    assert compiled.frames == [{}]
    assert compiled.has_errors
    assert [(issue.code, issue.seat) for issue in compiled.issues] == [("TARGET_MISMATCH", "0,0")]


def _replay_frames_from_cues(cues: list[dict]) -> list[dict[str, str]]:
    """Replay emitted moves ด้วยกฎ rehearsal.py เพื่อยืนยันว่า emitted transitions คืนภาพสีตรง 100%."""
    hands: dict[str, dict[str, str]] = {}
    colors: dict[str, str] = {}
    out: list[dict[str, str]] = []
    for cue in cues:
        for seat, moves in cue["moves"].items():
            vis = hands.setdefault(seat, {})
            for m in moves:
                if m["hand"] == "สองมือ":
                    vis.clear()
                else:
                    vis.pop("สองมือ", None)
                vis[m["hand"]] = m["appearance"] if m["visible"] else ""
            c = " / ".join(
                dict.fromkeys(vis[h] for h in ("ขวา", "สองมือ", "ซ้าย") if vis.get(h))
            )
            if c:
                colors[seat] = c
            else:
                colors.pop(seat, None)
        out.append(dict(colors))
    return out


@pytest.mark.parametrize("case", GOLDEN_CASES, ids=lambda c: c["id"])
def test_golden_timeline_cases(case: dict):
    kit = Equipment.model_validate(case["kit"])
    zones = {int(k): v for k, v in case.get("zones_by_id", {}).items()}
    if case["kind"] == "hydrate_and_compile":
        sheet = Sheet.model_validate(case["sheet"])
        doc, blocker = hydrate_legacy_sheet_to_timeline(case["song_id"], sheet, kit=kit)
        assert blocker is None and doc is not None
        assert [c.id for c in doc.main_clips] == case["expected_hydrated_clip_ids"]
        # Pure read-time determinism: calling twice yields identical IDs and payload
        doc2, blocker2 = hydrate_legacy_sheet_to_timeline(case["song_id"], sheet, kit=kit)
        assert blocker2 is None and doc2 == doc
    else:
        doc = TimelineSourceDoc.model_validate(case["doc"])

    compiled = compile_timeline(
        doc,
        bpm=case["bpm"],
        meter=case["meter"],
        count_in_beats=case.get("count_in_beats", 0),
        lyrics=case.get("lyrics", []),
        layout=case["layout"],
        zones_by_id=zones,
        kit=kit,
    )
    actual = compiled.model_dump()
    assert actual == case["expected"]

    # Every compiled timeline with cues must replay cleanly to frames
    if actual["cues"]:
        assert _replay_frames_from_cues(actual["cues"]) == actual["frames"]


def test_beat_to_ms_integer_half_up():
    assert beat_to_ms(0, 192) == 0
    assert beat_to_ms(1, 192) == 313
    assert beat_to_ms(3, 180) == 1000
    assert (beat_to_ms(1, 180) - beat_to_ms(0, 180)) + (
        beat_to_ms(2, 180) - beat_to_ms(1, 180)
    ) + (beat_to_ms(3, 180) - beat_to_ms(2, 180)) == 1000


def test_pydantic_selector_and_wave_validation():
    with pytest.raises(ValidationError):
        TargetSelector(type="global", zone_id=1)
    with pytest.raises(ValidationError):
        TargetSelector(type="zone", zone_id=None)
    with pytest.raises(ValidationError):
        TargetSelector(type="seats", seats=[])
    with pytest.raises(ValidationError):
        TargetSelector(type="seats", seats=["0,0", "0,0"])
    with pytest.raises(ValidationError):
        WaveSpec(direction="left_to_right", hold_mode="fixed_beats", hold_beats=None)
    with pytest.raises(ValidationError):
        WaveSpec(direction="left_to_right", hold_mode="until_clip_end", hold_beats=4)


def test_invalid_continuation_rejected_422():
    layout = {"rows": 1, "cols": 2, "blocked_seats": []}
    doc = TimelineSourceDoc(
        main_clips=[BaseStateClip(id="b1", duration_beats=8, signal="หลัก")],
        overlay_tracks=[
            OverlayTrack(
                id="t1",
                name="เสริม",
                clips=[
                    OverlayClip(
                        id="o1",
                        start_beat=0,
                        duration_beats=2,
                        target=TargetSelector(type="seats", seats=["0,0"]),
                        move=Move(action="โบก", hand="ขวา"),
                        is_continuation=True,  # no predecessor
                    )
                ],
            )
        ],
    )
    with pytest.raises(StandError) as exc:
        compile_timeline(doc, bpm=120, meter="4/4", layout=layout)
    assert exc.value.status_code == 422


def test_track_overlap_returns_deterministic_empty_preview():
    layout = {"rows": 1, "cols": 2, "blocked_seats": []}
    doc = TimelineSourceDoc(
        main_clips=[BaseStateClip(id="b1", duration_beats=8, signal="หลัก")],
        overlay_tracks=[
            OverlayTrack(
                id="t1",
                name="ทับ",
                clips=[
                    OverlayClip(
                        id="o1",
                        start_beat=0,
                        duration_beats=4,
                        target=TargetSelector(type="seats", seats=["0,0"]),
                        move=Move(action="ยก", hand="ขวา"),
                    ),
                    OverlayClip(
                        id="o2",
                        start_beat=2,
                        duration_beats=4,
                        target=TargetSelector(type="seats", seats=["0,1"]),
                        move=Move(action="ยก", hand="ขวา"),
                    ),
                ],
            )
        ],
    )
    compiled = compile_timeline(doc, bpm=120, meter="4/4", layout=layout)
    assert compiled.cues == []
    assert compiled.frames == []
    assert compiled.has_errors is True
    assert [i.code for i in compiled.issues] == ["TRACK_OVERLAP"]


def test_pre_materialization_budget_and_slice_cap():
    # Component (1)+(2)+(3): 50x50 = 2500 seats * 101 slices = 252,500 > 250,000
    large_layout = {"rows": 50, "cols": 50, "blocked_seats": []}
    clips = [BaseStateClip(id=f"c{i}", duration_beats=1, signal="s") for i in range(101)]
    doc = TimelineSourceDoc(main_clips=clips)
    with pytest.raises(StandError) as exc:
        compile_timeline(doc, bpm=120, meter="4/4", layout=large_layout)
    assert exc.value.status_code == 422
    assert exc.value.code == "ERR-STAND-TIMELINE-LIMIT-EXCEEDED"

    # Component (1) candidate seat cap before wave expansion: 100x100 = 10,000 seats x 26 global clips = 260,000 > 250,000
    huge_layout = {"rows": 100, "cols": 100, "blocked_seats": []}
    tracks = [
        OverlayTrack(
            id=f"t{t}",
            name=f"T{t}",
            order_index=t,
            clips=[
                OverlayClip(
                    id=f"o{t}_{k}",
                    start_beat=k,
                    duration_beats=1,
                    target=TargetSelector(type="global"),
                    move=Move(action="ยก", hand="ขวา"),
                )
                for k in range(2)
            ],
        )
        for t in range(13)  # 26 clips * 10,000 = 260,000
    ]
    doc_cand = TimelineSourceDoc(
        main_clips=[BaseStateClip(id="b1", duration_beats=4, signal="s")],
        overlay_tracks=tracks,
    )
    with pytest.raises(StandError) as exc2:
        compile_timeline(doc_cand, bpm=120, meter="4/4", layout=huge_layout)
    assert exc2.value.status_code == 422
    assert exc2.value.code == "ERR-STAND-TIMELINE-LIMIT-EXCEEDED"


def test_issue_truncation_preserves_has_errors():
    # 210 target mismatches -> capped at 200, truncated=10, has_errors=True
    layout = {"rows": 15, "cols": 15, "blocked_seats": []}
    targets = {f"{r},{c}": "#00ff00" for r in range(15) for c in range(15)}  # 225 mismatches
    doc = TimelineSourceDoc(
        main_clips=[BaseStateClip(id="b1", duration_beats=4, signal="s", targets=targets)]
    )
    compiled = compile_timeline(doc, bpm=120, meter="4/4", layout=layout)
    assert len(compiled.issues) == MAX_ISSUES_RETURNED
    assert compiled.truncated_issues_count == 25
    assert compiled.has_errors is True


def test_oversized_legacy_hydration_returns_blocker_without_truncating():
    # 260 cues exceeds MAX_MAIN_CLIPS (256)
    sheet = Sheet(
        title="Oversized",
        bpm=120,
        meter="4/4",
        cues=[Cue(signal=f"c{i}", beats=4) for i in range(260)],
    )
    doc, blocker = hydrate_legacy_sheet_to_timeline(99, sheet)
    assert doc is None
    assert blocker is not None
    assert blocker.code == "ERR-STAND-TIMELINE-LIMIT-EXCEEDED"


def test_project_compiled_to_sheet_compatibility():
    layout = {"rows": 1, "cols": 2, "blocked_seats": []}
    doc = TimelineSourceDoc(
        main_clips=[BaseStateClip(id="b1", duration_beats=4, signal="เริ่ม")]
    )
    compiled = compile_timeline(doc, bpm=120, meter="4/4", layout=layout)
    sheet = project_compiled_to_sheet("Test", 120, "4/4", ["L1"], compiled)
    assert sheet.title == "Test"
    assert len(sheet.cues) == 1
    assert sheet.cues[0].beats == 4
    assert sheet.cues[0].signal == "เริ่ม"
