"""Made-up SEO numbers for fixture mode. The same day always gives the same numbers."""
import random
from datetime import date, timedelta
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from athena.features.seo import Period

# search, page it lands on, views in Google per day, position, places gained per 100 days
QUERIES = [
    ("example storage", "/", 60, 1.2, 0),
    ("self storage near me", "/", 210, 6.4, 2),
    ("storage space singapore", "/", 260, 8.1, 3),
    ("storage unit rental", "/units", 170, 7.2, -1),
    ("storage unit price", "/pricing", 140, 5.3, 1),
    ("cheap storage space", "/pricing", 190, 12.6, 4),
    ("business storage", "/business", 95, 9.4, 1),
    ("document storage service", "/business", 80, 13.8, -2),
    ("warehouse space for rent", "/business", 230, 17.5, 3),
    ("temporary storage during renovation", "/guides/renovation", 65, 4.6, 2),
    ("how to store furniture", "/guides/furniture", 120, 11.3, 5),
    ("air conditioned storage", "/units", 75, 14.9, 1),
    ("wine storage", "/units", 110, 24.0, 0),
    ("moving house checklist", "/guides/moving", 160, 19.2, 2),
]
# where visitors come from, visitors per click from Google, contact clicks per visitor
CHANNELS = [("Organic Search", 0.88, 0.031), ("Direct", 0.40, 0.038), ("Paid Search", 0.33, 0.044),
            ("Organic Social", 0.18, 0.009), ("Referral", 0.11, 0.022)]
# device, share of searches, places behind the average
DEVICES = [("MOBILE", 0.62, -1.2), ("DESKTOP", 0.35, 2.1), ("TABLET", 0.03, 0.4)]
CONTACTS = [("whatsapp_click", 0.6), ("phone_click", 0.4)]


def _rand(*seed: object) -> float:
    return random.Random("|".join(map(str, seed))).random()


def _hits(start: date, end: date, newest: date) -> list[dict]:
    out = []
    for n in range((end - start).days + 1):
        day = start + timedelta(days=n)
        age = (newest - day).days
        busy = (0.78 if day.weekday() >= 5 else 1.06) * (1 - age * 0.0012) * (
            0.9 + 0.2 * _rand(day))
        for query, page, views, base, gain in QUERIES:
            position = max(1.0, base + gain * age / 100 + _rand(day, query) - 0.5)
            impressions = round(views * busy * (0.85 + 0.3 * _rand(query, day)))
            clicks = int(impressions * 0.32 * position ** -1.15 + _rand(day, query, "click"))
            out.append({"date": day, "query": query, "page": page, "clicks": clicks,
                        "impressions": impressions, "position": position})
    return out


def _total(rows: list[dict]) -> dict:
    clicks = sum(r["clicks"] for r in rows)
    impressions = sum(r["impressions"] for r in rows)
    weighted = sum(r["position"] * r["impressions"] for r in rows)
    return {"clicks": clicks, "impressions": impressions,
            "ctr": clicks / impressions if impressions else 0,
            "position": weighted / impressions if impressions else 0}


def _group(rows: list[dict], by: str) -> dict:
    groups: dict = {}
    for r in rows:
        groups.setdefault(r[by], []).append(r)
    return {key: _total(group) for key, group in groups.items()}


def search(p: "Period") -> dict:
    now = _hits(p.start, p.end, p.end)
    before = _hits(p.prev_start, p.prev_end, p.end)
    totals, prev = _total(now), _total(before)

    def merged(by: str) -> list[dict]:
        old = _group(before, by)
        rows = [{"key": key, **figures, "prev_position": old[key]["position"]}
                for key, figures in _group(now, by).items()]
        return sorted(rows, key=lambda r: -r["clicks"])

    return {
        "totals": totals,
        "prev": prev,
        "daily": [{"date": d, "value": t["clicks"]} for d, t in _group(now, "date").items()],
        "queries": merged("query"),
        "pages": merged("page"),
        "devices": [{"key": key, "clicks": round(totals["clicks"] * share),
                     "impressions": round(totals["impressions"] * share), "ctr": totals["ctr"],
                     "position": totals["position"] + places,
                     "prev_position": prev["position"] + places}
                    for key, share, places in DEVICES],
        "prev_positions": {k: t["position"] for k, t in _group(before, "query").items()},
    }


def visits(p: "Period") -> dict:
    def channels(clicks: int) -> list[dict]:
        return [{"name": name, "visitors": (v := round(clicks * share)),
                 "contact_clicks": round(v * rate)} for name, share, rate in CHANNELS]

    def add_up(rows: list[dict]) -> dict:
        return {k: sum(r[k] for r in rows) for k in ("visitors", "contact_clicks")}

    now = _hits(p.start, p.end, p.end)
    sources = channels(_total(now)["clicks"])
    totals = add_up(sources)
    prev = add_up(channels(_total(_hits(p.prev_start, p.prev_end, p.end))["clicks"]))
    return {
        "totals": totals,
        "prev": prev,
        "daily": [{"date": d, "value": add_up(channels(t["clicks"]))["visitors"]}
                  for d, t in _group(now, "date").items()],
        "channels": sources,
        "contacts": [{"name": name, "clicks": round(totals["contact_clicks"] * share),
                      "prev_clicks": round(prev["contact_clicks"] * share)}
                     for name, share in CONTACTS],
    }
