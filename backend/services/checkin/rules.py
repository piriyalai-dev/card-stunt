"""Pure attendance-summary rules.

This module never reads presence, network, queue or acknowledgement data. Its
inputs are persisted check-in observations and temporary-coverage records only.
Keeping the rules pure makes every boundary case executable without a database.
"""
from __future__ import annotations

from collections import Counter
from dataclasses import dataclass
from enum import StrEnum


class RoomStatus(StrEnum):
    PRESENT = "present"
    ABSENT = "absent"
    LEAVE = "leave"
    ACTIVITY = "activity"
    UNCHECKED = "unchecked"


class SeatResult(StrEnum):
    NONE = "none"
    FOUND = "found"
    MISSING = "missing"
    RECHECK = "recheck"


class CoverageState(StrEnum):
    NONE = "none"
    WAITING = "waiting"
    CONFIRMED = "confirmed"


@dataclass(frozen=True)
class RoomPerson:
    status: RoomStatus


@dataclass(frozen=True)
class Seat:
    required: bool
    has_owner: bool
    zone: str
    result: SeatResult
    coverage: CoverageState = CoverageState.NONE


@dataclass(frozen=True)
class Reserve:
    zone: str
    room_present: bool
    available: bool


@dataclass(frozen=True)
class Summary:
    can_summarize: bool
    complete: bool
    blockers: tuple[str, ...]
    room_totals: dict[str, int]
    required_seats: int
    found_real: int
    missing_real: int
    on_stand: int
    must_assign: int
    waiting_arrival: int
    already_replaced: int
    reserves_free: int
    net_shortage: int


def room_totals(people: list[RoomPerson]) -> dict[str, int]:
    counts = Counter(person.status for person in people)
    return {status.value: counts[status] for status in RoomStatus}


def summarize(
    rooms: list[RoomPerson],
    seats: list[Seat],
    reserves: list[Reserve],
    *,
    cross_zone_allowed: bool = False,
) -> Summary:
    """Compute the authoritative stand summary.

    A seat is required only when flagged required (blocked/step seats are
    excluded by the snapshot producer). Unobserved results, re-checks and
    missing people without a replacement are reported as warnings, never as a
    reason to withhold the summary: an event may end with a real shortage.
    Room absence is reported separately and is never used to demand a
    substitute.
    """
    blockers: list[str] = []
    required = [seat for seat in seats if seat.required]

    if any(seat.has_owner is False for seat in required):
        blockers.append("seat_without_owner")
    if any(seat.result is SeatResult.NONE for seat in required):
        blockers.append("seat_unchecked")
    if any(seat.result is SeatResult.RECHECK for seat in required):
        blockers.append("seat_recheck_pending")

    # Count each required seat at most once. A confirmed substitute occupies
    # the seat even when the permanent owner was found earlier; a waiting
    # substitute does not add a second person to the stand.
    found_holding = [
        seat for seat in required
        if seat.result is SeatResult.FOUND and seat.coverage is not CoverageState.CONFIRMED
    ]
    missing = [seat for seat in required if seat.result is SeatResult.MISSING]
    unresolved_missing = [
        seat for seat in missing if seat.coverage is not CoverageState.CONFIRMED
    ]
    must_assign = sum(seat.coverage is CoverageState.NONE for seat in missing)
    waiting = sum(seat.coverage is CoverageState.WAITING for seat in required)
    replaced = sum(seat.coverage is CoverageState.CONFIRMED for seat in required)

    # Only missing, still-unreplaced seats demand a reserve. Seats already
    # waiting or confirmed already consumed their reserve and must not be
    # counted again.
    demand: Counter[str] = Counter(
        seat.zone for seat in missing if seat.coverage is CoverageState.NONE
    )
    free = Counter(
        reserve.zone
        for reserve in reserves
        if reserve.room_present and reserve.available
    )

    if cross_zone_allowed:
        usable_free = sum(free.values())
        shortage = max(0, sum(demand.values()) - usable_free)
    else:
        usable_free = sum(min(count, free[zone]) for zone, count in demand.items())
        shortage = sum(max(0, count - free[zone]) for zone, count in demand.items())

    return Summary(
        can_summarize=True,
        complete=not blockers,
        blockers=tuple(blockers),
        room_totals=room_totals(rooms),
        required_seats=len(required),
        found_real=len(found_holding),
        missing_real=len(unresolved_missing),
        on_stand=len(found_holding) + replaced,
        must_assign=must_assign,
        waiting_arrival=waiting,
        already_replaced=replaced,
        reserves_free=usable_free,
        net_shortage=shortage,
    )


def effective_operator(owner: str, coverage: CoverageState, substitute: str | None) -> str:
    """Who may operate the seat right now.

    Assignment changes the operator immediately, including while the substitute
    is still waiting to arrive. Physical occupancy is deliberately not derived
    here; only a row-lead confirmation changes `on_stand`.
    """
    if coverage in (CoverageState.WAITING, CoverageState.CONFIRMED):
        if substitute is None:
            raise ValueError("coverage requires a substitute")
        return substitute
    return owner
