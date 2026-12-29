"""Spending and rate limits for the AI features, the same as the Sales agent's.

- A shared daily token budget (DAILY_TOKEN_LIMIT), reset at midnight Singapore time.
- At most AI_MAX_REQUESTS requests per AI_WINDOW_SECONDS for each AI feature.

Both are checked before a request starts. Its real token count is only known afterwards, so the
request that crosses the daily limit still completes and the next one is refused.

In memory, like Sales: the counts start again when the backend restarts.
"""
import threading
import time
from datetime import datetime, timedelta, timezone

SINGAPORE = timezone(timedelta(hours=8))  # no daylight saving, so no time-zone database needed

AI_WINDOW_SECONDS = 60
AI_MAX_REQUESTS = 20

_lock = threading.Lock()
_tokens_by_day: dict[str, int] = {}
_requests: dict[str, list[float]] = {}


class LimitExceeded(Exception):
    """A limit was reached. The message is safe to show the user as it is."""


def _today() -> str:
    return datetime.now(SINGAPORE).date().isoformat()


def tokens_used_today() -> int:
    return _tokens_by_day.get(_today(), 0)


def record_usage(tokens: int) -> None:
    with _lock:
        day = _today()
        _tokens_by_day[day] = _tokens_by_day.get(day, 0) + tokens


def check_daily_budget(limit: int) -> None:
    used = tokens_used_today()
    if used >= limit:
        raise LimitExceeded(
            f"Daily AI limit reached ({used:,}/{limit:,} tokens used today). "
            "Try again after midnight (Singapore time).")


def check_rate_limit(feature: str) -> None:
    with _lock:
        now = time.monotonic()
        recent = [t for t in _requests.get(feature, []) if now - t < AI_WINDOW_SECONDS]
        if len(recent) >= AI_MAX_REQUESTS:
            raise LimitExceeded(
                f"Too many requests: at most {AI_MAX_REQUESTS} per {AI_WINDOW_SECONDS} seconds. "
                "Try again shortly.")
        recent.append(now)
        _requests[feature] = recent


def reset() -> None:
    """Forget every count. For tests."""
    with _lock:
        _tokens_by_day.clear()
        _requests.clear()
