from collections.abc import Callable, Iterator

from fastapi import Depends
from sqlalchemy.orm import Session

from athena.ai import limits
from athena.config import Settings
from athena.db.base import make_session_factory


def get_settings() -> Settings:
    return Settings()


def get_session_factory() -> Callable[[], Session]:
    return make_session_factory()


def get_session(factory: Callable[[], Session] = Depends(get_session_factory)) -> Iterator[Session]:
    session = factory()
    try:
        yield session
    finally:
        session.close()


def get_llm(settings: Settings = Depends(get_settings)):
    from athena.ai.llm import get_llm as _get_llm
    return _get_llm(settings)


def ai_limits(feature: str):
    """Refuses a request to an AI feature that is over the rate limit or the daily token budget.
    Checked once, before any work, so a request that has started always finishes."""
    def _check(settings: Settings = Depends(get_settings)) -> None:
        limits.check_rate_limit(feature)
        limits.check_daily_budget(settings.daily_token_limit)
    return Depends(_check)


def get_image_client(settings: Settings = Depends(get_settings)):
    from athena.ai.images import get_image_client as _f
    return _f(settings)


def get_canva_client(settings: Settings = Depends(get_settings),
                     factory: Callable[[], Session] = Depends(get_session_factory)):
    from athena.integrations.canva import get_canva_client as _f
    return _f(settings, factory)
