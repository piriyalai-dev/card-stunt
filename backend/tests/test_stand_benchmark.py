"""Dual-Runtime 150-Seat Compiler Benchmark & Budget Fast-Fail tests (Phase 6B, NFR-PERF-1/3)."""

from __future__ import annotations

import hashlib
import json
import os
import statistics
import time
from pathlib import Path

import pytest

from core.stand.errors import StandError
from core.stand.timeline_compiler import (
    MAX_RELEASE_BYTES,
    compile_timeline,
    project_compiled_to_sheet,
)
from models.stand.rehearsal_schemas import Equipment
from models.stand.timeline_schemas import (
    BaseStateClip,
    OverlayClip,
    OverlayTrack,
    TargetSelector,
    TimelineSourceDoc,
    WaveSpec,
)

BENCHMARK_FIXTURE_PATH = Path(__file__).resolve().parent / "fixtures" / "stand_benchmark_150.json"
ENFORCE_STRICT_BUDGET = os.environ.get("STAND_ENFORCE_PERF_BUDGET") == "1"


def _load_fixture() -> dict:
    return json.loads(BENCHMARK_FIXTURE_PATH.read_text(encoding="utf-8"))


def _replay_frames_from_cues(cues: list[dict]) -> list[dict[str, str]]:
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


def test_python_compiler_150_seat_benchmark_parity_and_payload_budgets():
    fx = _load_fixture()
    doc = TimelineSourceDoc.model_validate(fx["doc"])
    kit = Equipment.model_validate(fx["kit"])
    zones = {int(k): v for k, v in fx["zones_by_id"].items()}

    # Warmup
    compiled = None
    for _ in range(5):
        compiled = compile_timeline(
            doc,
            bpm=fx["bpm"],
            meter=fx["meter"],
            count_in_beats=fx["count_in_beats"],
            lyrics=fx["lyrics"],
            layout=fx["layout"],
            zones_by_id=zones,
            kit=kit,
        )

    samples_ms: list[float] = []
    for _ in range(50):
        t0 = time.perf_counter()
        compiled = compile_timeline(
            doc,
            bpm=fx["bpm"],
            meter=fx["meter"],
            count_in_beats=fx["count_in_beats"],
            lyrics=fx["lyrics"],
            layout=fx["layout"],
            zones_by_id=zones,
            kit=kit,
        )
        samples_ms.append((time.perf_counter() - t0) * 1000.0)

    assert compiled is not None
    dumped = compiled.model_dump()
    expected = fx["expected_summary"]

    assert dumped["has_errors"] is False
    assert len(dumped["cues"]) == expected["slice_count"]
    assert len(dumped["frames"]) == expected["slice_count"]
    assert dumped["total_beats"] == expected["total_beats"]
    assert dumped["total_ms"] == expected["total_ms"]
    assert dumped["pre_roll_ms"] == expected["pre_roll_ms"]
    assert len(dumped["issues"]) == expected["issue_count"]
    assert _replay_frames_from_cues(dumped["cues"]) == dumped["frames"]

    # Cross-runtime canonical parity anchor (matches standBenchmark.spec.ts SHA-256)
    canon = json.dumps(dumped, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    digest = hashlib.sha256(canon.encode("utf-8")).hexdigest()
    assert digest == expected["canonical_sha256"]

    # Release size <= 4 MiB (TIMELINE-SPEC §7.2)
    sheet = project_compiled_to_sheet(
        title="150-Seat Benchmark Song",
        bpm=fx["bpm"],
        meter=fx["meter"],
        lyrics=fx["lyrics"],
        compiled=compiled,
    )
    release_payload = {
        "sheet": sheet.model_dump(),
        "frames": dumped["frames"],
        "count_in_beats": fx["count_in_beats"],
        "timing_mode": "integer_beat_v1",
    }
    release_bytes = len(
        json.dumps(release_payload, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
    )
    assert release_bytes <= MAX_RELEASE_BYTES

    # Student seat-scoped payload <= 200 KB (NFR-PERF-3)
    seat_key = "0,0"
    student_cues = [
        {
            "signal": c["signal"],
            "kind": c["kind"],
            "beats": c["duration_beats"],
            "line": c["line"],
            "highlight": c["highlight"],
            "moves": c["moves"].get(seat_key, []),
            "color": dumped["frames"][idx].get(seat_key, ""),
        }
        for idx, c in enumerate(dumped["cues"])
    ]
    student_payload = {
        "song_id": 1,
        "title": "150-Seat Benchmark Song",
        "bpm": fx["bpm"],
        "meter": fx["meter"],
        "count_in_beats": fx["count_in_beats"],
        "timing_mode": "integer_beat_v1",
        "my_seat_key": seat_key,
        "lyrics": fx["lyrics"],
        "equipment": fx["kit"]["seats"][seat_key],
        "cues": student_cues,
    }
    student_bytes = len(
        json.dumps(student_payload, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
    )
    assert student_bytes <= 200 * 1024

    sorted_ms = sorted(samples_ms)
    median_ms = statistics.median(sorted_ms)
    p95_ms = sorted_ms[int(len(sorted_ms) * 0.95) - 1]
    print(
        f"\n[6B Python 150-seat compile] slices={len(dumped['cues'])} "
        f"min={sorted_ms[0]:.3f}ms median={median_ms:.3f}ms p95={p95_ms:.3f}ms max={sorted_ms[-1]:.3f}ms "
        f"release={release_bytes}B student={student_bytes}B"
    )

    # NFR-PERF-1 (< 3ms interactive Studio compile) is strictly enforced in TS standBenchmark.spec.ts;
    # server-side CPython authoritative compile runs on explicit Save/Publish (NFR-PERF-2 admin p95 < 300ms).
    # Note: pytest-cov (--cov=core) instruments every loop line (~190x overhead), so wall-clock timing
    # is only meaningful when coverage tracing is disabled.
    import sys

    cov_active = sys.gettrace() is not None or bool(os.environ.get("COV_CORE_SOURCE"))
    if ENFORCE_STRICT_BUDGET:
        assert median_ms < 15.0, (
            f"Python 150-seat authoritative compile median {median_ms:.3f}ms exceeded < 15.0ms server budget"
        )
    elif not cov_active:
        assert median_ms < 60.0, f"Unexpected catastrophic Python compile regression: {median_ms:.3f}ms"


def test_python_compiler_pre_materialization_fast_fail():
    """Worst-case slice/work-op expansion must reject BEFORE materialization (< 50ms)."""
    # 1. Exceed MAX_COMPILED_SLICES (> 1,024) via auto-chunked clips / wave cuts
    # 200 main clips * 1 beat = 200 beats; plus 4 overlay tracks with 128 clips each?
    # Simpler: 16 main clips of 256 beats = 4,096 beats + 4 overlay tracks creating > 1,024 cuts
    # Even simpler: 8 overlay tracks × 128 single-beat clips on 4,096 beats → > 1,024 slices!
    layout_small = {
        "rows": 2,
        "cols": 2,
        "row_direction": "bottom_to_top",
        "col_direction": "left_to_right",
        "blocked_seats": [],
    }
    kit_small = Equipment.model_validate(
        {
            "items": {"plate": {"kind": "หน้าเดียว", "states": {"red": "#ef4444"}}},
            "seats": {"0,0": [{"item": "plate", "hand": "ขวา"}]},
        }
    )
    # 8 main clips of 512 beats = 4,096 beats -> 32 chunks; add 4 tracks × 128 clips (each 2 cuts = 1,024+ cuts)
    tracks = []
    for t_idx in range(4):
        base_offset = t_idx * 300
        clips = [
            OverlayClip(
                id=f"ov-{t_idx}-{c_idx}",
                start_beat=base_offset + c_idx * 2,
                duration_beats=1,
                label="c",
                target=TargetSelector(type="seats", seats=["0,0"]),
                move={
                    "action": "ยก",
                    "hand": "ขวา",
                    "item": "plate",
                    "state": "red",
                    "appearance": "#ef4444",
                    "visible": True,
                },
            )
            for c_idx in range(128)
        ]
        tracks.append(
            OverlayTrack(
                id=f"tr-{t_idx}",
                name=f"T{t_idx}",
                order_index=t_idx,
                clips=clips,
            )
        )
    doc_slices = TimelineSourceDoc(
        main_clips=[BaseStateClip(id=f"mc-{i}", signal="c", duration_beats=512) for i in range(4)],
        overlay_tracks=tracks,
    )

    t0 = time.perf_counter()
    with pytest.raises(StandError) as exc_slices:
        compile_timeline(
            doc_slices,
            bpm=120,
            meter="4/4",
            layout=layout_small,
            kit=kit_small,
        )
    elapsed_slices_ms = (time.perf_counter() - t0) * 1000.0
    assert exc_slices.value.code == "ERR-STAND-TIMELINE-LIMIT-EXCEEDED"
    assert elapsed_slices_ms < 50.0, f"Slice cap fast-fail took {elapsed_slices_ms:.2f}ms"

    # 2. Exceed MAX_WORK_OPS (> 250,000) via large layout (50x50 = 2,500 seats) × 110 slices = 275,000 ops
    layout_large = {
        "rows": 50,
        "cols": 50,
        "row_direction": "bottom_to_top",
        "col_direction": "left_to_right",
        "blocked_seats": [],
    }
    doc_ops = TimelineSourceDoc(
        main_clips=[BaseStateClip(id=f"mc-{i}", signal="c", duration_beats=4) for i in range(110)],
        overlay_tracks=[
            OverlayTrack(
                id="tr-wave",
                name="Wave",
                order_index=0,
                clips=[
                    OverlayClip(
                        id="ov-w",
                        start_beat=0,
                        duration_beats=20,
                        label="w",
                        target=TargetSelector(type="global"),
                        move={
                            "action": "ยก",
                            "hand": "ขวา",
                            "item": "plate",
                            "state": "red",
                            "appearance": "#ef4444",
                            "visible": True,
                        },
                        wave=WaveSpec(
                            direction="left_to_right",
                            step_beats=1,
                            hold_mode="fixed_beats",
                            hold_beats=2,
                        ),
                    )
                ],
            )
        ],
    )
    t1 = time.perf_counter()
    with pytest.raises(StandError) as exc_ops:
        compile_timeline(
            doc_ops,
            bpm=120,
            meter="4/4",
            layout=layout_large,
            kit=kit_small,
        )
    elapsed_ops_ms = (time.perf_counter() - t1) * 1000.0
    assert exc_ops.value.code == "ERR-STAND-TIMELINE-LIMIT-EXCEEDED"
    assert elapsed_ops_ms < 50.0, f"Work-ops cap fast-fail took {elapsed_ops_ms:.2f}ms"
