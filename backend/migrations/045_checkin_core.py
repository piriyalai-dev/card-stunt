"""Additive schema for real check-in and temporary seat coverage.

Existing attendance_* tables remain untouched: they hold website-usage
statistics, not school attendance. Nothing here backfills those rows.
"""
VERSION = "045_checkin_core"
DESCRIPTION = "check-in snapshots, observations, scopes and temporary seat coverage"


async def upgrade(conn) -> None:
    await conn.execute("""
        CREATE TABLE IF NOT EXISTS checkin_rounds (
            id BIGSERIAL PRIMARY KEY,
            event_id INT NOT NULL REFERENCES events(id) ON DELETE CASCADE,
            field_run_id UUID REFERENCES field_runs(run_id),
            name TEXT NOT NULL CHECK (btrim(name) <> ''),
            state TEXT NOT NULL DEFAULT 'draft' CHECK (state IN ('draft','open','closed')),
            period_key TEXT NOT NULL,
            version INT NOT NULL DEFAULT 1 CHECK (version > 0),
            created_by INT NOT NULL REFERENCES users(id),
            created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
            opened_at TIMESTAMPTZ,
            closed_at TIMESTAMPTZ,
            CHECK ((state = 'closed') = (closed_at IS NOT NULL)),
            UNIQUE (id, event_id)
        )
    """)
    await conn.execute("""
        CREATE TABLE IF NOT EXISTS checkin_seats (
            id BIGSERIAL PRIMARY KEY,
            round_id BIGINT NOT NULL REFERENCES checkin_rounds(id) ON DELETE CASCADE,
            seat_key TEXT NOT NULL,
            stand_id INT NOT NULL,
            row_index INT NOT NULL CHECK (row_index >= 0),
            col_index INT NOT NULL CHECK (col_index >= 0),
            label TEXT NOT NULL,
            zone TEXT NOT NULL,
            owner_key TEXT,
            required BOOLEAN NOT NULL DEFAULT TRUE,
            UNIQUE (round_id, seat_key),
            UNIQUE (id, round_id)
        )
    """)
    await conn.execute("""
        CREATE TABLE IF NOT EXISTS checkin_people (
            round_id BIGINT NOT NULL REFERENCES checkin_rounds(id) ON DELETE CASCADE,
            person_key TEXT NOT NULL,
            user_id INT,
            display_name TEXT NOT NULL,
            room TEXT,
            seat_id BIGINT,
            is_reserve BOOLEAN NOT NULL DEFAULT FALSE,
            reserve_zone TEXT,
            PRIMARY KEY (round_id, person_key),
            FOREIGN KEY (seat_id, round_id) REFERENCES checkin_seats(id, round_id)
        )
    """)
    await conn.execute("""
        CREATE TABLE IF NOT EXISTS checkin_scopes (
            round_id BIGINT NOT NULL REFERENCES checkin_rounds(id) ON DELETE CASCADE,
            user_id INT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            kind TEXT NOT NULL CHECK (kind IN ('event','row','room')),
            scope_key TEXT NOT NULL DEFAULT '',
            can_release BOOLEAN NOT NULL DEFAULT FALSE,
            granted_by INT NOT NULL REFERENCES users(id),
            PRIMARY KEY (round_id, user_id, kind, scope_key)
        )
    """)
    await conn.execute("""
        CREATE TABLE IF NOT EXISTS checkin_room_results (
            round_id BIGINT NOT NULL REFERENCES checkin_rounds(id) ON DELETE CASCADE,
            person_key TEXT NOT NULL,
            revision INT NOT NULL CHECK (revision > 0),
            status TEXT NOT NULL CHECK (status IN ('present','absent','leave','activity')),
            activity TEXT,
            reason TEXT,
            actor_id INT NOT NULL REFERENCES users(id),
            request_id UUID NOT NULL,
            recorded_at TIMESTAMPTZ NOT NULL DEFAULT now(),
            PRIMARY KEY (round_id, person_key, revision),
            UNIQUE (round_id, request_id),
            FOREIGN KEY (round_id, person_key) REFERENCES checkin_people(round_id, person_key),
            CHECK (status <> 'activity' OR activity IS NOT NULL)
        )
    """)
    await conn.execute("""
        CREATE TABLE IF NOT EXISTS checkin_seat_results (
            round_id BIGINT NOT NULL REFERENCES checkin_rounds(id) ON DELETE CASCADE,
            seat_id BIGINT NOT NULL,
            revision INT NOT NULL CHECK (revision > 0),
            result TEXT NOT NULL CHECK (result IN ('found','recheck','missing')),
            reason TEXT,
            actor_id INT NOT NULL REFERENCES users(id),
            request_id UUID NOT NULL,
            recorded_at TIMESTAMPTZ NOT NULL DEFAULT now(),
            PRIMARY KEY (round_id, seat_id, revision),
            UNIQUE (round_id, request_id),
            FOREIGN KEY (seat_id, round_id) REFERENCES checkin_seats(id, round_id)
        )
    """)
    await conn.execute("""
        CREATE TABLE IF NOT EXISTS seat_coverages (
            id UUID PRIMARY KEY,
            round_id BIGINT NOT NULL REFERENCES checkin_rounds(id) ON DELETE CASCADE,
            period_key TEXT NOT NULL,
            seat_id BIGINT NOT NULL,
            owner_key TEXT NOT NULL,
            substitute_key TEXT NOT NULL,
            status TEXT NOT NULL CHECK (status IN ('waiting','confirmed','cancelled','released')),
            version INT NOT NULL DEFAULT 1 CHECK (version > 0),
            assigned_by INT NOT NULL REFERENCES users(id),
            assigned_at TIMESTAMPTZ NOT NULL DEFAULT now(),
            confirmed_by INT REFERENCES users(id),
            confirmed_at TIMESTAMPTZ,
            ended_by INT REFERENCES users(id),
            ended_at TIMESTAMPTZ,
            end_reason TEXT,
            request_id UUID NOT NULL UNIQUE,
            FOREIGN KEY (seat_id, round_id) REFERENCES checkin_seats(id, round_id),
            CHECK (
                (status = 'waiting' AND confirmed_at IS NULL AND ended_at IS NULL)
                OR (status = 'confirmed' AND confirmed_by IS NOT NULL AND confirmed_at IS NOT NULL AND ended_at IS NULL)
                OR (status IN ('cancelled','released') AND ended_at IS NOT NULL AND ended_by IS NOT NULL)
            )
        )
    """)
    # One occupying assignment per seat and one position per person during the
    # same operating period. Cancelled/released rows remain as history.
    await conn.execute("""
        CREATE UNIQUE INDEX IF NOT EXISTS uq_coverage_active_seat
            ON seat_coverages(round_id, seat_id)
            WHERE status IN ('waiting','confirmed')
    """)
    await conn.execute("""
        CREATE UNIQUE INDEX IF NOT EXISTS uq_coverage_active_person
            ON seat_coverages(period_key, substitute_key)
            WHERE status IN ('waiting','confirmed')
    """)
    await conn.execute("""
        CREATE TABLE IF NOT EXISTS checkin_events (
            id BIGSERIAL PRIMARY KEY,
            round_id BIGINT NOT NULL REFERENCES checkin_rounds(id) ON DELETE CASCADE,
            type TEXT NOT NULL,
            seat_id BIGINT,
            person_key TEXT,
            coverage_id UUID,
            old_value JSONB,
            new_value JSONB,
            reason TEXT,
            actor_id INT NOT NULL REFERENCES users(id),
            request_id UUID,
            created_at TIMESTAMPTZ NOT NULL DEFAULT now()
        )
    """)
    await conn.execute("""
        CREATE INDEX IF NOT EXISTS idx_checkin_events_round
            ON checkin_events(round_id, created_at, id)
    """)
