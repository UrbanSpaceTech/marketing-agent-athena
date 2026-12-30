import json
from datetime import date

import jwt
import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa

from athena.adapters import google_seo
from athena.adapters.google_seo import SeoError
from athena.config import Settings
from athena.features import seo

NOW = date(2026, 12, 27)
WEEK = seo.make_period(7, NOW)


def _d(text: str) -> date:
    return date.fromisoformat(text)


def _live(**overrides) -> Settings:
    values = dict(source_mode="live", seo_source_mode="live", seo_google_key_file="k.json",
                  gsc_site_url="sc-domain:shop.test", ga4_property_id="123")
    return Settings(_env_file=None, **{**values, **overrides})


class Resp:
    def __init__(self, body=None, status=200):
        self._body, self.status_code = body or {}, status

    def json(self):
        return self._body


@pytest.fixture(autouse=True)
def _nothing_kept():
    seo.forget_reports()
    google_seo._tokens.clear()


@pytest.fixture
def google(monkeypatch):
    """Google's two APIs, answering for the week of 18 to 24 December and the one before."""
    state = {"calls": [], "gsc_status": 200}

    def post(self, url, json):
        state["calls"].append((url, json, self.headers["authorization"]))
        if "searchconsole" in url:
            if state["gsc_status"] != 200:
                return Resp({"error": "secret detail"}, state["gsc_status"])
            now = json["startDate"] == "2026-12-18"

            def row(keys, position):
                return {"keys": keys, "clicks": 10 if now else 5, "impressions": 100,
                        "ctr": 0.1, "position": position}
            rows = {(): [row([], 6)], ("date",): [row(["2026-12-20"], 5)],
                    ("query",): ([row(["boxes"], 12), row(["new"], 3)] if now
                                 else [row(["boxes"], 15)]),
                    ("device",): ([row(["MOBILE"], 8), row(["DESKTOP"], 30)] if now
                                  else [row(["MOBILE"], 9)]),
                    ("page",): [row(["https://shop.test/a"], 4)]}
            return Resp({"rows": rows[tuple(json["dimensions"])]})

        def row(name, visitors, clicks):
            return {"dimensionValues": [{"value": name}],
                    "metricValues": [{"value": str(visitors)}, {"value": str(clicks)}]}
        name = json["dimensions"][0]["name"] if json["dimensions"] else ""
        if name == "eventName":
            now = json["dateRanges"][0]["startDate"] == "2026-12-18"
            return Resp({"rows": [row("page_view", 9, 0), row("whatsapp_click", 9, 3)] if now
                         else [row("email_click", 9, 1)]})
        return Resp({"rows": [row({"date": "20261219"}.get(name, "Direct"), 42, 3)]})

    monkeypatch.setattr("httpx.Client.post", post)
    monkeypatch.setattr(google_seo, "access_token", lambda _key_file: "tok")
    return state


# --- Dates ---

def test_period_ends_three_days_ago_and_touches_the_one_before():
    assert (WEEK.start, WEEK.end) == (_d("2026-12-18"), _d("2026-12-24"))
    assert (WEEK.prev_start, WEEK.prev_end) == (_d("2026-12-11"), _d("2026-12-17"))
    assert WEEK.compare and WEEK.earliest == _d("2025-08-27")
    assert len(WEEK.days) == 7


def test_any_dates_compare_with_the_same_number_of_days_before():
    p = seo.make_range(_d("2026-03-01"), _d("2026-03-31"), NOW)
    assert (p.prev_start, p.prev_end) == (_d("2026-01-29"), _d("2026-02-28"))
    assert not seo.make_range(_d("2025-08-27"), _d("2025-09-30"), NOW).compare


@pytest.mark.parametrize("start,end", [("2026-05-02", "2026-05-01"), ("2025-08-26", "2025-09-30"),
                                       ("2026-12-01", "2026-12-25")])
def test_unusable_dates(start, end):
    assert seo.make_range(_d(start), _d(end), NOW) is None


def test_sixteen_months_back_from_a_long_month():
    assert seo.make_period(7, _d("2026-06-30")).earliest == _d("2025-02-28")


# --- Keywords ---

def test_clean_keywords():
    assert seo.clean_keywords(["  Self   Storage ", "self storage", "", "boxes"]) == [
        "self storage", "boxes"]
    assert seo.clean_keywords(["x" * 101]) is None
    assert seo.clean_keywords([f"k{n}" for n in range(201)]) is None


def test_keywords_google_never_showed_are_kept():
    rows = [{"key": "a", "clicks": 1, "impressions": 5, "position": 12},
            {"key": "b", "clicks": 1, "impressions": 9, "position": 3}]
    out = seo.track_keywords(["gone", "a", "b"], rows, {"gone": 7})
    assert [(r["key"], r["position"], r["prev_position"]) for r in out] == [
        ("b", 3, None), ("a", 12, None), ("gone", None, 7)]


# --- Live reports ---

def test_live_report_reads_both_sources(google):
    r = seo.report(_live(), WEEK, ["boxes", "crates"])
    search, visits = r["search"]["data"], r["visits"]["data"]
    assert (r["search"]["status"], r["visits"]["status"]) == ("live", "live")
    assert (search["totals"]["clicks"], search["prev"]["clicks"]) == (10, 5)
    assert [(q["key"], q["prev_position"]) for q in search["queries"]] == [
        ("boxes", 15), ("new", None)]
    assert [q["key"] for q in search["near_page_one"]] == ["boxes"]
    assert [d["value"] for d in search["daily"]] == [0, 0, 10, 0, 0, 0, 0]
    assert [(d["key"], d["position"], d["prev_position"]) for d in search["devices"]] == [
        ("MOBILE", 8, 9), ("DESKTOP", 30, None)]
    assert [(k["key"], k["position"], k["prev_position"]) for k in search["keywords"]] == [
        ("boxes", 12, 15), ("crates", None, None)]
    assert visits["totals"] == {"visitors": 42, "contact_clicks": 3}
    assert [d["value"] for d in visits["daily"]] == [0, 42, 0, 0, 0, 0, 0]
    assert visits["contacts"] == [{"name": "whatsapp_click", "clicks": 3, "prev_clicks": 0},
                                  {"name": "email_click", "clicks": 0, "prev_clicks": 1}]
    assert all(auth == "Bearer tok" for _, _, auth in google["calls"])
    assert any("/sites/sc-domain%3Ashop.test/searchAnalytics/query" in u
               for u, _, _ in google["calls"])


def test_report_is_kept_until_the_keywords_change(google):
    seo.report(_live(), WEEK, ["boxes"])
    first = len(google["calls"])
    seo.report(_live(), WEEK, ["boxes"])
    assert len(google["calls"]) == first
    seo.report(_live(), WEEK, ["boxes", "crates"])
    assert len(google["calls"]) == 2 * first


def test_a_source_that_is_not_set_up_is_off_never_sample(google):
    r = seo.report(_live(ga4_property_id=""), WEEK, [])
    assert (r["search"]["status"], r["visits"]["status"]) == ("live", "off")


def test_one_source_failing_leaves_the_other_and_is_not_kept(google):
    google["gsc_status"] = 403
    r = seo.report(_live(), WEEK, [])
    assert r["visits"]["status"] == "live"
    assert r["search"]["status"] == "error" and "read-only user" in r["search"]["message"]
    assert "secret detail" not in str(r)
    google["gsc_status"] = 200
    assert seo.report(_live(), WEEK, [])["search"]["status"] == "live"


def test_half_filled_settings_are_explained(google):
    r = seo.report(_live(seo_google_key_file="", ga4_property_id="G-ABC"), WEEK, [])
    assert r["search"]["message"] == "SEO_GOOGLE_KEY_FILE is not set."
    assert "numbers only" in r["visits"]["message"]


def test_a_quiet_site_with_no_rows_reads_as_zero(monkeypatch):
    monkeypatch.setattr(google_seo, "access_token", lambda _key_file: "tok")
    monkeypatch.setattr("httpx.Client.post", lambda self, url, json: Resp({}))
    r = seo.report(_live(), WEEK, ["boxes"])
    assert r["search"]["data"]["totals"]["clicks"] == 0
    assert r["visits"]["data"]["totals"] == {"visitors": 0, "contact_clicks": 0}


# --- Sample data ---

def test_fixture_mode_is_labelled_adds_up_and_calls_nothing(google):
    r = seo.report(_live(source_mode="fixture"), seo.make_period(28, NOW), ["wine storage"])
    assert (r["search"]["status"], r["visits"]["status"]) == ("fixture", "fixture")
    d = r["search"]["data"]
    clicks = d["totals"]["clicks"]
    assert len(d["daily"]) == 28 and sum(x["value"] for x in d["daily"]) == clicks
    assert sum(q["clicks"] for q in d["queries"]) == sum(p["clicks"] for p in d["pages"]) == clicks
    assert d["near_page_one"] and d["keywords"][0]["position"] > 20
    assert google["calls"] == []


# --- Signing in ---

def test_signs_a_read_only_request_and_keeps_the_token(tmp_path, monkeypatch):
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    pem = key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
                            serialization.NoEncryption()).decode()
    file = tmp_path / "key.json"
    file.write_text(json.dumps({"client_email": "bot@x.test", "private_key": pem}))
    sent = []

    def post(url, data, timeout):
        sent.append(data["assertion"])
        return Resp({"access_token": "abc", "expires_in": 3600})
    monkeypatch.setattr("httpx.post", post)
    assert [google_seo.access_token(str(file)) for _ in range(2)] == ["abc", "abc"]
    assert len(sent) == 1
    claims = jwt.decode(sent[0], key.public_key(), algorithms=["RS256"],
                        audience=google_seo.TOKEN_URL, issuer="bot@x.test")
    assert all(s.endswith(".readonly") for s in claims["scope"].split())


@pytest.mark.parametrize("content", [None, "not json", "[]",
                                     '{"client_email":"a","private_key":"HUSH"}'])
def test_a_bad_key_file_never_shows_its_contents(tmp_path, content):
    file = tmp_path / "key.json"
    if content is not None:
        file.write_text(content)
    with pytest.raises(SeoError) as caught:
        google_seo.access_token(str(file))
    assert "HUSH" not in str(caught.value) and caught.value.__suppress_context__
