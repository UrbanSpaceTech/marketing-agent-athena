"""WhatsApp chats are read from the Sales agent's database. The tables here copy the columns
Sales has, including the private ones the app must never hand out. All content is made up."""
from datetime import datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text
from sqlalchemy.exc import InternalError

from athena.api import deps
from athena.api.app import create_app
from athena.config import Settings
from athena.features import chats

START = datetime(2026, 12, 1, 9, 0, tzinfo=timezone.utc)

TABLES = """
CREATE TABLE salesiq_messages (
    conversation_id text, message_id text, sender_type text, sender_id text, sender_name text,
    text text, event_type text, occurred_at timestamptz, deleted_at timestamptz,
    PRIMARY KEY (conversation_id, message_id));
CREATE TABLE salesiq_conversation_state (
    conversation_id text PRIMARY KEY, visitor_name text, visitor_phone text,
    deleted_at timestamptz);
"""
DROP = "DROP TABLE IF EXISTS salesiq_messages, salesiq_conversation_state"


@pytest.fixture
def sales_db(pg_url):
    """Returns (add_message, add_chat) for writing made-up Sales rows."""
    engine = create_engine(pg_url)
    with engine.begin() as conn:
        conn.execute(text(DROP))
        for statement in filter(str.strip, TABLES.split(";")):
            conn.execute(text(statement))

    def message(chat, n, sender, body, *, seconds=None, name=None, deleted=False):
        at = START + timedelta(seconds=n * 60 if seconds is None else seconds)
        with engine.begin() as conn:
            conn.execute(text(
                "INSERT INTO salesiq_messages (conversation_id, message_id, sender_type, "
                "sender_id, sender_name, text, occurred_at, deleted_at) "
                "VALUES (:c, :m, :s, 'b-Whatsapp_6500000000_1', :name, :body, :at, :gone)"),
                {"c": chat, "m": f"{chat}-{n}", "s": sender, "name": name, "body": body,
                 "at": at, "gone": at if deleted else None})

    def chat(chat_id, name, *, deleted=False):
        with engine.begin() as conn:
            conn.execute(text("INSERT INTO salesiq_conversation_state VALUES (:c, :n, :p, :gone)"),
                         {"c": chat_id, "n": name, "p": "+6591234567",
                          "gone": START if deleted else None})

    yield message, chat
    chats.forget_engines()
    with engine.begin() as conn:
        conn.execute(text(DROP))
    engine.dispose()


def client(sales_url: str) -> TestClient:
    app = create_app()
    app.dependency_overrides[deps.get_settings] = lambda: Settings(
        _env_file=None, sales_database_url=sales_url)
    return TestClient(app)


def test_chats_are_listed_newest_first_without_phone_numbers(sales_db, pg_url):
    message, chat = sales_db
    chat("old", "Ada")
    message("old", 1, "visitor", "Do you have small units?")
    chat("new", "+65 9123 4567")
    message("new", 5, "visitor", "What are your hours?")
    message("new", 6, "operator", "We open at 9.", name="Ben")
    message("new", 7, "operator", "")   # nothing to show, so it is not the last message

    response = client(pg_url).get("/chats")
    body = response.json()

    assert body["status"] == "live" and body["total"] == 2
    assert [c["id"] for c in body["items"]] == ["new", "old"]
    assert body["items"][0]["name"] == "Customer ··4567"
    assert body["items"][0]["last_from"] == "team"
    assert body["items"][0]["last_text"] == "We open at 9."
    assert body["items"][1]["name"] == "Ada"
    assert "91234567" not in response.text and "6500000000" not in response.text


def test_deleted_chats_are_left_out_and_the_list_is_paged(sales_db, pg_url):
    message, chat = sales_db
    chat("a", "Ada")
    message("a", 1, "visitor", "first")
    chat("b", None)
    message("b", 2, "visitor", "second", name="Bo")
    chat("gone", "Cy", deleted=True)
    message("gone", 3, "visitor", "removed chat")
    message("a", 4, "visitor", "removed message", deleted=True)

    body = client(pg_url).get("/chats?limit=1&offset=1").json()

    assert body["total"] == 2
    assert [(c["id"], c["last_text"]) for c in body["items"]] == [("a", "first")]
    # No name on the chat itself: the one on the customer's message is used.
    assert client(pg_url).get("/chats").json()["items"][0]["name"] == "Bo"


def test_one_chat_reads_in_order_and_keeps_repeats(sales_db, pg_url):
    message, chat = sales_db
    chat("a", "Ada")
    message("a", 2, "bot", "Choose an option", seconds=20)
    message("a", 1, "visitor", "Hello", seconds=10)
    message("a", 3, "visitor", "Hello", seconds=13)      # sent twice: both are real
    message("a", 4, "operator", "Hi Ada", seconds=30, name="Ben")

    body = client(pg_url).get("/chats/a").json()

    assert [(m["sender"], m["name"], m["text"]) for m in body["items"]] == [
        ("customer", "", "Hello"), ("customer", "", "Hello"),
        ("bot", "", "Choose an option"), ("team", "Ben", "Hi Ada")]
    assert client(pg_url).get("/chats/nobody").status_code == 404


def test_without_a_sales_database_the_tab_says_so(sales_db):
    assert client("").get("/chats").json() == {
        "status": "off", "message": "", "items": [], "total": 0, "partial": False}
    assert client("").get("/chats/a").status_code == 503


def test_a_database_that_cannot_be_read_gives_nothing_away(pg_url, caplog):
    url = "postgresql+psycopg://reader:s3cretpw@127.0.0.1:1/sales"

    listed, opened = client(url).get("/chats"), client(url).get("/chats/a")

    assert listed.json()["status"] == "error" and opened.status_code == 503
    for shown in (listed.text, opened.text, caplog.text):
        assert "s3cretpw" not in shown and "127.0.0.1" not in shown
    chats.forget_engines()


def test_the_app_cannot_write_to_the_sales_database(sales_db, pg_url):
    with pytest.raises(InternalError, match="read-only"), chats.engine_for(pg_url).begin() as conn:
        conn.execute(text("DELETE FROM salesiq_messages"))


def test_only_chats_from_the_chosen_dates_are_listed(sales_db, pg_url):
    message, chat = sales_db       # messages here are from 1 Dec 2026
    chat("a", "Ada")
    message("a", 1, "visitor", "on the first")
    message("a", 2, "visitor", "a week later", seconds=7 * 86400)
    chat("b", "Bo")
    message("b", 3, "visitor", "a month later", seconds=30 * 86400)

    body = client(pg_url).get("/chats?start=2026-12-01&end=2026-12-02").json()

    assert body["total"] == 1
    assert [(c["name"], c["last_text"]) for c in body["items"]] == [("Ada", "on the first")]
    assert client(pg_url).get("/chats?start=2026-12-02&end=2026-12-01").status_code == 422
    assert client(pg_url).get("/chats?days=31").status_code == 422
