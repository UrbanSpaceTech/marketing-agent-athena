"""What customers ask and look for. All chats are made up."""
from datetime import date, datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text

from athena.adapters import zoho_mcp
from athena.ai.schemas import ChatInsights, ChatTheme
from athena.api import deps
from athena.api.app import create_app
from athena.config import Settings
from athena.db.models import AiSummary
from athena.features import chat_research, chats, dms
from athena.features.period import make_period

NOW = datetime(2026, 12, 20, tzinfo=timezone.utc)
DROP = "DROP TABLE IF EXISTS salesiq_messages, salesiq_conversation_state"


class Recorder:
    def __init__(self):
        self.calls = []

    def structured(self, system, user, schema):
        self.calls.append((system, user))
        return ChatInsights(
            headline="People mostly ask about price.",
            questions=[ChatTheme(text="Is there air conditioning?", chats=[1]),
                       ChatTheme(text="How much is it?", chats=[1, 2, 2, 99]),
                       ChatTheme(text="Nobody asked this", chats=[50])],
            looking_for=[ChatTheme(text="A small unit", chats=[2])])


@pytest.fixture
def add(pg_url):
    """Writes one made-up message into a copy of the Sales tables."""
    engine = create_engine(pg_url)
    with engine.begin() as conn:
        conn.execute(text(DROP))
        conn.execute(text(
            "CREATE TABLE salesiq_messages (conversation_id text, message_id text, sender_type text, "
            "sender_name text, text text, occurred_at timestamptz, deleted_at timestamptz)"))
        conn.execute(text(
            "CREATE TABLE salesiq_conversation_state (conversation_id text, visitor_name text, "
            "deleted_at timestamptz)"))
    count = iter(range(1000))

    def message(chat, sender, body, *, days_ago=1, name=None):
        with engine.begin() as conn:
            conn.execute(text(
                "INSERT INTO salesiq_messages VALUES (:c, :m, :s, :n, :t, :at, NULL)"),
                {"c": chat, "m": str(next(count)), "s": sender, "n": name, "t": body,
                 "at": NOW - timedelta(days=days_ago)})

    yield message
    chats.forget_engines()
    with engine.begin() as conn:
        conn.execute(text(DROP))
    engine.dispose()


def settings(url, **extra):
    return Settings(_env_file=None, sales_database_url=url, social_provider="meta", **extra)


def test_only_customers_words_are_sent_without_who_they_are(session, add, pg_url):
    add("a", "visitor", "Hi, Ada here. ada@example.com or 9123 4567. Do you have small units?",
        name="Ada Example")
    add("a", "operator", "a staff reply")
    add("a", "bot", "choose an option")
    add("b", "visitor", "How much a month? My IC is S1234567D, I live at 159459", days_ago=2)
    add("old", "visitor", "asked long ago", days_ago=45)
    llm = Recorder()

    made = chat_research.make(session, llm, settings(pg_url), now=NOW)

    system, sent = llm.calls[0]
    assert "what they are looking for" in system
    assert "Chat 1 (WhatsApp)" in sent and "Chat 2 (WhatsApp)" in sent and "Chat 3" not in sent
    assert "Do you have small units?" in sent
    for private in ("Ada", "ada@", "9123", "4567", "S1234567D", "159459", "staff", "choose",
                    "long ago"):
        assert private not in sent
    content = made["content"]
    # The app counts the chats itself: repeats and made-up numbers do not add to it.
    assert [(q["text"], q["chats"]) for q in content["questions"]] == [
        ("How much is it?", 2), ("Is there air conditioning?", 1)]
    assert content["looking_for"] == [{"text": "A small unit", "chats": 1}]
    assert content["chats"] == 2 and content["days"] == 30 and content["left_out"] == []
    assert session.get(AiSummary, "chats").content == content


def test_with_nothing_said_claude_is_not_asked(session, add, pg_url):
    add("a", "operator", "hello?")
    llm = Recorder()
    made = chat_research.make(session, llm, settings(pg_url), now=NOW)
    assert made["has_data"] is False and made["content"] is None and not llm.calls


def test_messages_from_zoho_are_included_and_a_failed_source_is_named(session, add, pg_url,
                                                                      monkeypatch):
    add("a", "visitor", "Do you store furniture?")
    at = NOW - timedelta(days=3)

    def spoken(_, channel, period):
        if channel == "instagram":
            raise RuntimeError("zoho is down")
        return [{"name": "Ben Tan", "messages": [
            {"sender": "customer", "name": "", "text": "Ben asking: any lockers?", "at": at},
            {"sender": "customer", "name": "", "text": dms.NOT_SHOWN, "at": at},
            {"sender": "customer", "name": "", "text": "[Photo or file]", "at": at},
            {"sender": "team", "name": "", "text": "our answer", "at": at}]}]

    monkeypatch.setattr(dms, "conversations_in", spoken)
    llm = Recorder()

    live = Settings(_env_file=None, sales_database_url=pg_url, social_provider="zoho_social",
                    source_mode="live", zoho_social_source_mode="live", zoho_mcp_url="https://x.invalid")
    content = chat_research.make(session, llm, live, now=NOW)["content"]

    sent = llm.calls[0][1]
    assert "(Facebook)" in sent and "any lockers?" in sent
    for absent in ("Ben", "our answer", "Zoho Social", "Photo"):
        assert absent not in sent
    assert content["left_out"] == ["Instagram"]
    assert content["channels"] == {"WhatsApp": 1, "Facebook": 1}


def test_the_button_saves_and_an_unreadable_source_is_an_error(session, pg_url, monkeypatch):
    app = create_app()
    app.dependency_overrides[deps.get_session] = lambda: session
    app.dependency_overrides[deps.get_llm] = Recorder
    app.dependency_overrides[deps.get_settings] = lambda: settings(
        "postgresql+psycopg://reader:s3cretpw@127.0.0.1:1/sales")
    client = TestClient(app)

    assert client.get("/summaries/chats").json()["content"] is None
    response = client.post("/summaries/chats")
    assert response.status_code == 502 and "s3cretpw" not in response.text
    chats.forget_engines()


def test_own_dates_choose_which_messages_are_read(session, add, pg_url):
    add("a", "visitor", "asked in November", days_ago=40)
    add("b", "visitor", "asked in December", days_ago=5)
    llm = Recorder()
    period = make_period(None, date(2026, 11, 1), date(2026, 11, 30), NOW)

    content = chat_research.make(session, llm, settings(pg_url), now=NOW, period=period)["content"]

    assert "November" in llm.calls[0][1] and "December" not in llm.calls[0][1]
    assert content["start"] == "2026-11-01" and content["end"] == "2026-11-30"
    assert "days" not in content
