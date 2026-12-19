import pytest

from services.checkin.rules import (
    CoverageState,
    Reserve,
    RoomPerson,
    RoomStatus,
    Seat,
    SeatResult,
    effective_operator,
    summarize,
)


def _seats(found=0, missing=0, none=0, *, waiting=0, confirmed=0, zone="A"):
    result = [Seat(True, True, zone, SeatResult.FOUND) for _ in range(found)]
    result += [
        Seat(
            True,
            True,
            zone,
            SeatResult.MISSING,
            CoverageState.WAITING,
        )
        for _ in range(waiting)
    ]
    result += [
        Seat(
            True,
            True,
            zone,
            SeatResult.MISSING,
            CoverageState.CONFIRMED,
        )
        for _ in range(confirmed)
    ]
    result += [
        Seat(True, True, zone, SeatResult.MISSING)
        for _ in range(missing - waiting - confirmed)
    ]
    result += [Seat(True, True, zone, SeatResult.NONE) for _ in range(none)]
    return result


def test_reference_example_counts_confirmation_separately_from_assignment():
    seats = _seats(found=15, missing=3, waiting=1)
    first = summarize([], seats, [])
    assert (first.on_stand, first.must_assign, first.waiting_arrival) == (15, 2, 1)
    assert first.on_stand != 18  # assignment alone is not arrival

    seats[-1] = Seat(True, True, "A", SeatResult.MISSING, CoverageState.CONFIRMED)
    second = summarize([], seats, [])
    assert (second.on_stand, second.already_replaced) == (16, 1)


def test_room_absence_never_creates_stand_demand():
    rooms = [
        RoomPerson(RoomStatus.ABSENT),
        RoomPerson(RoomStatus.LEAVE),
        RoomPerson(RoomStatus.ACTIVITY),
        RoomPerson(RoomStatus.UNCHECKED),
    ]
    summary = summarize(rooms, _seats(found=1), [])
    assert summary.room_totals == {
        "present": 0,
        "absent": 1,
        "leave": 1,
        "activity": 1,
        "unchecked": 1,
    }
    assert summary.must_assign == 0
    assert summary.room_totals  # complete within the five room values


def test_unchecked_and_recheck_warn_instead_of_counting_as_missing():
    summary = summarize([], _seats(found=1, none=1), [])
    assert summary.can_summarize
    assert not summary.complete
    assert summary.blockers == ("seat_unchecked",)
    seats = [Seat(True, True, "A", SeatResult.RECHECK)]
    summary = summarize([], seats, [])
    assert summary.can_summarize
    assert not summary.complete
    assert summary.blockers == ("seat_recheck_pending",)
    assert summary.missing_real == 0


def test_blocked_seat_is_excluded_from_denominator():
    seats = _seats(found=2) + [Seat(False, False, "A", SeatResult.NONE)]
    summary = summarize([], seats, [])
    assert summary.can_summarize
    assert summary.required_seats == 2


def test_ownerless_required_seat_is_a_warning_not_a_summary_blocker():
    seats = [Seat(True, False, "A", SeatResult.FOUND)]
    summary = summarize([], seats, [])
    assert summary.can_summarize
    assert not summary.complete
    assert "seat_without_owner" in summary.blockers


def test_reserves_count_once_and_respect_zone():
    seats = _seats(found=1, missing=2, zone="A")
    reserves = [
        Reserve("A", room_present=True, available=True),
        Reserve("A", room_present=False, available=True),
        Reserve("B", room_present=True, available=True),
    ]
    same_zone = summarize([], seats, reserves, cross_zone_allowed=False)
    assert same_zone.reserves_free == 1
    assert same_zone.net_shortage == 1

    shared = summarize([], seats, reserves, cross_zone_allowed=True)
    assert shared.net_shortage == 0


def test_assignment_changes_operator_but_not_occupancy():
    assert effective_operator("owner", CoverageState.WAITING, "sub") == "sub"
    assert effective_operator("owner", CoverageState.CONFIRMED, "sub") == "sub"
    assert effective_operator("owner", CoverageState.NONE, None) == "owner"
    with pytest.raises(ValueError):
        effective_operator("owner", CoverageState.WAITING, None)


def test_substitute_on_found_seat_counts_once():
    waiting = summarize([], [Seat(True, True, "A", SeatResult.FOUND, CoverageState.WAITING)], [])
    assert waiting.complete
    assert (waiting.found_real, waiting.already_replaced, waiting.waiting_arrival) == (1, 0, 1)
    assert waiting.on_stand == 1  # waiting substitute is not a second person

    confirmed = summarize([], [Seat(True, True, "A", SeatResult.FOUND, CoverageState.CONFIRMED)], [])
    assert confirmed.complete
    assert "coverage_on_found_seat" not in confirmed.blockers
    assert (confirmed.found_real, confirmed.already_replaced, confirmed.waiting_arrival) == (0, 1, 0)
    assert confirmed.on_stand == 1
    assert confirmed.missing_real == 0


def test_summary_can_be_taken_with_unresolved_shortage():
    seats = _seats(found=1, missing=2)
    summary = summarize([], seats, [])
    assert summary.can_summarize
    assert summary.must_assign == 2
    assert summary.net_shortage == 2
    assert summary.on_stand == 1
