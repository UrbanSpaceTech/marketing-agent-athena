import pytest


def test_keywords_are_saved_and_used_by_the_next_report(client_with_db):
    get = lambda: [k["key"] for k in client_with_db.get(  # noqa: E731
        "/seo/report").json()["search"]["data"]["keywords"]]
    assert get() == []
    saved = client_with_db.put("/seo/keywords", json={"keywords": [" Wine  Storage", "crates", ""]})
    assert saved.json() == {"keywords": ["wine storage", "crates"]}
    assert get() == ["wine storage", "crates"]
    client_with_db.put("/seo/keywords", json={"keywords": ["crates"]})
    assert get() == ["crates"]


def test_a_list_that_is_too_long_changes_nothing(client_with_db):
    client_with_db.put("/seo/keywords", json={"keywords": ["crates"]})
    refused = client_with_db.put("/seo/keywords", json={"keywords": [f"k{n}" for n in range(201)]})
    assert refused.status_code == 422 and "200 keywords" in refused.json()["detail"]
    # What another website could send without the browser asking first.
    assert client_with_db.put("/seo/keywords", content='{"keywords":["evil"]}',
                              headers={"content-type": "text/plain"}).status_code == 422
    rows = client_with_db.get("/seo/report").json()["search"]["data"]["keywords"]
    assert [r["key"] for r in rows] == ["crates"]


@pytest.mark.parametrize("query", ["days=5", "start=2026-05-01", "start=2026-05-02&end=2026-05-01",
                                   "start=2026-02-31&end=2026-03-05"])
def test_unusable_dates_are_refused(client_with_db, query):
    assert client_with_db.get(f"/seo/report?{query}").status_code == 422


def test_chosen_dates(client_with_db):
    latest = client_with_db.get("/seo/report?days=7").json()["period"]
    body = client_with_db.get(
        f"/seo/report?start={latest['prev_start']}&end={latest['end']}").json()
    assert len(body["search"]["data"]["daily"]) == 14
    assert body["search"]["status"] == body["visits"]["status"] == "fixture"
