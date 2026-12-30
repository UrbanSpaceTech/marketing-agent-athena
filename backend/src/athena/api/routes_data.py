from datetime import timezone

from fastapi import APIRouter, Depends, HTTPException, Response
from sqlalchemy.orm import Session

from athena.ai.images import PLACEHOLDER_PNG_B64
from athena.api import schemas
from athena.api.deps import get_session, get_settings
from athena.config import Settings
from athena.db import models
from athena.images_util import decode_image

router = APIRouter(prefix="/data", tags=["data"])


def _list(session, model, out_cls, limit, offset):
    total = session.query(model).count()
    rows = session.query(model).order_by(model.id).offset(offset).limit(limit).all()
    return schemas.ListResponse(items=[out_cls.model_validate(r) for r in rows], count=total)


@router.get("/own-posts", response_model=schemas.ListResponse[schemas.OwnPostOut],
            summary="List the team's own FB/IG posts with engagement metrics")
def own_posts(limit: int = 50, offset: int = 0, images: bool = True,
              session: Session = Depends(get_session)):
    """Own published posts (Facebook + Instagram) with views, likes, and interactions.
    With images=false the pictures are left out; fetch each from /own-posts/{id}/image."""
    res = _list(session, models.OwnPost, schemas.OwnPostOut, limit, offset)
    for item in res.items:
        item.has_image = item.image_b64 not in ("", PLACEHOLDER_PNG_B64)
        if not images:
            item.image_b64 = ""
    return res


@router.get("/own-posts/{post_id}/image", summary="The picture of one own post")
def own_post_image(post_id: int, session: Session = Depends(get_session)):
    post = session.get(models.OwnPost, post_id)
    image = decode_image(post.image_b64) if post and post.image_b64 else None
    if image is None:
        raise HTTPException(status_code=404, detail="no picture for this post")
    return Response(content=image[0], media_type=image[1],
                    headers={"Cache-Control": "private, max-age=86400",
                             "X-Content-Type-Options": "nosniff"})


@router.get("/last-updated", response_model=schemas.LastUpdatedOut,
            summary="When own posts and reviews were last pulled")
def last_updated(session: Session = Depends(get_session),
                 settings: Settings = Depends(get_settings)):
    source = "zoho_social" if settings.social_provider == "zoho_social" else "meta"
    run = session.get(models.IngestRun, source)
    if run is None:
        return {"updated_at": None}
    at = run.finished_at
    return {"updated_at": at if at.tzinfo else at.replace(tzinfo=timezone.utc)}


@router.get("/review-totals", response_model=schemas.ReviewTotalsOut,
            summary="Google's own average rating and review count")
def review_totals(session: Session = Depends(get_session)):
    """Over all reviews, not just the ones listed. Empty until Zoho Social has been pulled."""
    row = session.get(models.ReviewTotal, "google")
    if row is None:
        return {}
    return {"average_rating": row.average_rating, "total_count": row.total_count}


@router.get("/channel-stats", response_model=schemas.ListResponse[schemas.ChannelStatOut],
            summary="Followers, reach and engagements of each social account")
def channel_stats(session: Session = Depends(get_session)):
    """Empty until Zoho Social has been pulled. See ChannelStat for `days` and `ago`."""
    rows = session.query(models.ChannelStat).all()
    return schemas.ListResponse(items=[schemas.ChannelStatOut.model_validate(r) for r in rows],
                                count=len(rows))


@router.get("/daily-reach", response_model=schemas.ListResponse[schemas.DailyReachOut],
            summary="People reached by each social account, day by day")
def daily_reach(session: Session = Depends(get_session)):
    """The last 90 days. Empty until Zoho Social has been pulled."""
    rows = session.query(models.ChannelReach).order_by(models.ChannelReach.day).all()
    return schemas.ListResponse(items=[schemas.DailyReachOut.model_validate(r) for r in rows],
                                count=len(rows))


@router.get("/post-comments", response_model=schemas.ListResponse[schemas.PostCommentOut],
            summary="List comments on the team's own posts")
def post_comments(limit: int = 50, offset: int = 0, session: Session = Depends(get_session)):
    """Comments left by users on the team's own Facebook and Instagram posts."""
    return _list(session, models.PostComment, schemas.PostCommentOut, limit, offset)


@router.get("/competitor-posts", response_model=schemas.ListResponse[schemas.CompetitorPostOut],
            summary="List competitor public posts")
def competitor_posts(limit: int = 50, offset: int = 0, session: Session = Depends(get_session)):
    """Public posts published by tracked competitor pages, including like and comment counts."""
    return _list(session, models.CompetitorPost, schemas.CompetitorPostOut, limit, offset)


@router.get("/competitor-reviews", response_model=schemas.ListResponse[schemas.CompetitorReviewOut],
            summary="List competitor Google reviews")
def competitor_reviews(limit: int = 50, offset: int = 0, session: Session = Depends(get_session)):
    """Google reviews for tracked competitors (Google Places API), with the place-level
    rating and total review count denormalised onto each row."""
    return _list(session, models.CompetitorReview, schemas.CompetitorReviewOut, limit, offset)


@router.get("/google-reviews", response_model=schemas.ListResponse[schemas.GoogleReviewOut],
            summary="List Google Business reviews")
def google_reviews(limit: int = 50, offset: int = 0, session: Session = Depends(get_session)):
    """Google Business Profile reviews with star ratings and reviewer details."""
    return _list(session, models.GoogleReview, schemas.GoogleReviewOut, limit, offset)


@router.get("/keyword-volumes", response_model=schemas.ListResponse[schemas.KeywordVolumeOut],
            summary="List weekly keyword search volumes")
def keyword_volumes(limit: int = 50, offset: int = 0, session: Session = Depends(get_session)):
    """Weekly search-volume figures per keyword from Google Ads Keyword Planner."""
    return _list(session, models.KeywordVolume, schemas.KeywordVolumeOut, limit, offset)


@router.get("/zoho-chats", response_model=schemas.ListResponse[schemas.ZohoChatOut],
            summary="List ingested customer chat transcripts")
def zoho_chats(limit: int = 50, offset: int = 0, session: Session = Depends(get_session)):
    """Customer chat transcripts ingested from Zoho CRM."""
    return _list(session, models.ZohoChat, schemas.ZohoChatOut, limit, offset)
