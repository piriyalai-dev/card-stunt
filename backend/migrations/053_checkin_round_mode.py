"""Round mode: full room/row check-in or reserve-only assignment.

Existing rounds keep the standard three-step check-in workflow.
"""
VERSION = "053_checkin_round_mode"
DESCRIPTION = "check-in round mode (standard vs reserve-only)"


async def upgrade(conn) -> None:
    await conn.execute("""
        ALTER TABLE checkin_rounds
            ADD COLUMN IF NOT EXISTS mode TEXT NOT NULL DEFAULT 'standard'
                CHECK (mode IN ('standard','reserve_only'))
    """)
