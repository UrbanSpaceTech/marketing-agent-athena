from datetime import datetime, timedelta, timezone

from fastapi.testclient import TestClient

from athena.ai.llm import LLMError, default_fake_llm
from athena.ai.schemas import CompetitorInsights, HomeSummary
from athena.api import deps
from athena.api.app import create_app
from athena.db.models import (AgentDefinition, AiSummary, ChannelStat, CompetitorPost,
                              CompetitorReview, GoogleReview, OwnPost, ReviewTotal)
from athena.db.seed import seed_defaults
from athena.features import summaries

NOW = datetime(2026, 7, 30, tzinfo=timezone.utc)


class Recorder:
    """The fake client, keeping what it was asked."""

    def __init__(self):
        self.calls = []

    def structured(self, system, user, schema):
        self.calls.append((system, user, schema))
        return default_fake_llm().structured(system, user, schema)


def _own(source_id, days_old, platform="instagram", **fields):
    values = {"title": "", "content": "our post", "views": 0, "likes": 0, "interactions": 0}
    return OwnPost(source_id=source_id, platform=platform,
                   window_date=NOW - timedelta(days=days_old), **{**values, **fields})


def _home_data(session):
    session.add_all([
        ChannelStat(network="instagram", days=30, ago=0, reach=400, new_followers=3, engagements=2),
        ChannelStat(network="facebook", days=30, ago=0, reach=39, new_followers=1, engagements=1),
        ChannelStat(network="instagram", days=30, ago=1, reach=274, new_followers=4, engagements=16),
        _own("a", 2, views=50), _own("b", 40),
        GoogleReview(source_id="g1", star_rating=5, comment="great", reviewer="Private Name",
                     window_date=NOW - timedelta(days=90)),
        ReviewTotal(source="google", average_rating=4.7, total_count=83),
    ])
    session.commit()


def test_home_summary_is_sent_the_page_figures_and_saved(session):
    _home_data(session)
    llm = Recorder()

    out = summaries.make(session, llm, "home", now=NOW)

    (system, user, schema), = llm.calls
    assert schema is HomeSummary and "last 30 days" in system
    assert "Reach: 439 (before: 274)" in user
    assert "Posts published: 1 (before: 1)" in user
    assert "4.7 from 83 reviews" in user
    assert "Private Name" not in user           # reviewer names are not sent
    assert out["content"]["headline"] and out["created_at"] == NOW
    assert summaries.read(session, "home")["content"] == out["content"]


def test_making_again_replaces_the_saved_one(session):
    _home_data(session)
    summaries.make(session, Recorder(), "home", now=NOW)
    later = NOW + timedelta(hours=1)
    summaries.make(session, Recorder(), "home", now=later)

    assert session.query(AiSummary).count() == 1
    assert summaries.read(session, "home")["created_at"] == later


def test_one_competitor_call_covers_every_competitor(session):
    session.add_all([
        CompetitorPost(source_id="c1", competitor="extraspaceasia", platform="instagram",
                       text="extra post", window_date=NOW - timedelta(days=3)),
        CompetitorPost(source_id="c2", competitor="StorHub", platform="facebook",
                       text="facebook only", window_date=NOW - timedelta(days=3)),
        CompetitorReview(source_id="r1", competitor="StorHub", star_rating=4, comment="tidy",
                         reviewer="Someone", place_rating=4.8, place_review_count=816,
                         window_date=NOW - timedelta(days=9)),
        _own("a", 2), _own("b", 2, platform="facebook", content="our facebook copy"),
        GoogleReview(source_id="g1", star_rating=5, comment="our staff helped", reviewer="Private Name",
                     window_date=NOW - timedelta(days=20)),
    ])
    session.commit()
    llm = Recorder()

    summaries.make(session, llm, "competitors", now=NOW)

    (_, user, schema), = llm.calls
    assert schema is CompetitorInsights
    assert "extra post" in user and "4.8 from 816 reviews" in user
    assert "facebook only" not in user and "our facebook copy" not in user
    assert "Instagram posts a week: 0.3" in user          # rounded as the screen rounds it
    assert "our staff helped" in user.split("## StorHub")[0]        # our own reviews, under us
    assert "Private Name" not in user and "Someone" not in user


def test_nothing_to_summarise_means_no_call(session):
    llm = Recorder()
    for key in ("home", "competitors"):
        assert summaries.make(session, llm, key, now=NOW)["has_data"] is False
    assert llm.calls == [] and session.query(AiSummary).count() == 0


def _client(session, llm):
    app = create_app()
    app.dependency_overrides[deps.get_session] = lambda: session
    app.dependency_overrides[deps.get_llm] = lambda: llm
    return TestClient(app)


def test_reading_never_calls_ai_and_posting_does(session):
    _home_data(session)
    llm = Recorder()
    client = _client(session, llm)

    assert client.get("/summaries/home").json()["content"] is None
    assert llm.calls == []
    made = client.post("/summaries/home").json()
    assert made["content"]["headline"] and len(llm.calls) == 1
    assert client.get("/summaries/home").json()["content"] == made["content"]
    assert len(llm.calls) == 1
    assert client.get("/summaries/nonsense").status_code == 422


def test_a_failed_call_keeps_the_last_summary(session):
    _home_data(session)
    summaries.make(session, Recorder(), "home", now=NOW)

    class Broken:
        def structured(self, system, user, schema):
            raise LLMError("AI call failed (Timeout)")

    res = _client(session, Broken()).post("/summaries/home")

    assert res.status_code == 502 and res.json()["detail"] == "AI call failed (Timeout)"
    assert summaries.read(session, "home")["content"] is not None


def test_review_totals_endpoint(session):
    client = _client(session, Recorder())
    assert client.get("/data/review-totals").json() == {"average_rating": None, "total_count": None}
    session.add(ReviewTotal(source="google", average_rating=4.7, total_count=83))
    session.commit()
    assert client.get("/data/review-totals").json() == {"average_rating": 4.7, "total_count": 83}


def test_an_older_database_gets_the_new_agents_without_losing_edits(session):
    session.query(AgentDefinition).filter(
        AgentDefinition.key.in_(["home_summary", "competitor_summary"])).delete()
    session.query(AgentDefinition).filter_by(key="caption_writer").one().system_prompt = "EDITED"
    session.commit()

    assert seed_defaults(session)["agent_definitions"] == 2
    assert (session.query(AgentDefinition).filter_by(key="caption_writer").one()
            .system_prompt == "EDITED")
