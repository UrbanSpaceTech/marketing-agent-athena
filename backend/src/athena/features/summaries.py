"""The two summaries made when someone presses a button: Home and Competitors.

Claude is called only by `make`. Its answer is saved, so everyone sees the same one until
somebody makes it again. All figures are worked out here; Claude only puts them into words.
"""
from datetime import datetime, timedelta, timezone

from sqlalchemy.orm import Session

from athena.ai.agents import resolve_agent_prompt
from athena.ai.llm import LLMClient
from athena.ai.schemas import CompetitorInsights, HomeSummary
from athena.db.models import (AiSummary, ChannelStat, Competitor, CompetitorPost, CompetitorReview,
                              GoogleReview, OwnPost, PostComment, ReviewTotal)

DAYS = 30           # Home's window, as on the screen
WEEKS = 4           # posts a week are averaged over this many, as on the screen
TEXT_LIMIT = 300    # of each caption, comment or review, so the prompt stays small


def _aware(at: datetime) -> datetime:
    return at if at.tzinfo else at.replace(tzinfo=timezone.utc)


def _short(text: str) -> str:
    return " ".join((text or "").split())[:TEXT_LIMIT]


def _day(at: datetime) -> str:
    return at.strftime("%d %b %Y")


def home_context(session: Session, now: datetime) -> str | None:
    since, before = now - timedelta(days=DAYS), now - timedelta(days=DAYS * 2)
    stats = session.query(ChannelStat).filter(ChannelStat.days == DAYS).all()
    posts = session.query(OwnPost).filter(OwnPost.window_date >= before).all()
    recent = [p for p in posts if _aware(p.window_date) >= since]
    if not stats and not recent:
        return None

    def total(ago: int, field: str) -> str:
        values = [getattr(r, field) for r in stats if r.ago == ago and getattr(r, field) is not None]
        return str(sum(values)) if values else "not known"

    lines = [f"The last {DAYS} days, against the {DAYS} days before."]
    lines += [f"{label}: {total(0, field)} (before: {total(1, field)})"
              for label, field in (("Reach", "reach"), ("New followers", "new_followers"),
                                   ("Engagements", "engagements"))]
    lines.append(f"Posts published: {len(recent)} (before: {len(posts) - len(recent)})")

    if recent:
        top = max(recent, key=lambda p: (p.interactions, p.views, p.likes, _aware(p.window_date)))
        lines.append(f"Top post ({top.platform}, {_day(top.window_date)}): \"{_short(top.content)}\" "
                     f"- {top.views} views, {top.likes} likes, {top.interactions} comments")

    ids = [p.source_id for p in recent]
    comments = (session.query(PostComment).filter(PostComment.post_source_id.in_(ids))
                .order_by(PostComment.window_date.desc()).limit(40).all()) if ids else []
    lines.append(f"\nComments on these posts ({len(comments)}):")
    lines += [f"- {_short(c.text)}" for c in comments] or ["- none"]

    totals = session.get(ReviewTotal, "google")
    reviews = session.query(GoogleReview).order_by(GoogleReview.window_date.desc()).limit(20).all()
    new = [r for r in reviews if _aware(r.window_date) >= since]
    lines.append("")
    if totals:
        lines.append(f"Google rating: {totals.average_rating:.1f} from {totals.total_count} reviews in all.")
    lines.append(f"New Google reviews in these {DAYS} days: {len(new)}")
    lines += [f"- {r.star_rating} stars: {_short(r.comment)}" for r in new]
    if reviews and not new:
        lines.append(f"The newest review is dated {_day(reviews[0].window_date)}.")
    return "\n".join(lines)


def competitor_context(session: Session, now: datetime) -> str | None:
    rows = session.query(Competitor).filter(Competitor.enabled.is_(True)).order_by(Competitor.id).all()
    names = list(dict.fromkeys(c.name for c in rows))
    since = now - timedelta(weeks=WEEKS)

    def weekly(posts) -> str:
        count = sum(1 for p in posts if _aware(p.window_date) >= since)
        # Halves round up, as on the screen: one post in four weeks is 0.3, not Python's 0.2.
        return f"{int(count * 10 / WEEKS + 0.5) / 10:.1f}"

    theirs, found = [], False
    for name in names:
        # Posts carry the page's handle, which may be the saved ID and not the display name.
        aliases = {name} | {c.external_id for c in rows if c.name == name and c.external_id}
        posts = (session.query(CompetitorPost)
                 .filter(CompetitorPost.competitor.in_(aliases), CompetitorPost.platform == "instagram")
                 .order_by(CompetitorPost.window_date.desc()).limit(50).all())
        reviews = (session.query(CompetitorReview).filter(CompetitorReview.competitor == name)
                   .order_by(CompetitorReview.window_date.desc()).limit(5).all())
        found = found or bool(posts or reviews)

        lines = [f"\n## {name}"]
        if reviews and reviews[0].place_review_count:
            lines.append(f"Google, one branch: {reviews[0].place_rating:.1f} from "
                         f"{reviews[0].place_review_count} reviews.")
        if posts:
            lines.append(f"Instagram posts a week: {weekly(posts)}")
            lines += [f"- {_day(p.window_date)}: \"{_short(p.text)}\" ({p.like_count} likes, "
                      f"{p.comment_count} comments)" for p in posts[:8]]
        if reviews:
            lines.append("Recent Google reviews:")
            lines += [f"- {r.star_rating} stars: {_short(r.comment)}" for r in reviews]
        theirs += lines
    if not found:
        return None

    ours = ["## UrbanSpace (us)"]
    totals = session.get(ReviewTotal, "google")
    if totals:
        ours.append(f"Google: {totals.average_rating:.1f} from {totals.total_count} reviews.")
    mine = (session.query(OwnPost).filter(OwnPost.platform == "instagram")
            .order_by(OwnPost.window_date.desc()).limit(50).all())
    if mine:
        ours.append(f"Instagram posts a week: {weekly(mine)}")
        ours += [f"- {_day(p.window_date)}: \"{_short(p.content)}\" ({p.likes} likes, "
                 f"{p.interactions} comments)" for p in mine[:8]]
    # As many of our reviews as theirs, so the two are compared fairly. No reviewer names.
    reviews = session.query(GoogleReview).order_by(GoogleReview.window_date.desc()).limit(5).all()
    if reviews:
        ours.append("Recent Google reviews:")
        ours += [f"- {r.star_rating} stars: {_short(r.comment)}" for r in reviews]
    return "\n".join(ours + theirs)


# key -> (what to send, whose instructions, the shape of the answer)
KINDS = {
    "home": (home_context, "home_summary", HomeSummary),
    "competitors": (competitor_context, "competitor_summary", CompetitorInsights),
}


def read(session: Session, key: str) -> dict:
    """The saved summary, if there is one. Never calls Claude."""
    row = session.get(AiSummary, key)
    if row is None:
        return {"content": None, "created_at": None}
    return {"content": row.content, "created_at": _aware(row.created_at)}


def make(session: Session, llm: LLMClient, key: str, now: datetime | None = None) -> dict:
    """Ask Claude for a new summary and save it over the last one."""
    now = now or datetime.now(timezone.utc)
    build, agent, schema = KINDS[key]
    context = build(session, now)
    if context is None:
        # Given nothing, Claude would make something up, so it is not asked.
        return {**read(session, key), "has_data": False}
    result = llm.structured(system=resolve_agent_prompt(session, agent), user=context, schema=schema)
    session.merge(AiSummary(key=key, content=result.model_dump(), created_at=now))
    session.commit()
    return {"content": result.model_dump(), "created_at": now}
