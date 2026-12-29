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

Limits of what Zoho returns: LinkedIn gives no views and no comment text, and reviews come
only as the 20 most recently updated, with no paging.
"""
import json
from datetime import datetime, timezone
from pathlib import Path

from athena.adapters import zoho_mcp
from athena.adapters.base import SourceAdapter
from athena.adapters.google_reviews import GoogleReviewsAdapter
from athena.config import Settings

FIXTURE_DIR = Path(__file__).parent / "fixtures"
# Zoho's network names -> the platform names the dashboard uses.
PLATFORMS = {"facebookpage": "facebook", "instagram": "instagram", "linkedinpage": "linkedin"}
REVIEW_NETWORK = "googlemybusiness"
POSTS_PER_NETWORK = 30
# Above 10 a page, Facebook answers in a different shape with no comment counts.
PAGE_SIZE = 10
INSIGHT_FIELDS = "post_id,network,posted_time,engagements,impressions,views"


def _from_millis(value) -> datetime:
    return datetime.fromtimestamp(int(value) / 1000, tz=timezone.utc)


def _summary_count(post: dict, key: str) -> int | None:
    return ((post.get(key) or {}).get("summary") or {}).get("total_count")


def _comment_count(post: dict) -> int:
    count = post.get("comment_count")
    if count is None:
        count = _summary_count(post, "comments")
    return count or 0


def _first_attachment(post: dict) -> dict:
    return ((post.get("attachments") or {}).get("data") or [{}])[0]


class ZohoSocialAdapter(SourceAdapter):
    source = "zoho_social"

    def __init__(self, mode, settings: Settings | None = None):
        super().__init__(mode)
        self.settings = settings or Settings()
        self.failed: list[str] = []   # what the last live fetch could not get

    def fetch_fixture(self, **kwargs):
        return json.loads((FIXTURE_DIR / "zoho_social.json").read_text(encoding="utf-8"))

    def fetch_live(self, **kwargs):
        self.failed = []
        return zoho_mcp.run(self.settings.zoho_mcp_url, self._collect)

    async def _collect(self, zoho) -> dict:
        portal, brand = await self._find_brand(zoho)
        head = {"portal_id": portal, "brand_id": brand}
        # The comment and review tools name the portal header differently.
        short_head = {"portal": portal, "brand_id": brand}
        channels = await zoho.get("getSocialChannels", headers=head)
        connected = {c["network"] for c in channels.get("data", [])
                     if c.get("status") == "token_active"}

        raw = {"posts": {}, "insights": {}, "comments": {}, "reviews": {}}
        for network in (*PLATFORMS, REVIEW_NETWORK):
            if network not in connected:
                self.failed.append(f"{network}: not connected in Zoho Social")

        for network in (n for n in PLATFORMS if n in connected):
            posts = await self._fetch_posts(zoho, head, network)
            raw["posts"][network] = {"data": posts}
            missed = {"views": 0, "comments": 0}
            for post in posts:
                # One post failing must not lose the rest. Errors are only counted:
                # their text can carry the server URL.
                try:
                    raw["insights"][post["id"]] = await zoho.get(
                        "getSocialPostInsights", headers=head, path={"post_id": post["id"]},
                        query={"network": network, "fields": INSIGHT_FIELDS})
                except Exception:
                    missed["views"] += 1
                if _comment_count(post):
                    try:
                        raw["comments"][post["id"]] = await zoho.get(
                            "getSocialComments", headers=short_head,
                            query={"network": network, "post_id": post["id"], "limit": 50})
                    except Exception:
                        missed["comments"] += 1
            self.failed.extend(f"{network}: {what} missing for {n} post(s)"
                               for what, n in missed.items() if n)

        if REVIEW_NETWORK in connected:
            try:
                raw["reviews"] = await zoho.get(
                    "getSocialReviews", headers=short_head,
                    query={"network": REVIEW_NETWORK, "limit": 100})
            except Exception:
                self.failed.append("Google reviews: could not be fetched")
        return raw

    @staticmethod
    async def _find_brand(zoho) -> tuple[str, str]:
        def pick(items: list[dict], what: str) -> str:
            if len(items) == 1:
                return str(items[0]["id"])
            for item in items:
                if item.get("is_default"):
                    return str(item["id"])
            raise RuntimeError(f"found {len(items)} Zoho Social {what}s and no default one")

        portal = pick((await zoho.get("getSocialPortals")).get("data", []), "portal")
        brands = await zoho.get("getSocialBrands", headers={"portal_id": portal})
        return portal, pick(brands.get("data", []), "brand")

    async def _fetch_posts(self, zoho, head: dict, network: str) -> list[dict]:
        posts: dict[str, dict] = {}
        cursor = None
        while len(posts) < POSTS_PER_NETWORK:
            query = {"network": network, "limit": str(PAGE_SIZE)}
            if cursor:
                query["cursor"] = cursor
            body = await zoho.get("getSocialPublishedPosts", headers=head, query=query)
            if "data" not in body:
                self.failed.append(f"{network}: Zoho returned no post list")
                break
            new = {p["id"]: p for p in body["data"] if p["id"] not in posts}
            posts.update(new)
            cursor = body.get("cursor")
            if not new or not cursor:
                break
        return list(posts.values())[:POSTS_PER_NETWORK]

    def normalize(self, raw) -> list[dict]:
        rows = []
        for network, body in raw.get("posts", {}).items():
            for post in body.get("data", []):
                # Facebook and LinkedIn report reactions; Instagram reports like_count.
                likes = _summary_count(post, "reactions")
                if likes is None:
                    likes = post.get("like_count") or 0
                comments = _comment_count(post)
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
