"""ค่า enum/label ของ stand — single source ฝั่ง code (ตรงกับ DATA-MODEL §9)."""

LIFECYCLES = ("preparation", "rehearsal", "lockdown", "showcase")

LIFECYCLE_LABELS = {
    "preparation": "เตรียมงาน",
    "rehearsal": "ซ้อม",
    "lockdown": "ล็อก",
    "showcase": "หลังจบงาน",
}

# preparation → rehearsal → lockdown → showcase (ย้อนได้ตามที่ระบุ)
LIFECYCLE_ALLOWED = {
    "preparation": {"rehearsal"},
    "rehearsal": {"lockdown"},
    "lockdown": {"showcase", "rehearsal"},
    "showcase": {"rehearsal"},
}

# showcase → rehearsal อนุญาตเฉพาะ head (system admin นับเป็น head)
LIFECYCLE_HEAD_ONLY = {("showcase", "rehearsal")}

SONG_KINDS = ("grid_timeline", "choreography", "transition")
SONG_STATUSES = ("draft", "staff", "published")
PROP_KINDS = ("glove", "pompom", "placard", "flag", "hand", "other")
HOLD_TYPES = ("single", "pair")
SLOT_MODES = ("single", "dual")
TARGET_TYPES = ("global", "zone", "individual")
LYRIC_KINDS = ("lyric", "count", "drum_cue")
MEMBER_ROLES = ("head", "designer", "staff", "student")

EXPORT_KINDS = ("storyboard", "inventory", "packing", "badge", "songsheet")
EXPORT_FORMATS = ("pdf", "csv", "zip", "png")
IMPORT_SOURCES = ("file_upload", "published_sheet")
IMPORT_STATUSES = ("dry_run", "validated", "committing", "done", "failed")

STUDENT_VISIBLE_LIFECYCLES = ("rehearsal", "showcase")
