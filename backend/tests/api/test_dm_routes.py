"""Facebook and Instagram messages, read from Zoho Social. The replies here are made up, shaped
like Zoho's: each conversation carries its newest message, newest first, and a failure can
arrive as a normal reply holding an "error"."""
from datetime import datetime, timezone

import pytest
from fastapi.testclient import TestClient

from athena.adapters import zoho_mcp
from athena.api import deps
from athena.api.app import create_app
from athena.config import Settings
from athena.features import dms

US = {"id": "page-1", "name": "UrbanSpace"}
ADA = {"id": "cust-ada", "name": "Ada Example", "picture": {"data": {"url": "https://x.invalid/a"}}}
NUMBER = {"id": "cust-num", "name": "+65 9123 4567"}


def said(who, body, day, **extra):
    return {"id": f"m{day}{who['id']}", "from": who, "message": body,
            # Zoho writes the time as milliseconds, in a string.
            "created_time": str(int(datetime(2026, 12, day, 2, tzinfo=timezone.utc).timestamp() * 1000)),
            **extra}


class FakeZoho:
    def __init__(self):
        self.calls = []
        self.conversations = {
            "facebookpage": [[{"id": "t_ada", "from": ADA, "messages": [said(US, "Yes we do.", 3)]}],
                             [{"id": "t_num", "from": NUMBER, "messages": [said(NUMBER, "", 2)]}]],
            "instagram": [[{"id": "aWc/1=", "from": ADA, "messages": [said(ADA, "Any units?", 4)]}],
                          {"error": {"error_code": 1, "message": "unknown"}}],
        }
        self.messages = {"t_num": [said(NUMBER, "", 2)], "t_ada": [
            said(US, "Yes we do.", 3),
            said(ADA, "", 2, attachments={"data": [{"type": "image"}]}),
            said(ADA, "Do you have small units?", 1),
            said(ADA, "", 1, can_show=False, id="hidden")]}

    async def get(self, tool, *, headers=None, query=None, path=None):
        self.calls.append((tool, query))
        if tool == "getSocialPortals":
            return {"data": [{"id": "p"}]}
        if tool == "getSocialBrands":
            return {"data": [{"id": "b"}]}
        if tool == "getSocialMessages":
            return {"data": self.messages[query["conversation_id"]]}
        pages = self.conversations[query["network"]]
        page = pages[int(query.get("cursor", 0))]
        if isinstance(page, dict):
            return page
        more = int(query.get("cursor", 0)) + 1
        return {"data": page, **({"cursor": str(more)} if more < len(pages) else {})}


@pytest.fixture
def zoho(monkeypatch):
    import asyncio

    fake = FakeZoho()
    monkeypatch.setattr(zoho_mcp, "run", lambda url, work, **kw: asyncio.run(work(fake)))
    dms.forget()
    yield fake
    dms.forget()


def client(**settings) -> TestClient:
    values = {"social_provider": "zoho_social", "source_mode": "live",
              "zoho_social_source_mode": "live",
              "zoho_mcp_url": "https://zoho.invalid/mcp?key=s3cretkey", "sales_database_url": "",
              **settings}
    app = create_app()
    app.dependency_overrides[deps.get_settings] = lambda: Settings(_env_file=None, **values)
    return TestClient(app)


def test_conversations_are_listed_across_pages_with_numbers_hidden(zoho):
    body = client().get("/chats?channel=facebook").json()

    assert body["status"] == "live" and body["total"] == 2 and body["partial"] is False
    assert [(c["id"], c["name"], c["last_from"], c["last_text"]) for c in body["items"]] == [
        ("t_ada", "Ada Example", "team", "Yes we do."),
        ("t_num", "Customer ··4567", "customer", dms.NOT_SHOWN)]
    assert "91234567" not in str(body) and "cust-" not in str(body)


def test_what_zoho_refuses_to_hand_over_is_said_not_dropped(zoho):
    body = client().get("/chats?channel=instagram").json()
    assert body["status"] == "live" and body["total"] == 1 and body["partial"] is True


def test_a_conversation_reads_oldest_first(zoho):
    body = client().get("/chats/t_ada?channel=facebook").json()

    assert [(m["sender"], m["text"]) for m in body["items"]] == [
        ("customer", "Do you have small units?"), ("customer", dms.NOT_SHOWN),
        ("customer", "[Photo or file]"), ("team", "Yes we do.")]
    asked = [q for tool, q in zoho.calls if tool == "getSocialMessages"]
    assert asked[0]["connection_id"] == "cust-ada"
    assert client().get("/chats/nobody?channel=facebook").status_code == 404


def test_what_was_read_is_kept_until_refresh(zoho):
    app = client()
    app.get("/chats?channel=facebook")
    app.get("/chats?channel=facebook&offset=1")
    lists = lambda: sum(tool == "getSocialConversations" for tool, _ in zoho.calls)
    assert lists() == 2                       # two pages, read once

    assert app.post("/chats/refresh").status_code == 204
    app.get("/chats?channel=facebook")
    assert lists() == 4


def test_messages_are_off_unless_zoho_social_is_live(zoho):
    for settings in ({"zoho_social_source_mode": "fixture"}, {"social_provider": "meta"},
                     {"zoho_mcp_url": ""}, {"source_mode": "fixture"}):
        assert client(**settings).get("/chats?channel=facebook").json()["status"] == "off"
    assert not zoho.calls


def test_a_failure_gives_nothing_away(zoho, monkeypatch, caplog):
    def fail(url, work, **kw):
        raise RuntimeError(f"could not reach {url}")

    monkeypatch.setattr(zoho_mcp, "run", fail)
    listed = client().get("/chats?channel=facebook")
    opened = client().get("/chats/t_ada?channel=facebook")

    assert listed.json()["status"] == "error" and opened.status_code == 503
    for shown in (listed.text, opened.text, caplog.text):
        assert "s3cretkey" not in shown


def test_a_past_period_finds_conversations_that_went_on_afterwards(zoho):
    # Ada's conversation was last active on 3 Dec, but Ada also wrote on 1 Dec.
    body = client().get("/chats?channel=facebook&start=2026-12-01&end=2026-12-01").json()

    assert [(c["id"], c["last_text"]) for c in body["items"]] == [("t_ada", dms.NOT_SHOWN)]
    assert body["total"] == 1
    opened = [q["conversation_id"] for tool, q in zoho.calls if tool == "getSocialMessages"]
    assert opened == ["t_ada", "t_num"]     # both went on after that day, so both are looked in
