"""What the Orchestrator may ask. All figures, posts and people are made up."""
from datetime import datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient

from athena.api import deps, routes_orchestrator
from athena.api.app import create_app
from athena.config import Settings
from athena.db.models import (AiSummary, ChannelStat, Competitor, CompetitorPost, CompetitorReview, GoogleReview,
                              IngestRun, OwnPost, ReviewTotal)

KEY = "k" * 40
NOW = datetime.now(timezone.utc)


@pytest.fixture(autouse=True)
def fresh_limits():
    routes_orchestrator.reset_limits()
    yield
    routes_orchestrator.reset_limits()


def client(session=None, **extra):
    settings = Settings(_env_file=None, **{"orchestrator_api_key": KEY, "social_provider": "zoho_social",
                                           "source_mode": "live", "zoho_social_source_mode": "live", **extra})
    app = create_app(settings)
    app.dependency_overrides[deps.get_settings] = lambda: settings
    app.dependency_overrides[deps.get_session] = lambda: session
    return TestClient(app)


def ask(web, tool, body=None, key=KEY):
    return web.post(f"/orchestrator/{tool}", json=body or {}, headers={"X-Orchestrator-Key": key})


def data(web, tool, body=None):
    reply = ask(web, tool, body)
    assert reply.status_code == 200, reply.text
    return reply.json()["data"]


def post(n, days_ago, *, platform="instagram", comments=0, views=0, likes=0, caption="Our caption"):
    return OwnPost(source_id=f"p{n}", window_date=NOW - timedelta(days=days_ago), platform=platform,
                   content=caption, interactions=comments, views=views, likes=likes,
                   permalink=f"https://example.com/p{n}")


def test_it_is_off_until_a_long_key_is_set():
    assert ask(client(orchestrator_api_key=""), "customer_questions").status_code == 503
    assert ask(client(orchestrator_api_key="short"), "customer_questions", key="short").status_code == 503


def test_a_wrong_key_is_turned_away_and_then_blocked():
    web = client()
    for _ in range(routes_orchestrator.FAIL_MAX):
        assert ask(web, "customer_questions", key="x" * 40).status_code == 401
    assert ask(web, "customer_questions").status_code == 429


def test_only_so_many_questions_a_minute(session):
    web = client(session)
    for _ in range(routes_orchestrator.MAX_PER_MINUTE):
        assert ask(web, "customer_questions").status_code == 200
    assert ask(web, "customer_questions").status_code == 429


def test_unknown_tools_and_bad_questions_are_said_plainly(session):
    web = client(session)
    assert ask(web, "delete_everything").status_code == 404
    assert ask(web, "social_summary", {"days": 12}).status_code == 422
    assert ask(web, "social_summary", {"period": 7}).status_code == 422
    assert ask(web, "saved_summary", {"page": "chats"}).status_code == 422
    assert ask(web, "top_posts", {"channel": "tiktok"}).status_code == 422


def test_social_figures_add_up_as_on_the_screen(session):
    session.add_all([
        ChannelStat(network="instagram", days=30, ago=0, followers=100, reach=40, new_followers=3, engagements=9),
        ChannelStat(network="instagram", days=30, ago=1, reach=20, new_followers=1, engagements=4),
        ChannelStat(network="linkedin", days=30, ago=0, followers=50, reach=10),
        ChannelStat(network="linkedin_profile", days=30, ago=0, followers=5, reach=2),
        IngestRun(source="zoho_social", finished_at=NOW),
        post(1, 2, likes=4, comments=1), post(2, 3, platform="linkedin"), post(3, 40)])
    session.commit()

    out = data(client(session), "social_summary")

    assert out["total"]["reach"] == {"now": 52, "before": 20}
    assert out["total"]["posts_published"] == {"now": 2, "before": 1}
    channels = {c["channel"]: c for c in out["channels"]}
    assert channels["linkedin"]["reach"] == 12 and channels["linkedin"]["followers"] == 55
    assert channels["instagram"]["likes"] == 4 and channels["instagram"]["posts"] == 1
    assert channels["facebook"]["reach"] is None      # not known is not nought
    assert out["last_pulled"] == NOW.date().isoformat()
    assert "sample_data" not in out


def test_sample_figures_say_they_are_samples(session):
    out = data(client(session, source_mode="fixture"), "social_summary")
    assert out["sample_data"] is True


def test_best_posts_first(session):
    session.add_all([post(1, 2, views=900), post(2, 3, comments=2, caption="word " * 100),
                     post(3, 4, platform="facebook", comments=1), post(4, 60, comments=9)])
    session.commit()
    web = client(session)

    posts = data(web, "top_posts")["posts"]

    assert [p["link"][-2:] for p in posts] == ["p2", "p3", "p1"]
    assert len(posts[0]["caption"]) <= 150
    assert [p["channel"] for p in data(web, "top_posts", {"channel": "facebook"})["posts"]] == ["facebook"]


def test_reviews_are_counted_without_their_words_or_writers(session):
    session.add(ReviewTotal(source="google", average_rating=4.66, total_count=83))
    session.add_all([GoogleReview(source_id=f"r{n}", window_date=NOW - timedelta(days=n), star_rating=stars,
                                  comment="SECRET words", reviewer="Ada Example")
                     for n, stars in ((2, 5), (3, 2), (90, 5))])
    session.commit()

    reply = ask(client(session), "google_reviews")

    out = reply.json()["data"]
    assert (out["rating"], out["total_reviews"], out["new_reviews"]) == (4.7, 83, 2)
    assert out["new_by_stars"] == {"5": 1, "2": 1}
    assert "SECRET" not in reply.text and "Ada" not in reply.text


def test_competitors_match_the_table_on_the_screen(session):
    session.add(ReviewTotal(source="google", average_rating=4.7, total_count=83))
    session.add_all([
        CompetitorReview(source_id="c1", competitor="StorHub", window_date=NOW - timedelta(days=50),
                         star_rating=5, comment="SECRET", reviewer="Bo", place_rating=4.8,
                         place_review_count=816),
        CompetitorPost(source_id="i1", competitor="StorHub", platform="instagram", text="theirs",
                       window_date=NOW - timedelta(days=5)),
        # Some posts are saved under the page's handle, which is the competitor's saved ID.
        Competitor(name="StorHub", platform="instagram", external_id="storhub.handle"),
        CompetitorPost(source_id="i2", competitor="storhub.handle", platform="instagram", text="theirs",
                       window_date=NOW - timedelta(days=6))])
    session.commit()

    reply = ask(client(session), "competitors")
    out = reply.json()["data"]

    theirs = {c["name"]: c for c in out["competitors"]}
    assert theirs["StorHub"]["google_rating"] == 4.8 and theirs["StorHub"]["google_reviews"] == 816
    assert theirs["StorHub"]["instagram_posts_last_4_weeks"] == 2
    assert theirs["Extra Space Asia"]["google_rating"] is None
    assert out["us"]["google_reviews"] == 83
    assert "SECRET" not in reply.text


def test_saved_summaries_come_with_their_date_and_nothing_is_made(session):
    web = client(session)
    assert data(web, "customer_questions")["saved"] is False
    session.add(AiSummary(key="chats", created_at=NOW, content={
        "headline": "People ask about price.", "days": 90, "chats": 12, "channels": {"WhatsApp": 12},
        "left_out": [], "questions": [{"text": "How much?", "chats": 5}], "looking_for": []}))
    session.add(AiSummary(key="home", created_at=NOW, content={
        "headline": "A quiet month.", "points": ["Reach rose."], "next_step": "Post more."}))
    session.commit()

    chats = data(web, "customer_questions")
    home = data(web, "saved_summary", {"page": "home"})

    assert chats["covers"] == "the last 90 days" and chats["questions"] == [{"text": "How much?", "chats": 5}]
    assert chats["made_on"] == NOW.date().isoformat()
    assert home["headline"] == "A quiet month." and home["next_step"] == "Post more."
    assert data(web, "saved_summary", {"page": "competitors"})["saved"] is False


def test_website_figures_leave_out_the_daily_lines(session):
    out = data(client(session, source_mode="fixture"), "website_search", {"days": 7})
    assert out["sample_data"] is True
    assert out["search"]["totals"]["clicks"] >= 0 and "daily" not in out["search"]
    assert len(out["search"]["top_queries"]) <= 10
    assert out["visits"]["totals"]["visitors"] >= 0
