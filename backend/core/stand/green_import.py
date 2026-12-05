"""ตัวอ่านชุดไฟล์แสตนเขียว (songs/frames/lyrics/grids CSV + students JSON)."""

import csv
import io
import json
import re
from collections import defaultdict

from models.stand.rehearsal_schemas import Cue, GreenFiles, Sheet

__all__ = ["COLORS", "GreenFiles", "parse_files"]

COLORS = dict(
    zip(
        "0123456789abcdefghijk",
        "#ffffff #000000 #ff0000 #00ff00 #ffff00 #ff00ff #7030a0 #0000ff #980000 #ffc000 #6aa84f #548235 #cc0000 #00ffff #9900ff #9933ff #ff9900 #f1c232 #999999 #b7b7b7 #d9ead3".split(),
    )
)


def parse_files(files: GreenFiles):
    def rows(name: str):
        return csv.DictReader(io.StringIO(getattr(files, name).lstrip("\ufeff")))

    lyrics = defaultdict(dict)
    for row in rows("lyrics"):
        lyrics[row["song_id"]][int(row["line_no"])] = row["text"]
    grids = defaultdict(dict)
    for row in rows("grids"):
        grid = grids[row["song_id"], int(row["frame_no"])]
        for c, column in enumerate("ABCDEFGHIJKLMNO"):
            key = f'{int(row["row_no"])-1},{c}'
            if key in grid or not 1 <= int(row["row_no"]) <= 10:
                raise ValueError("แถวผังซ้ำหรืออยู่นอกขอบ")
            grid[key] = COLORS[row[column].strip() or "0"]
    frames = defaultdict(dict)
    for row in rows("frames"):
        sid, n = row["song_id"], int(row["frame_no"])
        if n in frames[sid]:
            raise ValueError("เลขคิวซ้ำ")
        frames[sid][n] = row
    songs = []
    for row in rows("songs"):
        sid = row["song_id"]
        cues = []
        for n, frame in sorted(frames.pop(sid, {}).items()):
            targets = grids.pop((sid, n), {})
            if n != len(cues) + 1 or len(targets) != 150:
                raise ValueError(f"เพลง {sid} คิว {n} ข้อมูลผังไม่ครบ")
            line = int(frame["lyric_line"] or -1)
            cues.append(
                Cue(
                    signal=frame["cue"] or frame["name"],
                    line=line if line > 0 else None,
                    highlight=frame["lyric_highlight"],
                    beats=int(frame["beats"] or row["default_beats"] or 16),
                    targets=targets,
                    movement_confirmed=False,
                )
            )
        lines = lyrics.pop(sid, {})
        sheet = Sheet(
            title=row["title"],
            bpm=int(row["bpm"] or 180),
            lyrics=[lines.get(i, "") for i in range(1, max(lines, default=0) + 1)],
            cues=cues,
        )
        raw_show_code = (row.get("show_code") or "").strip() or None
        number = re.match(r"\d+", raw_show_code or sid)
        if not number:
            raise ValueError("ลำดับเพลงต้องขึ้นต้นด้วยตัวเลข")
        order = int(number[0])
        songs.append((sid, order, raw_show_code, sheet))
    if (
        frames
        or grids
        or lyrics
        or not songs
        or len({s[0] for s in songs}) != len(songs)
    ):
        raise ValueError("ตรวจรหัสเพลงในไฟล์")
    roster = []
    seen = set()
    for person in json.loads(files.students.lstrip("\ufeff")):
        match = re.fullmatch(r"([A-O])(10|[1-9])", person["position"])
        if not match or person["position"] in seen:
            raise ValueError("พิกัดรายชื่อไม่ถูกต้องหรือซ้ำ")
        if person.keys() - {
            "position",
            "fullname",
            "nickname",
            "title",
            "first_name",
            "last_name",
            "classroom_code",
            "grade",
            "student_number",
        }:
            raise ValueError("รายชื่อมีคอลัมน์นอกแบบนำเข้า")
        if not isinstance(person.get("fullname"), str) or not isinstance(
            person.get("nickname"), str
        ):
            raise ValueError("ตรวจชื่อและชื่อเล่น")
        seen.add(person["position"])
        roster.append((person, int(match[2]) - 1, ord(match[1]) - 65))
    return songs, roster
