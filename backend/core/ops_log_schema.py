"""Bounded viewer observations with no payload, account ID or event/seat identifier."""

OPS_VIEWER_SAMPLE_DDL = """
CREATE TABLE IF NOT EXISTS ops_viewer_samples (
    code TEXT NOT NULL CHECK (code IN ('pixel.card.served', 'pixel.card.rendered')),
    slot SMALLINT NOT NULL CHECK (slot BETWEEN 0 AND 1199),
    event_id UUID NOT NULL,
    request_id UUID,
    occurred_at TIMESTAMPTZ NOT NULL,
    PRIMARY KEY (code, slot)
)
"""
