"""The stretch of time chats are looked at: the last so many days, or the user's own dates.

Days are Singapore days.
"""
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta

from athena.ai.limits import SINGAPORE

PRESETS = (30, 90, 365)


@dataclass(frozen=True)
class Period:
    since: datetime
    until: datetime             # the first moment after it
    days: int | None = None
    start: date | None = None
    end: date | None = None

    def holds(self, at: datetime) -> bool:
        return self.since <= at < self.until

    def label(self) -> dict:
        """How it was asked for, to save beside a summary."""
        if self.days:
            return {"days": self.days}
        return {"start": self.start.isoformat(), "end": self.end.isoformat()}


def make_period(days: int | None, start: date | None, end: date | None,
                now: datetime) -> Period | None:
    """One of the PRESETS, or two dates. None if they cannot be used."""
    if start and end:
        today = now.astimezone(SINGAPORE).date()
        end = min(end, today)
        if start > end:
            return None
        midnight = time(tzinfo=SINGAPORE)
        return Period(datetime.combine(start, midnight),
                      datetime.combine(end + timedelta(days=1), midnight), start=start, end=end)
    if start or end or days not in PRESETS:
        return None
    # A day of room at the top: a message can arrive while this is being read.
    return Period(now - timedelta(days=days), now + timedelta(days=1), days=days)
