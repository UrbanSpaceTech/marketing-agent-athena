"""Read-only calls to Google Search Console and Google Analytics (GA4) for the SEO tab.

Unlike the ingested sources nothing is stored: any dates in the last 16 months can be asked
for, so each report is read from Google when it is opened. Sign-in is a service account key
file, not the OAuth grants the reviews and ads adapters use.
"""
import json
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import date
from pathlib import Path
from urllib.parse import quote

import httpx
import jwt

TOKEN_URL = "https://oauth2.googleapis.com/token"
# Both are Google's read-only permissions: nothing in Google can be changed from here.
SCOPES = ("https://www.googleapis.com/auth/webmasters.readonly "
          "https://www.googleapis.com/auth/analytics.readonly")
ROW_LIMIT = 25_000
WORKERS = 8


class SeoError(RuntimeError):
    """A problem with a message that is safe to show on the page."""


_tokens: dict[str, tuple[str, float]] = {}
_token_lock = threading.Lock()


def access_token(key_file: str) -> str:
    """A token for the service account, kept until shortly before it runs out."""
    with _token_lock:
        token, until = _tokens.get(key_file, ("", 0.0))
        if time.time() < until:
            return token
        try:
            key = json.loads(Path(key_file).read_text(encoding="utf-8"))
            now = int(time.time())
            assertion = jwt.encode({"iss": key["client_email"], "aud": TOKEN_URL, "scope": SCOPES,
                                    "iat": now, "exp": now + 3600},
                                   key["private_key"], algorithm="RS256")
        except (OSError, ValueError, KeyError, TypeError, jwt.PyJWTError):
            # Never chained: the original could quote part of the key.
            raise SeoError("The Google key file could not be read. "
                           "Check SEO_GOOGLE_KEY_FILE.") from None
        try:
            resp = httpx.post(TOKEN_URL, timeout=20, data={
                "grant_type": "urn:ietf:params:oauth:grant-type:jwt-bearer",
                "assertion": assertion})
        except httpx.HTTPError:
            raise SeoError("Google could not be reached.") from None
        if resp.status_code != 200:
            raise SeoError(f"Google did not accept the key file ({resp.status_code}).")
        body = resp.json()
        _tokens[key_file] = (body["access_token"], time.time() + body["expires_in"] - 120)
        return body["access_token"]


def _ask_all(name: str, url: str, token: str, bodies: dict[str, dict]) -> dict[str, list[dict]]:
    """Several questions to one Google API at once; the rows of each, by the same names."""
    with httpx.Client(headers={"Authorization": f"Bearer {token}"}, timeout=30) as client:
        def ask(body: dict) -> list[dict]:
            try:
                resp = client.post(url, json=body)
            except httpx.HTTPError:
                raise SeoError(f"{name} could not be reached.") from None
            if resp.status_code == 403:
                raise SeoError(f"{name} refused access. Add the service account's email as a "
                               "read-only user, and check its API is switched on.")
            if resp.status_code != 200:
                raise SeoError(f"{name} answered with an error ({resp.status_code}).")
            return resp.json().get("rows", [])

        with ThreadPoolExecutor(WORKERS) as pool:
            return dict(zip(bodies, pool.map(ask, bodies.values())))


def search_rows(token: str, site: str, now: tuple[date, date],
                before: tuple[date, date]) -> dict[str, list[dict]]:
    """Search Console rows: totals, query, page and device for both periods, and each day."""
    def body(dates: tuple[date, date], *dimensions: str) -> dict:
        return {"startDate": dates[0].isoformat(), "endDate": dates[1].isoformat(),
                "dimensions": list(dimensions), "type": "web", "rowLimit": ROW_LIMIT}

    bodies = {"total": body(now), "prev_total": body(before), "date": body(now, "date")}
    for dimension in ("query", "page", "device"):
        bodies[dimension] = body(now, dimension)
        bodies[f"prev_{dimension}"] = body(before, dimension)
    url = ("https://searchconsole.googleapis.com/webmasters/v3/sites/"
           f"{quote(site, safe='')}/searchAnalytics/query")
    return _ask_all("Search Console", url, token, bodies)


def visit_rows(token: str, property_id: str, now: tuple[date, date],
               before: tuple[date, date]) -> dict[str, list[tuple[str, int, int]]]:
    """Analytics rows as (name, visitors, contact clicks)."""
    def body(dates: tuple[date, date], dimension: str = "") -> dict:
        return {"dateRanges": [{"startDate": dates[0].isoformat(),
                                "endDate": dates[1].isoformat()}],
                "dimensions": [{"name": dimension}] if dimension else [],
                "metrics": [{"name": "activeUsers"}, {"name": "keyEvents"}]}

    answers = _ask_all(
        "Analytics",
        f"https://analyticsdata.googleapis.com/v1beta/properties/{property_id}:runReport", token,
        {"total": body(now), "prev_total": body(before), "date": body(now, "date"),
         "channel": body(now, "sessionDefaultChannelGroup"),
         "event": body(now, "eventName"), "prev_event": body(before, "eventName")})

    def plain(row: dict) -> tuple[str, int, int]:
        names = row.get("dimensionValues") or [{"value": ""}]
        # Key events can come back as "3.0".
        visitors, clicks = (int(float(m["value"])) for m in row["metricValues"])
        return names[0]["value"], visitors, clicks

    return {name: [plain(r) for r in rows] for name, rows in answers.items()}
