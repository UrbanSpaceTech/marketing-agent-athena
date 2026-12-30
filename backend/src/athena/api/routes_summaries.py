from typing import Literal

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from athena.ai.llm import LLMError
from athena.api import schemas
from athena.api.routes_chats import asked_period
from athena.api.deps import ai_limits, get_llm, get_session, get_settings
from athena.config import Settings
from athena.features import chat_research, summaries
from athena.features.period import Period

router = APIRouter(prefix="/summaries", tags=["summaries"])

Key = Literal["home", "competitors", "chats"]


@router.get("/{key}", response_model=schemas.SummaryOut,
            summary="The last saved summary (no AI)")
def saved_summary(key: Key, session: Session = Depends(get_session)):
    """What was made last, and when. Opening a page only ever calls this."""
    return summaries.read(session, key)


@router.post("/{key}", response_model=schemas.SummaryOut, dependencies=[ai_limits("summary")],
             summary="Make a new summary with AI and save it")
def make_summary(key: Key, session: Session = Depends(get_session), llm=Depends(get_llm),
                 settings: Settings = Depends(get_settings),
                 period: Period | None = Depends(asked_period)):
    """`days` or `start` and `end` pick the period for `chats`; the last 30 days without them."""
    try:
        if key == "chats":   # read from the chat sources, not from the app's own tables
            return chat_research.make(session, llm, settings, period=period)
        return summaries.make(session, llm, key)
    except (LLMError, chat_research.ChatsUnreadable) as exc:   # names no key, prompt or reply
        raise HTTPException(status_code=502, detail=str(exc)) from None
