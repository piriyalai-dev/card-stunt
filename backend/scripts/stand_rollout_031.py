"""CLI ปฏิบัติการ rollout Migration 031 (ADR-019, ARCHITECTURE §10).

ตัวอย่างการใช้งาน:
    python -m scripts.stand_rollout_031 check-drain
    python -m scripts.stand_rollout_031 repair
    python -m scripts.stand_rollout_031 verify --active-legacy-writers 0
"""

from __future__ import annotations

import argparse
import asyncio
import json
import sys

import asyncpg

from core.config import settings
from core.stand.errors import StandError
from core.stand.rollout import (
    check_no_inflight_stand_writes,
    repair_release_ids,
    verify_031_activation_ready,
)


async def _run_command(args: argparse.Namespace) -> int:
    pool = await asyncpg.create_pool(settings.DATABASE_URL, min_size=1, max_size=2)
    try:
        async with pool.acquire() as conn:
            if args.command == "check-drain":
                inflight = await check_no_inflight_stand_writes(conn)
                print(json.dumps({"drained": not inflight, "inflight": inflight}, default=str))
                return 0 if not inflight else 1
            if args.command == "repair":
                report = await repair_release_ids(conn)
                print(json.dumps(report, ensure_ascii=False))
                return 0
            if args.command == "verify":
                try:
                    report = await verify_031_activation_ready(
                        conn,
                        active_legacy_writers=args.active_legacy_writers,
                    )
                except StandError as exc:
                    print(
                        json.dumps(
                            {"ok": False, "code": exc.code, "message": exc.message},
                            ensure_ascii=False,
                        )
                    )
                    return 1
                print(json.dumps(report, ensure_ascii=False))
                return 0
            return 2
    finally:
        await pool.close()


def main() -> None:
    parser = argparse.ArgumentParser(description="Stand Studio 031 post-drain rollout utility")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("check-drain", help="ตรวจว่าไม่มี transaction เขียน stand.* ค้างอยู่")
    sub.add_parser("repair", help="เติม/ซ่อม UUIDv4 release_id แบบ idempotent หลัง drain")
    p_verify = sub.add_parser("verify", help="ตรวจความพร้อมก่อนเปิด STAND_STUDIO_V1_WRITES_ENABLED=true")
    p_verify.add_argument(
        "--active-legacy-writers",
        type=int,
        default=0,
        help="จำนวน 030 replica ที่ยังรันอยู่ (ต้องเป็น 0 เพื่อผ่าน gate)",
    )
    args = parser.parse_args()
    raise SystemExit(asyncio.run(_run_command(args)))


if __name__ == "__main__":
    main()
