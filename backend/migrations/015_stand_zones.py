"""
015 — named zones บน stand (โซนตั้งชื่อสำหรับสั่งท่าทาง/มาร์กพื้นที่)

- `stands.zones JSONB NOT NULL DEFAULT '[]'` — list ของ {"name": str, "cells": [{"row":r,"col":c}]}
- ใช้ในโหมด cheering: เรียกใช้ซ้ำเวลาสั่ง action บนไทม์ไลน์ โดยไม่ต้องลากคลุมใหม่ทุกเฟรม

⚠️ idempotent (ADD COLUMN IF NOT EXISTS)
"""
VERSION = "015_stand_zones"
DESCRIPTION = "stands.zones (named zones สำหรับ cheering timeline)"


async def upgrade(conn) -> None:
    await conn.execute(
        "ALTER TABLE stands ADD COLUMN IF NOT EXISTS zones JSONB NOT NULL DEFAULT '[]'"
    )
