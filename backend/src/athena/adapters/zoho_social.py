"""UrbanSpace's own posts, comments and Google reviews, as Zoho Social returns them.

Stands in for Meta (own posts and comments) and Google Business Profile (reviews) when
SOCIAL_PROVIDER=zoho_social. Post and review IDs are the networks' own, so rows land in the
same tables under the same keys.

The raw shape is one dict of Zoho Social tool responses, each exactly as the tool returns it
under `data`:

    posts:    {network: getSocialPublishedPosts}
    insights: {post_id: getSocialPostInsights}
    comments: {post_id: getSocialComments}
    reviews:  getSocialReviews

The response shapes were observed live on 2026-12-28; the fixture's content is made up.
"""
import json
from datetime import datetime, timezone
from pathlib import Path

from athena.adapters.base import SourceAdapter
from athena.adapters.google_reviews import GoogleReviewsAdapter
from athena.config import Settings

FIXTURE_DIR = Path(__file__).parent / "fixtures"
# Zoho's network names -> the platform names the dashboard uses.
PLATFORMS = {"facebookpage": "facebook", "instagram": "instagram", "linkedinpage": "linkedin"}


def _from_millis(value) -> datetime:
    return datetime.fromtimestamp(int(value) / 1000, tz=timezone.utc)


def _summary_count(post: dict, key: str) -> int | None:
    return ((post.get(key) or {}).get("summary") or {}).get("total_count")


def _first_attachment(post: dict) -> dict:
    return ((post.get("attachments") or {}).get("data") or [{}])[0]


class ZohoSocialAdapter(SourceAdapter):
    source = "zoho_social"

    def __init__(self, mode, settings: Settings | None = None):
        super().__init__(mode)
        self.settings = settings or Settings()

    def fetch_fixture(self, **kwargs):
        return json.loads((FIXTURE_DIR / "zoho_social.json").read_text(encoding="utf-8"))

    def fetch_live(self, **kwargs):
        raise NotImplementedError(
            "live Zoho Social fetch is not built yet; set ZOHO_SOCIAL_SOURCE_MODE=fixture")

    def normalize(self, raw) -> list[dict]:
        rows = []
        for network, body in raw.get("posts", {}).items():
            for post in body.get("data", []):
                # Facebook and LinkedIn report reactions; Instagram reports like_count.
                likes = _summary_count(post, "reactions")
                if likes is None:
                    likes = post.get("like_count") or 0
                comments = post.get("comment_count")
                if comments is None:
                    comments = _summary_count(post, "comments") or 0
                insights = (raw.get("insights", {}).get(post["id"]) or {}).get("data") or {}
                attachment = _first_attachment(post)
                media = ((attachment.get("media") or {}).get("data") or [{}])[0]
                rows.append({
                    "source_id": post["id"], "platform": PLATFORMS[network], "title": "",
                    "content": post.get("message", ""),
                    "views": (insights.get("views") or {}).get("total", 0),
                    "likes": likes, "interactions": comments, "image_b64": "",
                    "_image_src": (media.get("image") or {}).get("src", ""),
                    "permalink": post.get("perma_link", ""),
                    "is_video": "video" in attachment.get("media_type", "").lower(),
                    "window_date": _from_millis(post["created_time"])})
        return rows

    def normalize_comments(self, raw) -> list[dict]:
        rows = []
        for post_id, body in raw.get("comments", {}).items():
            for comment in body.get("data", []):
                author = comment.get("from") or {}
                name = author.get("profile_name") or author.get("name") or "User"
                rows.append({"source_id": comment["id"], "post_source_id": post_id,
                             "text": comment.get("message") or f"{name} commented",
                             "window_date": _from_millis(comment["created_time"])})
        return rows

    def normalize_reviews(self, raw) -> list[dict]:
        # Zoho passes Google's own review fields through, so Google's parser applies.
        reviews = GoogleReviewsAdapter(mode="fixture", settings=self.settings)
        return reviews.normalize(raw.get("reviews") or {})
