"""Looking at chats from a chosen period. All chats are made up."""
from datetime import date, datetime, timedelta, timezone

import pytest

from athena.features.period import make_period

NOW = datetime(2026, 12, 30, 4, 0, tzinfo=timezone.utc)   # noon in Singapore


def test_a_preset_counts_back_from_now():
    period = make_period(30, None, None, NOW)
    assert period.holds(NOW) and period.holds(NOW - timedelta(days=29))
    assert not period.holds(NOW - timedelta(days=31))
    assert period.label() == {"days": 30}


def test_own_dates_are_whole_singapore_days():
    period = make_period(None, date(2026, 10, 1), date(2026, 10, 31), NOW)
    # 1 Oct begins in Singapore at 4pm on 30 Sep, UTC.
    assert period.holds(datetime(2026, 9, 30, 16, 0, tzinfo=timezone.utc))
    assert not period.holds(datetime(2026, 9, 30, 15, 59, tzinfo=timezone.utc))
    assert period.holds(datetime(2026, 10, 31, 15, 59, tzinfo=timezone.utc))
    assert not period.holds(datetime(2026, 10, 31, 16, 0, tzinfo=timezone.utc))
    assert period.label() == {"start": "2026-10-01", "end": "2026-10-31"}


def test_an_end_after_today_stops_today():
    assert make_period(None, date(2026, 12, 1), date(9999, 12, 31), NOW).label()["end"] == "2026-12-30"


@pytest.mark.parametrize("days,start,end", [
    (31, None, None),                                  # not one of the choices
    (None, date(2026, 10, 2), date(2026, 10, 1)),      # back to front
    (None, date(2027, 1, 1), date(2027, 2, 1)),        # not yet here
    (None, date(2026, 10, 1), None),                   # half a range
    (None, None, None),
])
def test_dates_that_cannot_be_used(days, start, end):
    assert make_period(days, start, end, NOW) is None
