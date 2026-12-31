"""What the Copilot Studio Orchestrator may ask the marketing agent.

A fixed menu of read-only questions, not a model: each tool below reads what the app already
holds and returns named fields, so only what is written here can leave. Nothing in this file
writes, sends, loads data from outside or calls Claude. The one outside read is Google's
website figures, as the SEO tab does when it is opened.

Never returned: chats or DMs, comments, review text, or the name of anyone who wrote one. The
saved AI summaries go out as they appear on the screen.

The figures are worked out the way the dashboard works them out, so both give the same number.
"""
from datetime import datetime, timedelta, timezone
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.orm import Session

from athena.config import Settings
from athena.db.models import (ChannelStat, Competitor, CompetitorPost, CompetitorReview,
                              GoogleReview, IngestRun, OwnPost, ReviewTotal)
from athena.features import seo, summaries

PLATFORMS = ("instagram", "facebook", "linkedin")
# LinkedIn has a company page and a personal profile, counted together as on the screen.
ACCOUNTS = {"linkedin": ("linkedin", "linkedin_profile")}
WEEKS = 4          # competitors' Instagram posts are counted over this many, as on the screen
CAPTION = 150      # characters of each of our own captions
ROWS = 10          # of each list of website figures


class Args(BaseModel):
    model_config = ConfigDict(extra="forbid")


class NoArgs(Args):
    pass


class SummaryArgs(Args):
    days: Literal[7, 30] = 30       # the periods Zoho's figures are kept for


class PostArgs(Args):
    days: int = Field(30, ge=1, le=365)
    channel: Literal["instagram", "facebook", "linkedin"] | None = None


class ReviewArgs(Args):
    days: int = Field(30, ge=1, le=365)


class WebsiteArgs(Args):
    days: Literal[7, 28, 90] = 28


class PageArgs(Args):
    page: Literal["home", "competitors"] = "home"


def _aware(at: datetime) -> datetime:
    return at if at.tzinfo else at.replace(tzinfo=timezone.utc)


def _since(rows: list, days: int, now: datetime) -> list:
    edge = now - timedelta(days=days)
    return [r for r in rows if _aware(r.window_date) >= edge]


def _sampled(settings: Settings, source: str) -> dict:
    """Says so when the figures are made-up samples, so they are never reported as real."""
    return {"sample_data": True} if settings.source_mode_for(source) != "live" else {}


def _social_source(settings: Settings) -> str:
    return "zoho_social" if settings.social_provider == "zoho_social" else "meta"


def _pulled(session: Session, settings: Settings) -> dict:
    """When our own figures were last pulled, so that old ones are not reported as today's."""
    run = session.get(IngestRun, _social_source(settings))
    return {"last_pulled": run.finished_at.date().isoformat()} if run else {}


def _add(values) -> int | None:
    """None when nothing reports the figure, which is not the same as nought."""
    found = [v for v in values if v is not None]
    return sum(found) if found else None


def social_summary(session: Session, settings: Settings, args: SummaryArgs, now: datetime) -> dict:
    stats = session.query(ChannelStat).all()
    posts = session.query(OwnPost).all()
    recent = _since(posts, args.days, now)
    before = len(_since(posts, args.days * 2, now)) - len(recent)

    def figure(field: str, ago: int, days: int = args.days, networks=None) -> int | None:
        return _add(getattr(r, field) for r in stats
                    if r.days == days and r.ago == ago
                    and (networks is None or r.network in networks))

    total = {name: {"now": figure(name, 0), "before": figure(name, 1)}
             for name in ("reach", "new_followers", "engagements")}
    total["posts_published"] = {"now": len(recent), "before": before}

    channels = []
    for platform in PLATFORMS:
        accounts = ACCOUNTS.get(platform, (platform,))
        mine = [p for p in recent if p.platform == platform]
        row = {
            "channel": platform,
            "followers": figure("followers", 0, 30, accounts),
            "reach": figure("reach", 0, networks=accounts),
            "new_followers": figure("new_followers", 0, networks=accounts),
            "engagements": figure("engagements", 0, networks=accounts),
            "posts": len(mine),
            "likes": sum(p.likes for p in mine),
            "comments": sum(p.interactions for p in mine),
        }
        if any(p.platform == platform and p.views > 0 for p in posts):
            row["video_views" if platform == "facebook" else "views"] = sum(p.views for p in mine)
        channels.append(row)
    return {"days": args.days, "compared_with": f"the {args.days} days before",
            "total": total, "channels": channels, **_pulled(session, settings),
            **_sampled(settings, _social_source(settings))}


def top_posts(session: Session, settings: Settings, args: PostArgs, now: datetime) -> dict:
    query = session.query(OwnPost)
    if args.channel:
        query = query.filter(OwnPost.platform == args.channel)
    recent = _since(query.all(), args.days, now)
    # The same order as the "Top post" on Home: most comments, then views, likes and date.
    best = sorted(recent, key=lambda p: (p.interactions, p.views, p.likes, _aware(p.window_date)),
                  reverse=True)[:5]
    return {
        "days": args.days,
        "posts_published": len(recent),
        "posts": [{"channel": p.platform, "date": p.window_date.date().isoformat(),
                   "caption": " ".join((p.title or p.content or "").split())[:CAPTION],
                   "comments": p.interactions, "likes": p.likes, "views": p.views,
                   "link": p.permalink} for p in best],
        **_pulled(session, settings),
        **_sampled(settings, _social_source(settings)),
    }


def _our_rating(session: Session) -> dict:
    """Google's own figures; before they have been pulled, only the latest reviews are to hand."""
    totals = session.get(ReviewTotal, "google")
    if totals and totals.total_count:
        return {"rating": round(totals.average_rating, 1), "total_reviews": totals.total_count}
    latest = session.query(GoogleReview).order_by(GoogleReview.window_date.desc()).limit(20).all()
    if not latest:
        return {"rating": None, "total_reviews": None}
    return {"rating": round(sum(r.star_rating for r in latest) / len(latest), 1),
            "total_reviews": None, "rating_from": f"the latest {len(latest)} reviews only"}


def google_reviews(session: Session, settings: Settings, args: ReviewArgs, now: datetime) -> dict:
    reviews = session.query(GoogleReview).order_by(GoogleReview.window_date.desc()).all()
    new = _since(reviews, args.days, now)
    stars = [r.star_rating for r in new]
    return {
        **_our_rating(session),
        "days": args.days,
        "new_reviews": len(new),
        "new_by_stars": {str(n): stars.count(n) for n in (5, 4, 3, 2, 1) if n in stars},
        "newest_review_date": reviews[0].window_date.date().isoformat() if reviews else None,
        **_pulled(session, settings),
        **_sampled(settings, _social_source(settings)),
    }


def competitors(session: Session, settings: Settings, args: NoArgs, now: datetime) -> dict:
    rows = session.query(Competitor).filter(Competitor.enabled.is_(True)).order_by(Competitor.id).all()
    theirs, sampled = [], False
    for name in dict.fromkeys(c.name for c in rows):
        review = (session.query(CompetitorReview).filter(CompetitorReview.competitor == name)
                  .order_by(CompetitorReview.window_date.desc()).first())
        # Posts may be saved under the page's handle (the saved ID), as the screen allows for.
        aliases = {name} | {c.external_id for c in rows if c.name == name and c.external_id}
        posts = (session.query(CompetitorPost)
                 .filter(CompetitorPost.competitor.in_(aliases), CompetitorPost.platform == "instagram")
                 .all())
        rated = bool(review and review.place_rating)
        sampled = sampled or (rated and bool(_sampled(settings, "google_places"))) \
            or (bool(posts) and bool(_sampled(settings, "meta")))
        theirs.append({
            "name": name,
            # None means not loaded. A competitor's Google figures are for one branch.
            "google_rating": round(review.place_rating, 1) if rated else None,
            "google_reviews": review.place_review_count if rated else None,
            "instagram_posts_last_4_weeks": len(_since(posts, WEEKS * 7, now)) if posts else None,
        })

    ours = _our_rating(session)
    instagram = session.query(OwnPost).filter(OwnPost.platform == "instagram").all()
    return {
        "us": {"google_rating": ours["rating"], "google_reviews": ours["total_reviews"],
               "instagram_posts_last_4_weeks": len(_since(instagram, WEEKS * 7, now))
               if instagram else None},
        "competitors": theirs,
        "note": "A competitor's Google figures are for one branch.",
        **({"sample_data": True} if sampled else {}),
    }


def website_search(session: Session, settings: Settings, args: WebsiteArgs, now: datetime) -> dict:
    report = seo.report(settings, seo.make_period(args.days, seo.today()),
                        seo.load_keywords(session))
    period = report["period"]
    out = {"from": period["start"].isoformat(), "to": period["end"].isoformat(),
           "compared_with": f"{period['prev_start'].isoformat()} to {period['prev_end'].isoformat()}"
           if period["compare"] else None}
    search, visits = report["search"], report["visits"]
    for name, source in (("search", search), ("visits", visits)):
        if source["status"] in ("off", "error"):
            out[name] = {"status": "not available"}
    if "data" in search:
        data = search["data"]
        out["search"] = {
            "totals": data["totals"], "before": data["prev"] if period["compare"] else None,
            "top_queries": data["queries"][:ROWS], "top_pages": data["pages"][:ROWS],
            "tracked_keywords": data["keywords"], "near_page_one": data["near_page_one"][:ROWS],
        }
    if "data" in visits:
        data = visits["data"]
        out["visits"] = {
            "totals": data["totals"], "before": data["prev"] if period["compare"] else None,
            "channels": data["channels"][:ROWS], "contact_clicks": data["contacts"][:ROWS],
        }
    if "fixture" in (search["status"], visits["status"]):
        out["sample_data"] = True
    return out


def _saved(session: Session, key: str) -> tuple[dict | None, dict]:
    row = summaries.read(session, key)
    if row["content"] is None:
        return None, {"saved": False,
                      "note": "No summary has been made yet. Someone has to press Summarise "
                              "in the marketing app first."}
    return row["content"], {"saved": True, "made_on": row["created_at"].date().isoformat()}


def customer_questions(session: Session, settings: Settings, args: NoArgs, now: datetime) -> dict:
    content, out = _saved(session, "chats")
    if content is None:
        return out
    covers = (f"the last {content['days']} days" if content.get("days")
              else f"{content.get('start')} to {content.get('end')}")
    return {**out, "covers": covers,
            **{key: content.get(key) for key in
               ("headline", "questions", "looking_for", "chats", "channels", "left_out")}}


def saved_summary(session: Session, settings: Settings, args: PageArgs, now: datetime) -> dict:
    content, out = _saved(session, args.page)
    return out if content is None else {**out, "page": args.page, **content}


# tool name -> (what it may be asked with, what answers it)
TOOLS = {
    "social_summary": (SummaryArgs, social_summary),
    "top_posts": (PostArgs, top_posts),
    "google_reviews": (ReviewArgs, google_reviews),
    "competitors": (NoArgs, competitors),
    "website_search": (WebsiteArgs, website_search),
    "customer_questions": (NoArgs, customer_questions),
    "saved_summary": (PageArgs, saved_summary),
}
