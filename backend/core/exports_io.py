"""📦 ที่เก็บไฟล์ export (PDF/CSV/ZIP) — path containment + atomic write.

`export_jobs.file_path` เก็บ **relative path** ใต้ `EXPORT_STORAGE_DIR` (ไม่ผูกกับ absolute
path ของเครื่อง) ⇒ ย้าย storage root ได้โดยไม่ต้องแก้ DB · ทุกครั้งที่ resolve ต้องอยู่ใน root
เสมอ (กัน path traversal จากค่าที่หลุดเข้า DB)
"""
import os
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from tempfile import TemporaryDirectory

from core.config import settings
from core.exceptions import NotFoundError, ValidationError


def _root() -> str:
    root = os.path.abspath(settings.EXPORT_STORAGE_DIR)
    os.makedirs(root, exist_ok=True)
    return root


def _safe(rel_path: str) -> str:
    if not rel_path:
        raise ValidationError("ไม่มี path ของไฟล์ export")
    root = _root()
    path = os.path.abspath(os.path.join(root, rel_path))
    if not path.startswith(root + os.sep):
        raise ValidationError("path ออกจาก export root")
    return path


@contextmanager
def atomic_output(rel_path: str) -> Iterator[Path]:
    """ให้ builder เขียนไฟล์ชั่วคราว แล้วเผยแพร่เมื่อสร้างสำเร็จเท่านั้น."""
    path = Path(_safe(rel_path))
    path.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(prefix=".export-", dir=path.parent) as temp:
        pending = Path(temp) / path.name
        yield pending
        pending.replace(path)


def resolve(rel_path: str) -> str:
    """คืน absolute path ของไฟล์ที่ **มีอยู่จริง** (ไม่งั้น NotFoundError)."""
    path = _safe(rel_path)
    if not os.path.isfile(path):
        raise NotFoundError("ไม่พบไฟล์ export (อาจถูกลบตาม retention)")
    return path
