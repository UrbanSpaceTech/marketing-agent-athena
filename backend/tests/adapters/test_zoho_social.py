import asyncio
from datetime import timezone

import pytest

from athena.adapters import zoho_mcp
from athena.adapters.zoho_social import PLATFORMS, ZohoSocialAdapter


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


class StandInZoho:
    """Answers the read tools from the sample data, two posts to a page."""

    def __init__(self, sample, broken=(), offline=()):
        self.sample, self.broken, self.offline, self.calls = sample, broken, offline, []

    async def get(self, tool, *, headers=None, query=None, path=None):
        self.calls.append(tool)
        if tool in self.broken:
            raise RuntimeError("boom https://secret.example/key")
        if tool in ("getSocialPortals", "getSocialBrands"):
            return {"data": [{"id": "1"}]}
        if tool == "getSocialChannels":
            return {"data": [{"network": n, "status": "token_active"}
                             for n in (*PLATFORMS, "googlemybusiness")
                             if n not in self.offline]}
        if tool == "getSocialPublishedPosts":
            posts = self.sample["posts"][query["network"]]["data"]
            start = int(query.get("cursor", 0))
            return {"data": posts[start:start + 2], "cursor": str(start + 2)}
        if tool == "getSocialPostInsights":
            return self.sample["insights"].get(path["post_id"], {"message": "Empty response"})
        if tool == "getSocialComments":
            return self.sample["comments"][query["post_id"]]
        if tool == "getSocialReportsData":
            if query["dimension"] == "lifetime":
                return self.sample["reports"]["followers"]
            if query["dimension"] == "day":
                return self.sample["reports"]["daily"]
            return self.sample["reports"]["periods"][0]["report"]
        return self.sample["reviews"]


def _live(monkeypatch, **stand_in):
    zoho = StandInZoho(ZohoSocialAdapter(mode="fixture").fetch(), **stand_in)
    monkeypatch.setattr(zoho_mcp, "run", lambda url, work: asyncio.run(work(zoho)))
    adapter = ZohoSocialAdapter(mode="live")
    return adapter, adapter.fetch(), zoho


def test_live_fetch_pages_through_posts_and_matches_the_sample_rows(monkeypatch, adapter):
    live, raw, zoho = _live(monkeypatch)
    sample = adapter.fetch()
    assert live.normalize(raw) == adapter.normalize(sample)
    assert live.normalize_comments(raw) == adapter.normalize_comments(sample)
    assert live.normalize_reviews(raw) == adapter.normalize_reviews(sample)
    assert zoho.calls.count("getSocialComments") == 4   # only posts that have comments
    assert live.failed == []


def test_live_fetch_keeps_posts_when_insights_fail(monkeypatch):
    live, raw, _ = _live(monkeypatch, broken=("getSocialPostInsights",))
    assert len(live.normalize(raw)) == 10
    assert "instagram: views missing for 4 post(s)" in live.failed
    assert "secret" not in str(live.failed)


def test_live_fetch_skips_and_reports_a_disconnected_channel(monkeypatch):
    live, raw, _ = _live(monkeypatch, offline=("instagram",))
    assert "instagram" not in raw["posts"]
    assert live.failed == ["instagram: not connected in Zoho Social"]


def test_server_url_is_removed_from_messages():
    url = "https://example.com/mcp/0123456789abcdef0123/message?key=s3cret"
    shown = zoho_mcp.redact(f"failed at {url} with 0123456789abcdef0123 and s3cret", url)
    assert "0123456789abcdef0123" not in shown and "s3cret" not in shown


def test_only_read_tools_can_be_called():
    with pytest.raises(ValueError, match="not a read tool"):
        asyncio.run(zoho_mcp.ZohoSocialSession(client=None).get("publishSocialPost"))


def test_a_background_fetch_never_opens_a_browser(monkeypatch, tmp_path):
    pytest.importorskip("fastmcp")
    monkeypatch.setattr(zoho_mcp, "TOKEN_DIR", tmp_path)
    signin = zoho_mcp.saved_signin(interactive=False)
    with pytest.raises(RuntimeError, match="sign-in needed"):
        asyncio.run(signin.redirect_handler("https://example.com/authorize"))


def test_channel_stats_per_account_and_period(adapter):
    rows = adapter.normalize_channel_stats(adapter.fetch())
    latest = {r["network"]: r for r in rows if (r["days"], r["ago"]) == (30, 0)}
    assert latest["facebook"] == {
        "network": "facebook", "days": 30, "ago": 0, "followers": 400,
        "new_followers": 18, "reach": 1200, "engagements": 138}   # reactions + comments + shares
    assert latest["instagram"]["engagements"] == 198               # total less shares
    assert latest["linkedin_profile"]["reach"] is None             # Zoho offers none
    assert [r["followers"] for r in rows if r["ago"] == 1] == [None] * 6


def test_live_fetch_asks_for_each_period(monkeypatch):
    live, raw, zoho = _live(monkeypatch)
    assert zoho.calls.count("getSocialReportsData") == 12    # followers, ten periods, daily reach
    assert {(r["days"], r["ago"]) for r in live.normalize_channel_stats(raw)} >= {(7, 7), (30, 1)}


def test_live_fetch_keeps_posts_when_reports_fail(monkeypatch):
    live, raw, _ = _live(monkeypatch, broken=("getSocialReportsData",))
    assert len(live.normalize(raw)) == 10
    assert live.normalize_channel_stats(raw) == []
    assert live.failed == ["followers and reach: could not be fetched"]


def test_daily_reach_is_keyed_by_date(adapter):
    rows = adapter.normalize_daily_reach(adapter.fetch())
    facebook = {r["day"].isoformat(): r["reach"] for r in rows if r["network"] == "facebook"}
    assert facebook == {"2026-12-25": 40, "2026-12-26": 60, "2026-12-27": 80}
    assert {r["network"] for r in rows} == {"facebook", "instagram"}   # none given for the others


def test_views_come_from_the_video_when_the_post_has_none(adapter):
    def views(insights):
        post = {"id": "p", "created_time": 0}
        raw = {"posts": {"facebookpage": {"data": [post]}}, "insights": {"p": {"data": insights}}}
        return adapter.normalize(raw)[0]["views"]

    video = [{"views": {"total": 4}}]
    assert views({"videos": video}) == 4                          # a Facebook video
    assert views({"views": {"total": 46}, "videos": video}) == 46  # the post's own total wins
    assert views({"impressions": 12}) == 0                        # a Facebook photo


def test_review_totals_are_googles_own(adapter):
    raw = {"reviews": {"reviews": [], "averageRating": 4.7, "totalReviewCount": 83}}
    assert adapter.normalize_review_totals(raw) == {
        "source": "google", "average_rating": 4.7, "total_count": 83}
    assert adapter.normalize_review_totals({"reviews": {}}) is None
