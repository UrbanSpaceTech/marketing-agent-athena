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
    reports:  {followers: getSocialReportsData, periods: [{days, ago, report: ...}], daily: ...}

The response shapes were observed live on 2026-12-28; the fixture's content is made up.

Limits of what Zoho returns: LinkedIn gives no views and no comment text, and reviews come
only as the 20 most recently updated, with no paging.
"""
import json
import time
from datetime import date, datetime, timezone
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
INSIGHT_FIELDS = "post_id,network,posted_time,engagements,impressions,views,videos"

# The accounts the reports tool is asked about -> the names kept for them.
ACCOUNTS = {**PLATFORMS, "linkedinprofile": "linkedin_profile"}
# The reports tool answers with shorter names than it is asked with.
REPORT_NAMES = {"facebook": "facebook", "instagram": "instagram", "linkedin": "linkedin",
                "linkedinprofile": "linkedin_profile"}
# (length in days, how many periods back): eight weeks for the trend lines, then the
# last 30 days and the 30 before them.
PERIODS = [(7, ago) for ago in range(8)] + [(30, 0), (30, 1)]
# Zoho has several "engagements" totals; _engagements picks what its Brand Health table shows.
ENGAGEMENT_METRICS = ("posts_reactions", "posts_comments", "posts_shares")
PERIOD_METRICS = ",".join(("net_followers", "reach", "posts_engagements", *ENGAGEMENT_METRICS))
DAY_MS = 86_400_000
DAILY_REACH_DAYS = 90


def _from_millis(value) -> datetime:
    return datetime.fromtimestamp(int(value) / 1000, tz=timezone.utc)


def _views(insights: dict) -> int:
    """Instagram gives a total for the post. Facebook only counts views on its videos."""
    total = (insights.get("views") or {}).get("total")
    if total is None:
        total = sum((video.get("views") or {}).get("total") or 0
                    for video in insights.get("videos") or [])
    return total


def _summary_count(post: dict, key: str) -> int | None:
    return ((post.get(key) or {}).get("summary") or {}).get("total_count")


def _comment_count(post: dict) -> int:
    count = post.get("comment_count")
    if count is None:
        count = _summary_count(post, "comments")
    return count or 0


def _by_account(report: dict) -> dict[str, dict]:
    """{account: {metric: value}}. A metric an account does not offer is left out."""
    out = {}
    for account in report.get("data", []):
        name = REPORT_NAMES.get(account.get("network"))
        if name:
            out[name] = {i["metric"]: i["values"][-1]["value"]
                         for i in account.get("insights", []) if i.get("values")}
    return out


def _engagements(network: str, values: dict) -> int | None:
    """Likes, comments and shares on the period's posts, matched to Brand Health."""
    if network == "instagram":
        # Zoho does not report Instagram likes as reactions, and its table leaves shares out.
        total = values.get("posts_engagements")
        return None if total is None else total - values.get("posts_shares", 0)
    parts = [values[m] for m in ENGAGEMENT_METRICS if m in values]
    return sum(parts) if parts else None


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

        raw = {"posts": {}, "insights": {}, "comments": {}, "reviews": {}, "reports": {}}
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

        accounts = ",".join(n for n in ACCOUNTS if n in connected)
        if accounts:
            try:
                raw["reports"] = await self._fetch_reports(zoho, portal, brand, accounts)
            except Exception:
                self.failed.append("followers and reach: could not be fetched")
        return raw

    @staticmethod
    async def _fetch_reports(zoho, portal: str, brand: str, accounts: str) -> dict:
        now = int(time.time() * 1000)

        async def report(metrics: str, dimension: str, days: int, ago: int) -> dict:
            end = now - ago * days * DAY_MS
            return await zoho.get(
                "getSocialReportsData", headers={"portal_id": portal},
                query={"brand_id": brand, "networks": accounts, "metrics": metrics,
                       "dimension": dimension, "start_time": end - days * DAY_MS, "end_time": end})

        return {"followers": await report("total_followers", "lifetime", 30, 0),
                "periods": [{"days": days, "ago": ago,
                             "report": await report(PERIOD_METRICS, "summary", days, ago)}
                            for days, ago in PERIODS],
                "daily": await report("reach", "day", DAILY_REACH_DAYS, 0)}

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
                    "views": _views(insights),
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

    def normalize_review_totals(self, raw) -> dict | None:
        """Google's rating and count over all reviews, or None if Zoho did not send them."""
        reviews = raw.get("reviews") or {}
        rating, count = reviews.get("averageRating"), reviews.get("totalReviewCount")
        if rating is None or not count:
            return None
        return {"source": "google", "average_rating": float(rating), "total_count": int(count)}

    def normalize_channel_stats(self, raw) -> list[dict]:
        reports = raw.get("reports") or {}
        followers = _by_account(reports.get("followers") or {})
        rows = []
        for period in reports.get("periods", []):
            for network, values in _by_account(period["report"]).items():
                rows.append({
                    "network": network, "days": period["days"], "ago": period["ago"],
                    "followers": followers.get(network, {}).get("total_followers")
                    if period["ago"] == 0 else None,
                    "new_followers": values.get("net_followers"), "reach": values.get("reach"),
                    "engagements": _engagements(network, values)})
        return rows

    def normalize_daily_reach(self, raw) -> list[dict]:
        """One row per account and day. Zoho does not send the days in date order."""
        daily = (raw.get("reports") or {}).get("daily") or {}
        rows: dict[tuple[str, date], int] = {}
        for account in daily.get("data", []):
            network = REPORT_NAMES.get(account.get("network"))
            for insight in account.get("insights", []):
                if network and insight.get("metric") == "reach":
                    for point in insight.get("values") or []:
                        rows[network, _from_millis(point["start_time"]).date()] = point["value"]
        return [{"network": network, "day": day, "reach": reach}
                for (network, day), reach in rows.items()]
