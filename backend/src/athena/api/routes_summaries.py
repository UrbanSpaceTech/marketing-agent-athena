from typing import Literal

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from athena.ai.llm import LLMError
from athena.api import schemas
from athena.api.deps import ai_limits, get_llm, get_session
from athena.features import summaries

router = APIRouter(prefix="/summaries", tags=["summaries"])

Key = Literal["home", "competitors"]


@router.get("/{key}", response_model=schemas.SummaryOut,
            summary="The last saved summary (no AI)")
def saved_summary(key: Key, session: Session = Depends(get_session)):
    """What was made last, and when. Opening a page only ever calls this."""
    return summaries.read(session, key)


@router.post("/{key}", response_model=schemas.SummaryOut, dependencies=[ai_limits("summary")],
             summary="Make a new summary with AI and save it")
def make_summary(key: Key, session: Session = Depends(get_session), llm=Depends(get_llm)):
    try:
        return summaries.make(session, llm, key)
    except LLMError as exc:   # its message names no key, prompt or reply
        raise HTTPException(status_code=502, detail=str(exc)) from None
