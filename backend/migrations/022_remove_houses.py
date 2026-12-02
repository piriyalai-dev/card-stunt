"""022 — remove the faculty/house (คณะสี) system.

Drops `events.house_id`, `house_members`, and `houses`, but KEEPS
`events.project_mode` ('card_stunt' | 'cheering_stand') — the cheering-stand
module no longer requires a pre-created faculty entity.

Idempotent: safe on fresh DBs (014 briefly creates the tables, then this
drops them in the same startup), DBs that already ran old 014, and re-runs.
"""

VERSION = "022_remove_houses"
DESCRIPTION = "drop houses/house_members + events.house_id (keep project_mode)"


async def upgrade(conn) -> None:
    # column first (also drops its FK constraint)
    await conn.execute("ALTER TABLE events DROP COLUMN IF EXISTS house_id")
    # child before parent; no CASCADE — fail loudly if anything still references them
    await conn.execute("DROP TABLE IF EXISTS house_members")
    await conn.execute("DROP TABLE IF EXISTS houses")
