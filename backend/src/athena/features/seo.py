"""The SEO tab: how the website does in Google search and what visitors do next."""
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone

from sqlalchemy import text
from sqlalchemy.orm import Session

from athena.adapters import google_seo
from athena.adapters.google_seo import SeoError
from athena.config import Settings
from athena.db.models import SeoKeyword
from athena.features import seo_sample
from athena.logging_setup import get_logger

log = get_logger("athena.features.seo")

RANGES = (7, 28, 90)
MAX_KEYWORDS = 200
MAX_KEYWORD_LENGTH = 100
KEEP_SECONDS = 600
ROWS_SHOWN = 50
DAY = timedelta(days=1)


# --- Dates ------------------------------------------------------------------

@dataclass(frozen=True)
class Period:
    start: date
    end: date
    prev_start: date
    prev_end: date
    earliest: date   # the first and last day that can be chosen
    latest: date

    @property
    def compare(self) -> bool:
        """False when the period before is older than Google keeps, so comparing would mislead."""
        return self.prev_start >= self.earliest

    @property
    def days(self) -> list[date]:
        return [self.start + DAY * n for n in range((self.end - self.start).days + 1)]


def today() -> date:
    return datetime.now(timezone.utc).date()


def _limits(now: date) -> tuple[date, date]:
    """Search numbers settle after about three days, and Search Console keeps 16 months."""
    month = now.year * 12 + now.month - 1 - 16
    first = date(month // 12, month % 12 + 1, 1)
    last_day = (first + timedelta(days=31)).replace(day=1) - DAY
    return first.replace(day=min(now.day, last_day.day)), now - 3 * DAY


def make_range(start: date, end: date, now: date) -> Period | None:
    """The chosen days and the same number of days just before. None if they cannot be used."""
    earliest, latest = _limits(now)
    if start > end or start < earliest or end > latest:
        return None
    return Period(start, end, start - (end - start) - DAY, start - DAY, earliest, latest)


def make_period(days: int, now: date) -> Period:
    latest = _limits(now)[1]
    period = make_range(latest - DAY * (days - 1), latest, now)
    assert period is not None
    return period


# --- Target keywords --------------------------------------------------------

def clean_keywords(words: list[str]) -> list[str] | None:
    """Lower case, single spaces, no blanks or repeats: how Google reports searches."""
    tidy = list(dict.fromkeys(k for w in words if (k := " ".join(w.split()).lower())))
    if len(tidy) > MAX_KEYWORDS or any(len(k) > MAX_KEYWORD_LENGTH for k in tidy):
        return None
    return tidy


def load_keywords(session: Session) -> list[str]:
    return [k for (k,) in session.query(SeoKeyword.keyword).order_by(SeoKeyword.keyword)]


def save_keywords(session: Session, words: list[str]) -> None:
    """Replaces the whole list. The lock stops two saves at once from colliding."""
    session.execute(text("SELECT pg_advisory_xact_lock(748291601)"))
    session.query(SeoKeyword).delete()
    session.add_all(SeoKeyword(keyword=w) for w in words)
    session.commit()


def track_keywords(words: list[str], rows: list[dict], before: dict[str, float]) -> list[dict]:
    """Every keyword gets a row, most seen first. No position means Google never showed us."""
    now = {r["key"]: r for r in rows}
    out = []
    for word in words:
        r = now.get(word, {})
        out.append({"key": word, "clicks": r.get("clicks", 0),
                    "impressions": r.get("impressions", 0), "position": r.get("position"),
                    "prev_position": before.get(word)})
    return sorted(out, key=lambda r: -r["impressions"])


# --- Reports ----------------------------------------------------------------

def near_page_one(rows: list[dict]) -> list[dict]:
    """Page 1 is roughly positions 1 to 10. These are on the page behind it, most seen first."""
    near = [r for r in rows if 10 < r["position"] <= 20]
    return sorted(near, key=lambda r: -r["impressions"])[:10]


def _figures(row: dict) -> dict:
    return {"clicks": int(row.get("clicks", 0)), "impressions": int(row.get("impressions", 0)),
            "ctr": row.get("ctr", 0), "position": row.get("position", 0)}


def _first(rows: list) -> dict:
    return rows[0] if rows else {}


def live_search(token: str, site: str, p: Period, words: list[str]) -> dict:
    rows = google_seo.search_rows(token, site, (p.start, p.end), (p.prev_start, p.prev_end))

    def before(name: str) -> dict[str, float]:
        return {r["keys"][0]: r["position"] for r in rows[f"prev_{name}"]}

    def merged(name: str) -> list[dict]:
        old = before(name)
        out = [{"key": (key := r["keys"][0]), **_figures(r), "prev_position": old.get(key)}
               for r in rows[name]]
        return sorted(out, key=lambda r: -r["clicks"])

    clicks = {r["keys"][0]: int(r["clicks"]) for r in rows["date"]}
    queries = merged("query")
    return {
        "totals": _figures(_first(rows["total"])),
        "prev": _figures(_first(rows["prev_total"])),
        "daily": [{"date": d, "value": clicks.get(d.isoformat(), 0)} for d in p.days],
        "queries": queries[:ROWS_SHOWN],
        "pages": merged("page")[:ROWS_SHOWN],
        "near_page_one": near_page_one(queries),
        "devices": merged("device"),
        "keywords": track_keywords(words, queries, before("query")),
    }


def live_visits(token: str, property_id: str, p: Period) -> dict:
    rows = google_seo.visit_rows(token, property_id, (p.start, p.end), (p.prev_start, p.prev_end))

    def totals(name: str) -> dict:
        _, visitors, clicks = rows[name][0] if rows[name] else ("", 0, 0)
        return {"visitors": visitors, "contact_clicks": clicks}

    visitors = {name: n for name, n, _ in rows["date"]}   # dates come as 20261224
    now = {name: n for name, _, n in rows["event"] if n > 0}
    old = {name: n for name, _, n in rows["prev_event"] if n > 0}
    contacts = [{"name": n, "clicks": now.get(n, 0), "prev_clicks": old.get(n, 0)}
                for n in dict.fromkeys([*now, *old])]
    channels = [{"name": n, "visitors": v, "contact_clicks": c} for n, v, c in rows["channel"]]
    return {
        "totals": totals("total"),
        "prev": totals("prev_total"),
        "daily": [{"date": d, "value": visitors.get(f"{d:%Y%m%d}", 0)} for d in p.days],
        "channels": sorted(channels, key=lambda c: -c["visitors"]),
        "contacts": sorted(contacts, key=lambda c: -c["clicks"]),
    }


def _read(name: str, setting: str, load: Callable[[], dict]) -> dict:
    """One Google source. A failure is explained and never stops the other source."""
    if not setting:
        return {"status": "off"}
    try:
        return {"status": "live", "data": load()}
    except SeoError as exc:
        log.warning("seo source failed", extra={"source": name, "reason": str(exc)})
        return {"status": "error", "message": str(exc)}
    except Exception:
        log.exception("seo source failed", extra={"source": name})
        return {"status": "error", "message": f"{name} could not be read."}


_kept: dict[tuple, tuple[float, dict]] = {}
_kept_lock = threading.Lock()


def forget_reports() -> None:
    with _kept_lock:
        _kept.clear()


def report(settings: Settings, p: Period, words: list[str]) -> dict:
    period = {"start": p.start, "end": p.end, "prev_start": p.prev_start, "prev_end": p.prev_end,
              "compare": p.compare, "earliest": p.earliest, "latest": p.latest}
    if settings.source_mode_for("seo") == "fixture":
        search = seo_sample.search(p)
        before = search.pop("prev_positions")
        search["near_page_one"] = near_page_one(search["queries"])
        search["keywords"] = track_keywords(words, search["queries"], before)
        return {"period": period, "search": {"status": "fixture", "data": search},
                "visits": {"status": "fixture", "data": seo_sample.visits(p)}}

    key_file, site, prop = (settings.seo_google_key_file, settings.gsc_site_url,
                            settings.ga4_property_id)
    asked = (key_file, site, prop, p, tuple(words))
    with _kept_lock:
        for old in [k for k, (at, _) in _kept.items() if time.monotonic() - at >= KEEP_SECONDS]:
            del _kept[old]
        if asked in _kept:
            return _kept[asked][1]

    def token() -> str:
        if not key_file:
            raise SeoError("SEO_GOOGLE_KEY_FILE is not set.")
        return google_seo.access_token(key_file)

    def visits() -> dict:
        if not prop.isdigit():
            raise SeoError("GA4_PROPERTY_ID must be numbers only, not the G-XXXX tag.")
        return live_visits(token(), prop, p)

    out = {"period": period,
           "search": _read("Search Console", site, lambda: live_search(token(), site, p, words)),
           "visits": _read("Analytics", prop, visits)}
    if "error" not in (out["search"]["status"], out["visits"]["status"]):
        with _kept_lock:
            _kept[asked] = (time.monotonic(), out)
    return out
