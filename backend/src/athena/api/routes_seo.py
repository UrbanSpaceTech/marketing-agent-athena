from datetime import date

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from athena.api import schemas
from athena.api.deps import get_session, get_settings
from athena.config import Settings
from athena.features import seo

router = APIRouter(prefix="/seo", tags=["seo"])


@router.get("/report", response_model=schemas.SeoReportOut,
            summary="Google search and website figures for a period (no AI)")
def seo_report(days: int = 28, start: date | None = None, end: date | None = None,
               session: Session = Depends(get_session),
               settings: Settings = Depends(get_settings)):
    """Either the last 7, 28 or 90 `days`, or any `start` and `end` in the last 16 months.
    Read from Google and kept for ten minutes."""
    period = None
    if start and end:
        period = seo.make_range(start, end, seo.today())
    elif not start and not end and days in seo.RANGES:
        period = seo.make_period(days, seo.today())
    if period is None:
        raise HTTPException(status_code=422, detail="These dates cannot be used.")
    return seo.report(settings, period, seo.load_keywords(session))


@router.put("/keywords", response_model=schemas.SeoKeywords,
            summary="Replace the list of target keywords")
def save_seo_keywords(body: schemas.SeoKeywords, session: Session = Depends(get_session)):
    words = seo.clean_keywords(body.keywords)
    if words is None:
        raise HTTPException(status_code=422, detail=(
            f"Use up to {seo.MAX_KEYWORDS} keywords, "
            f"{seo.MAX_KEYWORD_LENGTH} letters each at most."))
    seo.save_keywords(session, words)
    return {"keywords": words}
