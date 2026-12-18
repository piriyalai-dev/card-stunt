"""Separate pub/sub bus for pilot field control.

Never reuse the event-wide viewer live topic: staff summaries and subject
invalidations stay on their own Redis channels.  Payloads here must NOT carry
`live_seq` (the shared hub updates the viewer live-state cache only when that key
is present).
"""
from core.config import settings
from core.live_stream import LiveHub

hub = LiveHub(
    channel_prefix=settings.REDIS_FIELD_CHANNEL_PREFIX,
    max_subscribers=settings.STREAM_MAX_SUBSCRIBERS,
    # Multiple invalidations (dirty + targeted own.changed) can be published in one transaction.
    queue_maxsize=256,
)

# Private invalidations go on their own topic so viewer connections never receive
# staff dirty traffic and a burst cannot evict a subject's own.changed frame.
own_hub = LiveHub(
    channel_prefix=settings.REDIS_FIELD_OWN_CHANNEL_PREFIX,
    max_subscribers=settings.STREAM_MAX_SUBSCRIBERS,
    queue_maxsize=256,
)


def dirty_payload(event_id: int) -> dict:
    return {"kind": "field.dirty", "event_id": int(event_id)}


def own_changed_payload(
    *, subject_key: str, dispatch_id: str | None, assignment_id: str | None,
    ready: bool | None, revision: int | None, release_id: str | None,
    dispatch_ordinal: int | None = None,
) -> dict:
    return {
        "kind": "own.changed",
        "subject_key": subject_key,
        "dispatch": dispatch_id,
        "assignment": assignment_id,
        "ready": None if ready is None else bool(ready),
        "revision": None if revision is None else int(revision),
        "release": release_id,
        "ordinal": dispatch_ordinal,
    }


def issue_changed_payload(event_id: int, case_id: str, revision: int) -> dict:
    return {"kind": "issue.changed", "event_id": int(event_id),
            "case": case_id, "revision": int(revision)}


def issue_own_payload(*, subject_key: str, case_id: str, revision: int) -> dict:
    """Targeted invalidation for the case owner — same `own.changed` kind so the
    viewer live stream forwards it verbatim (minus kind/subject_key)."""
    return {"kind": "own.changed", "subject_key": subject_key,
            "case": case_id, "issue_revision": int(revision)}


async def publish_dirty(event_id: int) -> None:
    await hub.publish(event_id, dirty_payload(event_id))


async def publish_issue_changed(event_id: int, case_id: str, revision: int) -> None:
    await hub.publish(event_id, issue_changed_payload(event_id, case_id, revision))


async def publish_issue_own(event_id: int, subject_key: str, case_id: str, revision: int) -> None:
    await own_hub.publish(event_id, issue_own_payload(
        subject_key=subject_key, case_id=case_id, revision=revision,
    ))


async def publish_own(payloads: list[dict], event_id: int) -> None:
    for payload in payloads:
        await own_hub.publish(event_id, payload)


async def publish_field_state(event_id: int, *, own: list[dict] | None = None) -> None:
    """After commit: tell staff streams to refresh and targeted subjects to refetch."""
    await publish_dirty(event_id)
    if own:
        await publish_own(own, event_id)
