from datetime import timezone

import pytest

from athena.adapters.zoho_social import ZohoSocialAdapter


@pytest.fixture
def adapter():
    return ZohoSocialAdapter(mode="fixture")


def test_posts_cover_three_platforms_with_counts(adapter):
    rows = adapter.fetch_normalized()
    assert {r["platform"] for r in rows} == {"facebook", "instagram", "linkedin"}
    assert len(rows) == 10
    first_fb = next(r for r in rows if r["platform"] == "facebook")
    assert (first_fb["likes"], first_fb["interactions"]) == (42, 2)   # reactions, comments
    first_ig = next(r for r in rows if r["platform"] == "instagram")
    assert (first_ig["likes"], first_ig["views"]) == (57, 627)        # like_count, insights
    assert first_ig["window_date"].tzinfo == timezone.utc
    assert any(r["is_video"] for r in rows)


def test_post_without_insights_has_zero_views(adapter):
    rows = adapter.fetch_normalized()
    assert {r["views"] for r in rows if r["platform"] == "linkedin"} == {0}


def test_every_comment_belongs_to_a_post(adapter):
    raw = adapter.fetch_fixture()
    post_ids = {r["source_id"] for r in adapter.normalize(raw)}
    comments = adapter.normalize_comments(raw)
    assert len(comments) == 7
    assert {c["post_source_id"] for c in comments} <= post_ids


def test_reviews_parse_like_google_reviews(adapter):
    rows = adapter.normalize_reviews(adapter.fetch_fixture())
    assert [r["star_rating"] for r in rows] == [5, 5, 4, 3]
    assert rows[0]["reviewer"] == "Sample Reviewer 0"


def test_live_fetch_says_it_is_not_built():
    with pytest.raises(NotImplementedError, match="ZOHO_SOCIAL_SOURCE_MODE=fixture"):
        ZohoSocialAdapter(mode="live").fetch()
