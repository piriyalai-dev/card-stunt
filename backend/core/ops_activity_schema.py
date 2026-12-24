"""Metadata-only activity history. Actor names are joined at read time."""

OPS_ACTIVITY_DDL = """
CREATE TABLE IF NOT EXISTS ops_activity_events (
    id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    event_id UUID NOT NULL UNIQUE,
    occurred_at TIMESTAMPTZ NOT NULL,
    actor_id INT,
    kind TEXT NOT NULL CHECK (kind IN ('page', 'api')),
    action_key VARCHAR(200) NOT NULL,
    summary VARCHAR(400),
    result SMALLINT,
    CHECK ((kind = 'page' AND result IS NULL)
        OR (kind = 'api' AND result IS NOT NULL AND result BETWEEN 100 AND 599))
);
CREATE INDEX IF NOT EXISTS ops_activity_events_time
    ON ops_activity_events (occurred_at DESC, id DESC);
"""
