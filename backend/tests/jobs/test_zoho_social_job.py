from athena.config import Settings
from athena.db.base import table_sources
from athena.db.models import ChannelReach, ChannelStat, GoogleReview, OwnPost, PostComment
from athena.jobs.ingestion_jobs import (ingest_google_reviews, ingest_meta_posts,
                                        ingest_zoho_social)


def test_zoho_social_fills_posts_comments_and_reviews(session):
    settings = Settings(social_provider="zoho_social")
    res = ingest_zoho_social(lambda: session, settings)
    assert res["posts"].total == session.query(OwnPost).count() == 10
    assert res["comments"].total == session.query(PostComment).count() == 7
    assert res["reviews"].total == session.query(GoogleReview).count() == 4


def test_running_it_twice_adds_nothing(session):
    settings = Settings(social_provider="zoho_social")
    ingest_zoho_social(lambda: session, settings)
    again = ingest_zoho_social(lambda: session, settings)
    assert [again[k].inserted for k in ("posts", "comments", "reviews")] == [0, 0, 0]


def test_only_the_selected_provider_runs(session):
    zoho = Settings(social_provider="zoho_social")
    assert ingest_meta_posts(lambda: session, zoho)["skipped"]
    assert ingest_google_reviews(lambda: session, zoho)["skipped"]
    assert ingest_zoho_social(lambda: session, Settings(social_provider="meta"))["skipped"]
    assert session.query(OwnPost).count() == 0


def test_social_tables_follow_the_provider_but_competitors_do_not():
    by_table = table_sources(Settings(social_provider="zoho_social"))
    assert by_table["own_posts"] == by_table["google_reviews"] == "zoho_social"
    assert by_table["competitor_posts"] == "meta"
    assert table_sources(Settings(social_provider="meta"))["own_posts"] == "meta"


def test_zoho_social_replaces_the_account_figures(session):
    settings = Settings(social_provider="zoho_social")
    ingest_zoho_social(lambda: session, settings)
    ingest_zoho_social(lambda: session, settings)
    assert session.query(ChannelStat).count() == 12   # three accounts, four periods
    assert session.query(ChannelReach).count() == 6
